"""Trial for lgamma: fold SFPMOV_CG x,1 (sign change) into the SFPMAD_CG/SFPADD_CG/SFPMUL_CG that uses it. One block, SSA is gone, so the
source may not be redefined in between."""
import re, sys
L = open(sys.argv[1]).read().split('\n'); n = 0; B = next(i for i, x in enumerate(L) if x.startswith('body:'))
for i, l in enumerate(L):
    if i < B: continue
    m = re.match(r'\s+(?:dead )?undef (%\d+):sfpr|\s+(%\d+):sfpr = SFPMOV_CG undef (%\d+)(?:\([^)]*\))?, (\S+), 1,', l)
    if not m or not m.group(2): continue
    d, s = m.group(2), m.group(4).replace('killed ', '')
    uses = [j for j, x in enumerate(L) if j > B and j != i and re.search(re.escape(d) + r'\b', x) and 'class:' not in x]
    if len(uses) != 1: print('not one use', l.strip()[:80], file=sys.stderr); continue
    j = uses[0]; u = re.match(r'(.* = SFP(MAD|MUL|ADD)_CG (?:undef )?%\d+(?:\(tied-def 0\))?, )(.*?)(, implicit.*)', L[j])
    if not u or any(re.match(r'\s+(undef )?' + re.escape(s) + r':', x) for x in L[i:j]): print('no', L[j].strip()[:120], file=sys.stderr); continue
    o = u.group(3).split(', '); k = [x for x, y in enumerate(o[:-1]) if y.split(' ')[-1] == d]
    for x in k:
        o[x] = s
        o[-1] = str(int(o[-1]) ^ (2 if (u.group(2) == 'MAD' and x == 2) or (u.group(2) == 'ADD' and x == 1) else 1))
    L[j] = u.group(1) + ', '.join(o) + u.group(4); L[i] = ''; n += 1
open(sys.argv[2], 'w').write('\n'.join(L)); print('folded', n)
