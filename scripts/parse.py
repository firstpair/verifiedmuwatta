#!/usr/bin/env python3
"""Parse the OpenITI file of Malik's Muwatta into addressed reports.

Usage: python3 scripts/parse.py [--check]

Witness: sources/openiti/muwatta/0179MalikIbnAnas.Muwatta.Shamela0001699-ara1.completed
(the transmission of Yahya ibn Yahya; see sources/openiti/manifest.json).
The original bytes are never changed. Each report keeps the line range it came
from, and its text is the witness text with only OpenITI's own markup removed:
line prefixes, page markers and milestone tags. No letter is altered.

Writes index/inventory.json (books, chapters, counts, anomalies) and
index/books/NN.json (reports). With --check, fails if they are stale.
"""
import hashlib
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "sources/openiti/muwatta/0179MalikIbnAnas.Muwatta.Shamela0001699-ara1.completed"
OUT = ROOT / "index"
PARSER = "muwatta-parse-v1"

PAGE = re.compile(r"PageV(\d+)P(\d+)")
SHAMELA_PAGE = re.compile(r"\[ص: (\d+)\]")
MILESTONE = re.compile(r"ms\d+")
NUMBER = re.compile(r"(\d+) -")


def clean(line):
    """A witness line without OpenITI markup. Returns the text and the pages it names."""
    pages = [(int(v), int(p)) for v, p in PAGE.findall(line) if (v, p) != ("00", "000")]
    text = PAGE.sub(" ", line)
    text = SHAMELA_PAGE.sub(" ", text)
    text = MILESTONE.sub(" ", text)
    return " ".join(text.split()), pages


def parse():
    raw = SRC.read_bytes()
    lines = raw.decode("utf-8").split("\n")
    start = next(i for i, l in enumerate(lines) if l.startswith("#META#Header#End#")) + 1
    books, anomalies = [], []
    book = chapter = report = None
    page = None
    broken = False  # the last line was only a page break, so the paragraph goes on

    def close():
        nonlocal report
        if report:
            report["paragraphs"] = [p for p in report["paragraphs"] if p]
            report["end_line"] = report.pop("_last") + 1
        report = None

    for i in range(start, len(lines)):
        line = lines[i]
        if not line.strip():
            continue
        if line.startswith("### | "):
            close()
            title = line[6:].strip()
            m = re.match(r"(\d+) - (.*)", title)
            book = {"n": int(m.group(1)), "title": m.group(2), "line": i + 1, "chapters": [], "reports": [], "loose": []}
            books.append(book)
            chapter = None
            continue
        if line.startswith("### || "):
            close()
            chapter = {"n": len(book["chapters"]) + 1, "title": line[7:].strip(), "line": i + 1}
            book["chapters"].append(chapter)
            continue
        if line.startswith("### "):
            anomalies.append({"line": i + 1, "kind": "unread heading", "text": line[:60]})
            continue
        if line.startswith("# ") or line.startswith("~~"):
            text, pages = clean(line[2:])
            if pages:
                page = {"volume": pages[-1][0], "page": pages[-1][1]}
            m = NUMBER.fullmatch(text) if line.startswith("# ") else None
            if m:
                close()
                report = {"number": int(m.group(1)), "chapter": chapter["n"] if chapter else None, "page": page,
                          "start_line": i + 1, "_last": i, "paragraphs": []}
                book["reports"].append(report)
                broken = False
                continue
            if report is None:
                # Text under a chapter heading with no printed number: mostly Malik's own rulings.
                if not text:
                    continue
                report = {"number": None, "chapter": chapter["n"] if chapter else None, "page": page,
                          "start_line": i + 1, "_last": i, "paragraphs": []}
                book["reports"].append(report)
            if report["page"] is None and page:
                report["page"] = page
            if not text:
                broken = broken or SHAMELA_PAGE.search(line) is not None
                continue
            if (line.startswith("# ") and not broken) or not report["paragraphs"]:
                report["paragraphs"].append(text)
            else:
                report["paragraphs"][-1] += " " + text
            report["_last"] = i
            broken = False
            continue
        anomalies.append({"line": i + 1, "kind": "unread line", "text": line[:60]})
    close()

    for b in books:
        seen, loose = {}, {}
        for k, r in enumerate(b["reports"]):
            if r["number"] is not None:
                seen.setdefault(r["number"], []).append(k)
        for k, r in enumerate(b["reports"]):
            if r["number"] is None:
                # Unnumbered text is addressed by its chapter and its order there.
                key = r["chapter"] or 0
                loose[key] = loose.get(key, 0) + 1
                r["address"] = f"{b['n']}.c{key}.u{loose[key]}"
            else:
                twins = seen[r["number"]]
                # The printed number repeats in a few places. The address adds a letter there.
                suffix = "" if len(twins) == 1 else "abcdefgh"[twins.index(k)]
                r["address"] = f"{b['n']}.{r['number']}{suffix}"
            r["text"] = "\n".join(r["paragraphs"])
            r["tokens"] = len(r["text"].split())
            if not r["paragraphs"]:
                anomalies.append({"line": r["start_line"], "kind": "number with no text", "address": r["address"]})
        nums = [r["number"] for r in b["reports"] if r["number"] is not None]
        missing = [n for n in range(1, max(nums) + 1) if n not in nums] if nums else []
        repeated = sorted({n for n in nums if nums.count(n) > 1})
        if missing:
            anomalies.append({"book": b["n"], "kind": "numbers absent from the witness", "numbers": missing})
        if repeated:
            anomalies.append({"book": b["n"], "kind": "numbers printed more than once", "numbers": repeated})
    return raw, books, anomalies


def outputs():
    raw, books, anomalies = parse()
    addresses = [r["address"] for b in books for r in b["reports"]]
    assert len(addresses) == len(set(addresses))
    inventory = {
        "witness": "openiti-0179MalikIbnAnas.Muwatta.Shamela0001699-ara1",
        "sha256": hashlib.sha256(raw).hexdigest(),
        "parser": PARSER,
        "address": "book.number as printed, with a letter where the witness prints a number more than once; unnumbered text is book.cCHAPTER.uORDER",
        "books": [{"n": b["n"], "title": b["title"], "line": b["line"], "chapters": b["chapters"],
                   "reports": sum(r["number"] is not None for r in b["reports"]),
                   "unnumbered": sum(r["number"] is None for r in b["reports"]),
                   "tokens": sum(r["tokens"] for r in b["reports"])} for b in books],
        "totals": {"books": len(books), "chapters": sum(len(b["chapters"]) for b in books),
                   "reports": sum(r["number"] is not None for b in books for r in b["reports"]),
                   "unnumbered": sum(r["number"] is None for b in books for r in b["reports"]),
                   "tokens": sum(r["tokens"] for b in books for r in b["reports"])},
        "anomalies": anomalies,
    }
    files = {OUT / "inventory.json": inventory}
    for b in books:
        files[OUT / "books" / f"{b['n']:02d}.json"] = {
            "book": b["n"], "title": b["title"],
            "reports": [{k: r[k] for k in ("address", "number", "chapter", "page", "start_line", "end_line", "tokens", "paragraphs")}
                        for r in b["reports"]]}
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
