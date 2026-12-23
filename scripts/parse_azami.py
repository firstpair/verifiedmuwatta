#!/usr/bin/env python3
"""Parse the OpenITI file of al-A'zami's edition of the Muwatta into addressed units.

Usage: python3 scripts/parse_azami.py [--check]

Witness: sources/openiti/muwatta/0179MalikIbnAnas.Muwatta.Shamela0028107-ara1.completed
(Muhammad Mustafa al-A'zami, Zayed Foundation, 2004; the transmission of Yahya
ibn Yahya; see sources/openiti/manifest.json). The original bytes are never changed.

The edition numbers everything in one sequence: book headings, chapter headings
and units of text all take a number, and a unit that is a hadith also carries a
second, hadith number ("4/ 1"). A unit's address here is that first number.
Text that stands under a heading with no number of its own is HEADING.uORDER.

Only the stretch between the editor's introduction and the editor's dictionary
of narrators is read. Removed from the text, and kept beside it with the token
they stood before:
  - OpenITI markup: line prefixes, page markers, milestone tags, stray HTML;
  - the edition's page marks "[ص: N]";
  - footnote calls "(N)" (the file does not carry the notes themselves);
  - manuscript folio marks such as "[ف: 4]" and "[ق: 50 - ب]";
  - the editor's Quran references such as "[البقرة 2: 187]".
The editor's square brackets around words are part of the edition's reading
and stay in the text. No letter is altered.

Writes index/azami/inventory.json and index/azami/units/NN.json (one file per
book heading). With --check, fails if they are stale.
"""
import hashlib
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "sources/openiti/muwatta/0179MalikIbnAnas.Muwatta.Shamela0028107-ara1.completed"
OUT = ROOT / "index/azami"
PARSER = "muwatta-azami-parse-v1"
WITNESS = "openiti-0179MalikIbnAnas.Muwatta.Shamela0028107-ara1"

MARKUP = re.compile(r"PageV\d+P\d+|ms\d+|</?span>")
PAGE = re.compile(r"\[ص: (\d+)\]")
MARKS = [
    ("note", re.compile(r"\(\d+\)")),
    ("quran", re.compile(r"\[[^\]\d:]+ \d+: ?\d+(?: ?- ?\d+)?\]")),
    ("folio", re.compile(r"\[[^\]\d:]{1,3}: ?\d+[^\]]*\]")),
]
ANY = re.compile("|".join(f"(?P<{k}>{p.pattern})" for k, p in MARKS))
NUMBER = re.compile(r"(\d+)(?:/ ?(\d+))? -")


def clean(line):
    """A witness line without OpenITI markup and page marks. Returns the text and the pages named."""
    line = MARKUP.sub(" ", line)
    pages = [int(n) for n in PAGE.findall(line)]
    return " ".join(PAGE.sub(" ", line).split()), pages


def unmark(text):
    """Text without the edition's marks, and the marks as (kind, string, tokens before it).

    Run on a whole paragraph, because the file wraps lines inside a mark."""
    out, marks, last = [], [], 0
    for m in ANY.finditer(text):
        out.append(text[last:m.start()])
        marks.append((m.lastgroup, m.group(0), len(" ".join(out).split())))
        last = m.end()
    out.append(text[last:])
    return " ".join(" ".join(out).split()), marks


def parse():
    raw = SRC.read_bytes()
    lines = raw.decode("utf-8").split("\n")
    editor = [i for i, l in enumerate(lines) if l.startswith("### |EDITOR|")]
    start = next(i for i, l in enumerate(lines) if l.startswith("### | ") and i > editor[0])
    end = next(i for i in editor if i > start)
    books, anomalies = [], []
    book = heading = unit = None
    page = None
    broken = False

    def close():
        nonlocal unit
        if unit:
            unit["end_line"] = unit.pop("_last") + 1
        unit = None

    def add(text, new_paragraph):
        if new_paragraph or not unit["paragraphs"]:
            unit["paragraphs"].append(text)
        else:
            unit["paragraphs"][-1] += " " + text

    for i in range(start, end):
        line = lines[i]
        if not line.strip():
            continue
        if line.startswith("### |"):
            level = 2 if line.startswith("### ||") else 1
            body, marks = unmark(clean(line.lstrip("#| "))[0])
            m = re.match(r"(\d+) -\s*(.*)", body)
            number, title = (int(m.group(1)), m.group(2)) if m else (None, body)
            if number is None and unit and unit["number"] and not unit["paragraphs"]:
                # The number is printed on the line before its heading.
                number = unit["number"]
                book["units"].remove(unit)
                unit = None
            close()
            h = {"number": number, "level": level, "title": title, "line": i + 1,
                 "marks": [{"kind": k, "mark": s} for k, s, _ in marks]}
            if level == 1:
                book = {"n": len(books) + 1, "number": number, "title": title, "line": i + 1,
                        "headings": [h], "units": []}
                books.append(book)
            else:
                book["headings"].append(h)
            heading = h
            heading["_loose"] = 0
            continue
        if line.startswith("# ") or line.startswith("~~"):
            bare_line = " ".join(MARKUP.sub(" ", line[2:]).split())
            m = NUMBER.fullmatch(bare_line) if line.startswith("# ") else None
            if m:
                close()
                n = int(m.group(1))
                unit = {"address": str(n), "number": n, "hadith": int(m.group(2)) if m.group(2) else None,
                        "under": heading["number"], "page": page, "start_line": i + 1, "_last": i,
                        "paragraphs": [], "marks": []}
                book["units"].append(unit)
                broken = False
                continue
            text, pages = clean(line[2:])
            only_page = bool(pages) and not text
            if unit is None:
                if pages:
                    page = pages[-1]
                if not text:
                    continue
                heading["_loose"] += 1
                unit = {"address": f"{heading['number'] or 0}.u{heading['_loose']}", "number": None, "hadith": None,
                        "under": heading["number"], "page": page, "start_line": i + 1, "_last": i,
                        "paragraphs": [], "marks": []}
                book["units"].append(unit)
            if pages:
                page = pages[-1]
                if not unit["paragraphs"] and only_page:
                    unit["page"] = page
            if unit["page"] is None:
                unit["page"] = page
            if not text:
                broken = broken or only_page
                continue
            add(text, line.startswith("# ") and not broken)
            unit["_last"] = i
            broken = False
            continue
        if MARKUP.sub("", line).strip():
            anomalies.append({"line": i + 1, "kind": "unread line", "text": line[:60]})
    close()

    seen = {}
    for b in books:
        for h in b["headings"]:
            h.pop("_loose")
            if h["number"] is not None:
                seen.setdefault(h["number"], []).append(("heading", h["line"]))
        for u in b["units"]:
            done = 0
            for k, p in enumerate(u["paragraphs"]):
                u["paragraphs"][k], marks = unmark(p)
                u["marks"] += [{"kind": kind, "mark": s, "before_token": done + at} for kind, s, at in marks]
                done += len(u["paragraphs"][k].split())
            u["paragraphs"] = [p for p in u["paragraphs"] if p]
            u["text"] = "\n".join(u["paragraphs"])
            u["tokens"] = len(u["text"].split())
            if u["number"] is not None:
                seen.setdefault(u["number"], []).append(("unit", u["start_line"]))
            if not u["paragraphs"]:
                anomalies.append({"line": u["start_line"], "kind": "number with no text", "address": u["address"]})
    top = max(seen)
    missing = [n for n in range(1, top + 1) if n not in seen]
    repeated = {str(n): v for n, v in seen.items() if len(v) > 1}
    if missing:
        anomalies.append({"kind": "numbers absent from the witness", "numbers": missing})
    if repeated:
        anomalies.append({"kind": "numbers used more than once", "numbers": repeated})
    return raw, books, anomalies, (start + 1, end)


def outputs():
    raw, books, anomalies, span = parse()
    units = [u for b in books for u in b["units"]]
    addresses = [u["address"] for u in units]
    dup = sorted({a for a in addresses if addresses.count(a) > 1})
    assert not dup, dup
    inventory = {
        "witness": WITNESS,
        "sha256": hashlib.sha256(raw).hexdigest(),
        "parser": PARSER,
        "lines_read": list(span),
        "address": "the edition's running number; text under a heading with no number of its own is HEADING.uORDER",
        "books": [{"n": b["n"], "number": b["number"], "title": b["title"], "line": b["line"],
                   "headings": b["headings"][1:], "marks": b["headings"][0]["marks"],
                   "units": len(b["units"]),
                   "hadith": sum(u["hadith"] is not None for u in b["units"]),
                   "tokens": sum(u["tokens"] for u in b["units"])} for b in books],
        "totals": {"books": len(books), "chapters": sum(len(b["headings"]) - 1 for b in books),
                   "units": len(units), "numbered": sum(u["number"] is not None for u in units),
                   "unnumbered": sum(u["number"] is None for u in units),
                   "hadith": sum(u["hadith"] is not None for u in units),
                   "tokens": sum(u["tokens"] for u in units),
                   "marks": {k: sum(m["kind"] == k for u in units for m in u["marks"]) for k in ("note", "folio", "quran")}},
        "anomalies": anomalies,
    }
    files = {OUT / "inventory.json": inventory}
    for b in books:
        files[OUT / "units" / f"{b['n']:02d}.json"] = {
            "book": b["n"], "number": b["number"], "title": b["title"],
            "units": [{k: u[k] for k in ("address", "number", "hadith", "under", "page", "start_line", "end_line",
                                         "tokens", "paragraphs", "marks")} for u in b["units"]]}
    return {p: json.dumps(v, ensure_ascii=False, indent=1) + "\n" for p, v in files.items()}, inventory


def main():
    check = "--check" in sys.argv
    files, inventory = outputs()
    for path, text in files.items():
        if check:
            if not path.exists() or path.read_text(encoding="utf-8") != text:
                raise SystemExit(f"{path} is stale")
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
    print(json.dumps({"totals": inventory["totals"], "anomalies": len(inventory["anomalies"]), "written": not check}))


if __name__ == "__main__":
    main()
