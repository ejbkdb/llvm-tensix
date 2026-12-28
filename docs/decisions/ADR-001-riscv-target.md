# ADR-001: The port lives in LLVM's RISC-V target, at the commit Mojo uses

## Context

A Tensix core has five small RISC-V processors. Three of them send instructions to the Tensix coprocessor, which holds the matrix and
vector units. Tenstorrent's GCC treats these as extra RISC-V instructions. Mojo builds LLVM from a fixed commit and applies patches to it.

## Decision

Extend LLVM's existing RISC-V target with vendor extensions `xtttensixbh` and `xttzbkb`, and CPUs `tt-bh` and `tt-bh-tensix`, at LLVM
commit `db883809348f472bc5f16f29015581e4e2978af1`.

## Alternatives

Not recorded. A separate target, or an extension kept outside LLVM, would be the usual ones.

## Evidence

- The commit is fixed in [`pins.env`](../../pins.env), and `container/setup.sh` refuses a tree that does not contain it.
- J1 reports that Mojo uses this commit, builds from clean with a changed RISC-V target, and passes the same of its own tests as without the change (`reports/J1.md`). The integrator has not finished repeating it. **Mojo with a patch as large as the port was not tried.**
- The RISC-V target holds the vector unit: [the passes](../compiler/README.md), and [what works](../what-works.md) with them.

## What would reverse it

- Mojo cannot be built with a patched LLVM, or moves to another commit. The second changes the commit, not the place.
- The mask register or the vector registers cannot be described without changes that would break other RISC-V users.
