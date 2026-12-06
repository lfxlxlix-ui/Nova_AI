#!/usr/bin/env python3
"""Download OpenCorpora's Russian morphology dictionary and export it for NOVA.

Source: https://opencorpora.org/files/export/dict/dict.opcorpora.xml.bz2
License: CC BY-SA 3.0. Preserve attribution and share-alike terms.
"""
from __future__ import annotations

import bz2
import json
import os
import tempfile
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

SOURCE_URL = "https://opencorpora.org/files/export/dict/dict.opcorpora.xml.bz2"
OUT_DIR = Path("data/lexicon")
ARCHIVE = OUT_DIR / "dict.opcorpora.xml.bz2"
JSONL = OUT_DIR / "russian_lexicon.jsonl"
WORDS = OUT_DIR / "russian_words.txt"
ATTRIBUTION = OUT_DIR / "SOURCE.txt"


def local_name(tag: str) -> str:
    """Return XML tag name regardless of whether the source uses namespaces."""
    return tag.rsplit("}", 1)[-1]


def children_named(node: ET.Element, name: str):
    return [child for child in list(node) if local_name(child.tag) == name]


def download() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    if ARCHIVE.exists() and ARCHIVE.stat().st_size > 1000:
        # Validate that an interrupted/incorrect previous download is not reused.
        try:
            with bz2.open(ARCHIVE, "rb") as stream:
                stream.read(1)
            print(f"Using existing archive: {ARCHIVE}")
            return
        except (OSError, EOFError):
            print("Existing archive is incomplete; downloading it again.")
            ARCHIVE.unlink(missing_ok=True)

    request = urllib.request.Request(
        SOURCE_URL,
        headers={"User-Agent": "NOVA-AI-lexicon-builder/1.1"},
    )
    print(f"Downloading dictionary from {SOURCE_URL}")
    fd, temp_name = tempfile.mkstemp(prefix="opencorpora-", suffix=".bz2", dir=OUT_DIR)
    os.close(fd)
    temp_path = Path(temp_name)
    try:
        with urllib.request.urlopen(request, timeout=120) as response, temp_path.open("wb") as out:
            if getattr(response, "status", 200) != 200:
                raise RuntimeError(f"Dictionary server returned HTTP {response.status}")
            while True:
                chunk = response.read(1024 * 1024)
                if not chunk:
                    break
                out.write(chunk)
        if temp_path.stat().st_size < 1000:
            raise RuntimeError("Downloaded file is unexpectedly small; check the network/source.")
        with bz2.open(temp_path, "rb") as stream:
            stream.read(1)
        temp_path.replace(ARCHIVE)
        print(f"Downloaded {ARCHIVE.stat().st_size:,} bytes")
    except Exception:
        temp_path.unlink(missing_ok=True)
        raise


def export() -> None:
    if not ARCHIVE.exists():
        raise FileNotFoundError(f"Dictionary archive not found: {ARCHIVE}")

    seen_forms: set[str] = set()
    rows = 0
    lemmas = 0
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    print("Parsing dictionary. This can take a few minutes...")

    with bz2.open(ARCHIVE, "rb") as source, JSONL.open("w", encoding="utf-8") as jsonl:
        for _, elem in ET.iterparse(source, events=("end",)):
            if local_name(elem.tag) != "lemma":
                continue

            lemma_nodes = children_named(elem, "l")
            if not lemma_nodes:
                elem.clear()
                continue
            lemma_node = lemma_nodes[0]
            lemma = (lemma_node.attrib.get("t") or "").strip().lower()
            if not lemma:
                elem.clear()
                continue

            lemmas += 1
            base_tags = [
                g.attrib.get("v", "")
                for g in children_named(lemma_node, "g")
                if g.attrib.get("v")
            ]
            entries = [(lemma, base_tags)]

            for form in children_named(elem, "f"):
                word = (form.attrib.get("t") or "").strip().lower()
                if not word:
                    continue
                tags = [
                    g.attrib.get("v", "")
                    for g in children_named(form, "g")
                    if g.attrib.get("v")
                ]
                entries.append((word, tags))

            for word, tags in entries:
                jsonl.write(json.dumps(
                    {"word": word, "lemma": lemma, "grammemes": tags},
                    ensure_ascii=False,
                ) + "\n")
                seen_forms.add(word)
                rows += 1
            elem.clear()

    if not rows:
        JSONL.unlink(missing_ok=True)
        raise RuntimeError(
            "No dictionary entries were parsed. The XML format may have changed "
            "or the downloaded archive may be invalid."
        )

    WORDS.write_text("\n".join(sorted(seen_forms)) + "\n", encoding="utf-8")
    ATTRIBUTION.write_text(
        "Russian morphological dictionary: OpenCorpora (https://opencorpora.org/)\n"
        f"Source export: {SOURCE_URL}\n"
        "License: Creative Commons Attribution-ShareAlike 3.0 Unported (CC BY-SA 3.0).\n"
        "This dataset is derived from OpenCorpora. Preserve attribution and share-alike "
        "licensing when redistributing adapted versions. Check the source project's "
        "current terms before commercial or public redistribution.\n",
        encoding="utf-8",
    )
    print(f"SUCCESS: {lemmas:,} lemmas, {rows:,} entries, {len(seen_forms):,} unique forms")
    print(f"Created: {JSONL}")
    print(f"Created: {WORDS}")
    print(f"Created: {ATTRIBUTION}")


if __name__ == "__main__":
    try:
        download()
        export()
    except urllib.error.URLError as exc:
        raise SystemExit(
            f"Download failed: {exc}. Check Colab internet connection and rerun this cell."
        ) from exc
