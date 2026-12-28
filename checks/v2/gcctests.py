"""Reads GCC's Tensix tests where they lie. Nothing of their text is kept in this repository.

Relies on: /ref/gcc-tests, mounted while a check runs, and the DejaGnu directives inside the tests.
Leaves out: every directive that asks for exact text. Only DejaGnu itself (run.py, mode gcc) looks at those.
"""
import os, re

ROOT = '/ref/gcc-tests'
TT = f'{ROOT}/g++.target/riscv/tt'
CRASH = re.compile(r'internal compiler error|PLEASE submit a bug report|Stack dump|error in backend|cannot select', re.I)
DIAG = re.compile(r'([^\s:]+):(\d+)(?::\d+)?:[ \t]*(fatal error|error|warning|note)?')


class Test:
    def __init__(self, path):
        self.path, self.name = path, os.path.relpath(path, TT)[:-2]
        self.id = re.sub(r'\W', '_', self.name)
        text = open(path, errors='replace').read()
        self.text, self.lines = text, text.split('\n')
        self.options = ' '.join(re.findall(r'\{\s*dg-(?:additional-)?options\s+"([^"]*)"', text)).split()
        cpu = [o[6:] for o in self.options if o.startswith('-mcpu=')]
        # Seven tests name no processor. They test the language and run on any: here on Blackhole.
        self.cpu, self.neutral = (cpu[-1], False) if cpu else ('tt-bh-tensix', True)
        self.chip = {'tt-bh': 'Blackhole', 'tt-wh': 'Wormhole', 'tt-qs': 'Quasar'}[self.cpu[:5]]
        # Lines where the test wants an error. Zero means an error that GCC reports without a line of its own.
        self.errors = [0 if re.search(r'\}\s+0\s*\}\s*$', l) else n for n, l in enumerate(self.lines, 1) if re.search(r'\{\s*dg-error\b', l)]
        self.body = 1 + max([n for n, l in enumerate(self.lines, 1) if l.startswith('#include')], default=0)

    def flags(self, sfpi):
        return ([f'-mcpu={self.cpu}'] if self.neutral else []) + [o.replace('[SFPI]', sfpi) for o in self.options]

    def verdict(self, code, text):
        """None if the compiler accepted or rejected the test as the test says, or else what is wrong."""
        if code < 0 or code > 1 or CRASH.search(text):
            # Which assertion and which pass, so that nobody has to open the test to repair it.
            why = re.findall(r'Assertion `.*?\' failed|LLVM ERROR: .*|error in backend: .*|UNREACHABLE executed.*|Running pass .*|internal compiler error: .*', text)
            return ': '.join([f'the compiler crashed (exit code {code})', *(w[:160] for w in why[:3])])
        here = [(int(n), kind) for f, n, kind in DIAG.findall(text) if os.path.basename(f) == os.path.basename(self.path)]
        first = next((l for l in text.splitlines() if 'error' in l.lower()), '')[-200:]
        if not self.errors:
            return f'wrongly rejected: {first or "no message"}' if code else None
        if not code:
            return 'wrongly accepted'
        got = {n for n, kind in here if 'error' in kind}
        want = {n for n in self.errors if n}
        if want and got != want:
            return f'rejected, but with errors on lines {sorted(got)}, not {sorted(want)}: {first}'
        if not want and not any(n >= self.body for n, _ in here):
            return f'rejected, but no message points into the test: {first}'

    def lacks_errors_only(self, code, text):
        """A test to reject, where some or all of its errors have not come, and nothing else is wrong: no crash, no error on another line."""
        if not self.errors or code not in (0, 1) or CRASH.search(text):
            return False
        got = {int(n) for f, n, kind in DIAG.findall(text) if 'error' in kind and os.path.basename(f) == os.path.basename(self.path)}
        return got < {n for n in self.errors if n} if any(self.errors) else not code

    def signature(self, name):
        """What a function returns and its parameter types, from the line that defines it. Names in C carry no types."""
        found = set()
        for m in re.finditer(rf'\b{name}\s*\(', self.text):
            depth = 0
            for end in range(m.end() - 1, len(self.text)):
                depth += {'(': 1, ')': -1}.get(self.text[end], 0)
                if not depth:
                    break
            # The type is what stands before the name, back to the end of the previous statement, comment or directive.
            kind = re.split(r'[;{}/]|^#.*$', self.text[:m.start()], flags=re.M)[-1].replace('extern "C"', '').strip()
            if kind and re.match(r'\s*\{', self.text[end + 1:]):
                found.add((' '.join(kind.split()), re.sub(r'\s*\w+\s*(?=,|$)', '', self.text[m.end():end]).strip()))
        if len({r for r, _ in found}) != 1:
            raise SystemExit(f'V2 FAIL: {self.name}: cannot tell what {name} returns: {sorted(found)}')
        return next(iter(found))

    def returns(self, name):
        """How many registers hold the result: 0, 1 or 2."""
        kind = self.signature(name)[0]
        return 0 if kind.split()[-1] == 'void' else 2 if 'long long' in kind else 1

    def parameters(self, name):
        return [x.strip() for x in self.signature(name)[1].split(',') if x.strip()]


def load():
    found = []
    for d, _, fs in os.walk(TT):
        found += [f'{d}/{f}' for f in fs if f.endswith('.C')]
    return [Test(p) for p in sorted(found)]
