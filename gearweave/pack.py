"""An outfit chosen among the clothes of the game, and the Penumbra pack made from it."""
import hashlib, json, os, re, shutil, tempfile
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile
from . import bodies, game, known_bodies, mdl
from .bodies import PLACES, menu_order
from .language import txt
NAMES = dict(top='Top', dwn='Legs', glv='Gloves', sho='Shoes'); SLOTS = dict(top='Body', glv='Hands', dwn='Legs', sho='Feet')
SIZES = {(True, False): ('Chest size', 'Choose the same chest as your body.'), (False, True): ('Legs size', 'Choose the same legs as your body.'), (True, True): ('Chest and legs size', 'Choose the same chest and legs as your body.')}
# Races that wear each model, its owner first. Highlander men have a model of their own for every top, or wear the one of the common man, reshaped by the game, once told that they have none.
WEARERS = {game.MEN: ('Midlander', 'Highlander', 'Elezen', 'Miqote', 'AuRa', 'Viera'), game.BIG: ('Roegadyn', 'Hrothgar'), game.WOMEN: ('Midlander', 'Highlander', 'Elezen', 'Miqote', 'Roegadyn', 'AuRa', 'Viera', 'Hrothgar')}
MODEL_BIT = dict(top=8, glv=32, dwn=128, sho=512)       # “this race has a model of its own”, in the race table of the game


class Pack:
    """clothes: entries of game.items, one per place at most. race: '0101' for men, '0201' for women."""
    def __init__(self, clothes, race):
        self.clothes = [dict(e) for e in clothes]; self.race = race; self.options = {}; self.notice = []; self.problem = {}; self.groups = []; self._raw = {}
        if not self.clothes: raise ValueError(txt('Choose at least one garment.'))
        for e in self.clothes:
            if e['place'] in self.options: raise ValueError(txt('Two garments use the same place: {name}.', name=e['name']))
            s = game.source(e, race)
            if s is None: raise ValueError(txt('The game has no model of “{name}” for this body.', name=e['name']))
            self.options[e['place']] = [dict(title=e['name'], file_path=s[0], race=s[1], eq=e['eq'], variant=e['variant'], covers=game.COVERS.get(e['category'], ()), shared=e.get('shared', 0))]
        self.options = {p: self.options[p] for p in PLACES if p in self.options}; names = [o[0]['title'] for o in self.options.values()]; self.title = names[0] if len(names) == 1 else txt('{name} and {n} more', name=names[0], n=len(names) - 1)
        for p, (o,) in self.options.items():
            if o['shared']: self.notice.append(txt('“{name}” shares its model with {n} other garments of the game: they will change too.', name=o['title'], n=o['shared']))
            if hidden := [q for q in o['covers'] if q in self.options]: self.notice.append(txt('“{name}” is a one-piece garment: in game, nothing can be worn with it on: {places}.', name=o['title'], places=', '.join(txt(NAMES[q]) for q in hidden)))

    def read_model(self, place):
        """Meshes and bounding boxes of the garment, on the body of the chosen sex."""
        o = self.options[place][0]
        if place not in self._raw:
            ms, info = mdl.read(game.read(o['file_path'])); ms = [m for m in ms if m.vc and len(m.tris)]; self._raw[place] = (game.reshaped(ms, self.race) if o['race'] != self.race else ms), info
        return self._raw[place]
    def mask(self, place): o = self.options[place][0]; return game.variant(o['eq'], place, o['variant'])[1]
    def fingerprint(self, place): return hashlib.md5(game.read(self.options[place][0]['file_path'])).hexdigest()
    def material_files(self, part, every=False):
        """Paths of a material: the one of the chosen variant first, then the others if every."""
        name = part.mat.split('/')[-1]; m = re.match(r'mt_c\d{4}(e\d{4})_', name, re.I); eq = m[1].lower() if m else self.options[part.place][0]['eq']; o = self.options[part.place][0]; v = game.variant(o['eq'], part.place, o['variant'])[0]
        return [p for v in dict.fromkeys((v, *(range(1, 100) if every else (1,)))) if game.exists(p := f'chara/equipment/{eq}/material/v{v:04}/{name}')]

    def write_data(self, dest, models, version, body='', details='', high=None):
        """models: {place: {shape: bytes}}. high: {id(bytes): the same garment for Highlander men}. Never replaces an existing file."""
        dest = Path(dest); high = high or {}; own = {}
        if dest.exists(): raise FileExistsError(txt('This file already exists. Choose another name: Gearweave never overwrites a pack.'))
        def add(t, place, name):
            o = self.options[place][0]; t['Files'][game.model_path(o['eq'], self.race, place)] = name.replace('/', '\\')
            if name in own: t['Files'][game.model_path(o['eq'], known_bodies.HIGH[self.race], place)] = own[name].replace('/', '\\')
            t['Manipulations'] += [dict(Type='Eqdp', Manipulation=dict(Entry=MODEL_BIT[place] if race == WEARERS[self.race][0] or race == 'Highlander' and name in own else 0, Gender='Female' if self.race == game.WOMEN else 'Male', Race=race, SetId=int(o['eq'][1:]), Slot=SLOTS[place])) for race in WEARERS[self.race]]
        empty = lambda: dict(Files={}, FileSwaps={}, Manipulations=[]); base = empty(); single = []; groups = []
        dest.parent.mkdir(parents=True, exist_ok=True); fd, tmp = tempfile.mkstemp(dir=dest.parent, suffix='.partial'); os.close(fd)
        try:
            with ZipFile(tmp, 'w', ZIP_DEFLATED, compresslevel=2) as z:
                for place, var in models.items():
                    names = {}
                    for s in menu_order(var):
                        b = var[s]; n = names.get(id(b))
                        if n is None:
                            n = names[id(b)] = f'gearweave/{place}_{re.sub(r"""[^A-Za-z0-9 +-]+""", "_", s)[:60]}_{hashlib.md5(b).hexdigest()[:8]}.mdl'; z.writestr(n, b)       # sizes that share a model share the file
                            if h := high.get(id(b)): own[n] = n[:-4] + '_highlander.mdl'; z.writestr(own[n], h)
                        if len(var) == 1: add(base, place, n)
                        else: single.append((getattr(s, 'chest', s), getattr(s, 'legs', None), place, n))
                def menu(l, chest, legs):
                    """One choice per size, or per pair of sizes when a garment depends on both: Penumbra cannot pick a model from two menus."""
                    options = []
                    for c in dict.fromkeys(x[0] for x in l if x[0]) if chest else (None,):
                        for g in dict.fromkeys(x[1] for x in l if x[1]) if legs else (None,):
                            t = dict(Name=' / '.join(x for x in (c, g) if x), Description='', **empty()); options.append(t); [add(t, p, n) for q, r, p, n in l if q in (None, c) and r in (None, g)]
                    name, text = SIZES[chest, legs]; return dict(Version=0, Name=txt(name), Description=txt(text), Type='Single', Priority=1, DefaultSettings=0, Options=options)
                if any(c and g for c, g, *_ in single): groups = [menu(single, True, True)]
                else: groups = [menu(l, c, not c) for c, l in ((True, [x for x in single if x[0]]), (False, [x for x in single if not x[0]])) if l]
                put = lambda n, x: z.writestr(n, json.dumps(x, ensure_ascii=False, indent=2))
                put('meta.json', dict(FileVersion=3, Name=f'{self.title} ({body})', Author='', Description=txt('Clothes of the game fitted to {body} with Gearweave {version}. For private use.', body=body, version=version) + '\n' + details, Version=version, Website='', ModTags=[])); put('default_mod.json', dict(Version=0, **base))
                for i, g in enumerate(groups, 1): put(f'group_{i:03}_{re.sub(r"[^a-z0-9]+", "_", g["Name"].lower())[:40]}.json', g)
            if os.name != 'nt': os.chmod(tmp, 0o644)
            try: os.link(tmp, dest)       # fails if the file appeared in the meantime: nothing is ever overwritten
            except FileExistsError: raise
            except OSError:               # drive without links (USB stick, network share)
                with open(dest, 'xb') as b, open(tmp, 'rb') as a: shutil.copyfileobj(a, b)
        finally: os.unlink(tmp)
        return dest
