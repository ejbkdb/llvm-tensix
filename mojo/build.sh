#!/usr/bin/env bash
# Build Mojo from source, with or without this project's LLVM patches.
#   mojo/build.sh base   [bazel args...]   Mojo as Modular ships it
#   mojo/build.sh patched [bazel args...]  the same, with mojo/patches/*.patch added to its LLVM patch list
# Default bazel args: build //Mojo:mojo
# CLEAN=1 starts from an empty output folder and no disk cache, so nothing is reused except downloads.
# CLEAN=2 goes on in the folder of the last CLEAN=1 build, to run or test what it built.
# CPUS, MEM, JOBS set the limits. Everything is written under work/mojo. Needs the network for downloads.
# This does not go through dev.sh, because dev.sh does not mount work/mojo.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
. "$HERE/../pins.env"  # MOJO_COMMIT
VARIANT=${1:-}; shift || true
case "$VARIANT" in base|patched) ;; *) sed -n '2,9p' "$0" | sed 's/^# \{0,1\}//'; exit 2 ;; esac
[ $# -gt 0 ] || set -- build //Mojo:mojo
CPUS=${CPUS:-48}; MEM=${MEM:-26g}; JOBS=${JOBS:-32}; CLEAN=${CLEAN:-0}

ROOT="$(dirname "$(git -C "$HERE" rev-parse --path-format=absolute --git-common-dir)")"
W="$ROOT/work/mojo"
mkdir -p "$W/home" "$W/logs" "$W/downloads"
# The image does not know this user ID. Mojo's test_pwd looks it up, so give the container an entry for it.
{ echo "root:x:0:0:root:/root:/bin/bash"; echo "builder:x:$(id -u):$(id -g)::$W/home:/bin/bash"; } > "$W/passwd"

# Detached under a fixed name: it survives the loss of this shell, and a second build cannot start in the same source
# tree. After an interruption, `docker wait ttllvm-J1-mojo` picks it up again. Progress is in work/mojo/logs.
NAME=ttllvm-J1-mojo
if [ "$(docker inspect -f '{{.State.Running}}' "$NAME" 2>/dev/null)" = false ]; then docker rm "$NAME" >/dev/null; fi
docker run -d --init --name "$NAME" \
  --cpus "$CPUS" --memory "$MEM" --memory-swap "$MEM" --user "$(id -u):$(id -g)" \
  -v "$W:$W" -v "$HERE:$HERE:ro" -v "$W/passwd:/etc/passwd:ro" -w "$W" \
  -e W="$W" -e HERE="$HERE" -e MOJO_COMMIT="$MOJO_COMMIT" -e VARIANT="$VARIANT" -e CLEAN="$CLEAN" \
  -e CPUS="$CPUS" -e JOBS="$JOBS" -e HOME="$W/home" -e USER=builder \
  tt-llvm-dev:latest "$HERE/in-container.sh" "$@" >/dev/null
docker logs -f "$NAME" 2>&1 || true
RC=$(docker wait "$NAME"); docker rm "$NAME" >/dev/null
exit "$RC"
