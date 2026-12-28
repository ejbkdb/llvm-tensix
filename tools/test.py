#!/usr/bin/env python3
"""Runs, scores and lists the tests of checks/tests.yaml. The one way to test a compiler; docs/testing.md has the rules.

  tools/test.py list [test or suite...]            what there is
  tools/test.py run <test or suite...> [options]   runs them side by side as far as the machine has room, scores them, prints one table
      --seed n       default: the time. Printed, and enough to repeat the run
      --cc compiler  default: the clang++ that is built for the package
      --pkg ID       the package whose container and LLVM are used. Default: the name of the worktree's folder, and in the main checkout the merged LLVM
      --name x       folder for the output: work/out/<package>/runs/<x>. Default: the time
      --quick        small samples, also for tests that are only in `full`
      --keep         keep the built kernels, several GB
      --cpus n --mem n   room on this machine. Default 140 CPUs and 82 GB, so that others can work. A test that asks for more gets this much
  tools/test.py score <folder>                     scores a run again from its files
  tools/test.py doc [--check]                      writes the tables of docs/testing.md from the catalogue, or says that they are out of date
  tools/test.py check                              every script under checks/ is a test in the catalogue or named as a helper

A test is a name such as random.raw, a pattern such as 'random.*', or a suite: quick, full, self, card.
Runs on the host. Each test gets a container of its own through dev.sh. The exit code is 0 only if every test passed.

Each item of a test ends in one of six ways: right, wrong, refused, not_built, neither, not_run. A test passes only if none is wrong, refused or not built, its command says so too,
and something was right. There is no number of failures that is accepted, and a known issue is a failure.
"""
import argparse, collections, fnmatch, glob, json, os, re, shlex, shutil, subprocess, sys, threading, time
import yaml
ROOT = os.path.abspath(f'{os.path.dirname(os.path.abspath(__file__))}/..')
sys.path.insert(0, f'{ROOT}/tools/trace')
import evidence

OUTCOMES = ('right', 'wrong', 'refused', 'not_built', 'neither', 'not_run')
BAD = ('wrong', 'refused', 'not_built')
SUITES = ('quick', 'full', 'self', 'card')
PAGE, BEGIN, END = f'{ROOT}/docs/testing.md', '<!-- begin {} -->', '<!-- end {} -->'
WORK = ROOT.split('/work/wt/')[0] + '/work'


def catalogue():
    with open(f'{ROOT}/checks/tests.yaml') as f:
        c = yaml.safe_load(f)
    for name, t in c['tests'].items():
        t['name'] = name
        if not t.get('what') or not t.get('run') or not t.get('score') or not set(t['suites']) <= set(SUITES):
            sys.exit(f'test.py: {name} in checks/tests.yaml lacks what, run, score or a known suite')
    return c['tests'], c['helpers']


def issues():
    with open(f'{ROOT}/checks/issues.yaml') as f:
        return yaml.safe_load(f)


TESTS, HELPERS = catalogue()


def pick(words):
    got = []
    for w in words:
        new = [n for n, t in TESTS.items() if w in t['suites']] if w in SUITES else fnmatch.filter(TESTS, w)
        if not new:
            sys.exit(f'test.py: no test or suite is called {w}. See tools/test.py list')
        got += [n for n in new if n not in got]
    return got


# --- run -----------------------------------------------------------------------------------------------------------------------

def command(t, a, folder):
    package = 'MAIN' if '/work/wt/' not in ROOT else a.pkg
    built = f'{WORK}/llvm/{package}'
    values = {'cc': a.cc or f'{built}/build/bin/clang++', 'seed': str(a.seed + t.get('add', 0)), 'sample': '--quick' if a.quick else '--full', 'llvm': f'{built}/src', 'out': f'{WORK}/out/{package}/runs/{a.name}',
              'n': str(t['n'][0 if a.quick else 1]) if 'n' in t else '', 'kernels': f'{WORK}/out/{package}/runs/{a.name}/elf'}
    line = re.sub(r'\{(\w+)\}', lambda m: values[m[1]], t['run'])
    words = shlex.split(line)
    if words[0] == 'llvm-lit':
        words[0] = f'{built}/build/bin/llvm-lit'
    return words if t.get('host') else [f'{ROOT}/dev.sh', a.pkg, *words]


def run(names, a):
    folder = f'{WORK}/out/{"MAIN" if "/work/wt/" not in ROOT else a.pkg}/runs/{a.name}'
    os.makedirs(folder)
    left, busy, lock, done, scores = list(names), {}, threading.Condition(), set(), {}
    with open(f'{folder}/run.json', 'w') as f:
        json.dump({'tests': names, 'seed': a.seed, 'cc': a.cc, 'pkg': a.pkg, 'quick': a.quick}, f)

    def one(n):
        t, t0 = TESTS[n], time.time()
        env = {**os.environ, 'CPUS': str(t['cpus']), 'MEM': f'{t["mem"]}g', 'CC_LAST_ARGS': '-w'}
        env.pop('EVIDENCE', None)
        if t.get('host'):       # dev.sh sets these for the others
            env.update(OUT=os.path.dirname(os.path.dirname(folder)), PKG=a.pkg)
        words = command(t, a, folder)
        with open(f'{folder}/{n}.txt', 'w') as f:
            f.write(f'$ {shlex.join(words)}\n')
            f.flush()
            code = subprocess.run(words, cwd=ROOT, env=env, stdout=f, stderr=subprocess.STDOUT).returncode
            f.write(f'\nexit {code} after {time.time() - t0:.0f} s\n')
        if t.get('failures'):       # the next run of this check overwrites the file
            path = f'{os.path.dirname(os.path.dirname(folder))}/{t["failures"]}'
            if os.path.exists(path) and os.path.getmtime(path) >= t0:
                with open(path) as i, open(f'{folder}/{n}.failures', 'w') as o:
                    o.write(i.read())
        s = score(n, folder)
        with lock:
            scores[n] = s
            print(row(n, s), flush=True)
            del busy[n]
            done.add(n)
            lock.notify_all()

    print(f'{len(names)} tests, seed {a.seed}, output in {folder}')
    for t in (TESTS[n] for n in names):
        if t['cpus'] > a.cpus or t['mem'] > a.mem:
            print(f'{t["name"]} asks for {t["cpus"]} CPUs and {t["mem"]} GB. It gets at most {a.cpus} and {a.mem}, and can fail for that')
            t.update(cpus=min(t['cpus'], a.cpus), mem=min(t['mem'], a.mem))
    print(HEAD, flush=True)
    with lock:
        while left:
            cpus, mem = (sum(TESTS[n][k] for n in busy) for k in ('cpus', 'mem'))
            for n in left:
                t = TESTS[n]
                if (not busy or cpus + t['cpus'] <= a.cpus and mem + t['mem'] <= a.mem) and (t.get('after') not in names or t['after'] in done):
                    left.remove(n)
                    busy[n] = threading.Thread(target=one, args=(n,))
                    busy[n].start()
                    break
            else:
                lock.wait()
        while busy:
            lock.wait()
    if not a.keep:
        shutil.rmtree(f'{folder}/elf', ignore_errors=True)      # the kernels of kernels.build, several GB
    return folder, scores


# --- score --------------------------------------------------------------------------------------------------------------------

def score(name, folder):
    """The six numbers of a test that ran, what failed, and whether it passed."""
    t, how = TESTS[name], TESTS[name]['score']
    with open(f'{folder}/{name}.txt', errors='replace') as f:
        text = f.read()
    end = re.search(r'\nexit (-?\d+) after (\d+) s\n$', text)
    s = {**dict.fromkeys(OUTCOMES, 0), 'total': 0, 'exit': int(end[1]) if end else None, 'seconds': int(end[2]) if end else 0, 'record': None, 'why': [], 'failures': []}
    if not end:
        s['why'].append('it did not end')
    failures = [l[5:].strip() for l in text.splitlines() if l.startswith(('FAIL ', 'FAIL:'))]
    if os.path.exists(f'{folder}/{name}.failures'):
        with open(f'{folder}/{name}.failures') as f:
            failures = [l.strip() for l in f if not l.startswith('counts:')]       # numbers of instructions are a measurement, see docs/what-works.md
    if how == 'exit':
        s['total'] = 1
        s['right' if s['exit'] == 0 else 'wrong'] = 1
    elif 'line' in how:
        for m in re.finditer(how['line'], text):
            for k, v in m.groupdict().items():
                if v:
                    s[re.sub(r'_\d$', '', k)] += int(v)
        s['right'] = s['right'] or max(0, s['total'] - sum(s[k] for k in OUTCOMES))
        s['total'] = sum(s[k] for k in OUTCOMES)
    else:
        found = [m for m in re.findall(r'^evidence: \S*?([^/\s]+\.json)', text, re.M) if re.match(re.escape(how['record']) + r'-\d{8}T', m)]
        out = os.path.dirname(os.path.dirname(folder))
        parts = [r for m in found for p in (f'{out}/evidence/{m}', f'{ROOT}/evidence/{m}') if os.path.exists(p) for r in [json.load(open(p))]][:len(found)]
        if not parts:
            s['why'].append(f'it left no record {how["record"]}')
        else:
            s['record'] = found[0]
        for r in parts:
            listed = r['failures']
            if not os.path.exists(f'{folder}/{name}.failures') and len(listed) >= len(failures):
                failures = listed

            def count(keys):
                n = 0
                for k in keys:
                    if k.startswith('#!'):
                        n += sum(k[2:] not in x for x in listed)
                    elif k.startswith('#'):
                        n += sum(k[1:] in x for x in listed)
                    else:
                        n += r['counts'].get(k, 0)
                return n
            total, got = count(how['total']), {k: count(v) for k, v in how.items() if k in OUTCOMES and v != 'rest'}
            for k in how:
                if how[k] == 'rest':
                    got[k] = total - sum(got.values())
            s['total'] += total
            for k, v in got.items():
                s[k] += v
        if sum(s[k] for k in OUTCOMES) != s['total'] or min(s[k] for k in OUTCOMES) < 0:
            s['why'].append(f'its numbers do not add up to {s["total"]}')
    if not s['right'] and not s['why'] and not any(s[k] for k in BAD):
        s['why'].append('nothing was right')
    if s['exit'] and not any(s[k] for k in BAD):
        s['why'].append(f'its command ended with {s["exit"]}')
    bad = sum(s[k] for k in BAD)
    if how != 'exit' and len(failures) < bad:       # a failure that nobody can look up is not a known one
        failures = [*failures, *([f'{name}: {k}' for k in BAD if s[k]] if not failures else [f'{name}: {bad - len(failures)} more, which neither its output nor its record names'])]
    known, new = collections.Counter(), []
    # A check that counts failures without naming them still gets a line for each kind, so that nothing is lost.
    for x in failures or ([f'{name}: {w}' for w in s['why']] or [f'{name}: {k}' for k in BAD if s[k]]):
        i = next((i['id'] for i in issues() if fnmatch.fnmatch(name, i['test']) and re.search(i['shows'], x)), None)
        known[i] += 1
        if not i:
            new.append(x[:300])
    s['issues'], s['failures'] = {k: v for k, v in known.items() if k}, new
    s['pass'] = not (s['why'] or any(s[k] for k in BAD))
    return s


HEAD = f'{"":8}{"test":24}{"total":>9}{"right":>9}{"wrong":>7}{"refused":>9}{"unbuilt":>9}{"neither":>9}{"not compared":>14}{"time":>8}  issues'


def row(n, s):
    say = ', '.join(s['issues']) + (', ' if s['issues'] and s['failures'] else '') + (f'{len(s["failures"])} NEW' if s['failures'] else '')
    return f'{"pass" if s["pass"] else "FAIL":8}{n:24}{s["total"]:>9,}' + ''.join(f'{s[k]:>{w},}' for k, w in zip(OUTCOMES, (9, 7, 9, 9, 9, 14))) + f'{s["seconds"]:>6} s  {say}'


def report(folder, scores, record):
    """The table, new failures first, and one record of the whole run."""
    with open(f'{folder}/run.json') as f:
        r = json.load(f)
    failed = [n for n, s in scores.items() if not s['pass']]
    text = [HEAD, *(row(n, scores[n]) for n in r['tests'] if n in scores), '']
    for n in failed:
        for x in scores[n]['why']:
            text.append(f'{n}: {x}')
        for x in scores[n]['failures'][:5]:
            text.append(f'NEW {n}: {x}')
        if len(scores[n]['failures']) > 5:
            text.append(f'NEW {n}: and {len(scores[n]["failures"]) - 5} more')
    for i in issues():
        shown = sum(s['issues'].get(i['id'], 0) for s in scores.values())
        whole = fnmatch.filter(scores, i['test'])
        if shown:
            text.append(f'{i["id"]} {i["title"]}: {shown} failures. {i["state"].split(". ")[0]}, {i["owner"]}')
        elif whole and not r['quick'] and set(whole) == set(fnmatch.filter([n for n, t in TESTS.items() if 'full' in t['suites']], i['test'])):
            text.append(f'{i["id"]} {i["title"]}: GONE in this run. Take it out of checks/issues.yaml if that holds')
    new = sum(len(s['failures']) for s in scores.values())
    text.append(f'\n{"PASS" if not failed else "FAIL"}: {len(scores) - len(failed)} of {len(scores)} tests pass, {new} new failures, seed {r["seed"]}{", small samples" if r["quick"] else ""}. Output: {folder}')
    text = '\n'.join(text)
    with open(f'{folder}/result.txt', 'w') as f:
        f.write(text + '\n')
    with open(f'{folder}/result.json', 'w') as f:
        json.dump(scores, f, indent=1)
    if record:
        package = 'MAIN' if '/work/wt/' not in ROOT else r['pkg']
        os.environ.update(OUT=f'{WORK}/out/{package}', PKG=r['pkg'], LLVM_SRC=f'{WORK}/llvm-project' if package == 'MAIN' else f'{WORK}/llvm/{package}/src')
        # dev.sh tells a container these. This run is on the host
        git = lambda *w: subprocess.run(['git', '-C', os.environ['LLVM_SRC'], *w], capture_output=True, text=True).stdout.strip()
        os.environ.update(TTLLVM_LLVM_COMMIT=git('rev-parse', 'HEAD'), TTLLVM_LLVM_DIRTY=str(int(bool(git('status', '--porcelain')))),
                          TTLLVM_IMAGE_ID=subprocess.run(['docker', 'image', 'inspect', 'tt-llvm-dev:latest', '--format', '{{.Id}}'], capture_output=True, text=True).stdout.strip())
        evidence.write('suite', target='simulator' if any(n.startswith(('random', 'kernels')) for n in scores) else 'none', seed=r['seed'], log=f'{folder}/result.txt',
                       counts={'tests': len(scores), 'tests that pass': len(scores) - len(failed), 'new failures': new, **{f'{n}, {k}': s[k] for n, s in scores.items() for k in ('total', *OUTCOMES)}},
                       failures=[f'{n}: ' + ', '.join([f'{s[k]} {k}' for k in BAD if s[k]] + s['why'] + list(s['issues'])) for n, s in scores.items() if not s['pass']],
                       compilers={'test': (r['cc'] or f'{WORK}/llvm/{package}/build/bin/clang++', [])},
                       notes='Records of the single tests: ' + ', '.join(f'{n} {s["record"]}' for n, s in scores.items() if s['record']))
    return text, not failed


# --- the page ----------------------------------------------------------------------------------------------------------------

def cell(x):
    return str(x).replace('|', '\\|').replace('\n', ' ')


def tables():
    rules = {}      # each way to read a record once, with a number: many tests share one

    def scored(t):
        h = t['score']
        if h == 'exit':
            return 'One answer: its command ends with 0'
        if 'line' in h:
            return 'The numbers in its last lines'
        row = (f'`{h["record"]}`', *(' + '.join(part(x) for x in h[k]) if h.get(k, 'rest') != 'rest' else 'the rest' if k in h else '' for k in ('total', *OUTCOMES)))
        return f'Rule {rules.setdefault(row, len(rules) + 1)}'

    def part(x):      # "#" counts the failures in the record, "#text" those with the text, "#!text" those without it
        if not x.startswith('#'):
            return f'"{x}"'
        return 'failures' + (f' {"without" if x[1:2] == "!" else "with"} "{x.lstrip("#!")}"' if len(x) > 1 else '')
    groups = collections.defaultdict(list)
    for n, t in TESTS.items():
        groups[n.split('.')[0]].append(f'| `{n}` | {cell(t["what"])} | {", ".join(t["suites"])} | {cell(scored(t))} |')
    names = {'encoding': 'Encoding', 'llvm': 'LLVM\'s own tests', 'binary': 'C++, objects and linking', 'vector': 'Small vector programs with known answers', 'sfpi': 'Tenstorrent\'s compiler tests', 'random': 'Random programs',
             'waits': 'Hardware waits', 'kernels': 'Real kernels', 'spec': 'The specs', 'self': 'The tests themselves', 'repo': 'The repository', 'card': 'The card'}
    tests = '\n\n'.join(f'### {names[g]}\n\n| Test | What it compares | Suites | How it is scored |\n|---|---|---|---|\n' + '\n'.join(r) for g, r in groups.items())
    heads = ('Rule', 'Record', 'Total', *({'not_run': 'Not compared'}.get(k, k.replace('_', ' ').capitalize()) for k in OUTCOMES))
    tests += '\n\n### The rules\n\nWhich number of a record is which outcome. A word in quotation marks is the name of a count in the record.\n\n' + '\n'.join(
        '| ' + ' | '.join(r) + ' |' for r in (heads, ['---'] * len(heads), *([str(n), *map(cell, row)] for row, n in rules.items())))
    known = '| Issue | Test | Kind | Cause | Owner | State |\n|---|---|---|---|---|---|\n' + '\n'.join(
        f'| **{i["id"]}** {cell(i["title"])} | `{i["test"]}` | {i["kind"].replace("_", " ")} | {cell(i["cause"])} | {cell(i["owner"])} | {cell(i["state"])} |' for i in issues())
    return {'tests': tests, 'issues': known}


def doc(check):
    with open(PAGE) as f:
        old = f.read()
    text = old
    for k, v in tables().items():
        a, b = BEGIN.format(k), END.format(k)
        if text.count(a) != 1 or text.count(b) != 1:
            sys.exit(f'test.py: docs/testing.md needs {a} and {b} once each')
        text = text[:text.index(a) + len(a)] + '\n' + v + '\n' + text[text.index(b):]
    if check and text != old:
        sys.exit('test.py: docs/testing.md is out of date. Run tools/test.py doc')
    if not check:
        with open(PAGE, 'w') as f:
            f.write(text)
    print('test.py doc: PASS')


def check():
    """A script that nobody has put into the catalogue is a test that nobody runs."""
    files = subprocess.run(['git', '-C', ROOT, 'ls-files', '--cached', '--others', '--exclude-standard', 'checks'], capture_output=True, text=True, check=True).stdout.split()
    named = ' '.join(t['run'] for t in TESTS.values())
    first = {n: next(w for w in shlex.split(t['run']) if '=' not in w and w != 'env') for n, t in TESTS.items() if 'card' not in t['suites']}
    helpers = [p for v in HELPERS.values() for p in (v if isinstance(v, list) else [v])]
    bad = []
    for f in files:
        if f.endswith(('.py', '.sh')) and f not in named and not any(fnmatch.fnmatch(f, p) for p in helpers):
            with open(f'{ROOT}/{f}') as g:
                if re.search(r'__main__|argparse|sys\.argv|^set -|\$1', g.read(), re.M):
                    bad.append(f)
    bad += [f'{p} is named as a helper and does not exist' for p in helpers if not glob.glob(f'{ROOT}/{p}', recursive=True)]
    bad += [f'{i["id"]}: no test is called {i["test"]}' for i in issues() if i['test'] != 'none yet' and not fnmatch.filter(TESTS, i['test'])]
    bad += [f'{n}: {w} cannot be started, it is not executable' for n, w in first.items() if '/' in w and not os.access(f'{ROOT}/{w}', os.X_OK)]
    for b in bad:
        print('FAIL', b)
    print(f'test.py check: {"FAIL" if bad else "PASS"}, {len(TESTS)} tests, {len(issues())} issues')
    return not bad


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('do', choices=('list', 'run', 'score', 'doc', 'check'))
    ap.add_argument('what', nargs='*')
    ap.add_argument('--seed', type=int, default=int(time.time()))
    ap.add_argument('--cc')
    ap.add_argument('--pkg', default=os.path.basename(ROOT) if '/work/wt/' in ROOT else 'K1')
    ap.add_argument('--name', default=time.strftime('%Y%m%dT%H%M%SZ', time.gmtime()))
    ap.add_argument('--quick', action='store_true')
    ap.add_argument('--cpus', type=int, default=140)
    ap.add_argument('--mem', type=int, default=82)
    ap.add_argument('--keep', action='store_true')
    ap.add_argument('--check', action='store_true')
    a = ap.parse_args()
    if a.do == 'list':
        for n in pick(a.what or ['*']):
            print(f'{n:24} {",".join(TESTS[n]["suites"]):11} {TESTS[n]["what"]}')
    elif a.do == 'doc':
        doc(a.check)
    elif a.do == 'check':
        sys.exit(not check())
    elif a.do == 'score':
        folder = os.path.abspath(a.what[0])
        text, good = report(folder, {n: score(n, folder) for n in json.load(open(f'{folder}/run.json'))['tests'] if os.path.exists(f'{folder}/{n}.txt')}, False)
        print(text)
        sys.exit(not good)
    else:
        names = pick(a.what or ['quick'])
        if card := [n for n in names if 'card' in TESTS[n]['suites']]:
            sys.exit('test.py: tests on the card are started by checks/hw/card, one at a time:\n' + '\n'.join(f'  {n}: {TESTS[n]["run"]}' for n in card))
        a.quick = a.quick or a.what in ([], ['quick'])
        folder, scores = run(names, a)
        text, good = report(folder, scores, True)
        print('\n' + text.split('\n\n', 1)[1])
        sys.exit(not good)
