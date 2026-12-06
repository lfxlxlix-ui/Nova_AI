# Export the Russian lexicon in Google Colab

The repository is private, so Colab cannot clone it anonymously. Download a fresh ZIP while signed in to GitHub, upload it to Colab, and extract it. Then run this single cell from the extracted repository folder:

```python
%cd /content/NOVA_FIXED/Nova_AI-main
!pip -q install pymorphy3 pymorphy3-dicts-ru && python nova_core/export_pymorphy_lexicon.py
```

The exporter creates:

- `data/lexicon/russian_lexicon.jsonl` — dictionary forms, lemmas, and grammatical tags.
- `data/lexicon/russian_words.txt` — unique word forms.
- `data/lexicon/SOURCE.txt` — source and license attribution.
- `data/lexicon/russian_lexicon.zip` — a ZIP containing those three files.

To download the ZIP from Colab, run:

```python
from google.colab import files
files.download("data/lexicon/russian_lexicon.zip")
```

The dictionary package is a 2022 snapshot derived from OpenCorpora and distributed under CC BY-SA 3.0. It is not guaranteed to include newer words. Keep the attribution and share-alike terms when redistributing adapted dictionary data.
