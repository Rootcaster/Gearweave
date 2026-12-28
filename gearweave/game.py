"""Clothes of the game itself: names, models, variants. Everything is read from the game folder of the user, nothing is ever written there."""
import functools, re, struct
from collections import Counter
import numpy as np
from . import config, language, mdl, sqpack
MEN, WOMEN, BIG = '0101', '0201', '0901'       # common man, common woman, Roegadyn man (Hrothgar men wear his clothes)
PLACE_OF = {4: 'top', 5: 'glv', 7: 'dwn', 8: 'sho', 15: 'top', 16: 'top', 18: 'dwn', 19: 'top', 20: 'top', 21: 'top', 22: 'top'}
COVERS = {16: ('glv', 'dwn', 'sho'), 18: ('sho',), 19: ('glv', 'dwn', 'sho'), 20: ('glv',), 21: ('dwn', 'sho'), 22: ('glv',)}       # one-piece garments: nothing can be worn on these other places
IMC_PART = dict(top=1, glv=2, dwn=3, sho=4)
LANGUAGE_NUMBER = dict(ja=1, en=2, de=3, fr=4)
model_path = lambda eq, race, place: f'chara/equipment/{eq}/model/c{race}{eq}_{place}.mdl'


def open_game():
    if not sqpack.ROOT: sqpack.ROOT = str(config.read_data().get('game_dir') or config.guess_folders()[1]).rstrip('/\\') + '/game/sqpack/ffxiv/'


def exists(path):
    open_game(); return sqpack.h(path) in sqpack._load_index(sqpack.CAT[path.split('/')[0]])
def read(path):
    open_game(); return sqpack.read(path)


# ---------- list of the clothes
def _rows(sheet, lang):
    b = read(f'exd/{sheet}.exh'); _, _, size, columns, pages, langs = struct.unpack_from('>4sHHHHH', b, 0); c = [struct.unpack_from('>HH', b, 32 + 4 * i) for i in range(columns)]; p = 32 + 4 * columns
    start = [struct.unpack_from('>II', b, p + 8 * i)[0] for i in range(pages)]; have = [b[p + 8 * pages + 2 * i] for i in range(langs)]; end = '' if have == [0] else '_' + (lang if LANGUAGE_NUMBER.get(lang) in have else 'en')
    for s in start:
        d = read(f'exd/{sheet}_{s}{end}.exd')
        for i in range(struct.unpack_from('>I', d, 8)[0] // 8): n, o = struct.unpack_from('>II', d, 32 + 8 * i); k = struct.unpack_from('>I', d, o)[0]; yield n, d[o + 6:o + 6 + size], d[o + 6 + size:o + 6 + k], c


def icon(n): return f'ui/icon/{n // 1000 * 1000:06}/{n:06}.tex'


@functools.lru_cache(4)
def plain_name(b):
    """A name without the codes that the game keeps inside its texts (02, kind, length, content, 03): a place where a long word may be cut, a space that never breaks, italics."""
    return ' '.join(re.sub(rb'\x02([^\x00])([\x01-\xcf]).*?\x03', lambda m: b' ' if m[1] == b'\x1d' else b'', b, flags=re.S).decode('utf-8', 'replace').split())
def items(lang=None):
    """Every garment of the game worn on the body, one entry per name and model: dict(name, place, eq, variant, category)."""
    rows = list(_rows('Item', lang or language.code())); c = rows[0][3]; texts = sorted(o for t, o in c if t == 0); name_at = texts[3] if len(texts) > 3 else texts[-1]; model_at = min(o for t, o in c if t in (10, 11)); models = [struct.unpack_from('>Q', r[1], model_at)[0] for r in rows]
    def usual(o): n = Counter(r[1][o] for r, m in zip(rows, models) if m); return min(n[4], n[5], n[7], n[8]) if max(n) < 64 else 0
    slot_at = max((o for t, o in c if t == 3), key=usual)       # the column where body, hands, legs and feet are all common
    some = [r for r, m in zip(rows, models) if m][::997]; icon_at = max((o for t, o in c if t == 5), key=lambda o: sum(exists(icon(v)) for r in some if (v := struct.unpack_from('>H', r[1], o)[0]) > 1000))
    r = {}
    for (_, d, s, _), m in zip(rows, models):
        place = PLACE_OF.get(d[slot_at]); eq = m & 0xffff
        if not place or not eq: continue
        o = struct.unpack_from('>I', d, name_at)[0]; name = plain_name(s[o:s.find(b'\0', o)])
        if name: r.setdefault((name, place, eq), dict(name=name, place=place, eq=f'e{eq:04}', variant=m >> 16 & 0xffff, category=d[slot_at], icon=struct.unpack_from('>H', d, icon_at)[0]))
    n = Counter((e['eq'], e['place']) for e in r.values())
    for e in r.values(): e['shared'] = n[e['eq'], e['place']] - 1       # other garments that use the same model: they change too
    return sorted(r.values(), key=lambda e: e['name'].casefold())


def source(e, race):
    """(path, race) of the model that this character wears, or None. Many gloves and shoes only have a model for the common man, which the game reshapes for the others."""
    return next(((p, c) for c in dict.fromkeys((race, MEN)) if exists(p := model_path(e['eq'], c, e['place']))), None)


@functools.lru_cache(64)
def variant(eq, place, number):
    """(number of the material folder, mask of the optional pieces) of a variant."""
    b = read(f'chara/equipment/{eq}/{eq}.imc')
    if not b: return 1, 1023
    count, parts = struct.unpack_from('<HH', b); n = bin(parts).count('1'); k = bin(parts & (1 << IMC_PART[place]) - 1).count('1'); row = number if number <= count else 0; m, _, a, *_ = struct.unpack_from('<BBHBB', b, 4 + 6 * (row * n + k)); return m or 1, a & 1023


def folders(eq):
    """Material folders used by at least one variant of this garment."""
    return [v for v in range(1, 100) if any(exists(f'chara/equipment/{eq}/material/v{v:04}/mt_c{c}{eq}_{p}_{l}.mtrl') for c in (MEN, WOMEN) for p in IMC_PART for l in 'ab')]


# ---------- model of the common man on another race: the reshaping done by the game
@functools.lru_cache(4)
def _reshaping(race):
    """{bone: 3x4 matrix} from the common man to this race, whose parent he is."""
    b = read('chara/xls/boneDeformer/human.pbd'); n = struct.unpack_from('<i', b)[0]
    for size in (12, 8):       # an entry holds a scale in the current version of the game
        l = [struct.unpack_from('<HHi', b, 4 + size * i) for i in range(n)]
        if all(0 <= o < len(b) for *_, o in l) and sorted(i for _, i, _ in l) == list(range(n)): break
    else: raise ValueError('human.pbd')
    o = next(o for c, _, o in l if c == int(race)); k = struct.unpack_from('<i', b, o)[0]; names = [b[o + p:b.index(b'\0', o + p)].decode() for p in struct.unpack_from(f'<{k}H', b, o + 4)]; at = 4 + 2 * k; at += -at % 4
    return dict(zip(names, np.frombuffer(b, '<f4', 12 * k, o + at).reshape(k, 3, 4).astype(float)))


def reshaped(meshes, race):
    """Meshes made for the common man, with the shape they take on this race."""
    M = _reshaping(race); I = np.eye(3, 4); r = []
    for m in meshes:
        if not m.vc: r.append(m); continue
        m = m.copy(); A = np.einsum('nk,kij->nij', m.weights(), np.stack([M.get(b, I) for b in m.bones])); N = m.N; m.set(0, np.einsum('nij,nj->ni', A[:, :, :3], m.P) + A[:, :, 3])
        R = np.linalg.inv(A[:, :, :3]).transpose(0, 2, 1); turn = lambda v: (lambda x: x / np.maximum(np.linalg.norm(x, axis=1, keepdims=True), 1e-9))(np.einsum('nij,nj->ni', R, v))
        if m.el(3): m.set(3, turn(N))
        if len(m.base): m.delta = np.einsum('nij,nj->ni', A[m.base, :, :3], m.delta)
        r.append(m)
    return r
