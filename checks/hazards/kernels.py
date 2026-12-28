#!/usr/bin/env python3
"""Runs check.py over compiled programs and says where each missing wait comes from.

  kernels.py --out FOLDER [--judge] [--jobs N] [--limit N] [--stuck SECONDS] [--mem GB] [--most GB] FOLDER or ELF...

Every linked RISC-V program is read, whatever its name and its core: brisc, ncrisc and erisc can push Tensix instructions too. A file named *.elf that is none could not be
read, and --judge fails. Any other file, a link to a folder and what --limit leaves out are named and counted as not judged.
Each different ELF (by SHA-256) is checked once. The debug information gives the source line of both instructions, innermost inlined
function first. FOLDER/results.jsonl gets one line per program as it finishes, and a second run continues from there. Each line has a digest of the
program, of the checker's files and of the tables in spec/. A line for another program, checker or table is not used, and the program is searched again. So is one that could not be read.
All searches together take at most --mem (nine tenths of what is free), one program at most --most. A program that needs more is one that could not be read.
Findings with the same row, instructions and source lines are one group. FOLDER/groups.json has every group with its number
of findings and programs and one example; FOLDER/errors.txt has programs that could not be read.
  hand-written  the programmer chose the instruction, and GCC adds no waits. True of every coprocessor instruction and RISC-V access that the
                compiler never makes by itself. A vector instruction, TTINCRWC or TTREPLAY can be the compiler's, so it counts as hand-written
                only if its source line, or that of a caller it is inlined into, names it in a TTI_, TT_ or TT_OP_ macro, or if it is pushed by a store that
                the source itself writes to TENSIX_INST_BASE (stored_by_hand).
  compiler      its innermost source is SFPI's own headers: chosen for a vector expression.
  undecided     neither can be shown: no line number, no source file, or a line without such a macro.
  unknown       what stands in front of or behind a recording that nothing is seen to play (check.py, "anything"). Or the line table has a row for the
                instruction, with line 0. LLVM writes that when it merges equal code from two places. The instruction
                can be from a macro or from the compiler, and nothing in the program says which.
A pair of two different halves is `mixed`. One with an undecided half is `undecided`. One with an unknown half and no undecided one is `unknown`,
unless the other half is the compiler's: then it is `mixed`, because one chosen instruction is enough.

Behind a pair that is not the compiler's the search goes on, because a pair of the compiler can follow on the same path (check.py, Authors).

--judge says whose the missing waits are. Exit code 0: only the programmer's. 1: at least one is the compiler's, and a line says so with the
word "compiler"; or no program was finished for --stuck seconds, and a line names those it waited for; or there was nothing to judge, or a program that could not be read or followed. Every pair is the compiler's unless both halves
are hand-written, its origin is unknown, or spec/hazards.md, "Places where the wait is the programmer's", lists the place with a reason. Pairs of
unknown origin are printed and counted, and do not change the exit code. The same holds for a pair in a recording that nothing is seen to play. These are counted apart.
"not followed" names the places where a recording goes on behind a return: a pair there is not seen. So --judge fails for them, with a line that does not say "compiler".
"not judged" says how many Tensix instructions of the programs no search has looked at, why, of which unit, and who wrote them.
What it relies on: debug information with right source lines, and the source files being where they were when the kernels were compiled. If one is missing that a verdict
needs, --judge fails and names it, because nobody can say whose the pair is.
What a pass proves: no wait is missing in these programs next to an instruction the compiler chose or may have chosen, outside the listed places.
What it does not prove: anything about the printed pairs of unknown origin, which can hide a wait that the compiler missed; that a missing wait does or does not do harm; or that the compiler left the programmer's own waits in their place. If it
moved or dropped one between two hand-written instructions, the pair still counts as hand-written.
"""
import argparse, collections, concurrent.futures, errno, functools, gc, hashlib, json, os, re, resource, struct, subprocess, sys, tempfile, traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pool
from check import Authors, check
from program import UNFOLLOWED
from table import ROOT

A2L = '/opt/tenstorrent/sfpi/compiler/bin/riscv-tt-elf-addr2line'
LOST = 'not judged: '          # begins the name of a limit
SHORT = 'out of memory'
BY_HAND = 'a store to the instruction buffer in the source'          # stands where a function's name does, behind the last frame
OBJDUMP = '/opt/tenstorrent/sfpi/compiler/bin/riscv-tt-elf-objdump'


def files_in(place):
    """Every file under a folder, or the file itself. A link to a folder counts as a file, because os.walk does not go in."""
    if not os.path.isdir(place):
        return [place]
    return [f'{d}/{f}' for d, below, files in os.walk(place) for f in files + [b for b in below if os.path.islink(f'{d}/{b}')]]


def no_program(head):
    """Why these first bytes of the file are no program that can be judged, or None."""
    if head[:4] != b'\x7fELF':
        return 'no ELF file'
    kind, machine = struct.unpack_from('<HH', head.ljust(20, b'\0'), 16)
    return None if (kind, machine) == (2, 243) else 'no linked RISC-V program'          # ET_EXEC, EM_RISCV


GB = 1 << 30
MOST = 4                       # GB. The largest of V5 needs 0.93: GCC's build of attn_prefill_compute


def free_memory():
    """Bytes that this machine, or the container this runs in, has left."""
    left = [int(l.split()[1]) * 1024 for l in open('/proc/meminfo') if l.startswith('MemAvailable')]
    try:
        most, used = (open(f'/sys/fs/cgroup/memory.{f}').read().strip() for f in ('max', 'current'))
        cache = int(re.search(r'^inactive_file (\d+)', open('/sys/fs/cgroup/memory.stat').read(), re.M)[1])
        left += [int(most) - int(used) + cache] if most != 'max' else []
    except (OSError, TypeError):
        pass                                                    # no container
    return min(left)


def one(path, most):
    """most: how many bytes this program may take above what the process has now, so that one odd program does not take the others down. Only memory that can be
    written counts. A new process also has address space that its parent reserved for its threads, up to 64 MB for each, and a limit on that lets as much more through."""
    now, (soft, hard) = int(open('/proc/self/statm').read().split()[5]) * resource.getpagesize(), resource.getrlimit(resource.RLIMIT_DATA)
    resource.setrlimit(resource.RLIMIT_DATA, (now + int(most), hard))
    try:
        return search(path)
    except MemoryError:
        pass                                                    # what the search held is free only behind this block, and until then nothing can be made
    except OSError as e:
        if e.errno != errno.ENOMEM:                             # a new process did not fit
            raise
    finally:
        resource.setrlimit(resource.RLIMIT_DATA, (soft, hard))
    gc.collect()
    return path, None, None, SHORT


def search(path):
    try:
        prog, found, where = read(path)
    except MemoryError:
        raise
    except Exception as e:
        if getattr(e, 'errno', None) == errno.ENOMEM:
            raise
        return path, None, None, traceback.format_exc()
    rows = []
    for f in found:
        rows.append(dict(id=f.haz, certain=f.certain, alone=f.alone, unplayed=f.unplayed, text=f.text, first=f.first.text(), second=f.second.text(), addr=[f.first.addr, f.second.addr],
                         src=[where.get(x.addr, []) for x in (f.first, f.second)]))
    lost = collections.Counter(f'{LOST}{why}, {w.unit if w.insn else "not known"}, {origin(w.text(), where.get(a, []))}' for (a, _, _), (w, why) in prog.unjudged.items())
    return path, rows, {k: v for k, v in (prog.limits + lost).items() if v}, sum(n.kind == 'tt' for n in prog.issued)


def search_all(files, jobs, most, memory, stuck):
    """What search() gives for each file, as they finish. All processes together keep within `memory` bytes: each gets an equal share, and the programs that do not fit
    into theirs come again, with twice as much and half as many at a time, up to `most` bytes for one."""
    share = min(most, memory / jobs)
    while files:
        again = []
        for _, r in pool.each(functools.partial(one, most=share), files, max(1, min(jobs, int(memory // share))), stuck):
            if r[3] != SHORT:
                yield r
            elif share < most:
                again.append(r[0])
            else:
                yield (*r[:3], f'needs more than {share / GB:.3g} GB')
        files, share = again, min(most, 2 * share)


def read(path, prog=None, rows=None):
    """The program, its findings, and where each instruction is from: address -> [(function, file:line)], innermost first. The findings include
    those on a path behind a pair that is not the compiler's. check.check() alone leaves them out, so whoever lets some findings pass because
    the programmer wrote them has to start from here. prog: the program, if it is read already. rows: only these rows."""
    sources = []
    prog, found = check(prog or path, rows, authors=lambda prog: sources.append(Sources(path, prog)) or sources[0])
    return prog, found, sources[0].where


class Sources(Authors):
    """Authors by the debug information. What --judge does not count is blameless."""

    def __init__(self, path, prog):
        self.where, self.listed, self.known = locate(path, {n.addr for n in prog.issued} | {a for a, _, _ in prog.unjudged}), places(), {}
        words = [(n.addr, n.text()) for n in prog.issued if n.tt] + [(a, w.text()) for (a, _, _), (w, _) in prog.unjudged.items()]
        stores = {a for a, text in words if prog.elf.code.get(a, 0) & 127 == 0x23 and origin(text, self.where.get(a, [])) == 'undecided'}
        for a, loc in stored_by_hand(path, stores).items():
            self.where[a] = [*self.where[a], (BY_HAND, loc)]

    def rank(self, haz, n):
        """0: at a place that spec/hazards.md lists. 1: hand-written, or unknown. 2: the compiler's, or undecided."""
        key = haz, n.addr, n.text().split()[0]
        if key not in self.known:
            src = self.where.get(n.addr, [])
            self.known[key] = (0 if excused(dict(id=haz, src=[src]), self.listed) else
                               1 if origin(n.text(), src) in ('hand-written', 'unknown') else 2)
        return self.known[key]

    def blameless(self, haz, first, second):
        ranks = self.rank(haz, first), self.rank(haz, second)
        return min(ranks) == 0 or max(ranks) == 1

    def hides(self, haz, first, again):
        return self.rank(haz, again) >= self.rank(haz, first)


def symbolizer():
    return os.environ.get('LLVM_SYMBOLIZER') or os.environ.get('LLVM_BUILD', '') + '/bin/llvm-symbolizer'


def reader(path):
    """The command that turns addresses into source lines. GNU addr2line 2.47 reads LLVM's line tables wrongly: it says `mangled line number section`, goes on, and leaves
    out callers of inlined functions. In the user's engine a third of the instructions had other frames. On GCC's programs both give the same."""
    with open(path, 'rb') as f:
        if b'clang version' not in f.read():
            return A2L, '-a', '-i', '-f', '-C'
    tool = symbolizer()
    if not os.path.exists(tool):
        raise RuntimeError(f'{path} is from LLVM, and there is no llvm-symbolizer to read its lines: set LLVM_SYMBOLIZER')
    return tool, '--output-style=GNU', '-a', '-i', '-f', '-C'


def locate(path, addrs):
    """Address -> [(function, file:line)], innermost first."""
    addrs, where = sorted(addrs), {}
    if addrs:
        # Read line by line, each different line kept once: with deep inlining the answer has hundreds of megabytes.
        cur = None
        with tempfile.TemporaryFile('w+') as asked:
            asked.write('\n'.join(map(hex, addrs)))
            asked.seek(0)
            with subprocess.Popen([*reader(path), '-e', path], stdin=asked, stdout=subprocess.PIPE, text=True) as p:
                for l in map(str.rstrip, p.stdout):
                    if re.match(r'0x[0-9a-f]+$', l):
                        cur = where.setdefault(int(l, 16), [])
                    elif cur is not None and l:
                        cur.append(sys.intern(l))
        # llvm-symbolizer writes line 0 for both too. Without a line table it takes the name of the file from the symbol table, and there it has no folder.
        for l in where.values():
            if len(l) > 1 and l[1].endswith(':0') and not l[1].startswith(('/', '??')):
                l[1] = l[1][:-1] + '?'
        # addr2line writes "?" both for line 0 and where the program has no line table. Only the first is written as 0 here.
        nowhere = [a for a, l in where.items() if len(l) > 1 and l[1].endswith(':?')]
        for a in line_zero(path, nowhere) if nowhere else ():
            where[a][1] = where[a][1][:-1] + '0'
    return {a: frames(l) for a, l in where.items()}


def stored_by_hand(path, addrs):
    """{address: file:line} of the RISC-V stores that the source itself writes to the instruction buffer: PHYS_WR32(TENSIX_INST_BASE, word), as tt-lab does. The word is
    then the programmer's, whichever variable held it, and the line need not name the instruction. A compiler that pushes a word for a builtin gives its store the place of
    the builtin. Both can stand on one line, so the column decides: there has to begin the macro that stores."""
    tool, out = symbolizer(), {}
    if not addrs or not os.path.exists(tool):
        return out                                              # they stay undecided
    text = subprocess.run([tool, '--output-style=LLVM', '-a', '-i', '-e', path], input='\n'.join(map(hex, addrs)), capture_output=True, text=True, check=True).stdout
    for block in text.split('\n\n'):
        l = block.strip().split('\n')
        if len(l) < 3:
            continue
        loc, _, column = l[2].rpartition(':')                   # the address, then the innermost function and its place
        if re.match(r'\w+\(\s*TENSIX_INST_BASE\s*,', source(loc)[int(column) - 1:] if column.isdigit() and column != '0' else ''):
            out[int(l[0], 16)] = loc
    return out


def line_zero(path, addrs):
    """Those of the addresses that a row of the line table covers which has line 0."""
    text = subprocess.run([OBJDUMP, '--dwarf=decodedline', path], capture_output=True, text=True).stdout
    rows = [(int(a, 16), l) for l, a in re.findall(r'^\S.*?\s(\d+|-)\s+(0x[0-9a-f]+)\b', text, re.M)]
    # A row goes up to the next one of its sequence. "-" ends a sequence. Of several rows at one address the last one holds.
    return {a for (start, line), (end, _) in zip(rows, rows[1:]) if line == '0' for a in addrs if start <= a < end}


def frames(l):
    """[(function, file:line)], innermost first."""
    return [(l[i], sys.intern(re.sub(r' \(disc.*', '', l[i + 1]))) for i in range(0, len(l) - 1, 2)]


@functools.lru_cache(None)
def source(loc):
    """The text of file:line, or '' if there is none."""
    file, _, line = loc.rpartition(':')
    if not line.isdigit() or line == '0' or not os.path.isfile(file):
        return ''
    lines = open(file, errors='replace').read().split('\n')
    return lines[int(line) - 1] if int(line) <= len(lines) else ''


def sources_missing(src):
    """The files that the line table names for an instruction, inlined callers too, and that are not there."""
    named = (loc.rpartition(':') for _, loc in src)              # without a line number no source could say more
    return {file for file, _, line in named if line.isdigit() and line != '0' and not os.path.isfile(file)}


OPERATOR = re.compile(r'operator(?!\w)\s*(?:\(\)|\[\]|->\*?|<=>|<<=?|>>=?|[<>]=?)?')


@functools.lru_cache(None)
def qualified(function):
    """The name of the function itself, with its namespaces, out of what addr2line or llvm-symbolizer prints: without the return type that they write in front of a
    template, and without what follows. "sfpi::vFloat ns::f<sfpi::vInt>(sfpi::vInt)" is ns::f<sfpi::vInt>. For a lambda or a local class it is the function around it."""
    start, i, inside = 0, 0, []          # inside: the brackets that are open
    while i < len(function):
        c, m = function[i], OPERATOR.match(function, i) if not (i and (function[i - 1].isalnum() or function[i - 1] == '_')) else None
        if m:
            if not inside:
                return function[start:m.end()]          # "ns::T::operator sfpi::vFloat() const": what stands behind it is a type
            i = m.end()
            continue
        if c == '(' and not inside and not function.startswith('(anonymous namespace)', i) and function[start:i] != 'decltype':
            if i > start:
                return function[start:i]
            if function[i + 1:i + 2] in ('*', '&'):     # "void (*ns::f<int>(int))(char)": f returns a pointer to a function
                i += 1
                while function[i:i + 1] in ('*', '&'):
                    i += 1
                start = i
                continue
        if c in '<([{':
            inside.append(c)
        elif c in ')]}' or c == '>' and inside[-1:] == ['<'] and function[i - 1] != '-':
            while inside and inside.pop() != {')': '(', ']': '[', '}': '{', '>': '<'}[c]:
                pass
        elif c == ' ' and not inside:
            start = i + 1
        i += 1
    return function[start:]


def sfpis_own(function):
    """Is this a function of SFPI's headers? They have all of theirs in namespace sfpi, and in V5's sources nobody else puts one there. So the name decides and not the
    path: the folder of the headers has any name, and it can be gone when the program is read. lltt.h, beside them, has another namespace: who calls it wants a REPLAY."""
    return qualified(function).startswith('sfpi::')


def origin(text, src):
    """Who chose the instruction: its name, and the source of it."""
    name = text.split()[0]
    if name == 'anything':
        return 'unknown'
    if not name.startswith('sfp') and name not in ('ttincrwc', 'ttreplay'):     # BLT-ttincrwc and PAS-replay: the compiler makes these too
        return 'hand-written'
    if not src:
        return 'undecided'
    function, loc = src[0]
    if sfpis_own(function):
        return 'compiler'
    if loc.endswith(':0') and not loc.startswith('??'):
        return 'unknown'
    return 'hand-written' if naming_line(text, src) or src[-1][0] == BY_HAND else 'undecided'


def macros_on(loc):
    """The instructions that a source line names in a TTI_, TT_ or TT_OP_ macro. The library spells some with underscores: TTI_SFP_STOCH_RND."""
    return {m.replace('_', '').lower() for m in re.findall(r'\bTTI?_(?:OP_)?(\w+)', source(loc), re.I)}


def naming_line(text, src):
    """The innermost source line that names the instruction, or None. tt-lab pushes through a helper, tensix_instruction(TT_OP_SFPLOAD(...)), and the helper's own line says nothing.
    SFPI's headers in between mean that the compiler chose it."""
    name = text.split()[0].removeprefix('tt')
    for function, loc in src:
        if sfpis_own(function):
            return None
        if name in macros_on(loc):
            return loc
    return None


@functools.lru_cache(None)
def places():
    """[(place, row or 'any')] of the table in spec/hazards.md. A line without a reason is not accepted."""
    text = open(os.path.join(ROOT, 'spec', 'hazards.md')).read().split("### Places where the wait is the programmer's\n")[1].split('\n#')[0]
    return re.findall(r'^\| `([^`]+)` \| (HAZ-\d{3}|any) \| [^|]*\w[^|]* \|$', text, re.M)


def excused(row, listed):
    """The listed place that one of the two hand-written halves is at. A place is part of a function's name, of file:line or of the source line."""
    for place, haz in listed:
        for src in row['src']:
            if haz in ('any', row['id']) and src and (place in src[0][1] or place in source(src[0][1]) or any(place in f for f, _ in src)):
                return place
    return None


def key(loc):
    """A source line for comparing two builds, whose sources can lie in different folders: folder, file, line and its text."""
    return loc and f'{short(loc)} {source(loc).strip()}'


def question():
    """A digest of all that decides on a finding but the program: the checker's files, and the tables of the hazards and of the instructions."""
    here = os.path.dirname(os.path.abspath(__file__))
    files = sorted(f'{here}/{f}' for f in os.listdir(here) if f.endswith('.py')) + [f'{ROOT}/spec/hazards.md', f'{ROOT}/spec/instructions.yaml']
    return ''.join(hashlib.sha256(open(f, 'rb').read()).hexdigest() for f in files)


def short(loc):
    return re.sub(r'.*/(?=[^/]+/[^/]+$)', '', loc)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('folder', nargs='+')
    ap.add_argument('--out', required=True)
    ap.add_argument('--jobs', type=int, default=int(os.environ.get('JOBS', 8)), help='searches at once; dev.sh sets JOBS to the CPUs of the container')
    ap.add_argument('--limit', type=int)
    ap.add_argument('--judge', action='store_true')
    ap.add_argument('--mem', type=float, help='GB for all searches together')
    ap.add_argument('--most', type=float, default=MOST, help='GB for one program')
    ap.add_argument('--stuck', type=float, default=pool.STUCK)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    every = sorted({f for p in a.folder for f in files_in(p)})
    with pool.Watchdog(a.stuck) as dog, concurrent.futures.ThreadPoolExecutor(a.jobs) as ex:
        def digest(f):
            dog.started(f, f)
            try:
                data = open(f, 'rb').read()
                return hashlib.sha256(data).hexdigest(), no_program(data[:20])
            except OSError as e:
                return None, e.strerror
            finally:
                dog.finished(f)
        read_ = list(ex.map(digest, every))
    files, sums = [f for f, (_, why) in zip(every, read_) if not why], [s for s, why in read_ if not why]
    others = {f: why for f, (_, why) in zip(every, read_) if why}
    unique = list({s: f for s, f in zip(sums, files)}.values())
    unique, left_out = unique[:a.limit], unique[len(unique[:a.limit]):]
    # What is named as a program, or was asked for by its name, has to be one.
    bad = [f for f in others if f.endswith('.elf') or f in a.folder]
    skipped = {f: why for f, why in others.items() if f not in bad} | {f: 'left out by --limit' for f in left_out}
    store, asked = a.out + '/results.jsonl', question()
    stamp = {f: hashlib.sha256((asked + s).encode()).hexdigest() for s, f in zip(sums, files)}
    old = [json.loads(l) for l in open(store)] if os.path.exists(store) else []
    done = [r for r in old if len(r) == 5 and stamp.get(r[0]) == r[4] and r[1] is not None]
    if len(done) < len(old):
        print(f'{len(old) - len(done)} old results are for another program, checker or table, or of a program that could not be read, and are not used')
        with open(store + '.new', 'w') as f:
            f.writelines(json.dumps(r) + '\n' for r in done)
        os.replace(store + '.new', store)
    have, wanted = {r[0] for r in done}, set(unique)
    listed = places()
    memory = a.mem * GB if a.mem else .9 * free_memory()
    most = min(a.most * GB, memory)
    groups, limits, cut, errors, insns, clean, lost, behind = {}, collections.Counter(), [], [f'{f}\n{others[f]}' for f in bad], 0, 0, collections.Counter(), []
    absent = set()                  # source files that would have said who wrote an instruction
    with open(store, 'a') as log:
        def results():
            yield from (r for r in done if r[0] in wanted)
            for r in search_all([f for f in unique if f not in have], a.jobs, most, memory, a.stuck):
                r = [*r, stamp[r[0]]]
                log.write(json.dumps(r) + '\n')
                log.flush()
                yield r
        for path, rows, lim, n, _ in results():
            if rows is None:
                errors.append(f'{path}\n{n}')
                continue
            behind += [f'{path}: {k.split(": ", 1)[1]}' for k in lim if k.startswith(UNFOLLOWED)]
            limits.update({k: v for k, v in lim.items() if not k.startswith(UNFOLLOWED)})
            lost.update({k for k in lim if k.startswith(LOST)} | ({LOST} if any(k.startswith(LOST) for k in lim) else set()))      # programs
            if 'states not followed' in lim:
                cut.append(path)
            insns += n
            clean += not rows
            for r in rows:
                names = [re.split(r'[ (]', r[k], maxsplit=1)[0] for k in ('first', 'second')]
                halves = [origin(r[k], src) for k, src in zip(('first', 'second'), r['src'])]
                who = ('undecided' if 'undecided' in halves else halves[0] if halves[0] == halves[1] else
                       'unknown' if 'unknown' in halves and 'compiler' not in halves else 'mixed')
                absent.update(*(sources_missing(src) for h, src in zip(halves, r['src']) if h == 'undecided'))
                place = None if who == 'hand-written' else excused(r, listed)
                key = r['id'], *names, *[short(s[0][1]) if s else '?' for s in r['src']], *halves, place, r['alone'], r['unplayed']
                g = groups.setdefault(key, dict(id=r['id'], origin=who, halves=halves, place=place, alone=r['alone'], unplayed=r['unplayed'], certain=0, possible=0, programs=0, example=dict(r, elf=path), last=None))
                g['certain' if r['certain'] else 'possible'] += 1
                if r['certain'] and not g['example']['certain']:
                    g['example'] = dict(r, elf=path)
                if g['last'] != path:
                    g['programs'] += 1
                    g['last'] = path
    out = sorted(groups.values(), key=lambda g: (g['id'], -g['programs']))
    for g in out:
        del g['last']
    json.dump(dict(files=len(files), different=len(unique), clean=clean, instructions=insns, limits=limits, states_not_followed=cut, not_followed_behind_a_return=behind, not_judged=skipped, sources_missing=sorted(absent), groups=out), open(a.out + '/groups.json', 'w'), indent=1)
    open(a.out + '/errors.txt', 'w').write('\n'.join(errors))
    print(f'{len(files)} ELFs, {len(unique)} different, {len(errors)} not read, {clean} without any finding, {insns} instructions, {len(groups)} groups')
    if skipped:
        print(f'{len(skipped)} files not judged, all of them in groups.json')
        for f, why in list(skipped.items())[:10]:
            print(f'  {f}: {why}')
    print({k: v for k, v in limits.items() if not k.startswith(LOST)})
    if behind:
        print(f'{UNFOLLOWED}: {len(behind)} places in {len({x.split(": ")[0] for x in behind})} programs, all of them in groups.json')
        for x in behind[:10]:
            print(f'  {x}')
    left = {k: v for k, v in sorted(limits.items()) if k.startswith(LOST)}
    print(f'{LOST}{sum(left.values())} instructions in {lost[LOST]} programs')
    for k, v in left.items():
        print(f'  {k}: {v} in {lost[k]} programs')
    for i, who in sorted({(g['id'], g['origin']) for g in out}):
        q = [g for g in out if g['id'] == i and g['origin'] == who]
        print(f"{i} {who}: {len(q)} groups, {sum(g['certain'] for g in q)} certain, {sum(g['possible'] for g in q)} possible, in {max(g['programs'] for g in q)}+ programs")
    if a.judge:
        guilty = [g for g in out if g['origin'] not in ('hand-written', 'unknown') and not g['place']]
        unknown = [g for g in out if g['origin'] == 'unknown' and not g['place']]
        for g in out:
            if g['place']:
                print(f"judge: {g['id']} {g['origin']}, {g['certain'] + g['possible']} times: the programmer's, for the reason at `{g['place']}` in spec/hazards.md")
        for g in unknown + guilty:
            e = g['example']
            at = [f"{e[k]} at {short(s[0][1]) if s else '?'} ({h})" for k, s, h in zip(('first', 'second'), e['src'], g['halves'])]
            whose = "counts as the compiler's" if g in guilty else 'has a neighbour that is not known' if 'anything' in (e['first'].split()[0], e['second'].split()[0]) else 'is of unknown origin, line 0'
            way = (', contents taken one by one' if g['alone'] else '') + (', nothing is seen to play the recording' if g['unplayed'] else '')
            print(f"judge: {g['id']} {whose}{way}, {g['certain'] + g['possible']} times in {g['programs']} programs: {at[0]}, then {at[1]}. {e['elf']}")
        # None of these says "compiler": a check that expects a missing wait must not take them for one.
        unclear = ['no program to judge'] * (not unique and not errors) + [f'not read: {e.splitlines()[0]}: {e.splitlines()[-1]}' for e in errors] + [f'not followed to the end: {p}' for p in cut]
        unclear += [f'{len(behind)} places not followed behind a return, named above'] * bool(behind)
        unclear += [f'{len(absent)} source files are not there, so nobody can say who wrote the instructions in them. All in groups.json, the first: {f}' for f in sorted(absent)[:1]]
        for u in unclear:
            print('judge:', u)
        if unknown:
            print(f"judge: {sum(g['certain'] + g['possible'] for g in unknown)} missing waits of unknown origin, not counted")
        if guilty:
            print(f"judge: {sum(g['certain'] + g['possible'] for g in guilty)} missing waits in code of the compiler")
        apart = ''
        for mark, what in ('alone', 'on ways that nobody has shown (contents taken one by one)'), ('unplayed', 'in recordings that nothing is seen to play'):
            all_, named = [sum(g['certain'] + g['possible'] for g in q if g[mark]) for q in (out, guilty)]
            apart += f'. {all_} pairs {what}, {named} of them named above' if all_ else ''
        print(('judge FAIL' if guilty or unclear else 'judge PASS') + apart)
        sys.exit(bool(guilty or unclear))
