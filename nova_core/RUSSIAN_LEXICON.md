# Russian lexicon for NOVA

NOVA can build a local Russian morphology lexicon from the OpenCorpora export.

## Build in Google Colab

After the repository archive is extracted and the notebook is in the repository root, run:

```bash
python nova_core/build_russian_lexicon.py
```

The script downloads the official compressed XML export and streams it into:
- `data/lexicon/russian_lexicon.jsonl`: one record per dictionary entry, with surface form, lemma, and grammatical tags;
- `data/lexicon/russian_words.txt`: unique lowercase word forms, one per line;
- `data/lexicon/SOURCE.txt`: attribution and license notice.

The original compressed archive is retained at `data/lexicon/dict.opcorpora.xml.bz2`.

## Important

- Source: OpenCorpora, https://opencorpora.org/
- Export: https://opencorpora.org/files/export/dict/dict.opcorpora.xml.bz2
- License: CC BY-SA 3.0. Preserve attribution and share-alike terms for adapted redistributed datasets. Review the current source terms before redistribution or commercial use.
- This is a morphological dictionary, not a complete list of every Russian word and not a corpus of explanatory definitions.
- A dictionary helps with word forms and grammar; it does not by itself teach the neural network conversation, reasoning, or factual knowledge.
- Keep generated data out of Git commits unless there is a specific reason to version it. Store large datasets in file/object storage and keep only scripts and metadata in Git.
