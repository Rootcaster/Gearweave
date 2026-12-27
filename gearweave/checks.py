"""Automatic check: always compares the result with the original, and describes it in plain words."""
import hashlib
import numpy as np
from . import geo, trims
from .language import txt
SENTENCES = dict(skin='Skin is poking through', check='To check: the skin may hide the fabric here', trim='A belt or a braid sinks into the fabric', fold='The fabric has a bump or a flipped fold', crumpled='The fabric is crumpled', layer='One garment clips through another', ground='The hem goes below the feet')

FABRIC = 1.       # m²: beyond that, a garment is made of many layers (fur), and even a large hole would be a small share of it
EMBLEM = 400      # points: below that, a part is a detail



class Problem:
    """Kind, part, measured amount, per-vertex mark, sure (can be fixed automatically) or only worth showing."""
    def __init__(self, problem_kind, component, amount, mark, X, sure=True, other=None):
        self.problem_kind, self.component, self.amount, self.mark, self.sure, self.other = problem_kind, component, float(amount), mark, sure, other; i = np.flatnonzero(mark > .5); P = X[i]; c = np.median(P, 0); self.vertex = int(i[((P - c) ** 2).sum(1).argmin()]); self.point = X[self.vertex]
        self.reach = float(np.clip(np.percentile(np.linalg.norm(P - self.point, axis=1), 70), .025, .08))
    def sentence(self, part_names): return txt('{problem}: {component} and {other}' if self.other else '{problem}: {component}', problem=txt(SENTENCES[self.problem_kind]), component=part_names[self.component], other=part_names.get(self.other))


def bump(p, q, top_limit=.80):
    """Largest deviation of the width ratio (result/original) from a smooth curve, in %."""
    y = p[:, 1]; m = y < top_limit
    if m.sum() < 200 or np.ptp(y[m]) < .25: return 0.
    b = np.linspace(y[m].min() + .01, top_limit, 16); r = []
    for lo, hi in zip(b[:-1], b[1:]):
        k = (y >= lo) & (y < hi)
        if k.sum() < 8: return 0.
        r.append(np.abs(q[k, 0]).max() / max(np.abs(p[k, 0]).max(), 1e-6))
    r = np.array(r); x = np.arange(len(r)); return 100 * float(np.abs(r - np.polyval(np.polyfit(x, r, 2), x)).max() / r.mean())


def _face_normals(P, T): return geo.unit(np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]]))


class Shown:
    """What the preview shows with the current options of the mod: {part: one boolean per triangle}."""
    def __init__(self, faces): self.faces = faces; self.key = hashlib.md5(b''.join(i.encode() + np.packbits(f).tobytes() for i, f in sorted(faces.items()))).hexdigest()

    def points(self, p): r = np.zeros(len(p.Y), bool); r[p.T[self.faces[p.id]].ravel()] = True; return r


def seen_in_original(T, p, shown=None):
    """Faces of a part, among those below the reference body, that can be seen from outside in the mod, with its own skin. A piece that is switched off hides nothing."""
    kept = T.__dict__.setdefault('seen', {})
    if p.id not in kept:
        r = np.zeros(len(p.T), bool); k = np.flatnonzero(_lining(T, p)); c = T.src_view
        if len(k): r[k] = geo.seen_from_outside(p.Y[p.T[k]].mean(1), _face_normals(p.Y, p.T[k]), [(np.concatenate([o.Y[o.T] for o in T.part_list]), .0015), (c['P'][c['T']], .0005)])
        kept[p.id] = r
    return kept[p.id] if shown is None else kept[p.id] | revealed(T, shown)[p.id]


def _lining(T, p): return ~(T.e[T.tr[p.id]][p.T] > -.0002).all(1)


def revealed(T, shown):
    """{part: faces that come into view when the options switch other pieces off}: linings and narrow pieces only, all in one go, and only those that the missing pieces were hiding."""
    kept = T.__dict__.setdefault('uncovered', {})
    if shown.key not in kept:
        flat = [p.Y[p.T] for p in T.part_list]; F = np.concatenate(flat); on = np.concatenate([shown.faces[p.id] for p in T.part_list]); c = T.src_view; wanted = np.concatenate([_lining(T, p) for p in T.part_list]); r = np.zeros(len(F), bool)
        for t in trims.find(T): wanted[t.index] = True
        k = np.flatnonzero(wanted & on); see = lambda k, screens, **o: geo.seen_from_outside(F[k].mean(1), geo.unit(np.cross(F[k, 1] - F[k, 0], F[k, 2] - F[k, 0])), screens, **o)
        if len(k) and not on.all(): k = k[see(k, [(F[~on], .0005)], ever_hidden=True)]
        if len(k) and not on.all(): r[k] = see(k, [(F[on], .0015), (c['P'][c['T']], .0005)])
        if len(kept) > 24: kept.clear()
        kept[shown.key] = dict(zip([p.id for p in T.part_list], np.split(r, np.cumsum([len(f) for f in flat])[:-1])))
    return kept[shown.key]


def _measure(T, shape_name, p, x):
    """Everything that is measured on a part, whatever the options."""
    S = T.target(shape_name)[1]; q = T.tr[p.id]; e, d, j = S.signed_distance(x, lambda a, b: (p.G[a] * S.G[b]).sum(1) > .15, True); inside = (j >= 0) & (e < -.0004) & (T.e[q] > -.0002); faces = p.T; ec, _, jc = S.signed_distance(x[faces].mean(1), lambda a, b: (p.G[faces[a, 0]] * S.G[b]).sum(1) > .15, True); bad = (jc >= 0) & (ec < -.0003) & (T.e[q][faces] > -.0002).all(1)
    # fabric taken for a lining (below the reference body) that could be seen in the original, and is now below the skin
    doubt = (jc >= 0) & (ec < -.0008) & ~(T.e[q][faces] > -.0002).all(1) & (ec < T.e[q][faces].mean(1) - .002)
    # triangles flipped compared with the expected rotation of the fabric
    n0, n1 = _face_normals(p.Y, faces), _face_normals(x, faces); J = T.J[shape_name][q][faces].mean(1); ne = geo.unit(np.einsum('nji,nj->ni', np.linalg.inv(J + 1e-9 * np.eye(3)), n0)); thin = p.area > .02 * np.median(p.area); flipped = ((n1 * ne).sum(1) < -.1) & thin
    t = p.fabric; N0, N1 = geo.normals_of(p.Y, p.T, t.w)[t.rep], geo.normals_of(x, p.T, t.w)[t.rep]; fold = lambda N: np.minimum(np.linalg.norm(N[t.a] - N[t.b], axis=1), np.linalg.norm(N[t.a] + N[t.b], axis=1)); g = fold(N1) - fold(N0)
    h = (np.bincount(t.a, g, t.n) + np.bincount(t.b, g, t.n)) / np.maximum(t.deg, 1); return inside, bad, doubt, flipped, bump(p.Y, x), (h > .32) & ~p.rigid[t.lab], x[:, 1] < min(-.004, p.Y[:, 1].min() - .004)


def _part(T, shape_name, p, x, shown=None, measures=None):
    """Problems of one part, and its share of the score."""
    inside, bad, doubt, flipped, bo, crumpled, footer = measures or _measure(T, shape_name, p, x); r = []; score = 0.; faces = p.T; u = p.area / max(p.area.sum(), 1e-9); share = lambda f: 100 * float(p.area[f].sum() / max(min(p.area.sum(), FABRIC), 1e-9))
    if shown is not None:
        on, at = shown.faces[p.id], shown.points(p)
        if not on.any(): return r, score
        inside, bad, doubt, flipped, footer, crumpled = inside & at, bad & on, doubt & on, flipped & on, footer & at, crumpled & (np.bincount(p.fabric.w, at, p.fabric.n) > 0)
    inside = inside.copy(); inside[faces[bad].ravel()] = True; v = share(bad); score += v
    if v > .6 and inside.sum() > 6: r.append(Problem('skin', p.id, v, inside.astype(float), x))
    if share(doubt) > .6:       # the body may have been guessed wrong: shown to the user, neither counted in the score nor corrected
        doubt = doubt & seen_in_original(T, p, shown)
        if share(doubt) > .6: w = np.zeros(len(x)); w[faces[doubt].ravel()] = 1; r.append(Problem('check', p.id, share(doubt), w, x, False))
    w = np.zeros(len(x)); w[faces[flipped].ravel()] = 1; v = 100 * float(u[flipped].sum()); score += 2 * v + max(bo - 8, 0)
    if v > .8 and flipped.sum() > 12 or (bo > 11 and v > .15 and flipped.sum() > 12): r.append(Problem('fold', p.id, max(v, bo / 4), w, x))
    v = 100 * float(crumpled.mean()); score += .5 * v * min(1., p.fabric.n / EMBLEM)       # one bent corner of a tiny emblem weighs little
    if v > 1.5 and crumpled.sum() > 25: r.append(Problem('crumpled', p.id, v, crumpled[p.fabric.w].astype(float), x, False))
    v = 100 * footer.mean(); score += v * (p.place != 'sho')
    if p.place != 'sho' and footer.sum() > 6: r.append(Problem('ground', p.id, max(v, 1), footer.astype(float), x))
    return r, score


def _part_kept(T, shape_name, p, x, shown=None):
    """Same, but nothing is measured again for a part that has not moved: a fix changes one part, an option changes none."""
    kept = T.__dict__.setdefault('checked', {}).setdefault((shape_name, p.id), []); J = T.J[shape_name]; k = next((k for k in kept if k[1] is J and (k[0] is x or np.array_equal(k[0], x))), None)
    if k is None: k = x, J, _measure(T, shape_name, p, x), {}; kept.append(k); del kept[:-3]
    if shown is not None: return _part(T, shape_name, p, x, shown, k[2])
    if None not in k[3]: k[3][None] = _part(T, shape_name, p, x, None, k[2])
    return k[3][None]


def analyse(T, shape_name, X, only=None, shown=None):
    """List of problems, worst first, and an overall score (0 = nothing to report). shown: only what the current options of the mod show."""
    r = []; score = 0.; Q = np.concatenate([X[p.id] for p in T.part_list]); ps = [p for p in T.part_list if only is None or p.id in only]
    for p in ps: found, v = _part_kept(T, shape_name, p, X[p.id], shown); r += found; score += v
    bad, co = crossings(T, Q); on = None if shown is None else np.concatenate([shown.faces[p.id] for p in T.part_list])
    if shown is not None: at = np.concatenate([shown.points(p) for p in T.part_list]); bad = bad & at[co['i']] & at[co['I']].all(1)
    for a, p in enumerate(T.part_list):
        for b, o in enumerate(T.part_list):
            m = (T.pid[co['i']] == a) & (co['pj'] == b)
            if a == b or m.sum() < 30 or (only and p.id not in only and o.id not in only): continue
            n = bad & m; v = 100 * n.sum() / m.sum(); score += .02 * n.sum() ** .8
            if (n.sum() > 25 and v > 4 or n.sum() > 70) and not any(z.problem_kind == 'layer' and {z.component, z.other} == {p.id, o.id} for z in r):
                w = np.zeros(len(p.Y)); w[co['i'][n] - T.tr[p.id].start] = 1; r.append(Problem('layer', p.id, v / 4, w, X[p.id], False, o.id))
    for a, p in enumerate(T.part_list):       # belts and braids of one part, against its own fabric: not covered by the comparison between parts
        if only is not None and p.id not in only: continue
        w = np.zeros(len(T.Y)); worst = 0.
        for t in trims.find(T):
            if t.part != a: continue
            share = trims.noticeable(T, shape_name, Q, t, on, lambda: np.concatenate([revealed(T, shown)[p.id] for p in T.part_list]))
            if share: hidden = trims.buried(T, shape_name, Q, t)[1]; w[t.faces[hidden if on is None else hidden & on[t.index]]] = 1; worst = max(worst, 100 * share)
        if worst: r.append(Problem('trim', p.id, worst / 4, w[T.tr[p.id]], X[p.id], False))
    r.sort(key=lambda z: (-z.sure, -z.amount)); return r, score


def only_visible(T, X, problems, shown=None):
    """The same problems without the skin that comes through under another layer: nobody can see it. A piece that is switched off hides nothing."""
    r = []; cover = None
    for z in problems:
        if z.problem_kind == 'skin':
            if cover is None: cover = np.concatenate([X[p.id][p.T if shown is None else p.T[shown.faces[p.id]]] for p in T.part_list])
            p = next(p for p in T.part_list if p.id == z.component); F = p.T[(z.mark[p.T] > .5).all(1)]
            if shown is not None: F = p.T[(z.mark[p.T] > .5).all(1) & shown.faces[p.id]]
            if len(F) and not geo.seen_from_outside(X[p.id][F].mean(1), _face_normals(X[p.id], F), [(cover, .0015)]).any(): continue
        r.append(z)
    return r


def crossings(T, Q):
    """Points that ended up on the other side of a neighbouring layer compared with the original."""
    co = T.co; B = np.einsum('nk,nkc->nc', co['B'], Q[co['I']]); n = geo.unit(np.cross(Q[co['I'][:, 1]] - Q[co['I'][:, 0]], Q[co['I'][:, 2]] - Q[co['I'][:, 0]])); n *= np.sign((n * T.St_n(Q)).sum(1))[:, None]
    r = ((Q[co['i']] - B) * n).sum(1) * co['direction']; return (r < -.0003) & (r > -.02) & (co['e'] > .0004), co
