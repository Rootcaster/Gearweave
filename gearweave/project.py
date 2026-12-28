"""Project: conversion, history, saving and export."""
import copy, functools, hashlib, json, os, re, sys, time, zlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from zipfile import BadZipFile, ZipFile
import numpy as np
from . import config, checks, bodies, game, geo, known_bodies, mdl, opacity, outfit, removals, sizes, tools, trims, toggles
from .pack import Pack
from .outfit import SKIN, Outfit, Shape
from .language import txt


@functools.lru_cache(1)
def code_digest():
    """Identifies the calculations themselves, not the version shown: works from the sources and in the built packages."""
    def read(c): return [c.co_code.hex(), c.co_names, [read(k) if hasattr(k, 'co_code') else sorted(map(repr, k)) if isinstance(k, frozenset) else repr(k) for k in c.co_consts]]
    try: return hashlib.md5(json.dumps([read(m.__spec__.loader.get_code(m.__name__)) for m in (bodies, checks, game, geo, mdl, outfit, tools, trims, sys.modules[__name__])]).encode()).hexdigest()
    except (AttributeError, ImportError, TypeError): return ''       # the version number remains


class Project:
    name = ''       # given by the user to a copy of a project
    def __init__(self, pack, goal=None, say=lambda x: None):
        """pack: see pack.Pack. goal: see goal_for."""
        goal = goal or default_goal(pack.race); self.pack = pack; self.goal = goal; self.shape_list = tuple(self.shape(c) for c in goal['top']); self.choice = dict.fromkeys(pack.options, 0); self.say = say
        if any(e['race'] != pack.race for e in pieces_of(goal)): raise ValueError(txt('This body is not for the same sex as the clothes.'))
        self.T = Outfit(pack, goal, say); self.base = {}; self.edits = []; self.pos = 0; self.cache = {}; self.auto = []; self.file_path = None; self.exam, self.looks = {}, {}; self.setting = [1., 1.]; self.part_names = {p.id: p.title for p in self.T.part_list}; self.exports = []; self.prints = {p: pack.fingerprint(p) for p in self.choice}; self._faces = {}

    def chests(self): return tuple(self.goal['top'])
    def legs(self): return tuple(self.goal['dwn'])
    def shape(self, chest=None, legs=None): l = self.legs(); return Shape(chest or self.chests()[0], (legs or l[0]) if len(l) > 1 else None)
    def home(self, id, shape_name):
        """The shape whose model this part takes: gloves are the same for everyone, trousers follow the legs, a dress follows both."""
        f0 = self.shape_list[0]; pl = id.split(':')[0]; return Shape(shape_name.chest if self.T.follows_chest(id) else f0.chest, self.T.legs_like.get(pl, {}).get(shape_name.legs, f0.legs))
    def scope(self, id, shape_name):
        """Sizes that share the model of this part (or place) with this one: {} when the pack holds a single one for everyone."""
        like = self.T.legs_like.get(id.split(':')[0], {}); r = {}
        if len(self.chests()) > 1 and self.T.follows_chest(id): r['chest'] = [shape_name.chest]
        if len(set(like.values())) > 1: r['legs'] = [l for l in self.legs() if like.get(l) == like.get(shape_name.legs)]
        return r
    def _list_shapes(self):
        """Shapes to compute, simplest first: every chest, every size of legs, then the pairs that a garment depending on both needs."""
        l = self.legs(); f0 = self.shape(); every = [self.shape(c, g) for g in l for c in self.chests()]; need = {self.home(pl, f) for pl in self.choice for f in every} if len(l) > 1 else set()
        self.shape_list = tuple(sorted([f for f in every if f.legs == f0.legs or f in need], key=lambda f: (f.legs != f0.legs) + (f.legs != f0.legs and f.chest != f0.chest)))
    def shown_legs(self): return self.legs() if any(f.legs != self.shape_list[0].legs for f in self.shape_list) else self.legs()[:1]       # nothing to choose when no garment reaches the legs

    # ----- results kept on disk: opening an outfit again, or converting it again with the same choices, does not compute anything
    KEEP = 12

    def _result_file(self, auto_fix):
        """The name holds everything the result depends on: program, mod, choices, bodies, shapes and setting. The language only matters for the sentences about the corrections."""
        used = [e['hash'] for e in (*self.T.bodies.values(), *pieces_of(self.goal))]
        key = [config.VERSION, code_digest(), self.pack.race, sorted(self.prints.items()), used, self.chests(), self.legs(), self.setting, auto_fix and txt('Trying another fabric setting')]
        return config.DATA / 'results' / (hashlib.md5(json.dumps(key, default=str).encode()).hexdigest() + ('.json' if auto_fix else '.npz'))

    def _load_result(self, auto_fix):
        before = self.setting
        try:
            g = self._result_file(True) if auto_fix else None; d = json.loads(g.read_text(encoding='utf-8')) if auto_fix else dict(edits=[], setting=self.setting, auto=[]); edits, auto, self.setting = list(d['edits']), list(d['auto']), list(d['setting']); f = self._result_file(False)
            with open(f, 'rb') as h, np.load(h) as z:
                if len(self.legs()) > 1: self.T.legs_like = json.loads(str(z['legs like'])); self._list_shapes()
                base = {s: {p.id: z[f'{s} {p.id}'] for p in self.T.part_list} for s in self.shape_list}; J = {s: z[f'{s} J'] for s in self.shape_list}; seen = {p.id: z[f'seen {p.id}'] for p in self.T.part_list if f'seen {p.id}' in z}
            if any(base[s][p.id].shape != p.Y.shape for s in base for p in self.T.part_list) or any(len(j) != len(self.T.Y) for j in J.values()): raise ValueError
        except (OSError, ValueError, KeyError, TypeError, EOFError, BadZipFile, zlib.error): self.setting = before; return False
        self.base = base; self.T.J.update(J); self.T.__dict__.setdefault('seen', {}).update(seen); self.edits = edits; self.pos = len(edits); self.auto = auto; self.cache = {}; self.exam, self.looks = {}, {}
        for x in (f, g):
            try: x and os.utime(x)
            except OSError: pass
        return True

    def _save_result(self, start):
        """Positions before the edits, which opening a saved outfit needs too; and, beside, the setting that was kept. start: setting before the conversion (None: the setting was not chosen)."""
        try:
            f = self._result_file(False); f.parent.mkdir(parents=True, exist_ok=True); arrays = {f'{s} J': self.T.J[s] if s in self.T.J else self.T.J[self.shape_list[0]] for s in self.shape_list} | {f'{s} {i}': x for s, l in self.base.items() for i, x in l.items()} | {f'seen {i}': x for i, x in self.T.__dict__.get('seen', {}).items()} | ({'legs like': json.dumps(self.T.legs_like)} if len(self.legs()) > 1 else {}); config.write_whole(f, lambda o: np.savez(o, **arrays))
            if start is not None:
                d = json.dumps(dict(edits=self.edits, setting=self.setting, auto=self.auto, positions=f.name)).encode(); end, self.setting = self.setting, start
                try: g = self._result_file(True)
                finally: self.setting = end
                config.write_whole(g, lambda o: o.write(d))
            for old in sorted(f.parent.glob('*.npz'), key=lambda p: -p.stat().st_mtime)[self.KEEP:]: old.unlink()
            for g in f.parent.glob('*.json'):       # a description goes with its positions
                if not (f.parent / str(json.loads(g.read_text(encoding='utf-8')).get('positions'))).is_file(): g.unlink()
        except (OSError, TypeError, ValueError, KeyError, AttributeError): pass       # only a shortcut: the outfit is ready without it

    # ----- conversion
    def _reshape(self, shape_name, first):
        a, m = self.setting
        if shape_name == first: return self.T.adjust(shape_name, a, m)
        home = {i: self.home(i, shape_name) for i in self.base[first]}; fixes = {i: self.base[h][i] for i, h in home.items() if h != shape_name}
        return self.T.adjust(shape_name, a, m, fixes) if len(fixes) < len(home) else {i: x.copy() for i, x in fixes.items()}

    def convert_all(self, auto_fix=True, progress=lambda share: None):
        if self._load_result(auto_fix): return self
        start = list(self.setting) if auto_fix else None
        if len(self.legs()) > 1: self.say(txt('Comparing the sizes of legs')); self.T.compare_legs([self.shape(legs=l) for l in self.legs()]); self._list_shapes()
        f0 = self.shape_list[0]; self.say(txt('Fitting to the {shape_name} body', shape_name=f0)); self.base = {f0: self._reshape(f0, f0)}; self.edits = []; self.pos = 0; self.cache = {}; self.exam, self.looks = {}, {}; self.auto = []
        for f in self.shape_list[1:]: self.say(txt('Fitting to the {shape_name} body', shape_name=f)); self.T.field(f); self.T.target(f)
        progress(.3); self._other_shapes(); progress(.5)
        if auto_fix: self._choose_setting(); progress(.9)
        self._save_result(start); return self

    def _other_shapes(self):
        f0, *l = self.shape_list; simple = [f for f in l if f0.chest == f.chest or f0.legs == f.legs]
        with ThreadPoolExecutor(2) as run:
            for step in (simple, [f for f in l if f not in simple]): self.base.update(zip(step, run.map(lambda f: self._reshape(f, f0), step)))       # the pairs start from the garments of the others

    def _choose_setting(self):
        """Try other softness settings if the fabric folds on a shape; keep one only if it is clearly better, and worse on none of them."""
        f0 = self.shape_list[0]; shapes = self.shape_list if self.T.per_shape or self.T.legs_like else (f0,); deadline = time.time() + 30; look = lambda f: checks.analyse(self.T, f, self.base[f]); folds = lambda r: any(x.problem_kind == 'fold' for x in r[0]); now = {f: look(f) for f in shapes}
        if not any(map(folds, now.values())): return
        for r in ([1.8, 1.], [.4, 1.]):
            if time.time() > deadline: break
            self.say(txt('Trying another fabric setting')); before = self.setting, self.base, dict(self.T.J); self.setting = r; self.base = {f0: self._reshape(f0, f0)}; new = {f0: look(f0)}
            if new[f0][1] < (.85 * now[f0][1] if folds(now[f0]) else now[f0][1] + .15):       # the first shape alone rules out most settings
                self._other_shapes(); new.update({f: look(f) for f in shapes[1:]})
                if all(new[f][1] < now[f][1] + .15 for f in shapes) and sum(v for _, v in new.values()) < .85 * sum(v for _, v in now.values()): now = new; self.auto = [txt('I picked the softness setting that gives the smoothest fabric.')]; continue
            self.setting, self.base, J = before; self.T.J.clear(); self.T.J.update(J)

    # ----- history
    def replay(self, shape_name, X, op): return sizes.apply(self, shape_name, X, op)
    def state(self, shape_name=None, pos=None):
        """Positions after the first edits. The pack holds one model per garment and size it depends on: every shape shows those very models."""
        f = shape_name or self.shape_list[0]; n = self.pos if pos is None else pos
        if (f, n) in self.cache: return self.cache[f, n]
        home = {i: self.home(i, f) for i in self.base[self.shape_list[0]]}; others = {h for h in home.values() if h != f}
        def put_back(X, j): S = {h: self.state(h, j) for h in others}; return {i: X[i] if h == f else S[h][i] for i, h in home.items()}
        if f not in home.values(): k = n; X = None       # nothing of its own: made of the garments of the others
        else: k = max((j for g, j in self.cache if g == f and j < n), default=0); X = self.cache.get((f, k), self.base.get(f))
        for j in range(k, n + 1):
            if j > k: X = self.replay(f, X, self.edits[j - 1])
            X = put_back(X, j); self.cache[f, j] = X
            for q in [q for q in self.cache if q[0] == f and q[1] < j - 12]: del self.cache[q]
        return X
    def _forget(self):
        """Drop results that belong to edits that no longer exist."""
        for c in (self.cache, self.exam, self.looks):
            for k in [k for k in c if k[1] > self.pos]: del c[k]
    def add_edit(self, *ops):
        self._forget(); self.edits = self.edits[:self.pos] + [dict(o) for o in ops]; self.pos = len(self.edits)
    def faces(self, p):
        """Triangles of a part that are still there: one boolean each."""
        k = p.id, self.pos
        if k not in self._faces or self._faces[k][0] != removals.made(self.edits[:self.pos], p.id): self._faces[k] = removals.made(self.edits[:self.pos], p.id), removals.remaining(p, self.edits[:self.pos])
        return self._faces[k][1]
    def seen_faces(self, p):
        """Same, without the pieces that the game hides on the chosen variant of the garment."""
        return self.faces(p) & toggles.visible(p, self.pack.mask(p.place))
    def lightened(self, place): return any(p.place == place and not self.faces(p).all() for p in self.T.part_list)
    def frozen(self):
        """The outfit with its edits as they are now, for a computation that goes on while the user makes other ones."""
        self.__dict__.setdefault('skins_made', {}); r = copy.copy(self); r.edits = list(self.edits); r._faces = {}; return r
    def undo(self):
        if self.pos: self.pos -= 1; return True
    def redo(self):
        if self.pos < len(self.edits): self.pos += 1; return True
    def check(self, shape_name=None):
        f = shape_name or self.shape_list[0]; k = (f, self.pos)
        if k not in self.exam:
            self.exam[k] = checks.analyse(self.T, f, self.state(f))
            for q in [q for q in self.exam if abs(q[1] - self.pos) > 12]: del self.exam[q]
        return self.exam[k]
    def look(self, shape_name=None, shown=None):
        """Problems with what the options of the mod show now (toggles.shown), for the user. The corrections go by check: the pack keeps every piece."""
        f = shape_name or self.shape_list[0]
        k = (f, self.pos, shown and shown.key)
        if k not in self.looks:
            X = self.state(f); self.looks[k] = checks.only_visible(self.T, X, checks.analyse(self.T, f, X, shown=shown)[0] if shown else self.check(f)[0], shown)
            for q in list(self.looks)[:-24]: del self.looks[q]
        return self.looks[k]
    def known(self, shape_name, shown=None):
        """Problems of a shape if they were already computed for the current state and options, otherwise None."""
        return self.looks.get((shape_name, self.pos, shown and shown.key))

    # ----- saving: the pack path and the list of edits are enough to redo everything
    def save_project(self, file_path=None):
        config.PROJECTS.mkdir(parents=True, exist_ok=True)
        if file_path or not self.file_path:
            b = re.sub(r'[^\w +-]+', ' ', self.pack.title).strip()[:60] or 'outfit'; f = Path(file_path) if file_path else config.PROJECTS / f'{b}.json'; n = 2
            while not file_path and f.exists(): f = config.PROJECTS / f'{b} {n}.json'; n += 1
            self.file_path = f
        sizes.keep_former(self.file_path, self.edits); d = dict(version=config.VERSION, format=sizes.format_of(self.edits), title=self.pack.title, name=self.name, clothes=self.pack.clothes, race=self.pack.race, prints=self.prints, goal=goal_names(self.goal), setting=self.setting, edits=self.edits[:self.pos], redo=self.edits[self.pos:], auto=self.auto, part_names={p.id: self.part_names[p.id] for p in self.T.part_list if self.part_names[p.id] != p.title}, exports=self.exports, date=time.strftime('%Y-%m-%d %H:%M'))
        config.write_whole(self.file_path, lambda o: o.write(json.dumps(d, ensure_ascii=False).encode())); return self.file_path

    @classmethod
    def open_project(c, file_path, say=lambda x: None):
        d = json.loads(Path(file_path).read_text(encoding='utf-8')); sizes.check_format(d)
        s = c(Pack(d['clothes'], d['race']), goal_from(d['goal']), say)
        if s.prints != d['prints']: raise ValueError(txt('The game has changed this garment since the conversion. Convert it again from the home page.'))
        s.setting = d['setting']; s.convert_all(False); s.edits = d['edits'] + d.get('redo', []); s.pos = len(d['edits']); s.auto = d['auto']; s.exports = d.get('exports', []); s.file_path = Path(file_path); s.name = d.get('name', '')
        s.part_names.update({k: v for k, v in d['part_names'].items() if k in s.part_names}); return s

    def body_name(self):
        """The new body in a few words, for names and descriptions."""
        f = next(iter(self.goal['top'].values()))['family']
        return f if len(self.goal['top']) > 1 else f + ' ' + next(iter(self.goal['top']))

    # ----- export
    def export_pack(self, dest):
        M = {}; high = {}
        for pl in self.choice:
            made = {}; M[pl] = {}
            for f in (self.shape(c, l) for c in self.chests() for l in self.legs()):
                h = self.home(pl, f); chest = f.chest if len(self.chests()) > 1 and self.T.follows_chest(pl) else None; legs = f.legs if len(set(self.T.legs_like.get(pl, {}).values())) > 1 else None
                if h not in made:
                    made[h] = model(self, pl, h)
                    if pl == 'top' and (b := for_highlander(self, h, made[h])): high[id(made[h])] = b
                M[pl][Shape(self.chests()[0] if chest is legs is None else chest, legs)] = made[h]
        n = [tools.describe(o, self.part_names) for o in self.edits[:self.pos]]; r = self.pack.write_data(dest, M, config.VERSION, self.body_name(), txt('Clothes: {items_list}', items_list=', '.join(e['name'] for e in self.pack.clothes)) + ('\n' + txt('Adjustments: {items_list}', items_list='; '.join(n)) if n else ''), high)
        self.exports.append(str(Path(r).absolute())); return r


def goal_for(family, chests=None, dwn=None, glv=None, sho=None, cat=None):
    """Target body: a family, then its pieces by title. chests, dwn: lists of titles (the usual one if absent)."""
    cat = cat or bodies.Catalogue(); dwn = [dwn] if isinstance(dwn, str) else dwn
    if family not in cat.families(): raise ValueError(txt('This body is not installed: {name}', name=family))
    def find(place, title):
        if not title: return cat.usual(place, family, chest=(chests or [''])[0] if place != 'top' else '')
        l = cat.offers(place, family); e = next((e for e in l if e['title'].lower() == title.lower()), None)
        if e is None: raise ValueError(txt('“{name}” does not exist. Choices: {items_list}', name=title, items_list=', '.join(e['title'] for e in l)))
        return e
    return dict(top={e['title']: e for e in (find('top', t) for t in chests or [None])}, dwn={e['title']: e for e in (find('dwn', t) for t in dwn or [None])}, glv=find('glv', glv), sho=find('sho', sho))
def default_goal(race):
    c = bodies.Catalogue(); l = c.families(race)
    if not l: raise ValueError(txt('No body for this sex is installed.'))
    return goal_for(l[0], cat=c)
def pieces_of(goal): return *goal['top'].values(), *goal['dwn'].values(), goal['glv'], goal['sho']
def goal_names(goal): short = lambda e: [e['hash'], e['family'], e['title']]; return {p: {k: short(e) for k, e in goal[p].items()} for p in ('top', 'dwn')} | {p: short(goal[p]) for p in ('glv', 'sho')}
def goal_from(d):
    """The same target as in a saved outfit, even if the bodies were read again since."""
    c = bodies.Catalogue()
    def find(place, k):
        l = c.targets(place); e = next((e for e in c.f if e['place'] == place and e['hash'] == k[0]), None) or next((e for e in l if [e['family'], e['title']] == k[1:]), None)
        if e is None: raise ValueError(txt('This body is not installed: {name}', name=f'{k[1]} {k[2]}'))
        return e
    legs = d['dwn'] if isinstance(d['dwn'], dict) else {d['dwn'][2]: d['dwn']}       # outfits saved when there was only one size of legs
    return dict(top={n: find('top', k) for n, k in d['top'].items()}, dwn={n: find('dwn', k) for n, k in legs.items()}, **{p: find(p, d[p]) for p in ('glv', 'sho')})


def created_packs(d):
    """Packs created from a saved outfit that still exist. Only files written by Gearweave."""
    r = []
    for f in dict.fromkeys(d.get('exports') or []):
        try:
            with ZipFile(f) as z:
                if any(n.startswith(('gearweave/',)) for n in z.namelist()): r.append(Path(f))
        except (OSError, BadZipFile): pass
    return r
def forget(file_path):
    """Take an outfit off the list. Its corrections are kept aside, in a folder that is not listed."""
    f = Path(file_path); d = f.parent / 'removed'; d.mkdir(exist_ok=True); t = d / f.name; n = 2
    while t.exists(): t = d / f'{f.stem} {n}.json'; n += 1
    f.rename(t); return t
def forget_packs(file_path, gone):
    f = Path(file_path); d = json.loads(f.read_text(encoding='utf-8')); gone = {str(g) for g in gone}; d['exports'] = [e for e in d.get('exports') or [] if e not in gone]; m = f.stat(); t = f.with_suffix('.tmp'); t.write_text(json.dumps(d, ensure_ascii=False), encoding='utf-8'); os.utime(t, (m.st_atime, m.st_mtime)); t.replace(f)       # same date: the list keeps its order


def _rotate(m, X, Y, T, entry_path):
    """The author's normals and tangents, rotated like the surface."""
    a, b = geo.normals_of(Y, T, entry_path), geo.normals_of(X, T, entry_path); v = np.cross(a, b); c = (a * b).sum(1); k = 1 / np.maximum(1 + c, .05)
    def r(n): return geo.unit(n * c[:, None] + np.cross(v, n) + v * ((v * n).sum(1) * k)[:, None])
    return r


def model(s, place, shape_name):
    """Rebuild a model: what is left of the fabric on the new body, and the skin of the new body instead of the one of the game."""
    T, X = s.T, s.state(shape_name); ms, info = T.raw_models[place]; out = []; bb = dict(info['bonebb']); weights = {}
    pr = {id(m): (p, k) for p in T.part_list if p.place == place for m, k in zip(p.ms, p.starts)}
    for m in ms:
        if id(m) not in pr: continue
        p, k = pr[id(m)]; q = slice(k, k + m.vc); x = X[p.id]; n = m.copy()
        if np.abs(x - p.Y).max() > 1e-6:
            tr = _rot.get(p.id) or _rotate(m, x, p.Y, p.T, p.fabric.w); _rot[p.id] = tr; n.set(0, x[q])
            def turned(v): z = np.zeros((len(p.Y), 3)); z[q] = v; return tr(z)[q]
            _directions(n, m, turned)
        if p.id not in weights: weights[p.id] = _follow_body(T, p, shape_name, x)
        if weights[p.id] is not None: names, W = weights[p.id]; n.set_weights(names, W[q])
        kept = s.faces(p)[(at := faces_before(p, m)):at + len(m.tris)]
        if not kept.any(): continue
        if not kept.all(): n.keep_tris(kept); n = mdl.compact(n)
        out.append(n)
    _rot.clear()
    out += _new_skin(s, place, shape_name, X, bb)
    if not out: raise ValueError(txt('Nothing is left of this garment. Undo a removal, or leave the garment out of the outfit.'))
    return mdl.write(out, bb)


def for_highlander(s, shape_name, b):
    """The same top for Highlander men, edits included: reshaped as the game does, then moved like the skin of the body, whose author made it for them too. None if the body has no such model."""
    piece = s.T.piece('top', shape_name); race = known_bodies.HIGH.get(s.pack.race); own = race and s.T.cat.high_model(piece)
    if not own: return None
    join = lambda ms: np.concatenate([m.P for m in bodies.skin_meshes(ms)]); A, B = join(game.reshaped(mdl.read(s.T.cat.raw_model(piece))[0], race)), join(mdl.read(own)[0]); D = B - A; ms, info = mdl.read(b); r = []; ms = [m for m in ms if m.vc]
    for m in game.reshaped(ms, race):
        P = m.P; V = np.zeros_like(P)
        for i in range(0, len(P), 2000): d = geo.d2(P[i:i + 2000], A); k = np.argpartition(d, 6, 1)[:, :6]; d = np.take_along_axis(d, k, 1); w = 1 / (d + 1e-7); V[i:i + 2000] = (w[..., None] * D[k]).sum(1) / w.sum(1, keepdims=True) * np.exp(-d.min(1) / .08 ** 2)[:, None]       # far from the skin, only what the game does
        _turn(m, m.copy(), P, P + V, m.tris, geo.weld_vertices(P)); m.mat = re.sub(r'mt_c0101(b0001_)', rf'mt_c{race}\1', m.mat); r.append(m)
    _keep_under(r, [m.P for m in ms]); return mdl.write(r, info['bonebb'])


def _keep_under(ms, before, gap=.0008, reach=.012):
    """Skin that was below the fabric stays below it, middle of the triangles included: a coarse triangle of fabric cuts through a rounder body."""
    skin = {id(m) for m in bodies.skin_meshes(ms)}; cloth = [(m, P) for m, P in zip(ms, before) if id(m) not in skin and len(m.tris)]
    if not cloth: return
    P0 = np.concatenate([P for _, P in cloth]); P1 = np.concatenate([m.P for m, _ in cloth]); n = np.cumsum([0] + [len(P) for _, P in cloth]); F = np.concatenate([m.tris + k for (m, _), k in zip(cloth, n)]); f0, f1 = (geo.unit(np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]])) for P in (P0, P1))
    for m, old in zip(ms, before):
        if id(m) not in skin or not len(m.tris): continue
        T = m.tris; w = geo.weld_vertices(old); N0, N1 = geo.normals_of(old, T, w), geo.normals_of(m.P, T, w); bar = np.array([(a, b, 5 - a - b) for a in range(6) for b in range(6 - a)]) / 5; at = lambda V: np.einsum('sk,nkc->nsc', bar, V[T]).reshape(-1, 3)
        Q0, M0, M1 = at(old), geo.unit(at(N0)), geo.unit(at(N1)); i, j, _, e = geo.on_faces(Q0, P0, F, lambda a, t: (M0[a] * f0[t]).sum(1) > .3, reach); below = np.unique(i[e < 0]); room = np.full(len(Q0), gap); room[i] = np.minimum(gap, -e); P = m.P.copy()
        if not len(below): continue
        for _ in range(6):
            i, _, _, e = geo.on_faces(at(P)[below], P1, F, lambda a, t: (M1[below[a]] * f1[t]).sum(1) > .3, reach); short = e + room[below[i]]; k = short > 1e-5
            if not k.any(): break
            back = np.zeros(w.max() + 1); c = T[below[i[k]] // len(bar)]; use = bar[below[i[k]] % len(bar)] > 0; np.maximum.at(back, w[c][use], np.repeat(short[k], use.sum(1))); P -= N1 * back[w][:, None]
        m.set(0, P)


def faces_before(p, m): return next(sum(len(o.tris) for o in p.ms[:i]) for i, o in enumerate(p.ms) if o is m)


def _directions(n, m, turned):
    """Normals and tangents of a mesh, turned like its surface."""
    if m.el(3): n.set(3, turned(m.get(3)[:, :3]))
    for u in (5, 6):
        if m.el(u): e = m.get(u); n.set(u, np.c_[turned(e[:, :3] * 2 - 1) * .5 + .5, e[:, 3]] if m.el(u)[2] in (8,) else np.c_[turned(e[:, :3]), e[:, 3:]])
def _turn(n, m, before, after, T, weld): n.set(0, after); _directions(n, m, _rotate(m, after, before, T, weld))


def skin_view(s, shape_name, X, tuck=True):
    """Skin of the result, as in the created pack: points and triangles."""
    T = s.T
    P = []; F = []; n = 0; whole = T.goal_pieces(shape_name)
    for pl in s.choice:
        for m in bodies.skin_meshes(_new_skin(s, pl, shape_name, X, {}, True)): P.append(m.P); F.append(m.tris + n); n += m.vc
    for j, pl in enumerate(bodies.PLACES):
        if pl not in s.choice and not _carried(T, j): P.append(whole[j]['P']); F.append(whole[j]['T'] + n); n += len(P[-1])
    return (np.concatenate(P), np.concatenate(F)) if P else (np.zeros((0, 3)), np.zeros((0, 3), int))
def _carried(T, j):
    """Is this piece of the body already part of another garment, as the legs in a dress?"""
    if any(bodies.PLACES[j] in v for v in T.covers.values()): return True
    kept = T.__dict__.setdefault('carried', {})
    if j not in kept: q = T.pieces[j]['P'][::9]; l = [k['P'] for k in T.skins.values() if k is not None]; kept[j] = bool(l) and float((geo.Grid(np.concatenate(l), .02).closest(q)[1] < .008).mean()) > .4
    return kept[j]


def _now(s, X, place, shape_name):
    """What is computed once for one state of the outfit: the screen and the export need the same surfaces and the same skin."""
    h = hashlib.blake2b(repr(sorted(sizes.hiding(s, place, shape_name))).encode())
    for p in s.T.part_list: h.update(np.ascontiguousarray(X[p.id]).tobytes()); h.update(s.faces(p).tobytes())
    kept = s.__dict__.setdefault('skins_made', {}); k = h.digest(); kept[k] = kept.pop(k, None) or {}
    for q in list(kept)[:-6]: del kept[q]
    return kept[k]
def _new_skin(s, place, shape_name, X, bb, quick=False):
    now = _now(s, X, place, shape_name); k = 'skin', place, shape_name, quick
    if k not in now: b = {}; r = _make_skin(s, place, shape_name, X, b, quick, now); now[k] = r, b
    bb |= now[k][1]; return [m.copy() for m in now[k][0]]
def _make_skin(s, place, shape_name, X, bb, quick, now):
    """Skin of the new body, without what the game had removed under the fabric; it comes back where a piece was taken off. quick: for the preview, leaves the skin nobody can see anyway."""
    T = s.T; skin = T.skins[place]; lighter = s.lightened(place)
    if skin is None and not lighter: return []
    Sp = geo.Surface(skin['P'], skin['T'], None, .03) if skin is not None else None; fabric = _covered(s, X, place, shape_name, now); out = []
    for j, pl in enumerate(bodies.PLACES):
        if pl != place:           # a dress may also carry the legs, trousers may carry the feet
            if pl in s.choice or not (lighter and pl in T.covers[place] or Sp is not None and (Sp.g.closest(T.pieces[j]['P'][::7])[1] < .004).mean() >= .3): continue
        b, i2 = mdl.read(T.cat.raw_model(T.piece(pl, shape_name))); bb |= i2['bonebb']; goal = T.goal_pieces(shape_name)[j]; a = 0
        layers = bodies.skin_meshes(b); more = T.cat.more_skin(T.piece(pl, shape_name)); hair = [] if quick else bodies.fur(b)       # the preview does not show it
        for k, m in enumerate([*layers, *more, *hair]):
            m = m.copy(); m.keys, m.base, m.delta = [], m.base[:0], m.delta[:0]; P = goal['P'][a:a + m.vc] if k < len(layers) else m.P if pl != 'sho' or not (T.pose or T.flat) else T.stand(dict(P=m.P, W=m.weights(), bone_names=m.bones)); a += m.vc; o = m.P
            if np.abs(P - o).max() > 1e-6: _turn(m, m.copy(), o, P, m.tris, geo.weld_vertices(o))
            a2, sunk = _missing(s, place, shape_name, (pl, k), m, Sp); m.set(0, _sunk(m.P, m.tris, sunk)); m.set(0, _tuck(s, X, place, m.P, m.tris)); m.set(0, m.P if quick else _room_for_bust(s, X, place, shape_name, m)); c, front = _cache(s, shape_name, m, a2, fabric, quick, lighter, len(layers) <= k < len(layers) + len(more)); rim = front[m.tris].any(1); kept = np.flatnonzero(rim); rim[kept[_in_an_opening(m.P, m.N, m.tris[kept], fabric[0])]] = False       # no rim of skin in front of the fabric, but no hole in a neckline or above a belt
            if k >= len(layers) + len(more) and fabric[3] is not None:       # hair stands off the skin and would come out of the fabric that covers it
                if not hasattr(fabric[3], 'close'): fabric[3].close = geo.Grid(geo.scatter(fabric[3].triangles, .006), .03)
                i, _ = fabric[3].close.closest(m.P); v = fabric[3].close.P[np.maximum(i, 0)] - m.P; z = (v * m.N).sum(1); rim |= ((i >= 0) & (np.abs(z) < .025) & (np.linalg.norm(v - z[:, None] * m.N, axis=1) < .010))[m.tris].any(1)
            m.keep_tris(~(c[m.tris].all(1) & ~front[m.tris].any(1) | rim))
            if len(m.tris): out.append(mdl.compact(m))
    return out


def _weights_at(p, S, Q, G, names):
    """Bone weights of a body just below points Q (one column per name), and the distance to it."""
    i, d = S.g.closest(Q, lambda a, b: (G[a] * S.G[b]).sum(1) > .15); j = np.maximum(i, 0); C = np.einsum('nk,nkc->nc', S.B[j], p['W'][S.I[j]]); r = np.zeros((len(Q), len(names)))
    for q, b in enumerate(p['bone_names']): r[:, names.index(b)] += C[:, q]
    return r, np.where(i < 0, np.inf, d)


def _skin_weights(T, m, P, shape_name):
    """The author's weights, corrected by what changes between the two bodies at the same spot. None: nothing changes."""
    a, b = T.src, T.target_whole(shape_name)
    if a['P'].shape == b['P'].shape and a['W'].shape == b['W'].shape and np.abs(a['W'] - b['W']).max() < .004: return None
    names = sorted({*m.bones, *a['bone_names'], *b['bone_names']}); own = m.weights(names); G = bodies.regions(own, names)
    if bodies.BARE.search(m.mat):
        def at(p): I, B, ok = bodies.Flat.of(p)(m.UV, m.P[:, 0]); w = np.zeros((m.vc, len(names))); w[:, [names.index(n) for n in p['bone_names']]] = np.einsum('nk,nkc->nc', B, p['W'][I]); return w, ok
        (A, k), (B, l) = at(a), at(b); ok = k & l
    else:
        if not hasattr(T, 'whole_surface'): T.whole_surface = {}
        if shape_name not in T.whole_surface: T.whole_surface[shape_name] = geo.Surface(b['P'], b['T'], bodies.neighbour_regions(bodies.regions(b['W'], b['bone_names'])))
        (A, d), (B, e) = _weights_at(a, T.Ssrc, m.P, G, names), _weights_at(b, T.whole_surface[shape_name], P, G, names); ok = (d < .02) & (e < .02)
    return _settled(names, own, (B - A) * ok[:, None])


def _settled(names, own, change):
    if np.abs(change).max(initial=0) < .01: return None
    W = np.maximum(own + change, 0); W[W < .004] = 0; return names, W / np.maximum(W.sum(1, keepdims=True), 1e-9)


BODY = re.compile(r'(j|iv|ya)_(kosi|sebo|c_mune|mune|kubi|sako|ude|asi|shiri|fukubu|daitai|nitoukin|heso|hara|koshi)(_|$)|n_(hkata|hhiji)_')
def _follow_body(T, p, shape_name, x):
    """Bone weights of the fabric: those of the author, plus what changes between the two skins just below. Otherwise skin and fabric part as soon as the character breathes.
    None: nothing changes. Away from the skin, and for skirt bones, the author's weights are kept."""
    c, S = T.target(shape_name); names = sorted({*p.bone_weights, *T.src['bone_names'], *c['bone_names']}); own = np.stack([p.bone_weights.get(b, np.zeros(len(x))) for b in names], 1)
    A, d0 = _weights_at(T.src, T.Ssrc, p.Y, p.G, names); B, d1 = _weights_at(c, S, x, p.G, names); free = np.array([bool(BODY.match(b)) for b in names]); f = p.fabric
    k = np.clip((.030 - np.maximum(d0, d1)) / .022, 0, 1); k = k * k * (3 - 2 * k) * (1 - np.clip(p.G[:, 5] + p.G[:, 6], 0, 1)) * own[:, free].sum(1); k = f.smooth_out(f.average(k), 3)[f.w]       # full up to 8 mm from the skin, none beyond 30 mm; a shoe does not follow each toe
    V = np.where(np.isfinite(np.maximum(d0, d1))[:, None], B - A, 0) * free * k[:, None]; chest = np.array(['mune' in b for b in names])
    if chest.any(): V = _follow_chest(own, V, B, d1, chest, free)
    V = f.smooth_out(f.average(V), 3)[f.w]; r = p.rigid[f.lab][f.w]
    if r.any(): l = f.lab[f.w]; n = np.maximum(np.bincount(l), 1); V[r] = np.stack([np.bincount(l, V[:, q]) for q in range(V.shape[1])], 1)[l[r]] / n[l[r]][:, None]       # buckles and beads move as one block
    return _settled(names, own, V)


BUST = 1.08, 1.20, 1.184       # largest bust the game offers: size along the three axes of the chest bones
def _largest_bust(P, names, W):
    """Points once the player has picked the largest bust. names, W: bones and weights of the points."""
    bones, rest = bodies.rest_of(game.WOMEN); R = P.copy()
    for c in ('_l', '_r'):
        w = W[:, [k for k, n in enumerate(names) if 'mune' in n and n.endswith(c)]].sum(1); M = rest[bones.index('j_mune' + c)]; A = M[:3, :3]; R += w[:, None] * ((P - M[:3, 3]) @ (A @ np.diag(BUST) @ np.linalg.inv(A) - np.eye(3)).T)
    return R


def _room_for_bust(s, X, place, shape_name, m):
    """Skin positions once what would go through the fabric with the largest bust is pushed below it: between the corners of a large triangle the breast bulges more than the fabric."""
    W = m.weights()
    if s.T.men or not W[:, [k for k, n in enumerate(m.bones) if 'mune' in n]].any(): return m.P
    Y = {}
    for p in s.T.part_list:
        if p.place != place: Y[p.id] = X[p.id]; continue
        r = _follow_body(s.T, p, shape_name, X[p.id]) or (list(p.bone_weights), np.stack(list(p.bone_weights.values()), 1)); Y[p.id] = _largest_bust(X[p.id], *r)
    P = _largest_bust(m.P, m.bones, W); return m.P + _tuck(s, Y, place, P, m.tris) - P


def _follow_chest(own, V, B, d, chest, free):
    """The same change of weights V, except that fabric close to the breast moves exactly like it. The author fitted it on the flat chest of a man, where it often hung far away: only its distance d to the new skin counts.
    Otherwise the breast comes out of the fabric as soon as it moves, or when the player picks a larger bust. free: bones of the body; skirts, capes and hair keep the author's weights. B: weights of the skin."""
    k = np.clip((.030 - d) / .014, 0, 1); k = (k * k * (3 - 2 * k))[:, None]; W = np.maximum(own + V, 0); total = np.maximum((own + V)[:, free].sum(1, keepdims=True), 0); C = (1 - k) * W * chest + k * B * chest * total; rest = W * (free & ~chest)
    return np.where(free, C + rest * (total - C.sum(1, keepdims=True)) / np.maximum(rest.sum(1, keepdims=True), 1e-9) - own, V)


_rot = {}
def _shown_fabric(s, X, place, least=0.):
    """Fabric of the pieces that the mod shows by default. least: leave out the beads and buckles smaller than this (m2)."""
    tris = []; Y = []; n = 0
    for p in s.T.part_list:
        if p.place == place: tris.append(p.T[s.seen_faces(p) & (p.area_of_pieces()[p.fabric.lab[p.fabric.w[p.T[:, 0]]]] >= least)] + n); Y.append(X[p.id]); n += len(p.Y)
    return (np.concatenate(Y), np.concatenate(tris)) if tris else (np.zeros((0, 3)), np.zeros((0, 3), int))


def _tuck(s, X, place, P, T):
    """Skin positions once the small bumps that go through the fabric (tip of the chest) are pushed just below it. Only the pieces that the mod shows by default count: a piece that is off at first must not leave its mark on bare skin."""
    big = s.pack.race == game.BIG; Y, tris = _shown_fabric(s, X, place, .02 if big else 0.); deep = .030 if big else .012       # the pectorals of the big men come far through a breastplate made of a few large triangles
    if not len(tris): return P
    t = geo.Fabric(P, T); N = geo.unit(t.smooth_out(t.average(geo.normals_of(P, T, t.w)), 6)); Q = t.average(P); start = Q.copy(); base = t.smooth_out(start, 12)       # normals of the chest, not of the tip itself
    size = np.linalg.norm(Y[tris] - np.roll(Y[tris], 1, 1), axis=2).max(1); _, d = geo.Grid(Q, .03).closest(Y[tris].mean(1)); tris = tris[d < np.minimum(.012 + .6 * size, .03)]
    if not len(tris): return P
    F = Y[tris]; n = np.cross(F[:, 1] - F[:, 0], F[:, 2] - F[:, 0]); area = (n * n).sum(1); B = np.array([(a, b, 6 - a - b) for a in range(7) for b in range(7 - a)]) / 6; g = geo.Grid(np.einsum('sk,nkc->nsc', B, F).reshape(-1, 3), deep); f0 = geo.unit(n); todo = np.arange(len(Q))
    for turn in range(8):
        at = (Q if turn % 2 == 0 else base)[todo]; M = N[todo]       # the tip itself, then the place it stands on
        i, _ = g.closest(at + .001 * M); j = np.maximum(i, 0) // len(B); f = f0[j] * np.where((f0[j] * M).sum(1) < 0, -1., 1.)[:, None]; e = ((Q[todo] - F[j, 0]) * f).sum(1); q = at - ((at - F[j, 0]) * f).sum(1)[:, None] * f
        inside = np.min([(np.cross(F[j, b] - F[j, a], q - F[j, a]) * n[j]).sum(1) for a, b in ((0, 1), (1, 2), (2, 0))], 0) > -.2 * area[j]; k = (i >= 0) & inside & (e > -.0006) & (e < deep) & ((f * M).sum(1) > .4) & (np.linalg.norm(Q[todo] - at, axis=1) < deep)
        Q[todo[k]] -= ((e + .001)[:, None] * f)[k]
        if turn == 0: todo = np.flatnonzero(t.neighbours(t.neighbours(k.astype(float)) + k) + k > 0)       # only around what sticks out
        if not len(todo): break
    U = t.w[T]; U = U[(U[:, 0] != U[:, 1]) & (U[:, 1] != U[:, 2]) & (U[:, 2] != U[:, 0])]; U = U[np.linalg.norm(Q[U] - np.roll(Q[U], 1, 1), axis=2).max(1) > .006]; C = np.array([(a, b, 5 - a - b) for a in range(6) for b in range(6 - a)]) / 5
    for turn in range(4):       # a large triangle of skin may still come out between its corners
        if not len(U): break
        at = np.einsum('sk,nkc->nsc', C, Q[U]).reshape(-1, 3); M = np.repeat(geo.unit(N[U].sum(1)), len(C), 0); i, _ = g.closest(at); j = np.maximum(i, 0) // len(B); f = f0[j] * np.where((f0[j] * M).sum(1) < 0, -1., 1.)[:, None]; e = ((at - F[j, 0]) * f).sum(1); q = at - e[:, None] * f
        inside = np.min([(np.cross(F[j, b] - F[j, a], q - F[j, a]) * n[j]).sum(1) for a, b in ((0, 1), (1, 2), (2, 0))], 0) > -.05 * area[j]; e = np.where((i >= 0) & inside & (e > -.0003) & (e < .006) & ((f * M).sum(1) > .4), e + .0006, 0).reshape(len(U), -1).max(1); U, e = U[e > 0], e[e > 0]; down = np.zeros(len(Q)); np.maximum.at(down, U.ravel(), np.repeat(e, 3)); Q -= down[:, None] * N
    v = Q - start; long = np.linalg.norm(v, axis=1) > deep + .008; v[long] = 0; return P + v[t.w]


def _covered(s, X, place, shape_name, now):
    """Surface of the fabric, of the fabric that hides the skin for sure (chosen with "Hide the skin below", or opaque and in the same model), of the fabric before anything was taken off, and of the large pieces that are left (more than 50 cm²: a button does not hide the skin)."""
    P = s.T.part_list; at = np.cumsum([0] + [len(p.Y) for p in P]); Y = np.concatenate([X[p.id] for p in P])
    def surface(name, some):
        """some: one mask of triangles per part."""
        if name not in now: t = np.concatenate([p.T[m] + k for p, m, k in zip(P, some(), at)]); now[name] = geo.Surface(Y, t, None, .02) if len(t) else None
        return now[name]
    force = sizes.hiding(s, place, shape_name)
    def opaque():
        for p in P:
            if p.place == place and not hasattr(p, 'opaque'): p.opaque = opacity.opaque(s.pack, p)
        return [s.faces(p) if p.id in force else s.faces(p) & p.opaque if p.place == place else np.zeros(len(p.T), bool) for p in P]
    whole = surface('whole', lambda: [s.faces(p) for p in P]); sure = surface(('sure', place), opaque)
    if not s.lightened(place): return whole, sure, whole, whole
    return whole, sure, surface('before', lambda: [np.ones(len(p.T), bool) for p in P]), surface('large', lambda: [s.faces(p) & (p.area_of_pieces()[p.fabric.lab[p.fabric.w[p.T[:, 0]]]] > .005) for p in P])


def _missing(s, place, shape_name, k, m, Sp):
    """How far each point of the new skin is from the skin of the garment, brought back to the body of the game; and how deep the game had sunk the skin there, as an ankle narrowed to fit in a boot. Kept: the edits change nothing to it."""
    C = s.T.field(shape_name); kept = C.__dict__.setdefault('missing', {}); k = place, *k
    if Sp is None: return np.full(m.vc, .1), np.zeros(m.vc)
    if k not in kept:
        G = bodies.regions(m.weights(), m.bones); d = geo.d2(m.P, C.X) + np.where(G.astype('f4') @ C.G.astype('f4').T > .3, 0, .09); n = np.argpartition(d, 4, 1)[:, :4]; w = 1 / (np.take_along_axis(d, n, 1) + 1e-6); w /= w.sum(1, keepdims=True); Q = (w[..., None] * C.Y[n]).sum(1); i, d = Sp.g.closest(Q); v = Sp.P[np.maximum(i, 0)] - Q; z = (v * m.N).sum(1); aside = np.linalg.norm(v - z[:, None] * m.N, axis=1)
        under = (i >= 0) & (z < -.0015) & (aside < .008) & ((Sp.N[np.maximum(i, 0)] * m.N).sum(1) > .5); kept[k] = np.where(under, aside, d), np.where(under, -z, 0)
    return kept[k]


def _sunk(P, T, depth):
    """The skin pushed in as deep as the game had done under this garment."""
    if not depth.any(): return P
    t = geo.Fabric(P, T); N = geo.unit(t.smooth_out(t.average(geo.normals_of(P, T, t.w)), 3)); return P - (t.smooth_out(t.average(depth), 3)[:, None] * N)[t.w]


def _in_an_opening(P, N, T, fabric, sunk=.012):
    """Skin triangles that would still be seen once pushed well below the fabric: they show through a neckline or a slit. In front of a closed garment, the fabric would hide them."""
    if not len(T) or fabric is None: return np.zeros(len(T), bool)
    if not hasattr(fabric, 'screen'): fabric.screen = geo.screen_points(fabric.triangles, .004)       # the same fabric for each piece of skin
    k = 3; B = np.array([(a, b, k - a - b) for a in range(k + 1) for b in range(k + 1 - a)]) / k; n = geo.unit(np.einsum('sk,nkc->nsc', B, N[T]).reshape(-1, 3)); p = np.einsum('sk,nkc->nsc', B, P[T]).reshape(-1, 3) - sunk * n
    i, d = geo.Grid(P, .02).closest(p); thick = (i < 0) | (d > .6 * sunk)       # never in a finger: that deep, it is already the other side
    return (thick & geo.seen_from_outside(p, n, [(fabric.screen, 0.)], pixel=.004)).reshape(len(T), -1).any(1)


def _screen(S):
    """A surface as a screen of points, made once."""
    if not hasattr(S, 'points'): S.points = geo.screen_points(S.triangles)
    return S.points


VIEWS = 160       # the gap between an armhole and the arm only shows from a few directions
def _cache(s, shape_name, m, a, fabric, quick=False, lighter=False, briefs=False):
    """Skin vertices to remove: missing from the mod's skin and covered by fabric, or requested by the user; and those missing from it that would come out in front of the fabric. briefs: this skin lies below the briefs of the new body, which are not in the pack."""
    P, N = m.P, m.N; t = geo.Fabric(P, m.tris); r = np.zeros(len(P), bool); body = [] if briefs else [(_screen(s.T.target(shape_name)[1]), .004)]
    def behind(S, depth, aside=.006):
        """The fabric runs just below this skin: the author, who fitted it tighter than the body, had removed the skin there."""
        if S is None: return np.zeros(len(P), bool)
        r = np.zeros(len(P), bool)
        for h in np.arange(0, depth, .005): i, _ = S.g.closest(P - h * N); v = S.P[np.maximum(i, 0)] - P; z = (v * N).sum(1); r |= (i >= 0) & (z <= 0) & (z > -depth) & (np.linalg.norm(v - z[:, None] * N, axis=1) < aside)
        return r
    def covers(S, h, P=P, N=N, aside=.006):
        if S is None: return np.zeros(len(P), bool)
        i, e = S.g.closest(P + .35 * h * N); j = np.maximum(i, 0); v = S.P[j] - P; z = (v * N).sum(1); return (i >= 0) & (z > -.001) & (z < h) & (np.linalg.norm(v - z[:, None] * N, axis=1) < aside)
    def hidden(S, h):
        """Covered closely, and invisible from every side: at a waistband, between two straps or at an armpit one can see below the fabric."""
        c = covers(S, h); T = m.tris[c[m.tris].any(1) & ~r[m.tris].all(1)]       # what is already gone needs no answer
        if not len(T): return c
        k = 5; B = np.array([(a, b, k - a - b) for a in range(k + 1) for b in range(k + 1 - a)]) / k; p = np.einsum('sk,nkc->nsc', B, P[T]).reshape(-1, 3); n = geo.unit(np.einsum('sk,nkc->nsc', B, N[T]).reshape(-1, 3))
        seen = geo.seen_from_outside(p, n, [(_screen(S), 0.), *body], VIEWS).reshape(len(T), -1).any(1); c[T[seen].ravel()] = False; return c
    low = t.average(behind(fabric[0], .022).astype(float)) > 0; f = low & (t.average((a > .008).astype(float)) > .5)
    for _ in range(3): f |= low & (t.neighbours(f.astype(float)) > 0)       # and the few points around it, that are in front of the fabric too
    front = f[t.w]; gone = a > (.030 if briefs else .014)       # skin that the game itself does not put under this garment: it was never visible
    if lighter and gone.any() and fabric[0] is not None:       # unless a piece was taken off: what shows only since then comes back, with a rim that goes on below the fabric
        T = m.tris[gone[m.tris].any(1)]; k = 3; B = np.array([(a, b, k - a - b) for a in range(k + 1) for b in range(k + 1 - a)]) / k; q, n = np.einsum('sk,nkc->nsc', B, P[T]).reshape(-1, 3), geo.unit(np.einsum('sk,nkc->nsc', B, N[T]).reshape(-1, 3)); see = geo.seen_from_outside(q, n, [(_screen(fabric[0]), 0.), *body]); see = see.reshape(len(T), -1).any(1); back = np.zeros(len(P), bool); back[T[see].ravel()] = True; back = t.average(back.astype(float)) > 0
        for _ in range(3): back |= t.neighbours(back.astype(float)) > 0
        near = np.zeros(len(P), bool) if fabric[3] is None else fabric[3].g.closest(P)[1] < .015; through = np.zeros(len(P), bool); h = np.flatnonzero(near[T].any(1)); at = np.repeat(near[T].any(1), len(B))       # where the fabric it went through is still there
        if len(h): through[T[h[geo.seen_from_outside(q[at], n[at], [(_screen(fabric[2]), 0.), *body]).reshape(len(h), -1).any(1)]].ravel()] = True
        through = t.average((through & near | behind(fabric[3], .03, .010)).astype(float)) > 0
        if through.any():
            around = geo.Grid(t.average(P)[through], .015).closest(t.average(P))[0] >= 0       # 1.5 cm at most: some bodies have very large triangles
            for _ in range(3): through |= around & (t.neighbours(through.astype(float)) > 0)
        gone &= ~(back & ~through)[t.w]       # what already showed with the whole garment goes through the fabric
        front &= ~gone       # seen from below through a shortened hem is not an opening
    elif lighter: gone[:] = False
    r = gone | front
    if not quick: r |= hidden(fabric[1], .012)
    f = t.average(r.astype(float)); f = np.minimum(f, 1 - (t.neighbours((f < .99).astype(float)) > 0)); return f[t.w] > .99, t.average(front.astype(float))[t.w] > .5
