# Conditions: `v_if` becomes steps of the lane mask

| | |
|---|---|
| File, place | `RISCVTensixConditions.cpp`, third, after the second run of Pin. Runs at every level |
| Does | Turns SFPI's tree of comparisons into what the hardware can do: switch lanes off, one comparison after the other, and exchange on and off within the top of its stack (`SFPPUSHC`, `SFPPOPC`, `SFPCOMPC`) |
| Covers | The forms of SFPI 7.94.0 and those of 7.67.0. A loop that changes the depth of the stack in each round, as `v_endif` after `v_elseif` has, is unrolled here |
| Relies on | The optimiser having inlined helper functions, and on Pin |
| May not | Let a broken rule through, see below |
| Leaves out | Every saving: the first push of a function stays, and so does each fence |
| IDs | PAS-vif, PAS-sfpi767, PAS-sfpi767_2, PAS-sfpi767_3; MSK-010 to MSK-034, MSK-060 to MSK-062, MSK-064 |
| Tests | `mask/`: a file or more for each example of [`spec/masks.md`](../../spec/masks.md) but one (MSK-070/swap, about register pairs), and `order.ll`, `loops.ll`, `run-time.ll`, `depth-loops.ll`. [Random programs against a model of the mask](../what-works.md#shown-without-a-comparison) |

## The steps

S is the mask where the tree begins, T the top of the stack:

| Tree | Steps | Mask afterwards |
|---|---|---|
| x and y | those of x, then those of y | S & x & y |
| not x | those of x, each comparison reversed | S & ~x |
| x or y | not x, not y, `SFPCOMPC` | T & ~(S & ~x & ~y), which is S & (x or y) only if S = T |

S = T holds right after a push. Everywhere else the pass makes a fence: push, do the steps, keep the result in a vector, pop, test the vector. GCC 7.94.0 crashes in one of these cases and leaves
the fence out in another ([ADR-012](../decisions/ADR-012-gcc-faults.md)).

## Errors, with function and line

| Broken rule | |
|---|---|
| More than 8 levels, a jump out of a condition, or a call inside one that can run vector code | [ADR-013](../decisions/ADR-013-mask-limits.md) |
| A `v_else` or `v_elseif` in a `v_block` or directly behind a `v_else` | Pushes and pops balance there, so only the order of the parts shows it. The tokens for this check exist in SFPI 7.94.0 and not in 7.67.0 |
