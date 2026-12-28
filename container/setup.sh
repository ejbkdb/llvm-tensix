#!/usr/bin/env bash
# One-time host setup: checks the pins, builds the image, copies the reference trees out of the model images.
# Only building the image, fetching tt-lab's compiler and GCC's test library use the network. Safe to run again.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
. "$HERE/../pins.env"
WORK="$(dirname "$(git -C "$HERE" rev-parse --path-format=absolute --git-common-dir)")/work"
die() { echo "setup: $*" >&2; exit 1; }

missing=()
for i in "$TT_DEV_IMAGE" "$INKLING_IMAGE" "$QWEN_IMAGE"; do docker image inspect "$i" >/dev/null 2>&1 || missing+=("image $i"); done
for f in llvm-project/.git ref/gcc-src/.git ref/isa-docs ref/sfpi-src dl/libttsim_bh.so; do [ -e "$WORK/$f" ] || missing+=("work/$f"); done
for f in "$TT_METAL_CHECKOUT" "$TTLAB_SOURCE"; do [ -d "$HOME/$f" ] || missing+=("~/$f"); done
[ ${#missing[@]} = 0 ] || die "missing: $(printf '%s, ' "${missing[@]}" | sed 's/, $//'). docs/user-guide.md says where each comes from"

got="$(docker image inspect "$TT_DEV_IMAGE" --format '{{.Id}}')"
[ "$got" = "$TT_DEV_IMAGE_ID" ] || die "$TT_DEV_IMAGE is $got, pinned $TT_DEV_IMAGE_ID"
git -C "$WORK/llvm-project" merge-base --is-ancestor "$LLVM_COMMIT" tensix || die "tensix does not contain $LLVM_COMMIT"
[ "$(git -C "$WORK/ref/gcc-src" rev-parse HEAD | cut -c1-12)" = "$GCC_SRC_COMMIT" ] || die "gcc-src is not $GCC_SRC_COMMIT"
# V2 runs GCC's tests with GCC's own test library, from the same commit.
[ -d "$WORK/ref/gcc-src/gcc/testsuite/lib" ] || git -C "$WORK/ref/gcc-src" sparse-checkout add gcc/testsuite/lib
echo "$TTSIM_SHA256  $WORK/dl/libttsim_bh.so" | sha256sum -c - >/dev/null || die "simulator does not match its pin"

CTX="$WORK/container-context"; rm -rf "$CTX"; mkdir -p "$CTX"
cp "$HERE/Dockerfile" "$HERE/llk-requirements.txt" "$WORK/dl/libttsim_bh.so" "$CTX/"
docker build --build-arg BASE="$TT_DEV_IMAGE" --build-arg TTSIM_SHA256="$TTSIM_SHA256" -t "$DEV_IMAGE" "$CTX"
rm -rf "$CTX"

for p in "inkling $INKLING_IMAGE" "qwen $QWEN_IMAGE"; do
  read -r name image <<<"$p"
  dst="$WORK/ref/models/$name"
  id="$(docker image inspect "$image" --format '{{.Id}}')"
  [ "$(cat "$dst/.image" 2>/dev/null)" = "$id" ] && continue
  rm -rf "$dst"; mkdir -p "$dst"
  docker run --rm --network none --user "$(id -u):$(id -g)" -v "$dst:/x" --entrypoint sh "$image" -c \
    'cd /opt/tt-metal && tar cf - --exclude=__pycache__ --exclude="*.safetensors" --exclude="*.bin" --exclude="*.gif" \
       runtime tt_metal ttnn build/lib build_Release/lib | tar xf - -C /x
     find models \( -name "*.cpp" -o -name "*.h" -o -name "*.hpp" -o -name "*.inl" \) -print0 | tar cf - --null -T - | tar xf - -C /x'
  "$dst/runtime/sfpi/compiler/bin/riscv-tt-elf-g++" -dumpfullversion >/dev/null || die "$name: compiler does not run"
  echo "$id" > "$dst/.image"
done

# Two sources of tt-metal's helper objects are in neither the wheel nor the model images. checks/cc/helpers.sh needs them.
mkdir -p "$WORK/ref/models/helpers"
# Taken from the pinned commit, whatever the checkout stands at.
from() { git -C "$HOME/$TT_METAL_CHECKOUT" archive "$TT_METAL_COMMIT:$1" "${@:3}" | tar xf - -C "$2"; }
from tt_metal/hw/firmware/src/tt-1xx "$WORK/ref/models/helpers" tdma_xmov.c
from tt_metal/hw/firmware/src/tt-1xx/blackhole "$WORK/ref/models/helpers" noc.c
# The wheel also lacks the headers that one kernel library test (deepseek_moe_gate) includes.
K=deepseek/moe/deepseek_moe_gate/device/kernel_includes
mkdir -p "$WORK/ref/models/helpers/$K"
from "ttnn/cpp/ttnn/operations/experimental/$K" "$WORK/ref/models/helpers/$K"

# recursive_tbd links against the firmware of the reference tt-metal, which tt-metal builds when it opens a device.
F="$WORK/ref/models/ttdev"
if [ "$(cat "$F/.image" 2>/dev/null)" != "$TT_DEV_IMAGE_ID" ]; then
  rm -rf "$F"; mkdir -p "$F/cache"
  docker run --rm --network none --user "$(id -u):$(id -g)" -v "$F:/x" -w /tmp -e HOME=/tmp -e TT_METAL_CACHE=/x/cache \
    "$DEV_IMAGE" python3 -c 'import ttnn; ttnn.close_device(ttnn.open_device(device_id=0))' >/dev/null
  mv "$F"/cache/tt-metal-cache*/firmware "$F/firmware"
  rm -rf "$F/cache"
  echo "$TT_DEV_IMAGE_ID" > "$F/.image"
fi

# tt-lab: a copy of the user's patched source, and its own compiler, checked against its published hash.
L="$WORK/ref/models/ttlab"
if [ ! -x "$L/sfpi/compiler/bin/riscv-tt-elf-g++" ]; then
  rm -rf "$L/sfpi" "$L/dl"; mkdir -p "$L/dl"
  curl -fsSL "$TTLAB_SFPI_URL" -o "$L/dl/sfpi.txz"
  echo "$TTLAB_SFPI_SHA256  $L/dl/sfpi.txz" | sha256sum -c - >/dev/null || die "SFPI $TTLAB_SFPI_VERSION does not match its hash"
  tar -xJf "$L/dl/sfpi.txz" -C "$L" --no-same-owner
  rm -rf "$L/dl"
fi
rm -rf "$L/source"; mkdir -p "$L/source"
tar -C "$HOME/$TTLAB_SOURCE" --exclude=_out --exclude=__pycache__ -cf - . | tar -C "$L/source" -xf -
echo "setup: done"
