"""The headers of an older SFPI for both compilers: LLVM with them against the GCC of the same release.

Inkling and Qwen are built with SFPI 7.67.0 (the two folders are equal), tt-lab with 7.76.0. V3 itself always takes the headers of 7.94.0, so each compiler gets
a script that puts the other folder in their place. LLVM's copy has the patches of checks/cc, as in a real build.
"""
import atexit, os, shutil, subprocess, tempfile
import lang

ROOT = os.path.abspath(os.path.dirname(os.path.abspath(__file__)) + '/../../..')
SFPI = {'7.67.0': '/ref/models/inkling/runtime/sfpi', '7.76.0': '/ref/models/ttlab/sfpi'}
SCRIPT = '''#!/usr/bin/env bash
a=(); for x in "$@"; do case $x in -I*/sfpi/include) a+=("-I{include}");; *) a+=("$x");; esac; done
exec "{compiler}" {more}"${{a[@]}}"
'''
# Tenstorrent's kernel library in the container is newer and uses this builtin, which these compilers lack: a store to the instruction buffer (checks/S2/gxx-7.67).
INSTRUCTION = "'-D__builtin_rvtt_ttinsn(P,W,A,B,C)=((void)(*((P)?(volatile unsigned *)(P):(volatile unsigned *)0xFFE40000)=(W)))' "


def compilers(version, cc):
    """(LLVM, GCC) for these headers, as commands for V3. From here on this process and those it starts take a program to mean what these headers say."""
    own = tempfile.mkdtemp(prefix='t1-', dir='/tmp')  # for this process alone: another run at the same time must not find it half made
    atexit.register(shutil.rmtree, own, ignore_errors=True)
    folder = f'{own}/sfpi-{version}'
    subprocess.run([f'{ROOT}/checks/cc/setup', folder, SFPI[version], cc, 'test'], check=True, stdout=subprocess.DEVNULL)
    lang.OLD = version
    out = []
    for name, include, compiler in (('clang++', f'{folder}/include', cc), ('g++', f'{SFPI[version]}/include', f'{SFPI[version]}/compiler/bin/riscv-tt-elf-g++')):
        with open(f'{folder}/{name}', 'w') as f:
            f.write(SCRIPT.format(include=include, compiler=compiler, more=INSTRUCTION if name == 'g++' else ''))
        os.chmod(f.name, 0o755)
        out.append(f.name)
    return tuple(out)
