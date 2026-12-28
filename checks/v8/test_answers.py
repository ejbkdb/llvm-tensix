#!/usr/bin/env python3
"""Can the comparison of V7 and V8 fail? One planted difference of each kind, and the prompts themselves.

  test_answers.py      a second, no card

Passes if equal answers pass, each planted difference is named once, a slower side is called slower only beyond the first side's own spread (V7) or
by 1 % in runs made in turn (V8), and
prompts.py gives 50 different requests, the same ones each time, with lines that differ.
"""
import copy, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import answers, prompts

row = lambda name, n=0, sec=5.0: {'file': 0, 'round': n, 'name': name, 'answer': {'content': 'a b c', 'reasoning': 'r', 'tool_calls': [{'function': {'name': 'f', 'arguments': '{}'}}]},
                                  'finish': 'length', 'usage': {'prompt_tokens': 9, 'completion_tokens': 512}, 'logprobs': {'content': [{'logprob': -0.5}]}, 'seconds': sec}
one = [row('p'), row('q'), row('p', 1), row('q', 1)]
bad = [] if answers.same(one, one) == (2, []) else ['equal answers do not pass']
plants = {'text': lambda x: x['answer'].update(content='a b d'), 'reasoning': lambda x: x['answer'].update(reasoning='s'), 'finish': lambda x: x.update(finish='stop'),
          'tool call': lambda x: x['answer']['tool_calls'][0]['function'].update(arguments='{"a":1}'), 'token count': lambda x: x['usage'].update(completion_tokens=511),
          'log probability': lambda x: x['logprobs']['content'][0].update(logprob=-0.5000001)}
for name, plant in plants.items():
    for side in (0, 1):
        s = [copy.deepcopy(one), copy.deepcopy(one)]
        plant(s[side][3])
        if len(answers.same(*s)[1]) != 1:
            bad.append(f'planted {name} on side {side + 1} is not named once')
if not answers.same(one, one[:1])[1]:
    bad.append('a missing prompt is not seen')
rate = lambda x: 512 / x['seconds']
runs = lambda *sec: [row('p', n, s) for n, s in enumerate(sec)]
for sec, want in (((5.0, 5.1), False), ((5.09, 5.09), False), ((5.3, 5.3), True)):
    if answers.speed(runs(5.0, 5.1), runs(*sec), rate, 1)[1] != want:
        bad.append(f'rate with {sec} s: slower is not {want}')
    if answers.speed(runs(5.0, 5.1), runs(*sec), lambda x: x['seconds'], -1)[1] != want:
        bad.append(f'time with {sec} s: slower is not {want}')
# `pace`: three runs of four rounds. The first round is 5 % slow and must not count. One run of either side may be slow by 3 %, as a busy machine makes it.
def turns(slower=0.0, busy=(), files=3, drift=0.0):
    return [{**row(p, n, s * (1 + slower) * (1.05 if n == 0 else 1) * (1.03 if (f, n) in busy else 1) * (1 + drift * (n % 2))), 'file': f}
            for f in range(files) for n in range(4) for p, s in (('p', 5.0), ('q', 8.0), ('r', 16.0))]
PACE = [('equal', turns(), 0), ('1 % slower', turns(0.01), 1), ('1 % faster', turns(-0.01), 0), ('0.3 % slower', turns(0.003), 0),
        ('equal, two rounds disturbed', turns(busy=((0, 1), (2, 3))), 0), ('1 % slower, two rounds disturbed', turns(0.01, ((0, 1), (2, 3))), 1), ('two runs only', turns(files=2), 1)]
for name, two, want in PACE:
    if len(answers.pace(turns(), two, rate)[1]) != want:
        bad.append(f'pace, {name}: {answers.pace(turns(), two, rate)}, not {want} faults')
noisy = [{**x, 'seconds': x['seconds'] * (1.02 if (x['file'] * 3 + x['round']) % 2 else 1)} for x in turns()]
if not any('itself' in f for f in answers.pace(noisy, turns(), rate)[1]):
    bad.append('pace does not see that the first side differs from itself')
# `paired`: three starts, and prompt q is 27 % faster in round 2 of every start. One start of the first side is 0.4 % slow, which is the limit
def starts(change=0.0, own=(0.0, 0.0, 0.004), files=3, text='x', fast=2):
    return [{'file': f, 'round': n, 'name': p, 'answer': text if p == 'q' else 'x', 'seconds': s * (1 + change) * (1 + own[f]) / (1.27 if p == 'q' and n == fast else 1)}
            for f in range(files) for n in range(4) for p, s in (('p', 5.0), ('q', 8.0), ('r', 16.0))]
PAIRED = [('equal', starts(), 0), ('1 % slower', starts(0.01), 1), ('0.3 % slower', starts(0.003), 0), ('1 % faster', starts(-0.01), 0), ('two starts only', starts(files=2), 1),
          ('another text', starts(text='y'), 1), ('1 % slower and another text', starts(0.01, text='y'), 2), ('a round is missing', [x for x in starts() if x['round'] < 3], 1)]
for name, two, want in PAIRED:
    for value, better in ((rate, 1), (lambda x: x['seconds'], -1)):
        if len(answers.paired(starts(), two, value, better)[1]) != want:
            bad.append(f'paired, {name}: {answers.paired(starts(), two, value, better)}, not {want} faults')
# A further start of GCC, 1 % slow and with fewer rounds, widens the limit. Without it a loss of 0.6 % fails
early = [x for x in starts() if x['file'] == starts()[0]['file'] and x['round'] < 2]
slow = starts(0.006)
if [len(answers.paired(starts(), slow, rate, 1, also)[1]) for also in ((), [dict(x, seconds=x['seconds'] * 1.01) for x in early])] != [1, 0]:
    bad.append('paired does not count a further start for the spread')
if '-21.3 %' not in answers.paired(starts(), starts(fast=9), rate, 1)[0]:
    bad.append('paired does not name the prompt that lost its fast round')
r = prompts.requests('m')
if r != prompts.requests('m') or len({str(b) for _, _, b in r}) != 50 or len(set(l[6:] for l in prompts.log(3000, 1).splitlines())) < 2900:
    bad.append('the prompts repeat themselves or change')
# The score, with four answers on each side: all equal, one wrong, one of GCC's own that differs, and two to a prompt that GCC never had
other = dict(one[0], usage={'prompt_tokens': 1, 'completion_tokens': 1})
got = [tuple(answers.counts(*x).values()) for x in ((one, one), (one, [other, *one[1:]]), ([*one, other], one), (one[:1], one))]
if got != [(4, 4, 4, 4), (4, 3, 4, 4), (4, 4, 5, 4), (4, 2, 1, 1)]:
    bad.append(f'the counts for the score are wrong: {got}')
for b in bad:
    print('FAIL', b)
print(f'V7 and V8 comparison {"FAIL" if bad else "PASS"}: {2 * len(plants) + 15 + len(PACE) + 2 * len(PAIRED)} cases')
sys.exit(bool(bad))
