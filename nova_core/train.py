"""Train NOVA Core from UTF-8 text files in data/corpus/."""
import argparse
from array import array
import json
import random
from pathlib import Path

import torch
from torch.nn.utils import clip_grad_norm_

from nova_core.model import NOVACore
from nova_core.tokenizer import ByteTokenizer


def load_corpus(folder: Path, tokenizer: ByteTokenizer) -> torch.Tensor:
    files = sorted(folder.rglob("*.txt"))
    if not files:
        raise SystemExit(f"No .txt training files found in {folder}")
    # uint16 stores all 258 tokenizer IDs compactly before conversion to torch.long.
    ids = array("H")
    total_chars = 0
    for path in files:
        file_has_text = False
        with path.open("r", encoding="utf-8", errors="replace") as source:
            for line in source:
                if line:
                    ids.extend(tokenizer.encode(line))
                    total_chars += len(line)
                    file_has_text = True
        if file_has_text:
            ids.append(tokenizer.eos_id)
    if len(ids) < 100:
        raise SystemExit("Corpus too small: add at least 100 bytes of text.")
    print(f"Loaded {len(files)} files, {total_chars:,} characters and {len(ids):,} byte-tokens")
    return torch.frombuffer(ids, dtype=torch.uint16).to(dtype=torch.long)


def save_checkpoint(path: Path, model, optimizer, step: int, args, best_val: float) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    torch.save({
        "model_state": model.state_dict(),
        "optimizer_state": optimizer.state_dict(),
        "config": model.config,
        "tokenizer": "utf8-byte-v1",
        "training_steps": step,
        "best_validation_loss": best_val,
        "training_args": vars(args),
        "python_rng_state": random.getstate(),
        "torch_rng_state": torch.get_rng_state(),
        "cuda_rng_state": torch.cuda.get_rng_state_all() if torch.cuda.is_available() else None,
    }, temporary)
    temporary.replace(path)


@torch.no_grad()
def estimate_loss(model, source: torch.Tensor, context: int, batch_size: int,
                  device: torch.device, batches: int = 8) -> float:
    model.eval()
    losses = []
    for _ in range(batches):
        starts = torch.randint(0, len(source) - context, (batch_size,))
        x = torch.stack([source[i:i + context] for i in starts]).to(device)
        y = torch.stack([source[i + 1:i + context + 1] for i in starts]).to(device)
        _, loss = model(x, y)
        losses.append(float(loss.item()))
    model.train()
    return sum(losses) / len(losses)


def main():
    parser = argparse.ArgumentParser(description="Train NOVA 1.0 Astra")
    parser.add_argument("--data", default="data/corpus")
    parser.add_argument("--out", default="checkpoints/nova-1.0-astra.pt")
    parser.add_argument("--steps", type=int, default=2000, help="Total optimizer steps, not additional steps when resuming")
    parser.add_argument("--batch-size", type=int, default=16)
    parser.add_argument("--context", type=int, default=256)
    parser.add_argument("--width", type=int, default=256)
    parser.add_argument("--layers", type=int, default=4)
    parser.add_argument("--heads", type=int, default=4)
    parser.add_argument("--lr", type=float, default=3e-4)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--save-every", type=int, default=500)
    parser.add_argument("--eval-every", type=int, default=100)
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()

    if min(args.steps, args.batch_size, args.context, args.width, args.layers,
           args.heads, args.save_every, args.eval_every) <= 0 or args.lr <= 0:
        raise SystemExit("Training sizes, intervals, steps and learning rate must be positive.")
    if args.width % args.heads:
        raise SystemExit("--width must be divisible by --heads")

    random.seed(args.seed)
    torch.manual_seed(args.seed)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    print(f"Training device: {device}")
    tokenizer = ByteTokenizer()
    tokens = load_corpus(Path(args.data), tokenizer)
    if len(tokens) < args.context + 2:
        raise SystemExit(f"Corpus needs at least {args.context + 2} byte-tokens for context={args.context}.")

    split_at = int(len(tokens) * 0.9)
    if split_at < args.context + 2 or len(tokens) - split_at < args.context + 2:
        train_data = tokens
        val_data = tokens
        print("Warning: corpus is too small for a separate validation split; reporting training loss.")
    else:
        train_data, val_data = tokens[:split_at], tokens[split_at:]

    def get_batch(source):
        starts = torch.randint(0, len(source) - args.context, (args.batch_size,))
        x = torch.stack([source[i:i + args.context] for i in starts]).to(device)
        y = torch.stack([source[i + 1:i + args.context + 1] for i in starts]).to(device)
        return x, y

    checkpoint = Path(args.out)
    start_step = 0
    best_val = float("inf")
    if args.resume:
        if not checkpoint.exists():
            raise SystemExit(f"Cannot resume: checkpoint not found at {checkpoint}")
        state = torch.load(checkpoint, map_location=device, weights_only=False)
        config = state["config"]
        requested_config = {
            "width": args.width, "layers": args.layers, "heads": args.heads,
            "context_length": args.context, "vocab_size": tokenizer.vocab_size
        }
        mismatches = [key for key, value in requested_config.items() if config.get(key) != value]
        if mismatches:
            raise SystemExit(
                "Resume architecture mismatch for " + ", ".join(mismatches)
                + ". Pass the same --width, --layers, --heads and --context values used by the original run."
            )
        model = NOVACore(**config).to(device)
        model.load_state_dict(state["model_state"])
        optimizer = torch.optim.AdamW(model.parameters(), lr=args.lr)
        if "optimizer_state" in state:
            optimizer.load_state_dict(state["optimizer_state"])
        start_step = int(state.get("training_steps", 0))
        best_val = float(state.get("best_validation_loss", float("inf")))
        if "python_rng_state" in state:
            random.setstate(state["python_rng_state"])
        if "torch_rng_state" in state:
            torch.set_rng_state(state["torch_rng_state"].cpu())
        if device.type == "cuda" and state.get("cuda_rng_state") is not None:
            torch.cuda.set_rng_state_all(state["cuda_rng_state"])
        print(f"Resuming from step {start_step}")
    else:
        model = NOVACore(width=args.width, layers=args.layers, heads=args.heads,
                         context_length=args.context).to(device)
        optimizer = torch.optim.AdamW(model.parameters(), lr=args.lr)

    if start_step >= args.steps:
        raise SystemExit(f"Checkpoint already reached step {start_step}; choose --steps greater than that.")

    model.train()
    for step in range(start_step + 1, args.steps + 1):
        x, y = get_batch(train_data)
        _, loss = model(x, y)
        optimizer.zero_grad(set_to_none=True)
        loss.backward()
        grad_norm = clip_grad_norm_(model.parameters(), 1.0)
        optimizer.step()

        if step == 1 or step % args.eval_every == 0 or step == args.steps:
            val_loss = estimate_loss(model, val_data, args.context, args.batch_size, device)
            best_val = min(best_val, val_loss)
            print(f"step {step}/{args.steps}: train={loss.item():.4f}, validation={val_loss:.4f}, grad_norm={float(grad_norm):.3f}")
        if step % args.save_every == 0 or step == args.steps:
            save_checkpoint(checkpoint, model, optimizer, step, args, best_val)
            print(f"Checkpoint saved: {checkpoint} (step {step})")

    metadata = {
        "model": "NOVA 1.0 Astra",
        "parameters": sum(parameter.numel() for parameter in model.parameters()),
        "training_steps": args.steps,
        "best_validation_loss": best_val,
        "tokenizer": "utf8-byte-v1",
        "device": str(device),
        "corpus_tokens": len(tokens),
    }
    checkpoint.with_suffix(".json").write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"Training finished. Metadata saved to {checkpoint.with_suffix('.json')}")


if __name__ == "__main__":
    main()
