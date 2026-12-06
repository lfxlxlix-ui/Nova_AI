# NOVA Core tests

Run the fast CPU smoke tests from the repository root:

    python -m unittest discover -s tests -v

These tests validate UTF-8 byte-tokenizer round-tripping, model tensor shapes,
finite next-token loss, bounded generation, and context-length validation.
They do not measure language quality or prove the model is trained.
