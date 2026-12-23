#!/usr/bin/env python3
"""Nominate the chain of transmitters at the head of each Muwatta report.

Usage: python3 scripts/chains.py [--check]

Reads index/books/NN.json and writes index/chains.json. A chain is the run
of "عن NAME" links between Malik and the first word that starts the content.
Every link stores the token span it was read from in the first paragraph, and
the stored words are checked against that span. The link text is a surface
form. It nominates a person for review and does not identify one: "his father"
and bare first names stay as written.
"""
import collections
import glob
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "index/chains.json"
VERSION = "muwatta-chains-v1"

AN = "عن"
MALIK = ("مالك", "مالكا")
# Words that end the chain and begin the content.
STOP = {"أن", "أنه", "أنها", "أنهم", "أنهما", "أنهن", "إن", "قال", "قالت", "قالا", "قالوا", "يقول", "تقول",
        "كان", "كانت", "كانوا", "أخبره", "أخبرته", "أخبرهم", "سمع", "سمعت", "سئل", "في", "يحدث", "زوج", "مولى"}
RELATIVE = {"أبيه", "أمه", "جده", "عمه", "أبيها", "أمها", "جدته", "عمته", "خاله", "خالته", "أخيه", "أبيهما"}
REPORTED = "بلغه"
PUNCT = "،؛:.«»\"؟"


def bare(token):
    return token.strip(PUNCT)


def read(tokens):
    """Kind of opening and the links found. Offsets are token indexes."""
    words = [bare(t) for t in tokens]
    at = next((i for i, w in enumerate(words[:8]) if w in MALIK or w == "مالك"), None)
    if at is None:
        return "no Malik in the opening", [], None
    i = at + 1
    if i + 1 < len(words) and words[i] == "بن" and words[i + 1] == "أنس":
        i += 2
    if i < len(words) and words[i] in ("أنه", "أن") and REPORTED in words[i:i + 3]:
        return "reported to Malik with no chain", [], i
    if i >= len(words) or words[i] != AN:
        return "Malik speaks or reports with no chain", [], i
    links = []
    while i < len(words) and words[i] == AN:
        j = i + 1
        while j < len(words) and words[j] != AN and words[j] not in STOP and len(links) < 12:
            # A colon or a full stop inside the name means the content has begun.
            if j > i + 1 and any(c in tokens[j - 1] for c in ":.«"):
                break
            j += 1
        if j == i + 1:
            break
        name = words[i + 1:j]
        links.append({"start": i + 1, "count": j - i - 1, "words": name,
                      "relative": any(w in RELATIVE for w in name),
                      "paired": any(w.startswith("و") and len(w) > 3 and w[1:] in ("أبي", "عن", "عبد", "سليمان", "سعيد", "عروة") for w in name[1:])})
        i = j
    return "chain", links, i


def build():
    rows, kinds, lengths, names = [], collections.Counter(), collections.Counter(), collections.Counter()
    for path in sorted(glob.glob(str(ROOT / "index/books/*.json"))):
        for r in json.loads(Path(path).read_text(encoding="utf-8"))["reports"]:
            tokens = r["paragraphs"][0].split()
            kind, links, stop = read(tokens)
            for link in links:
                span = [bare(t) for t in tokens[link["start"]:link["start"] + link["count"]]]
                assert span == link["words"], r["address"]
                names[" ".join(link["words"])] += 1
            kinds[kind] += 1
            if kind == "chain":
                lengths[len(links)] += 1
            head = " ".join(tokens[:40])
            rows.append({"address": r["address"], "kind": kind, "links": links, "content_starts": stop,
                         "names_prophet": "رسول الله" in head or "النبي" in head})
    return {"version": VERSION,
            "note": "Leads for review. A link is a surface form read between عن and the next عن or content word.",
            "kinds": dict(kinds.most_common()),
            "chain_lengths": {str(k): v for k, v in sorted(lengths.items())},
            "distinct_link_forms": len(names),
            "frequent_links": [{"form": k, "reports": v} for k, v in names.most_common(40)],
            "reports": rows}


def main():
    text = json.dumps(build(), ensure_ascii=False, indent=1) + "\n"
    if "--check" in sys.argv:
        if not OUT.exists() or OUT.read_text(encoding="utf-8") != text:
            raise SystemExit(f"{OUT} is stale")
    else:
        OUT.write_text(text, encoding="utf-8")
    d = json.loads(text)
    print(json.dumps({k: d[k] for k in ("kinds", "chain_lengths", "distinct_link_forms")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
