#!/usr/bin/env bash
# Compile the cached real kernels with GCC (control) and stock clang (test).
#   ./run.sh [builds-per-kernel-and-core]
# Reads the tt-metal tree out of the model image that produced the cached kernels.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
W="${WORK:-$HERE/work}"; IMG=tt-model/inkling2-mini-tt-p150:9703f11f4bcc
K="$(ls -d ~/.cache/tt-model/inkling*/cache/tt-metal-cache*/kernels)"
mkdir -p "$W/ttm" "$W/out"
if [ ! -d "$W/ttm/tt-metal" ]; then
  docker run --rm --network none --user "$(id -u):$(id -g)" -v "$W/ttm:/x" --entrypoint sh "$IMG" -c \
    'cd /opt; tar cf - --exclude="*.so" --exclude="*.a" --exclude=.git --exclude="*.safetensors" --exclude="*.bin" tt-metal | tar xf - -C /x'
  patch -d "$W/ttm" -p1 < "$HERE/clang-headers.patch"
fi
docker run --rm --network none --user "$(id -u):$(id -g)" -v "$W/ttm/tt-metal:/opt/tt-metal:ro" \
  -v "$K:/k:ro" -v "$HERE:/s:ro" -v "$W/out:/out" --entrypoint python3 tt-dev:latest /s/compile_corpus.py /k "${1:-2}"
