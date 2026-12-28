#!/usr/bin/env bash
# The part of build.sh that runs inside the container.
set -euo pipefail
SRC="$W/modular"
OUTROOT="$W/bazel"

[ -d "$SRC/.git" ] || git clone --quiet https://github.com/modular/modular.git "$SRC"
cd "$SRC"
git cat-file -e "$MOJO_COMMIT^{commit}" 2>/dev/null || git fetch --quiet origin "$MOJO_COMMIT"
git checkout --quiet --detach --force "$MOJO_COMMIT"
rm -f bazel/public-patches/tt-*.patch

if [ "$VARIANT" = patched ]; then
  entries=
  for p in "$HERE"/patches/*.patch; do
    cp "$p" "bazel/public-patches/tt-$(basename "$p")"
    entries+="    \"//bazel/public-patches:tt-$(basename "$p")\",\n"
  done
  # Last in the list, after Modular's own patches: extra_patches in llvm.MODULE.bazel is applied after PATCHES.
  sed -i "s|^llvm_configure = use_extension|llvm_source.configure(extra_patches = [\n$entries])\n\n&|" \
    bazel/public-patches/llvm.MODULE.bazel
fi

# .bazelversion names BuildBuddy's command-line wrapper first and the real Bazel second. Use the real one, so that
# no third-party wrapper runs. The remote caches are all behind --config flags that this file never sets.
export USE_BAZEL_VERSION="$(sed -n 2p .bazelversion)"
export BAZELISK_HOME="$W/downloads/bazelisk"
export MODULAR_TELEMETRY_ENABLED=false MODULAR_CRASH_REPORTING_ENABLED=false DO_NOT_TRACK=1

DISK="--disk_cache=$W/disk-cache"
if [ "$CLEAN" != 0 ]; then
  OUTROOT="$W/bazel-clean"; DISK="--disk_cache="
  [ "$CLEAN" != 1 ] || [ ! -e "$OUTROOT" ] || { chmod -R u+w "$OUTROOT"; rm -rf "$OUTROOT"; }
fi
cat > local.bazelrc <<RC
startup --output_user_root=$OUTROOT
startup --host_jvm_args=-Xmx5g
common --repository_cache=$W/downloads/repository-cache
common --repo_contents_cache=
common --remote_cache= --remote_executor= --bes_backend= --remote_downloader=
common --curses=no --show_progress_rate_limit=30
build $DISK
build --compilation_mode=opt
build --config=disable-mypy
build --jobs=$JOBS --local_resources=cpu=$CPUS --local_resources=memory=20000
RC

# Memory really in use (without file cache) in MiB, sampled every 2 seconds. In MiB, because mawk caps %d at 2^31.
LOG="$W/logs/$(date +%Y%m%d-%H%M%S)-$VARIANT-clean$CLEAN"
( peak=0
  while sleep 2; do
    now=$(awk '/^(anon|shmem) /{s+=$2} END{printf "%d\n", s/1048576}' /sys/fs/cgroup/memory.stat)
    [ "$now" -le "$peak" ] || { peak=$now; echo "$peak" > "$LOG.peak"; }
  done ) &
SAMPLER=$!
START=$(date +%s); RC=0
./bazelw "$@" 2>&1 | tee "$LOG.log" || RC=$?
END=$(date +%s)
kill $SAMPLER 2>/dev/null || true
./bazelw shutdown >/dev/null 2>&1 || true
{ echo "variant=$VARIANT clean=$CLEAN exit=$RC args=$*"
  echo "seconds=$((END-START)) jobs=$JOBS cpus=$CPUS"
  echo "peak_memory_MiB=$(cat "$LOG.peak" 2>/dev/null || echo unknown)"
  echo "disk_MiB: output=$(du -sm "$OUTROOT" | cut -f1) downloads=$(du -sm "$W/downloads" | cut -f1) source=$(du -sm "$SRC" | cut -f1)"
  echo "oom_kills=$(awk '/^oom_kill /{print $2}' /sys/fs/cgroup/memory.events)"
} | tee "$LOG.stats"
exit $RC
