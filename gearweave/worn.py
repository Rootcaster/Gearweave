"""What an animation moves: the fabric and the skin of the result, with the weights of the pack."""
import numpy as np
from . import bodies, project


def worn(s, shape_name, X, quick):
    """What an animation moves: {part: (points, names of the bones, weights)}, the skin, and whether this skin is the one of the pack."""
    kept = s.T.__dict__.setdefault('worn', {}); r = {}
    for p in s.T.part_list:       # an edit changes one part: the others are not computed again
        x = X[p.id]; k = kept.get((p.id, shape_name))
        if k is None or not np.array_equal(k[0], x): k = kept[p.id, shape_name] = x, *(project._follow_body(s.T, p, shape_name, x) or (list(p.bone_weights), np.stack(list(p.bone_weights.values()), 1)))
        r[p.id] = k
    return r, worn_skin(s, shape_name, X, quick), not quick


def worn_skin(s, shape_name, X, quick):
    """Skin of the result with its weights: [(points, triangles, names of the bones, weights)]. quick: with the skin that nobody can see at rest, which the pack does not contain."""
    T = s.T; whole = T.goal_pieces(shape_name); r = [(m.P, m.tris, m.bones, m.weights()) for pl in s.choice for m in bodies.skin_meshes(project._new_skin(s, pl, shape_name, X, {}, quick))]
    return r + [(whole[j]['P'], whole[j]['T'], list(whole[j]['bone_names']), whole[j]['W']) for j, pl in enumerate(bodies.PLACES) if pl not in s.choice and not project._carried(T, j)]
