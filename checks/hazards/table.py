"""Reads spec/instructions.yaml and turns operand values into words and assembly text.

Everything in checks/hazards/ that needs to know an instruction goes through this file, so the table is the only place that knows
encodings and register use. It relies on nothing but the table. It leaves out what an instruction computes.
"""
import functools, os, re, sys

sys.path.append('/opt/llk-venv/lib/python3.10/site-packages')
import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TABLE = os.path.join(ROOT, 'spec', 'instructions.yaml')


@functools.lru_cache(None)
def condition(when):
    """A C condition over field values, as a Python function of the field dictionary."""
    code = re.sub(r'!(?!=)', ' not ', when).replace('&&', ' and ').replace('||', ' or ')
    code = compile(code.strip(), when, 'eval')
    return lambda fields: bool(eval(code, {'__builtins__': {}}, fields))


def rot(w):
    """A Tensix instruction is stored as its word rotated left by two, which frees the low bits that mark RISC-V code."""
    return (w << 2 | w >> 30) & 0xffffffff


def unrot(w):
    return (w >> 2 | w << 30) & 0xffffffff


class Insn:
    def __init__(self, name, d):
        self.name, self.d, self.id = name, d, d['id']
        self.opcode, self.mnemonic, self.operands = d['opcode'], d['mnemonic'], d['operands']
        self.fields, self.aliases = d.get('fields') or {}, d.get('aliases') or {}
        self.bits = {n: self._bits(f) for n, f in {**self.fields, **self.aliases}.items()}

    @staticmethod
    def _bits(f):
        return f.get('bits') or list(range(f['lsb'], f['lsb'] + f['width']))

    def encode(self, values):
        w = self.opcode << 24
        for n, v in values.items():
            for i, b in enumerate(self.bits[n]):
                w |= (v >> i & 1) << b
        for n, f in self.fields.items():
            if f['kind'] == 'fixed':
                w |= f['value'] << f['lsb']
        return w

    def decode(self, w):
        return {n: sum((w >> b & 1) << i for i, b in enumerate(bits)) for n, bits in self.bits.items()}

    def text(self, values):
        ops = [f'L{values[n]}' if self.fields[n]['kind'] == 'lreg' else str(values[n]) for n in self.operands]
        return (self.mnemonic + ' ' + ','.join(ops)).strip()

    def accepts(self, n, values):
        """Lowest and highest value the mnemonic accepts for field n, or the list of values."""
        f = self.fields[n]
        if 'accepts_only' in f:
            return f['accepts_only']
        if 'accepts_when' in f and not condition(f['accepts_when'])(values):
            return range(1)
        if 'accepts' in f:
            return range(f['accepts'][0], f['accepts'][1] + 1)
        return range(1 << len(self.bits[n]))


def load(path=TABLE):
    return {n: Insn(n, d) for n, d in yaml.safe_load(open(path)).items()}
