# rvtt_combine: merge instructions

| | |
|---|---|
| Place | Tree pass 15 |
| Does nothing when | no pattern fits |
| With the pass off | Seven rules change result bits. `-mno-tt-tensix-optimize-combine` does nothing |
| GCC file | `gimple-rvtt-combine.cc` |

The rules are in [`merging.md`](../merging.md). They change bits, so a compiler that wants equal results must follow them.

Conventions, order and switches: [`overview.md`](overview.md).

## PAS-combine Multiply-add and the others

One example. Each MRG entry has its own.

```cpp PAS-combine
vFloat a = dst_reg[0], b = dst_reg[1];
dst_reg[2] = a * b - 0.5f;
```
```asm
SFPLOAD L0, 0, 0, 7
SFPLOAD L1, 2, 0, 7
SFPLOADI L2, 48896, 0
SFPMAD L0, L0, L1, L2, 0
SFPSTORE L0, 4, 0, 7
```

The same with the pass off:

```cpp PAS-combine/off -fdisable-tree-rvtt_combine
vFloat a = dst_reg[0], b = dst_reg[1];
dst_reg[2] = a * b - 0.5f;
```
```asm
SFPLOAD L0, 0, 0, 7
SFPLOAD L1, 2, 0, 7
SFPMUL L0, L0, L1, 0
SFPLOADI L1, 48896, 0
SFPADD L0, L0, L1, 0
SFPSTORE L0, 4, 0, 7
```

*Source:* GCC file `gimple-rvtt-combine.cc`; the example. *Confidence:* measured.
