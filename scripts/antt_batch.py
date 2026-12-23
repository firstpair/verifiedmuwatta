#!/usr/bin/env python3
"""Translate one batch of built Lean modules to AnTT and check it with both
kernels at once.

Usage: python3 scripts/antt_batch.py LABEL MODULE [MODULE...]

The targets are every registered theorem of the named modules, read from
.lake/statements.json (written by scripts/export.py after `lake build`).
The batch is dumped from the compiled environment, translated, elaborated
once and then checked by `antt-core --kernel new` and `--kernel proved` as
two processes over the same read-only cache. A receipt and an archive are
kept under .lake/antt/LABEL. One JSON line goes to stdout.

Tools are found through four settings. The defaults are the layout of the
worker image built from AnTT/Dockerfile.
  ANTT_ROOT    the antt folder of Rattle revision 3237c14 (/opt/antt)
  ANTT_BIN     folder holding antt and antt-core (/usr/local/bin)
  ANTT_BRIDGE  folder holding bin/lean-to-antt, bin/lean-dump and
               overrides.dump (/opt/bridge)
  ANTT_WORKER  folder holding check_parallel.py and its four companions
               (AnTT/worker in this repository)
"""

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile

ROOT = Path(__file__).resolve().parents[1]
WORKER_FILES = ["check_parallel.py", "kernel_pair.py", "quoted_check.py", "lean_strings.py", "quote_project.py"]


def digest(path):
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


DEFAULTS = {"ANTT_ROOT": "/opt/antt", "ANTT_BIN": "/usr/local/bin", "ANTT_BRIDGE": "/opt/bridge",
            "ANTT_WORKER": str(ROOT / "AnTT/worker")}


def setting(name):
    value = Path(os.environ.get(name) or DEFAULTS[name])
    if not value.is_dir():
        raise SystemExit(f"Set {name} to an existing folder")
    return value.resolve()


def main():
    if len(sys.argv) < 3:
        raise SystemExit(__doc__)
    label, modules = sys.argv[1], sys.argv[2:]
    antt, bins, bridge, worker = map(setting, ["ANTT_ROOT", "ANTT_BIN", "ANTT_BRIDGE", "ANTT_WORKER"])
    rows = json.loads((ROOT / ".lake/statements.json").read_text(encoding="utf-8"))
    names = [r["theorem"] for r in rows if r["module"] in modules]
    if not names or {r["module"] for r in rows if r["module"] in modules} != set(modules):
        raise SystemExit("A module has no registered theorem")
    sysroot = subprocess.check_output(["lake", "env", "lean", "--print-prefix"], cwd=ROOT, text=True).strip()
    version = subprocess.check_output([sysroot + "/bin/lean", "--version"], text=True).strip()
    if "version 4.35.0," not in version:
        raise SystemExit("The translator needs Lean 4.35.0: " + version)
    # The batch depends on its modules and on everything of this library they import.
    sources, todo = {}, list(modules)
    while todo:
        rel = todo.pop().replace(".", "/") + ".lean"
        if rel in sources:
            continue
        sources[rel] = digest(ROOT / rel)
        for line in (ROOT / rel).read_text(encoding="utf-8").splitlines():
            if line.startswith("import VerifiedMuwatta"):
                todo.append(line.split()[1])
    sources = dict(sorted(sources.items()))
    tools = {
        "antt": digest(bins / "antt"), "antt-core": digest(bins / "antt-core"),
        "lean-to-antt": digest(bridge / "bin/lean-to-antt"), "lean-dump": digest(bridge / "bin/lean-dump"),
        "overrides.dump": digest(bridge / "overrides.dump"),
        **{f: digest(worker / f) for f in WORKER_FILES},
    }
    jobs = os.environ.get("JOBS", "2")
    env = {
        **os.environ,
        "PATH": f"{bins}:{bridge}/bin:{sysroot}/bin:" + os.environ["PATH"],
        "LEAN_SYSROOT": sysroot, "LEAN_PATH": str(ROOT / ".lake/build/lib/lean"),
        "TR_OV": str(bridge / "overrides.dump"), "TR_THREADS": jobs, "JOBS": jobs,
        "KERNEL_JOBS": os.environ.get("KERNEL_JOBS", "1"),
        "LEAN_STACK_SIZE_KB": "200000", "PYTHONDONTWRITEBYTECODE": "1",
    }
    base = ROOT / ".lake/antt" / label
    base.mkdir(parents=True, exist_ok=True)
    key = hashlib.sha256(json.dumps([modules, sources, names, version, tools], sort_keys=True).encode()).hexdigest()
    saved = base / "verified.json"
    if saved.exists() and not os.environ.get("ANTT_FRESH"):
        old = json.loads(saved.read_text())
        if old.get("key") == key and digest(base / old["archive"]) == old["sha256"]:
            print(json.dumps({"label": label, "items": old["items"], "targets": len(names), "reused": True}))
            return
    for stale in base.glob("attempt-*"):
        shutil.rmtree(stale) if stale.is_dir() else stale.unlink()
    work = Path(tempfile.mkdtemp(prefix="attempt-", dir=base))
    started = time.monotonic()
    timings = {}

    def run(args, log):
        t = time.monotonic()
        with (work / log).open("w") as out:
            p = subprocess.run([str(a) for a in args], env=env, cwd=work, stdout=out, stderr=subprocess.STDOUT)
        timings[log] = round(time.monotonic() - t, 1)
        if p.returncode:
            tail = (work / log).read_text(errors="replace")[-3000:]
            raise SystemExit(f"{args[0]} exited {p.returncode}. See {work / log}\n{tail}")

    (work / "names").write_text("".join(n + "\n" for n in names))
    run(["lean-dump", "lean.dump", *[x for m in modules for x in ("-i", m)], "-f", "names"], "dump.log")
    (work / "out").mkdir()
    run(["lean-to-antt", "run", "lean.dump", "out", antt / "mathlib/tools/translate/base", *names], "translation.log")
    run([sys.executable, worker / "check_parallel.py", work, antt, *names], "check.log")

    kernels = json.loads((work / "kernels.json").read_text())
    if set(kernels["kernels"]) != {"new", "proved"}:
        raise SystemExit("Both kernel records are required")
    if not kernels["parallel"] and not kernels.get("serial_reason"):
        raise SystemExit("The kernels ran in turn and no reason is recorded")
    a, b = (kernels["kernels"][k] for k in ("new", "proved"))
    if kernels["parallel"] and max(a["start"], b["start"]) >= min(a["end"], b["end"]):
        raise SystemExit("The kernel runs did not overlap")
    if a["items"] != b["items"] or a.get("exit", 0) or b.get("exit", 0):
        raise SystemExit("The kernels disagree or one failed")
    verdict = (work / "check.log").read_text().splitlines()[-1]
    if not verdict.startswith("PASSED:") or (work / "left-out.tsv").stat().st_size:
        raise SystemExit(f"Incomplete check at {work}: {verdict}")
    extensions = json.loads((work / "tree/antt-project.json").read_text())["native-extensions"]
    axioms = {}
    for name in names:
        last = (work / "statements" / (name + ".txt")).read_text(errors="replace").strip().splitlines()[-1]
        if "axioms: " not in last:
            raise SystemExit("No kernel report for " + name)
        axioms[name] = last.split("axioms: ")[-1]
    (work / "axioms.json").write_text(json.dumps(axioms, ensure_ascii=False, indent=1) + "\n")
    archive = base / (work.name + ".zip")
    with zipfile.ZipFile(archive, "x", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for rel in ["names", "dump.log", "translation.log", "check.log", "left-out.tsv", "axioms.json",
                    "kernels.json", "tree", "statements", "out", "new-kernel"]:
            f = work / rel
            for p in ([f] if f.is_file() else sorted(f.rglob("*"))):
                if p.is_file():
                    z.write(p, p.relative_to(work))
    receipt = {
        "key": key, "label": label, "modules": modules, "sources": sources, "targets": names,
        "lean": version, "tools": tools, "extensions": extensions, "kernels": kernels,
        "items": a["items"], "verdict": verdict, "axioms": sorted(set(axioms.values())),
        "archive": archive.name, "sha256": digest(archive),
        "seconds": round(time.monotonic() - started, 1), "timings": timings,
    }
    (base / "verified.json").write_text(json.dumps(receipt, ensure_ascii=False, indent=1) + "\n")
    shutil.rmtree(work)
    print(json.dumps({k: receipt[k] for k in ("label", "items", "verdict", "seconds", "extensions", "axioms")}
                     | {"targets": len(names), "parallel": kernels["parallel"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
