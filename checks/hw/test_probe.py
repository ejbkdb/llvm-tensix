#!/usr/bin/env python3
"""Every state of the probe, from made-up signals, and its reading of a server that starts, works and falls silent.

This shows the decisions, without the card. The states that can be caused safely are also seen for real: reports/hw/baseline.md
says which. A dead card is only tested here.
"""
import http.server, importlib.machinery, importlib.util, json, os, sys, threading

HERE = os.path.dirname(os.path.realpath(__file__))
_l = importlib.machinery.SourceFileLoader('probe', f'{HERE}/probe')
probe = importlib.util.module_from_spec(importlib.util.spec_from_loader('probe', _l))
_l.exec_module(probe)
M = probe.MODEL
base = {'beat': .02, 'holders': [], 'health': None, 'model_age': None, 'hang_lines': 0, 'was_ready': False, 'job': None}
idle = {'status': 'ok', 'active_users': 0, 'queued': 0, 'decode_waves': 7}
job = {'name': 'x', 'container': 'c', 'progress': '3', 'still_for': 1, 'limit': 10}
up = {'holders': [M], 'model_age': 9999, 'was_ready': True}
cases = [
    ('free', {}),
    ('model-loading', {'holders': [M], 'model_age': 10}),
    ('model-loading', {'model_age': 2}),                                       # started, does not hold the card yet
    ('model-idle', {**up, 'health': idle}),
    ('model-busy', {**up, 'health': {**idle, 'active_users': 1}}),
    ('model-busy', {**up, 'health': {**idle, 'queued': 1}}),
    ('model-stalled', {**up, 'health': {**idle, 'status': 'error', 'error': 'x'}}),  # seen on 2026-12-27: it counts no users
    ('model-stalled', {**up}),                                                 # was ready, silent now
    ('model-stalled', {**up, 'health': idle, 'hang_lines': 2}),
    ('model-stalled', {'holders': [M], 'model_age': 500}),                     # never became ready
    ('job-running', {'holders': ['ttllvm-HW-x'], 'job': job}),
    ('job-running', {'job': job}),                                             # still building
    ('job-stalled', {'holders': ['ttllvm-HW-x'], 'job': {**job, 'still_for': 11}}),
    ('card-dead', {'beat': None}),
    ('card-dead', {**up, 'health': idle, 'beat': None}),
    ('held', {'holders': ['inkling2-mini']}),
]
bad = [(want, probe.classify({**base, **s})) for want, s in cases if probe.classify({**base, **s})[0] != want]


class Server(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        silent.wait()
        self.send_response(503 if broken.is_set() else 200)
        self.end_headers()
        self.wfile.write(json.dumps({**idle, 'status': 'error' if broken.is_set() else 'ok'}).encode())

    def log_message(self, *x):
        pass


silent, broken = threading.Event(), threading.Event()
silent.set()
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Server)
srv.handle_error = lambda *x: None  # the silent request ends with a broken pipe
threading.Thread(target=srv.serve_forever, daemon=True).start()
probe.URL = f'http://127.0.0.1:{srv.server_port}/health'
if probe.health() != idle:
    bad.append('a server that answers is not read')
broken.set()
if (probe.health() or {}).get('status') != 'error':
    bad.append('the reason a broken server gives is not read')
broken.clear()
silent.clear()
if probe.health() is not None:
    bad.append('a silent server is taken for one that answers')
silent.set()
srv.shutdown()
if probe.health() is not None:
    bad.append('a closed port is taken for a server')
probe.BEAT = '/dev/null'
probe.BEAT_S = .1
if probe.beat_moves() is not None:
    bad.append('a heartbeat that does not move is taken for a live one')
for b in bad:
    print('FAIL', b)
print(f'probe: {len(cases)} cases and 5 signals, {"FAIL" if bad else "PASS"}')
sys.exit(bool(bad))
