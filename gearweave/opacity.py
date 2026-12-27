"""Which triangles of a garment are fully opaque. In case of doubt the answer is always no: a wrong yes would leave a hole in the skin."""
import re
import numpy as np
from . import game, textures
from .textures import NORMAL, SHADERS, decode, material       # with these shaders the blue channel of the normal map is the opacity


def _blue(data):
    """Blue channel of a .tex file, or None if the format is unknown or has no such channel."""
    if data[4:8] in (b'\x20\x61\0\0', b'\x30\x62\0\0', b'\x30\x11\0\0'): return None
    a = decode(data); return None if a is None else a[..., 2]


def _normal_map(data):
    """Path of the normal map of a material whose shader is known, otherwise None."""
    shader, _, maps = material(data); return maps.get(NORMAL) if shader in SHADERS else None


def opaque(pack, part):
    """One boolean per triangle of the part. Every version of its material in the game must be opaque there: the pack serves all of them."""
    T = part.T; no = np.zeros(len(T), bool)
    try:
        maps = {_normal_map(game.read(m)) for m in pack.material_files(part, True)}
        if not maps or None in maps: return no
        uv = np.concatenate([m.get(4)[:, :2] for m in part.ms])[T]; k = 5; B = np.array([(i, j, k - i - j) for i in range(k + 1) for j in range(k + 1 - i)]) / k; P = np.einsum('sk,nkc->nsc', B, uv) % 1; r = ~no
        for f in maps:
            a = _blue(textures.from_game(f))
            if a is None: return no
            h, w = a.shape; r &= (a[np.minimum((P[..., 1] * h).astype(int), h - 1), np.minimum((P[..., 0] * w).astype(int), w - 1)] >= 250).all(1)
        i = 0
        for m in part.ms:       # pieces that some variants of the garment hide
            for a, c, names in m.subs:
                if any(re.fullmatch('atr_[a-z]v_[a-j]', n) for n in names): r[i + a:i + a + c] = False       # counted in triangles
            i += len(m.tris)
        return r
    except Exception: return no
