"""The mask model of checks/masks with one property of the chip added: a multiply-add writes its register one instruction late.

SFPMAD.md: SFPSETEXP, SFPSETMAN and SFPSETSGN that overwrite the register written by the instruction before them do not wait for it
(HAZ-007, HAZ-008, HAZ-009). In this model they then see the register as it was before. If VC is that register too, the chip waits for
VC and so for both: right on the card with `sfpadd L0,..` before `sfpsetexp L0,L0,0,2`. Other late readers (HAZ-001 to HAZ-006, HAZ-010
to HAZ-017) are left out. It also says how often such a pair ran, so that a program can be named that contains the pair.
"""
import os, sys
sys.path.insert(0, os.path.abspath(f'{os.path.dirname(os.path.abspath(__file__))}/../../masks'))
import model

LATE = {'SFPMAD', 'SFPADD', 'SFPMUL', 'SFPADDI', 'SFPMULI', 'SFPMUL24', 'SFPLUT', 'SFPLUTFP32'}
FIELD = {'SFPSETEXP': 'HAZ-007', 'SFPSETMAN': 'HAZ-008', 'SFPSETSGN': 'HAZ-009'}


class Late(model.Vector):
    def __init__(self, *args):
        super().__init__(*args)
        self.before = None  # (register, what it held) if the last instruction wrote it late
        self.pairs = {}     # row: how often a pair ran

    def step(self, w):
        name, d, was = model.NAMES.get(w >> 24), w >> 4 & 15, self.before
        self.before = None
        if name in LATE:
            r = w >> 20 & 15 if name == 'SFPLUT' else d
            old = self.l[r].copy()
            super().step(w)
            self.before = r, old
        elif name in FIELD and not w & 1 and was and was[0] == d != (w >> 8 & 15):
            self.pairs[FIELD[name]] = self.pairs.get(FIELD[name], 0) + 1
            new, self.l[d] = self.l[d].copy(), was[1]
            super().step(w)
            self.l[d] = [a if on else b for a, b, on in zip(self.l[d], new, self.on())]  # lanes that are off keep the late result
        else:
            super().step(w)


def run(path, dst):
    """model.run with the late write."""
    was, model.Vector = model.Vector, Late
    try:
        return model.run(path, dst)
    finally:
        model.Vector = was
