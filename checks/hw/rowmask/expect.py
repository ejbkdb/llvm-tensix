"""What the programs here mean, by VectorUnit.md (IsLaneEnabled), SFPCONFIG.md and SFPENCC.md. ROW_MASK 1 holds off lanes 0 to 7. Only the card has it.
  checks/v3/run.py checks/hw/rowmask --expect checks/hw/rowmask/expect.py --card [--cc <clang++>]       every program sets ROW_MASK back itself"""
import numpy as np

OFF = np.arange(32) < 8


def either(x, on):
    return {32: x[0] + np.where(on, np.uint32(2), np.uint32(1))}


EXPECT = {'in_v_if': lambda x: either(x, ~OFF & (x[1].astype(np.int32) >= 0)),
          'both_stored': lambda x: either(x, ~OFF),
          'no_sfpencc': lambda x: either(x, ~OFF)}
