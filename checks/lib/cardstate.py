"""Refuses to start a card job while any process holds the card.

The user's model server holds the card without taking the card lock, so the lock alone does not protect it. The launcher that
starts the container (HW's) takes the lock. This guard is the check's own. If the holder cannot be read, that is a refusal too.
"""
import sys

PIDS = '/proc/driver/tenstorrent/0/pids'


def holders(path=PIDS):
    with open(path) as f:
        return f.read().split()


def refuse_if_held(path=PIDS):
    try:
        held = holders(path)
    except OSError as e:
        sys.exit(f'refused: cannot tell who holds the card: {e}')
    if held:
        # Inside a container, processes outside it are listed as 0.
        sys.exit(f'refused: {len(held)} process(es) hold the card (process ids: {" ".join(held)})')
