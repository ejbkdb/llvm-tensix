#!/usr/bin/env bash
# Run a command in a package's container.
#   ./dev.sh <ID> <command...>     run the command, in this worktree
#   ./dev.sh <ID> check [--quick]  run checks/<ID>/run.sh
#   ./dev.sh <ID> llvm [target...] configure and build LLVM for this package
#   ./dev.sh <ID> shell            interactive shell
# In a package worktree LLVM is work/llvm/<ID>/src, branch pkg/<ID>, created on first use from `tensix`.
# In the main checkout LLVM is work/llvm-project itself, so the integrator tests what is merged.
# LLVM is built in $LLVM_BUILD. Results of checks go to $OUT. No network, no card.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
# shellcheck source=pins.env
. "$HERE/pins.env"
[ $# -ge 2 ] || { sed -n '2,9p' "$0" | sed 's/^# \{0,1\}//'; exit 2; }
ID=$1; shift
[ -f "$HERE/packages/$ID.md" ] || { echo "dev.sh: no package called $ID" >&2; exit 2; }

GITDIR="$(git -C "$HERE" rev-parse --path-format=absolute --git-common-dir)"
ROOT="$(dirname "$GITDIR")"; WORK="$ROOT/work"
[ -d "$WORK/llvm-project/.git" ] || { echo "dev.sh: work/llvm-project, LLVM with the port, is missing. docs/user-guide.md says how to get it" >&2; exit 2; }

# HW, G1, G2 and G3 check on the card, and J1 builds Mojo. They start their own containers, so their checks run on the host.
if [[ "$ID" =~ ^(HW|J1|G[123])$ && "$1" == check ]]; then shift; exec "$HERE/checks/$ID/run.sh" "$@"; fi

LID=$ID
if [ "$HERE" = "$ROOT" ]; then
  LID=MAIN; SRC_HOST="$WORK/llvm-project"
else
  SRC_HOST="$WORK/llvm/$ID/src"
  if [ ! -e "$SRC_HOST/.git" ]; then
    mkdir -p "$WORK/llvm/$ID"
    git -C "$WORK/llvm-project" show-ref -q --verify "refs/heads/pkg/$ID" \
      || git -C "$WORK/llvm-project" branch "pkg/$ID" tensix
    git -C "$WORK/llvm-project" worktree add -f "$SRC_HOST" "pkg/$ID" >&2
  fi
fi
LLVM="$WORK/llvm/$LID"
OUT="$WORK/out/$LID"
mkdir -p "$LLVM/src" "$LLVM/build" "$OUT" "$WORK/ccache"

# Limits: change CPUS and MEM only as PLAN.md allows.
# LLVM's build needs 24 GB when the compiler cache is empty: with 14 the kernel ends clang, and ninja says only FAILED.
[ "$1" = llvm ] && { CPUS=${CPUS:-24}; MEM=${MEM:-24g}; }
CPUS=${CPUS:-32}; MEM=${MEM:-14g}

M=(-v "$HERE:$HERE" -v "$SRC_HOST:$LLVM/src" -v "$LLVM/build:$LLVM/build" -v "$OUT:$OUT" -v "$WORK/ccache:$WORK/ccache"
   -v "$GITDIR:$GITDIR:ro" -v "$WORK/llvm-project/.git:$WORK/llvm-project/.git:ro"
   -v "$WORK/ref/isa-docs:/ref/isa-docs:ro" -v "$WORK/ref/sfpi-src:/ref/sfpi-src:ro"
   -v "$WORK/ref/models:/ref/models:ro")
# The kernels of the real programs. Only the checks that build them need these folders.
for k in "$INKLING_CACHE:inkling" "$QWEN_CACHE:qwen" projects/tenstorrent/recursive_tbd/tt/kernels:recursive_tbd; do
  [ -d "$HOME/${k%:*}" ] && M+=(-v "$HOME/${k%:*}:/ref/kernels/${k##*:}:ro") || echo "dev.sh: the kernels of ${k##*:} are not on this machine, checks that build them will fail" >&2
done
# The main checkout holds work/, and work/ref holds GCC's source. Hide it there too.
[ "$LID" = MAIN ] && M+=(--mount "type=tmpfs,destination=$WORK/ref")

# Only S2 sees GCC's source (fixed decision 2). GCC's tests are visible only while a check runs, for V2.
[ "$ID" = S2 ] && M+=(-v "$WORK/ref/gcc-src:/ref/gcc-src:ro")
case "$1" in
  check|checks/v2/*|./checks/v2/*) M+=(-v "$WORK/ref/gcc-src/gcc/testsuite:/ref/gcc-tests:ro") ;;
esac

# Docker would create a missing folder, empty and owned by root.
for m in "${M[@]}"; do
  [[ "$m" != /* || -e "${m%%:*}" ]] || { echo "dev.sh: ${m%%:*} is missing. docs/user-guide.md says how to set up a machine" >&2; exit 2; }
done

case "$1" in
  check) shift; CMD=("$HERE/checks/$ID/run.sh" "$@") ;;
  llvm)  shift; CMD=("$HERE/container/llvm-build.sh" "$@") ;;
  shell) CMD=(bash) ;;
  *)     CMD=("$@") ;;
esac

NET=none; [ "$ID" = J1 ] && NET=bridge      # J1 alone may use the network (AGENTS.md rule 2)
# What a check cannot find out inside the container, for its evidence file.
dirty() { [ -z "$(git -C "$1" status --porcelain | head -1)" ] && echo 0 || echo 1; }
PROV=(-e TTLLVM_REPO_COMMIT="$(git -C "$HERE" rev-parse HEAD)" -e TTLLVM_REPO_DIRTY="$(dirty "$HERE")"
      -e TTLLVM_LLVM_COMMIT="$(git -C "$SRC_HOST" rev-parse HEAD)" -e TTLLVM_LLVM_DIRTY="$(dirty "$SRC_HOST")"
      -e TTLLVM_PRIVATE="$(id -un),$(hostname),$(hostname -s)"      # names that evidence must not contain
      ${EVIDENCE:+-e EVIDENCE="$EVIDENCE"}      # EVIDENCE=off: a run that is meant to fail, or a trial
      -e TTLLVM_IMAGE_ID="$(docker image inspect "$DEV_IMAGE" --format '{{.Id}}')")

TTY=(); [ -t 0 ] && [ -t 1 ] && TTY=(-it)

# Other work on this machine can take 100 GB and more. On 2026-12-27 all memory was gone and the kernel ended the user's desktop session and ours with it.
# So wait until the limit of this container is free, and 8 GB more. If memory runs out all the same, the kernel ends our containers first.
[[ "$MEM" =~ ^[0-9]+g$ ]] || { echo "dev.sh: MEM is a number of GB, such as 14g" >&2; exit 2; }
SAID=
while FREE=$(awk '/^MemAvailable/ {print int($2 / 1048576)}' /proc/meminfo); [ "$FREE" -lt $((${MEM%g} + 8)) ]; do
  [ -n "$SAID" ] || echo "dev.sh: $FREE GB of memory are free, waiting for $((${MEM%g} + 8))" >&2
  SAID=1; sleep 10
done

exec docker run --rm --init "${TTY[@]}" --name "ttllvm-$ID-$$" "${PROV[@]}" \
  --network "$NET" --cpus "$CPUS" --memory "$MEM" --memory-swap "$MEM" --oom-score-adj 800 --user "$(id -u):$(id -g)" \
  "${M[@]}" -w "$HERE" \
  -e HOME=/tmp/home -e PKG="$ID" -e ROOT="$HERE" -e WORK="$WORK" -e OUT="$OUT" -e JOBS="$CPUS" -e OPENBLAS_NUM_THREADS=1 \
  -e LLVM_SRC="$LLVM/src" -e LLVM_BUILD="$LLVM/build" \
  -e CCACHE_DIR="$WORK/ccache" -e CCACHE_BASEDIR="$LLVM" -e CCACHE_NOHASHDIR=1 -e CCACHE_MAXSIZE=80G \
  -e CCACHE_SLOPPINESS=time_macros \
  "$DEV_IMAGE" bash -c 'mkdir -p "$HOME"; exec "$@"' dev "${CMD[@]}"
