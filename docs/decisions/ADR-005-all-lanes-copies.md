# ADR-005: Register copies made by the compiler ignore the mask

## Context

A register allocator adds copies wherever it needs them, also inside a `v_if`. A normal move writes only the enabled lanes, so the other
lanes of the copy would hold old data.

## Decision

Every copy the compiler adds uses the mode of `SFPMOV` that writes all 32 lanes.

## Alternatives

The ordinary, masked move. Rejected because it corrupts the lanes that are off.

## Evidence

- Documented: `SFPMOV.md:32-39` and `SFPMOV.md:68` define mode 2, `SFPMOV_MOD1_ALL_LANES_ENABLED`, which writes a lane whether or not it is
  enabled.
- Measured on GCC's output: GCC's own allocator copies always use mode 2 (MSK-047, repeated by [S2's check](../../evidence/s2-20261227T212542Z-simulator-2f6cf6c.json)).

## What would reverse it

A card test showing that mode 2 does not write disabled lanes.
