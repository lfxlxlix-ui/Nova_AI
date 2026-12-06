"""Train NOVA Core from UTF-8 text files in data/corpus/."""
import argparse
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
    ids = []
    for path in files:
        text = path.read_text(encoding="utf-8", errors="replace").strip()
        if text:
            ids.extend(tokenizer.encode(text + "\n", add_eos=True))
    if len(ids) < 100:
        raise SystemExit("Corpus too small: add at least 100 bytes of text.")
    print(f"Loaded {len(files)} files and {len(ids):,} byte-tokens")
    return torch.tensor(ids, dtype=torch.long)

def main():
    p = argparse.ArgumentParser(description="Train NOVA 1.0 Astra")
    p.add_argument("--data", default="data/corpus")
    p.add_argument("--out", default="checkpoints/nova-1.0-astra.pt")
    p.add_argument("--steps", type=int, default=2000)
    p.add_argument("--batch-size", type=int, default=16)
    p.add_argument("--context", type=int, default=256)
    p.add_argument("--width", type=int, default=256)
    p.add_argument("--layers", type=int, default=4)
    p.add_argument("--heads", type=int, default=4)
    p.add_argument("--lr", type=float, default=3e-4)
    p.add_argument("--seed", type=int, default=42)
    a = p.parse_args()
    random.seed(a.seed)
    torch.manual_seed(a.seed)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    tokenizer = ByteTokenizer()
    tokens = load_corpus(Path(a.data), tokenizer)
    if len(tokens) < a.context + 2:
        raise SystemExit(f"Corpus needs at least {a.context + 2} byte-tokens for context={a.context}.")
    split = max(a.context + 2, int(len(tokens) * 0.9))
    train_data = tokens[:split]
    val_data = tokens[split:] if len(tokens) - split > a.context + 1 else train_data
    def batch(source):
        starts = torch.randint(0, len(source) - a.context - 1, (a.batch_size,))
        x = torch.stack([source[i:i + a.context] for i in starts]).to(device)
        y = torch.stack([source[i + 1:i + a.context + 1] for i in starts]).to(device)
        return x, y
    model = NOVACore(width=a.width, layers=a.layers, heads=a.heads,
                     context_length=a.context).to(device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=a.lr)
    model.train()
    for step in range(1, a.steps + 1):
        x, y = batch(train_data)
        _, loss = model(x, y)
        optimizer.zero_grad(set_to_none=True)
        loss.backward()
        clip_grad_norm_(model.parameters(), 1.0)
        optimizer.step()
        if step == 1 or step % 100 == 0:
            model.eval()
            with torch.no_grad():
                vx, vy = batch(val_data)
                _, val_loss = model(vx, vy)
            print(f"step {step}/{a.steps}: train={loss.item():.4f}, validation={val_loss.item():.4f}")
            model.train()
    output = Path(a.out)
    output.parent.mkdir(parents=True, exist_ok=True)
    torch.save({"model_state": model.cpu().state_dict(), "config": model.config,
                "tokenizer": "utf8-byte-v1", "training_steps": a.steps}, output)
    output.with_suffix(".json").write_text(json.dumps({
        "model": "NOVA 1.0 Astra", "parameters": sum(x.numel() for x in model.parameters()),
        "training_steps": a.steps, "tokenizer": "utf8-byte-v1"
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Saved checkpoint to {output}")

if __name__ == "__main__":
    main()
