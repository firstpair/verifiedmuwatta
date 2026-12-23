#!/bin/bash
# Run a command in the local AnTT worker container over a fresh copy of the
# working tree. The container has no network. It builds its own Linux Lean
# objects under /work, apart from the Mac build in .lake.
#
#   scripts/worker.sh up                 create the container if absent
#   scripts/worker.sh sync               copy sources, registers and scripts in
#   scripts/worker.sh run COMMAND...     run COMMAND in /work/src
set -euo pipefail
cd "$(dirname "$0")/.."
name=${MUWATTA_WORKER:-muwatta-antt}
image=${MUWATTA_WORKER_IMAGE:-verifiedquran-antt:lean4.35.0-3237c14}
case ${1:-} in
up)
  docker inspect "$name" >/dev/null 2>&1 || docker run -d --name "$name" --platform linux/amd64 \
    --network none --cpus "${MUWATTA_WORKER_CPUS:-8}" --memory "${MUWATTA_WORKER_MEMORY:-14g}" \
    -v verifiedmuwatta-work:/work "$image" >/dev/null
  docker start "$name" >/dev/null
  docker exec -u 0 "$name" chown verifier:verifier /work;;
sync)
  COPYFILE_DISABLE=1 tar --no-xattrs -cf - --exclude .lake --exclude __pycache__ VerifiedMuwatta VerifiedMuwatta.lean \
    lakefile.toml lean-toolchain statements index scripts AnTT/worker AnTT/*.py AnTT/Notation.antt AnTT/translated AnTT/store |
    docker exec -i "$name" sh -c 'mkdir -p /work/src && cd /work/src && rm -rf VerifiedMuwatta statements scripts AnTT/worker AnTT/*.py AnTT/translated && tar -xf -';;
run)
  shift
  docker exec -w /work/src "$name" "$@";;
*) sed -n '2,9p' "$0"; exit 2;;
esac
