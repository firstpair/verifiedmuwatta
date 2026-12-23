#!/usr/bin/env python3
"""Gather the passed batches under .lake/antt into the published AnTT folder.

Usage: python3 AnTT/collect.py

Run where the batches were checked. For every batch with a receipt it stores
the exact AnTT project the kernels read, file by file under AnTT/store, named
by SHA-256 so files shared between batches are kept once. Each batch gets a
manifest under AnTT/batches listing its files, inputs, tools, kernel counts
and the axioms each target reports. AnTT/theorems.json maps every Lean name
to its batch, its AnTT file and line, and the readable source beside it.

The readable files (reading/src/*.antt.in) hold the same declarations with
the Arabic written out. The stock files (src/*.antt) are what the kernels
checked. Stock AnTT refuses right-to-left letters in its input, so there the
same strings are spelled as scalar escapes.
"""

import hashlib
import json
from pathlib import Path
import re
import zipfile

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "AnTT"


def locate(text, name):
    """Find the declaration of a Lean name. The translator keeps the full
    name with hyphens, or a shorter tail of it where that is unambiguous in
    the module. Return the symbol used and its line, or None."""
    parts = name.split(".")
    # The translator writes a theorem whose own name is all capitals and digits in lower case.
    spellings = [parts] + ([parts[:-1] + [parts[-1].lower()]] if parts[-1] != parts[-1].lower() else [])
    for parts, i in [(p, i) for p in spellings for i in range(len(p))]:
        symbol = "-".join(parts[i:])
        found = re.findall(r"(?m)^(?:abbrev )?pub " + re.escape(symbol) + r" :", text)
        if len(found) == 1:
            start = re.search(r"(?m)^(?:abbrev )?pub " + re.escape(symbol) + r" :", text).start()
            return symbol, text.count("\n", 0, start) + 1
        if found:
            return None
    return None


def main():
    store = OUT / "store"
    batches = OUT / "translated"
    store.mkdir(parents=True, exist_ok=True)
    batches.mkdir(exist_ok=True)
    theorems, totals = {}, {"batches": 0, "targets": 0, "items": 0}
    for receipt_path in sorted((ROOT / ".lake/antt").glob("*/verified.json")):
        receipt = json.loads(receipt_path.read_text())
        archive = receipt_path.parent / receipt["archive"]
        data = archive.read_bytes()
        if hashlib.sha256(data).hexdigest() != receipt["sha256"]:
            raise SystemExit(f"{archive} differs from its receipt")
        files, texts = {}, {}
        with zipfile.ZipFile(archive) as z:
            axioms = json.loads(z.read("axioms.json"))
            for info in z.infolist():
                if not info.filename.startswith("tree/") or info.is_dir():
                    continue
                body = z.read(info)
                h = hashlib.sha256(body).hexdigest()
                path = store / h[:2] / h
                if not path.exists():
                    path.parent.mkdir(exist_ok=True)
                    path.write_bytes(body)
                rel = info.filename.removeprefix("tree/")
                files[rel] = h
                texts[rel] = body
        if set(axioms) != set(receipt["targets"]):
            raise SystemExit(f"{receipt['label']}: axiom report does not match the targets")
        for name in receipt["targets"]:
            module = next(m for m in receipt["modules"] if (ROOT / (m.replace(".", "/") + ".lean")).is_file()
                          and re.search(r"(?m)^theorem " + re.escape(name.rsplit(".", 1)[1]) + r"\b",
                                        (ROOT / (m.replace(".", "/") + ".lean")).read_text(encoding="utf-8")))
            stock = "src/" + module.replace(".", "/") + ".antt"
            reading = "reading/" + stock + ".in"
            found = locate(texts[stock].decode("utf-8"), name)
            if found is None:
                raise SystemExit(f"{name} is missing from {stock}")
            entry = {"batch": receipt["label"], "symbol": found[0], "file": stock, "line": found[1],
                     "axioms": json.loads(axioms[name]) if axioms[name].startswith('"') else axioms[name]}
            if reading in texts:
                again = locate(texts[reading].decode("utf-8"), name)
                if again is None or again[0] != found[0]:
                    raise SystemExit(f"{name} differs between {stock} and {reading}")
                entry["reading"] = reading
                entry["reading_line"] = again[1]
            if name in theorems:
                raise SystemExit(f"{name} is in two batches")
            theorems[name] = entry
        kernels = receipt["kernels"]
        manifest = {
            "label": receipt["label"], "modules": receipt["modules"], "targets": receipt["targets"],
            "sources": receipt["sources"], "lean": receipt["lean"], "tools": receipt["tools"],
            "extensions": receipt["extensions"], "allowed_axioms": json.loads(texts["antt-project.json"])["axioms"],
            "items": receipt["items"], "parallel": kernels["parallel"],
            "kernels": {k: {"items": v["items"], "modules": v["modules"], "exit": v.get("exit", 0),
                            "threads": v.get("threads")} for k, v in kernels["kernels"].items()},
            "cache_sha256": kernels.get("cache_sha256"), "verdict": receipt["verdict"].split(" The axioms")[0],
            "archive_sha256": receipt["sha256"], "files": dict(sorted(files.items())),
        }
        (batches / (receipt["label"] + ".json")).write_text(json.dumps(manifest, ensure_ascii=False, indent=1) + "\n")
        totals["batches"] += 1
        totals["targets"] += len(receipt["targets"])
        totals["items"] += receipt["items"]
    (OUT / "translated" / "theorems.json").write_text(json.dumps(dict(sorted(theorems.items())), ensure_ascii=False, indent=0) + "\n")
    by_axioms = {}
    for t in theorems.values():
        key = t["axioms"] if isinstance(t["axioms"], str) else json.dumps(t["axioms"])
        by_axioms[key] = by_axioms.get(key, 0) + 1
    summary = {**totals, "store_files": sum(1 for _ in store.glob("*/*")), "by_axioms": by_axioms}
    (OUT / "translated" / "summary.json").write_text(json.dumps(summary, indent=1) + "\n")
    print(json.dumps(summary))


if __name__ == "__main__":
    main()
