"""pytest plugin for V4: write each result as it happens, and take a fixed sample for the quick mode.

TTLLVM_RESULTS  file that gets one JSON line per finished test: id, outcome, reason
TTLLVM_SAMPLE   keep about this many tests of each file, spread evenly over the collected order
TTLLVM_PROGRESS file that always holds the number and name of the last finished test
"""
import json, os, re

done = 0


def pytest_collection_modifyitems(config, items):
    n = int(os.environ.get('TTLLVM_SAMPLE', 0))
    if n and len(items) > n:
        keep = {i * len(items) // n for i in range(n)}
        items[:] = [x for i, x in enumerate(items) if i in keep]


def why(report):
    if isinstance(report.longrepr, tuple):
        return report.longrepr[2]
    text = '\n'.join([str(report.longrepr or '')] + [c for _, c in report.sections])
    # The simulator names what it cannot do and exits. That line is the real reason.
    m = re.search(r'(ERROR: \w+: [^\n]*|(?:Unimplemented|Undefined|Unsupported|Untested|NonContractual)\w*: [^\n]*)', text)
    if m:
        return m.group(1)
    # A compile that fails: the compiler's own message, not the command.
    m = re.search(r"Command's stderr:\s*(.*?)(?:\n\s*\n|\Z)", text, re.S)
    if m:
        l = [x for x in m.group(1).splitlines() if re.search('rror|will not fit|overflow|wrapper', x)] or m.group(1).splitlines()
        return 'does not build: ' + ' / '.join(re.sub(r'(/[^\s:/]+)+/', '', x) for x in l[:3])[:300]
    lines = [l for l in text.splitlines() if l.startswith('E ')] or text.splitlines()
    return ' / '.join(l.lstrip('E ').strip() for l in lines[:3])[:400]


def pytest_runtest_logreport(report):
    global done
    if os.environ.get('PYTEST_XDIST_WORKER'):
        return  # the controller sees every report
    if report.when == 'call' or report.outcome != 'passed':
        done += 1
        rec = {'id': report.nodeid, 'outcome': report.outcome if report.when == 'call' or report.skipped else 'error'}
        if report.outcome != 'passed':
            rec['reason'] = why(report)
        with open(os.environ['TTLLVM_RESULTS'], 'a') as f:
            f.write(json.dumps(rec) + '\n')
        if 'TTLLVM_PROGRESS' in os.environ:
            print(f'progress: test {done} {rec["outcome"]} {rec["id"]}', flush=True)
            with open(os.environ['TTLLVM_PROGRESS'] + '.new', 'w') as f:
                f.write(f'{done} {rec["id"]}\n')
            os.replace(os.environ['TTLLVM_PROGRESS'] + '.new', os.environ['TTLLVM_PROGRESS'])
