#!/usr/bin/env python3
"""Check statements/**/*.json against the built library and print one JSON
array of enriched rows.

Usage: python3 scripts/export.py > .lake/statements.json

Run `lake build` first. The registers are editorial inputs. Lean checks the
theorems. It does not check the reading of the text that a row describes.
"""

import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
KINDS = {"text", "link", "argument"}
SOURCE = "https://github.com/OpenITI/0200AH/blob/2ed08acc15faa3f8211023528b4d9732b4483db3/"
REQUIRED = ("theorem", "kind", "title", "source", "witness", "url", "note")


def statements():
    seen = set()
    for path in sorted((ROOT / "statements").rglob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, list):
            raise ValueError(f"{path} must contain an array")
        for i, row in enumerate(data, start=1):
            label = f"{path.relative_to(ROOT)} row {i}"
            for key in REQUIRED:
                if not isinstance(row.get(key), str) or not row[key].strip():
                    raise ValueError(f"{label} needs a nonempty {key}")
            if row["kind"] not in KINDS:
                raise ValueError(f"{label} has unknown kind {row['kind']!r}")
            if not row["url"].startswith(SOURCE):
                raise ValueError(f"{label} needs a link into the witness")
            name = row["theorem"]
            if any(c.isspace() for c in name) or name in seen:
                raise ValueError(f"{label} has malformed or duplicate theorem {name!r}")
            seen.add(name)
            yield {**row, "register": str(path.relative_to(ROOT))}


def built(names):
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "names"
        path.write_text("".join(n + "\n" for n in names), encoding="utf-8")
        proc = subprocess.run(
            ["lake", "env", "lean", "scripts/Export.lean"], cwd=ROOT,
            env={**os.environ, "VERIFIED_MUWATTA_NAMES": str(path)},
            stdout=subprocess.PIPE, encoding="utf-8",
        )
    if proc.returncode:
        sys.stderr.write(proc.stdout)
        raise SystemExit(proc.returncode)
    lines = [json.loads(x) for x in proc.stdout.splitlines()]
    return lines[:-1], set(lines[-1]["all"])


def main():
    rows = list(statements())
    names = [r["theorem"] for r in rows]
    records, everything = built(names)
    if [r["theorem"] for r in records] != names:
        raise SystemExit("Lean did not resolve every theorem by the exact name requested")
    out = [{**row, **{k: record[k] for k in ("module", "axioms", "start", "end")}} for row, record in zip(rows, records)]
    # Helper lemmas may stay unregistered only when a module says so by name.
    orphans = sorted(everything - set(names))
    if orphans:
        raise SystemExit(f"{len(orphans)} theorems have no statement row, such as {orphans[:5]}")
    json.dump(out, sys.stdout, ensure_ascii=False, indent=1)
    sys.stdout.write("\n")
    kinds = {}
    for r in out:
        kinds[r["kind"]] = kinds.get(r["kind"], 0) + 1
    print(json.dumps({"theorems": len(out), "kinds": kinds}), file=sys.stderr)


if __name__ == "__main__":
    main()
