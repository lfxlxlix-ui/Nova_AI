"""Evaluate a trained NOVA checkpoint on a UTF-8 text corpus."""
import argparse
import math
from pathlib import Path

import torch

from nova_core.model import NOVACore
from nova_core.tokenizer import ByteTokenizer


def main():
    parser = argparse.ArgumentParser(description="Evaluate NOVA 1.0 Astra")
    parser.add_argument("--checkpoint", default="checkpoints/nova-1.0-astra.pt")
    parser.add_argument("--data", required=True, help="Folder containing evaluation .txt files")
    parser.add_argument("--batch-size", type=int, default=8)
    parser.add_argument("--batches", type=int, default=20)
    parser.add_argument("--seed", type=int, default=123)
    args = parser.parse_args()
    if args.batch_size < 1 or args.batches < 1:
        raise SystemExit("--batch-size and --batches must be positive")

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    state = torch.load(args.checkpoint, map_location=device, weights_only=False)
    if state.get("tokenizer") != "utf8-byte-v1":
        raise SystemExit("Unsupported checkpoint tokenizer")
    model = NOVACore(**state["config"]).to(device)
    model.load_state_dict(state["model_state"])
    model.eval()

    tokenizer = ByteTokenizer()
    files = sorted(Path(args.data).rglob("*.txt"))
    if not files:
        raise SystemExit(f"No .txt evaluation files found in {args.data}")
    ids = []
    for path in files:
        text = path.read_text(encoding="utf-8", errors="replace").strip()
        if text:
            ids.extend(tokenizer.encode(text + "\n", add_eos=True))
    context = model.config["context_length"]
    tokens = torch.tensor(ids, dtype=torch.long)
    if len(tokens) < context + 2:
        raise SystemExit(f"Evaluation corpus needs at least {context + 2} byte-tokens.")

    generator = torch.Generator().manual_seed(args.seed)
    losses = []
    with torch.no_grad():
        for _ in range(args.batches):
            starts = torch.randint(0, len(tokens) - context, (args.batch_size,), generator=generator)
            x = torch.stack([tokens[i:i + context] for i in starts]).to(device)
            y = torch.stack([tokens[i + 1:i + context + 1] for i in starts]).to(device)
            _, loss = model(x, y)
            losses.append(float(loss.item()))

    mean_loss = sum(losses) / len(losses)
    try:
        perplexity = math.exp(mean_loss)
        perplexity_text = f"{perplexity:.3f}"
    except OverflowError:
        perplexity_text = "overflow"
    print(f"Checkpoint step: {state.get('training_steps', 'unknown')}")
    print(f"Evaluation files: {len(files)}")
    print(f"Evaluation tokens: {len(tokens):,}")
    print(f"Mean byte-token cross-entropy: {mean_loss:.4f}")
    print(f"Byte-token perplexity: {perplexity_text}")
    print("Note: perplexity is tokenizer-dependent and is not a direct measure of assistant quality.")


if __name__ == "__main__":
    main()
