#!/usr/bin/env python3
"""Planted faults for trace.py. Builds a small, correct example of this repository and of LLVM in a temporary folder, shows that
trace.py passes on it, then breaks one thing at a time and shows that trace.py fails and names that thing.
"""
import json, os, subprocess, sys, tempfile, unittest
from pathlib import Path

HERE = os.path.dirname(os.path.realpath(__file__))
HOME, ADDRESS = '/home/' + 'someone', '10.1' + '.2.3'  # in parts, so that the search for private data does not find this file

FILES = {
    'spec/instructions.yaml': '''\
- id: INS-SFPMAD
  title: multiply and add
  source: SFPMAD.md:1-10
  confidence: documented
''',
    'spec/hazards.md': '''\
# Hazards

| ID | First | Second | Source | Confidence |
|---|---|---|---|---|
| HAZ-001 | `SFPMAD` | `SFPAND` | SFPMAD.md:4 | documented |
| HAZ-002 | `SFPMAD` | `SFPOR` | SFPMAD.md:4 | inferred |
| HAZ-003 | `SFPMAD` | `SFPXOR` | SFPMAD.md:4 | retired: the card shows no difference |
''',
    'spec/masks.md': '''\
# Masks

| ID | Rule |
|---|---|
| MSK-001 | an overview, not a second entry |

### MSK-001 A condition clears lanes

**Source:** `examples/a.cc`, run through GCC
**Confidence:** measured

### MSK-002 An else turns the others on

Text. *Source:* the same example. *Confidence:* measured.
''',
    'docs/requirements.yaml': '''\
- id: REQ-001
  title: vectors agree
  source: PLAN.md
  pass_condition: all equal
  check: checks/v3/run.py
  package: G1
''',
    'docs/decisions/ADR-001-place.md': '''\
# ADR-001: Where the code goes

## Context
c
## Decision
d
## Alternatives
a
## Evidence
Not recorded.
## What would reverse it
w
''',
    'docs/findings.md': '''\
# Findings

## FND-001: A surprise

**Proof:** see [the decision](decisions/ADR-001-place.md#context)
**Reported by:** H0
**Repeated by the integrator:** no
''',
    'checks/v3/run.py': '# Covers: MSK-*, HAZ-*\n',
    'checks/v1/run.py': '# Covers: INS-SFPMAD\n',
    'README.md': '# Example\n\nSee [hazards](spec/hazards.md) and HAZ-001.\n',
}


class Trace(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.root, self.llvm = Path(self.dir.name, 'repo'), Path(self.dir.name, 'llvm')
        self.env = {**os.environ, 'LLVM_SRC': str(self.llvm), 'TTLLVM_PRIVATE': 'mybox', **{f'GIT_{w}_{k}': 'x' for w in
                    ('AUTHOR', 'COMMITTER') for k in ('NAME', 'EMAIL')}, 'PYTHONDONTWRITEBYTECODE': '1'}
        self.put('llvm/lib/Old.cpp', '// upstream\n', self.llvm)
        base = self.commit(self.llvm)
        self.put('llvm/lib/Hazards.cpp', '// Spec: HAZ-001, HAZ-002\n', self.llvm)
        self.commit(self.llvm)
        self.put('pins.env', f'LLVM_COMMIT={base}\n')
        for f, t in FILES.items():
            self.put(f, t)
        self.tested = self.commit()
        self.evidence('v3-1', ids=['MSK-001'])
        self.trace(0)
        self.commit()

    def tearDown(self):
        self.dir.cleanup()

    def git(self, *a, at=None):
        return subprocess.run(['git', '-C', str(at or self.root), *a], env=self.env, check=True, capture_output=True, text=True).stdout.strip()

    def put(self, f, text, at=None):
        p = (at or self.root) / f
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)

    def change(self, f, old, new):
        t = (self.root / f).read_text()
        self.assertIn(old, t)
        self.put(f, t.replace(old, new, 1))

    def commit(self, at=None):
        at = at or self.root
        if not (at / '.git').exists():
            at.mkdir(exist_ok=True)
            self.git('init', '-q', '-b', 'main', at=at)
        self.git('add', '-A', at=at)
        self.git('commit', '-qm', 'x', at=at)
        return self.git('rev-parse', 'HEAD', at=at)

    def evidence(self, name, **kw):
        self.put(f'evidence/{name}.json', json.dumps({
            'check': 'v3', 'command': 'checks/v3/run.py', 'target': 'simulator', 'result': 'pass', 'started': '2026-01-01T00:00:00Z',
            'counts': {'programs': 1}, 'failures': [], 'ids': [], 'repo': {'commit': self.tested, 'branch': 'main', 'clean': True},
            'missing': {}, **kw}, indent=1))

    def trace(self, code, *says, args=()):
        r = subprocess.run([sys.executable, f'{HERE}/trace.py', '--root', str(self.root), *args], env=self.env, capture_output=True, text=True)
        self.assertEqual(r.returncode, code, r.stdout + r.stderr)
        for s in says:
            self.assertIn(s, r.stdout)
        if code:
            self.assertEqual(r.stdout.count('ERROR'), len(says), r.stdout)  # nothing else is blamed
        return r.stdout

    def status(self, id):
        return next(l for l in (self.root / 'docs/status.md').read_text().splitlines() if l.startswith(f'| {id} '))

    # what is right

    def test_correct_example(self):
        self.trace(0, args=['--check'])
        self.assertIn('[pass 2026-01-01](../evidence/v3-1.json)', self.status('MSK-001'))
        self.assertIn('llvm-project/llvm/lib/Hazards.cpp', self.status('HAZ-001'))

    def test_missing_code_is_planned_until_the_merge(self):
        self.assertIn('planned (B4)', self.status('MSK-001'))
        self.git('tag', 'done/B4')
        self.trace(1, 'MSK-001: B4 is merged, but no code names this entry', 'MSK-002: B4 is merged')
        self.assertIn('**missing**', self.status('MSK-001'))

    def test_an_agents_own_run_is_marked(self):
        self.evidence('v3-2', ids=['MSK-001'], started='2026-01-02T00:00:00Z', repo={'commit': self.tested, 'branch': 'pkg/B4', 'clean': True})
        self.trace(0)
        self.assertIn('not repeated by the integrator', self.status('MSK-001'))

    def test_the_latest_run_counts_and_the_card_is_separate(self):
        self.evidence('v3-2', ids=['MSK-001'], started='2026-01-02T00:00:00Z', result='fail', failures=['x'])
        self.trace(0)
        self.assertIn('[fail 2026-01-02]', self.status('MSK-001'))
        self.assertTrue(self.status('MSK-001').endswith('|  |'), self.status('MSK-001'))

    def test_a_failed_run_that_names_the_failed_ids(self):
        self.evidence('v3-2', ids=['MSK-001', 'INS-SFPMAD'], failed_ids=['INS-SFPMAD'], started='2026-01-02T00:00:00Z', result='fail', failures=['x'])
        self.trace(0)
        self.assertIn('[pass 2026-01-02](../evidence/v3-2.json), in a run that failed for other entries', self.status('MSK-001'))
        self.assertIn('[fail 2026-01-02]', self.status('INS-SFPMAD'))

    def test_a_failed_run_that_names_no_failed_ids_failed_for_all(self):
        for more in ({}, {'failed_ids': []}):
            self.evidence('v3-2', ids=['MSK-001', 'INS-SFPMAD'], started='2026-01-02T00:00:00Z', result='fail', failures=['x'], **more)
            self.trace(0)
            for i in ('MSK-001', 'INS-SFPMAD'):
                self.assertIn('[fail 2026-01-02]', self.status(i))
            (self.root / 'evidence/v3-2.json').unlink()

    def needs(self, *names):
        """REQ-001 needs V3 and V9, and there is a check that writes each."""
        self.put('checks/v3/run.py', "# Covers: MSK-*, HAZ-*\nevidence.write('v3', target='simulator')\n")
        self.put('checks/v9/run.py', "evidence.write('v9', target='simulator')\n")
        self.change('docs/requirements.yaml', '  package: G1\n', f'  package: G1\n  needs: {", ".join(names)}\n')
        self.git('tag', 'done/G1')

    def test_a_requirement_that_needs_two_checks(self):
        self.needs('v3', 'v9')
        self.evidence('v3-2', ids=['REQ-001'])
        self.trace(1, 'REQ-001: G1 merged, but no evidence shows it is met')  # one of the two is not enough
        self.assertIn('**not met**: v3 [pass 2026-01-01]', self.status('REQ-001'))
        self.assertIn('v9 has no run that names it', self.status('REQ-001'))
        self.evidence('v9-1', check='v9', ids=['REQ-001'], started='2026-01-02T00:00:00Z', result='fail', failures=['x'])
        self.trace(1, 'no evidence shows it is met')
        self.assertIn('**fail**: v3 [pass 2026-01-01]', self.status('REQ-001'))
        self.evidence('v9-2', check='v9', ids=['REQ-001'], started='2026-01-03T00:00:00Z')
        self.trace(0)
        self.assertNotIn('**', self.status('REQ-001'))
        self.assertIn('v9 [pass 2026-01-03]', self.status('REQ-001'))

    def test_a_later_failure_of_one_of_two_checks(self):
        self.needs('v3', 'v9')
        self.evidence('v9-1', check='v9', ids=['REQ-001'])
        self.evidence('v3-2', ids=['REQ-001'], started='2026-01-02T00:00:00Z', result='fail', failures=['x'])
        self.evidence('v9-2', check='v9', ids=['REQ-001'], started='2026-01-03T00:00:00Z')
        self.trace(1, 'no evidence shows it is met')  # a newer pass of the other does not hide it
        self.assertIn('**fail**: v3 [fail 2026-01-02]', self.status('REQ-001'))

    OLD, NEW, OTHER = 'a' * 64, 'b' * 64, 'c' * 64

    def table(self, *rows):
        self.put('evidence/compilers.yaml', '# x\n' + ''.join(f'\n- sha256: {s}\n  commits: [{", ".join(c)}]\n' for s, *c in rows))

    def built(self, name, sha, commit, format=2, program='x/clang++', **kw):
        self.evidence(name, ids=['MSK-001'], started='2026-01-02T00:00:00Z', format=format, llvm=commit and {'commit': commit, 'clean': True},
                      compilers={'test': {'program': program, 'sha256': sha, 'named_in_binaries': {'clang version 24': 1}}}, **kw)

    def test_the_commit_of_a_known_compiler_is_shown(self):
        self.table((self.OLD, '1' * 40), (self.NEW, '2' * 40, '3' * 40))
        self.built('v3-2', self.OLD, '1' * 40)
        self.assertNotIn('warning', self.trace(0))
        self.assertIn('v3-2.json), LLVM 111111111', self.status('MSK-001'))
        for commit in ('3' * 40, '3' * 9, None):  # the second of two commits, a short one, and none at all
            self.built('v3-2', self.NEW, commit)
            self.trace(0)

    def test_an_old_record_is_corrected_by_the_table(self):
        self.table((self.OLD, '1' * 40))
        self.built('v3-2', self.OLD, '9' * 40, format=1)
        self.trace(0)
        self.assertIn('LLVM 111111111', self.status('MSK-001'))

    def test_a_compiler_that_is_not_in_the_table(self):
        self.table((self.OLD, '1' * 40))
        self.built('v3-2', self.OTHER, '9' * 40)
        self.assertIn('v3-2.json: compiler cccccccc is not in evidence/compilers.yaml. 1 records have it, and name LLVM 999999999', self.trace(0))
        self.assertIn('LLVM 999999999 by the record', self.status('MSK-001'))
        self.built('v3-2', self.OTHER, '9' * 40, format=1)
        self.assertIn('1 compilers of 1 older records are not in it: cccccccc', self.trace(0))

    # planted faults

    def test_a_new_record_that_contradicts_the_table(self):
        self.table((self.OLD, '1' * 40))
        self.built('v3-2', self.OLD, '9' * 40)
        self.trace(1, 'names LLVM 999999999, but its compiler aaaaaaaa was built from 111111111')

    def test_a_table_that_is_wrong(self):
        self.table((self.OLD, '1' * 9))
        self.trace(1, 'needs a whole SHA-256 and whole commits')
        self.table((self.OLD, '1' * 40), (self.OLD, '2' * 40))
        self.trace(1, 'is listed twice')
        self.put('evidence/compilers.yaml', f'- commits: [{"1" * 40}]\n  sha256: {self.OLD}\n')  # right as YAML, but evidence.py cannot read it
        self.trace(1, 'is not in the form that evidence.py reads')
        self.put('evidence/compilers.yaml', '- sha256: x\n')
        self.trace(1, 'is not a list of compilers')

    def test_a_requirement_that_needs_a_check_nobody_writes(self):
        self.needs('v3', 'v8')
        self.trace(1, 'needs v8, but no check writes a record of that name', 'no evidence shows it is met')

    def test_failed_ids_that_make_no_sense(self):
        self.evidence('v3-2', ids=['MSK-001'], failed_ids=['INS-SFPMAD'], result='fail', failures=['x'])
        self.trace(1, 'names failed_ids that are not in ids')
        self.evidence('v3-2', ids=['MSK-001'], failed_ids=['MSK-001'])
        self.trace(1, 'names failed_ids that are not in ids, or says pass')

    def test_unchecked_entry(self):
        self.change('checks/v1/run.py', 'Covers: INS-SFPMAD', '')
        self.assertIn('planned', self.trace(0) and self.status('INS-SFPMAD'))
        self.git('tag', 'done/S1')
        self.trace(1, 'INS-SFPMAD: S1 is merged, but no check covers this entry')

    def test_requirement_without_evidence(self):
        self.git('tag', 'done/G1')
        self.trace(1, 'REQ-001: G1 merged, but no evidence shows it is met')

    def test_missing_source(self):
        self.change('spec/instructions.yaml', '  source: SFPMAD.md:1-10\n', '')
        self.trace(1, 'spec/instructions.yaml:1: INS-SFPMAD: has no source')

    def test_missing_source_in_a_table(self):
        self.change('spec/hazards.md', '| SFPMAD.md:4 | inferred', '| | inferred')
        self.trace(1, 'HAZ-002: has no source')

    def test_missing_source_under_a_heading(self):
        self.change('spec/masks.md', '**Source:** `examples/a.cc`, run through GCC\n', '')
        self.trace(1, 'MSK-001: has no source')

    def test_missing_source_in_a_line_of_fields(self):
        self.change('spec/masks.md', '*Source:* the same example. ', '')
        self.trace(1, 'MSK-002: has no source')

    def test_source_that_does_not_exist(self):
        self.change('spec/hazards.md', 'SFPMAD.md:4 | inferred', 'SFPNOTHING.md:4 | inferred')
        self.trace(1, 'source SFPNOTHING.md is not in the instruction documents')

    def test_source_past_the_end(self):
        self.change('spec/hazards.md', 'SFPMAD.md:4 | inferred', 'SFPMAD.md:99999 | inferred')
        self.trace(1, 'SFPMAD.md:99999 is past the end')

    def test_source_in_a_document_that_does_not_exist(self):
        self.change('docs/findings.md', '# Findings\n', '# Findings\n\nAs `SFPMAD.md:99999` says.\n')
        self.trace(1, 'docs/findings.md:3: source SFPMAD.md:99999 is past the end')

    def test_missing_confidence(self):
        self.change('spec/instructions.yaml', 'documented', 'probably')
        self.trace(1, 'INS-SFPMAD: has no confidence')

    def test_broken_link(self):
        self.change('README.md', 'spec/hazards.md', 'spec/hazard.md')
        self.trace(1, 'README.md:3: broken link spec/hazard.md')

    def test_broken_link_to_a_heading(self):
        self.change('docs/findings.md', '#context', '#contents')
        self.trace(1, 'no such heading')

    def test_undefined_id(self):
        self.change('README.md', 'HAZ-001', 'HAZ-009')
        self.trace(1, 'HAZ-009 is not defined anywhere')

    def test_undefined_id_in_llvm(self):
        self.put('llvm/lib/New.cpp', '// Spec: HAZ-009\n', self.llvm)
        self.commit(self.llvm)
        self.trace(1, 'llvm-project/llvm/lib/New.cpp: HAZ-009 is not defined anywhere')

    def test_retired_id_in_code(self):
        self.put('llvm/lib/New.cpp', '// Spec: HAZ-003\n', self.llvm)
        self.commit(self.llvm)
        self.trace(1, 'HAZ-003 is retired')

    def test_retired_without_reason(self):
        self.change('spec/hazards.md', 'retired: the card shows no difference', 'retired: ')
        self.trace(1, 'HAZ-003: retired without a reason')

    def test_reused_id(self):
        self.change('spec/hazards.md', '| HAZ-002 |', '| HAZ-001 |')
        self.trace(1, 'HAZ-001: the ID is already used', 'HAZ-002 is not defined anywhere', 'HAZ-002 is gone')

    def test_reused_id_in_yaml(self):
        self.put('spec/instructions.yaml', 'INS-SFPMAD: {source: a, confidence: measured}\nINS-SFPMAD: {source: b, confidence: measured}\n')
        self.trace(1, 'INS-SFPMAD is defined twice')

    def test_removed_id(self):
        self.change('spec/instructions.yaml', 'INS-SFPMAD', 'INS-SFPMUL')
        self.change('checks/v1/run.py', 'INS-SFPMAD', 'INS-SFPMUL')
        self.trace(1, 'INS-SFPMAD is gone')

    def test_changed_meaning_is_pointed_out(self):
        self.change('spec/instructions.yaml', 'multiply and add', 'divide')
        self.assertIn('the title changed', self.trace(0))

    def test_decision_without_what_would_reverse_it(self):
        self.change('docs/decisions/ADR-001-place.md', '## What would reverse it\nw\n', '')
        self.trace(1, 'ADR-001: has no "what would reverse it"')

    def test_finding_without_proof(self):
        self.change('docs/findings.md', '**Proof:** see [the decision](decisions/ADR-001-place.md#context)\n', '')
        self.trace(1, 'FND-001: has no "proof"')

    def test_finding_as_a_table_of_fields(self):
        self.change('docs/findings.md', '**Proof:** see [the decision](decisions/ADR-001-place.md#context)\n**Reported by:** H0\n**Repeated by the integrator:** no\n',
                    '| | |\n|---|---|\n| Proof | see [the decision](decisions/ADR-001-place.md#context) |\n| Reported by | H0 |\n| Repeated by the integrator | no |\n')
        self.trace(0)
        self.change('docs/findings.md', '| Proof |', '| Proofs |')
        self.trace(1, 'FND-001: has no "proof"')

    def test_commit_that_does_not_exist(self):
        self.change('docs/findings.md', '**Reported by:** H0', '**Reported by:** H0, commit `' + 'dead' + 'beef`')
        self.trace(1, 'does not exist in this repository')

    def test_edited_evidence(self):
        self.change('evidence/v3-1.json', '"programs": 1', '"programs": 9')
        self.trace(1, 'evidence was edited')
        self.commit()
        self.trace(1, 'evidence was edited')

    def test_removed_evidence(self):
        (self.root / 'evidence/v3-1.json').unlink()
        self.commit()
        self.trace(1, 'evidence was removed')

    def test_removed_and_restored_evidence_is_fine(self):
        f = self.root / 'evidence/v3-1.json'
        text = f.read_text()
        f.unlink()
        self.commit()
        f.write_text(text)
        self.trace(0)
        self.commit()
        self.trace(0)

    def test_removed_and_restored_with_other_bytes(self):
        f = self.root / 'evidence/v3-1.json'
        text = f.read_text()
        f.unlink()
        self.commit()
        f.write_text(text + '\n')
        self.commit()
        self.trace(1, 'evidence was edited')

    def withdraw(self, **kw):
        w = {'file': 'v3-2.json', 'date': '2026-01-03', 'reason': 'it named the wrong ID', **kw}
        self.put('evidence/withdrawn.yaml', '- ' + '\n  '.join(f'{k}: {v}' for k, v in w.items() if v is not None) + '\n')

    def test_withdrawn_evidence_counts_for_nothing(self):
        self.evidence('v3-2', ids=['MSK-001', 'MSK-999'], started='2026-01-02T00:00:00Z')
        self.trace(1, 'MSK-999 is not defined anywhere')
        self.assertIn('v3-2.json', self.status('MSK-001'))
        self.withdraw(replaced_by='v3-1.json')
        self.trace(0)
        self.assertIn('v3-1.json', self.status('MSK-001'))  # the older run counts again
        line = self.status('[v3-2.json](../evidence/v3-2.json)')
        self.assertIn('| 2026-01-03 | [v3-1.json]', line)  # the reason stands in withdrawn.yaml

    def test_withdrawal_of_the_only_evidence_leaves_none(self):
        self.withdraw(file='v3-1.json')
        self.trace(0)
        self.assertNotIn('pass', self.status('MSK-001'))
        self.assertIn('nothing yet', self.status('[v3-1.json](../evidence/v3-1.json)'))

    def test_withdrawn_evidence_may_still_not_be_edited_or_removed(self):
        self.withdraw(file='v3-1.json')
        self.change('evidence/v3-1.json', '"programs": 1', '"programs": 9')
        self.trace(1, 'evidence was edited')
        (self.root / 'evidence/v3-1.json').unlink()
        self.trace(1, 'evidence was removed', 'file v3-1.json does not exist')

    def test_withdrawal_without_reason_or_date(self):
        self.withdraw(file='v3-1.json', reason=None)
        self.trace(1, 'v3-1.json is withdrawn without a reason')
        self.withdraw(file='v3-1.json', date=None)
        self.trace(1, 'v3-1.json is withdrawn without a date')

    def test_withdrawal_of_a_file_that_does_not_exist(self):
        self.withdraw(file='v3-9.json')
        self.trace(1, 'file v3-9.json does not exist')

    def test_withdrawal_replaced_by_a_file_that_does_not_exist(self):
        self.withdraw(file='v3-1.json', replaced_by='v3-9.json')
        self.trace(1, 'replaced_by v3-9.json does not exist')

    def test_evidence_from_a_changed_tree(self):
        self.evidence('v3-2', repo={'commit': self.tested, 'branch': 'main', 'clean': False})
        self.trace(1, 'uncommitted changes')

    def test_evidence_that_passed_with_failures(self):
        self.evidence('v3-2', failures=['lane 3'])
        self.trace(1, 'says pass')

    def test_requirement_shown_with_gcc_only(self):
        gcc = {'test': {'program': 'g++', 'sha256': 'x', 'named_in_binaries': {'GCC: (x) 15.1.0': 3}}}
        self.evidence('v3-2', ids=['REQ-001'], compilers=gcc)
        self.trace(1, 'the compiler under test was not LLVM')
        self.evidence('v3-2', ids=['REQ-001'], compilers={'test': {**gcc['test'], 'named_in_binaries': {'clang version 23': 3}}})
        self.trace(0)

    def test_table_without_a_source_column(self):
        self.change('spec/hazards.md', '| First | Second | Source | Confidence |', '| First | Second | Origin | Confidence |')
        self.trace(1, 'HAZ-001: has no source', 'HAZ-002: has no source')

    def test_evidence_of_an_unknown_commit(self):
        self.evidence('v3-2', repo={'commit': 'f' * 40, 'branch': 'main', 'clean': True})
        self.trace(1, 'does not exist')

    def test_status_page_out_of_date(self):
        self.change('docs/status.md', 'Merged packages', 'All packages')
        self.trace(1, 'is out of date', args=['--check'])

    def test_private_data(self):
        for text, what in ((f'{HOME}/projects', 'a home folder path'), (ADDRESS, 'an address'), ('on mybox', 'the name of this machine'),
                           ('someone@' + 'example.org', 'an e-mail address'), ('~' + '/projects/x', 'a path in a home folder'),
                           ('serial number: ' + '0123456789AB', 'a serial number')):
            with self.subTest(what=what):
                self.put('docs/note.md', text + '\n')
                self.trace(1, f'docs/note.md:1: private data: {what}')

    def test_private_data_in_code_and_llvm(self):
        self.put('checks/x.py', f'# {HOME}/x\n')
        self.put('llvm/lib/New.cpp', f'// {HOME}/x\n', self.llvm)
        self.commit(self.llvm)
        self.trace(1, 'checks/x.py:1: private data', 'LLVM changes:')


if __name__ == '__main__':
    unittest.main()
