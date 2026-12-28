# Notes on the instruction table: where the sources disagree

[`instructions.yaml`](instructions.yaml) combines three sources. This page lists every place where they disagree or where one of them is
incomplete, which one the table follows, and how to see it for yourself.

| Source | What it is | What it decides | Why |
|---|---|---|---|
| **Assembler** | Tenstorrent's assembler and disassembler, SFPI 7.94.0 | which bits form an operand | Its words run on the card today |
| **Documents** | [tt-isa-documentation](https://github.com/tenstorrent/tt-isa-documentation) at commit `4ddee45f821523564a8736b3c59836c3d7c7e7c9`, folder `TensixTile/TensixCoprocessor` | what an instruction does | They describe the hardware and name chips and exceptions |
| **List** | Tenstorrent's `assembly.yaml` (tt-llk, Blackhole) | only which instructions exist and their opcodes | |

The card has tried pairs for most rows of [`hazards.md`](hazards.md#on-the-card), and no instruction's behaviour on its own.

## How it was compared

| Check | What it does |
|---|---|
| `checks/hazards/encoding.py`, words | takes random operand values for all 137 instructions. Each word from the table is read back by Tenstorrent's disassembler |
| `checks/hazards/encoding.py`, text | Each line of text is written by its assembler |
| `checks/hazards/encoding.py`, refusals | Values the table calls refused are given to the assembler to see that it refuses them |
| `checks/hazards/lint.py` | checks that every cited line exists and compares the vector registers with the documents' functional models |

With 1,000 sets per instruction: 137,000 words, 137,000 lines and 3,653 refusals, no difference. Neither check compares behaviour with the hardware.

## The assembler cannot write what the documents describe

The table marks these with `mnemonic: false`, `accepts` or `accepts_only`. A compiler that needs them must emit `.ttinsn <word>`.

| Instruction | What is missing | Documents | Table follows |
|---|---|---|---|
| `SFPLUTFP32` | No operand for `Mod1Mirror` (bits 19:16). It is the only way to avoid HAZ-016 and HAZ-017 without an extra instruction | SFPLUTFP32.md:17 says so too | Documents: field `mod1_mirror` |
| `SFPARECIP` | No operand for `VB` (bits 15:12), which `COND_RECIP` reads | SFPARECIP.md | Documents: field `vb` |
| `SFPSHFT2` | Only an immediate of 0 is accepted, so mode 6 (`SHFT_IMM`), and mode 5 (`SHFT_LREG`) with `VB` other than L0, cannot be written | SFPSHFT2.md | Documents, with `accepts` as the assembler has it |
| `SFPSHFT` | With `Mod1` 3 only an immediate of 0 is accepted | SFPSHFT.md:60-64 | Documents, `accepts_when` |
| `SFPMAD`, `SFPADD`, `SFPMUL` | `Mod1` 4 and 8 (`INDIRECT_VA`, `INDIRECT_VD`) are refused, but `SFPMUL24` accepts them | SFPMAD.md:24-63 | Documents, `accepts_only` |
| `SFPADDI`, `SFPMULI` | `Mod1` 2 (negate `VC`) is refused, while 4 and 12 are accepted, whose bit 2 is reserved on Blackhole | SFPADDI.md:22 | Documents; a compiler must not use bit 2 |
| `SFPLOADMACRO` | `Mod0` 10 and 11 are refused and 12 and 13 accepted. `SFPLOAD` and `SFPSTORE` are the other way round | SFPLOADMACRO.md | Documents, `accepts_only` |

To see one: `sfpaddi L1,1,2` is refused and `sfpaddi L1,1,4` is accepted. `encoding.py` tries refused values for every such field.

## The assembler accepts what does not mean what it says

| Instruction | What happens | Consequence |
|---|---|---|
| `SETDMAREG`, assembler | The payload is 16 bits (23:8) and contains the 2-bit size operand. The assembler ORs the two and cuts larger payloads without a message: `ttsetdmareg 0,65536,0,5` writes 0 | Give the size as bits 15:14 of the payload |
| `SETDMAREG`, disassembler | It prints only 14 bits of the payload when `SetSignalsMode` is 0 | A round trip through disassembled text loses nothing only if both operands are kept |
| `SFPLOADMACRO` | Bit 0 is both the low bit of the offset and the high bit of `VD`. The offset has to be even for L0 to L3 and odd for L4 to L7 | `VD` follows the final `Dst` address (SFPLOADMACRO.md:64-73), so an odd address offset elsewhere changes the register |

## The list differs from the assembler or the documents

| Instruction | List | Assembler or documents | Table follows |
|---|---|---|---|
| `SFPADD` | A free third source | `VA` is always L10 (1.0) | Assembler: `va` fixed |
| `SFPMUL`, `SFPMUL24` | A free third source | `VC` is always L9 (0.0) | Assembler: `vc` fixed |
| `SFP_STOCH_RND` | 8-bit immediate at bit 16 | 5-bit immediate at bit 16, rounding mode in bits 22:21 | Assembler and documents |
| `SFPLUT` | An operand `dest_reg_addr` | The assembler has none | Assembler |
| Many vector instructions | `imm12` | The bits are reserved and must be 0 | Assembler: `zero_bits` |

## In the list, but not described for Blackhole

| Instructions | What is known |
|---|---|
| `TRNSPSRCA`, `RAREB`, `SETASHRMH0`, `SETASHRMH1`, `SETASHRMV`, `SETASHRMH`, `SETPKEDGOF`, `SETIBRWC`, `RSTDMA`, `TBUFCMD` | Their encoding is checked, their behaviour is not known. Their `status` says so and a compiler must not emit them |
| `MOVDBGB2D` | exists only on Quasar (MatrixUnit.md:27) |
| `CONV3S1`, `CONV3S2`, `MFCONV3S1`, `APOOL3S1`, `APOOL3S2` | only add 0 to `Dst` (MatrixUnit.md:59-61) |
| `MPOOL3S1`, `MPOOL3S2` | That they do the same is inferred |

## Inside the documents

| Place | Disagreement | Table follows |
|---|---|---|
| XMOV.md:38 | Waits for the mover with `STALLWAIT` condition C12. That is Wormhole's number. On Blackhole C12 is the configuration unit, and the mover's C9 is unsupported | STALLWAIT.md:246 |
| ScalarUnit.md:11 against RDCFG.md:59 | `RDCFG` into a register that a scalar instruction also writes (HAZ-085). The first page says it for every scalar instruction. The second lists six and leaves out `SETDMAREG`, which takes one cycle | ScalarUnit.md:11, the stricter one. The card showed the hazard for `MULDMAREG` and did not show it for `SETDMAREG` in 40,000 tries, which fits RDCFG.md:59 |
| SFPMAD.md:111 against SFPSHFT2.md | The list of reads the stall logic misses names `SFPSHFT2` mode 5 only. Modes 7 to 15 act as 5 in the functional model | Both: HAZ-012 covers 5 as documented, 7 to 15 as inferred |

## Tenstorrent's library against the documents

`init_prng_seed` in tt-llk (`tt_llk_blackhole/common/inc/ckernel.h:804-815`) issues 600 `SFPNOP` after writing the seed.

| Source | What it says |
|---|---|
| VectorUnit.md:310 | asks for at least 800 cycles (HAZ-030) |
| The card, cycles needed | 600 are too few and 750 are enough |
| The card, this function | Its 600 instructions took 1,821 to 1,825 cycles as built, so it is safe there |
| `check.py` | counts one cycle for each instruction, the least they can take, and reports it |

What the checker found in kernels built by GCC is in [`reports/S1.md`](../reports/S1.md).
