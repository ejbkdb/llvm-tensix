"""Runs many jobs in processes, a few at a time, and ends as a failure if they stand still.

  for i, result in each(function, jobs, workers): ...        i is the place of the job in the list; the order is the one in which they finish

Python 3.10's ProcessPoolExecutor can lock up for ever if it is given thousands of jobs at once: the main process then blocks on a full pipe while
it holds the lock that the reader of the pipe needs. No processor time is used and no message comes, so it looks like a long run. Here only a
few jobs wait at a time, and a watchdog looks at the clock: if nothing finishes for `stuck` seconds, it says what was running and ends the
program with exit code 1.
What it relies on: that one job takes less than `stuck` seconds.
"""
import concurrent.futures, itertools, os, sys, threading, time

STUCK = 900


class Watchdog:
    """Ends the program if finished() is not called for `stuck` seconds. Works for anything that has a name for what it is doing."""

    def __init__(self, stuck=STUCK, processes=lambda: ()):
        self.stuck, self.processes, self.running, self.last, self.over = stuck, processes, {}, time.monotonic(), threading.Event()

    def __enter__(self):
        threading.Thread(target=self._watch, daemon=True).start()
        return self

    def __exit__(self, *_):
        self.over.set()

    def started(self, key, name):
        self.running[key] = name

    def finished(self, key):
        self.running.pop(key, None)
        self.last = time.monotonic()

    def _watch(self):
        while not self.over.wait(min(5, self.stuck / 4)):
            if time.monotonic() - self.last > self.stuck:
                names = [str(n) for n in list(self.running.values())]
                print(f'STUCK: nothing finished in {self.stuck:g} seconds. Waited for {len(names)}: ' + ', '.join(names[:8]) + (' ...' if names[8:] else ''))
                sys.stdout.flush()
                for p in list(self.processes()):
                    p.kill()
                os._exit(1)


def each(function, jobs, workers, stuck=STUCK, name=lambda job: job):
    left, running = iter(enumerate(jobs)), {}
    with concurrent.futures.ProcessPoolExecutor(workers) as ex, Watchdog(stuck, lambda: (ex._processes or {}).values()) as dog:
        while True:
            for i, job in itertools.islice(left, 4 * workers - len(running)):
                dog.started(i, name(job))
                running[ex.submit(function, job)] = i
            if not running:
                return
            for f in concurrent.futures.wait(running, return_when=concurrent.futures.FIRST_COMPLETED)[0]:
                i = running.pop(f)
                dog.finished(i)
                yield i, f.result()
