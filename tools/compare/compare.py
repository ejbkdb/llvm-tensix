#!/usr/bin/env python3
"""GCC and LLVM side by side: writes the generated part of docs/what-works.md from the recorded results.

  tools/compare/compare.py [--check]      --check writes nothing, and fails if the page is not up to date

The numbers come from the newest record in evidence/ of each check, never from this file. A record counts if it is of LLVM, or on the card, and is not withdrawn. Only the rows of
differences.tsv are written by hand: what the two compilers do differently, each with an ID that has to exist in docs/ or spec/.
What it does not do: judge. It says what the records say, and docs/status.md says whether a requirement is met.
"""
import collections, glob, json, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(f'{HERE}/../..')
PAGE, BEGIN, END = f'{ROOT}/docs/what-works.md', '<!-- begin compare -->\n', '<!-- end compare -->'
PROCS = {'brisc': 'Reader or writer (brisc)', 'ncrisc': 'Reader or writer (ncrisc)', 'trisc0': 'Unpack (trisc0)', 'trisc1': 'Math (trisc1)', 'trisc2': 'Pack (trisc2)'}
MODELS = {'inkling': 'Inkling', 'qwen': 'Qwen (Lottolabs)', 'recursive_tbd': '`recursive_tbd`'}


def records():
    gone = open(f'{ROOT}/evidence/withdrawn.yaml').read()
    out = []
    for path in glob.glob(f'{ROOT}/evidence/*.json'):
        name = os.path.basename(path)
        if name not in gone and (when := re.search(r'-(\d{8}T\d{6}Z)-', name)):
            with open(path) as f:
                r = json.load(f)
            command = r.get('command') or ''
            out.append((when[1], name, r, command if isinstance(command, str) else ' '.join(command)))
    return sorted(out, key=lambda x: x[:2], reverse=True)


ALL = records()
COMMIT = None       # the LLVM of the page. Every row but those of the card has to be of this one: newer records can be of a compiler on a branch


def newest(check, *words, without=(), target=None, has=None, clang=True, by=''):
    """The newest record of a check whose command has these words: (counts, link, LLVM commit, record)."""
    for _, name, r, command in ALL:
        llvm = (r.get('llvm') or {}).get('commit')
        if (r.get('check') == check and llvm and (target == 'card' or not clang or COMMIT in (None, llvm)) and llvm.startswith(by) and ('clang' in str(r.get('compilers', {}).get('test'))) == clang and (not target or r['target'] == target) and all(re.search(w, command) for w in words) and not any(re.search(w, command) for w in without)
                and (not has or has in (r.get('counts') or {}))):
            return r['counts'], f'[{check}](../evidence/{name})', llvm[:9], r
    sys.exit(f'compare: no record of {check} {" ".join(words)}' + (f' with LLVM {COMMIT[:9]}' if COMMIT else ''))


def n(x):
    return f'{x:,}' if isinstance(x, int) else str(x)


def percent(gcc, llvm):
    return f'{(llvm / gcc - 1) * 100:+.1f} %' if gcc else ''


def table(head, rows):
    return '\n'.join(['| ' + ' | '.join(head) + ' |', '|' + '---|' * len(head)] + ['| ' + ' | '.join(n(c) for c in r) + ' |' for r in rows]) + '\n'


def sizes(c, gcc):
    """Bytes by model and processor: [programs, GCC, LLVM]. The caches have GCC's binaries of the models. recursive_tbd has none there, so a run of V5 with GCC gives its size."""
    got = collections.defaultdict(lambda: [0, 0, 0])
    for k, v in c.items():
        if m := re.fullmatch(r'programs (\w+) (\w+)', k):
            key = f'{m[1]} {m[2]}'
            theirs = c.get(f'bytes {key}, GCC') or gcc.get(f'bytes {key}')
            if not theirs:
                sys.exit(f'compare: no size with GCC for {key}')
            for who in (('model', m[1]), ('proc', m[2]), ('all', '')):
                for i, x in enumerate((v, theirs, c[f'bytes {key}'])):
                    got[who][i] += x
    return got


def random_rows():
    kinds = (('C++', ['--count 4000'], ['--conditions', '--ir']), ('C++ with conditions', ['--conditions 6', '--seed 5154'], ['--ir']), ('C++ with conditions, new programs', ['--conditions 6', '--count 4000'], ['--ir']),
             ('LLVM IR', ['--ir'], ['--conditions']), ('LLVM IR with conditions', ['--ir', '--conditions 6'], []))
    own = r'--(raw|lregs|cregs|pushed|sfpi|kind)\b'
    for what, words, without in kinds:
        c, link, _, r = newest('v3.random', r'gen/run\.py', r'clang\+\+', *words, without=[*without, own])
        refused = c['refused for registers']
        yield [what, c['programs'], c['programs'], 0, 0, c['passed'], c['programs'] - c['passed'] - refused, refused, 0, c['refused by GCC or not in the simulator'], link]
    for what, words, without in (('Values in fixed registers', ['--lregs'], []), ('Configuration registers changed', ['--cregs'], []), ('Raw instructions beside vector code, as in real kernels', ['--raw kernel'], []),
                                 ('The same, many registers in use', ['--raw'], ['--raw kernel', '--raw chosen'])):
        c, link, _, r = newest('v3.random', r'gen/run\.py', r'clang\+\+', *words, without=without, has='GCC right')
        refused = c['refused for registers']
        yield [what, c['programs'], c['GCC right'], c.get('GCC wrong', 0), c.get('GCC no result', 0), c['passed'], c['other failures'], refused,
               c['refused for registers, GCC not right either'], c.get('not in the simulator', 0), link]
    c, link, _, r = newest('b4.pushed', 'pushed.py')
    yield ['Instructions pushed by hand', c['programs'], c['programs'] - c['wrong with GCC'] - c['refused by GCC'], c['wrong with GCC'], c['refused by GCC'], c['passed'],
           c['programs'] - c['passed'] - c['refused for registers'] - c.get('refused for registers, GCC not right either', 0) - c['refused by GCC'], c['refused for registers'], c.get('refused for registers, GCC not right either', 0), 0, link]


def page():
    global COMMIT
    v5, v5l, commit, r5 = newest('v5', '--full', has='bytes recursive_tbd trisc1')
    COMMIT = r5['llvm']['commit']
    gcc5, _, _, _ = newest('v5', '--sets recursive_tbd', has='bytes recursive_tbd trisc1', clang=False)
    v4a, v4al, _, r4 = newest('v4a', '--full', target='simulator')
    v4b, v4bl, _, _ = newest('v4b', target='simulator')
    v2, v2l, _, _ = newest('v2', without=['--part', '--tests', '--mode', '--ir'], target='simulator', has='functions with more instructions')
    with open(f'{ROOT}/checks/v4/expected/llk.tsv') as f:
        gcc = v4a['tests'] - sum(1 for l in f if l.strip() and not l.startswith('#'))     # the list has the tests that do not pass with GCC
    builds = sum('does not build, GCC passed' in x for x in r4['failures'])
    real, by = sum(v5[k] for k in (*MODELS, 'ttlab')), sizes(v5, gcc5)
    whole = by['all', '']
    card, cardl, cardc, _ = newest('v6', r'v6/run\.py', r'clang\+\+', '--runs 3', target='card', without=['--kernels', '--procs'], has='kilocycles_per_frame_median_resident_test')
    g, l = (card[f'kilocycles_per_frame_median_resident_{x}'] for x in ('ref', 'test'))
    rand = list(random_rows())
    total = [sum(r[i] for r in rand) for i in range(1, 10)]
    out = [f'Generated by `tools/compare/compare.py` from the newest records in `evidence/`. Do not edit. GCC is Tenstorrent\'s, from SFPI 7.94.0. LLVM is this port at `{commit}`, unless a row names another commit.',
           'Models are compared with the GCC that built them: 7.67.0 for Inkling and Qwen, 7.76.0 for `tt-lab`.\n',
           '## In short\n',
           table(['What', 'GCC', 'LLVM', 'Difference', 'Record'], [
               ['Real kernels that build', real, real, '0', v5l],
               ['Their size, bytes', whole[1], whole[2], percent(whole[1], whole[2]), v5l],
               ['Tenstorrent\'s kernel library tests that pass, of ' + n(v4a['tests']), gcc, v4a['passed'], f'{v4a["passed"] - gcc:+,}. {builds} do not build with LLVM', v4al],
               ['tt-metal operations with the right result, of ' + n(v4b['programs']), v4b['programs'], v4b['equal'], n(v4b['equal'] - v4b['programs']), v4bl],
               [f'`recursive_tbd` on the card, million cycles a frame (LLVM {cardc})', f'{g / 1000:.3f}', f'{l / 1000:.3f}', percent(g, l) + ', the same bits', cardl],
               ['Random programs, all kinds: right, of ' + n(total[0]), total[1], total[4], f'{total[4] - total[1]:+,}', 'below'],
               ['- wrong result without a message', total[2], total[5], f'{total[5] - total[2]:+,}', 'below'],
               ['- refused, a crash or no result', total[3], total[6] + rand[-1][4], f'{total[6] + rand[-1][4] - total[3]:+,}', 'below'],
               ['- not in these numbers: LLVM refuses it and GCC is not right either', total[7], total[7], '', 'below'],
               ['Inkling and Qwen on the card', 'run', 'Inkling runs, other answers. Qwen needs one program from GCC, then the same answers', '', ''],
           ]),
           'GCC and LLVM can both be wrong in random programs, because most of them are made to be hard.\n\nOn the simulator no real kernel and no kernel library test that ran was wrong. On the card the answers of Inkling differ (ISS-016). The one wrong random program is a fault of the generator, repaired since: GCC refuses it too.\n',
           '## Size of real kernels\n',
           table(['Programs', 'Number', 'GCC, bytes', 'LLVM, bytes', 'Difference'],
                 [[v, *by['proc', k], percent(*by['proc', k][1:])] for k, v in PROCS.items()] + [[v, *by['model', k], percent(*by['model', k][1:])] for k, v in MODELS.items()] + [['**All**', *whole, percent(*whole[1:])]]),
           f'From {v5l}. `tt-lab`\'s {v5["ttlab"]} firmware programs build with both compilers and are not in the sizes.\n',
           f'## Speed of `recursive_tbd` on the card\n']
    rows = []
    for what, procs in (('Every kernel', None), ('Math alone', 'trisc1'), ('Unpack alone', 'trisc0'), ('Pack alone', 'trisc2'), ('Reader alone', 'ncrisc'), ('Writer alone', 'brisc')):
        c, link, who, _ = (card, cardl, cardc, 0) if not procs else newest('v6', r'v6/run\.py', f'--procs {procs}', by=cardc, target='card', has='kilocycles_per_frame_median_resident_test')
        a, b = (c[f'kilocycles_per_frame_median_resident_{x}'] for x in ('ref', 'test'))
        rows.append([what, f'{a / 1000:.3f}', f'{b / 1000:.3f}', percent(a, b), link])
    out += [table(['From LLVM, the rest from GCC', 'GCC, million cycles a frame', f'LLVM {cardc}', 'Difference', 'Record'], rows),
            'Every run gave GCC\'s bits. A difference of 0.001 million is within what two runs of GCC differ by.\n',
            '## Tenstorrent\'s compiler tests\n',
            table(['What', 'Compared', 'The same as GCC', 'Different'], [
                ['Tests accepted or refused as they should be', v2['tests judged by effect'], v2['accepted or rejected as they say'], f'{v2["accepted by decision"]}, on purpose'],
                ['Functions with the same result in every lane', v2['functions run'], v2['functions that agree'], f'{v2["functions run"] - v2["functions that agree"]}, each one of [the known issues](testing.md#known-issues) or new'],
                ['Functions with the same number of each instruction', v2['functions compared by count'], v2['functions compared by count'] - sum(v2[f'functions with {x} instructions'] for x in ('more', 'fewer', 'other')),
                 f'LLVM has more in {v2["functions with more instructions"]}, fewer in {v2["functions with fewer instructions"]}, some more and some fewer in {v2["functions with other instructions"]}']]),
            f'From {v2l}.\n',
            '## Random programs\n',
            table(['Kind', 'Programs', 'GCC right', 'GCC wrong', 'GCC no result', 'LLVM right', 'LLVM wrong', 'LLVM refuses', 'Beside them: LLVM refuses, GCC not right either', 'Beside them: GCC refuses, or not in the simulator', 'Record'], rand),
            '- In the first five kinds GCC is the answer key. A program for which it gives no result is replaced, so GCC is right in all of them by the way they are chosen.',
            '- In the others the meaning of the program is the answer key, worked out by the generator.',
            '- Programs that LLVM refuses and GCC does not get right either are replaced and have a column of their own. So the other columns compare the two compilers and are no share of all programs.',
            '- "No result" is a refusal or a crash of GCC. LLVM\'s refusals are all "more vector values are needed than there are registers".\n']
    kinds = collections.defaultdict(list)
    for l in open(f'{HERE}/differences.tsv'):
        if l.strip() and not l.startswith('#'):
            kind, *row = l.rstrip('\n').split('\t')
            where = next((p for p in [*glob.glob(f'{ROOT}/docs/decisions/{row[0]}*'), f'{ROOT}/docs/findings.md', *sorted(glob.glob(f'{ROOT}/spec/**/*.*', recursive=True))] if re.search(rf'\b{row[0]}\b', p if '/decisions/' in p else open(p).read())), None)
            if len(row) != (6 if kind == 'gcc' else 4) or not where:
                sys.exit(f'compare: differences.tsv: {l.strip()[:90]}: needs kind, a known ID, what, GCC, LLVM, and for gcc the releases and what to write instead')
            kinds[kind].append([*row[1:], f'[{row[0]}]({os.path.relpath(where, ROOT + "/docs")})'])
    for kind, title in (('llvm', 'Where LLVM is not as good as GCC'), ('gcc', 'Where GCC gives a wrong result without a message'), ('stop', 'Programs that stop one of them'), ('choice', 'Different or equal on purpose')):
        out += [f'## {title}\n', table(['What the program does', *(['Seen in SFPI', 'GCC', 'LLVM', 'What to do with GCC'] if kind == 'gcc' else ['GCC', 'LLVM']), 'More'], kinds.pop(kind))]
    if kinds:
        sys.exit(f'compare: differences.tsv: unknown kind {list(kinds)}')
    return '\n'.join(out).rstrip('\n') + '\n'


if __name__ == '__main__':
    text = page()
    with open(PAGE) as f:
        old = f.read()
    if old.count(BEGIN) != 1 or old.count(END) != 1:
        sys.exit(f'compare: docs/what-works.md needs {BEGIN.strip()} and {END} once each')
    new = old[:old.index(BEGIN) + len(BEGIN)] + text + old[old.index(END):]
    if '--check' in sys.argv:
        if new != old:
            sys.exit('compare: docs/what-works.md is not up to date. Run tools/compare/compare.py')
    else:
        with open(PAGE, 'w') as f:
            f.write(new)
    print('compare: PASS')
