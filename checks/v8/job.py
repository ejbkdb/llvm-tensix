#!/usr/bin/env python3
"""One server run of V7 or V8, inside the model's container: start the server, ask the fixed prompts of prompts.py, write every answer to a file.

  job.py --config <server.json> --out <file.jsonl> [--rounds 1] [--only name,...] [--speed 1,16]      started by checks/v7/run.py and checks/v8/run.py
  --speed   and <file.jsonl>.host gets the load, the threads and the times that the kernel stopped them, for each round. Instead of the 50 prompts: the prose prompts, streamed, from this many users at once. Gives the time to the first token and the rate

server.json holds the command, the environment, the port, the model name, and how long the server may take to stop. A question that is not counted goes
first. The server is asked to stop and gets its time for it: killing it would leave the card needing a reset.
"""
import argparse, hashlib, json, os, signal, subprocess, sys, threading, time, urllib.error, urllib.request
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import prompts
ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument('--config', required=True)
ap.add_argument('--out', required=True)
ap.add_argument('--rounds', type=int, default=1)
ap.add_argument('--only')
ap.add_argument('--speed')
a = ap.parse_args()
C = json.load(open(a.config))
MODEL, steps, lock = C['model'], [0], threading.Lock()


def progress(what):
    with lock:
        steps[0] += 1
        with open(os.environ['PROGRESS'], 'w') as f:
            f.write(f'{steps[0]} {what}\n')
        print(time.strftime('%H:%M:%SZ', time.gmtime()), what, flush=True)


def host():
    """What of this machine can change a speed: its load, the threads in this container, and how often the kernel stopped them because the container had used up its share."""
    stat = dict(l.split() for l in open('/sys/fs/cgroup/cpu.stat'))
    threads = 0
    for p in filter(str.isdigit, os.listdir('/proc')):
        try:
            threads += len(os.listdir(f'/proc/{p}/task'))
        except OSError:
            pass        # it has ended
    return {'time': time.time(), 'load': float(open('/proc/loadavg').read().split()[0]), 'threads': threads,
            **{k: int(stat.get(k, 0)) for k in ('usage_usec', 'nr_periods', 'nr_throttled', 'throttled_usec')}}


def ask(path, body=None):
    r = urllib.request.Request(f'http://127.0.0.1:{C["port"]}{path}', json.dumps(body).encode() if body else None, {'content-type': 'application/json'})
    return urllib.request.urlopen(r, timeout=1200)


def answer(n, name, path, body):
    t = time.time()
    r = json.load(ask(path, body))
    seconds, c = time.time() - t, r['choices'][0]
    m = c.get('message') or {'content': c['text']}
    got = {'content': m.get('content'), 'reasoning': m.get('reasoning') or m.get('reasoning_content'), 'tool_calls': m.get('tool_calls')}
    for x in got['tool_calls'] or []:
        x.pop('id', None)       # a new random name in every run
    u = {k: r['usage'][k] for k in ('prompt_tokens', 'completion_tokens')}
    progress(f'round {n} {name}: {u["prompt_tokens"]} + {u["completion_tokens"]} tokens in {seconds:.1f} s')
    return {'round': n, 'name': name, 'answer': got, 'logprobs': c.get('logprobs'), 'finish': c.get('finish_reason'), 'usage': u, 'seconds': round(seconds, 3)}


def streamed(n, users, name, path, body):
    t, first, tokens, said, parts = time.time(), None, 0, ['', '', ''], []      # parts: when each piece of the answer came. A server that guesses ahead sends several tokens in one
    for line in ask(path, {**body, 'stream': True, 'stream_options': {'include_usage': True}}):
        if line.startswith(b'data: {'):
            d = json.loads(line[6:])
            new = [d['choices'][0].get('delta', {}).get(k) for k in ('content', 'reasoning', 'reasoning_content')] if d.get('choices') else []
            if any(new):
                first = first or time.time()
                said = [x + (y or '') for x, y in zip(said, new)]
                parts.append(round(time.time() - t, 4))
            tokens = (d.get('usage') or {}).get('completion_tokens') or tokens
    end = time.time()
    progress(f'round {n}, {users} users, {name}: first token after {first - t:.2f} s, {tokens} tokens')
    return {'round': n, 'users': users, 'name': name, 'first': round(first - t, 4), 'rate': round((tokens - 1) / (end - first), 3), 'tokens': tokens, 'start': t, 'end': end, 'answer': hashlib.sha256('\0'.join(said).encode()).hexdigest()[:16], 'parts': parts}


server = subprocess.Popen(C['command'], env={**os.environ, **C['env']})
ok = False
try:
    t0 = time.time()
    while True:
        try:
            ask('/health').read()
            break
        except (urllib.error.URLError, ConnectionError, TimeoutError):
            if server.poll() is not None:
                sys.exit(f'FAIL: the server ended with {server.returncode}')
            time.sleep(.5)
    progress(f'ready after {time.time() - t0:.0f} s')
    ask('/v1/chat/completions', {'model': MODEL, 'max_tokens': 64, 'temperature': 0, 'messages': [{'role': 'user', 'content': 'Say hello.'}]}).read()
    todo = [r for r in prompts.requests(MODEL) if not a.only or r[0] in a.only.split(',')]
    with open(a.out, 'w') as out:
        for n in range(a.rounds):
            if a.speed:
                prose = [r for r in todo if r[0].startswith('prose')]
                for users in map(int, a.speed.split(',')):
                    jobs, before = (prose * users)[:max(len(prose), 2 * users)], host()
                    with ThreadPoolExecutor(users) as pool:
                        rows = list(pool.map(lambda r: streamed(n, users, *r), jobs))
                    out.writelines(json.dumps(x) + '\n' for x in rows)
                    out.flush()
                    after = host()
                    seconds, d = after['time'] - before['time'], {k: after[k] - before[k] for k in ('usage_usec', 'nr_periods', 'nr_throttled', 'throttled_usec')}
                    with open(f'{a.out}.host', 'a') as f:
                        f.write(json.dumps({'round': n, 'users': users, 'seconds': round(seconds, 1), 'load': [before['load'], after['load']], 'threads': after['threads'],
                                            'processors': sorted(os.sched_getaffinity(0)), **d}) + '\n')
                    print(f'host, round {n}, {users} users: {seconds:.0f} s, load {before["load"]:.0f} to {after["load"]:.0f}, {d["usage_usec"] / 1e6 / seconds:.1f} processors used, {after["threads"]} threads, '
                          f'stopped in {d["nr_throttled"]} of {d["nr_periods"]} periods for {d["throttled_usec"] / 1e6:.0f} s of all threads together', flush=True)
            else:
                for r in todo:      # one at a time: answers must not depend on who else is asking
                    out.write(json.dumps(answer(n, *r)) + '\n')
                    out.flush()
    ok = True
finally:
    server.send_signal(signal.SIGTERM if C.get('term') else signal.SIGINT)
    try:
        server.wait(C['stop'])
        print(f'the server ended with {server.returncode}')
    except subprocess.TimeoutExpired:
        server.kill()
        ok = False
        print(f'FAIL: the server did not stop in {C["stop"]} s and was killed. Reset the card')
    print('server job ' + ('done' if ok else 'FAILED'))
sys.exit(not ok)
