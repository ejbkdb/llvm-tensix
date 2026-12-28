#!/usr/bin/env python3
"""Gives the programs of tt-lab that V5 has built their source lines, so that kernels.py can say who wrote each instruction.

  lines.py <clang++> <folder that checks/v5/run.py --keep has written>

tt-lab builds without -g. This builds its firmware again with -g and compares what is loaded. Only a program with the same bytes, addresses and entry replaces the one
without lines: then its lines are true for the code that was checked. The others stay as they are, and are named. Without lines a vector instruction in them is
`undecided`, which the judge counts as the compiler's.
The build runs in a folder that is gone afterwards. So the line table names a copy of the source beside the programs, <folder>/ttlab-source. The vector instructions of
brisc come from a file that tt-lab's build makes, _out/kernels_sfpu.inc, and the copy has it too.
What a pass proves: the lines belong to the same code. What it does not prove: that -g never changes code. A program that is named here shows that it can.
"""
import glob, os, shutil, struct, subprocess, sys, tempfile

SOURCE = '/ref/models/ttlab/source'


def loaded(path):
    """The entry, and address, size in memory, rights and bytes of all that is loaded."""
    b = open(path, 'rb').read()
    entry, at = struct.unpack_from('<II', b, 24)
    size, n = struct.unpack_from('<HH', b, 42)
    heads = [struct.unpack_from('<8I', b, at + i * size) for i in range(n)]
    return entry, [(h[2], h[3], h[5], h[6], b[h[1]:h[1] + h[4]]) for h in heads if h[0] == 1]


if __name__ == '__main__':
    clang, folder = sys.argv[1:]
    built = sorted(glob.glob(f'{folder}/ttlab/*.elf'))
    if not built:
        sys.exit(f'{folder}: no program of tt-lab')
    kept = os.path.abspath(folder) + '/ttlab-source'
    shutil.rmtree(kept, ignore_errors=True)
    shutil.copytree(SOURCE, kept)
    os.makedirs(kept + '/_out', exist_ok=True)
    subprocess.run([sys.executable, 'tools/sfpu.py', 'src/kernels.sfpu', '-o', '_out/kernels_sfpu.inc'], cwd=kept, check=True)       # as in tt-lab's rules.py
    with tempfile.TemporaryDirectory() as t:
        env = {**os.environ, 'CC_LAST_ARGS': f'{os.environ.get("CC_LAST_ARGS", "")} -g -fdebug-compilation-dir={kept}', 'EVIDENCE': 'off', 'OUT': t}
        r = subprocess.run([sys.executable, os.path.join(os.path.dirname(__file__), '../v5/run.py'), '--cc', clang, '--full', '--sets', 'ttlab', '--keep', t], env=env, capture_output=True, text=True)
        if r.returncode:
            sys.exit(f'tt-lab does not build with -g:\n{r.stdout[-1500:]}{r.stderr[-1500:]}')
        other = []
        for path in built:
            new = f'{t}/ttlab/{os.path.basename(path)}'
            if loaded(new) == loaded(path):
                shutil.copy(new, path + '.new')
                os.replace(path + '.new', path)          # at once: another check may be reading these programs
            else:
                other.append(os.path.basename(path))
    print(f'{len(built) - len(other)} of {len(built)} programs of tt-lab have their lines, with the same loaded bytes')
    if other:
        print('other bytes with -g, so without lines: ' + ', '.join(other))
