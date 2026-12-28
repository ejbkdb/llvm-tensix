#!/usr/bin/env python3
"""Copies the record of everything done with the card into the repository: reports/hw/jobs.jsonl.

  jobs.py      on the host. Reads work/hw/jobs.jsonl, leaves out names and folders of this machine, replaces the copy

Runs from before the evidence library have no evidence file. Their lines here are what is left of them: UTC time, exact command, commit,
changed files, exit code, stall, image ID and firmware version. `log` names a file in work/hw/logs, which is not in the repository.
"""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, f'{HERE}/../../tools/trace')
import evidence


def clean(x, key=''):
    if isinstance(x, dict):
        return {k: clean(v, k) for k, v in x.items()}
    if isinstance(x, list):
        return [clean(v) for v in x]
    # A firmware version looks like a network address to clean().
    return evidence.clean(x, [os.environ.get('USER', ''), os.uname().nodename]) if isinstance(x, str) and key not in ('firmware', 'image') else x


rows = [json.loads(l) for l in open(f'{evidence.WORK}/hw/jobs.jsonl')]
to = f'{evidence.ROOT}/reports/hw/jobs.jsonl'
with open(to, 'w') as f:
    f.writelines(json.dumps(clean(r)) + '\n' for r in rows)
print(f'{len(rows)} lines in {to}')
