"""Where the materials and textures of a garment are found: in the game."""
import re
from . import game
from .textures import compose, normal_map       # with the known shaders, the blue channel of the normal map is the opacity


def from_game(path):
    folder, _, name = path.rpartition('/'); return game.read(path) or game.read(f'{folder}/--{name}')       # the game stores many textures under a name that starts with --


def dress(pack, part):
    """Texture of a garment, or None when its material or its pictures cannot be found or read."""
    for k in pack.material_files(part) or pack.material_files(part, True)[:1]:
        try: t = compose(game.read(k), from_game)
        except Exception: t = None
        if t: return t


def opacity_maps(pack, part):
    """Every picture (bytes of the .tex) that can hold the opacity of a part, or None in case of doubt."""
    maps = {normal_map(game.read(m)) for m in pack.material_files(part, True)}
    return None if None in maps else [from_game(f) for f in maps]


def can_hide(name, shown):
    """Can some variants of the garment hide the pieces with this attribute?"""
    return bool(re.fullmatch('atr_[a-z]v_[a-j]', name))
