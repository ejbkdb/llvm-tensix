#!/usr/bin/env python3
"""How large the runs of raw code are that write L0 to L7 in a function with SFPI. RUNS in gen.py comes from here.

  runs.py NAME=FOLDER [NAME=FOLDER ...]      each folder holds LLVM IR files (.ll), as for seams.py

A run is what spec/interfaces.md, section 8, calls one: pushed words with no SFPI operation of the program between, over branches and loops too.
For each run: the registers that its words touch or that sfpwritelreg gives or sfpreadlreg reads (in_use() is both), and the most vector values of the
program alive across one of its words. A value that lies in one of the run's registers counts once. Words of an SFPLOADMACRO are left out.
"""
import collections, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from seams import EFFECTS, NAME, effects, functions


def scan(path):
    out=[]
    for n,head,f in functions(open(path,errors='replace').read()):
        T={b:[(f.token(l),l) for l in ls] for b,ls in f.blocks.items()}
        op=lambda t: t and t[0]=='vector' and t[1] not in EFFECTS|{'sfpreadlreg','sfpwritelreg'}
        if not any(op(t) for v in T.values() for t,_ in v): continue
        uses=lambda l:{x for x in re.findall(NAME,l.split(' = ',1)[-1].split(', !')[0]) if x in f.vector}
        # places between operations, joined along the edges
        up={}
        def find(x):
            while up.setdefault(x,x)!=x: x=up[x]
            return x
        at={};last={}
        for b,v in T.items():
            k=0
            for i,(t,l) in enumerate(v):
                if op(t) or t and t[0]=='call': k+=1
                at[b,i]=(b,k)
            last[b]=(b,k)
        for b in T:
            for s in f.next[b]:
                if s in T: up[find(last[b])]=find((s,0))
        # liveness
        phi=collections.defaultdict(set)
        for b,ls in f.blocks.items():
            for l in ls:
                if ' = phi ' in l:
                    for v,p in re.findall(rf'\[ ({NAME}), %("[^"]+"|[\w.$-]+) \]',l):
                        if v in f.vector: phi[p].add(v)
        def through(b,live,see=None):
            live=set(live)
            for i in range(len(T[b])-1,-1,-1):
                t,l=T[b][i]; m=re.match(rf'\s+({NAME}) = ',l)
                if see: see(i,t,live)
                if m: live.discard(m[1])
                if ' = phi ' not in l: live|=uses(l)
            return live
        inn={b:set() for b in T}; change=True
        while change:
            change=False
            for b in T:
                new=through(b,phi[b].union(*(inn[s] for s in f.next[b] if s in T)))
                if new!=inn[b]: inn[b]=new; change=True
        R=collections.defaultdict(lambda:{'touch':set(),'wr':set(),'give':set(),'read':set(),'live':[]})
        fixed={}
        for b,v in T.items():
            for i,(t,l) in enumerate(v):
                r=R[find(at[b,i])]
                if t and t[0]=='push' and t[1] is not None:
                    e=effects(t[1])
                    if e[0]!='SFPLOADMACRO': r['touch']|=e[1]|e[2]; r['wr']|=e[2]
                elif t and t[0]=='vector' and t[1]=='sfpreadlreg':
                    k=int(re.search(r'i32 (\d+)',t[2])[1]); m=re.match(rf'\s+({NAME}) = ',l)
                    if m: fixed[m[1]]=k
                    if k<8: r['read'].add(k)
                elif t and t[0]=='vector' and t[1]=='sfpwritelreg':
                    k=int(re.search(r'i32 (\d+)\)?$',t[2])[1]); x=re.search(rf'({NAME})',t[2])
                    if k<8: r['give'].add(k); x and r.setdefault('g',{}).__setitem__(x[1],k)
        for b in T:
            def see(i,t,live):
                if t and t[0]=='push' and t[1] is not None and (lambda e:e[0]!='SFPLOADMACRO' and any(x<8 for x in e[1]|e[2]))(effects(t[1])): R[find(at[b,i])]['live'].append(set(live))
            through(b,phi[b].union(*(inn[s] for s in f.next[b] if s in T)),see)
        for r in R.values():
            touch={x for x in r['touch'] if x<8}; wr={x for x in r['wr'] if x<8}
            if not wr: continue
            kept=touch|r['give']|r['read']; g=r.get('g',{})
            other=max((len({v for v in L if not (fixed.get(v) in kept or g.get(v,-1) in kept-wr)}) for L in r['live']),default=0)
            out.append((len(kept),other,len(kept)+other,len(r['give']),len(r['read']),len(touch)))
    return out
if __name__=='__main__':
    from concurrent.futures import ProcessPoolExecutor
    with ProcessPoolExecutor(int(os.environ.get('JOBS',16))) as p:
        for a in sys.argv[1:]:
            n,d=a.split('=')
            fs=[f'{d}/{x}' for x in os.listdir(d) if x.endswith('.ll')]
            P=[r for r in p.map(scan,fs,chunksize=8) if r]
            print(n,len(fs),'files,',len(P),'with raw code that writes L0-L7 beside SFPI;',sum(map(len,P)),'runs, by run:')
            for i,k in enumerate(('registers of the run (touched, given, read)','other values alive across','together','given','read behind','touched by words')):
                c=collections.Counter(r[i] for x in P for r in x); print('   ',k,dict(sorted(c.items())))
            print('    runs of a program:',dict(sorted(collections.Counter(map(len,P)).items())),' largest "together" of a program:',dict(sorted(collections.Counter(max(r[2] for r in x) for x in P).items())))
