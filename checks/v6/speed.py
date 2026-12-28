#!/usr/bin/env python3
"""V6's rule for speed: may three runs of each compiler say which one is faster?

  speed.py          the planted cases

Judged by the cycles that a frame takes on the device, in millions. Frames a second are printed beside them as a note and decide nothing (the integrator, 2026-12-28): they depend on the
host. On a busy host GCC's runs gave 254.4, 190.8 and 254.5, and with processors of its own one run in six still fell to 209.9, while the cycles were 5.302 million in every one of the six.
The compiler under test is too slow if its median is above GCC's by more than GCC's own spread, or by more than STEP if that is larger: the program prints no finer number. A spread among
GCC's own runs of more than 2 % of their median, or fewer than 3 runs of either side, is "not judged". That is no pass.
What a pass proves: no loss on the device larger than GCC's own spread. What it does not prove: anything about the time that the host takes.
"""
import statistics, sys
RUNS, SPREAD, STEP = 3, 0.02, 0.001


def judge(gcc, test):
    """'PASS', 'FAIL' or 'not judged', and why. Both arguments: million cycles for a frame, one for each run."""
    if min(len(gcc), len(test)) < RUNS:
        return 'not judged', f'{len(gcc)} runs of GCC and {len(test)} of the compiler under test, {RUNS} of each are needed'
    g, t, spread = statistics.median(gcc), statistics.median(test), round(max(gcc) - min(gcc), 6)
    said = f'median {t} against {g} million cycles a frame, {100 * (t / g - 1):+.2f} %, GCC\'s own spread is {spread:.3f}, {100 * spread / g:.2f} %'
    if spread > SPREAD * g:
        return 'not judged', f'{said}: over {100 * SPREAD:.0f} %, so GCC does not repeat itself'
    return ('FAIL', f'slower than GCC: {said}') if round(t - g, 6) > max(spread, STEP) else ('PASS', said)


CASES = [('GCC as measured, and the same cycles', [5.302] * 3, [5.302] * 3, 'PASS'),
         ('GCC as measured, one step of the last digit', [5.302] * 3, [5.303] * 3, 'PASS'),
         ('GCC as measured, two steps', [5.302] * 3, [5.304] * 3, 'FAIL'),
         ('GCC as measured, one of three runs is slow', [5.302] * 3, [5.302, 5.9, 5.302], 'PASS'),
         ('GCC as measured, and fewer cycles', [5.302] * 3, [5.1] * 3, 'PASS'),
         ('the loss of the rehearsal, 5 %', [5.302] * 3, [5.57] * 3, 'FAIL'),
         ('just within 2 %, and a loss as large as the spread', [100.0, 102.0, 100.0], [102.0] * 3, 'PASS'),
         ('just within 2 %, and a larger loss', [100.0, 102.0, 100.0], [102.1] * 3, 'FAIL'),
         ('just over 2 %', [100.0, 102.1, 100.0], [100.0] * 3, 'not judged'),
         ('one run', [5.302], [5.302], 'not judged'), ('a run of the compiler under test is missing', [5.302] * 3, [5.302] * 2, 'not judged'), ('no run at all', [], [], 'not judged')]

if __name__ == '__main__':
    bad = 0
    for what, g, t, want in CASES:
        got, why = judge(g, t)
        bad += got != want
        print(f'{"right" if got == want else "WRONG"}: {what}: {got}: {why}')
    print(f'V6 speed rule {"FAIL" if bad else "PASS"}: {len(CASES)} cases, {bad} wrong')
    sys.exit(bool(bad))
