#!/usr/bin/env python3
"""Download OpenCorpora's Russian morphology dictionary and export it for NOVA.

Source: https://opencorpora.org/files/export/dict/dict.opcorpora.xml.bz2
License: CC BY-SA 3.0. Keep attribution and share-alike terms with derivatives.
"""
from __future__ import annotations

import bz2
import json
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

SOURCE_URL = "https://opencorpora.org/files/export/dict/dict.opcorpora.xml.bz2"
OUT_DIR = Path("data/lexicon")
ARCHIVE = OUT_DIR / "dict.opcorpora.xml.bz2"
JSONL = OUT_DIR / "russian_lexicon.jsonl"
WORDS = OUT_DIR / "russian_words.txt"
ATTRIBUTION = OUT_DIR / "SOURCE.txt"


def download() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    if ARCHIVE.exists() and ARCHIVE.stat().st_size:
        print(f"Using existing archive: {ARCHIVE}")
        return
    request = urllib.request.Request(
        SOURCE_URL, headers={"User-Agent": "NOVA-AI-lexicon-builder/1.0"}
    )
    print("Downloading OpenCorpora dictionary...")
    with urllib.request.urlopen(request, timeout=90) as response, ARCHIVE.open("wb") as out:
        while True:
            chunk = response.read(1024 * 1024)
            if not chunk:
                break
            out.write(chunk)
    print(f"Downloaded {ARCHIVE.stat().st_size:,} bytes")


def export() -> None:
    seen_forms: set[str] = set()
    rows = 0
    lemmas = 0
    print("Parsing dictionary; this may take a little while...")
    with bz2.open(ARCHIVE, "rb") as source, JSONL.open("w", encoding="utf-8") as jsonl:
        for event, elem in ET.iterparse(source, events=("end",)):
            if elem.tag.rsplit("}", 1)[-1] != "lemma":
                continue
            lemma_node = elem.find("l")
            if lemma_node is None:
                elem.clear()
                continue
            lemma = (lemma_node.attrib.get("t") or "").strip().lower()
            if not lemma:
                elem.clear()
                continue
            lemmas += 1
            base_tags = [g.attrib.get("v", "") for g in lemma_node.findall("g")]
            forms = [(lemma, base_tags)]
            for form in elem.findall("f"):
                word = (form.attrib.get("t") or "").strip().lower()
                if word:
                    tags = [g.attrib.get("v", "") for g in form.findall("g")]
                    forms.append((word, tags))
            for word, tags in forms:
                if not word:
                    continue
                jsonl.write(json.dumps(
                    {"word": word, "lemma": lemma, "grammemes": tags},
                    ensure_ascii=False
                ) + "\n")
                seen_forms.add(word)
                rows += 1
            elem.clear()

    WORDS.write_text("\n".join(sorted(seen_forms)) + "\n", encoding="utf-8")
    ATTRIBUTION.write_text(
        "Russian morphological dictionary: OpenCorpora (https://opencorpora.org/)\n"
        "Source export: " + SOURCE_URL + "\n"
        "License: Creative Commons Attribution-ShareAlike 3.0 Unported (CC BY-SA 3.0).\n"
        "This dataset is derived from OpenCorpora. Preserve attribution and share-alike "
        "licensing when redistributing adapted versions. Check the source project's "
        "current terms before commercial or public redistribution.\n",
        encoding="utf-8",
    )
    print(f"Done: {lemmas:,} lemmas, {rows:,} dictionary entries, "
          f"{len(seen_forms):,} unique forms")
    print(f"Files: {JSONL}, {WORDS}, {ATTRIBUTION}")


if __name__ == "__main__":
    download()
    export()
