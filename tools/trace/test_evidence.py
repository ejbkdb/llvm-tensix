#!/usr/bin/env python3
"""Tests of the evidence library, on small runs of its own. Writes only to a temporary folder."""
import hashlib, json, os, subprocess, sys, tempfile, unittest
from pathlib import Path

HERE = os.path.dirname(os.path.realpath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
# In parts, so that the search for private data does not find this file.
HOME, ADDRESS, FIRMWARE = '/home/' + 'someone', '10.1' + '.2.3', '1.2' + '.3.0'


class Evidence(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.env = {k: v for k, v in os.environ.items() if k not in ('EVIDENCE', 'OUT') and not k.startswith('TTLLVM_')}
        self.env.update(OUT=self.dir.name, PKG='D1')

    def tearDown(self):
        self.dir.cleanup()

    def check(self, code, **env):
        """Run `code` as a check. Returns its exit code, what it printed and the evidence files it wrote."""
        r = subprocess.run([sys.executable, '-c', f'import sys; sys.path.insert(0, {HERE!r}); import evidence\n{code}'],
                           env={**self.env, **env}, capture_output=True, text=True, cwd=ROOT)
        d = f'{self.dir.name}/evidence'
        files = sorted(f for f in (os.listdir(d) if os.path.isdir(d) else []) if f.endswith('.json'))
        return r, [json.loads(Path(d, f).read_text()) for f in files]

    def test_one_call_is_enough(self):
        r, (e,) = self.check("evidence.write('v9', target='none', counts={'programs': 3, 'passed': 3}, failures=[], ids=['INS-SFPMAD'], seed=7)")
        self.assertEqual((r.returncode, e['result'], e['seed'], e['ids'], e['package']), (0, 'pass', 7, ['INS-SFPMAD'], 'D1'))
        self.assertRegex(e['repo']['commit'], '^[0-9a-f]{40}$')
        self.assertRegex(e['started'], r'^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$')

    def test_unknown_values_are_named_not_invented(self):
        _, (e,) = self.check("evidence.write('v9', target='card', counts={'n': 1}, failures=[])", LLVM_SRC='/nowhere')
        for k in ('image', 'llvm', 'log', 'seed', 'ids', 'compilers'):
            self.assertIn(k, e['missing'])
            self.assertFalse(e[k], k)
        self.assertEqual(e['card'], {'type': None, 'firmware': None})
        self.assertIn('card.firmware', e['missing'])

    def test_launcher_facts_are_used(self):
        _, (e,) = self.check("evidence.write('v9', target='card', counts={'n': 1}, failures=[])", LLVM_SRC='/nowhere',
                             TTLLVM_IMAGE_ID='sha256:abc', TTLLVM_CARD_TYPE='x', TTLLVM_CARD_FIRMWARE='1.2',
                             TTLLVM_LLVM_COMMIT='f' * 40, TTLLVM_LLVM_DIRTY='1')
        self.assertEqual((e['image'], e['card']), ('sha256:abc', {'type': 'x', 'firmware': '1.2'}))
        self.assertEqual((e['llvm']['commit'], e['llvm']['clean']), ('f' * 40, False))
        self.assertNotIn('image', e['missing'])
        self.assertIn('llvm.changed', e['missing'])

    def test_simulator_version_comes_from_the_file(self):
        fake = f'{self.dir.name}/sim.so'
        Path(fake).write_text('not the simulator')
        _, (e,) = self.check("evidence.write('v9', target='simulator', counts={'n': 1}, failures=[])", TT_METAL_SIMULATOR=fake)
        self.assertEqual((e['simulator']['version'], e['simulator']['sha256']), (None, hashlib.sha256(b'not the simulator').hexdigest()))
        self.assertIn('simulator.version', e['missing'])

    def test_failure_fails(self):
        _, (e,) = self.check("evidence.write('v9', target='none', counts={'n': 1}, failures=['lane 3 differs'])")
        self.assertEqual((e['result'], e['failures']), ('fail', ['lane 3 differs']))

    def test_failed_ids(self):
        call = "evidence.write('v9', target='none', counts={'n': %d}, failures=['x'], ids=['MSK-001', 'MSK-002']%s)"
        _, (e,) = self.check(call % (1, ", failed_ids={'MSK-002'}"))
        self.assertEqual((e['result'], e['ids'], e['failed_ids']), ('fail', ['MSK-001', 'MSK-002'], ['MSK-002']))

    def test_failed_ids_left_out(self):
        call = "evidence.write('v9', target='none', counts={'n': %d}, failures=['x'], ids=['MSK-001']%s)"
        _, files = self.check(';'.join(call % x for x in ((1, ''), (1, ', failed_ids=[]'), (0, ", failed_ids=['MSK-001']"))))
        self.assertEqual([(e['result'], 'failed_ids' in e) for e in files], [('fail', False)] * 3)

    def test_counting_nothing_fails(self):
        _, (e,) = self.check("evidence.write('v9', target='none', counts={'programs': 0}, failures=[])")
        self.assertEqual(e['result'], 'fail')

    def test_early_stop_is_recorded_with_its_log(self):
        r, (e,) = self.check("evidence.start('v9', target='none')\nprint('hello')\nsys.exit('it broke')")
        self.assertEqual((r.returncode, e['result']), (1, 'fail'))
        log = Path(self.dir.name, 'evidence', e['log']['name']).read_bytes()
        self.assertIn(b'hello', log)
        self.assertEqual(hashlib.sha256(log).hexdigest(), e['log']['sha256'])
        self.assertIn('hello', r.stdout)

    def test_log_holds_output_of_children(self):
        _, (e,) = self.check("import os\nevidence.start('v9', target='none')\nos.system('echo from a child')\n"
                             "evidence.write('v9', target='none', counts={'n': 1}, failures=[])")
        self.assertIn('from a child', Path(self.dir.name, 'evidence', e['log']['name']).read_text())
        self.assertEqual(e['result'], 'pass')

    def test_private_data_is_taken_out(self):
        _, (e,) = self.check(f"evidence.write('v9', target='none', counts={{'n': 1}}, failures=['{HOME}/x/y.cc on mybox at {ADDRESS}'])",
                             TTLLVM_PRIVATE='someone,mybox')
        text = json.dumps(e)
        for w in ('someone', 'mybox', ADDRESS, ROOT):
            self.assertNotIn(w, text)
        self.assertEqual(e['failures'], ['<home>/y.cc on <private> at <address>'])

    def test_wrong_calls_are_refused(self):
        for call in ("'v9', target='chip', counts={'n': 1}, failures=[]", "'v9', target='none', counts={'n': 1}, failures='text'",
                     "'v9', target='none', counts={'n': 1}, failures=[], ids=['INS-*']",
                     "'v9', target='none', counts={'n': 1}, failures=['x'], ids=['MSK-001'], failed_ids=['MSK-002']",
                     "'v9', target='none', counts={'n': 1}, failures=[], ids=['MSK-001'], failed_ids=['MSK-001']", "'V 9', target='none', counts={'n': 1}, failures=[]"):
            r, files = self.check(f'evidence.write({call})')
            self.assertIn('ValueError', r.stderr, call)
            self.assertEqual(files, [])

    def test_off(self):
        r, files = self.check("evidence.write('v9', target='none', counts={'n': 1}, failures=['planted'])", EVIDENCE='off')
        self.assertEqual((r.returncode, files), (0, []))

    def test_two_runs_in_one_second_both_stay(self):
        _, files = self.check("for i in range(3): evidence.write('v9', target='none', counts={'n': 1}, failures=[])")
        self.assertEqual(len(files), 3)

    def compiler(self, name='frozen', text='a compiler', commit=None):
        """A program that is called clang-24, with links as LLVM makes them. Returns the path of clang++ and the SHA-256."""
        b = Path(self.dir.name, name, 'bin')
        b.mkdir(parents=True)
        (b / 'clang-24').write_text(text)
        (b / 'clang-24').chmod(0o755)
        (b / 'clang++').symlink_to('clang-24')
        sha = hashlib.sha256(text.encode()).hexdigest()
        if commit:
            (b.parent / 'llvm-commit').write_text(commit.replace('SHA', sha).replace('16', sha[:16]))
        return str(b / 'clang++'), sha

    def built(self, cc, more='', **env):
        _, (e,) = self.check(f"{more}\nevidence.write('v9', target='none', counts={{'n': 1}}, failures=[], compilers={{'test': ({cc!r}, {{'clang version 24': 1}})}})", **env)
        for f in Path(self.dir.name, 'evidence').iterdir():
            f.unlink()
        return e

    def test_a_frozen_compiler_names_its_commit(self):
        """And not the checkout beside the check: ROOT is a checkout at another commit."""
        for n, text in enumerate(('f' * 40 + ' SHA\n', 'f' * 40 + ' some words\nsha256 clang 16\n')):
            cc, sha = self.compiler(f'c{n}', commit=text)
            e = self.built(cc, LLVM_SRC=ROOT)
            self.assertEqual((e['llvm']['commit'], e['compilers']['test']['sha256'], e['format']), ('f' * 40, sha, 2))

    def test_a_commit_file_of_another_compiler_is_not_used(self):
        cc, _ = self.compiler(commit='f' * 40 + ' ' + '0' * 64 + '\n')
        e = self.built(cc, LLVM_SRC=ROOT, LLVM_BUILD='/nowhere')
        self.assertIsNone(e['llvm'])
        self.assertIn('not from $LLVM_BUILD', e['missing']['llvm'])

    def test_the_table_names_the_commit(self):
        cc, sha = self.compiler()
        t = f'{self.dir.name}/table.yaml'
        Path(t).write_text(f'- sha256: {sha}\n  commits: [{"e" * 40}, {"d" * 40}]\n')
        use = f'evidence.COMPILERS = {t!r}'
        self.assertEqual(self.built(cc, use, LLVM_SRC=ROOT)['llvm']['commit'], 'e' * 40)
        e = self.built(cc, use, LLVM_SRC='/nowhere', TTLLVM_LLVM_COMMIT='d' * 40, TTLLVM_LLVM_DIRTY='0')
        self.assertEqual(e['llvm']['commit'], 'd' * 40)  # the other commit that builds the same program

    def test_a_compiler_of_the_build_folder_has_the_commit_of_the_source(self):
        cc, _ = self.compiler('build')
        head = subprocess.run(['git', '-C', ROOT, 'rev-parse', 'HEAD'], capture_output=True, text=True).stdout.strip()
        self.assertEqual(self.built(cc, LLVM_SRC=ROOT, LLVM_BUILD=f'{self.dir.name}/build')['llvm']['commit'], head)

    def test_a_gate_is_not_the_compiler(self):
        cc, sha = self.compiler(commit='f' * 40 + ' SHA\n')
        gate = Path(self.dir.name, 'gate')
        gate.mkdir()
        (gate / 'judges').write_text(cc + '\n')
        (gate / 'clang++').write_text('#!/bin/sh\n')
        (gate / 'clang++').chmod(0o755)
        e = self.built(str(gate / 'clang++'), LLVM_SRC=ROOT)
        self.assertEqual((e['compilers']['test']['sha256'], e['llvm']['commit']), (sha, 'f' * 40))
        self.assertIn('stands_before', e['compilers']['test'])

    def test_run_command(self):
        r = subprocess.run([sys.executable, f'{HERE}/evidence.py', 'run', '--check', 'lit', '--target', 'none', '--ids', 'INS-A,INS-B', '--',
                            'sh', '-c', 'echo out; exit 3'], env=self.env, capture_output=True, text=True, cwd=ROOT)
        d = f'{self.dir.name}/evidence'
        (f,) = [f for f in os.listdir(d) if f.endswith('.json')]
        e = json.loads(Path(d, f).read_text())
        self.assertEqual((r.returncode, e['result'], e['failures'], e['ids']), (3, 'fail', ['exit code 3'], ['INS-A', 'INS-B']))
        self.assertIn('exit 3', e['command'])

    def test_host_facts_hold_no_serial_number(self):
        d = f'{self.dir.name}/sys'
        os.mkdir(d)
        for n, v in (('tt_card_type', 'p150a'), ('tt_fw_bundle_ver', FIRMWARE), ('tt_serial', 'SECRET')):
            Path(d, n).write_text(v + '\n')
        r = subprocess.run([sys.executable, f'{HERE}/evidence.py', 'env', '--card'], env={**self.env, 'TT_SYSFS': d, 'USER': 'tester'}, capture_output=True, text=True)
        self.assertIn(f'TTLLVM_CARD_TYPE=p150a\nTTLLVM_CARD_FIRMWARE={FIRMWARE}\n', r.stdout, r.stderr)
        self.assertNotIn('SECRET', r.stdout)


class Keep(unittest.TestCase):
    """`keep`, in a small repository of its own."""

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        t = self.root = f'{self.dir.name}/repo'
        os.makedirs(f'{t}/tools/trace')
        os.makedirs(f'{t}/evidence')
        Path(t, 'tools/trace/evidence.py').write_text(Path(HERE, 'evidence.py').read_text())
        Path(t, 'pins.env').touch()
        self.env = {k: v for k, v in os.environ.items() if k != 'EVIDENCE' and not k.startswith('TTLLVM_')}
        self.env.update(OUT=f'{self.dir.name}/out', WORK=f'{self.dir.name}/work', PKG='D1', PYTHONDONTWRITEBYTECODE='1',
                        GIT_AUTHOR_NAME='t', GIT_AUTHOR_EMAIL='t', GIT_COMMITTER_NAME='t', GIT_COMMITTER_EMAIL='t')
        for c in ('init -q', 'add -A', 'commit -qm x'):
            subprocess.run(['git', '-C', t, *c.split()], check=True, env=self.env, capture_output=True)

    def tearDown(self):
        self.dir.cleanup()

    def tool(self, *a):
        return subprocess.run([sys.executable, f'{self.root}/tools/trace/evidence.py', *a], env=self.env, capture_output=True, text=True)

    def test_keeps_failed_runs_and_logs_and_refuses_a_changed_tree(self):
        self.tool('run', '--check', 'a', '--target', 'none', '--', 'false')
        self.tool('run', '--check', 'b', '--target', 'none', '--', 'true')
        Path(self.root, 'new.txt').write_text('x')
        self.tool('run', '--check', 'c', '--target', 'none', '--', 'true')
        r = self.tool('keep', f'{self.dir.name}/out/evidence')
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertEqual([f.split('-')[0] for f in sorted(os.listdir(f'{self.root}/evidence'))], ['a', 'b'])
        self.assertEqual(len(os.listdir(f'{self.dir.name}/work/evidence')), 2)
        self.assertRegex(r.stdout, r'refused +c-.*new\.txt')

    def test_a_changed_log_is_refused(self):
        self.tool('run', '--check', 'a', '--target', 'none', '--', 'echo', 'x')
        d = f'{self.dir.name}/out/evidence'
        (log,) = [f for f in os.listdir(d) if f.endswith('.log')]
        Path(d, log).write_text('something else')
        self.assertIn('refused', self.tool('keep', d).stdout)
        self.assertEqual(os.listdir(f'{self.root}/evidence'), [])


if __name__ == '__main__':
    unittest.main()
