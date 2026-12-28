#!/usr/bin/env python3
"""A compiler for the card, with the commit it was built from. LLVM's build folders are rebuilt while the card works, so card runs use a copy.

  compiler.py freeze <build folder> <source folder> <name>     host. Copies clang to work/out/HW/<name>, beside a file `llvm-commit`
  compiler.py show <clang>                                     what a record would say about it

`freeze` refuses if the source has changes that no commit holds, or if ninja still has something to build: then the binary is not the commit's.
Evidence takes the commit from here (settings). A compiler without that file, or one that is not the file it was written for, gets no commit in
the record. dev.sh would name the package's own LLVM checkout there, which says nothing about a compiler built elsewhere.
"""
import hashlib, os, re, shutil, subprocess, sys


def digest(path):
    with open(path, 'rb') as f:
        return hashlib.sha256(f.read()).hexdigest()


def forbidden(text):
    """The first file DO-NOT-USE beside or above a compiler that this text names, with its reason, or None. The integrator puts it into the folder
    of a compiler that makes wrong code. Every path in the text counts, so that a command inside `bash -c` does too, and so does a gate's folder."""
    for word in re.findall(r"""[^\s'"`;,:=()]*/[^\s'"`;,:=()]+""", text):
        paths = {os.path.abspath(word), os.path.realpath(word)}
        for p in list(paths):
            for d in (p, os.path.dirname(p)):
                if os.path.isfile(f'{d}/judges'):
                    with open(f'{d}/judges') as f:
                        judged = f.read().strip()
                    paths |= {judged, os.path.realpath(judged)}
        for p in sorted(paths):
            for d in (p, os.path.dirname(p), os.path.dirname(os.path.dirname(p))):
                if os.path.isfile(f'{d}/DO-NOT-USE'):
                    with open(f'{d}/DO-NOT-USE') as f:
                        return f'{d}/DO-NOT-USE: {f.read().strip()}'
                if os.path.isfile(f'{d}/ONLY-FOR') and 'checks/hw/gated.py' not in text and not any(os.path.isfile(f'{os.path.dirname(q)}/judges') for q in paths):
                    return f'{d}/ONLY-FOR: only the gate knows the processor of each program, so this compiler runs behind checks/hw/gated.py'
    return None


def settings(cc):
    """The environment that tells tools/trace/evidence.py the source of this compiler. Empty if it is not known.

    `llvm-commit` begins with the commit. Then comes the digest of the binary: ours has it whole, as the second word. The integrator's files say
    `sha256 clang <its first 16 digits>` in a line of their own."""
    path = os.path.realpath(cc)
    try:
        with open(f'{os.path.dirname(path)}/judges') as f:      # gate.sh stands in front of this compiler
            path = os.path.realpath(f.read().strip())
    except OSError:
        pass
    try:
        with open(f'{os.path.dirname(os.path.dirname(path))}/llvm-commit') as f:
            text = f.read()
    except OSError:
        return {}
    m = re.match(r'([0-9a-f]{9,40})\b(?: ([0-9a-f]{64})\b|(?s:.*)^sha256 clang ([0-9a-f]{16})\b)', text, re.M)
    if not m or not digest(path).startswith(m[2] or m[3]):
        return {}
    return {'TTLLVM_LLVM_COMMIT': m[1], 'TTLLVM_LLVM_DIRTY': '0'}


def named_in(command):
    """The settings for a command line that names its compiler with --cc."""
    for i, x in enumerate(command):
        if x == '--cc' and i + 1 < len(command):
            return settings(command[i + 1])
        if x.startswith('--cc='):
            return settings(x[5:])
    return {}


def adopt(cc):
    """The same for this process, before evidence.start: also takes away what dev.sh said about another checkout."""
    for k in ('LLVM_SRC', 'TTLLVM_LLVM_COMMIT', 'TTLLVM_LLVM_DIRTY'):
        os.environ.pop(k, None)
    os.environ.update(settings(cc))


def freeze(build, source, name):
    build, source = os.path.realpath(build), os.path.realpath(source)
    # The main checkout's work folder, also from a worktree in work/wt: both share one .git.
    git_dir = subprocess.run(['git', '-C', os.path.dirname(os.path.abspath(__file__)), 'rev-parse', '--path-format=absolute', '--git-common-dir'],
                             capture_output=True, text=True, check=True).stdout.strip()
    work = f'{os.path.dirname(git_dir)}/work'
    to = f'{work}/out/HW/{name}'
    git = lambda *a: subprocess.run(['git', '-C', source, *a], capture_output=True, text=True, check=True).stdout
    commit = git('rev-parse', 'HEAD').strip()
    if git('status', '--porcelain', '--untracked-files=no'):
        sys.exit('refused: the source has changes that no commit holds')
    if os.path.exists(to):
        sys.exit(f'{to} exists already')
    with open(f'{build}/CMakeCache.txt') as f:
        home = next(l.split('=', 1)[1].strip() for l in f if l.startswith('CMAKE_HOME_DIRECTORY'))
    shared = os.path.realpath(os.path.join(source, git('rev-parse', '--git-common-dir').strip()))      # the build looks at the commit there
    n = subprocess.run(['docker', 'run', '--rm', '--network', 'none', '--memory', '4g', '--memory-swap', '4g', '--oom-score-adj', '800', '--user', f'{os.getuid()}:{os.getgid()}', '-v', f'{build}:{build}:ro', '-v', f'{source}:{os.path.dirname(home)}:ro', '-v', f'{shared}:{shared}:ro',
                        '--entrypoint', 'ninja', 'tt-llvm-dev:latest', '-C', build, '-n', 'clang', 'lld', 'llvm-ar', 'llvm-nm', 'llvm-objcopy', 'llvm-objdump', 'llvm-readobj', 'llvm-symbolizer'], capture_output=True, text=True)
    if 'no work to do' not in n.stdout:
        sys.exit(f'refused: the build is not up to date: {(n.stdout + n.stderr)[-400:]}')
    os.makedirs(f'{to}/bin')
    os.makedirs(f'{to}/lib')
    real = os.path.basename(os.path.realpath(f'{build}/bin/clang++'))
    shutil.copy2(f'{build}/bin/{real}', f'{to}/bin/{real}')
    for x in ('clang', 'clang++'):
        os.symlink(real, f'{to}/bin/{x}')
    for x in ('lld', 'llvm-ar', 'llvm-nm', 'llvm-objcopy', 'llvm-objdump', 'llvm-readobj', 'llvm-symbolizer'):      # tools/link, checks/cc and gate.sh look for them beside it
        shutil.copy2(os.path.realpath(f'{build}/bin/{x}'), f'{to}/bin/{x}')
    os.symlink('lld', f'{to}/bin/ld.lld')
    os.symlink('llvm-readobj', f'{to}/bin/llvm-readelf')
    shutil.copytree(f'{build}/lib/clang', f'{to}/lib/clang')
    if git('rev-parse', 'HEAD').strip() != commit or git('status', '--porcelain', '--untracked-files=no') or digest(f'{build}/bin/{real}') != digest(f'{to}/bin/{real}'):
        shutil.rmtree(to)
        sys.exit('refused: the source or the build changed while it was copied')
    with open(f'{to}/llvm-commit', 'w') as f:
        f.write(f'{commit} {digest(f"{to}/bin/{real}")}\n')
    print(f'{to}/bin/clang++ {settings(f"{to}/bin/clang++")}')


def checker():
    """12 digits for all that decides what the gate reads in a program: S1's checker with its tables, and gate_read.py. Two folders can be compared only if the same one has read both."""
    here = os.path.dirname(os.path.abspath(__file__))
    sys.path.insert(0, f'{here}/../hazards')
    import kernels
    return hashlib.sha256((kernels.question() + digest(f'{here}/gate_read.py')).encode()).hexdigest()[:12]


if __name__ == '__main__':
    if sys.argv[1:] == ['checker']:
        print(checker())
    elif len(sys.argv) == 5 and sys.argv[1] == 'freeze':
        freeze(*sys.argv[2:])
    elif len(sys.argv) == 3 and sys.argv[1] == 'show':
        print(settings(sys.argv[2]) or 'not known')
    else:
        sys.exit(__doc__)
