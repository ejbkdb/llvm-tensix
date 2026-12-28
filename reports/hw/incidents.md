# Incidents with the user's model

The user's fast Qwen server shares the card with our tests. These are the times when it was away longer than a test needed, or gave wrong answers, and what was changed.
Times are UTC, 28 December 2026. The lines are in `work/hw/jobs.jsonl`, `work/hw/guard.log` and the session logs `s37.log` and `s41.log`.

## 01:31:51 to 01:31:55: the server ran on a damaged core and answered with garbage

| Time | What happened |
|---|---|
| 01:31:28 | A test of HAZ-066 left the core damaged: the banks of `SrcA` were out of step, which lasts until a reset |
| 01:31:37 | The health check at the end of the session failed. The session's script did not look at the result and ended |
| 01:31:51 | The runner started the model on that card |
| 01:31:55 | The runner's test question got garbage as an answer. The probe showed no active user, so the runner stopped the server and reset the card |
| 01:34:31 | The model was back and answered correctly |

For about 4 seconds a server that gives wrong answers was open. The probe showed no active user at 01:31:55. That is one look and no proof that nobody asked in between.
Cause: whether a failed health check has consequences was left to each script.

## 01:49:08 to 01:53:16: the server was away for about 4 minutes, about 2 of them without need

| Time | What happened |
|---|---|
| 01:49:08 | The model was stopped for a test |
| 01:50:18 | The test had to end early, so its session was stopped. The guard is there for that: it resets the card and starts the model |
| 01:51:06 | The guard had reset the card and died with `KeyError: getpwuid()`. The evidence library asks for the user's name, and the guard's container knows none |
| 01:51:09 to 01:52:37 | The script of the stopped session went on and reset the card twice more |
| 01:53:03 | HW saw that the model was missing and started it by hand. It answered correctly at 01:53:16 |

Cause: the guard used a library that it did not need, and nothing had tested it since that call was added. Without somebody looking, the model would have stayed away.

## What was changed

In `checks/hw/card`, so that no script has to think of it:

1. The guard uses nothing of the evidence library. No exception ends it: a step that breaks is said and gone past, and the last means is to start the model as the user would.
2. A health check runs before each start of the model and after each reset. If it fails, the file `work/hw/damaged` stops everything, jobs and the model, until a reset and a passed check.
3. When the model is back it is asked 17 + 25. If the answer is wrong: stop, reset, start again. If it is wrong a second time the server is stopped and stays away, with a message in the log.
4. `card reset` refuses when its session is dead, so that it cannot hold up the guard.

One case is a decision between the rules: if the health check cannot be made at all, because its program does not run, the card is reset and the model's answer decides.

## Proof

`checks/hw/test_guard.py` plants 17 faults against a stand-in for the card, Docker and the model, and compares every step: 18 of 18 cases pass. On the real card:

| Fault | Where | What happened |
|---|---|---|
| `evidence.py` throws at its first line, and the session is killed | 01:59:11 to 02:02:00, `guard.log` | The guard reset the card twice, said that the health check cannot be made, started the model and got the right answer |
| HAZ-066 without its wait really damages the core, and the session's script ends without a word | 02:02:26 to 02:03:33, `s44.log` | The check before the model's start failed. Reset, passed check, and only then the model |
| The first right answer is taken for a wrong one | from 02:03:46, `s44.log` | The server was stopped, the card reset and checked, the server started again, and its answer accepted |

The planted versions were in a separate worktree and are gone.
