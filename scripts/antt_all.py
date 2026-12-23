#!/usr/bin/env python3
"""Run every registered module through scripts/antt_batch.py, one batch per
module, and write one JSON line per batch.

Usage: python3 scripts/antt_all.py [--jobs N] [MODULE_PREFIX...] > replay.jsonl

A batch whose sources, targets and tools match its saved receipt is reused
after its archive digest is checked. A failed batch is reported on stderr and
in the last line, and the others still run. Each batch runs two kernel
processes, so N batches need about 2N processors.
"""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jobs", type=int, default=3)
    parser.add_argument("prefix", nargs="*")
    opts = parser.parse_args()
    rows = json.loads((ROOT / ".lake/statements.json").read_text(encoding="utf-8"))
    modules = sorted({r["module"] for r in rows})
    if opts.prefix:
        modules = [m for m in modules if any(m.startswith(p) for p in opts.prefix)]
    expected = {m: sum(r["module"] == m for r in rows) for m in modules}
    started = time.monotonic()

    def one(module):
        label = module.removeprefix("VerifiedMuwatta.").replace("Text.", "")
        p = subprocess.run([sys.executable, str(ROOT / "scripts/antt_batch.py"), label, module],
                           capture_output=True, text=True)
        line = p.stdout.strip().splitlines()[-1] if p.stdout.strip() else ""
        if p.returncode or not line.startswith("{"):
            return {"label": label, "module": module, "failed": (p.stdout + p.stderr)[-1500:]}
        return {**json.loads(line), "module": module}

    failed, targets = [], 0
    with ThreadPoolExecutor(opts.jobs) as pool:
        for record in pool.map(one, modules):
            if "failed" in record:
                failed.append(record["module"])
                print(json.dumps(record, ensure_ascii=False), file=sys.stderr, flush=True)
                continue
            if record["targets"] != expected[record["module"]]:
                failed.append(record["module"])
                continue
            targets += record["targets"]
            print(json.dumps(record, ensure_ascii=False), flush=True)
    summary = {"batches": len(modules), "passed": len(modules) - len(failed), "targets": targets,
               "registered": len(rows) if not opts.prefix else sum(expected.values()),
               "failed": failed, "seconds": round(time.monotonic() - started, 1)}
    print(json.dumps({"summary": summary}), flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
