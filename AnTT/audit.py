#!/usr/bin/env python3
"""Audit the published AnTT folder without running a kernel.

Usage: python3 AnTT/audit.py

Checks that
  - every stored file matches the SHA-256 it is named by,
  - every batch records both kernels passing with equal item counts, run at
    the same time, and the Lean sources it was translated from are the
    files in this checkout,
  - the registered theorems and the AnTT index name exactly the same set,
  - for every report, the strings in the exact AnTT input the kernels read
    decode to the witness's tokens, in order, and the readable source holds
    the same tokens written out. Marks are compared scalar by scalar,
  - every readable file is the kernels' input with the scalar escapes inside
    string literals decoded, and nothing else changed,
  - for every theorem, the companion module the kernels checked holds the
    translator's own statement, byte for byte as in AnTT/translated, proved
    by the short theorem.
To check the proofs themselves, replay a batch with AnTT/replay.py.
"""

import hashlib
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import build_azami  # noqa: E402
import build_lean  # noqa: E402

STRING = re.compile(r'"((?:[^"\\]|\\.)*)"')


def decode(literal):
    def one(m):
        if m[1]:
            return chr(int(m[1], 16))
        return {"n": "\n", "t": "\t", "r": "\r", "0": "\0", '"': '"', "\\": "\\"}[m[2]]
    return re.sub(r"\\u\{([0-9a-fA-F]+)\}|\\(.)", one, literal)


def decode_escapes(literal):
    return re.sub(r"\\u\{([0-9a-fA-F]+)\}", lambda m: chr(int(m[1], 16)), literal)


def declaration(lines, line):
    end = line - 1
    while end < len(lines) and lines[end].strip():
        end += 1
    return "\n".join(lines[line - 1:end])


def main():
    here = ROOT / "AnTT"
    store = here / "store"
    for path in store.glob("*/*"):
        if hashlib.sha256(path.read_bytes()).hexdigest() != path.name:
            raise SystemExit(f"Damaged stored file {path}")
    batches = {p.stem: json.loads(p.read_text()) for p in (here / "batches").glob("*.json")}
    theorems = json.loads((here / "theorems.json").read_text())
    registered = set()
    for path in (ROOT / "statements").rglob("*.json"):
        registered |= {r["theorem"] for r in json.loads(path.read_text(encoding="utf-8"))}
    if registered != set(theorems):
        raise SystemExit(f"Registers and AnTT index differ: {sorted(registered ^ set(theorems))[:5]}")
    targets = 0
    for label, b in batches.items():
        k = b["kernels"]
        if set(k) != {"new", "proved"} or not b["parallel"] or any(v["exit"] for v in k.values()):
            raise SystemExit(f"{label}: both kernels must pass, run together")
        if k["new"]["items"] != k["proved"]["items"] or k["new"]["items"] != b["items"] or not b["verdict"].startswith("PASSED"):
            raise SystemExit(f"{label}: kernel counts differ")
        for rel, h in b["sources"].items():
            if hashlib.sha256((ROOT / rel).read_bytes()).hexdigest() != h:
                raise SystemExit(f"{label}: {rel} changed since it was translated")
        if any(theorems[t]["batch"] != label for t in b["targets"]):
            raise SystemExit(f"{label}: target listed under another batch")
        targets += len(b["targets"])
    if targets != len(theorems):
        raise SystemExit("A theorem is in no batch or in two")

    def text(label, rel):
        h = batches[label]["files"][rel]
        return (store / h[:2] / h).read_text(encoding="utf-8").split("\n")

    for label, b in batches.items():
        for rel, h in b["files"].items():
            if rel.startswith("reading/"):
                exact = "\n".join(text(label, rel.removeprefix("reading/").removesuffix(".in")))
                if STRING.sub(lambda m: '"' + decode_escapes(m[1]) + '"', exact) != "\n".join(text(label, rel)):
                    raise SystemExit(f"{label}: {rel} is not the checked input with its escapes decoded")
    stock_index = json.loads((here / "translated" / "theorems.json").read_text())
    stock_batches, companions = {}, {}
    for name, entry in theorems.items():
        old = stock_index[name]
        if old["batch"] not in stock_batches:
            stock_batches[old["batch"]] = json.loads((here / "translated" / (old["batch"] + ".json")).read_text())
        h = stock_batches[old["batch"]]["files"][old["file"]]
        if h not in companions:
            companions.clear()
            companions[h] = ((store / h[:2] / h).read_text(encoding="utf-8").split("\n"),
                             "\n".join(text(entry["batch"], entry["translated"])) + "\n")
        lines, companion = companions[h]
        kept = []
        for row in declaration(lines, old["line"]).split("\n"):
            if row.startswith(old["symbol"] + " ") or row.startswith("unfolding "):
                break
            kept.append(row)
        statement = "\n".join(kept)
        if not statement.startswith("pub " + old["symbol"] + " ") or statement + "\n" + entry["symbol"] + " = " + entry["symbol"] + "′\n" not in companion:
            raise SystemExit(f"{name}: the companion does not prove the translator's statement")
    verses = 0
    for path in sorted((ROOT / "index/books").glob("*.json")):
        book = json.loads(path.read_text(encoding="utf-8"))
        label = f"B{book['book']:02d}"
        any_entry = theorems[f"Muwatta.{label}.count"]
        stock, reading = text(label, any_entry["file"]), text(label, any_entry["reading"])
        for report in book["reports"]:
            entry = theorems[f"Muwatta.{label}.{build_lean.ident(report['address'])}_text"]
            want = " ".join(report["paragraphs"]).split()
            exact = declaration(stock, entry["line"])
            statement = exact.split("\n" + entry["symbol"] + " =")[0]
            got = [decode(x) for x in STRING.findall(statement)]
            if got != want:
                raise SystemExit(f"{entry['symbol']}: the checked input does not spell the witness's tokens")
            if any(ord(c) > 0x7F for c in statement if c not in "≡◌→α⦃⦄×ℕ"):
                raise SystemExit(f"{entry['symbol']}: unexpected characters in the checked input")
            readable = declaration(reading, entry["reading_line"]).split("\n" + entry["symbol"] + " =")[0]
            # In the readable source only a quotation mark or a backslash inside a token is escaped.
            if [re.sub(r'\\(["\\])', r"\1", x) for x in STRING.findall(readable)] != want:
                raise SystemExit(f"{entry['symbol']}: the readable source differs from the witness")
            verses += 1
    units = 0
    for path in sorted((ROOT / "index/azami/units").glob("*.json")):
        book = json.loads(path.read_text(encoding="utf-8"))
        label = f"Azami.K{book['book']:02d}"
        any_entry = theorems[f"Muwatta.{label}.count"]
        stock, reading = text(label, any_entry["file"]), text(label, any_entry["reading"])
        for unit in book["units"]:
            entry = theorems[f"Muwatta.{label}.{build_azami.ident(unit['address'])}_text"]
            want = " ".join(unit["paragraphs"]).split()
            exact = declaration(stock, entry["line"])
            statement = exact.split("\n" + entry["symbol"] + " =")[0]
            if [decode(x) for x in STRING.findall(statement)] != want:
                raise SystemExit(f"{entry['symbol']}: the checked input does not spell the witness's tokens")
            if any(ord(c) > 0x7F for c in statement if c not in "≡◌→α⦃⦄×ℕ"):
                raise SystemExit(f"{entry['symbol']}: unexpected characters in the checked input")
            readable = declaration(reading, entry["reading_line"]).split("\n" + entry["symbol"] + " =")[0]
            if [re.sub(r'\\(["\\])', r"\1", x) for x in STRING.findall(readable)] != want:
                raise SystemExit(f"{entry['symbol']}: the readable source differs from the witness")
            units += 1
    print(json.dumps({"azami_units_spelled_as_witness": units, "batches": len(batches), "theorems": len(theorems), "stored_files": sum(1 for _ in store.glob('*/*')),
                      "reports_spelled_as_witness": verses, "statements_matched_to_translator": len(theorems), "items_per_kernel": sum(b["items"] for b in batches.values())}))


if __name__ == "__main__":
    main()
