#!/usr/bin/env bash
# Configure (first time only) and build LLVM in the package's container: ./dev.sh <ID> llvm [ninja target...]
# RISC-V target only, Release with assertions, at most 4 links at a time.
# No precompiled headers: they hold the path of the build folder, and then no package can reuse what another one compiled.
set -euo pipefail
TOOLS=(clang lld llc opt llvm-mc llvm-objdump llvm-readobj llvm-readelf llvm-nm llvm-size llvm-ar llvm-ranlib llvm-objcopy
       llvm-strip llvm-as llvm-dis llvm-link llvm-extract llvm-reduce llvm-tblgen clang-tblgen llvm-config llvm-cxxfilt
       llvm-dwarfdump llvm-symbolizer llvm-lto2 llvm-mca llvm-profdata llvm-exegesis llvm-otool yaml2obj obj2yaml split-file FileCheck not count)
if [ ! -f "$LLVM_BUILD/build.ninja" ]; then
  cmake -G Ninja -S "$LLVM_SRC/llvm" -B "$LLVM_BUILD" \
    -DCMAKE_BUILD_TYPE=Release -DLLVM_ENABLE_ASSERTIONS=ON \
    -DLLVM_ENABLE_PROJECTS="clang;lld" -DLLVM_TARGETS_TO_BUILD=RISCV \
    -DLLVM_DEFAULT_TARGET_TRIPLE=riscv32-unknown-unknown-elf \
    -DCMAKE_C_COMPILER=clang-20 -DCMAKE_CXX_COMPILER=clang++-20 -DLLVM_ENABLE_LLD=ON \
    -DCMAKE_C_COMPILER_LAUNCHER=ccache -DCMAKE_CXX_COMPILER_LAUNCHER=ccache \
    -DLLVM_PARALLEL_LINK_JOBS=4 -DLLVM_APPEND_VC_REV=OFF \
    -DLLVM_INCLUDE_BENCHMARKS=OFF -DLLVM_INCLUDE_EXAMPLES=OFF -DLLVM_INCLUDE_DOCS=OFF \
    -DCLANG_ENABLE_STATIC_ANALYZER=OFF -DLLVM_ENABLE_ZSTD=OFF -DLLVM_ENABLE_LIBXML2=OFF \
    -DLLVM_ENABLE_TERMINFO=OFF -DLLVM_ENABLE_BINDINGS=OFF -DCMAKE_DISABLE_PRECOMPILE_HEADERS=ON
fi
[ $# -gt 0 ] || set -- "${TOOLS[@]}"
exec ninja -C "$LLVM_BUILD" -j "$JOBS" "$@"
