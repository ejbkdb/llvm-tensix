#!/usr/bin/env bash
# kernels.sh <clang++> [llk.py options]: in the finished kernels of V4a that look up a table, the table is in its registers at each lookup.
# V4a builds and runs its kernels as always. A wrapper around the compiler keeps the ELF of each math kernel, and kernels.py follows them.
# Then kernels.py plants mistakes into the same kernels and has to find every one, by the tables and by comparing two builds.
# V5's kernels have no lookup, so they can show nothing here.
# Spec: BLT-sfpreadlreg, BLT-sfpwritelreg
set -euo pipefail
cd "$(dirname "$0")/../.."
cc=$(realpath "$1"); shift
W=$(mktemp -d "${OUT:?}/b3-kernels-XXXXXX"); mkdir "$W/bin" "$W/elf"
for f in "$(dirname "$cc")"/*; do ln -s "$f" "$W/bin/"; done     # clang looks for lld and the rest beside itself
rm -f "$W/bin/clang++"
cat > "$W/bin/clang++" <<EOF
#!/usr/bin/env bash
"$cc" "\$@" || exit
while [ \$# -gt 1 ]; do [ "\$1" = -o ] && out=\$2; shift; done
case "\${out:-}" in */math.elf) cp "\$out" "$W/elf/\$(md5sum < "\$out" | cut -c1-32).elf" ;; esac
EOF
chmod +x "$W/bin/clang++"
EVIDENCE=off checks/v4/llk.py --cc "$W/bin/clang++" "$@" | tail -3 || true     # its verdict is a check of its own, V4a
checks/B3/kernels.py tables "$W/elf" --seeds 8
checks/B3/kernels.py tables "$W/elf" --seeds 8 --plant 4
checks/B3/kernels.py same "$W/elf" "$W/elf" --seeds 8 --plant 4     # the comparison of two builds, and its step limit
rm -r "$W"
