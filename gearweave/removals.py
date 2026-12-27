"""Pieces and triangles that the user takes off a garment."""
import numpy as np
from . import geo, own
REMOVALS = tuple(own.TOOLS); LITTLE = .002       # m²: below this, a piece has no line of its own in the list


def made(edits, id): return [o for o in edits if o['tool'] in REMOVALS and id in o['ids']]
def remaining(p, edits):
    """One boolean per triangle of a part: what the edits leave of it. A piece is known by its number in the fabric, None stands for the whole part; the eraser lists triangles."""
    r = np.ones(len(p.T), bool); lab = p.fabric.lab[p.fabric.w[p.T[:, 0]]]
    for o in made(edits, p.id):
        if o['tool'] == 'erase': r[np.asarray(o['faces'], int)] = False
        elif o.get('back'): r |= np.isin(lab, o['pieces'])       # ticked again in the list
        elif o.get('pieces') is None: r[:] = False
        else: r &= ~np.isin(lab, o['pieces'])
    return r


def piece_at(p, vertex, reach=0., faces=None):
    """Pieces of fabric (numbers) to take off together when this vertex is clicked: the one it belongs to and, with a reach (m), the smaller ones that lie on it, step by step: the buckle on a strap, then the strap on the coat."""
    f = p.fabric; own = int(f.lab[f.w[vertex]]); r = [own]
    if reach <= 0: return r
    P = f.average(p.Y); size = p.area_of_pieces(); lab = f.lab[f.w[p.T[:, 0]]]; left = np.bincount(lab if faces is None else lab[faces], minlength=len(size)) > 0; n = np.bincount(f.lab, minlength=len(size)); todo = [own]
    while todo:
        g = geo.Grid(_points(p.Y[p.T[lab == todo.pop()]], reach), reach); k = np.flatnonzero((size < .5 * size[own])[f.lab] & left[f.lab] & ~np.isin(f.lab, r)); touch = np.bincount(f.lab[k][g.closest(P[k])[0] >= 0], minlength=len(size)); new = [int(i) for i in np.flatnonzero((touch > 0) & (touch >= .5 * n))]; r += new; todo += new
    return r
def _points(F, step):
    """Points all over triangles, no further apart than this."""
    r = []
    while len(F):
        big = np.linalg.norm(F - np.roll(F, 1, 1), axis=2).max(1) > step; r.append(F.reshape(-1, 3)); F = F[big]; m = (F + np.roll(F, -1, 1)) / 2; F = np.concatenate([np.stack([F[:, 0], m[:, 0], m[:, 2]], 1), np.stack([F[:, 1], m[:, 1], m[:, 0]], 1), np.stack([F[:, 2], m[:, 2], m[:, 1]], 1), m])
    return np.concatenate(r)


def piece_groups(p, reach):
    """What the list of pieces shows for a part: lists of piece numbers, largest first, each with the small ones that lie on it. The main fabric is alone, or everything would go with it; the smallest groups are put together at the end."""
    size = p.area_of_pieces(); order = np.argsort(-size, kind='stable'); lab = p.fabric.lab[p.fabric.w[p.T[:, 0]]]; main = int(order[0]); r, done, little = [[main]], {main}, []
    for i in map(int, order[1:]):
        if i in done: continue
        g = [k for k in piece_at(p, p.T[np.flatnonzero(lab == i)[0], 0], reach) if k not in done]; done.update(g)
        if size[g].sum() < LITTLE: little += g
        else: r.append(g)
    return r, little


def both_sides(p, pieces):
    """The same pieces and their twins on the other side of the body: same size, mirrored place."""
    f = p.fabric; P = f.average(p.Y); size = p.area_of_pieces(); n = np.maximum(np.bincount(f.lab, minlength=len(size)), 1); at = np.stack([np.bincount(f.lab, P[:, k], len(size)) for k in range(3)], 1) / n[:, None]; r = list(pieces)
    for i in pieces:
        d = np.linalg.norm(at - at[i] * [-1, 1, 1], axis=1) + 10 * (np.abs(size - size[i]) > .15 * size[i]); j = int(d.argmin())
        if d[j] < .015 and j not in r: r.append(j)
    return r
