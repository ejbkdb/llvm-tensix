#!/usr/bin/env python3
"""Checks that the behaviour half of spec/instructions.yaml and spec/hazards.md points at real sources.

  lint.py [--docs /ref/isa-docs]

  ids       every entry has one ID, INS-<name>, and every HAZ- ID it names is a row of hazards.md. No ID appears twice.
  sources   every file and line named exists in the documents.
  mask      each vector instruction states its use of the lane mask, and the line it names is about it. If it says "obeys", the line tests
            LaneEnabled or LaneFlags.
  cycles    the line named is the row of the instruction itself in the documents' table.
  registers the register fields (VA, VB, VC, VD) the functional model indexes LReg with are the ones the table lists as read or written,
            no more and no fewer.
It relies on the documents (tt-isa-documentation).
What a pass proves: every entry names a source that exists, and the vector instructions agree with the functional models on registers and mask.
What it does not prove: that a sentence was understood correctly, or that the hardware does what the documents say. That takes a card test.
Evidence names each INS- and HAZ- ID that was looked at, and as failed each one with a problem.
"""
import argparse, collections, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from table import ROOT, load
sys.path.insert(0, os.path.join(ROOT, 'tools', 'trace'))
import evidence

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument('--docs', default='/ref/isa-docs')
a = ap.parse_args()
evidence.start('s1.lint', target='none')
DOCS = a.docs + '/TensixTile/TensixCoprocessor/'
bad = []
pages = {}


def page(name):
    if name not in pages:
        for d in (DOCS, DOCS + '../'):
            if os.path.exists(d + name):
                pages[name] = [l.rstrip('\n') for l in open(d + name)]  # not split('\n'): that adds a line after the last
                break
        else:
            pages[name] = None
    return pages[name]


def refs(text):
    """Every (page, first line, last line) in a source text such as "SFPLE.md:47, 55; VectorUnit.md:32"."""
    for name, lines in re.findall(r'([\w/]+\.md):(\d[\d\-, ]*)', text):
        for r in re.findall(r'\d+(?:-\d+)?', lines):
            lo, _, hi = r.partition('-')
            yield name, int(lo), int(hi or lo)


def lines_of(where, text):
    out = []
    for name, lo, hi in refs(text):
        p = page(name)
        if p is None or not 1 <= lo <= hi <= len(p):
            bad.append(f'{where}: {name}:{lo}-{hi} does not exist')
        else:
            out.append('\n'.join(p[lo - 1:hi]))
    return out


hazards = open(os.path.join(ROOT, 'spec', 'hazards.md')).read()
rows = re.findall(r'^\| (HAZ-\d{3}) \|(.*)$', hazards, re.M)
for k, n in collections.Counter(i for i, _ in rows).items():
    if n > 1:
        bad.append(f'{k}: {n} rows')
for i, r in rows:
    if not lines_of(i, r):
        bad.append(f'{i}: no source line')
    if not re.search(r'documented|inferred|measured|retired', r):
        bad.append(f'{i}: no confidence')

tab, nrefs = load(), 0
for n, insn in tab.items():
    d = insn.d
    if d['id'] != f'INS-{n}':
        bad.append(f'{n}: ID {d["id"]}')
    if d['confidence'] not in ('documented', 'measured', 'inferred'):
        bad.append(f'{n}: confidence {d["confidence"]}')
    for h in d.get('hazards', []):
        if h not in dict(rows):
            bad.append(f'{n}: {h} is not a row of hazards.md')
    for text in (str(d['source']), str(d['status']), str(d.get('note', '')), *map(str, d.get('restrictions', [])), *map(str, d.get('effects', []))):
        nrefs += len(lines_of(n, text))
    if 'cycles' in d:
        for t in lines_of(n, d['cycles']['source']):
            nrefs += 1
            base = 'RMWCIB' if n.startswith('RMWCIB') else n
            if d['unit'] in ('vector', 'matrix', 'scalar', 'config') and f'`{base}`' not in t:
                bad.append(f'{n}: the cycles source does not name it: {t[:80]}')
    if d['unit'] != 'vector':
        continue
    m = d['mask']
    src = lines_of(n, m['source'])
    nrefs += len(src)
    if not src or not m['use']:
        bad.append(f'{n}: no mask behaviour')
    want = r'LaneEnabled|LaneFlags' if m['use'].startswith('obeys') else r'LaneEnabled|LaneFlags|Does nothing'
    if not any(re.search(want, t) for t in src):
        bad.append(f'{n}: the mask source does not mention the lane mask')
    if m['changes'] != 'never':
        src = lines_of(n, m['changes_source'])
        nrefs += len(src)
        if not any(re.search(r'LaneFlags|ROW_MASK|LaneConfig|LoadMacro|SFPABS', t) for t in src):
            bad.append(f'{n}: the source for changing the mask does not show it')
    # Registers: compare with the functional model's own subscripts. VB = VD in models of two-operand instructions.
    model = '\n'.join(lines_of(n, d['source']))
    quasar = r'TTArchitecture == Quasar'
    named = {x for l in model.split('\n') for x in re.findall(r'LReg\[(V[ABCD])\]', l if quasar not in l else l.split(':')[-1])}
    if 'uint32_t VB = VD;' in model or n in ('SFPAND', 'SFPOR'):
        named = named - {'VB'} | {'VD'}
    if re.search(r'LReg\[Imm12 & 15\]', model):
        named.add('VB')
    if re.search(r'LReg\[v?b\]', model):
        named.add('VB' if n in ('SFPAND', 'SFPOR') else 'VD')
    for lower, upper in (('va', 'VA'), ('vd', 'VD'), ('vc', 'VC')):
        if re.search(r'LReg\[%s\]' % lower, model) and (lower != 'vc' or n in ('SFPADDI', 'SFPMULI')):
            named.add('VD' if lower == 'vc' else upper)
    have = {r['lreg'].upper() for r in d['reads'] + d['writes'] if isinstance(r.get('lreg'), str)}
    if n in ('SFPLOADMACRO', 'SFPCONFIG'):
        continue  # their register use is in the notes: a configuration, or LReg[0] and the constants
    if named != have:
        bad.append(f'{n}: the functional model uses {sorted(named)}, the table {sorted(have)}')

for b in bad:
    print('   ', b)
print(f'lint: {len(tab)} instructions, {len(rows)} hazard rows, {nrefs} source lines of instructions, {len(bad)} problems')
wrong = {b.split(':')[0] for b in bad}
ids = [i.id for i in tab.values()] + [i for i, _ in rows]
failed = [i.id for n, i in tab.items() if n in wrong] + [i for i, _ in rows if i in wrong]
print('lint: covers ' + ' '.join(i for i in ids if i not in failed))
print('lint FAIL' if bad else 'lint PASS')
evidence.write('s1.lint', target='none', ids=ids, failed_ids=failed, failures=bad, counts={'instructions': len(tab), 'hazard_rows': len(rows), 'source_lines': nrefs},
               notes='Shows that the sources exist and were read consistently, not that the hardware behaves so.')
sys.exit(bool(bad))
