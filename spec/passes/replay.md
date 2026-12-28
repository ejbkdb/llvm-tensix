# rvtt_replay: record repeated instructions and play them again

| Topic | Fact |
|---|---|
| Place | RTL pass 6. The last on Blackhole, after the second scheduler |
| Does nothing when | `-mno-tt-tensix-optimize-replay`, or nothing repeats |
| With the pass off | Same results, more code. With PAS-replay_7 the program is even right only without it |
| GCC file | `rtl-rvtt-replay.cc` |

The Tensix core has a buffer of 32 instructions. `TTREPLAY start, len, 1, 1` records the next len instructions and runs them. `TTREPLAY start, len, 0, 0` runs them again.

Conventions, order and switches: [`overview.md`](overview.md).

## PAS-replay What can be recorded

A run of Tensix instructions in one basic block, at least 4 long, that occurs at least twice without overlap.

| Two instructions are the same | if everything in them is, registers included |
|---|---|
| One that is built at run time | Its word must also come from the same assignment of the scalar register |
| Search | for equal text: it does not rename registers |

```cpp PAS-replay -O3
for (int i = 0; i < 3; i++) { vFloat a = dst_reg[0]; a = a * a + 0.5f; dst_reg[0] = a; dst_reg++; }
```
```asm
TTREPLAY 0, 5, 1, 1
SFPLOAD L0, 0, 0, 7
SFPLOADI L1, 16128, 0
SFPMAD L0, L0, L0, L1, 0
SFPSTORE L0, 0, 0, 7
TTINCRWC 0, 2, 0, 0
TTREPLAY 0, 5, 0, 0
TTREPLAY 0, 5, 0, 0
```

The same with the pass off:

```cpp PAS-replay/off -mno-tt-tensix-optimize-replay -O3
for (int i = 0; i < 3; i++) { vFloat a = dst_reg[0]; a = a * a + 0.5f; dst_reg[0] = a; dst_reg++; }
```
```asm
SFPLOAD L0, 0, 0, 7
SFPLOADI L1, 16128, 0
SFPMAD L0, L0, L0, L1, 0
SFPSTORE L0, 0, 0, 7
TTINCRWC 0, 2, 0, 0
SFPLOAD L0, 0, 0, 7
SFPLOADI L1, 16128, 0
SFPMAD L0, L0, L0, L1, 0
SFPSTORE L0, 0, 0, 7
TTINCRWC 0, 2, 0, 0
SFPLOAD L0, 0, 0, 7
SFPLOADI L1, 16128, 0
SFPMAD L0, L0, L0, L1, 0
SFPSTORE L0, 0, 0, 7
TTINCRWC 0, 2, 0, 0
```

*Source:* GCC file `rtl-rvtt-replay.cc`; the example. *Confidence:* measured.

## PAS-replay_2 What ends a run

Any instruction of the scalar core, a `ttinsn`, an `asm`, a branch, or a replay written by the user. `SFPNOP` is part of a run.

```cpp PAS-replay_2 -O3
for (int i = 0; i < 3; i++) { vInt a = dst_reg[0]; a = a ^ 5; __builtin_rvtt_ttinsn(ckernel::instrn_buffer, 0x02000000, 0, 0, 0); dst_reg[0] = a + 3; dst_reg++; }
```
```asm
SFPLOAD L0, 0, 4, 7
SFPLOADI L1, 5, 2
SFPXOR L0, L1
.ttinsn 33554432
TTREPLAY 0, 6, 1, 1
SFPIADD L0, L0, 3, 5
SFPSTORE L0, 0, 4, 7
TTINCRWC 0, 2, 0, 0
SFPLOAD L0, 0, 4, 7
SFPLOADI L1, 5, 2
SFPXOR L0, L1
.ttinsn 33554432
TTREPLAY 0, 6, 0, 0
.ttinsn 33554432
SFPIADD L0, L0, 3, 5
SFPSTORE L0, 0, 4, 7
TTINCRWC 0, 2, 0, 0
```

*Source:* GCC file `rtl-rvtt-replay.cc`; the example. *Confidence:* measured.

## PAS-replay_3 Which run is taken

| Topic | Rule |
|---|---|
| Saving | of a run of length n that occurs k times: (k-1)(n-1) - 1. A run with saving 0 is never taken |
| Winner | the run with the largest saving, the longer one if equal |
| Runs that overlap it | lose those occurrences |
| Repeated | until none is left or the buffer is full |

```cpp PAS-replay_3
vInt a = dst_reg[0], b = dst_reg[1];
dst_reg[2] = a; dst_reg[3] = b; dst_reg[4] = a; dst_reg[5] = b;
dst_reg[6] = a;
dst_reg[2] = a; dst_reg[3] = b; dst_reg[4] = a; dst_reg[5] = b;
```
```asm
SFPLOAD L0, 0, 4, 7
SFPLOAD L1, 2, 4, 7
TTREPLAY 0, 4, 1, 1
SFPSTORE L0, 4, 4, 7
SFPSTORE L1, 6, 4, 7
SFPSTORE L0, 8, 4, 7
SFPSTORE L1, 10, 4, 7
SFPSTORE L0, 12, 4, 7
TTREPLAY 0, 4, 0, 0
```
```cpp PAS-replay_3/two -O3
vInt a = dst_reg[0], b = dst_reg[1];
for (int i = 0; i < 4; i++) { dst_reg[2] = a; dst_reg[3] = b; dst_reg[4] = a; dst_reg[5] = b; }
for (int i = 0; i < 2; i++) { dst_reg[6] = a; dst_reg[7] = b; dst_reg[8] = a; dst_reg[9] = b; dst_reg[10] = a; dst_reg[11] = b; }
```
```asm
SFPLOAD L1, 0, 4, 7
SFPLOAD L0, 2, 4, 7
TTREPLAY 0, 4, 1, 1
SFPSTORE L1, 4, 4, 7
SFPSTORE L0, 6, 4, 7
SFPSTORE L1, 8, 4, 7
SFPSTORE L0, 10, 4, 7
TTREPLAY 0, 4, 0, 0
TTREPLAY 0, 4, 0, 0
TTREPLAY 0, 4, 0, 0
TTREPLAY 4, 6, 1, 1
SFPSTORE L1, 12, 4, 7
SFPSTORE L0, 14, 4, 7
SFPSTORE L1, 16, 4, 7
SFPSTORE L0, 18, 4, 7
SFPSTORE L1, 20, 4, 7
SFPSTORE L0, 22, 4, 7
TTREPLAY 4, 6, 0, 0
```

*Source:* GCC file `rtl-rvtt-replay.cc`; the example. *Confidence:* measured.

## PAS-replay_4 Which slots

The smallest free range that is long enough. Every basic block starts with all free ranges again. `-mtt-tensix-replay-buffer-size=n` limits GCC to slots 0 to n-1.

```cpp PAS-replay_4 -O3 -mtt-tensix-replay-buffer-size=5
vInt a = dst_reg[0], b = dst_reg[1];
for (int i = 0; i < 4; i++) { dst_reg[2] = a; dst_reg[3] = b; dst_reg[4] = a; dst_reg[5] = b; dst_reg[6] = a; dst_reg[7] = b; }
```
```asm
SFPLOAD L1, 0, 4, 7
SFPLOAD L0, 2, 4, 7
TTREPLAY 0, 5, 1, 1
SFPSTORE L1, 4, 4, 7
SFPSTORE L0, 6, 4, 7
SFPSTORE L1, 8, 4, 7
SFPSTORE L0, 10, 4, 7
SFPSTORE L1, 12, 4, 7
SFPSTORE L0, 14, 4, 7
TTREPLAY 0, 5, 0, 0
SFPSTORE L0, 14, 4, 7
TTREPLAY 0, 5, 0, 0
SFPSTORE L0, 14, 4, 7
TTREPLAY 0, 5, 0, 0
SFPSTORE L0, 14, 4, 7
```

*Source:* GCC file `rtl-rvtt-replay.cc`; the example. *Confidence:* measured.

## PAS-replay_5 Slots of the program

| The program's own replay | What the pass does |
|---|---|
| Slots that a `ttreplay` builtin (SFPI `lltt::record`, `lltt::replay`) records or plays *anywhere in the same function* | They are not used |
| With a run-time length | All slots from its start on are left alone |
| The user's recording reaches over the end of a block | The pass does nothing in the whole function |

The pass does not see other functions, nor a replay written with `ttinsn` or `asm` (`TTI_REPLAY`). A program that records in one function and plays in another can lose its recording to GCC in between.

```cpp PAS-replay_5 -O3 -include lltt.h
vInt a = dst_reg[0], b = dst_reg[1];
lltt::record(0, 2);
dst_reg[9] = a; dst_reg[8] = b;
for (int i = 0; i < 3; i++) { dst_reg[2] = a; dst_reg[3] = b; dst_reg[4] = a; dst_reg[5] = b; }
lltt::replay(0, 2);
```
```asm
SFPLOAD L1, 0, 4, 7
SFPLOAD L0, 2, 4, 7
TTREPLAY 0, 2, 0, 1
SFPSTORE L1, 18, 4, 7
SFPSTORE L0, 16, 4, 7
TTREPLAY 2, 4, 1, 1
SFPSTORE L1, 4, 4, 7
SFPSTORE L0, 6, 4, 7
SFPSTORE L1, 8, 4, 7
SFPSTORE L0, 10, 4, 7
TTREPLAY 2, 4, 0, 0
TTREPLAY 2, 4, 0, 0
TTREPLAY 0, 2, 0, 0
```
```cpp PAS-replay_5/unseen -O3
vInt a = dst_reg[0], b = dst_reg[1];
asm volatile (".ttinsn %0" :: "i"(0x04000000u | 4 << 4 | 1));
dst_reg[9] = a; dst_reg[8] = b; dst_reg[7] = a; dst_reg[6] = b;
for (int i = 0; i < 3; i++) { dst_reg[2] = a; dst_reg[3] = b; dst_reg[4] = a; dst_reg[5] = b; }
asm volatile (".ttinsn %0" :: "i"(0x04000000u | 4 << 4));
```
```asm
SFPLOAD L1, 0, 4, 7
SFPLOAD L0, 2, 4, 7
.ttinsn 67108929
SFPSTORE L1, 18, 4, 7
SFPSTORE L0, 16, 4, 7
SFPSTORE L1, 14, 4, 7
SFPSTORE L0, 12, 4, 7
TTREPLAY 0, 4, 1, 1
SFPSTORE L1, 4, 4, 7
SFPSTORE L0, 6, 4, 7
SFPSTORE L1, 8, 4, 7
SFPSTORE L0, 10, 4, 7
TTREPLAY 0, 4, 0, 0
TTREPLAY 0, 4, 0, 0
.ttinsn 67108928
```

*Source:* GCC file `rtl-rvtt-replay.cc`; the example. *Confidence:* measured.

## PAS-replay_6 Run-time instructions in a run

They can be recorded, because the scalar core writes them into the same stream. Their scalar calculation must stand outside the run, since any scalar instruction ends it. The write itself does not.

```cpp PAS-replay_6 -O3
void f(int x) {
  for (int i = 0; i < 3; i++) { vInt a = dst_reg[0]; a = a << x; a = a ^ 1; dst_reg[0] = a; dst_reg++; }
}
```
```asm
SFPLOAD L0, 0, 4, 7
slli a5,a0,12
li a4,16773120
and a5,a5,a4
li a4, 2046820359 # 1:7a000007
add a5,a5,a4
lui a4,%hi(__instrn_buffer)
addi a4,a4,%lo(__instrn_buffer)
TTREPLAY 0, 5, 1, 1
sw a5, 0(a4) # 1:SFPSHFT L0, L0, -, 7
SFPLOADI L1, 1, 2
SFPXOR L0, L1
SFPSTORE L0, 0, 4, 7
TTINCRWC 0, 2, 0, 0
SFPLOAD L0, 0, 4, 7
TTREPLAY 0, 5, 0, 0
SFPLOAD L0, 0, 4, 7
TTREPLAY 0, 5, 0, 0
```

*Source:* GCC file `rtl-rvtt-replay.cc`; the example. *Confidence:* measured.

## PAS-replay_7 GCC bug: slots of the program are overwritten

If a function uses two ranges of slots and the one that comes *later* in the code is *lower*, with free slots below the first, the later one is not excluded. GCC then records over it.

`checks/S2/sim/bugs/replay_slots.cc` shows it on the simulator: 128 lanes are wrong, and right with `-mno-tt-tensix-optimize-replay`. **LLVM should not copy this.**

```cpp PAS-replay_7 -O3 -include lltt.h
vInt a = dst_reg[0], b = dst_reg[1];
lltt::record(8, 4);
dst_reg[8] = a; dst_reg[9] = a; dst_reg[10] = a; dst_reg[11] = a;
lltt::record(0, 4);
dst_reg[12] = b; dst_reg[13] = b; dst_reg[14] = b; dst_reg[15] = b;
for (int i = 0; i < 3; i++) { dst_reg[2] = a; dst_reg[3] = b; dst_reg[4] = a; dst_reg[5] = b; }
lltt::replay(0, 4);
```
```asm
SFPLOAD L1, 0, 4, 7
SFPLOAD L0, 2, 4, 7
TTREPLAY 8, 4, 0, 1
SFPSTORE L1, 16, 4, 7
SFPSTORE L1, 18, 4, 7
SFPSTORE L1, 20, 4, 7
SFPSTORE L1, 22, 4, 7
TTREPLAY 0, 4, 0, 1
SFPSTORE L0, 24, 4, 7
SFPSTORE L0, 26, 4, 7
SFPSTORE L0, 28, 4, 7
SFPSTORE L0, 30, 4, 7
TTREPLAY 0, 4, 1, 1
SFPSTORE L1, 4, 4, 7
SFPSTORE L0, 6, 4, 7
SFPSTORE L1, 8, 4, 7
SFPSTORE L0, 10, 4, 7
TTREPLAY 0, 4, 0, 0
TTREPLAY 0, 4, 0, 0
TTREPLAY 0, 4, 0, 0
```

*Source:* GCC file `rtl-rvtt-replay.cc`; the example. *Confidence:* measured, also on the simulator.

## PAS-replay_8 What a recording of the program may contain, and who counts it

This is a rule for LLVM, not a description of GCC. A program can record by itself, with `lltt::record`, `load_replay_buf`, `TTI_REPLAY` or a `REPLAY` that it pushes. The length is a number in the source, so whoever writes that number counts the instructions.

| # | In the recording | LLVM |
|---|---|---|
| 1 | Only instructions that the source names word by word, that is `TTI_` and `TT_` macros, waits included | **Right with every compiler.** The compiler neither adds nor removes any, also in a function that is called while the recording is open |
| 2 | **An instruction that the compiler chose** (`sfpi`, a vector builtin) | warns once for each recording that holds one |
| 2a | The same, in a recording that begins with a `REPLAY` word (`TTI_REPLAY`, `TT_REPLAY`, assembly) and is certain not to be over | **An error.** The program counts the words behind it, and the instruction takes the place of one: a copy of a register, for example |
| 3 | **A wait that LLVM would have to add there** | An error, inlined (ADR-015, point 3) or in a function that the recording reaches through calls. A warning, if the paths differ in length and the recording may be over by then |
| 4 | **It goes on in a function which is not in the file**, or is called through a pointer | a warning |
| 5 | **LLVM's own replay pass** | keeps out of such a recording and out of its slots |

Why point 2 is a warning:

| Topic | Fact |
|---|---|
| Such an instruction has no fixed number | A copied value, a constant of 32 bits, a condition or two operations joined into one change it, and it differs between GCC, LLVM and their versions |
| One that has no other effect, such as a loaded constant | can also end up in front of the `REPLAY` |
| It is no error for a recording by the `ttreplay` builtin (`lltt::record`) | because the source does not say where its author thinks that the recording ends, and the number can be right |

Example: none. The examples of this folder show GCC's output, and this rule is LLVM's alone. Its tests are `hazards/recorded-chosen.ll`, `hazards/recorded-calls.ll` and, for 2a, `hazards/recorded-raw.mir`.

The warnings of points 2 and 4 count what is certain to be recorded:

| Length | What is certain |
|---|---|
| constant | all it reaches |
| not constant | what every path records with the smallest length that the word can have |
| not known | one instruction |

The error and the warning about waits do not have this limit, since there silence would mean wrong code. So two cases get no warning:

- **A length made at run time,** unless the first instruction is the compiler's.
- **Two possible lengths,** for a chosen instruction behind the shorter one: with 12 or 18, one at place 15.

| Example of the first | |
|---|---|
| Function | `_llk_math_reduce_init_` (`llk_math_reduce.h:193`) in `layernorm_sharded_two_stage` of tt-metal's tests |
| What it does | It records `num_faces_c_dim * 2 * fidelity` instructions, in a loop over `num_faces_c_dim` |
| What LLVM saw | It does not compare the two, and with "up to 64" the vector code of the caller behind the loop seemed to be recorded. The program is right |

LLVM counts what it emits, at the end of the module, and compares no number with the length: that would need to know where the author's own count ends.

GCC is no reference here (FND-063): it adds its waits to such a recording without a message, adds them again next to those that the source names, and does not recognise a recording that is written as `TTI_REPLAY`.

*Source:* FND-063 and its programs; ADR-015. *Confidence:* measured.
