#!/usr/bin/env python3
"""Proves the encoding half of spec/instructions.yaml against Tenstorrent's assembler and disassembler.

  encoding.py [--count 1000] [--seed n]

For each instruction, from the table alone:
  words    --count random values in every field, every bit pattern allowed. The word goes through `.ttinsn`. Tenstorrent's disassembler
           must show the table's mnemonic and operands. A word with a value the mnemonic cannot hold (fields with `mnemonic: false`)
           or with a bit of `zero_bits` set must not be shown as this instruction.
  text     --count random operands from what the table says the mnemonic accepts. Tenstorrent's assembler must accept the text and give
           the word the table gives.
  refused  for each operand, values just outside what the table says. Tenstorrent's assembler must refuse them.
It relies on SFPI's tools in /opt/tenstorrent/sfpi.
What a pass proves: the table and Tenstorrent's tools agree on the words, the operands and what is refused.
What it does not prove: what an instruction does. That is for the documents and the card.
Evidence names INS-<name> for each instruction tried, and as failed each one with a difference in any of the three parts.
"""
import argparse, collections, os, random, re, struct, subprocess, sys, tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from table import ROOT, condition, load, rot, unrot
sys.path.insert(0, os.path.join(ROOT, 'tools', 'trace'))
import evidence

T = '/opt/tenstorrent/sfpi/compiler/bin/riscv-tt-elf-'
W = tempfile.mkdtemp(prefix='s1-')


def assemble(lines):
    """The stored word of each line, None where the assembler refused it."""
    bad, src, obj = set(), f'{W}/a.s', f'{W}/a.o'
    while True:
        with open(src, 'w') as f:
            # A refused line becomes a filler, so that the others keep their place.
            f.writelines(('.ttinsn 0x02000000' if i in bad else l) + '\n' for i, l in enumerate(lines))
        r = subprocess.run([T + 'g++', '-mcpu=tt-bh-tensix', '-c', '-o', obj, src], capture_output=True, text=True)
        if r.returncode == 0:
            break
        new = {int(n) - 1 for n in re.findall(r'\.s:(\d+):', r.stderr)} - bad
        if not new:
            sys.exit('encoding FAIL: the assembler stopped: ' + r.stderr[-1000:])
        bad |= new
    subprocess.run([T + 'objcopy', '-O', 'binary', '-j', '.text', obj, f'{W}/a.bin'], check=True)
    b = open(f'{W}/a.bin', 'rb').read()
    if len(b) != 4 * len(lines):
        sys.exit(f'encoding FAIL: {len(lines)} lines became {len(b)} bytes')
    return [None if i in bad else w for i, w in enumerate(struct.unpack(f'<{len(lines)}I', b))]


def disassemble():
    r = subprocess.run([T + 'objdump', '-d', '--no-show-raw-insn', '-M', 'no-aliases', f'{W}/a.o'], capture_output=True, text=True, check=True)
    return [re.sub(r'\s+', ' ', m[1]).strip() for m in re.finditer(r'^\s*[0-9a-f]+:\s+(.*)$', r.stdout, re.M)]


def parse(text):
    m, _, ops = text.partition(' ')
    return [m] + [o.strip() if o.strip()[:1] == 'L' else int(o, 0) for o in ops.split(',') if o.strip()]


def matches(insn, w, text):
    """Does the disassembler's text say what the table says about w? Signed fields may be printed either way round."""
    if not text.startswith(('tt', 'sfp')):
        return False
    got, v = parse(text), insn.decode(w)
    if got[0] != insn.mnemonic or len(got) != len(insn.operands) + 1:
        return False
    for g, n in zip(got[1:], insn.operands):
        f = insn.fields[n]
        if 'shown_when' in f and condition(f['shown_when'])(v):
            v = {**v, n: v[n] & (1 << f['shown_width']) - 1}
        if f['kind'] == 'lreg':
            if g != f'L{v[n]}':
                return False
        elif g not in ([v[n], v[n] - (1 << len(insn.bits[n]))] if f.get('signed') else [v[n]]):
            return False
    return True


def pick(insn, rng):
    """Random operand values the table says the mnemonic accepts. Modes come first: they decide which immediates are allowed."""
    v = {}
    for n in sorted(insn.operands, key=lambda n: 'accepts_when' in insn.fields[n]):
        c = insn.accepts(n, v)
        v[n] = rng.choice([c[0], c[-1]]) if rng.random() < 0.1 else rng.choice(c)
    # SFPLOADMACRO: bit 0 belongs to both the register and the offset, so the two operands must agree on it.
    shared = [(a, i, b, j) for a in v for b in v if a < b for i, x in enumerate(insn.bits[a]) for j, y in enumerate(insn.bits[b]) if x == y]
    for a, i, b, j in shared:
        v[a] = v[a] & ~(1 << i) | (v[b] >> j & 1) << i
    return v


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--count', type=int, default=1000)
    ap.add_argument('--seed', type=int, default=1)
    a = ap.parse_args()
    evidence.start('s1.encoding', target='none')
    rng, tab, fail = random.Random(a.seed), load(), collections.defaultdict(list)

    who, words, plain = [], [], []
    for insn in tab.values():
        free = [n for n, f in insn.fields.items() if f['kind'] != 'fixed']
        for k in range(a.count):
            v = {n: rng.getrandbits(len(insn.bits[n])) for n in free}
            # Three quarters of the words stay inside what the mnemonic can hold, the others set one more bit.
            hidden = [n for n in free if not insn.fields[n].get('mnemonic', True)]
            v.update({n: 0 for n in hidden})
            w, ok = insn.encode(v), True
            extra = [b for n in hidden for b in insn.bits[n]] + insn.d.get('zero_bits', [])
            if k % 4 == 3 and extra:
                w, ok = w | 1 << rng.choice(extra), False
            who.append(insn), words.append(w), plain.append(ok)
    stored = assemble([f'.ttinsn {w:#x}' for w in words])
    for insn, w, s, ok, t in zip(who, words, stored, plain, disassemble()):
        if s != rot(w):
            fail['words'].append(f'{insn.name}: .ttinsn {w:#x} is stored as {s:#x}')
        if matches(insn, w, t) != ok:
            fail['words'].append(f'{insn.name}: {w:#010x} is shown as `{t}`, the table says `{insn.text(insn.decode(w)) if ok else "not recognised"}`')

    who, vals = [], []
    for insn in tab.values():
        for k in range(a.count):
            who.append(insn), vals.append(pick(insn, rng))
    for insn, v, s in zip(who, vals, assemble([i.text(v) for i, v in zip(who, vals)])):
        if s is None or unrot(s) != insn.encode(v):
            fail['text'].append(f'{insn.name}: `{insn.text(v)}` gives {"a refusal" if s is None else hex(unrot(s))}, the table says {insn.encode(v):#x}')

    lines, who = [], []
    for insn in tab.values():
        for n in insn.operands:
            for _ in range(0 if insn.fields[n].get('unchecked') else 8):
                v = pick(insn, rng)
                c = list(insn.accepts(n, v))
                top = 1 << len(insn.bits[n])
                outside = {c[0] - 1, c[-1] + 1, top} | (set(range(top)) - set(c) if 'accepts_only' in insn.fields[n] else set())
                v[n] = rng.choice(sorted(outside))
                if insn.fields[n]['kind'] == 'lreg' and v[n] < 0:
                    continue
                if insn.fields[n]['kind'] == 'mode' and any('accepts_when' in f for f in insn.fields.values()):
                    v.update({m: 0 for m, f in insn.fields.items() if 'accepts_when' in f})
                lines.append(insn.text(v)), who.append(insn)
    for insn, l, s in zip(who, lines, assemble(lines)):
        if s is not None:
            fail['refused'].append(f'{insn.name}: the assembler accepts `{l}`, the table says it refuses')

    print(f'encoding: {len(tab)} instructions, seed {a.seed}: {len(words)} words read back, {len(vals)} lines of text written, {len(lines)} lines refused')
    for k, l in fail.items():
        names = collections.Counter(x.split(':')[0] for x in l)
        print(f'encoding: {len(l)} failures in "{k}": ' + ', '.join(f'{n} {c}' for n, c in names.most_common()))
        seen = collections.Counter()
        for x in l:
            seen[x.split(':')[0]] += 1
            if seen[x.split(':')[0]] <= 3:
                print('   ', x)
    wrong = {x.split(':')[0] for l in fail.values() for x in l}
    ids = [i.id for i in tab.values() if a.count > 0]
    failed = [i.id for i in tab.values() if i.name in wrong]
    print('encoding: covers ' + ' '.join(i for i in ids if i not in failed))
    print('encoding FAIL' if fail else 'encoding PASS')
    evidence.write('s1.encoding', target='none', seed=a.seed, ids=ids, failed_ids=failed, failures=[f'{k}: {x}' for k, l in fail.items() for x in l],
                   counts={'instructions': len(tab), 'words_read_back': len(words), 'lines_written': len(vals), 'lines_refused': len(lines)},
                   compilers={'reference': (T + 'g++', None)})
    sys.exit(bool(fail))


if __name__ == '__main__':
    main()
