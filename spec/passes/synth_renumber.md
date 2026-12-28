# rvtt_synth_renumber: own opcode for each instruction built at run time

| Topic | Fact |
|---|---|
| Place | Tree pass 10 |
| Does nothing when | each id is used by one addition |
| With the pass off | Same results. One opcode constant is shared, so an `xor` is needed when registers differ |
| GCC file | `gimple-rvtt-synth.cc` |

Unrolling copies `synth_opcode` with its id. All copies with one id share one opcode constant, and those whose instruction differs need an extra `xor` (PAS-synth_opcode). With ids of their own each can have its exact opcode.

Conventions, order and switches: [`overview.md`](overview.md).

## PAS-synth_renumber New ids

Follow each `synth_opcode` through additions to the builtins that use the sum.

| Case | What happens |
|---|---|
| An id has several `synth_opcode`s, or several additions | For each addition that a builtin uses: make a new `synth_opcode` with a new id, add the run-time value to it, and give both to those builtins |
| Constants added on the way (loop counters that were unrolled) | are folded into the `synth_opcode` |
| A chain that goes into a join, or adds two run-time values | stays as it is |

```cpp PAS-synth_renumber -O3
void f(int x) {
  for (int i = 0; i < 2; i++) {
    vInt a = dst_reg[i];
    a = a << (x + i);
    dst_reg[4 + i] = a;
  }
}
```
```asm
SFPLOAD L0, 0, 4, 7
slli a5,a0,12
li a2,16773120
and a5,a5,a2
li a3, 2046820359 # 3:7a000007
lui a4,%hi(__instrn_buffer)
add a5,a5,a3
addi a4,a4,%lo(__instrn_buffer)
sw a5, 0(a4) # 3:SFPSHFT L0, L0, -, 7
SFPSTORE L0, 8, 4, 7
SFPLOAD L0, 2, 4, 7
addi a0,a0,1
slli a0,a0,12
and a0,a0,a2
li a5, 2046820359 # 4:7a000007
add a0,a0,a5
sw a0, 0(a4) # 4:SFPSHFT L0, L0, -, 7
SFPSTORE L0, 10, 4, 7
```

The same with the pass off:

```cpp PAS-synth_renumber/off -fdisable-tree-rvtt_synth_renumber -O3
void f(int x) {
  for (int i = 0; i < 2; i++) {
    vInt a = dst_reg[i];
    a = a << (x + i);
    dst_reg[4 + i] = a;
  }
}
```
```asm
SFPLOAD L0, 0, 4, 7
slli a5,a0,12
li a2,16773120
and a5,a5,a2
li a3, 2046820359 # 2:7a000007
lui a4,%hi(__instrn_buffer)
add a5,a5,a3
addi a4,a4,%lo(__instrn_buffer)
sw a5, 0(a4) # 2:SFPSHFT L0, L0, -, 7
SFPSTORE L0, 8, 4, 7
SFPLOAD L0, 2, 4, 7
addi a0,a0,1
slli a0,a0,12
and a0,a0,a2
add a0,a0,a3
sw a0, 0(a4) # 2:SFPSHFT L0, L0, -, 7
SFPSTORE L0, 10, 4, 7
```

*Source:* GCC file `gimple-rvtt-synth.cc`; the example. *Confidence:* measured.
