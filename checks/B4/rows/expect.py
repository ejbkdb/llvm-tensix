"""What the programs here mean, by VectorUnit.md (IsLaneEnabled), SFPCONFIG.md and SFPENCC.md. ROW_MASK 1 holds off lanes 0 to 7."""
import numpy as np

OFF = np.arange(32) < 8


def store(x):
    return {32: np.where(OFF, x[0], x[1])}


def old_value(x):
    return {32: np.where(OFF, x[0] + np.uint32(1), x[0] + np.uint32(2))}


def constant(x):
    return {32: np.where(OFF, np.uint32(77), x[0])}


EXPECT = {f.__name__: f for f in (store, old_value, constant)} | {'old_value_word': old_value}
