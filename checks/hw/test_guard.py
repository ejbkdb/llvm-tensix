#!/usr/bin/env python3
"""Does the user's model come back, and only on a healthy card? Runs checks/hw/card against a stand-in for the card, Docker, tt-smi and the model.

  test_guard.py        seconds, no card

Each case plants one fault and compares the steps, in order, with what must happen. The cases follow the integrator's rules of 2026-12-28:
  1  the guard depends on nothing that can throw
  2  after a failed health check nothing starts before a reset and a passed one, no job and no model
  3  a wrong answer of the model: stop, reset, start again
Case 6 is about the processors of `run --own`.
What a pass proves: the order of the steps in the code. What it does not prove: that Docker, tt-smi and the model do what their stand-ins do. For that the
same faults were planted once on the real card, see reports/hw/incidents.md.
"""
import importlib.machinery, importlib.util, os, subprocess, sys, tempfile, types
HERE = os.path.dirname(os.path.abspath(__file__))


class World:
    """The card, and the model on it. steps: what was done, in order."""
    def __init__(self, damaged=False, cured_by=1, wrong=0, health='works', smi=0, slow=False):
        self.steps, self.damaged, self.cured_by, self.wrong, self.health, self.smi, self.slow = [], damaged, cured_by, wrong, health, smi, slow
        self.model = self.garbage = False
        self.job = 0
        self.loading = 0

    def state(self):
        if self.loading:
            self.loading -= 1
            return 'model-stalled', ''
        return ('model-idle' if self.model else 'free'), ''

    def run(self, cmd, **kw):
        out, rc = '', 0
        if cmd[0] == 'SMI':
            self.steps.append('reset')
            rc = self.smi
            if not rc:
                self.cured_by -= 1
                self.damaged = self.damaged and self.cured_by > 0
        elif cmd[0] == 'FAST':
            self.steps.append('model ' + cmd[1])
            self.model = cmd[1] == 'start'
            if self.model:
                self.garbage = self.damaged
                if self.slow:
                    rc, self.loading = 1, 5
        elif cmd[:2] == ['docker', 'kill']:
            self.steps.append('kill ' + cmd[2])
        return types.SimpleNamespace(returncode=rc, stdout=out, stderr='')

    def docker(self, name, image, mem, extra, cmd, facts=None, **kw):
        w = self

        class P:
            returncode = 0

            def poll(self):       # a job that ends at once, with this code
                self.returncode = w.job
                return w.job

            wait = poll

            def communicate(self, timeout=None):
                health = 'lasting' in cmd[0]
                if not health:
                    return 'V3 PASS', None
                if w.health == 'broken':
                    self.returncode = 1
                    return 'ImportError: planted', None
                self.returncode = int(w.damaged)
                w.steps.append('health fails' if w.damaged else 'health passes')
                return f'Lasting hazards {"FAIL" if w.damaged else "PASS"}: health', None
        return P()

    def answers(self):
        self.wrong -= 1
        ok = not self.garbage and self.wrong < 0
        self.steps.append('answer ' + ('right' if ok else 'wrong'))
        return ok


def load(w, folder):
    l = importlib.machinery.SourceFileLoader('card', f'{HERE}/card')
    c = importlib.util.module_from_spec(importlib.util.spec_from_loader('card', l))
    l.exec_module(c)
    c.HW, c.OUT, c.DAMAGED, c.LOCK, c.SMI, c.FAST = folder, folder, f'{folder}/damaged', f'{folder}/lock', 'SMI', 'FAST'
    c.subprocess = types.SimpleNamespace(run=w.run, TimeoutExpired=subprocess.TimeoutExpired, PIPE=-1, STDOUT=-2)
    c.time = types.SimpleNamespace(time=c.time.time, sleep=lambda s: None, strftime=c.time.strftime, gmtime=c.time.gmtime)
    c.state, c.docker, c.answers, c.say = w.state, w.docker, w.answers, lambda *x: None
    c.out_of = lambda *cmd: 'ttllvm-HW-left' if cmd[:2] == ('docker', 'ps') else ''
    open(f'{folder}/session.lock', 'w').close()
    return c


def throws(*a, **k):
    raise RuntimeError('planted')


END = ['reset', 'health passes', 'model start', 'answer right']
bad = n = 0


def case(name, want, got):
    global bad, n
    n += 1
    bad += want != got
    print(f'{"ok  " if want == got else "FAIL"} {name}' + ('' if want == got else f'\n     wanted {want}\n     got    {got}'))


def guard(name, w, want, back=True, change=lambda c: None):
    with tempfile.TemporaryDirectory() as d:
        c = load(w, d)
        change(c)
        rc = c.guard()
    case(name, (0 if back else 1, want), (rc, w.steps))


KILL = ['kill ttllvm-HW-left']
guard('the session is killed, nothing else is wrong', World(), KILL + END)
# 1. Planted: things that throw. The evidence library as a module that throws at everything, as on 28 December at 01:51:06Z
broken = types.ModuleType('evidence')
broken.__getattr__ = throws
sys.modules['evidence'] = sys.modules['compiler'] = broken
guard('1  evidence.py and compiler.py throw', World(), KILL + END)
guard('1  the line in jobs.jsonl throws', World(), KILL + END, change=lambda c: setattr(c, '_record', throws))
guard('1  clearing the card throws', World(), END, change=lambda c: setattr(c, 'clear_card', throws))
guard('1  the reset throws', World(), KILL + ['health passes', 'model start', 'answer right'], change=lambda c: setattr(c, 'reset', throws))
guard('1  giving the model back throws: the plain start', World(), KILL + ['reset', 'health passes', 'model start', 'answer right'], change=lambda c: setattr(c, 'give', throws))
guard('1  the health program cannot run: the answer decides', World(health='broken'), KILL + ['reset', 'reset', 'model start', 'answer right'])
guard('1  tt-smi fails, the card is healthy', World(smi=1), KILL + END)
guard('1  the host is slow, the script gives up after 3 minutes', World(slow=True), KILL + END)
# 2. Planted: a damaged core
guard('2  damaged, one reset cures it', World(damaged=True), KILL + END)
guard('2  damaged, two resets cure it', World(damaged=True, cured_by=2), KILL + ['reset', 'health fails'] + END)
guard('2  damaged for good: no model', World(damaged=True, cured_by=99), KILL + ['reset', 'health fails'] * 3, back=False)
with tempfile.TemporaryDirectory() as d:
    w = World(damaged=True)
    c = load(w, d)
    c.give()
    case('2  a session ends on a damaged core that no script has noticed', ['health fails'] + END, w.steps)
with tempfile.TemporaryDirectory() as d:
    w = World(damaged=True)
    c = load(w, d)
    c.healthy()
    job = types.SimpleNamespace(command=['anything'], env=[], name='x')
    case('2  a job after a failed health check is refused', (3, ['health fails']), (c.run(job), w.steps))
    c.reset('test')
    case('2  and the mark goes only with a reset and a passed check', (False, ['health fails', 'reset', 'health passes']), (os.path.exists(c.DAMAGED), w.steps))
# 3. Planted: wrong answers on a card that seems healthy
with tempfile.TemporaryDirectory() as d:
    w = World(wrong=1)
    load(w, d).give()
    case('3  the first answer is wrong', ['health passes', 'model start', 'answer wrong', 'model stop'] + END, w.steps)
guard('3  the same for the guard', World(wrong=1), KILL + ['reset', 'health passes', 'model start', 'answer wrong', 'model stop'] + END)
guard('3  always wrong: said, not tried for ever, and no server that gives wrong answers is left', World(wrong=9), KILL + ['reset', 'health passes', 'model start', 'answer wrong', 'model stop', 'reset', 'health passes', 'model start', 'answer wrong', 'model stop'], back=False)
# 4. Planted: a compiler that the integrator has marked as making wrong code, and a check of that which throws
del sys.modules['compiler'], sys.modules['evidence']
for name, broken_check, want in (('4  a job with a compiler marked DO-NOT-USE is refused', False, (3, [])), ('4  a job whose compiler cannot be checked is refused', True, (3, []))):
    with tempfile.TemporaryDirectory() as d:
        os.makedirs(f'{d}/cc/bin')
        open(f'{d}/cc/bin/clang++', 'w').close()
        if broken_check:
            sys.modules['compiler'] = broken
        else:
            open(f'{d}/cc/DO-NOT-USE', 'w').close()
        w = World()
        c, said = load(w, d), []
        c.say = lambda *x: said.append(' '.join(map(str, x)))
        got = c.run(types.SimpleNamespace(command=['bash', '-c', f'check --cc {d}/cc/bin/clang++'], env=[], name='x'))
        case(name, (*want, True), (got, w.steps, any('refused' in x or 'cannot tell' in x for x in said)))
# 5. Planted: no memory on the host, and a kernel that ends a job
quiet = types.ModuleType('evidence')
quiet.facts, quiet.write = lambda *a, **k: {}, lambda *a, **k: None
fine = types.ModuleType('compiler')
fine.forbidden, fine.named_in = lambda *a: None, lambda *a: {}
sys.modules['evidence'], sys.modules['compiler'] = quiet, fine
for name, free, code, want in (('5  a job is not started without free memory', 21, 0, (3, [])), ('5  it is with just enough', 22, 0, (0, [])),
                               ('5  a job ended from outside: reset and check', 99, 137, (137, ['reset', 'health passes'])),
                               ('5b a job ended by docker stop: reset and check', 99, 143, (143, ['reset', 'health passes']))):
    with tempfile.TemporaryDirectory() as d:
        w = World()
        c, w.job = load(w, d), code
        c.host = lambda: (free, '0 0 0')
        c.GAPS = f'{d}/gaps.json'
        job = types.SimpleNamespace(command=['x'], env=[], volume=[], name='x', kind=None, first=5, log=f'{d}/log', image='i', mem='14g', patience=0, check=None, ids='', seed=None, record=False, own=False)
        case(name, want, (c.run(job), w.steps))
with tempfile.TemporaryDirectory() as d:
    w = World()
    w.model = True
    c = load(w, d)
    c.host, c.enough_memory = lambda: (5, '0 0 0'), lambda mem, patience, real=c.enough_memory: real(mem, 0)
    c.start_guard = lambda: w.steps.append('guard')
    case('5  a session without free memory does not touch the model', (3, []), (c.session('x'), w.steps))
# 6: the processors that --own asks for are given back however the job ends, and nothing starts if nobody clears them
# The script that clears them answers only after the job has asked. A reserve.on that is there before is left over
for name, left_over, cleared, want in (('6  own processors, the job breaks', False, True, ('planted', True)), ('6  own processors, nobody clears them', False, False, ('SystemExit', False)),
                                       ('6  own processors, reserve.on was left by a script that has ended', True, False, ('SystemExit', False))):
    with tempfile.TemporaryDirectory() as d:
        c, ran = load(World(), d), []
        clock = iter(range(0, 1000, 5))
        if left_over:
            open(f'{d}/reserve.on', 'w').close()
        def script(_):
            if cleared and os.path.exists(f'{d}/reserve'):
                open(f'{d}/reserve.on', 'w').close()
        c.time = types.SimpleNamespace(time=lambda: next(clock), sleep=script)
        try:
            with c.reserved():
                ran.append(os.path.exists(f'{d}/reserve'))
                throws()
        except RuntimeError as e:
            end = str(e)
        except SystemExit:
            end = 'SystemExit'
        case(name, (*want, False), (end, bool(ran and ran[0]), os.path.exists(f'{d}/reserve')))
# 7: a working folder is not deleted under a running job, and nothing outside work/out/HW ever is
for name, running, folder, want in (('7  a folder while a job runs', 'ttllvm-HW-same-lines', 'x', (3, True)), ('7  a folder with only the guard there', 'ttllvm-HW-guard', 'x', (0, False)),
                                    ('7  a folder while another package works', 'ttllvm-B5-1', 'x', (0, False)), ('7  a folder outside', '', '../elsewhere', (3, True)), ('7  the whole of it', '', '.', (3, True))):
    with tempfile.TemporaryDirectory() as t:
        d = f'{t}/HW'
        os.makedirs(d)
        os.makedirs(f'{d}/{folder}', exist_ok=True)
        c = load(World(), d)
        c.out_of = lambda *cmd: running
        case(name, want, (c.remove([f'{d}/{folder}']), os.path.exists(f'{d}/{folder}')))
print(f'Guard {"FAIL" if bad else "PASS"}: {n - bad} of {n} cases')
sys.exit(bool(bad))
