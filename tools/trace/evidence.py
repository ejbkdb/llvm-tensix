#!/usr/bin/env python3
"""Evidence files: one small JSON file for each run of a check, as docs/STANDARD.md describes.

In a check, last thing before it exits:

    evidence.write('v3', target='simulator', seed=a.seed, counts={'programs': 20, 'passed': 20}, failures=[],
                   ids=['MSK-001'], compilers={'reference': (GXX, seen_ref), 'test': (a.cc, seen_test)})

Optional, first thing in a check: evidence.start('v3', target='simulator'). It keeps a copy of everything the check prints,
as the full log, and records the run as failed if the check ends without calling write().

From a shell:

    evidence.py run --check NAME --target simulator|card|none [--ids A,B] [--seed N] -- COMMAND...
                              record a command that does not call this library; its exit code is the result
    evidence.py env [--image IMAGE] [--card]
                              on the host: print the TTLLVM_ variables below, for `docker run --env-file`
    evidence.py keep [FOLDER] on the host: copy every run in FOLDER (default work/out/MAIN/evidence), failed ones included,
                              into evidence/, and its log into work/evidence/. Runs from a changed tree are refused

Every run is written to $OUT/evidence. A file becomes evidence when `keep` copies it and it is committed.
Set EVIDENCE=off for a run that is meant to fail, such as a planted fault inside a check's own tests.

Facts a container cannot see come from whoever starts it (dev.sh sets the first five): TTLLVM_IMAGE_ID, TTLLVM_REPO_COMMIT,
TTLLVM_REPO_DIRTY (0 or 1), TTLLVM_LLVM_COMMIT, TTLLVM_LLVM_DIRTY, TTLLVM_CARD_TYPE, TTLLVM_CARD_FIRMWARE, and TTLLVM_PRIVATE,
words separated by commas that are taken out of all text. Git is asked first, because it also names the changed files.
The LLVM commit is that of the compiler under test: a frozen compiler has it in a file `llvm-commit`, others in evidence/compilers.yaml.

Standard library only, because it runs in the container, in the hardware tester's containers and on the host. It relies on git
for commits and on checks/lib/binaries.py for reading compiler names. What it cannot find out goes into the file's `missing`
list with the reason. It never guesses. It does not judge a result: a run passed if something was counted and nothing failed.
"""
import argparse, atexit, hashlib, json, os, re, shlex, shutil, subprocess, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
WORK = os.environ.get('WORK') or os.path.join(ROOT.split('/work/wt/')[0], 'work')
FORMAT = 2  # 2: `llvm` is the commit of the compiler that ran, not of the checkout beside it
COMPILERS = f'{ROOT}/evidence/compilers.yaml'
TARGETS = ('simulator', 'card', 'none')  # none: the check compiles or compares, and runs nothing
ID = re.compile(r'(?:(?:REQ|HAZ|MSK|MRG|ADR|FND)-\d{3}|(?:INS|BLT|PAS)-[A-Za-z0-9_]+)(?![\w])')
MOST_FAILURES = 200
_loaded = time.time()
_started = None  # set by start()


def _git(folder, *args):
    try:
        r = subprocess.run(['git', '-C', folder, '--no-optional-locks', *args], capture_output=True, text=True)
    except OSError:
        return None
    return r.stdout.rstrip('\n') if r.returncode == 0 else None


def _tree(folder):
    """State of a git checkout, or None. Evidence files themselves are not a change."""
    commit = _git(folder, 'rev-parse', 'HEAD')
    status = _git(folder, 'status', '--porcelain', '--untracked-files=all')
    if commit is None or status is None:
        return None
    changed = [x[3:] for x in status.splitlines() if not re.match(r'evidence/.*\.json$', x[3:])]
    return {'commit': commit, 'branch': _git(folder, 'rev-parse', '--abbrev-ref', 'HEAD'), 'clean': not changed,
            'changed': changed}


def _told(which):
    """The same from TTLLVM_<which>_COMMIT and _DIRTY, which do not name the branch or the changed files."""
    commit, dirty = os.environ.get(f'TTLLVM_{which}_COMMIT'), os.environ.get(f'TTLLVM_{which}_DIRTY')
    return {'commit': commit, 'branch': None, 'clean': {'0': True, '1': False}.get(dirty), 'changed': None} if commit else None


def _sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def compilers_table(path=None):
    """{SHA-256 of a compiler: [commits]} from evidence/compilers.yaml. Its form is fixed, because this library has no YAML reader."""
    try:
        with open(path or COMPILERS) as f:
            rows = re.findall(r'^- sha256: ([0-9a-f]{64})\n  commits: \[([0-9a-f, ]+)\]$', f.read(), re.M)
    except OSError:
        return {}
    return {sha: re.findall(r'[0-9a-f]+', commits) for sha, commits in rows}


def real_compiler(exe):
    """The file that compiles. checks/hw/gate.sh puts a script in front of a compiler, and names that compiler in the file `judges`."""
    path = os.path.realpath(exe)
    try:
        with open(f'{os.path.dirname(path)}/judges') as f:
            path = os.path.realpath(f.read().strip())
    except OSError:
        pass
    return path


def commits_of(path, sha):
    """The LLVM commits that this compiler is known to be built from, or []. First its own file `llvm-commit`, if it was written for this
    very file: the commit, then the SHA-256 as second word or as `sha256 clang <its first 16 digits or more>` in a line of its own. Then the table."""
    try:
        with open(f'{os.path.dirname(os.path.dirname(path))}/llvm-commit') as f:
            text = f.read()
    except OSError:
        text = ''
    known = compilers_table().get(sha, [])
    m = re.match(r'([0-9a-f]{9,40})\b(?: ([0-9a-f]{64})\b|(?s:.*)^sha256 clang ([0-9a-f]{16,64})\b)', text, re.M)
    if m and sha.startswith(m[2] or m[3]):
        return [c for c in known if c.startswith(m[1])] or [m[1]]
    return known


def _source(path, sha, llvm):
    """What the record says about the source of the compiler under test. `llvm` is the checkout that is visible here. It says nothing about a
    compiler built elsewhere. A commit that the caller gave without a checkout stays: checks/hw/compiler.py has compared the SHA-256."""
    commits = commits_of(path, sha)
    if commits:
        return llvm if llvm and llvm['clean'] is not False and any(c.startswith(llvm['commit']) for c in commits) else \
            {'commit': commits[0], 'branch': None, 'clean': True, 'changed': []}
    build = os.environ.get('LLVM_BUILD')
    if os.environ.get('LLVM_SRC') and not (build and path.startswith(os.path.realpath(build) + '/')):
        return None
    return llvm


def _pins():
    with open(f'{ROOT}/pins.env') as f:
        return dict(re.findall(r'^(\w+)="?([^"\n]*)"?$', f.read(), re.M))


def _utc(t):
    return time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(t))


def clean(text, private=()):
    """Take out what may not be published: home folders, this machine's names, addresses."""
    text = str(text).replace(f'{ROOT}/', '').replace(ROOT, '.').replace(f'{WORK}/', 'work/')
    text = re.sub(r'/(?:home|Users)/[^/\s\'":]+(?:/[^/\s\'":]+)*/', '<home>/', text)  # the file's name stays, its folders go
    text = re.sub(r'\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b', '<address>', text)
    text = re.sub(r'\b\d{1,3}(?:\.\d{1,3}){3}\b(?!\.\d)', '<address>', text)
    text = re.sub(r'\b(?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}\b', '<address>', text)
    for w in private:
        if len(w) > 2:
            text = re.sub(rf'(?<![A-Za-z0-9]){re.escape(w)}(?![A-Za-z0-9])', '<private>', text)
    return text


def _built_by(what):
    """{compiler text: number of binaries}, from checks/lib/binaries.py's result or from a list of ELF files and folders."""
    if isinstance(what, dict):
        return dict(what)
    sys.path.insert(0, f'{ROOT}/checks/lib')
    import binaries
    seen = {}
    for f in binaries.elfs([what] if isinstance(what, str) else what):
        who = binaries.built_by(f)[1]
        seen[who] = seen.get(who, 0) + 1
    return seen


def _record(check, target, counts, failures, ids, failed_ids, seed, compilers, log, notes, started, passed):
    missing, now = {}, time.time()
    private = [w for w in os.environ.get('TTLLVM_PRIVATE', '').split(',') if w]

    def known(key, value, why):
        if value in (None, '', {}, []):
            missing[key] = why
            return None
        return value

    repo = known('repo', _tree(ROOT) or _told('REPO'), 'git cannot read this checkout here and TTLLVM_REPO_COMMIT is not set')
    src = os.environ.get('LLVM_SRC')
    llvm, why = (src and _tree(src)) or _told('LLVM'), 'no LLVM checkout is visible here and TTLLVM_LLVM_COMMIT is not set'
    image = known('image', os.environ.get('TTLLVM_IMAGE_ID'), 'a container cannot read its own image ID and TTLLVM_IMAGE_ID is not set')

    who = {}
    for role, (exe, built) in (compilers or {}).items():
        path = shutil.which(exe) if exe else None
        path = path and real_compiler(path)
        who[role] = {'program': exe and clean(exe, private), 'sha256': path and _sha256(path), 'named_in_binaries': _built_by(built or {})}
        if path and path != os.path.realpath(shutil.which(exe)):
            who[role]['stands_before'] = clean(path, private)  # `program` is a gate, and the SHA-256 is that of the compiler behind it
        if role == 'test' and path and re.search(r'clang|llc', os.path.basename(path)):
            llvm = _source(path, who[role]['sha256'], llvm)
            why = 'the compiler under test is not from $LLVM_BUILD, has no file llvm-commit and is not in evidence/compilers.yaml'
        known(f'compilers.{role}.sha256', path, 'the compiler is not a file that can be read here')
        known(f'compilers.{role}.named_in_binaries', who[role]['named_in_binaries'], 'the check read no compiler name from a binary')
    known('compilers', who, 'the check did not say which compilers it used')
    llvm = known('llvm', llvm, why)
    for name, t in (('repo', repo), ('llvm', llvm)):
        if t and t['changed'] is None:
            missing[f'{name}.changed'] = 'git cannot read this checkout here, so changed files have no names'

    r = {'format': FORMAT, 'check': check, 'result': 'pass' if passed else 'fail', 'target': target, 'package': os.environ.get('PKG') or None,
         'command': None, 'seed': seed, 'started': _utc(started), 'seconds': round(now - started, 1), 'counts': counts,
         'failures': [clean(x, private)[:500] for x in failures[:MOST_FAILURES]], 'ids': sorted(set(ids)),
         'repo': repo, 'llvm': llvm, 'compilers': who, 'image': image}
    if failed_ids:
        r['failed_ids'] = sorted(set(failed_ids))
    if len(failures) > MOST_FAILURES:
        missing['failures'] = f'{len(failures)} failures, the first {MOST_FAILURES} are listed; the log has the rest'
    known('package', r['package'], 'PKG is not set')
    known('seed', None if seed is None else str(seed), 'the check gave no seed')
    known('ids', r['ids'], 'the check named no IDs')
    with open('/proc/self/cmdline') as f:
        r['command'] = clean(shlex.join(f.read().rstrip('\0').split('\0')), private)
    if notes:
        r['notes'] = clean(notes, private)

    if target == 'simulator':
        lib = os.environ.get('TT_METAL_SIMULATOR')
        sha = _sha256(lib) if lib and os.path.isfile(lib) else None
        pins = _pins()
        r['simulator'] = {'version': pins['TTSIM_VERSION'] if sha and sha == pins['TTSIM_SHA256'] else None, 'sha256': sha}
        known('simulator.sha256', sha, 'TT_METAL_SIMULATOR names no file')
        known('simulator.version', r['simulator']['version'], 'the simulator is not the file pinned in pins.env')
    if target == 'card':
        r['card'] = {'type': os.environ.get('TTLLVM_CARD_TYPE') or None, 'firmware': os.environ.get('TTLLVM_CARD_FIRMWARE') or None}
        known('card.type', r['card']['type'], 'TTLLVM_CARD_TYPE is not set')
        known('card.firmware', r['card']['firmware'], 'TTLLVM_CARD_FIRMWARE is not set')

    out = os.environ.get('OUT') or f'{WORK}/out/{os.environ.get("PKG") or "host"}'
    os.makedirs(f'{out}/evidence', exist_ok=True)
    stem = f'{check}-{time.strftime("%Y%m%dT%H%M%SZ", time.gmtime(started))}-{target}-{repo["commit"][:7] if repo else "nocommit"}'
    n = 1
    while True:  # two runs may start in the same second
        name = stem if n == 1 else f'{stem}-{n}'
        try:
            f = open(f'{out}/evidence/{name}.json', 'x')
            break
        except FileExistsError:
            n += 1
    with f:
        r['log'] = None
        if log and os.path.isfile(log):
            shutil.copyfile(log, f'{out}/evidence/{name}.log')
            r['log'] = {'name': f'{name}.log', 'sha256': _sha256(f'{out}/evidence/{name}.log'), 'bytes': os.path.getsize(log)}
        known('log', r['log'], 'the check gave no log and did not call start()')
        r['missing'] = missing
        json.dump(r, f, indent=1)
        f.write('\n')
    print(f'evidence: {clean(f.name, private)}' + (f' (missing: {", ".join(missing)})' if missing else ''), flush=True)
    return f.name


def write(check, *, target, counts, failures, ids=(), failed_ids=None, seed=None, compilers=None, log=None, notes=None, started=None):
    """Save one run. Returns the path of the file, or None with EVIDENCE=off.

    counts     what was run, for example {'programs': 20, 'passed': 20}. Something must have been counted.
    failures   one line of text for each failure. Empty means the run passed.
    ids        every ID this run covered, written out in full, no patterns. Those that failed too.
    failed_ids those of `ids` that failed. In a failed run the others then count as passed. Without it, or if it is empty, a
               failed run counts as failed for all its IDs. Leave it out if a failure may concern IDs you cannot name.
    compilers  {'reference': (compiler, built), 'test': (compiler, built)}. `built` is what binaries.check() returned first,
               or a list of the ELF files and folders this compiler made.
    log        path of the full log. Not needed after start().
    started    time.time() at the start. Default: when start() was called, or when this library was loaded.
    """
    global _started
    if not re.fullmatch(r'[a-z0-9][a-z0-9_.]*', check):
        raise ValueError(f'check name {check!r}: use small letters, digits, dot and underscore')
    if target not in TARGETS:
        raise ValueError(f'target {target!r} is not one of {TARGETS}')
    ids, failed_ids = set(ids), set(failed_ids or ())
    bad = [i for i in ids if not ID.fullmatch(i)]
    if bad:
        raise ValueError(f'not IDs: {bad[:5]}')
    if isinstance(failures, str) or not all(isinstance(v, int) for v in counts.values()):
        raise ValueError('failures is a list of lines, and counts maps names to whole numbers')
    failures = [str(x) for x in failures]
    if failed_ids - ids or failed_ids and not failures:
        raise ValueError(f'failed_ids must be part of ids, and needs a failure: {sorted(failed_ids)[:5]}')
    if not any(v > 0 for v in counts.values()):
        failed_ids = set()  # then no ID passed either
        failures.append('nothing was counted, so nothing was checked')
    s, _started = _started, None
    if s:
        log, started = log or s['log'], started or s['time']
        _untee(s)
    if os.environ.get('EVIDENCE') == 'off':
        return None
    return _record(check, target, counts, failures, ids, failed_ids, seed, compilers, log, notes, started or _loaded, not failures)


def start(check, *, target):
    """Copy everything this process and its children print into a log, and make sure that a run which stops early is recorded."""
    global _started
    if target not in TARGETS:
        raise ValueError(f'target {target!r} is not one of {TARGETS}')
    import tempfile
    fd, log = tempfile.mkstemp(prefix='evidence-', suffix='.log')
    os.close(fd)
    sys.stdout.flush()
    sys.stderr.flush()
    keep = os.dup(1), os.dup(2)
    tee = subprocess.Popen(['tee', log], stdin=subprocess.PIPE)
    os.dup2(tee.stdin.fileno(), 1)
    os.dup2(tee.stdin.fileno(), 2)
    tee.stdin.close()
    _started = {'check': check, 'target': target, 'time': time.time(), 'log': log, 'tee': tee, 'keep': keep, 'pid': os.getpid()}
    atexit.register(_stopped_early)


def _untee(s):
    sys.stdout.flush()
    sys.stderr.flush()
    for fd, to in zip(s['keep'], (1, 2)):
        os.dup2(fd, to)
        os.close(fd)
    try:
        s['tee'].wait(10)  # ends when every child that inherited our output has ended
    except subprocess.TimeoutExpired:
        s['tee'].kill()


def _stopped_early():
    global _started
    s, _started = _started, None
    if not s or s['pid'] != os.getpid():
        return
    _untee(s)
    if os.environ.get('EVIDENCE') != 'off':
        _record(s['check'], s['target'], {}, ['the check ended before it reported a result'], (), None, None, None, s['log'], None, s['time'], False)


def facts(image=None, card=False):
    """What only the host can see, as environment variables."""
    import getpass, socket
    f = {'TTLLVM_PRIVATE': ','.join(sorted({getpass.getuser(), socket.gethostname(), socket.gethostname().split('.')[0]}))}
    for which, t in (('REPO', _tree(ROOT)), ('LLVM', _tree(os.environ['LLVM_SRC']) if os.environ.get('LLVM_SRC') else None)):
        if t:
            f[f'TTLLVM_{which}_COMMIT'], f[f'TTLLVM_{which}_DIRTY'] = t['commit'], '0' if t['clean'] else '1'
    if image:
        r = subprocess.run(['docker', 'image', 'inspect', '-f', '{{.Id}}', image], capture_output=True, text=True)
        if r.returncode == 0:
            f['TTLLVM_IMAGE_ID'] = r.stdout.strip()
    if card:
        d = os.environ.get('TT_SYSFS', '/sys/class/tenstorrent/tenstorrent!0')
        for key, name in (('TTLLVM_CARD_TYPE', 'tt_card_type'), ('TTLLVM_CARD_FIRMWARE', 'tt_fw_bundle_ver')):
            try:
                with open(f'{d}/{name}') as x:
                    f[key] = x.read().strip()
            except OSError:
                pass
    return f


def keep(folder):
    """Copy all runs of a folder into evidence/. All of them, so that nobody picks the runs that passed."""
    repo, logs = f'{ROOT}/evidence', f'{WORK}/evidence'
    os.makedirs(logs, exist_ok=True)
    refused = 0
    for name in sorted(os.listdir(folder)):
        if not name.endswith('.json'):
            continue
        with open(f'{folder}/{name}') as f:
            r = json.load(f)
        why = None
        if os.path.exists(f'{repo}/{name}'):
            continue
        if not r['repo']:
            why = 'no commit'
        elif not r['repo']['clean']:
            why = 'the tree had changes that no commit holds: ' + ', '.join((r['repo']['changed'] or ['names unknown'])[:5])
        elif r['log'] and _sha256(f'{folder}/{r["log"]["name"]}') != r['log']['sha256']:
            why = 'the log is not the one the run wrote'
        if why:
            refused += 1
            print(f'refused  {name}: {why}')
            continue
        if r['log']:
            shutil.copyfile(f'{folder}/{r["log"]["name"]}', f'{logs}/{r["log"]["name"]}')
        shutil.copyfile(f'{folder}/{name}', f'{repo}/{name}')
        print(f'kept     {name}: {r["result"]}')
    return refused


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='do', required=True)
    p = sub.add_parser('run')
    p.add_argument('--check', required=True)
    p.add_argument('--target', required=True, choices=TARGETS)
    p.add_argument('--ids', default='')
    p.add_argument('--seed')
    p.add_argument('command', nargs=argparse.REMAINDER)
    p = sub.add_parser('env')
    p.add_argument('--image')
    p.add_argument('--card', action='store_true')
    p = sub.add_parser('keep')
    p.add_argument('folder', nargs='?', default=f'{WORK}/out/MAIN/evidence')
    a = ap.parse_args()
    if a.do == 'env':
        print('\n'.join(f'{k}={v}' for k, v in facts(a.image, a.card).items()))
    if a.do == 'keep':
        sys.exit(bool(keep(a.folder)))
    if a.do == 'run':
        cmd = a.command[1:] if a.command[:1] == ['--'] else a.command
        if not cmd:
            ap.error('run needs a command after --')
        start(a.check, target=a.target)
        code = subprocess.run(cmd).returncode
        write(a.check, target=a.target, counts={'commands': 1}, failures=[f'exit code {code}'] if code else [],
              ids=[i for i in a.ids.split(',') if i], seed=a.seed)
        sys.exit(code if code >= 0 else 1)


if __name__ == '__main__':
    main()
