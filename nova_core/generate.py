"""Generate text using a trained NOVA Core checkpoint."""
import argparse
import torch
from nova_core.model import NOVACore
from nova_core.tokenizer import ByteTokenizer

def main():
    p = argparse.ArgumentParser(description="Run a trained NOVA checkpoint")
    p.add_argument("--checkpoint", default="checkpoints/nova-1.0-astra.pt")
    p.add_argument("--prompt", required=True)
    p.add_argument("--max-new-tokens", type=int, default=200)
    p.add_argument("--temperature", type=float, default=0.8)
    p.add_argument("--top-k", type=int, default=40)
    a = p.parse_args()
    if not 1 <= a.max_new_tokens <= 4096:
        p.error("--max-new-tokens must be between 1 and 4096")
    if a.temperature <= 0:
        p.error("--temperature must be greater than zero")
    if a.top_k < 0:
        p.error("--top-k cannot be negative")
    device = "cuda" if torch.cuda.is_available() else "cpu"
    state = torch.load(a.checkpoint, map_location=device, weights_only=True)
    model = NOVACore(**state["config"]).to(device)
    model.load_state_dict(state["model_state"])
    tokenizer = ByteTokenizer()
    prompt = torch.tensor([tokenizer.encode(a.prompt, add_bos=True)], dtype=torch.long, device=device)
    result = model.generate(prompt, max_new_tokens=a.max_new_tokens, temperature=a.temperature, top_k=a.top_k)
    print(tokenizer.decode(result[0].tolist()))

if __name__ == "__main__":
    main()
