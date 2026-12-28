# rvtt_synth_split: build instructions at run time

| Topic | Fact |
|---|---|
| Place | Tree pass 3 |
| Does nothing when | all immediates are constants |
| With the pass off | GCC stops with an internal error at the first run-time immediate |
| GCC file | `gimple-rvtt-synth.cc` |

An instruction whose immediate is a run-time value cannot be a `.ttinsn` word in the code. The scalar core computes the word and writes it to `instrn_buffer`, which feeds it to the vector unit. This pass writes that calculation out, so that the general optimisers can work on it.

Conventions, order and switches: [`overview.md`](overview.md).

## PAS-synth_split The calculation

For each builtin with a run-time immediate x: a new number `id`, then `sum = synth_opcode(id, 0) + ((x & mask) << shift)`. `sum` and `id` go into the builtin.

| Part | Meaning |
|---|---|
| `mask` | has as many ones as the immediate has bits. It is in `builtins.yaml` |
| `shift` | the immediate's position in the instruction. It is in `builtins.yaml` |
| `synth_opcode` | stands for the rest of the instruction word, which is known only after register allocation (PAS-synth_opcode) |

A constant immediate drops its pointer instead (PAS-iptr_anull).

```cpp PAS-synth_split
void f(int x) {
  vInt a = dst_reg[0];
  dst_reg[1] = a << x;
}
```
```asm
SFPLOAD L0, 0, 4, 7
slli a0,a0,12
li a5,16773120
and a0,a0,a5
li a5, 2046820359 # 1:7a000007
add a0,a0,a5
lui a5,%hi(__instrn_buffer)
sw a0, %lo(__instrn_buffer)(a5) # 1:SFPSHFT L0, L0, -, 7
SFPSTORE L0, 2, 4, 7
```
```cpp PAS-synth_split/tree out=tree:rvtt_immvar_expand-rvtt_synth_split
void f(unsigned x) {
  vFloat a = dst_reg[0];
  vFloat b = (__builtin_rvtt_sfpsetexp_i)(ckernel::instrn_buffer, a.get(), x, 0, 0, 0);
  dst_reg[1] = b;
}
```
```text
- _4 = sfpload (ib, 0, 0, 0, 0, 7);
- _1 = sfpsetexp_i (ib, _4, x_3(D), 0, 0, 0);
- sfpstore (ib, _1, 2, 0, 0, 0, 7);
+ _4 = sfpload (0B, 0, 0, 0, 0, 7);
+ li_7 = synth_opcode (1, 0);
+ _1 = sfpsetexp_i (ib, _4, x_3(D), sum_8, 1, 0);
+ sfpstore (0B, _1, 2, 0, 0, 0, 7);
```

*Source:* GCC file `gimple-rvtt-synth.cc`; the example. *Confidence:* measured.
