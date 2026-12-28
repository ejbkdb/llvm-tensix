# rvtt_synth_opcode: fill in the opcode of instructions built at run time

| Topic | Fact |
|---|---|
| Place | RTL pass 4. Registers are allocated |
| Does nothing when | no instruction is built at run time |
| With the pass off | The words written at run time have opcode 0, and the simulator stops at the first |
| GCC file | `rtl-rvtt-synth.cc` |

The word is the opcode with all fields except the immediate. It is known only now, because it holds register numbers.

Conventions, order and switches: [`overview.md`](overview.md).

## PAS-synth_opcode The most frequent word

| Step | What |
|---|---|
| Choice | For each id, take the word that most of its instructions need. If several are equally frequent, take the smallest |
| `synth_opcode` | becomes the constant, plus what PAS-synth_renumber folded in |
| An instruction that needs a different word | gets an `xor` with the difference directly before it is written |
| The comment in the assembly | shows the id and the instruction |

```cpp PAS-synth_opcode
void f(int x) {
  vInt a = dst_reg[0], b = dst_reg[1], k = 0;
  a = a << x;
  b = b << x;
  dst_reg[2] = a;
  dst_reg[3] = b;
}
```
```asm
SFPLOAD L1, 0, 4, 7
SFPLOAD L0, 2, 4, 7
slli a0,a0,12
li a5,16773120
and a0,a0,a5
lui a4,%hi(__instrn_buffer)
li a5, 2046820631 # 1:7a000117
add a5,a0,a5
addi a4,a4,%lo(__instrn_buffer)
sw a5, 0(a4) # 1:SFPSHFT L1, L1, -, 7
li a5, 2046820359 # 2:7a000007
add a0,a0,a5
sw a0, 0(a4) # 2:SFPSHFT L0, L0, -, 7
SFPSTORE L1, 4, 4, 7
SFPSTORE L0, 6, 4, 7
```
```cpp PAS-synth_opcode/xor
void f(int x) {
  vFloat a = dst_reg[0], b = dst_reg[1], k = sFloat16b(x);
  dst_reg[2] = a * k;
  dst_reg[3] = b * k;
}
```
```asm
SFPLOAD L1, 0, 0, 7
SFPLOAD L0, 2, 0, 7
slli a0,a0,16
li a4, 1946157056 # 1:74000000
srli a0,a0,8
lui a5,%hi(__instrn_buffer)
add a0,a0,a4
addi a5,a5,%lo(__instrn_buffer)
li a4,16
xor a4,a4,a0
sw a4, 0(a5) # 1:SFPMULI L1, -, 0
SFPSTORE L1, 4, 0, 7
sw a0, 0(a5) # 1:SFPMULI L0, -, 0
SFPSTORE L0, 6, 0, 7
```

*Source:* GCC file `rtl-rvtt-synth.cc`; the example. *Confidence:* measured.
