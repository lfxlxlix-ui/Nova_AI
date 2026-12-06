#!/usr/bin/env python3
"""Export the Russian dictionary bundled with pymorphy3-dicts-ru for NOVA.

The bundled dictionary is derived from OpenCorpora and distributed under
CC BY-SA 3.0. See data/lexicon/SOURCE.txt in the generated output.
"""
from __future__ import annotations

import json
import sqlite3
import zipfile
from pathlib import Path

OUT_DIR = Path("data/lexicon")
JSONL = OUT_DIR / "russian_lexicon.jsonl"
WORDS = OUT_DIR / "russian_words.txt"
SOURCE = OUT_DIR / "SOURCE.txt"
BUNDLE = OUT_DIR / "russian_lexicon.zip"


def main() -> None:
    try:
        import pymorphy3
    except ImportError as exc:
        raise SystemExit(
            "Missing dependency. In Colab run: "
            "!pip -q install pymorphy3 pymorphy3-dicts-ru"
        ) from exc

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    db_path = OUT_DIR / "words_temp.sqlite3"
    db = sqlite3.connect(str(db_path))
    db.execute("CREATE TABLE IF NOT EXISTS words (word TEXT PRIMARY KEY)")

    morph = pymorphy3.MorphAnalyzer()
    rows = 0
    print("Словарь загружен. Начинаю экспорт; это может занять несколько минут...")

    try:
        with JSONL.open("w", encoding="utf-8") as stream:
            for parse in morph.iter_known_word_parses():
                word = parse.word.lower().strip()
                if not word:
                    continue
                record = {
                    "word": word,
                    "lemma": parse.normal_form.lower(),
                    "grammemes": sorted(parse.tag.grammemes),
                }
                stream.write(json.dumps(record, ensure_ascii=False) + "\n")
                db.execute("INSERT OR IGNORE INTO words(word) VALUES (?)", (word,))
                rows += 1
                if rows % 100000 == 0:
                    db.commit()
                    print(f"Обработано разборов: {rows:,}")

        db.commit()
        unique = db.execute("SELECT COUNT(*) FROM words").fetchone()[0]
        with WORDS.open("w", encoding="utf-8") as stream:
            for (word,) in db.execute("SELECT word FROM words ORDER BY word"):
                stream.write(word + "\n")
    finally:
        db.close()

    SOURCE.write_text(
        "Russian morphology dictionary: pymorphy3-dicts-ru, distributed via PyPI.\n"
        "The dictionary is derived from OpenCorpora.\n"
        "License: Creative Commons Attribution-ShareAlike 3.0 (CC BY-SA 3.0).\n"
        "Keep this attribution and the same license when redistributing adapted "
        "dictionary data. Package dictionary snapshot: 2022; it may not include "
        "newer words. Check the package and upstream license terms before "
        "commercial redistribution.\n",
        encoding="utf-8",
    )

    with zipfile.ZipFile(BUNDLE, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.write(JSONL, arcname="russian_lexicon.jsonl")
        archive.write(WORDS, arcname="russian_words.txt")
        archive.write(SOURCE, arcname="SOURCE.txt")

    print("\nГОТОВО!")
    print(f"Разборов: {rows:,}")
    print(f"Уникальных слов: {unique:,}")
    print(f"Архив: {BUNDLE}")
    print(f"Размер архива: {BUNDLE.stat().st_size / (1024 * 1024):.1f} МБ")


if __name__ == "__main__":
    main()
