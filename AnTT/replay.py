#!/usr/bin/env python3
"""Rebuild one published batch and check it again with both AnTT kernels.

Usage: python3 AnTT/replay.py LABEL [--dir DIR] [--antt-root /opt/antt]
       python3 AnTT/replay.py --all [--jobs N] > replay.jsonl

Needs antt and antt-core from Rattle revision 3237c14 on PATH, on Linux.
The batch's AnTT project is written out from AnTT/store exactly as it was
checked. `antt check` elaborates it once into an empty cache. The cache is
then made read-only and `antt-core --kernel new` and `--kernel proved` run
as two processes at the same time. Both must pass and report the item count
recorded in the batch manifest. One JSON line per batch goes to stdout.
"""

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
LIMITS = ["--memory-limit", "8GiB", "--step-limit", "500000000"]


def replay(label, folder, antt_root, source="batches"):
    manifest = json.loads((HERE / source / (label + ".json")).read_text())
    work = Path(folder) if folder else Path(tempfile.mkdtemp(prefix=f"verifiedmuwatta-{label}-"))
    if any(work.iterdir()) if work.exists() else False:
        raise SystemExit(f"{work} is not empty")
    for rel, h in manifest["files"].items():
        data = (HERE / "store" / h[:2] / h).read_bytes()
        if hashlib.sha256(data).hexdigest() != h:
            raise SystemExit(f"Stored file {h} is damaged")
        if rel == "antt-project.json" and antt_root:
            project = json.loads(data)
            project["mounts"] = {k: v.replace("/opt/antt", str(antt_root)) for k, v in project["mounts"].items()}
            data = json.dumps(project).encode()
        (work / rel).parent.mkdir(parents=True, exist_ok=True)
        (work / rel).write_bytes(data)
    record = check(label, work, manifest)
    if not folder:
        shutil.rmtree(work)
    return record


def check(label, work, manifest, expect_items=True):
    """Elaborate the project in work once, freeze the cache, and run both
    kernels on it at the same time."""
    cache = work / "cache"
    cache.mkdir()
    env = {**os.environ, "ANTT_CACHE_DIR": str(cache), "TERM": "dumb"}
    started = time.time()
    p = subprocess.run(["antt", "check", "-j", "2", *LIMITS, "src"], cwd=work, env=env, capture_output=True, text=True)
    if p.returncode:
        raise SystemExit(f"{label}: antt check exited {p.returncode}\n{(p.stdout + p.stderr)[-2000:]}")
    for path in [cache, *cache.rglob("*")]:
        path.chmod(path.stat().st_mode & ~0o222)
    allowed = ",".join(manifest["allowed_axioms"])

    def kernel(name):
        t = time.time()
        r = subprocess.run(["antt-core", "--kernel", name, "-j", "1", *LIMITS, "--arena-nodes", "1073741823",
                            "--allow-native-ext", ",".join(manifest["extensions"]), "--allow-axioms", allowed, str(cache)],
                           capture_output=True, text=True)
        counts = re.findall(r"(?m)^checked: (\d+) items?$", r.stdout)
        passed = r.returncode == 0 and r.stdout.rstrip().endswith("passed") and len(counts) == 1
        return {"exit": r.returncode, "passed": passed, "items": int(counts[0]) if counts else 0,
                "start": t, "end": time.time(), "tail": "" if passed else r.stdout[-800:]}

    try:
        with ThreadPoolExecutor(2) as pool:
            a, b = pool.map(kernel, ["new", "proved"])
    finally:
        for path in [cache, *cache.rglob("*")]:
            path.chmod(path.stat().st_mode | 0o200)
    overlap = max(a["start"], b["start"]) < min(a["end"], b["end"])
    ok = a["passed"] and b["passed"] and overlap and a["items"] == b["items"] and (not expect_items or a["items"] == manifest["items"])
    record = {"label": label, "targets": len(manifest["targets"]), "items": a["items"], "expected": manifest["items"],
              "new": a["passed"], "proved": b["passed"], "parallel": overlap, "passed": ok,
              "seconds": round(time.time() - started, 1)}
    if not ok:
        record["detail"] = (a["tail"] + b["tail"])[-1200:]
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("label", nargs="?")
    parser.add_argument("--all", action="store_true")
    parser.add_argument("--jobs", type=int, default=2)
    parser.add_argument("--dir")
    parser.add_argument("--antt-root")
    parser.add_argument("--translated", action="store_true", help="replay the translator's own output instead")
    opts = parser.parse_args()
    source = "translated" if opts.translated else "batches"
    if opts.all == bool(opts.label):
        parser.error("Name one batch or pass --all")
    labels = sorted(p.stem for p in (HERE / source).glob("*.json") if p.stem not in ("theorems", "summary")) if opts.all else [opts.label]
    failed = 0
    with ThreadPoolExecutor(opts.jobs if opts.all else 1) as pool:
        for record in pool.map(lambda x: replay(x, None if opts.all else opts.dir, opts.antt_root, source), labels):
            failed += not record["passed"]
            print(json.dumps(record), flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
