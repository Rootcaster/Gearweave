"""Pieces that the game itself hides on some variants of a garment, for the preview."""
import re
import numpy as np

PREFIX = dict(top='tv', dwn='dv', glv='gv', sho='sv')


def visible(part, mask):
    """One boolean per triangle of the part: what the game shows for the chosen garment."""
    r = np.ones(len(part.T), bool); i = 0
    for m in part.ms:
        for a, c, names in m.subs:
            if any((k := re.fullmatch(f'atr_{PREFIX[part.place]}_([a-j])', n)) and not mask >> ord(k[1]) - 97 & 1 for n in names): r[i + a:i + a + c] = False
        i += len(m.tris)
    return r
