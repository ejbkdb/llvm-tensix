# HW: Hardware tester

Read [`AGENTS.md`](../AGENTS.md) and the fixed decisions and traps in [`PLAN.md`](../PLAN.md) first.

**Needs:** the `base` tag  
**Owns:** `checks/hw/`, `checks/v6`, `checks/v7`, `checks/v8`, `reports/hw/`

## Goal

Test on the real card everything that passed on the simulator, while the other agents keep working. You run from the end of H0
until sign-off, and you are the only agent that touches the card. You also carry out G1, G2 and G3.

## Do

**First, GCC on both sides.** Test each check on the card as soon as it exists, starting with V3 and V4. This proves the card checks before any LLVM code exists.
1. V3's hand-written programs and V4 on the card. List every test that passes on the simulator and fails here, or the reverse.
2. Write V6, V7 and V8 as G1, G2 and G3 describe, then run them with GCC builds. Find out whether each repeats itself exactly, and under which settings. Record speeds.
3. Small programs for what the simulator cannot show: `SFPLOADMACRO`, other instructions it lacks, and every row of S1's hazard
   table with and without the wait. A row whose missing wait changes nothing on the card is reported, not removed. Also try the register stack in `Dst` (FND-017).

**Then, after every merge.** The integrator puts each merged commit in the queue. For each one, oldest first:
4. Check out that exact commit in your own worktree and build it in your container.
5. Run on the card: the package's own check where it has a card mode, V3 with new seeds, and a sample of V4 that covers the
   changed area. Compare the card with GCC on the card, and with the simulator.
6. Pass: tell the integrator, who adds tag `hw/<ID>`. Fail: shrink it to a small program, confirm that GCC passes it on the card,
   and report it. The integrator reopens the package. Do not fix compiler code.

**At the end of a phase,** run the full card suite: all of V4 and 10,000 V3 programs.

## Knowing the state of the card

Use no fixed waits. Write `checks/hw/probe` first. It reads live signals, changes nothing, and prints one state:

| State | How it is recognised | What you do |
|---|---|---|
| **Free** | No process listed in `/proc/driver/tenstorrent/0/pids` | Start your jobs |
| **Model loading** | The server process holds the card, and `http://127.0.0.1:8001/health` does not answer yet. A load takes about 32 seconds | Poll every second |
| **Model idle** | `/health` gives `active_users` 0 and `queued` 0 | Stop the model and start your jobs at once |
| **Model busy** | `active_users` or `queued` above 0, and `/health` keeps answering | Check again every few seconds |
| **Model stalled** | `/health` stops answering after it had been ready, or the server log has a `[hang]` line | Tell the integrator with the evidence. It is not your job to stop or reset it |
| **Your job running** | Its progress counter moves | Let it run, however long it takes |
| **Your job stalled** | Its progress counter stops for 10 times the longest gap seen with GCC | Stop it now, collect evidence, reset |
| **Card dead** | `tt_heartbeat` under `/sys/class/tenstorrent/` stops. Normally it rises about 10 per second | Reset with `tt-smi -r`. If it stays dead, stop and tell the integrator |

- `decode_waves` in `/health` counts reply steps. It stands still while a long prompt is being read, so it proves progress but never
  proves a stall.
- Every job reports progress: V3 the program number, V4 the finished test, `recursive_tbd` the frame, the models the token count. Read
  it from the card's memory or the job's output.
- Before resetting a stalled job, record where each of the five processors is stuck, using `tt-exalens` if it can. That usually shows
  the faulty wait.
- Test the probe by making each state happen once with a GCC program, a planted endless loop included.

## Sharing the card

- The user's Qwen server normally holds the card. They agreed it may be stopped. When the probe says idle and you have jobs ready, run
  `~/Pictures/pies/fast-model stop`. When your queue is empty, run `~/Pictures/pies/fast-model start` straight away and wait for the probe
  to say idle.
- Do all building first, so the card is held only for running.
- Order jobs short to long, and after each one check for the file `work/hw/release`. If it exists, start the model again at once and
  leave the card alone until the file is gone. The user creates it when they want the model back.
- Give your containers the label `org.tenstorrent.tt-model=ttllvm-hw`. The user's launchers look for that label and then refuse to start
  a model on top of your job.
- The user gave the card to this project for development on 2026-12-27. Long suites, model gates, stopping the fast Qwen and `tt-smi -r` need no further
  word. Never write the flash or change firmware, clocks, the power limit or the user's models. Keep the card while work is queued, and start
  the model again when the queue is empty. If somebody is using the model, let the request finish first.
- Take the card lock used by `bayes_vel/tt_run_locked.sh`.
- A stalled job is a test failure. After a reset, confirm the card with a known GCC program before going on.
- Never write the card's flash or change its firmware, clocks or power limit.

## Finished when

- The probe reports every state correctly, shown by a test for each.
- GCC baselines for V3, V4, V6, V7 and V8 on the card are recorded in `reports/hw/baseline.md`.
- Every merged package from K1 on has an `hw/<ID>` tag, or a stated reason why it has nothing to run on a card.
- G1, G2 and G3 are finished.

## Watch out

- Use an empty kernel cache for each commit, and check the compiler name in every binary.
- A test that fails for GCC too is not an LLVM failure. Always run GCC in the same session.
- A program can leave settings behind that break the next one. Rerun a failure alone, right after a reset, before reporting it.
