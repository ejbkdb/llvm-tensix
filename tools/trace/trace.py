#!/usr/bin/env python3
"""Follows every ID from its source to code, checks and recorded results. Writes docs/status.md and fails on a broken chain.

  tools/trace/trace.py [--check] [--root FOLDER]

--check writes nothing, and also fails if docs/status.md is not up to date.

Fails on: a broken link, an ID that is used but not defined, defined twice, or gone without being retired, an entry without a
source or confidence, a merged entry without code or check, evidence that was edited, removed or comes from a changed tree,
a decision or finding without its parts, a record of format 2 that names another LLVM commit than evidence/compilers.yaml has for its
compiler, and private data. Until the package that delivers an entry has its done/<ID> tag,
missing code and checks are "planned", not errors.

How entries are written, so that this script finds them:
  YAML      a mapping with `id: INS-SFPMAD`, or a key `INS-SFPMAD:` holding a mapping. Fields: source, confidence, title.
  Markdown  a table row whose first cell is the ID, with columns Source and Confidence; or a heading that starts with the ID,
            followed by `**Source:** ...` or `*Source:* ...`, several to a line if you like. A heading below it is a field too,
            and so is a row of a table with two columns: `| Source | ... |`.
            A table row for an ID that has a heading in the same file is an overview, not a second entry.
  Retired   the words `retired: <reason>` anywhere in the entry, or the fields `status: retired` and `reason`.
  No code   a field `code: none, <reason>`, for an entry that LLVM needs no code for.
  Package   a field `package: B4`, if not the usual package for that kind of entry (table DUE) writes the code.
  Code      a comment `Spec: HAZ-012, HAZ-013`.
  Checks    a comment `Covers: HAZ-012, INS-*`, or the `ids` in an evidence file.
  Needs     a field `needs: v4a, v4b` in a requirement: it is met only if the latest run of each of these checks that names it passed.
  Evidence  must still have the bytes of its first commit. A run listed in evidence/withdrawn.yaml counts for no ID.
  Compiler  evidence/compilers.yaml gives the LLVM commit of a compiler by its SHA-256. It decides over the commit in a record of format 1,
            which was that of the checkout beside the check. A compiler that is not in the table is a warning.

It relies on git, on PyYAML and on the reference documents at /ref/isa-docs. It says what it could not look at. It cannot tell
whether a source supports the entry, whether a number in a document is right, or whether a text quotes a user.
"""
import argparse, collections, fnmatch, glob, json, os, re, subprocess, sys
sys.path.append('/opt/llk-venv/lib/python3.10/site-packages')  # in the container, PyYAML is also here
import yaml
import evidence

HOME = evidence.ROOT
FILES = {'REQ': 'docs/requirements.yaml', 'INS': 'spec/instructions.yaml', 'HAZ': 'spec/hazards.md', 'BLT': 'spec/builtins.yaml',
         'PAS': 'spec/passes/*.md', 'MSK': 'spec/masks.md', 'MRG': 'spec/merging.md', 'ADR': 'docs/decisions/ADR-*.md', 'FND': 'docs/findings.md'}
NAMES = {'REQ': 'Requirements', 'INS': 'Instructions', 'HAZ': 'Hazards', 'BLT': 'Builtins', 'PAS': 'GCC passes', 'MSK': 'Lane mask rules',
         'MRG': 'Merge rules', 'ADR': 'Decisions', 'FND': 'Findings'}
# Who delivers the code and the check, from the briefs in packages/. An entry can name another package for its code.
DUE = {'INS': ('K1', 'S1'), 'HAZ': ('B6', 'S1'), 'BLT': ('B5', 'S2'), 'PAS': ('C2', 'S2'), 'MSK': ('B4', 'T1'), 'MRG': ('C1', 'C1')}
CONFIDENCE = ('documented', 'measured', 'inferred')
PARTS = {'ADR': ('context', 'decision', 'alternatives', 'evidence', 'what would reverse it'),
         'FND': ('proof', 'reported by', 'repeated by the integrator'), 'REQ': ('source', 'pass_condition', 'check', 'package')}
INTERNAL = ('PLAN.md', 'AGENTS.md', 'packages/', 'progress/', 'reports/')  # may name local paths
EXAMPLES = ('docs/STANDARD.md', 'evidence/README.md', 'tools/trace/', 'docs/status.md', *INTERNAL[:4])  # IDs here may be examples
FIND = re.compile(r'(?<![\w-])' + evidence.ID.pattern)
FIELD = re.compile(r'\*{1,2}([A-Z][\w ]*):\*{1,2}\s*')  # *Source:* or **Source:**
CITE = re.compile(r'([\w/]+\.md):(\d+(?:-\d+)?(?:, ?\d+(?:-\d+)?)*)')

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument('--root', default=HOME, help='another checkout of this repository')
ap.add_argument('--check', action='store_true', help='write nothing, and fail if docs/status.md is out of date')
a = ap.parse_args()
ROOT = os.path.realpath(a.root)
errors, warnings, unseen = [], [], []


def git(*args, at=ROOT):
    r = subprocess.run(['git', '-C', at, '--no-optional-locks', *args], capture_output=True, text=True, errors='replace')
    return r.stdout if r.returncode == 0 else None


def err(where, what):
    errors.append(f'{where}: {what}')


def read(path):
    with open(f'{ROOT}/{path}', encoding='utf-8', errors='replace') as f:
        return f.read()


class Entry:
    def __init__(self, id, file, line, title, fields, text):
        self.id, self.file, self.line, self.title, self.text = id, file, line, ' '.join(title.split()), text
        self.fields = {k.lower().strip(' *`'): v for k, v in fields.items()}
        self.where = f'{file}:{line}: {id}'
        m = re.search(r'(?:`retired`|\bretired:)\W*(.*)', text, re.S)
        self.retired = bool(m) if 'status' not in self.fields else str(self.fields['status']).startswith('retired')
        self.reason = str(self.fields.get('reason') or (m and m[1]) or '').strip(' |`.')

    def get(self, key):
        v = self.fields.get(key)
        return '' if v is None else v if isinstance(v, str) else json.dumps(v)


# --- entries ---------------------------------------------------------------------------------------------------------------

class Loader(getattr(yaml, 'CSafeLoader', yaml.SafeLoader)):
    pass


def mapping(loader, node):
    keys = [k.value for k, _ in node.value]
    for k in {k for k in keys if keys.count(k) > 1}:
        loader.twice.append((k, node.start_mark.line + 1))
    return dict(loader.construct_pairs(node, deep=True))


Loader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, mapping)


def from_yaml(path):
    text = read(path)
    loader = Loader(text)
    loader.twice = []
    try:
        data = loader.get_single_data()
    except yaml.YAMLError as e:
        err(path, f'not valid YAML: {str(e)[:200]}')
        return
    for k, line in loader.twice:
        err(f'{path}:{line}', f'{k} is defined twice')
    lines = {}
    for n, l in enumerate(text.splitlines(), 1):
        m = re.match(r'[\s-]*(?:id:)?\s*[\'"]?(' + evidence.ID.pattern + ')', l)
        if m:
            lines.setdefault(m[1], n)

    def walk(x):
        if isinstance(x, list):
            for y in x:
                yield from walk(y)
        elif isinstance(x, dict):
            if evidence.ID.fullmatch(str(x.get('id', ''))):
                yield x['id'], x
            for k, y in x.items():
                if evidence.ID.fullmatch(str(k)) and isinstance(y, dict):
                    yield k, y
                else:
                    yield from walk(y)
    for id, x in walk(data):
        title = str(x.get('title') or x.get('name') or x.get('summary') or '')
        yield Entry(id, path, lines.get(id, 1), title, x, yaml.safe_dump(x))


def cells(line):
    return [c.strip().replace('\\|', '|') for c in re.split(r'(?<!\\)\|', line.strip().strip('|'))]


def prose(text):
    """Lines of a Markdown text with those inside code fences blanked."""
    out, fence = [], None
    for l in text.splitlines():
        m = re.match(r'\s*(```+|~~~+)', l)
        if fence:
            fence = None if m and m[1].startswith(fence) else fence
            out.append('')
        elif m:
            fence = m[1]
            out.append('')
        else:
            out.append(l)
    return out


def from_markdown(path):
    lines, head, i = prose(read(path)), None, 0
    full = {m[1] for l in lines if (m := re.match(r'#+\s+[`*]*(' + evidence.ID.pattern + ')', l))}
    while i < len(lines):
        l = lines[i]
        if l.startswith('|'):
            c = cells(l)
            if head is None:
                head = c
            m = re.fullmatch(r'[`*]*(' + evidence.ID.pattern + r')[`*]*', c[0])
            if m and m[1] not in full:  # with a heading of its own, the row is only an overview
                if len(c) != len(head):
                    err(f'{path}:{i + 1}', f'{m[1]} has {len(c)} cells under {len(head)} columns')
                yield Entry(m[1], path, i + 1, ' / '.join(c[1:3]), dict(zip(head, c)), l)
        else:
            head = None
        m = re.match(r'(#+)\s+[`*]*(' + evidence.ID.pattern + r')[`*]*[:.\s-]*(.*)', l)
        if m:
            end = next((j for j in range(i + 1, len(lines)) if re.match(rf'#{{1,{len(m[1])}}}\s', lines[j])), len(lines))
            fields, key = {}, None
            for x in lines[i + 1:end]:
                h = re.match(r'#+\s+(.*)', x)
                row = cells(x) if x.startswith('|') else []
                if len(row) == 2 and re.fullmatch(r'[A-Z][\w ]*', row[0]):  # a table of fields: | Proof | ... |
                    fields.setdefault(row[0].lower(), row[1])
                f = FIELD.split(x)  # text before the first field, then name and text of each
                if h:
                    key = h[1].lower().strip()
                    fields[key] = ''
                elif len(f) > 1:
                    if key and f[0].strip(' -*'):
                        fields[key] += '\n' + f[0]
                    for name, value in zip(f[1::2], f[2::2]):
                        key = name.lower()
                        fields[key] = value.strip()
                elif key:
                    fields[key] = (fields[key] + '\n' + x).strip()
            yield Entry(m[2], path, i + 1, m[3], fields, '\n'.join(lines[i + 1:end]))
        i += 1


tracked = (git('ls-files', '-co', '--exclude-standard') or '').splitlines()
tracked = sorted({f for f in tracked if os.path.isfile(f'{ROOT}/{f}')})
entries = {}
for kind, pattern in FILES.items():
    for f in sorted(x for x in tracked if fnmatch.fnmatch(x, pattern) and not x.endswith('README.md')):
        for e in (from_yaml if f.endswith('.yaml') else from_markdown)(f):
            if not e.id.startswith(kind):
                continue  # a mention of another kind, for example the instructions a hazard row is about
            if e.id in entries:
                err(e.where, f'the ID is already used at {entries[e.id].file}:{entries[e.id].line}')
            else:
                entries[e.id] = e

# --- sources ---------------------------------------------------------------------------------------------------------------

DOCS = '/ref/isa-docs' if os.path.isdir('/ref/isa-docs') else f'{evidence.WORK}/ref/isa-docs'
pages = collections.defaultdict(list)
for d, _, fs in os.walk(DOCS):
    for f in fs:
        if f.endswith('.md'):
            pages[f].append(f'{d}/{f}')
if not pages:
    unseen.append('the instruction documents, so line numbers in sources are not checked')
length = {}


def cited(where, text):
    """Every page and line named in the text exists in the instruction documents, or in this repository."""
    for page, nums in CITE.findall(text) if pages else ():
        found = [p for p in pages[os.path.basename(page)] if p.endswith('/' + page)]
        for p in found:
            if p not in length:
                with open(p, encoding='utf-8') as f:
                    length[p] = sum(1 for _ in f)
        last = max(int(n) for n in re.findall(r'\d+', nums))
        if not found and not os.path.exists(f'{ROOT}/{page}'):
            err(where, f'source {page} is not in the instruction documents')
        elif found and last > max(length[p] for p in found):
            err(where, f'source {page}:{last} is past the end of that page')


for e in entries.values():
    kind = e.id[:3]
    if e.retired:
        if len(e.reason) < 10:
            err(e.where, 'retired without a reason')
        continue
    for p in PARTS.get(kind, ()):
        if not e.get(p).strip():
            err(e.where, f'has no "{p}"')
    if kind in DUE:
        if not e.get('source').strip(' -'):
            err(e.where, 'has no source')
        e.confidence = [c for c in CONFIDENCE if c in e.get('confidence')]
        if not e.confidence:
            err(e.where, f'has no confidence, one of {", ".join(CONFIDENCE)}')
        cited(e.where, e.get('source'))

# --- code, checks, evidence -----------------------------------------------------------------------------------------------

pins = dict(re.findall(r'^(\w+)="?([^"\n]*)"?$', read('pins.env'), re.M)) if os.path.exists(f'{ROOT}/pins.env') else {}
LLVM = os.environ.get('LLVM_SRC') or (f'{evidence.WORK}/llvm/{os.path.basename(HOME)}/src' if '/work/wt/' in HOME else f'{evidence.WORK}/llvm-project')
changed = git('diff', '--name-only', '--diff-filter=d', f'{pins.get("LLVM_COMMIT")}..HEAD', at=LLVM)
if changed is None:
    unseen.append('LLVM, so its code, tests and commits are not checked')
code, checks, texts = collections.defaultdict(list), collections.defaultdict(list), {}


def covered(text, where, into):
    for m in FIND.finditer(text):
        into[m[0]].append(where)
        if m[0] not in entries:
            err(where, f'{m[0]} is not defined anywhere')
        elif entries[m[0]].retired:
            err(where, f'{m[0]} is retired')
    for p in re.findall(r'(?<![\w-])[A-Z]{3}-\w*\*', text):
        hit = [i for i in entries if fnmatch.fnmatch(i, p) and not entries[i].retired]
        for i in hit:
            into[i].append(where)
        if not hit:
            err(where, f'{p} matches no ID')


def scan(name, text, show):
    if show.startswith(EXAMPLES[2]):
        return
    for n, l in enumerate(text.splitlines(), 1):
        if 'Spec:' in l:
            covered(l.split('Spec:', 1)[1], show, code)
        if 'Covers:' in l:
            covered(l.split('Covers:', 1)[1], show, checks)


for f in tracked:
    if not os.path.islink(f'{ROOT}/{f}') and os.path.getsize(f'{ROOT}/{f}') < 5e6:
        t = read(f)
        if '\0' not in t:
            texts[f] = t
for f, t in texts.items():
    if not f.endswith('.md') and not f.startswith(('docs/', 'spec/', 'evidence/')):
        scan(f, t, f)
for f in (changed or '').splitlines():
    try:
        with open(f'{LLVM}/{f}', encoding='utf-8', errors='replace') as x:
            scan(f, x.read(), f'llvm-project/{f}')
    except OSError:
        pass
for e in entries.values():
    if e.id.startswith('REQ') and not e.retired:
        for p in re.findall(r'[\w./-]+/[\w./-]+', e.get('check')):
            if os.path.exists(f'{ROOT}/{p}'):
                checks[e.id].append(p)

WITHDRAWN = 'evidence/withdrawn.yaml'
withdrawn = {}
if WITHDRAWN in texts:
    try:
        listed = yaml.safe_load(texts[WITHDRAWN]) or []
    except yaml.YAMLError as x:
        listed = []
        err(WITHDRAWN, f'not valid YAML: {str(x)[:200]}')
    if not isinstance(listed, list) or not all(isinstance(w, dict) for w in listed):
        listed = []
        err(WITHDRAWN, 'is not a list of withdrawals')
    for w in listed:
        name = str(w.get('file') or '')
        if name in withdrawn:
            err(WITHDRAWN, f'{name} is withdrawn twice')
        withdrawn[name] = w
        for what in ('reason', 'date'):
            if not str(w.get(what) or '').strip():
                err(WITHDRAWN, f'{name or "an entry"} is withdrawn without a {what}')
        for key in ('file', 'replaced_by'):
            f = w.get(key)
            if (f or key == 'file') and (not str(f or '').endswith('.json') or f'evidence/{f}' not in texts):
                err(WITHDRAWN, f'{key} {f} does not exist in evidence/')
COMPILERS = 'evidence/compilers.yaml'
built_from = {}  # SHA-256 of a compiler: its LLVM commits
if COMPILERS in texts:
    try:
        listed = yaml.safe_load(texts[COMPILERS]) or []
        for x in listed:
            sha, commits = str(x['sha256']), [str(c) for c in x['commits']]
            if sha in built_from:
                err(COMPILERS, f'{sha[:8]} is listed twice')
            if not re.fullmatch('[0-9a-f]{64}', sha) or not commits or not all(re.fullmatch('[0-9a-f]{40}', c) for c in commits):
                err(COMPILERS, f'{sha[:8]}: needs a whole SHA-256 and whole commits')
            built_from[sha] = commits
    except (yaml.YAMLError, TypeError, KeyError) as x:
        err(COMPILERS, f'is not a list of compilers: {str(x)[:200]}')
    if built_from != evidence.compilers_table(f'{ROOT}/{COMPILERS}'):
        err(COMPILERS, 'is not in the form that evidence.py reads. Its first lines show it')


def compiler(r):
    """SHA-256 of the LLVM that built the code under test, or None."""
    test = (r.get('compilers') or {}).get('test') or {}
    ours = 'clang' in ' '.join(test.get('named_in_binaries') or ()) or re.search(r'clang|llc', os.path.basename(test.get('program') or ''))
    return test.get('sha256') if ours else None


def llvm(r):
    """The LLVM commit of a run, for the status page."""
    sha, told = compiler(r), (r.get('llvm') or {}).get('commit')
    return '' if not sha else f', LLVM {built_from[sha][0][:9]}' if sha in built_from else f', LLVM {told[:9]} by the record' if told else ', LLVM not known'


runs, strange, unlisted = [], collections.Counter(), collections.defaultdict(list)
NEED = ('check', 'command', 'target', 'result', 'started', 'counts', 'failures', 'ids', 'repo', 'missing')
for f in tracked:
    if not re.fullmatch(r'evidence/.*\.json', f):
        continue
    try:
        r = json.loads(texts[f])
    except ValueError as x:
        err(f, f'not valid JSON: {x}')
        continue
    lack = [k for k in NEED if k not in r]
    if lack:
        err(f, f'lacks {", ".join(lack)}')
        continue
    if f[len('evidence/'):] in withdrawn:
        continue  # it stays on record, and counts for nothing
    r['file'] = f
    if not r['repo'] or not r['repo'].get('clean'):
        err(f, 'comes from a tree with uncommitted changes, so no commit says what was tested')
    elif git('cat-file', '-e', r['repo']['commit'] + '^{commit}') is None:
        err(f, f'commit {r["repo"]["commit"][:9]} does not exist')
    if r['result'] == 'pass' and (r['failures'] or not any(r['counts'].values())):
        err(f, 'says pass, but it lists failures or counted nothing')
    if set(r.get('failed_ids', ())) - set(r['ids']) or r.get('failed_ids') and r['result'] == 'pass':
        err(f, 'names failed_ids that are not in ids, or says pass')
    for i in r['ids']:
        if i not in entries:
            err(f, f'{i} is not defined anywhere')
    test = (r.get('compilers') or {}).get('test')
    if test and any(i.startswith('REQ') for i in r['ids']) and not any('clang' in c for c in test['named_in_binaries']):
        err(f, 'names a requirement, but the compiler under test was not LLVM')
    sha, told, new = compiler(r), (r.get('llvm') or {}).get('commit'), r.get('format', 1) >= 2
    if sha in built_from:
        if new and told and not any(c.startswith(told) for c in built_from[sha]):
            err(f, f'names LLVM {told[:9]}, but its compiler {sha[:8]} was built from {built_from[sha][0][:9]}')
    elif sha and new:
        unlisted[sha].append((f, told))
    elif sha:
        strange[sha[:8]] += 1
    runs.append(r)
for sha, where in unlisted.items():  # one line for each, however many records it has
    names = ', '.join(sorted({str(told)[:9] for _, told in where}))
    warnings.append(f'{where[0][0]}: compiler {sha[:8]} is not in {COMPILERS}. {len(where)} records have it, and name LLVM {names}')
if strange:
    warnings.append(f'{COMPILERS}: {len(strange)} compilers of {sum(strange.values())} older records are not in it: {", ".join(sorted(strange))}')
first = {}  # the bytes each file was first committed with, as git's hash. Old commits come first
for l in (git('log', '--full-history', '-m', '--topo-order', '--reverse', '--raw', '--no-abbrev', '--no-renames', '--diff-filter=A',
              '--format=', '--', 'evidence') or '').splitlines():
    how, _, f = l.partition('\t')
    if f.endswith('.json'):
        first.setdefault(f, how.split()[3])
for f, blob in first.items():
    if not os.path.isfile(f'{ROOT}/{f}'):
        err(f, 'evidence was removed after it was recorded')
    elif (git('hash-object', f) or '').strip() != blob:
        err(f, 'evidence was edited after it was recorded')
runs.sort(key=lambda r: r['started'])

# --- links and IDs in text ------------------------------------------------------------------------------------------------

def anchors(text):
    seen, out = collections.Counter(), set()
    for l in prose(text):
        m = re.match(r'#+\s+(.*?)\s*#*$', l)
        if m:
            s = re.sub(r'\[([^\]]*)\]\([^)]*\)', r'\1', m[1])
            s = re.sub(r'[^\w\- ]', '', s.lower()).replace(' ', '-')
            out.add(s if not seen[s] else f'{s}-{seen[s]}')
            seen[s] += 1
    return out


for f, t in texts.items():
    internal = f.startswith(INTERNAL)
    if f.endswith('.md') and f != 'docs/status.md':
        for n, l in enumerate(prose(t), 1):
            for link in re.findall(r'\]\(<?([^)\s>]+)', re.sub(r'`[^`]*`', '', l)):
                if re.match(r'[a-z]+:', link):
                    continue
                path, _, anchor = link.partition('#')
                to = os.path.normpath(os.path.join(os.path.dirname(f), path)) if path else f
                if to.startswith('..'):
                    if not internal:
                        err(f'{f}:{n}', f'link {link} leaves the repository')
                elif not os.path.exists(f'{ROOT}/{to}') and to != 'docs/status.md':
                    err(f'{f}:{n}', f'broken link {link}')
                elif anchor and to.endswith('.md') and to != 'docs/status.md' and anchor not in anchors(read(to)):
                    err(f'{f}:{n}', f'broken link {link}: no such heading')
    if f.startswith('docs/') and f.endswith(('.md', '.yaml')) and f != 'docs/status.md':
        for n, l in enumerate(t.splitlines(), 1):
            cited(f'{f}:{n}', l)
        for c in set(re.findall(r'commit `([0-9a-f]{7,40})`', t)):
            if c not in ' '.join(pins.values()) and git('cat-file', '-e', c + '^{commit}') is None:
                err(f, f'commit {c} does not exist in this repository')
    if not f.startswith(EXAMPLES) and not f.startswith('evidence/'):
        for n, l in enumerate(t.splitlines(), 1):
            if 'Spec:' in l or 'Covers:' in l:
                continue  # done above
            for m in FIND.finditer(l):
                if m[0] not in entries:
                    err(f'{f}:{n}', f'{m[0]} is not defined anywhere')

old = {}
for l in (git('show', 'HEAD:docs/status.md') or '').splitlines():
    c = cells(l) if l.startswith('|') else ['']
    if len(c) > 1 and evidence.ID.fullmatch(c[0]):
        old[c[0]] = c[1]

# --- private data ---------------------------------------------------------------------------------------------------------

words = {w for w in os.environ.get('TTLLVM_PRIVATE', '').split(',') if len(w) > 2}
if not words and not os.path.exists('/.dockerenv'):
    words = {w for w in evidence.facts()['TTLLVM_PRIVATE'].split(',') if len(w) > 2}
if not words:
    unseen.append('the names of this machine and its user (TTLLVM_PRIVATE is not set, and a container cannot know them)')
PRIVATE = [('a home folder path', re.compile(r'/(?:home|Users)/[A-Za-z]')),
           ('an address', re.compile(r'(?<![\w.])(?!127\.|0\.0\.0\.0)(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)(?![\w.])')),
           ('an address', re.compile(r'\b(?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}\b')),
           ('an e-mail address', re.compile(r'\b(?!noreply@)(?!git@)[\w.+-]+@[\w-]+\.[a-z]{2,}\b')),
           ('a serial number', re.compile(r'(?i)\bserial[ _-]?(?:number|no)?["\']?\s*[:=]?\s*["\']?(?=\w*\d)[0-9A-Z]{8,}\b'))]
if words:
    PRIVATE.append(('the name of this machine or its user', re.compile(r'(?<![A-Za-z0-9])(?:' + '|'.join(map(re.escape, words)) + r')(?![A-Za-z0-9])')))
LOCAL = re.compile(r'(?:~|\$HOME|\$\{HOME\})/[\w.$]')
local = collections.Counter()


def search(where, text):
    public = where.startswith(('README', 'docs/', 'spec/', 'evidence/'))
    for n, l in enumerate(text.splitlines(), 1):
        if '"firmware"' in l:
            continue  # a version number that looks like an address
        for what, p in PRIVATE:
            if p.search(l):
                err(f'{where}:{n}', f'private data: {what}')
        if LOCAL.search(l):
            if public:
                err(f'{where}:{n}', 'private data: a path in a home folder')
            else:
                local[where] += 1


for f, t in texts.items():
    if not f.startswith(INTERNAL) and f != 'docs/status.md':
        search(f, t)
if changed:
    span = f'{pins["LLVM_COMMIT"]}..HEAD'
    search('LLVM commit messages', git('log', '--format=%h %s%n%b', span, at=LLVM) or '')
    search('LLVM changes', '\n'.join(l[1:] for l in (git('diff', span, at=LLVM) or '').splitlines() if l.startswith('+')))
for f, n in local.items():
    warnings.append(f'{f}: {n} line(s) with a path in a home folder, in code')

# --- the chain of each entry ----------------------------------------------------------------------------------------------

done = {t[5:] for t in (git('tag', '-l', 'done/*') or '').split()}
latest, by_check = collections.defaultdict(dict), {}
for r in runs:
    for i in r['ids']:
        latest[i][r['target']] = r  # runs are in order of time
        by_check[i, r['target'], r['check']] = r


def short(places):
    places = sorted(set(places))
    return ', '.join(f'`{p}`' for p in places[:2]) + (f' and {len(places) - 2} more' if len(places) > 2 else '')


def passed(id, r):
    """A failed run counts as failed for every ID, unless it names those that failed."""
    return r['result'] == 'pass' or bool(r.get('failed_ids')) and id not in r['failed_ids']


def needs(id):
    return re.findall(r'[\w.]+', entries[id].get('needs'))


def met(id, target):
    """Whether the latest run passed. For an entry with `needs`: the latest run of each check it names."""
    r = [by_check.get((id, target, c)) for c in needs(id)] or [latest[id].get(target)]
    return all(x and passed(id, x) for x in r)


def cell(id, target):
    if not needs(id) or target not in latest[id]:
        return result(id, latest[id].get(target))
    parts = [(c, by_check.get((id, target, c))) for c in needs(id)]
    state = '' if met(id, target) else '**fail**: ' if any(r and not passed(id, r) for _, r in parts) else '**not met**: '
    return state + '; '.join(f'{c} {result(id, r) if r else "has no run that names it"}' for c, r in parts)


def result(id, r):
    if not r:
        return ''
    who = '' if r['repo'] and r['repo'].get('branch') == 'main' else ', not repeated by the integrator'
    ok = passed(id, r)
    who = (', in a run that failed for other entries' if ok and r['result'] != 'pass' else '') + who
    return f'[{"pass" if ok else "fail"} {r["started"][:10]}](../{r["file"]}){llvm(r)}{who}'


for i, title in old.items():
    if i not in entries:
        err('docs/status.md', f'{i} is gone. An entry that no longer holds stays, marked retired, with the reason')
rows, count = collections.defaultdict(list), collections.defaultdict(collections.Counter)
for i in sorted(entries):
    e, kind = entries[i], i[:3]
    title = re.sub(r'\s+', ' ', re.sub(r'\[([^\]]*)\]\([^)]*\)', r'\1', e.title)).replace('|', '\\|')
    title = title if len(title) < 110 else title[:107].rsplit(' ', 1)[0] + ' ...'
    if i in old and cells(f'| {title} |')[0] != old[i] and not e.retired:
        warnings.append(f'{e.where}: the title changed. An ID may not change its meaning')
    n = count[kind]
    n['entries'] += 1
    if e.retired:
        n['retired'] += 1
        rows[kind].append((i, title, 'retired', '', '', '', '', ''))
        continue
    state = {'code': '', 'check': ''}
    if kind in DUE:
        by = {'code': e.get('package') or DUE[kind][0], 'check': DUE[kind][1]}
        if re.match(r'none\W+\w{3}', e.get('code')):
            state['code'], by['code'] = 'not needed', None
            n['code'] += 1
        for what, found in (('code', code), ('check', checks)):
            tested = what == 'check' and latest[i]
            if state[what]:
                continue
            if found[i] or tested:
                state[what] = short(found[i] or [r['check'] for r in latest[i].values()])
                n[what] += 1
            elif set(re.split(r'\W+', by[what])) & done:
                state[what] = '**missing**'
                err(e.where, f'{by[what]} is merged, but no {"code names" if what == "code" else "check covers"} this entry')
            else:
                state[what] = f'planned ({by[what]})'
    if kind == 'REQ':
        pk = re.findall(r'\b[A-Z]\d\b|\bHW\b', e.get('package'))
        none = e.get('check').startswith('none')
        state['check'] = short(checks[i]) if checks[i] else '**no check exists or is planned**' if none else f'planned ({", ".join(pk)})'
        n['check'] += bool(checks[i])
        if set(pk) <= done and not checks[i] and not none:
            err(e.where, f'{", ".join(pk)} merged, but its check does not exist')
        for c in needs(i):
            if not any(re.search(rf"evidence\.write\(['\"]{re.escape(c)}['\"]", t) for f, t in texts.items() if f.startswith('checks/')):
                err(e.where, f'needs {c}, but no check writes a record of that name')
        if set(pk) <= done and not any(met(i, t) for t in latest[i]):
            err(e.where, f'{", ".join(pk)} merged, but no evidence shows it is met')
    for t in ('simulator', 'card', 'none'):
        n[t] += t in latest[i] and met(i, t)
    conf = ', '.join(getattr(e, 'confidence', [])) if kind in DUE else e.get('repeated by the integrator').split('.')[0].split('\n')[0] if kind == 'FND' else ''
    n['open'] += 'inferred' in conf
    rows[kind].append((i, title, conf, state['code'], state['check'], cell(i, 'none'), cell(i, 'simulator'), cell(i, 'card')))

p = ['# Status', '', 'Generated by `tools/trace`. Do not edit.', '',
     '| Word | Means |', '|---|---|',
     '| Planned | The package named beside it is not merged |',
     '| Compiled | A check that builds or compares and runs nothing |',
     '| Simulator, card | Separate results. One never stands for the other |',
     '| An empty result | No evidence file covers the entry |',
     '| The LLVM commit | Of the compiler that ran, from [`evidence/compilers.yaml`](../evidence/compilers.yaml). `by the record`: it is not listed there, and the commit is that of the checkout beside the check |',
     '| Pass | What its check says it means. For a hazard row: with the wait, nothing went wrong. For a fault of GCC: it showed |', '',
     f'Merged packages: {", ".join(sorted(done)) or "none"}. Evidence files that count: {len(runs)}. Withdrawn: {len(withdrawn)}.', '', '## Totals', '',
     '| Kind | Entries | Retired | Inferred, not measured | With code | With a check | Passed: compiled | Passed: simulator | Passed: card |', '|---|---|---|---|---|---|---|---|---|']
for k in FILES:
    n = count[k]
    c = [n['entries'], n['retired'], n['open'] if k in DUE else '', n['code'] if k in DUE else '', n['check'] if k in DUE or k == 'REQ' else '',
         *((n['none'], n['simulator'], n['card']) if k in DUE or k == 'REQ' else ('', '', ''))]
    p.append(f'| {NAMES[k]} (`{k}-`) | ' + ' | '.join(map(str, c)) + ' |' if n['entries'] else f'| {NAMES[k]} (`{k}-`) | not written yet | | | | | | | |')
for k in FILES:
    if not rows[k]:
        continue
    where = sorted({entries[r[0]].file for r in rows[k]})
    where = where if len(where) == 1 else [os.path.dirname(where[0])]
    p += ['', f'## {NAMES[k]}', '', 'Defined in ' + ', '.join(f'[`{f}`]({os.path.relpath(f, "docs")})' for f in where) + '.', '']
    head = ('ID', 'Entry', 'Confidence', 'Code', 'Check', 'Compiled', 'Simulator', 'Card')
    if k == 'FND':
        head = ('ID', 'Finding', 'Repeated by the integrator')
    use = [0, 1] if k == 'ADR' else [0, 1, 2] if k == 'FND' else [0, 1, 4, 5, 6, 7] if k == 'REQ' else range(8)
    p += ['| ' + ' | '.join(head[c] for c in use) + ' |', '|' + '---|' * len(use)]
    p += ['| ' + ' | '.join(r[c] for c in use) + ' |' for r in rows[k]]
if withdrawn:
    p += ['', '## Withdrawn evidence', '', 'These runs stay on record unchanged and count for nothing. The reason for each is in [`evidence/withdrawn.yaml`](../evidence/withdrawn.yaml).', '',
          '| Evidence | Withdrawn | Replaced by |', '|---|---|---|']
    for f, w in sorted(withdrawn.items()):
        new = w.get('replaced_by')
        p.append(f'| [{f}](../evidence/{f}) | {w.get("date")} | {f"[{new}](../evidence/{new})" if new else "nothing yet"} |')
page = '\n'.join(p) + '\n'
search('docs/status.md', page)
if a.check:
    if (read('docs/status.md') if os.path.exists(f'{ROOT}/docs/status.md') else '') != page:
        err('docs/status.md', 'is out of date. Run tools/trace/trace.py and commit it')
else:
    os.makedirs(f'{ROOT}/docs', exist_ok=True)
    if changed is None:      # the page would lose its links to the code, and --check would call it out of date wherever LLVM is there
        sys.exit(f'trace: LLVM is not at {LLVM}, so docs/status.md was not written. Set LLVM_SRC')
    with open(f'{ROOT}/docs/status.md', 'w') as f:
        f.write(page)

for x in sorted(set(errors)):
    print('ERROR  ', x)
for x in warnings:
    print('warning', x)
for x in unseen:
    print('not checked:', x)
print('trace: ' + ', '.join(f'{count[k]["entries"]} {k}' for k in FILES if count[k]['entries']) + f'; {len(runs)} evidence files' + (f' and {len(withdrawn)} withdrawn' if withdrawn else '') + '; '
      + (f'FAIL, {len(set(errors))} errors' if errors else 'PASS'))
sys.exit(bool(errors))
