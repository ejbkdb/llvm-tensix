# Does GCC's fault MSK-048 reach tt-metal's exponential function?

No. `_sfpu_exp_` in `ckernel_sfpu_exp.h` is the only place found in tt-metal's Blackhole kernels with a `v_and` in a loop. These programs compare
it with a form that uses nested conditions, over 1,024 inputs, on the simulator:

    ./dev.sh H0 checks/v3/run.py docs/repro/gcc-faults/exp-loop/real    --opt=-O2 --expect docs/repro/gcc-faults/exp-loop/real/expect.py
    ./dev.sh H0 checks/v3/run.py docs/repro/gcc-faults/exp-loop/control --opt=-O2 --expect docs/repro/gcc-faults/exp-loop/control/expect.py

- `real` must pass. It does with `-O2`, `-O3` and `-Os`.
- `control` must **fail**, with 161 wrong lanes. It has the same inputs, but the loop stays a loop and its step copies another variable. This
  shows that the comparison can see the fault. With `-fdisable-tree-rvtt_live` in `--test-args` and `--ref-args` it passes.

Limit: other code around the function could be compiled differently. The function was tried in one program only.
