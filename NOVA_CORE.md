# NOVA 1.0 Astra — Core prototype

The repository now includes the first independently trainable NOVA language-model core: a small decoder-only Transformer implemented in PyTorch. It does not call an external model API.

## What this is and is not

- The architecture, byte tokenizer, training loop, and inference runner are NOVA project code.
- The starter network has 4 Transformer blocks and width 256 so experiments can begin on modest hardware.
- It is not pretrained and will not behave like ChatGPT until trained on a large, clean, legally usable corpus and evaluated. There is no trained checkpoint yet.
- The UTF-8 byte tokenizer has 258 IDs: 256 byte values plus BOS and EOS. These are internal model units, not an API quota. Byte tokenization supports Russian, English, transliteration, and mixed scripts without a prebuilt vocabulary, but uses longer sequences than subword tokenizers.
- Words stored in Neon and rules saved with the owner command ¡правило¡ are application memory. They do not automatically update neural-network weights. A later integration step must retrieve them as context or prepare approved training examples.

## Requirements

Python 3.10+ and PyTorch 2.2+. A CUDA GPU is strongly recommended; CPU training will be slow.

Create a virtual environment, then install dependencies:

    python -m venv .venv
    pip install -r requirements-core.txt

## Prepare training data

Put UTF-8 .txt files in data/corpus/. The trainer reads files recursively. Use diverse, high-quality text that you have permission to use. Do not include passwords, private messages, or personal data.

## Train a first experiment

    python -m nova_core.train --data data/corpus --steps 2000

This is only a first experiment. Increase data, context, model size, and training steps only when hardware allows. The checkpoint is written to checkpoints/nova-1.0-astra.pt.

## Generate text

    python -m nova_core.generate --checkpoint checkpoints/nova-1.0-astra.pt --prompt "Привет!"

## Next stages

1. Add unit tests, checkpoint resume, and periodic saving.
2. Build a safe inference service and connect it to the authenticated Node app.
3. Retrieve the owner's approved vocabulary and ¡правило¡ rules as model context.
4. Evaluate language quality, instruction following, reliability, and safety.

The existing Render Node service is unchanged by these Python files. Train on a suitable local GPU or dedicated compute machine, not on the current small web-service instance.
