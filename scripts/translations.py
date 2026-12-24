#!/usr/bin/env python3
"""Tie each translated report to the Arabic it was made from, and check the tie.

Usage: python3 scripts/translations.py [--stamp | --check]

Reads translations/<language>/NN.json beside index/books/NN.json. A translation
file holds a title, chapter titles and, for each report, its paragraphs and the
translator's notes. --stamp records for each report the SHA-256 of the Arabic
paragraphs it renders. --check (the default) fails when:

- an address, chapter or paragraph is missing, extra or empty;
- the Arabic of a report has changed since its translation was stamped;
- a translation contains Arabic letters, or text in the wrong script;
- the blessing on the Prophet occurs a different number of times in a
  paragraph and in its translation.

These are checks of form. None of them shows that a translation is right.
The blessing is not typed here: it is the most frequent run of four words in
the witness, read from the index.
"""
import collections
import hashlib
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
DIR = ROOT / "translations"
VERSION = "muwatta-translations-v1"
BLESSING = {"en": "may Allah bless him and grant him peace", "ru": "да благословит его Аллах и приветствует"}
ARABIC = re.compile("[\u0600-\u06ff]")
LETTERS = {"en": re.compile("[\u0400-\u04ff]"), "ru": re.compile("[A-Za-z]")}
EDGE = re.compile("^[^\u0621-\u063a\u0641-\u064a\u0671-\u06d3]+|[^\u0621-\u063a\u0641-\u064a\u0671-\u06d3]+$")


def words(paragraph):
    return [w for w in (EDGE.sub("", t) for t in paragraph.split()) if w]


def books():
    return {int(p.stem): json.loads(p.read_text(encoding="utf-8")) for p in sorted((ROOT / "index/books").glob("*.json"))}


def blessing(all_books):
    """The most frequent four-word run in the witness, as a tuple of words."""
    runs = collections.Counter()
    for book in all_books.values():
        for report in book["reports"]:
            for paragraph in report["paragraphs"]:
                w = words(paragraph)
                runs.update(tuple(w[i:i + 4]) for i in range(len(w) - 3))
    (run, count), = runs.most_common(1)
    if count < 1000:
        sys.exit(f"no run of four words is frequent enough to be the blessing: {count}")
    return run


def occurrences(paragraph, run):
    w = words(paragraph)
    return sum(1 for i in range(len(w) - 3) if tuple(w[i:i + 4]) == run)


def digest(paragraphs):
    return hashlib.sha256("\n".join(paragraphs).encode("utf-8")).hexdigest()


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "--check"
    if mode not in ("--stamp", "--check"):
        sys.exit(__doc__)
    all_books = books()
    inventory = json.loads((ROOT / "index/inventory.json").read_text(encoding="utf-8"))
    chapters = {b["n"]: [str(c["n"]) for c in b["chapters"]] for b in inventory["books"]}
    run = blessing(all_books)
    errors, summary = [], {}
    for path in sorted(DIR.glob("*/[0-9][0-9].json")):
        lang = path.parent.name
        doc = json.loads(path.read_text(encoding="utf-8"))
        n = int(path.stem)
        where = f"{lang}/{path.name}"
        if lang not in BLESSING or doc.get("language") != lang or doc.get("book") != n or n not in all_books:
            errors.append(f"{where}: language or book does not match its path")
            continue
        source = {r["address"]: r["paragraphs"] for r in all_books[n]["reports"]}
        if list(doc["reports"]) != list(source):
            errors.append(f"{where}: addresses differ from the index")
            continue
        if list(doc["chapters"]) != chapters[n]:
            errors.append(f"{where}: chapters differ from the index")
        texts = [doc["title"], *doc["chapters"].values()]
        for address, entry in doc["reports"].items():
            arabic = source[address]
            if mode == "--stamp":
                entry["source_sha256"] = digest(arabic)
            elif entry.get("source_sha256") != digest(arabic):
                errors.append(f"{where} {address}: the Arabic differs from the text that was translated")
            if len(entry["text"]) != len(arabic):
                errors.append(f"{where} {address}: {len(entry['text'])} paragraphs for {len(arabic)}")
                continue
            for i, (ours, theirs) in enumerate(zip(entry["text"], arabic)):
                if ours.count(BLESSING[lang]) != occurrences(theirs, run):
                    errors.append(f"{where} {address} paragraph {i + 1}: blessing {ours.count(BLESSING[lang])} "
                                  f"times, Arabic {occurrences(theirs, run)}")
            texts += entry["text"] + entry["notes"]
        for t in texts:
            if not t.strip() or t != t.strip() or "  " in t:
                errors.append(f"{where}: empty or badly spaced text: {t[:40]!r}")
            if ARABIC.search(t) or (lang == "ru" and LETTERS[lang].search(t)) or (lang == "en" and LETTERS[lang].search(t)):
                errors.append(f"{where}: wrong script in: {t[:60]!r}")
        if mode == "--stamp":
            doc["version"] = VERSION
            path.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        summary.setdefault(lang, []).append(n)
    if errors:
        print("\n".join(errors), file=sys.stderr)
        sys.exit(1)
    langs = list(summary)
    if any(summary[l] != summary[langs[0]] for l in langs):
        sys.exit(f"the languages cover different books: {summary}")
    done = summary[langs[0]] if langs else []
    reports = sum(len(all_books[n]["reports"]) for n in done)
    print(json.dumps({"languages": langs, "books": done, "reports": reports,
                      "of_reports": sum(len(b["reports"]) for b in all_books.values()),
                      "blessing_words": len(run)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
