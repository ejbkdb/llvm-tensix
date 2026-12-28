#!/usr/bin/env bash
# Write the LLVM branch `tensix` into patches/ as a series, for Mojo and for readers without the LLVM checkout. Run on the host by the integrator.
# Left out: LLVM's test folders, because Mojo's build does not unpack them and cannot apply a patch to them. The author line is neutral, because
# this repository holds no personal data. One patch for each step of `tensix` itself: a commit, or a merge with all that it brought and the names of its
# commits. The packages' own commits stand side by side in the history, and the way in which a merge put them together is in none of them, so as a series they
# do not apply. Then the series is applied to the pinned LLVM in a separate index, and must give exactly `tensix`.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd -P)"; L="$ROOT/work/llvm-project"
BASE="$(. "$ROOT/pins.env"; echo "$LLVM_COMMIT")"
WHAT=(. ':!llvm/test' ':!clang/test' ':!lld/test' ':!llvm/unittests' ':!clang/unittests')
rm -rf "$ROOT/patches"; mkdir "$ROOT/patches"
N=0
for c in $(git -C "$L" rev-list --reverse --first-parent "$BASE..tensix"); do
  git -C "$L" diff --quiet "$c^1" "$c" -- "${WHAT[@]}" && continue
  N=$((N + 1))
  { echo "From 0000000000000000000000000000000000000000 Mon Sep 17 00:00:00 2001"
    echo "From: tt-llvm-port <>"
    git -C "$L" show -s --format='Date: %aD%nSubject: [PATCH] %s%n' "$c"
    git -C "$L" log --reverse --no-merges --format='- %s' "$c^1..$c^2" 2>/dev/null || true
    echo "---"
    git -C "$L" diff --binary "$c^1" "$c" -- "${WHAT[@]}"
  } > "$ROOT/patches/$(printf %04d $N)-$(git -C "$L" show -s --format=%f "$c" | cut -c1-52).patch"
done
GIT_INDEX_FILE="$(mktemp -u "$ROOT/work/out/index.XXXXXX")"; export GIT_INDEX_FILE; trap 'rm -f "$GIT_INDEX_FILE"' EXIT
git -C "$L" read-tree "$BASE"
for p in "$ROOT"/patches/*.patch; do git -C "$L" apply --cached "$p"; done
git -C "$L" diff --cached --exit-code --stat tensix -- "${WHAT[@]}" || { echo "export-patches: the series does not give tensix" >&2; exit 1; }
echo "export-patches: $(ls "$ROOT/patches" | wc -l) patches give tensix ($(git -C "$L" rev-parse --short tensix)), tests aside"
