"""Bodies: reading the body of the game to start from and the modded body to arrive at, matching them and continuous deformation field."""
import functools, hashlib, json, re, shutil, struct
from pathlib import Path
from zipfile import ZipFile
import numpy as np
from . import config, geo, hktag, known_bodies, mdl, sqpack
from .config import DATA
from .known_bodies import family_of
from .language import txt
PLACES = ('top', 'dwn', 'glv', 'sho'); JEWELS = ('ear', 'nek', 'wrs', 'ril', 'rir')       # jewels: many mods use these slots for a jacket, a belt or sleeves
NAILS = re.compile(r'b0001_\w*(nail|finger|toe|claw|accent)', re.I)
BARE = re.compile(r'b0001_(?!\w*(pube|pierc|nail|finger|toe|claw|accent|trans|bra|undies|chain|ring|hair))\w+\.mtrl$', re.I)       # the skin itself, not what a body adds to it
menu_order = list
REGIONS = ('torso', 'armL', 'armR', 'legL', 'legR', 'footL', 'footR', 'handL', 'handR') + tuple(f'{d}{c}' for c in 'LR' for d in ('oya', 'hito', 'naka', 'kusu', 'ko')) + ('skirt',)


def region_of(bone_names):
    """Body region driven by a bone."""
    c = 'L' if bone_names.endswith('_l') else 'R'
    if bone_names.startswith('iv_asi') or bone_names in (f'j_asi_d_{c.lower()}', f'j_asi_e_{c.lower()}'): return 'foot' + c
    for d in ('oya', 'hito', 'naka', 'kusu', 'ko'):
        if re.match(rf'(j|iv)_{d}_', bone_names) and bone_names[-2:] in ('_l', '_r'): return d + c
    if bone_names.startswith('j_sk_'): return 'skirt'
    if bone_names.startswith(('j_asi', 'n_hizasoubi', 'iv_daitai')): return 'leg' + c
    if re.match(r'j_te_|n_hte|n_buki_', bone_names): return 'hand' + c
    if re.match(r'j_ude|n_hhiji|n_hijisoubi|n_kataarmor|iv_nitoukin', bone_names): return 'arm' + c
    return 'torso'


def regions(W, bone_names):
    G = np.zeros((len(W), len(REGIONS)))
    for k, o in enumerate(bone_names): G[:, REGIONS.index(region_of(o))] += W[:, k]
    j = G[:, -1:]; G[:, 0:1] += j * .4; G[:, 3:5] += j * .5; G = G[:, :-1]
    return G / np.maximum(np.linalg.norm(G, axis=1, keepdims=True), 1e-9)


def neighbour_regions(G):
    """Extend each region to the ones touching it (hips and thigh, arm and hand...), never from one side to the other."""
    M = np.eye(len(REGIONS) - 1); i = REGIONS.index
    for c in 'LR':
        for a, b in (('torso', 'leg' + c), ('torso', 'arm' + c), ('leg' + c, 'foot' + c), ('arm' + c, 'hand' + c), *(('hand' + c, d + c) for d in ('oya', 'hito', 'naka', 'kusu', 'ko'))): M[i(a), i(b)] = M[i(b), i(a)] = .5
    return G @ M


# ---------- skeletons
def _skeleton(data):
    hk = struct.unpack_from('<I', data, 12)[0] if data[4:8] != b'0021' else struct.unpack_from('<H', data, 10)[0]
    sk = hktag.parse(data[hk:]).find('hkaSkeleton')[0]; part_names = [b['name'] for b in sk['bones']]; par = list(sk['parentIndices']); M = []
    for i, r in enumerate(sk['referencePose']):
        x, y, z, w = r[4:8]; R = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)], [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)], [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
        m = np.eye(4); m[:3, :3] = R * np.array(r[8:11]); m[:3, 3] = r[:3]; M.append(M[par[i]] @ m if par[i] >= 0 else m)
    return part_names, par, np.array(M)


def layout_of(mat):
    """Texture layout of a skin material: two bodies that share it can be compared point by point."""
    m = re.search(r'b0001_(\w+)\.mtrl$', mat.lower()); return m[1] if m else ''


def skin_meshes(ms):
    """Meshes of the bare skin in a model."""
    ms = [m for m in ms if m.vc and len(m.tris) and BARE.search(m.mat) and not FUR.search(m.mat)]
    if not ms: return []
    k = layout_of(max(ms, key=lambda m: m.vc).mat); return [_one_nail_shape(m) for m in ms if layout_of(m.mat) == k]


def fur(ms): return [m for m in ms if m.vc and len(m.tris) and FUR.search(m.mat)]


def _one_nail_shape(m):
    """Some hands carry every nail shape at once, and the game hides all but one: a glove fitted on all of them has crushed fingertips. Only the short ones stay, always shown."""
    shape = lambda at: next((a for a in at if a.startswith('atrx_nm_')), None); every = [x for _, _, at in m.subs if (x := shape(at))]
    if len(set(every)) < 2: return m
    one = 'atrx_nm_short' if 'atrx_nm_short' in every else every[0]; keep = np.ones(len(m.tris), bool)
    for a, n, at in m.subs: keep[a:a + n] = shape(at) in (None, one)
    m = m.copy(); m.keep_tris(keep); m.subs = [(a, n, [x for x in at if not x.startswith(('atrx_nm_', 'atrx_nt_'))]) for a, n, at in m.subs if n]; return mdl.compact(m)


def join(ms):
    """One mesh out of several: points, triangles, weights and texture coordinates."""
    bone_names = sorted({b for m in ms for b in m.bones}); n = 0; T = []
    for m in ms: T.append(m.tris + n); n += m.vc
    return dict(P=np.concatenate([m.P for m in ms]), T=np.concatenate(T), W=np.concatenate([m.weights(bone_names) for m in ms]), bone_names=bone_names, UV=np.concatenate([m.UV for m in ms]))


def read_skin(raw_model):
    """Bare skin of a model, or None."""
    ms = skin_meshes(mdl.read(raw_model)[0]); return dict(join(ms), layout=layout_of(ms[0].mat)) if ms else None


def merge(parts):
    bone_names = sorted({o for p in parts for o in p['bone_names']}); n = 0; T = []; W = []
    for p in parts:
        T.append(p['T'] + n); n += len(p['P']); w = np.zeros((len(p['P']), len(bone_names))); w[:, [bone_names.index(o) for o in p['bone_names']]] = p['W']; W.append(w)
    return dict(P=np.concatenate([p['P'] for p in parts]), T=np.concatenate(T), W=np.concatenate(W), bone_names=bone_names, UV=np.concatenate([p['UV'] for p in parts]))


def _save(f, p): np.savez_compressed(f, P=p['P'].astype('f4'), T=p['T'].astype('i4'), W=p['W'].astype('f4'), bone_names=p['bone_names'], UV=p['UV'].astype('f4'), layout=p['layout'])
def _load(f):
    with np.load(f) as d: return dict(P=d['P'].astype(float), T=d['T'].astype(int), W=d['W'].astype(float), bone_names=[str(x) for x in d['bone_names']], UV=d['UV'].astype(float), layout=str(d['layout']))


# ---------- preparation: the bodies are found by their name, then checked by their contents
MODEL = re.compile(r'^chara/equipment/e0000/model/c(0101|0201|0301|0901)e0000_(top|dwn|glv|sho)\.mdl$'); FUR = re.compile(r'c0901b0001_h\.mtrl$', re.I)       # body hair of HR3: a second layer over the skin
UNDERWEAR = re.compile(r'c0[12]01e0000_(top|dwn)', re.I)


class _Mod:
    """A mod of the Penumbra folder, or a .pmp file."""
    def __init__(self, path):
        self.path = Path(path); self.z = None if self.path.is_dir() else ZipFile(self.path); names = {n.lower(): n for n in self.z.namelist()} if self.z else {}
        def js(n): return json.loads((self.z.read(names[n]) if self.z else (self.path / n).read_bytes()).decode('utf-8-sig'))
        self.meta = js('meta.json'); self.name = self.meta.get('Name') or self.path.stem; self.real = names
        if self.meta.get('FileVersion') == 4: groups = [self.meta.get('DefaultData') or {}] + (self.meta.get('Groups') or [])
        else:
            l = [n for n in names if re.fullmatch(r'group_[^/]+\.json', n)] if self.z else [f.name for f in self.path.glob('group_*.json')]; groups = []
            for n in ['default_mod.json', *sorted(l)]:
                try: groups.append(js(n))
                except (OSError, ValueError, KeyError): pass
        self.models = []
        for g in groups:
            if not isinstance(g, dict): continue
            part = ''       # some authors separate the options of one group with empty ones used as titles: “--- HIP DIPS ---”
            for o in [g, *(g.get('Options') or []), *(g.get('Containers') or [])]:
                n = o.get('Name') or ''
                if (t := re.fullmatch(r'\W{2,}\s*(\w.*?)\s*\W{2,}', n)) and not o.get('Files'): part = t[1].capitalize()
                self.models += [(m[1], m[2], part or g.get('Name') or '', n, v.replace('\\', '/')) for k, v in (o.get('Files') or {}).items() if (m := MODEL.search(k.lower().replace('\\', '/')))]
        self.models.sort(key=lambda x: not x[3])       # the same file with and without the name of an option: the name is kept
    def read(self, n):
        if self.z: return self.z.read(self.real[n.lower()])
        f = self.path / n
        if not f.exists():       # names written by Windows: the case may differ on disk
            f = self.path
            for part in n.split('/'): f = next((x for x in f.iterdir() if x.name.lower() == part.lower()), f / part)
        return f.read_bytes()


def _version(path): m = re.search(r'-(\d+)\.(\d+)\.(\d+)', path.name); return tuple(map(int, m.groups())) if m else (0, 0, 0)
def _bare(ms): return bool(skin_meshes(ms)) and all(re.search('b0001_|pierc|pube', m.mat.lower()) for m in ms if m.vc and len(m.tris))


def read_body(mod, family=None):
    """Pieces of the body in a mod, or [] if this mod is not one of the known bodies."""
    family = family or family_of(mod.name)
    if family is None: return []
    race = known_bodies.race_of(family); seen = {}; r = []; bare = False
    for c, place, group, option, n in mod.models:
        if c != race: continue
        try: raw = mod.read(n)
        except (OSError, KeyError): continue
        h = hashlib.md5(raw).hexdigest()
        if h in seen: continue
        seen[h] = 1
        try: ms = mdl.read(raw)[0]; s = skin_meshes(ms); p = join([*s, *(under := [m for m in ms if race != known_bodies.RACE[known_bodies.WOMEN] and place == 'dwn' and m.vc and UNDERWEAR.search(m.mat)])]) if s else None
        except Exception: continue
        if p is None or len(p['P']) < 800: continue
        p['layout'] = layout_of(s[0].mat); naked = _bare(ms) or bool(under) and bool(re.search('sfw|underwear', option, re.I)) or bool(fur(ms)) and place == 'top'; bare |= place == 'top' and naked; r.append((place, group, '-' if re.fullmatch(r'(install|on|enabled?|yes)', option.strip(), re.I) else option or group, naked, p, raw))
    if race != known_bodies.RACE[known_bodies.WOMEN] and any(x[0] == 'dwn' and re.search('sfw|underwear', x[2], re.I) for x in r):
        dressed = [x for x in r if x[0] == 'dwn' and re.search('sfw|underwear', x[2], re.I)]; more = _under_the_briefs([x for x in r if x[0] == 'dwn' and not re.search('sfw|underwear', x[2], re.I)], dressed)
        for x in dressed: x[4]['more'] = more
        r = [x for x in r if x[0] != 'dwn'] + dressed       # trousers are fitted on the legs in underwear, otherwise they would mould the anatomy
    for c, place, group, option, n in mod.models:       # the same top for Highlander men: same points, another shape
        if c != known_bodies.HIGH.get(race) or place != 'top': continue
        try: raw = mod.read(n); points = join(skin_meshes(mdl.read(raw)[0]))['P'].shape
        except Exception: continue
        for x in r:
            if x[0] == 'top' and x[4]['P'].shape == points and ('high' not in x[4] or x[2] == option): x[4]['high'] = raw
    same = [(p, o) for p, _, o, *_ in r]       # two groups may use the same option names: hips of two shapes, for example
    return [(p, g, f'{o} ({g})' if g and g != o and same.count((p, o)) > 1 else o, *x) for p, g, o, *x in r] if bare else []


def _under_the_briefs(bare, dressed):
    """The skin that some authors cut below the briefs, wanted under low-waisted or openwork trousers: what all their bare legs have in common, hence without the anatomy, and the lower belly. A model, or b''."""
    if len(bare) < 2: return b''
    models = sorted((mdl.read(x[5]) for x in bare), key=lambda x: sum(len(m.tris) for m in skin_meshes(x[0]))); key = lambda P: {tuple(x) for x in np.round(P * 1e4).astype(int)}; common = set.intersection(*[key(np.concatenate([m.P for m in skin_meshes(ms)])) for ms, _ in models]); own = mdl.read(dressed[0][5])[0]; S = join(skin_meshes(own)); S = geo.Surface(S['P'], S['T'], None, .02); b = join([m for m in own if m.vc and UNDERWEAR.search(m.mat)]); briefs = geo.Surface(b['P'], b['T'], None, .05); low = np.quantile(b['P'][:, 1], [0, 1]) @ [.65, .35]; r = []
    for m in skin_meshes(models[0][0]):
        k = np.array([tuple(x) in common for x in np.round(m.P * 1e4).astype(int)])[m.tris].all(1); F = m.P[m.tris]; c = F.mean(1); e, _, j = briefs.signed_distance(c); flat = (geo.unit(np.cross(F[:, 1] - F[:, 0], F[:, 2] - F[:, 0])) * briefs.N[np.maximum(j, 0)]).sum(1)
        k |= (j >= 0) & (e < .004) & np.where(c[:, 1] > low, flat > .2, (e > -.012) & (flat > .5))       # the lower belly differs a little from one to the next
        i, d = S.g.closest(c); k &= (i < 0) | (d > .004)
        if k.any(): m.keep_tris(k); r.append(mdl.compact(m))
    return mdl.write(r, models[0][1]['bonebb']) if r else b''


def _write_body(folder, index, family, pieces, source):
    known = {(e['place'], e['hash']) for e in index}
    for place, group, option, naked, p, raw in pieces:
        h = hashlib.md5(np.round(p['P'], 4).tobytes() + np.round(p['W'], 2).tobytes()).hexdigest()[:12]
        if (place, h) in known: continue
        known.add((place, h)); f = f'{place}_{h}'; _save(folder / (f + '.npz'), p); (folder / (f + '.mdl')).write_bytes(raw)
        if p.get('more'): (folder / (f + '.more.mdl')).write_bytes(p['more'])
        if p.get('high'): (folder / (f + '.high.mdl')).write_bytes(p['high'])
        index.append(dict(file=f, more=bool(p.get('more')), high=bool(p.get('high')), place=place, hash=h, family=family, title=option, group=group, naked=naked, layout=p['layout'], source=source, race=known_bodies.race_of(family), target=True))


def _game_body(folder, index):
    """The two bodies of the game. Its clothes were made on them. The underwear fills the holes of the skin: clothes lie on that shape. The triangles are large, so they are split: they serve as landmarks."""
    for race, family in known_bodies.GAME.items():
        for place in PLACES:
            b = sqpack.read(f'chara/equipment/e0000/model/c{race}e0000_{place}.mdl')
            if b is None: raise ValueError(txt('The game folder does not contain the expected files.'))
            ms = mdl.read(b)[0]; s = skin_meshes(ms); p = join([*s, *(m for m in ms if place in ('top', 'dwn') and m.vc and UNDERWEAR.search(m.mat))])
            for _ in range(2): p = _split(p)
            f = f'game_{race}_{place}'; _save(folder / (f + '.npz'), dict(p, layout='game')); (folder / (f + '.mdl')).write_bytes(b); index.append(dict(file=f, place=place, hash=f, family=family, title='', group='', naked=True, layout='game', source='', race=race, target=False))


def _split(p):
    """Every triangle cut into four."""
    T = p['T']; e = np.sort(np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]), 1); u, k = np.unique(e, axis=0, return_inverse=True); a, b, c = (len(p['P']) + k.ravel()).reshape(3, -1); x, y, z = T.T
    return dict(p, T=np.concatenate([np.stack(t, 1) for t in ((x, a, c), (a, y, b), (c, b, z), (a, b, c))]), **{n: np.concatenate([p[n], p[n][u].mean(1)]) for n in ('P', 'W', 'UV')})


def _skeletons():
    """Resting place of every bone, for a man and for a woman."""
    r = {}
    for c in known_bodies.GAME:
        b = sqpack.read(f'chara/human/c{c}/skeleton/base/b0001/skl_c{c}b0001.sklb')
        if b is None: raise ValueError(txt('The game folder does not contain the expected files.'))
        n, _, M = _skeleton(b); r |= {c + '_n': n, c + '_M': M}
    return r


def run_setup(mods, game_dir, say=print):
    """Copy what is needed from the bodies installed on the user's computer into app_data/. Nothing is shipped with the program."""
    given = str(mods).strip(); mods = Path(mods); DATA.mkdir(parents=True, exist_ok=True); sqpack.ROOT = str(Path(game_dir) / 'game/sqpack/ffxiv') + '/'; sqpack._idx.clear()
    if not Path(sqpack.ROOT).is_dir(): raise ValueError(txt('This is not the game folder: it must contain “game”.'))
    if not given or not mods.is_dir(): raise ValueError(_not_found())
    new = DATA / 'preparing'       # everything is read there first: a failure leaves the bodies in use untouched
    if new.exists(): shutil.rmtree(new)
    new.mkdir(); np.savez(new / 'skeletons.npz', **_skeletons()); index = []; _game_body(new, index); found = {}; added = [e for e in catalogue_index() if e.get('added')]
    for d in sorted(mods.iterdir()):
        if not d.is_dir() or not (d / 'meta.json').is_file(): continue
        try: m = _Mod(d); r = read_body(m)
        except (OSError, ValueError, KeyError): continue
        if r: found.setdefault(family_of(m.name), []).append((len({x[0] for x in r}), _version(d), d.stat().st_mtime, d.name, r))
    for name in (k[0] for k in known_bodies.KNOWN if k[0] in found):
        *_, d, r = max(found[name], key=lambda x: x[:3]); _write_body(new, index, name, r, d); say(f'{name} : {d}')       # an outfit may carry the name of its body, and some skin: the most complete, then the latest version
    for e in added:
        for x in ('.npz', '.mdl', '.more.mdl', '.high.mdl'):
            if x in ('.npz', '.mdl') or (DATA / 'bodies' / (e['file'] + x)).is_file(): shutil.copy2(DATA / 'bodies' / (e['file'] + x), new / (e['file'] + x))
        if all(e['file'] != k['file'] for k in index): index.append(e)
    _check_complete(index); (new / 'index.json').write_text(json.dumps(index, ensure_ascii=False, indent=1), encoding='utf-8'); _activate(new); say(txt('{n} bodies ready', n=len({e['family'] for e in index if e['target']}))); return len(index)


def _check_complete(index):
    """At least one body to arrive at, each part of it once."""
    have = [e for e in index if e['target']]
    if not have: raise ValueError(_not_found())
    for race in {e['race'] for e in have}:
        if missing := [p for p in PLACES if not any(e['place'] == p and e['race'] == race for e in have)]: raise ValueError(_missing(missing))


def _not_found(): return txt('No body was found. Install at least one of these in Penumbra, or add its file here: {names}.', names=', '.join(known_bodies.TARGETS))


def add_body(path):
    """Add a body from a .pmp file that is not installed. Returns its name."""
    m = _Mod(path); name = family_of(m.name) or family_of(Path(path).stem); r = read_body(m, name)
    if not r: raise ValueError(txt('This file is not one of the bodies Gearweave knows: {names}.', names=', '.join(k[0] for k in known_bodies.KNOWN)))
    (DATA / 'bodies').mkdir(parents=True, exist_ok=True); index = catalogue_index(); k = len(index); _write_body(DATA / 'bodies', index, name, r, Path(path).name)
    for e in index[k:]: e['added'] = True
    config.write_whole(DATA / 'bodies/index.json', lambda o: o.write(json.dumps(index, ensure_ascii=False, indent=1).encode())); return name


def _missing(places): return txt('Your bodies lack a part: {what}. Install a complete body, then prepare the bodies again from the settings.', what=', '.join(txt(dict(top='Top', dwn='Legs', glv='Gloves', sho='Shoes')[p]) for p in places))


def _activate(new):
    """Replace the bodies in use by the ones just read."""
    old = DATA / 'replaced'; now = DATA / 'bodies'
    if old.exists(): shutil.rmtree(old)
    if now.exists(): now.replace(old)
    new.replace(now); shutil.rmtree(old, ignore_errors=True)


def catalogue_index():
    try: return json.loads((DATA / 'bodies/index.json').read_text(encoding='utf-8'))
    except (OSError, ValueError): return []
def outdated(): return any(e['race'] in known_bodies.HIGH and e['place'] == 'top' and e['target'] and not e.get('added') and 'high' not in e for e in catalogue_index())       # read by a version that did not look for the Highlander men
def ready(): return (DATA / 'bodies/skeletons.npz').is_file() and any(e['target'] for e in catalogue_index())


def name_words(t):
    """What a variant is called, whatever the spelling: “W.C - Small Butt” and “Small - Watermelon Crushers - A” are the same."""
    r = set()
    for x in re.split(r'\s+-\s+|[/,()]', t.lower()):
        l = [y for y in re.findall(r'[a-z]+', x.replace('.', '')) if y not in ('butt', 'chest', 'bust', 'size', 'body', 'hips', 'legs', 'the', 'type', 'gen', 'sfw', 'yiggle')]
        if l: r.add(''.join(y[0] for y in l) if len(l) > 1 else l[0])
    return {x for x in r if len(x) > 1}


def kinds(title):
    """Variants of one body that go together from the chest to the legs: LavaBod+ and its LaRue shape do not share the same waist, nor Yiggle the same bones."""
    return tuple(k for k in ('larue', 'yiggle') if k in title.lower().replace(' ', ''))
def twin(l, title, chest):
    """The piece of l that is title in the variant of that chest, title itself if there is none."""
    bare = lambda t: [x for x in re.split(r'\s*-\s*', t.lower()) if not kinds(x)]
    have = {k for e in l for k in kinds(e['title'])}; want = tuple(k for k in kinds(chest) if k in have)       # hands and feet have no LaRue shape
    return title if kinds(title) == want else next((e['title'] for e in l if kinds(e['title']) == want and bare(e['title']) == bare(title)), title)


def closed(p):
    """The skin with its small round holes on the chest filled: some bodies have a separate patch there, and the skin of an outfit would gather in spikes around the hole."""
    f = geo.Fabric(p['P'], p['T']); e = np.concatenate([p['T'][:, [0, 1]], p['T'][:, [1, 2]], p['T'][:, [2, 0]]]); g = np.sort(f.w[e], 1); _, back, n = np.unique(g, axis=0, return_inverse=True, return_counts=True); e = e[n[back.ravel()] == 1]
    if not len(e): return p
    l = np.arange(f.n)       # edges that follow each other form one outline
    while True:
        m = l.copy(); a, b = f.w[e].T; np.minimum.at(m, a, l[b]); np.minimum.at(m, b, l[a]); m = m[m]
        if (m == l).all(): break
        l = m
    P, T, W, UV = [p['P']], [p['T']], [p['W']], [p['UV']]; n = len(p['P'])
    for k in np.unique(l[f.w[e[:, 0]]]):
        o = e[l[f.w[e[:, 0]]] == k]; i = np.unique(o); Q = p['P'][i]; u = p['UV'][i]; c = Q.mean(0)
        if not 8 <= len(o) <= 200 or np.linalg.norm(Q - c, axis=1).max() > .035 or c[1] < 1.1 or c[2] < .03 or np.ptp(u, axis=0).max() > .12: continue
        P.append(c[None]); T.append(np.stack([o[:, 1], o[:, 0], np.full(len(o), n)], 1)); W.append(p['W'][i].mean(0)[None]); UV.append(u.mean(0)[None]); n += 1
    return p if len(P) == 1 else p | dict(P=np.concatenate(P), T=np.concatenate(T), W=np.concatenate(W), UV=np.concatenate(UV))


class Catalogue:
    """Bodies read on this computer. An entry is a dictionary: file, place, family, title..."""
    def __init__(self): self.f = [e | dict(naked=e['naked'] and (e['race'] != known_bodies.RACE[known_bodies.WOMEN] or not re.search(r'\bsfw\b', e['title'], re.I))) for e in catalogue_index()]; self.c = {}
    def read_data(self, e):
        if e['file'] not in self.c: p = _load(DATA / 'bodies' / (e['file'] + '.npz')); self.c[e['file']] = closed(p) if e['place'] == 'top' else p
        return self.c[e['file']]
    def raw_model(self, e): return (DATA / 'bodies' / (e['file'] + '.mdl')).read_bytes()
    def more_skin(self, e): return mdl.read((DATA / 'bodies' / (e['file'] + '.more.mdl')).read_bytes())[0] if e.get('more') else []
    def high_model(self, e): return (DATA / 'bodies' / (e['file'] + '.high.mdl')).read_bytes() if e.get('high') else None
    def title(self, e): return f"{e['family']} · {e['title']}" if e['title'] not in ('', '-', e['family']) and e['title'].lower() not in ('core files', 'sfw') else e['family']
    def known(self): return list(dict.fromkeys(e['family'] for e in self.f if e['target']))
    def families(self, race=None): return list(dict.fromkeys(e['family'] for e in self.f if e['target'] and e['place'] in ('top', 'dwn') and race in (None, e['race'])))
    def game_body(self, race): return {e['place']: e for e in self.f if not e['target'] and e['race'] == race}
    def targets(self, place, family=None):
        """Pieces one can convert to, bare ones first: a chest pressed by a bra is not a body shape."""
        l = [e for e in self.f if e['target'] and e['place'] == place and (family is None or e['family'] == family)]; bare = [e for e in l if e['naked']]; return bare or l
    def offers(self, place, family):
        """Pieces to choose from for a family: its own, otherwise those of another body that has them."""
        race = known_bodies.race_of(family); return next((l for f in (family, *known_bodies.TARGETS) if known_bodies.race_of(f) == race and (l := self.targets(place, f))), [])
    def usual(self, place, family, hint='', chest=''):
        """Default piece of a family: the one named like the variant of the mod, otherwise medium, no muscles, no extra bones (Teardrop is the medium of LavaBod+). chest: title of the chest it has to join."""
        l = self.offers(place, family); w = name_words(hint)
        def score(e): n = e['title'].lower(); has = lambda t: bool(re.search(t, n)); return 3 * has('buff') + 2 * has(r'yiggle|^\(yas') + 2 * has('bulge|beefy|chubby') + 4 * has('trans|penis|amab|erect|flaccid|puffy|stabb|baller|perky|belly|flat') + has(r'small|long|\bx?s\b') + .5 * has(r'large|\bx?l\b') - has(r'medium|\bm\b|teardrop') - 9 * bool(w and w == name_words(e['title'])) + (20 * len(set(kinds(e['title'])) ^ set(kinds(chest))) if chest else 0)
        return min(l, key=score) if l else None

    def smaller_chest(self, e):
        """The skin of e with a chest close to the one of the game: the same variant of the same body, in a smaller size drawn on the same points. None if e is already the closest, or if there is no such size."""
        own = self.game_body(e['race']).get('top')
        if e['race'] != known_bodies.RACE[known_bodies.WOMEN] or not own: return None
        p = self.read_data(e); start = _bust(self.read_data(own)); like = lambda x: (kinds(x['title']), 'buff' in x['title'].lower()); families = [e['family'], *(f for f in known_bodies.TARGETS if f != e['family'] and known_bodies.race_of(f) == e['race'])]
        for family in families:
            l = [self.read_data(x) for x in self.targets('top', family) if like(x) == like(e)]; l = [q for q in l if q['P'].shape == p['P'].shape and np.array_equal(q['T'], p['T']) and np.abs(q['UV'] - p['UV']).max() < .01]
            if any(q is not p for q in l): r = min([*l, p], key=lambda q: (abs(_bust(q) - start), q is not p)); return None if r is p else r

def _bust(p):
    """How far the breasts come forward."""
    P = p['P']; k = (P[:, 1] > 1.12) & (P[:, 1] < 1.36) & (np.abs(P[:, 0]) < .16); return float(P[k, 2].max(initial=0))

# ---------- matching of two bodies
@functools.lru_cache(2)
def rest_of(race):
    """Bones at rest of the common man or woman: names and places."""
    with np.load(DATA / 'bodies/skeletons.npz') as d: return list(map(str, d[race + '_n'])), d[race + '_M']


def _sample(P, G, step):
    """One point per small cell and per region."""
    k = np.concatenate([np.floor(P / step), G.argmax(1)[:, None]], 1).astype(np.int64); return np.sort(np.unique(k, axis=0, return_index=True)[1])


def fit_bodies(src, tgt, say, large=None):
    """Anchor points (source, target): both bodies stand on the same bones, so the skin starts in place and is gradually refitted to the new one.
    large: the points of the new body in its real size, when tgt is the same body with smaller breasts."""
    Gs, Gc = regions(src['W'], src['bone_names']), regions(tgt['W'], tgt['bone_names']); X0 = src['P']; w = geo.weld_vertices(src['P']); N0 = geo.normals_of(src['P'], src['T'], w)
    fine = Gs[:, 5:].max(1) > .5; i1 = _sample(src['P'], Gs, .021); i2 = _sample(src['P'], Gs, .009); chest = (Gs[:, 0] > .5) & (_on_chest(src['P']) > 0); i3 = _sample(src['P'], Gs, .009); i = np.unique(np.concatenate([i1[~fine[i1]], i2[fine[i2]], i3[chest[i3]]]))       # closer together where the breasts will stretch them apart
    Y, X, G = src['P'][i], X0[i], Gs[i]; S = geo.Surface(tgt['P'], tgt['T'], Gc, .035)
    A = ((G @ G.T) ** 2).astype('f4'); D = geo.d2(Y, Y); sf = np.where(G[:, 5:].max(1) > .5, .35, 1.); SF = np.minimum(sf[:, None], sf[None]).astype('f4')
    # rotation of the normals approximated from the deformation of the triangles
    N1 = geo.normals_of(X0, src['T'], w)[i]
    for sig in (.12, .12, .08, .08, .055, .055, .04, .04, .03, .022, .022, .018):
        ok = lambda a, b: ((G[a] * S.G[b]).sum(1) > .35) & ((N1[a] * S.N[b]).sum(1) > .2)
        e, d, j = S.signed_distance(X, ok); v = j >= 0; jj = np.maximum(j, 0); dep = np.where(v[:, None], S.P[jj] - X, 0)
        dep = np.where((np.linalg.norm(dep, axis=1) < .03)[:, None], dep, 0)
        dv = np.concatenate([dep, np.ones((len(X), 1))], 1).astype('f4') * v[:, None]
        r = geo.par(lambda sl: (np.exp(D[sl] * (-.5 / (sig * SF[sl]) ** 2)) * A[sl]) @ dv, len(X), 400); X = X + r[:, :3] / np.maximum(r[:, 3:], 1e-6)
    ok = lambda a, b: ((G[a] * S.G[b]).sum(1) > .35) & ((N1[a] * S.N[b]).sum(1) > 0)
    e, d, j = S.signed_distance(X, ok); v = (j >= 0) & (d < .012); R = S if large is None else geo.Surface(large, tgt['T'], Gc, .035, like=S); X[v] = R.P[j[v]]; N1 = N1.copy(); N1[v] = R.N[j[v]]
    say(txt('The two bodies are matched'))
    return dict(Y=Y[v], X=X[v], G=G[v], N=N0[i][v], NX=N1[v])



def same_piece(a, b): return a is b or a['P'].shape == b['P'].shape and np.array_equal(a['P'], b['P'])


def landmarks(src, tgt, say=lambda s: None, small=None):
    """Matching points of two bodies, given piece by piece (top, dwn, glv, sho), kept on disk.
    small: the same chest in a smaller size. Nothing in the flat chest of the game looks towards the underside of a large breast: it is matched with the small one, then every point is given its place on the large one."""
    h = hashlib.md5(b'g2'); [h.update(p[k].tobytes()) for p in (*src, *tgt, *([small] if small else [])) for k in ('P', 'T')]; f = DATA / 'fits' / (h.hexdigest()[:16] + '.npz')
    if not f.exists(): f.parent.mkdir(exist_ok=True); r = fit_bodies(merge(src), merge([small, *tgt[1:]] if small else tgt), say, merge(tgt)['P'] if small else None); config.write_whole(f, lambda o: np.savez(o, **r))
    with np.load(f) as z: return dict(z)


def _on_chest(P):
    """1 on the front of the chest, 0 elsewhere, with a soft edge."""
    ramp = lambda x, a, b: np.clip((x - a) / (b - a), 0, 1); return ramp(P[:, 1], 1.12, 1.17) * ramp(P[:, 1], 1.47, 1.42) * ramp(P[:, 2], .0, .04)


class Field:
    """Continuous deformation of space, derived from the landmarks by moving least squares.
    Near the skin it follows the skin; further away it becomes smoother and smoother."""
    def __init__(self, r): self.__dict__.update({k: r[k] for k in ('Y', 'X', 'G', 'N', 'NX')})

    def distance(self, Q, G):
        """Distance from each point to the landmarks of its body region."""
        A = self.G.astype('f4').T; return geo.par(lambda sl: np.sqrt((geo.d2(Q[sl], self.Y) + np.where(np.asarray(G[sl], 'f4') @ A > .3, 0, .09)).min(1)), len(Q), 1200)

    def __call__(self, Q, G, looseness=1., want_jacobian=False, dist=None):
        Q = np.asarray(Q, float); c = self.Y.mean(0); Y = (self.Y - c).astype('f4'); X = (self.X - self.X.mean(0)).astype('f4'); G = np.asarray(G, 'f4'); Ga = self.G.astype('f4')
        fine = G[:, 5:].max(1) > .5; smin = np.where(fine, .008, .022 - .012 * _on_chest(Q) * np.clip(2 * G[:, 0] - .6, 0, 1))       # breasts come out of a flat chest: a wide average would shrink them
        mono = np.concatenate([np.ones((len(Y), 1)), Y, X, np.einsum('ni,nj->nij', Y, Y).reshape(-1, 9), np.einsum('ni,nj->nij', X, Y).reshape(-1, 9)], 1).astype('f4')
        def f(sl):
            q = (Q[sl] - c).astype('f4'); D = geo.d2(q, Y); A = (G[sl] @ Ga.T).clip(0) ** 2 + 1e-4
            De = np.where(A > .1, D, D + .09); m = np.sqrt(De.min(1)) if dist is None else dist[sl]; u = np.clip((m - .008) / .035, 0, 1); sg = np.sqrt(smin[sl] ** 2 + (m * (.75 + 2.4 * looseness * u)) ** 2)[:, None]
            E = -De / (2 * sg ** 2); K = np.exp(E - E.max(1, keepdims=True)) * A
            M = (K @ mono).astype(float); w = M[:, 0]; my, mx = M[:, 1:4] / w[:, None], M[:, 4:7] / w[:, None]
            C = M[:, 7:16].reshape(-1, 3, 3) / w[:, None, None] - np.einsum('ni,nj->nij', my, my); B = M[:, 16:].reshape(-1, 3, 3) / w[:, None, None] - np.einsum('ni,nj->nij', mx, my)
            t = np.maximum(np.trace(C, axis1=1, axis2=2), 1e-9); k = np.clip(np.trace(B, axis1=1, axis2=2) / t, .35, 1.)
            lam = (.06 * t + 1e-7)[:, None, None]; J = np.linalg.solve(np.transpose(C + lam * np.eye(3), (0, 2, 1)), np.transpose(B + lam * k[:, None, None] * np.eye(3), (0, 2, 1))).transpose(0, 2, 1)
            return mx + np.einsum('nij,nj->ni', J, q - my) + self.X.mean(0), J
        x, J = geo.par(f, len(Q), 400); return (x, J) if want_jacobian else x


# ---------- arched foot (heels): the pose comes from the skin of the shoe, matched by its texture coordinates
def _toe(p): return sum((p['W'][:, k] for k, o in enumerate(p['bone_names']) if o.startswith(('j_asi_e', 'iv_asi'))), np.zeros(len(p['P'])))


def foot_pose(model, skin):
    """Rotations of the foot and toes of a shoe relative to the resting foot, or None if the foot is flat or hidden."""
    q = np.c_[skin['UV'] % 1, (skin['P'][:, 0] > 0) * 9.]; c = np.c_[model['UV'] % 1, (model['P'][:, 0] > 0) * 9.]; d = geo.d2(q, c); j = d.argmin(1); ok = d[np.arange(len(q)), j] < 1e-5; A, B = model['P'][j[ok]], skin['P'][ok]
    if ok.sum() < 60 or np.median(np.linalg.norm(A - B, axis=1)) < .006: return None
    b = _toe(model)[j[ok]]; r = {}
    for c in (0, 1):
        for k, m in (('foot', b < .3), ('toe', b > .7)):
            m = m & ((A[:, 0] > 0) == bool(c)) & (A[:, 1] < .16)
            if m.sum() < 10: return None
            a0, b0 = A[m].mean(0), B[m].mean(0); U, _, V = np.linalg.svd((A[m] - a0).T @ (B[m] - b0)); D = np.diag([1, 1, np.sign(np.linalg.det(U @ V))]); R = (U @ D @ V).T; r[k, c] = (R, b0 - R @ a0)
    return r


def pose_foot(p, pose):
    """The foot p in that pose."""
    P = p['P']; w = np.clip(_toe(p), 0, 1)[:, None]; r = np.zeros_like(P); g = P[:, 0] > 0
    for c in (0, 1): m = g == bool(c); a, e = (P[m] @ R.T + d for R, d in (pose['foot', c], pose['toe', c])); r[m] = a * (1 - w[m]) + e * w[m]
    return r


# ---------- flat foot: at rest, a modded foot often points up a little more than the foot of the game, and a shoe that followed it would leave the ground
def _soles(p, z):
    """Height below the foot, for each 5 mm slice from heel to toe."""
    P = p['P'][p['P'][:, 1] < .06]; k = np.digitize(P[:, 2], z); r = np.full(len(z) + 1, np.inf); np.minimum.at(r, k, P[:, 1]); return r[1:-1]
def flat_foot(new, game):
    """How far to turn the new foot at the ankle, then at the toes, to stand like the foot of the game."""
    P = game['P']; long = np.ptp(P[P[:, 1] < .06][:, 2]); size = float(np.clip(long / .2, 1, 1.6)); z = np.arange(-.25, .3, .005); a, b = _soles(new, z), _soles(game, z); at = (z[1:] + z[:-1]) / 2; ok = np.isfinite(a) & np.isfinite(b); d = np.zeros(len(at)); d[ok] = a[ok] - b[ok]; ok &= np.abs(d) < .03
    k = np.abs(new['P'][:, 1] - .10 * size) < .012 * size; ankle = float(new['P'][k, 2].mean()); toe = new['P'][_toe(new) > .5]
    if not k.any() or len(toe) < 10 or ok.sum() < 8: return None
    base = float(np.quantile(toe[:, 2], .03)); f = ok & (at < base); a = float(np.clip((d[f] * (at[f] - ankle)).sum() / max(((at[f] - ankle) ** 2).sum(), 1e-9), -.3, .3)) if f.any() else 0.
    rest = d - a * (at - ankle); f = ok & (at >= base); start = float(np.median(rest[ok & (np.abs(at - base) < .012)])) if (ok & (np.abs(at - base) < .012)).any() else 0.; b = float(np.clip(((rest[f] - start) * (at[f] - base)).sum() / max(((at[f] - base) ** 2).sum(), 1e-9), -.35, .35)) if f.any() else 0.
    return dict(size=size, ankle=(.09 * size, ankle), base=(float(np.quantile(toe[:, 1], .3)), base), turn=(a, b))


def lay_flat(p, flat):
    """The foot p turned that way; nothing moves above the ankle, where the leg begins."""
    P = np.array(p['P'], float); w = np.clip((.15 * flat['size'] - P[:, 1]) / (.07 * flat['size']), 0, 1); w = w * w * (3 - 2 * w)
    for (y0, z0), angle, k in ((flat['base'], flat['turn'][1], np.clip(_toe(p), 0, 1)), (flat['ankle'], flat['turn'][0], w)): c, s = np.cos(angle * k), np.sin(angle * k); y, z = P[:, 1] - y0, P[:, 2] - z0; P[:, 1], P[:, 2] = y0 + c * y - s * z, z0 + s * y + c * z
    return P
