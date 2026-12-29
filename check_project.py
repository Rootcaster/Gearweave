"""Quick checks without any body, mod or game file: history, menus of the pack, races, clothes, pieces taken off, layers and skin. Usage: python check_project.py"""
import json, re, struct, tempfile, unittest
import numpy as np
from types import SimpleNamespace
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile
from gearweave.pack import Pack
from gearweave.project import Project, created_packs, forget, forget_packs
from gearweave.outfit import Outfit, Shape


class Checks(unittest.TestCase):
    def setUp(self): t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup); self.d = Path(t.name)
    def test_phrases(self):
        """Never the phrase of the last launch, and the same one until the program is closed."""
        from gearweave import phrases
        kept = {}
        with patch.object(phrases, '_now', None), patch.object(phrases.config, 'read_data', lambda: dict(kept)), patch.object(phrases.config, 'write_data', kept.update):
            for _ in range(20): before = kept.get('phrase'); phrases._now = None; now = phrases.phrase(); self.assertNotEqual(now, before); self.assertEqual((phrases.phrase(), kept['phrase']), (now, now))

    def test_history(self):
        p = Project.__new__(Project); p.T = SimpleNamespace(follows_chest=lambda i: i.startswith('top'), legs_like={}); p.shape_list = (Shape('Middy'), Shape('Shini')); p.base = {f: {'top:0': 0, 'glv:0': 0} for f in p.shape_list}; p.edits = [dict(amount=1)] * 1100; p.cache, p.pos = {}, 1100
        with patch('gearweave.project.tools.apply_edit', lambda T, f, X, o: {k: v + o['amount'] * (1 if f == 'Middy' else 2) for k, v in X.items()}):
            self.assertEqual(p.state(Shape('Shini')), {'top:0': 2200, 'glv:0': 1100})       # gloves: always those of the first shape
            p.undo(); p.add_edit(dict(amount=3)); self.assertFalse(p.redo()); self.assertEqual(p.state(Shape('Shini')), {'top:0': 2204, 'glv:0': 1102}); self.assertEqual(p.state(Shape('Middy'), 0)['top:0'], 0); self.assertLess(len(p.cache), 60)

    def test_sizes_of_legs(self):
        """Gloves are made once, trousers per legs, a bra per chest, a dress per pair; and an edit shows what the pack will contain, whatever the size shown."""
        def project(dress):
            p = Project.__new__(Project); p.goal = dict(top=dict(S=0, L=0), dwn=dict(a=0, b=0, c=0)); p.choice = dict(top=0, dwn=0, glv=0); same = dict(a='a', b='a', c='a')
            p.T = SimpleNamespace(follows_chest=lambda i: i.startswith('top'), legs_like=dict(top=dict(a='a', b='a', c='c') if dress else same, dwn=dict(a='a', b='b', c='c'), glv=same)); p.shape_list = (p.shape(),); p._list_shapes()
            p.base = {f: {'top:0': 0, 'dwn:0': 0, 'glv:0': 0} for f in p.shape_list}; p.edits = [dict(amount=1)]; p.pos = 1; p.cache = {}; return p
        p = project(False); self.assertEqual(p.shape_list, ('S / a', 'L / a', 'S / b', 'S / c')); self.assertEqual(p.shown_legs(), ('a', 'b', 'c')); self.assertEqual(p.home('dwn:0', p.shape('L', 'b')), 'S / b'); self.assertEqual(p.home('glv:0', p.shape('L', 'b')), 'S / a')
        with patch('gearweave.project.tools.apply_edit', lambda T, f, X, o: {k: f for k in X}):
            self.assertEqual(p.state(p.shape('L', 'b')), {'top:0': 'L / a', 'dwn:0': 'S / b', 'glv:0': 'S / a'})
            p = project(True); self.assertEqual(p.shape_list, ('S / a', 'L / a', 'S / b', 'S / c', 'L / c')); self.assertEqual(p.state(p.shape('L', 'c')), {'top:0': 'L / c', 'dwn:0': 'S / c', 'glv:0': 'S / a'})
            self.assertEqual(p.state(p.shape('L', 'b'))['top:0'], 'L / a')       # legs so close that the dress is the same
        self.assertEqual(Shape('S'), 'S'); self.assertIsNone(Shape('S').legs)

    def test_closed_armour_shows_no_body(self):
        """Garments without any skin: the original is shown without the body of the game, which would come through the armour."""
        from gearweave import geo
        P = np.array([[0., 0, 0], [.1, 0, 0], [0, .1, 0]]); none = np.zeros((0, 3, 3)); self.assertEqual(len(geo.screen_points(none).x), 0)
        self.assertTrue(geo.seen_from_outside(P[:1], np.array([[0, 0, 1.]]), [(none, 0.)])[0])

    def test_skin_seen_through_an_opening(self):
        import numpy as np
        from gearweave import geo
        c = np.array([(x, y, z) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)]) * .05; box = np.array([(0, 1, 3), (0, 3, 2), (4, 6, 7), (4, 7, 5), (0, 4, 5), (0, 5, 1), (2, 3, 7), (2, 7, 6), (0, 2, 6), (0, 6, 4), (1, 5, 7), (1, 7, 3)])
        seen = lambda T: bool(geo.seen_from_outside(np.zeros((1, 3)), np.array([[0, 0, 1.]]), [(c[T], 0.)])[0]); self.assertFalse(seen(box)); self.assertTrue(seen(box[:-2]))

    def test_doubtful_fabric_is_reported(self):
        """Fabric that sat below the reference body is not declared fine when it was visible in the mod; a real lining stays silent."""
        from gearweave import checks, geo
        n = 21; x = np.linspace(-.05, .05, n); P = np.array([(a, b + .6, 0.) for a in x for b in x]); i = lambda a, b: a * n + b; F = np.array([t for a in range(n - 1) for b in range(n - 1) for t in ((i(a, b), i(a + 1, b), i(a + 1, b + 1)), (i(a, b), i(a + 1, b + 1), i(a, b + 1)))]); S = SimpleNamespace(signed_distance=lambda x, *a: (np.full(len(x), -.004), np.full(len(x), .004), np.zeros(len(x), int)))
        def part(id, z): Q = P + [0, 0, z]; return SimpleNamespace(id=id, T=F, Y=Q if id == 'a' else (Q - [0, .6, 0]) * [5, 5, 1] + [0, .6, 0], G=np.ones((len(P), 1)), area=np.full(len(F), .01 / len(F)), fabric=geo.Fabric(Q, F), rigid=np.zeros(9, bool), place='top')
        def kinds(source, cover):
            p = part('a', 0.); l = [p] + ([part('b', .01)] if cover else []); skin = dict(P=P - [0, 0, .01], T=F); T = SimpleNamespace(target=lambda s: (None, S), tr=dict(a=slice(0, len(P))), J=dict(Middy=np.tile(np.eye(3), (len(P), 1, 1))), e=np.full(len(P), source), part_list=l, src_view=skin); r = checks._part(T, 'Middy', p, p.Y); return [z.problem_kind for z in r[0]], r[1] > 1
        self.assertEqual(kinds(.001, False), (['skin'], True)); self.assertEqual(kinds(-.001, False), (['check'], False)); self.assertEqual(kinds(-.001, True), ([], False))

    def test_setting_suits_every_shape(self):
        """A softer fabric that removes the fold of one shape is refused if it damages another one, and everything goes back as it was."""
        def choose(scores):
            q = Project.__new__(Project); q.say = lambda m: None; q.shape_list = tuple(map(Shape, ('Middy', 'Vanilla', 'Shini'))); q.setting = [1., 1.]; q.auto = []; q.T = SimpleNamespace(per_shape={'top'}, legs_like={}, J={})
            def reshape(f, first): q.T.J[f] = (f, q.setting[0]); return f, q.setting[0]
            q._reshape = reshape; q.base = {f: reshape(f, 'Middy') for f in q.shape_list}
            with patch('gearweave.project.checks.analyse', lambda T, f, X: ([SimpleNamespace(problem_kind='fold')] if scores[X][1] else [], scores[X][0])): q._choose_setting()
            self.assertEqual(set(q.base.values()), {(f, q.setting[0]) for f in q.shape_list}); self.assertEqual(q.T.J, q.base); return q.setting[0], bool(q.auto)
        l = ('Middy', 'Vanilla', 'Shini'); table = lambda a, b, c, fold: {(f, k): (v, k == 1. and f == fold) for k, r in ((1., a), (1.8, b), (.4, c)) for f, v in zip(l, r)}
        self.assertEqual(choose(table((10, 10, 10), (5, 5, 20), (10, 10, 10), 'Middy')), (1., False)); self.assertEqual(choose(table((10, 10, 10), (5, 9, 9), (10, 10, 10), 'Middy')), (1.8, True)); self.assertEqual(choose(table((10, 10, 40), (10, 10, 60), (10, 10, 12), 'Shini')), (.4, True)); self.assertEqual(choose(table((10, 10, 10), (1, 1, 1), (1, 1, 1), None)), (1., False))

    def test_smooth_brush(self):
        """The brush flattens a bump where it passes, and nothing else: neither the rest, nor the hem, nor the back of a sleeve, nor a seam."""
        from gearweave import geo, tools
        def part(P, F): f = geo.Fabric(P, F); return SimpleNamespace(id='a', Y=P, T=F, N=geo.normals_of(P, F, f.w), fabric=f, double=False, rigid=np.zeros(f.lab.max() + 1, bool))
        n = 41; x = np.linspace(-.05, .05, n); i = lambda a, b: a * n + b; F = np.array([t for a in range(n - 1) for b in range(n - 1) for t in ((i(a, b), i(a + 1, b), i(a + 1, b + 1)), (i(a, b), i(a + 1, b + 1), i(a, b + 1)))]); flat = np.array([(a, b, 0.) for a in x for b in x]); r = np.linalg.norm(flat, axis=1); P = flat + np.exp(-(r / .005) ** 2)[:, None] * [0, 0, .004]
        p = part(P, F); c = n * n // 2; w = tools.rub_weight(p, P, P[c], P[c], .02, 1., c); k = tools.rub_rounds(p, P, .02); Q = tools.rub(p, P, w, k); self.assertLess(Q[:, 2].max(), .002); self.assertTrue((Q[r > .021] == P[r > .021]).all()); self.assertTrue((tools.rub(p, P, w, k, [c])[c] == P[c]).all())
        e = i(0, n // 2); H = tools.rub(p, P, tools.rub_weight(p, P, P[e], P[e], .02, 1., e), k); self.assertLess(np.abs(H[:n, 0] + .05).max(), 1e-9)       # a straight hem stays where it is
        T = SimpleNamespace(component=lambda j: p, part_list=[p], tr=dict(a=slice(0, len(P))), seams=np.array([c])); j = np.flatnonzero(w > 0); op = dict(tool='smooth_brush', ids=['a'], where_at=j.tolist(), weight=w[j].tolist(), rounds=k, limit=.001)
        with patch.object(tools, 'clear_skin', lambda T, s, X, *a: X), patch.object(tools.trims, 'lay_parts', lambda T, s, X, **a: X): X = dict(a=P); Z = tools.apply_edit(T, 'x', X, op); self.assertTrue(X['a'] is P and (Z['a'][c] == P[c]).all() and (Z['a'] != P).any()); self.assertLessEqual(np.linalg.norm(Z['a'] - P, axis=1).max(), .001 + 1e-9)
        u = np.linspace(0, 2 * np.pi, n); tube = np.array([(.01 * np.sin(a), y, .01 * np.cos(a)) for a in u for y in x]); q = part(tube, F); w = tools.rub_weight(q, tube, tube[n // 2], tube[n // 2], .04, 1., n // 2); self.assertGreater(w[n // 2], .9); self.assertEqual(w[tube[:, 2] < -.005].max(), 0)

    def test_belt_stays_on_the_fabric(self):
        """A belt of the same part, with long triangles, does not cut through the curved fabric below it, and what is laid on it follows. Even on the earrings: some mods put a jacket there."""
        from gearweave import geo, trims
        def strip(r, y0, y1, n, m): a = np.linspace(-1, 1, n); y = np.linspace(y0, y1, m); i = lambda u, v: u * m + v; return np.array([(r * np.sin(u), v, r * np.cos(u)) for u in a for v in y]), np.array([t for u in range(n - 1) for v in range(m - 1) for t in ((i(u, v), i(u + 1, v), i(u + 1, v + 1)), (i(u, v), i(u + 1, v + 1), i(u, v + 1)))])
        body, cloth, belt = strip(.09, 0, .3, 41, 31), strip(.1, 0, .3, 41, 31), strip(.1035, .14, .16, 9, 2); P = np.concatenate([cloth[0], belt[0]]); F = np.concatenate([cloth[1], belt[1] + len(cloth[0])]); fabric = geo.Fabric(P, F); lab = fabric.lab[fabric.w]; S = geo.Surface(*body, None, .03)
        part = SimpleNamespace(id='a', place='ear', fabric=fabric, rigid=np.zeros(2, bool)); co = dict(i=np.zeros(0, int), I=np.zeros((0, 3), int), B=np.zeros((0, 3)), direction=np.zeros(0), ext=np.zeros(0, bool), e=np.zeros(0)); T = SimpleNamespace(Y=P, T=F, lab=lab, pid=np.zeros(len(P), int), part_list=[part], tr=dict(a=slice(0, len(P))), Ssrc=S, target=lambda s: (None, S), seams=np.zeros(0, int), co=co, St_n=lambda X: np.zeros((0, 3)))
        t, = trims.find(T); self.assertEqual(len(t.vertices), 18); X = P.copy(); b = lab == lab[-1]; X[b] *= [.97, 1, .97]; self.assertGreater(trims.buried(T, 'x', X, t)[0], .2); Z = trims.lay(T, 'x', X); self.assertLess(trims.buried(T, 'x', Z, t)[0], .01); self.assertTrue((Z[~b] == X[~b]).all()); self.assertLessEqual(np.linalg.norm(Z - X, axis=1).max(), trims.FAR + 1e-9)
        again = trims.lay(T, 'x', Z); self.assertTrue((again == Z).all()); X2 = X.copy(); L2 = trims.lay(T, 'x', X, only=[t]); self.assertLess(trims.buried(T, 'x', L2, t)[0], trims.buried(T, 'x', X, t)[0]); self.assertGreater(trims.noticeable(T, 'x', X, t), 0); self.assertEqual(trims.noticeable(T, 'x', Z, t), 0); self.assertTrue((X == X2).all()); self.assertIs(trims.nearest(T, dict(a=X), 'a', int(np.linalg.norm(X[~b] - X[b][8], axis=1).argmin())), t)

    def test_buckle_is_not_a_ribbon(self):
        """A solid object laid on the fabric has a back: lifting its points one by one would tear it, so it is left alone."""
        from gearweave import geo, trims
        def sheet(r, w, y0, y1, n, m, back=False): a = np.linspace(-w, w, n); y = np.linspace(y0, y1, m); i = lambda u, v: u * m + v; t = np.array([t for u in range(n - 1) for v in range(m - 1) for t in ((i(u, v), i(u + 1, v), i(u + 1, v + 1)), (i(u, v), i(u + 1, v + 1), i(u, v + 1)))]); return np.array([(r * np.sin(u), v, r * np.cos(u)) for u in a for v in y]), t[:, ::-1] if back else t
        def outfit(*pieces):
            P = np.concatenate([p for p, _ in pieces]); o = np.cumsum([0] + [len(p) for p, _ in pieces]); F = np.concatenate([f + k for (_, f), k in zip(pieces, o)]); lab = np.repeat([0] + [1] * (len(pieces) - 1), [len(p) for p, _ in pieces]); return SimpleNamespace(Y=P, T=F, lab=lab, pid=np.zeros(len(P), int), part_list=[SimpleNamespace(id='a', place='top', rigid=np.zeros(2, bool))], Ssrc=geo.Surface(*sheet(.09, 1, 0, .3, 41, 31), None, .03))
        cloth, front, back, panel = sheet(.1, 1, 0, .3, 41, 31), sheet(.104, .4, .14, .16, 9, 3), sheet(.1015, .4, .14, .16, 9, 3, True), sheet(.104, .4, .1, .2, 9, 5); self.assertEqual(len(trims.find(outfit(cloth, panel))), 0); self.assertEqual(len(trims.find(outfit(cloth, front))), 1); self.assertEqual(len(trims.find(outfit(cloth, front, back))), 0)

    def test_skin_tucked_below_the_fabric(self):
        who = SimpleNamespace(pack=SimpleNamespace(race='0201'))
        """The tip of the chest goes below the fabric, and the rest of the skin does not move."""
        from gearweave import project
        def sheet(n, z): x = np.linspace(-.05, .05, n); P = np.array([(a, b, z) for a in x for b in x]); i = lambda a, b: a * n + b; return P, np.array([t for a in range(n - 1) for b in range(n - 1) for t in ((i(a, b), i(a + 1, b), i(a + 1, b + 1)), (i(a, b), i(a + 1, b + 1), i(a, b + 1)))])
        skin, T = sheet(41, 0.); r = np.linalg.norm(skin[:, :2], axis=1); skin[:, 2] = np.clip(.004 - r, 0, None); cloth, U = sheet(9, .002)
        with patch('gearweave.project._shown_fabric', lambda s, X, place, least=0.: (cloth, U)): q = project._tuck(who, {}, 'top', skin, T)
        self.assertLess(q[:, 2].max(), .002); self.assertTrue((q[r > .012] == skin[r > .012]).all())
        with patch('gearweave.project._shown_fabric', lambda s, X, place, least=0.: (cloth, U[:0])): self.assertTrue((project._tuck(who, {}, 'top', skin, T) == skin).all())       # no fabric there: bare skin is left alone


    def test_fabric_on_the_chest_keeps_its_own_softness(self):
        """A bodice sewn to a coat follows the chest; the skirt of the coat, the back, and a cape far from the skin stay as soft as before."""
        from gearweave import geo
        def soft(z, y=(1.2, 1.4), far=.005):
            x, h = np.meshgrid(np.linspace(-.1, .1, 9), np.linspace(*y, 9)); P = np.stack([x.ravel(), h.ravel(), np.full(81, z)], 1); a = np.arange(81).reshape(9, 9); T = np.concatenate([np.stack([a[:-1, :-1], a[:-1, 1:], a[1:, 1:]], -1).reshape(-1, 3), np.stack([a[:-1, :-1], a[1:, 1:], a[1:, :-1]], -1).reshape(-1, 3)])
            o = object.__new__(Outfit); o.pack = SimpleNamespace(race='0201'); o.part_list = [SimpleNamespace(id='a', fabric=geo.Fabric(P, T))]; o.tr = {'a': slice(0, 81)}; o.Y = P; o.amp = np.full(81, .1); o._on_the_front(np.full(81, far)); return o.amp[40]
        self.assertLess(soft(.12), .07)
        for r in (soft(-.1), soft(.12, (.5, .7)), soft(.12, far=.05)): self.assertAlmostEqual(r, .1)

    def test_a_large_chest_is_matched_through_a_smaller_one(self):
        """Same variant, same points, chest closest to the one of the game; nothing for a chest that is already the closest."""
        from gearweave import bodies, known_bodies
        P = lambda z: np.array([[0, 1.2, z], [.1, 1.2, .05], [0, 1.3, .05]]); flat = dict(P=P(.10), T=np.array([[0, 1, 2]]), UV=np.zeros((3, 2))); size = lambda z, n=3: dict(flat, P=P(z), UV=np.full((3, 2), .0 if n == 3 else .5))
        data = {'own': flat, 'Small': size(.11), 'Medium': size(.14), 'Large': size(.20), 'Buff - Small': size(.10), 'Other mesh': size(.10, 0)}; race = known_bodies.RACE[known_bodies.WOMEN]; family = next(f for f in known_bodies.TARGETS if known_bodies.race_of(f) == race)
        e = {k: dict(title=k, race=race, family=family) for k in data}; c = object.__new__(bodies.Catalogue); c.game_body = lambda r: {'top': e['own']}; c.read_data = lambda x: data[x['title']]; c.targets = lambda place, f: [x for k, x in e.items() if k != 'own'] if f == family else []
        self.assertIs(c.smaller_chest(e['Large']), data['Small']); self.assertIsNone(c.smaller_chest(e['Small'])); self.assertIsNone(c.smaller_chest(dict(e['Large'], race='0101')))

    def test_the_view_can_show_the_whole_outfit(self):
        """However narrow the picture is, the outfit fits in it when it opens; the wheel then goes from a detail to far away."""
        from gearweave import renderer, viewer
        cam = renderer.Camera(cam_height=2.); cam.whole = 2.2; v = SimpleNamespace(cam=cam, k=1., width=lambda: 400, height=lambda: 800, moved=SimpleNamespace(emit=lambda: None)); v.seen_height = lambda: viewer.Viewer.seen_height(v)
        turn = lambda d: viewer.Viewer.wheelEvent(v, SimpleNamespace(angleDelta=lambda: SimpleNamespace(y=lambda: d)))
        self.assertAlmostEqual(v.seen_height(), 4.4); turn(120); self.assertAlmostEqual(v.seen_height(), 3.96)
        for d, e in ((-120, 9.), (120, .05)):
            for _ in range(80): turn(d)
            self.assertAlmostEqual(v.seen_height(), e)

    def kept_project(self, mark='1'):
        from gearweave import project
        mod = self.d / 'mod.pmp'; mod.exists() or mod.write_bytes(b'mod'); q = project.Project.__new__(project.Project); part = SimpleNamespace(id='top:0', Y=np.zeros((3, 3))); q.pack_path = mod; q.pack = SimpleNamespace(race='0201'); q.choice = dict(top=0); q.prints = {}; q.shape_list = (Shape('Medium'),); q.setting = [1., 1.]
        e = lambda p: dict(hash=p + mark); q.goal = dict(top=dict(Medium=e('top')), dwn=dict(A=e('dwn')), glv=e('glv'), sho=e('sho'))
        q.T = SimpleNamespace(bodies=dict(top=dict(hash='source')), part_list=[part], Y=part.Y, J=dict(Medium=np.zeros((3, 3, 3)))); q.base = dict(Medium={'top:0': np.ones((3, 3))}); q.edits = [dict(tool='smooth_out')]; q.auto = ['x']; return q

    def test_kept_results(self):
        from gearweave import config
        o = patch.object(config, 'DATA', self.d / 'data'); o.start(); self.addCleanup(o.stop); q = self.kept_project(); q.setting = [.4, 1.]; q._save_result([1., 1.]); r = self.d / 'data/results'; self.assertEqual(sorted(f.suffix for f in r.iterdir()), ['.json', '.npz'])
        def again(auto=True, mark='1'): n = self.kept_project(mark); n.edits = []; ok = n._load_result(auto); return ok and (n.setting, n.edits, float(n.base['Medium']['top:0'].sum()))
        self.assertEqual(again(), ([.4, 1.], [dict(tool='smooth_out')], 9.)); self.assertFalse(again(False))       # other setting: not the same positions
        self.assertFalse(again(mark='2')); self.assertTrue(again())       # an updated body never brings back the results of the previous one
        g, = r.glob('*.json'); text = g.read_text(); g.write_text('{"edits": []}'); self.assertFalse(again()); g.write_text('[]'); self.assertFalse(again()); g.write_text(text); self.assertTrue(again())
        z, = r.glob('*.npz'); z.write_bytes(z.read_bytes()[:300]); self.assertFalse(again()); q._save_result([1., 1.]); self.assertTrue(again()); z.unlink(); q.setting = [2., 1.]; q._save_result(None); self.assertFalse(list(r.glob('*.json')))       # a description never stays alone

    def test_pieces_that_go_together(self):
        """The legs follow the LaRue or Yiggle variant of the chest, hands and feet only the Yiggle one."""
        from gearweave.bodies import twin
        l = [dict(title=t) for t in ('Gen A', 'Small - Gen B', 'LaRue - Gen A', 'LaRue - Small - Gen B', 'Yiggle - LaRue - Small - Gen B')]; h = [dict(title=t) for t in ('Short Nails', 'Yiggle - Short Nails')]
        self.assertEqual([twin(l, 'Small - Gen B', c) for c in ('Omoi', 'LaRue - Omoi', 'Yiggle - LaRue - Omoi')], ['Small - Gen B', 'LaRue - Small - Gen B', 'Yiggle - LaRue - Small - Gen B']); self.assertEqual(twin(l, 'LaRue - Gen A', 'Sugar'), 'Gen A')
        self.assertEqual([twin(h, 'Short Nails', c) for c in ('LaRue - Omoi', 'Yiggle - LaRue - Omoi')], ['Short Nails', 'Yiggle - Short Nails']); self.assertEqual(twin([dict(title='Medium')], 'Medium', 'Yiggle - Large'), 'Medium')

    def test_layers_pressed_together(self):
        """A fine sheet 0.3 mm in front of a coarse one is found, and goes back in front after the coarse one has moved."""
        from gearweave import geo
        from gearweave.outfit import PRESSED, Outfit
        def sheet(n, z): u = np.linspace(0, .1, n); P = np.array([(x, y, z) for x in u for y in u]); i = np.arange(n * n).reshape(n, n); a, b, c, d = i[:-1, :-1].ravel(), i[1:, :-1].ravel(), i[1:, 1:].ravel(), i[:-1, 1:].ravel(); return P, np.concatenate([np.stack([a, b, c], 1), np.stack([a, c, d], 1)])
        (A, Ta), (B, Tb) = sheet(4, 0.), sheet(21, .0003); P = np.concatenate([A, B]); n = len(A); i, t, w, e = geo.on_faces(P, P, np.concatenate([Ta, Tb + n]), lambda q, f: (q >= n) & (f < len(Ta)), PRESSED)
        self.assertEqual(len(i), len(B)); self.assertTrue(np.allclose(e, .0003) and np.allclose(np.einsum('nk,nkc->nc', w, P[Ta[t]])[:, :2], P[i][:, :2]))
        parts = [SimpleNamespace(id=k, fabric=geo.Fabric(p, f), P=p, Y=p, T=f, N=np.tile([0., 0, 1], (len(p), 1)), rigid=np.zeros(1, bool)) for k, p, f in (('top:0', A, Ta), ('top:1', B, Tb))]
        T = SimpleNamespace(pressed=dict(i=i, I=Ta[t], B=w, e=e), part_list=parts, tr={'top:0': slice(0, n), 'top:1': slice(n, len(P))}); X = P.copy(); X[:n, 2] += .001 * (1 + X[:n, 0] / .1); self.assertTrue((X[n:, 2] < .001).all())
        with patch('gearweave.outfit.as_one_block', lambda p, v: v): Y = Outfit.press(T, X, np.ones(len(X), bool))
        front = Y[i, 2] - np.einsum('nk,nk->n', w, Y[Ta[t], 2]); self.assertTrue(np.allclose(front, .0003, atol=5e-5)); self.assertTrue(np.allclose(Y[:n], P[:n] + [0, 0, 1] * (.001 * (1 + P[:n, :1] / .1))))

    def test_hole_on_the_chest(self):
        """A small round hole on the chest is filled; the neck, and a hole elsewhere, are left alone."""
        from gearweave.bodies import closed
        t = np.linspace(0, 2 * np.pi, 16, endpoint=False)
        def ring(y): r = np.stack([np.cos(t), np.sin(t)], 1); P = np.concatenate([np.c_[r * a + [0, y], np.full(16, .1)] for a in (.01, .06)]); i = np.arange(16); j = (i + 1) % 16; return dict(P=P, T=np.concatenate([np.stack([i, i + 16, j + 16], 1), np.stack([i, j + 16, j], 1)]), W=np.ones((32, 1)), UV=P[:, :2], bone_names=['a'])
        p = ring(1.25); q = closed(p); self.assertEqual((len(q['P']), len(q['T'])), (33, len(p['T']) + 16)); F = q['P'][q['T']]; n = np.cross(F[:, 1] - F[:, 0], F[:, 2] - F[:, 0])[:, 2]; self.assertTrue((n > 0).all()); low = ring(.5); self.assertIs(closed(low), low)

    def test_list_of_outfits(self):
        source = self.d / 'mod.pmp'; source.write_bytes(b'mod'); made = [self.d / 'v1.pmp', self.d / 'v2.pmp']; [ZipFile(m, 'w').writestr('gearweave/top.mdl', b'x') for m in made]
        f = self.d / 'M.json'; f.write_text(json.dumps(dict(source=str(source), exports=[str(source), *map(str, made), str(self.d / 'moved.pmp')]))); self.assertEqual(created_packs(json.loads(f.read_text())), made)       # never the original mod, nor a missing file
        forget_packs(f, made[:1]); self.assertEqual(created_packs(json.loads(f.read_text())), made[1:]); a = forget(f); f.write_text('{}'); b = forget(f)
        self.assertFalse(f.exists()); self.assertTrue(a.exists() and b.exists() and a != b and source.exists() and all(m.exists() for m in made))

    def test_layers_keep_their_order(self):
        """A jacket that ended up behind the belt it covers is pushed back in front of it."""
        from gearweave.outfit import Outfit
        g = np.linspace(0, .1, 6); x, y = map(np.ravel, np.meshgrid(g, g)); belt = np.stack([x, y, 0 * x], 1); jacket = belt + [0, 0, .004]
        c = np.arange(25) + np.arange(25) // 5; T = np.concatenate([np.stack([c, c + 1, c + 7], 1), np.stack([c, c + 7, c + 6], 1)]); n = len(belt)
        o = SimpleNamespace(co=dict(i=np.arange(n, 2 * n), I=T[[np.flatnonzero((T == k).any(1))[0] for k in range(n)]], B=None, direction=np.ones(n), ext=np.ones(n, bool), e=np.full(n, .004)), St_n=lambda X, co=None: np.tile([0., 0, 1], (n, 1)))
        o.co['B'] = (o.co['I'] == np.arange(n)[:, None]).astype(float); start = np.concatenate([belt, jacket]); movable = np.ones(2 * n, bool); scale = np.ones(2 * n)
        def push(X): V = np.zeros_like(X); held = np.zeros(len(X)); Outfit._keep_order(o, X, movable, scale, V, held, True); return V
        self.assertEqual(np.abs(push(start)).max(), 0)
        crossed = start.copy(); crossed[n:, 2] = -.003; V = push(crossed); self.assertTrue(((crossed + V)[n:, 2] > 0).all()); self.assertEqual(np.abs(V[:n]).max(), 0)


    def test_sqpack_synonym_collision(self):
        """A path whose .index2 hash collides (data & 1) resolves through the synonym table instead of reading offset 0 ('SqPack')."""
        from gearweave import sqpack
        path = 'chara/equipment/e6127/model/c0201e6127_top.mdl'; h = sqpack.h(path)
        hs = 0x400; idx = bytearray(hs + 0x400); struct.pack_into('<I', idx, 12, hs)
        table_off = hs + 0x100; syn_off = hs + 0x200
        struct.pack_into('<II', idx, hs + 8, table_off, 8); struct.pack_into('<II', idx, table_off, h, 1)
        struct.pack_into('<II', idx, hs + 0x54, syn_off, 256); real_off = 0x200
        struct.pack_into('<III', idx, syn_off, h, 0, (real_off >> 3) & ~0xF)
        idx[syn_off + 16:syn_off + 16 + len(path)] = path.encode()
        dat = bytearray(real_off + 256); dat[:8] = b'SqPack\0\0'
        payload = b'HELLO_MDL'; block = struct.pack('<4I', 16, 0, 32000, len(payload)) + payload
        struct.pack_into('<6I', dat, real_off, 32, 2, len(payload), 1, 1, 1); struct.pack_into('<IHH', dat, real_off + 24, 0, len(block), len(payload))
        dat[real_off + 32:real_off + 32 + len(block)] = block
        sq = self.d / 'sq'; sq.mkdir(); (sq / '040000.win32.index2').write_bytes(idx); (sq / '040000.win32.dat0').write_bytes(dat)
        sqpack._idx.clear(); sqpack._syn.clear()
        try:
            with patch.object(sqpack, 'ROOT', str(sq) + '/'):
                self.assertEqual(sqpack.read(path), payload)
        finally:
            sqpack._idx.clear(); sqpack._syn.clear()

    def test_only_one_nail_shape(self):
        """A hand that carries every nail shape at once keeps the short ones, without the attributes that hide them; any other mesh stays whole."""
        from gearweave import bodies, mdl
        T = np.arange(18).reshape(6, 3); m = lambda subs: mdl.Mesh('/mt_c0201b0001_bibo.mtrl', [], [12], [bytes(18 * 12)], 18, T.copy(), ['j_te_l'], subs)
        r = bodies.skin_meshes([m([(0, 1, []), (1, 2, ['atrx_nm_stiletto', 'atrx_nt_bibo']), (3, 3, ['atrx_nm_short', 'atrx_nt_bibo', 'atr_hij'])])])[0]
        self.assertEqual((r.vc, len(r.tris), r.subs), (12, 4, [(0, 1, []), (1, 3, ['atr_hij'])]))
        r = bodies.skin_meshes([m([(0, 6, ['atr_hij'])])])[0]; self.assertEqual((r.vc, r.subs), (18, [(0, 6, ['atr_hij'])]))

    def test_no_hole_in_a_neckline(self):
        """Skin removed under the fabric: never where one looks through an opening, always behind a closed garment."""
        from gearweave import geo
        from gearweave.project import _in_an_opening
        def sheet(half, step, z):
            g = np.arange(-half, half + step / 2, step); n = len(g); x, y = map(np.ravel, np.meshgrid(g, g)); c = (np.arange(n - 1)[:, None] * n + np.arange(n - 1)).ravel()
            return np.stack([x, y, 0 * x + z], 1), np.concatenate([np.stack([c, c + 1, c + n + 1], 1), np.stack([c, c + n + 1, c + n], 1)])
        P, F = sheet(.06, .005, 0.); N = np.tile([0., 0, 1], (len(P), 1)); middle = F[np.abs(P[F][..., 0]).max(1) < .006]
        Q, G = sheet(.3, .01, -.002); closed = geo.Surface(Q, G, None, .02); slit = geo.Surface(Q, G[np.abs(Q[G][..., 0]).max(1) > .019], None, .02)
        self.assertTrue(len(middle)); self.assertFalse(_in_an_opening(P, N, middle, closed).any()); self.assertTrue(_in_an_opening(P, N, middle, slit).all())
        a = np.linspace(0, 2 * np.pi, 16, False); h = np.arange(0, .061, .005); R = np.array([[np.cos(b), 0, np.sin(b)] for _ in h for b in a]); finger = .005 * R + np.repeat(np.c_[0 * h, h, 0 * h], 16, 0); T = np.array([t for k in range(len(h) - 1) for b in range(16) for t in ((16 * k + b, 16 * k + 16 + b, 16 * k + (b + 1) % 16), (16 * k + (b + 1) % 16, 16 * k + 16 + b, 16 * k + 16 + (b + 1) % 16))])
        glove = geo.Surface(finger - .001 * R, T, None, .02); self.assertFalse(_in_an_opening(finger, R, T[64:-64], glove).any())       # nor a finger through its glove

    def test_fabric_follows_the_breast_below(self):
        """On the flat chest of a man this fabric hung far away; on the woman it lies on the breast and has to move with it."""
        from gearweave.project import _follow_chest
        names = ['j_sebo_c', 'j_mune_l', 'j_sk_f_a_l']; chest, free = np.array([False, True, False]), np.array([True, True, False]); own = np.array([[1., 0, 0], [1, 0, 0], [.5, 0, .5], [.7, .3, 0]]); B = np.array([[.6, .4, 0]] * 4)
        W = own + _follow_chest(own, np.zeros_like(own), B, np.array([.004, np.inf, .004, .004]), chest, free)
        self.assertTrue(np.allclose(W.sum(1), 1)); self.assertTrue((W > -1e-9).all()); self.assertTrue(np.allclose(W[0], [.6, .4, 0])); self.assertTrue(np.allclose(W[1], own[1]))       # close: follows; far away: unchanged
        self.assertAlmostEqual(W[2, 2], .5); self.assertAlmostEqual(W[2, 1], .2); self.assertTrue(np.allclose(W[3], [.6, .4, 0]))       # the bones of a skirt or a cape keep their share

    def test_narrow_gap_shows_the_skin(self):
        """Skin seen only through the gap between an armhole and the arm is not hidden."""
        from gearweave import geo
        from gearweave.project import VIEWS
        w, d = .006, .035; wall = lambda x: np.array([[[x, 0, 0], [x, .3, 0], [x, .3, d]], [[x, 0, 0], [x, .3, d], [x, 0, d]]]); p = np.array([[0, .15, .001]]); n = np.array([[0, 0, 1.]]); gap = np.concatenate([wall(-w / 2), wall(w / 2)])
        self.assertTrue(geo.seen_from_outside(p, n, [(gap, 0.)], VIEWS)[0]); a, b = np.array([-.05, .1, .006]), np.array([.05, .2, .006]); lid = np.array([[a, [b[0], a[1], a[2]], b], [a, b, [a[0], b[1], a[2]]]]); self.assertFalse(geo.seen_from_outside(p, n, [(np.concatenate([gap, lid]), 0.)], VIEWS)[0])

    def test_room_for_the_largest_bust(self):
        """The largest bust makes the breast grow around its bone; what no chest bone carries does not move."""
        from gearweave.project import BUST, _largest_bust
        M = np.eye(4); M[:3, 3] = .1, 1.2, .05; rest = (None, None, None, ['j_mune_l', 'j_mune_r'], np.stack([M, M]))
        P = np.array([[.1, 1.2, .05], [.2, 1.3, .15], [.2, 1.3, .15]]); W = np.array([[1., 0], [1, 0], [0, 1]])
        with patch('gearweave.bodies.rest_of', lambda race: (rest[3], rest[4])): Q = _largest_bust(P, ['j_mune_l', 'j_sebo_c'], W)
        self.assertTrue(np.allclose(Q[[0, 2]], P[[0, 2]])); self.assertTrue(np.allclose(Q[1] - M[:3, 3], .1 * np.array(BUST)))

    def test_no_skin_in_front_of_a_tight_fabric(self):
        """Where the author had removed the skin because the fabric is tighter than the body, the new skin must not come back in front of it; skin the author shows stays."""
        from gearweave import geo
        from gearweave.project import _cache
        g = np.linspace(-.05, .05, 11); x, y = map(np.ravel, np.meshgrid(g, g)); c = (np.arange(10)[:, None] * 11 + np.arange(10)).ravel(); F = np.concatenate([np.stack([c, c + 1, c + 12], 1), np.stack([c, c + 12, c + 11], 1)]); P = np.stack([x, y, 0 * x], 1); N = np.tile([0., 0, 1], (len(P), 1)); skin = SimpleNamespace(P=P, N=N, tris=F)
        far = geo.Surface(P - [0, 0, 1], F, None, .02); shown = SimpleNamespace(T=SimpleNamespace(target=lambda n: (None, far)))
        removed = lambda gap, z: _cache(shown, 'x', skin, np.full(len(P), gap), (geo.Surface(P + [0, 0, z], F, None, .02), None), True)[1]
        self.assertTrue(removed(.02, -.007).all()); self.assertFalse(removed(.001, -.007).any()); self.assertFalse(removed(.02, -.05).any()); self.assertFalse(removed(.02, .004).any())

    def test_layers_go_back_outwards(self):
        """A jacket that went behind its belt comes back in front of it, in a gentle slope; the belt, and an outfit in order, do not move. Two fabrics that disagree do not push each other without end."""
        from gearweave import geo
        from gearweave.outfit import ORDER, Outfit
        k = 21; g = np.linspace(0, .2, k); x, y = map(np.ravel, np.meshgrid(g, g)); belt = np.stack([x, y, 0 * x], 1); c = (np.arange(k - 1)[:, None] * k + np.arange(k - 1)).ravel(); F = np.concatenate([np.stack([c, c + 1, c + k + 1], 1), np.stack([c, c + k + 1, c + k], 1)]); n = len(belt); up = np.tile([0., 0, 1], (n, 1)); Y = np.concatenate([belt, belt + [0, 0, .004]]); I = F[[np.flatnonzero((F == j).any(1))[0] for j in range(n)]]
        parts = [SimpleNamespace(id=j, T=F, N=up, fabric=geo.Fabric(belt, F), rigid=np.zeros(1, bool)) for j in 'ab']
        def outfit(ext): return SimpleNamespace(Y=Y, part_list=parts, tr=dict(a=slice(0, n), b=slice(n, 2 * n)), lab=np.repeat([0, 1], n), seams=[], both=dict(i=np.arange(n, 2 * n), I=I, B=(I == np.arange(n)[:, None]).astype(float), direction=np.ones(n), ext=ext, e=np.full(n, .004)), St_n=lambda X, co: up[:len(co['i'])], _gaps=lambda X: Outfit._gaps(o, X), T=np.concatenate([F, F + n]), _worth=lambda X, Z: Outfit._worth(o, X, Z))
        S = SimpleNamespace(N=up[:1], g=SimpleNamespace(closest=lambda X: (np.zeros(len(X), int), None))); run = lambda X, movable=np.ones(2 * n, bool): Outfit._outward(o, X, S, movable, np.ones(2 * n)); near = np.linalg.norm(belt[:, :2] - .1, axis=1); bad = Y.copy(); bad[n:, 2] = np.where(near < .025, -.002, .004)
        with patch('gearweave.outfit.other_face', lambda p: np.arange(p.fabric.n)), patch('gearweave.outfit.as_one_block', lambda p, v: v):
            o = outfit(np.ones(n, bool)); self.assertIs(run(Y), Y); Z = run(bad); self.assertTrue((Z[n:, 2] > 0).all()); self.assertTrue((Z >= bad).all()); self.assertTrue(np.array_equal(Z[:n], belt)); push = (Z - bad)[n:, 2]; self.assertLess(np.abs(push[F] - push[np.roll(F, 1, 1)]).max(), .0016); self.assertLess(push[near > .08].max(), 1e-4)
            self.assertTrue(np.array_equal(run(bad, np.zeros(2 * n, bool)), bad)); o = outfit(np.arange(n) % 2 == 0); self.assertLessEqual((run(bad) - bad).max(), ORDER[1] + 1e-9)

    def test_same_jacket_on_two_pieces(self):
        """A jacket carried twice, on the top and on the wrists: the copies are never compared, the shirt is compared with both."""
        from gearweave.outfit import _never_together
        part = lambda place, n: SimpleNamespace(place=place, Y=np.zeros((n, 3)), T=np.arange(n)[:, None].repeat(3, 1)); r = _never_together([part('top', 5), part('top', 9), part('top', 3), part('wrs', 9), part('wrs', 3)])       # shirt, jacket, zip, jacket, zip
        self.assertEqual(r.astype(int).tolist(), [[0, 0, 0, 0, 0], [0, 0, 0, 1, 1], [0, 0, 0, 1, 1], [0, 1, 1, 0, 0], [0, 1, 1, 0, 0]]); self.assertFalse(_never_together([part('top', 5), part('top', 5), part('dwn', 7)]).any())

    def test_a_push_leaves_no_bump(self):
        """The fabric around a push follows it in a slope, including points that already had a small push of their own."""
        from gearweave.geo import Fabric
        g = np.linspace(0, .2, 21); x, y = map(np.ravel, np.meshgrid(g, g)); P = np.stack([x, y, 0 * x], 1); c = (np.arange(20)[:, None] * 21 + np.arange(20)).ravel(); f = Fabric(P, np.concatenate([np.stack([c, c + 1, c + 22], 1), np.stack([c, c + 22, c + 21], 1)]))
        Q = f.average(P); d = np.linalg.norm(Q[:, :2] - .1, axis=1); H = np.where(d < .005, .004, np.where(d < .012, .0005, 0)); h = f.slope(H, Q)
        self.assertTrue((h >= H).all()); self.assertEqual(h.max(), .004); self.assertLess(np.abs(h[f.a] - h[f.b]).max(), .0018); self.assertLess(h[d > .06].max(), 1e-4)

    def sheets(self, *l):
        """Outfit made of flat square pieces: (place, height, size, points per side)."""
        from gearweave import geo
        from gearweave.outfit import Outfit, Part
        o = Outfit.__new__(Outfit); o.part_list = []
        for i, (place, z, size, k) in enumerate(l):
            g = np.linspace(-size / 2, size / 2, k); x, y = map(np.ravel, np.meshgrid(g, g)); c = (np.arange(k - 1)[:, None] * k + np.arange(k - 1)).ravel(); p = Part.__new__(Part); p.id, p.place, p.Y, p.T = f'{place}:{i}', place, np.stack([x, y, 0 * x + z], 1), np.concatenate([np.stack([c, c + 1, c + k + 1], 1), np.stack([c, c + k + 1, c + k], 1)]); p.fabric = geo.Fabric(p.Y, p.T); p.N = geo.normals_of(p.Y, p.T, p.fabric.w); p.G = np.eye(7)[np.zeros(len(p.Y), int)]; p.rigid = np.zeros(1, bool); o.part_list.append(p)
        o.Y = np.concatenate([p.Y for p in o.part_list]); n = np.cumsum([0] + [len(p.Y) for p in o.part_list]); o.tr = {p.id: slice(a, b) for p, a, b in zip(o.part_list, n, n[1:])}; body = o.part_list[0].Y * [2, 2, 0]; o.Ssrc = geo.Surface(body, o.part_list[0].T, None); o.d = o.Y[:, 2].copy(); o._order_layers(); return o

    def test_pairs_agree_with_the_original(self):
        """Before anything has moved, no layer asks to be pushed, even beside large triangles."""
        o = self.sheets(('top', .002, .2, 4), ('dwn', .005, .19, 21), ('glv', .009, .18, 9)); r, _ = o._gaps(o.Y); self.assertGreater(len(r), 100); self.assertTrue((r > .5 * o.both['e']).all()); self.assertFalse(o._crossed(o.Y).any())

    def test_a_push_has_to_mend_something(self):
        """A jacket pushed away from a belt that came through it stays pushed. A push that mends nothing, or hides one fabric behind another, is undone."""
        o = self.sheets(('top', .002, .2, 21), ('dwn', .006, .2, 19)); o.seams = np.zeros(0, int); q, r = o.tr['top:0'], o.tr['dwn:1']; near = np.linalg.norm(o.Y[:, :2], axis=1) < .05; bad = o.Y.copy(); bad[r, 2] -= .006 * near[r]; good = o.Y.copy()
        self.assertTrue(np.array_equal(o._worth(bad, good), good)); self.assertTrue(np.array_equal(o._worth(good, bad), good)); more = good.copy(); more[r, 2] += .003 * near[r]; self.assertTrue(np.array_equal(o._worth(good, more), good)); self.assertTrue(np.array_equal(o._worth(good, good), good))

    def test_piece_without_a_triangle(self):
        """The last piece of fabric may have vertices and no triangle: the mod still converts."""
        o = self.sheets(('top', .002, .2, 9), ('dwn', .006, .2, 9)); q = o.part_list[1]; q.Y = np.concatenate([q.Y, [[.031, .012, .0023]]]); q.fabric = type(q.fabric)(q.Y, q.T); q.N = np.concatenate([q.N, [[0., 0, 1]]]); q.G = np.eye(7)[np.zeros(len(q.Y), int)]; q.rigid = np.zeros(2, bool)
        n = len(o.part_list[0].Y); o.Y = np.concatenate([p.Y for p in o.part_list]); o.tr = {'top:0': slice(0, n), 'dwn:1': slice(n, len(o.Y))}; o.d = o.Y[:, 2].copy(); o._order_layers(); self.assertGreater(len(o.both['i']), 0)

    def game_with(self, clothes, models):
        """A game made of these model files, so that no installed game is needed."""
        from gearweave import game
        files = {game.model_path(eq, race, place): f'{eq}{place}'.encode() for eq, race, place in models}
        for p in (patch.object(game, 'exists', files.__contains__), patch.object(game, 'read', files.get)): p.start(); self.addCleanup(p.stop)
        return [dict(name=n, eq=eq, place=p, variant=1, category=c, icon=0, shared=k) for n, eq, p, c, k in clothes]

    def written(self, race='0201'):
        clothes = self.game_with([('Coat', 'e0010', 'top', 0, 0), ('Trousers', 'e0010', 'dwn', 0, 3), ('Gloves', 'e0011', 'glv', 0, 0)], [('e0010', race, 'top'), ('e0010', race, 'dwn'), ('e0011', '0101', 'glv')]); return Pack(clothes, race)

    def menus(self, pack, name, top):
        out = self.d / f'{name}.pmp'; dwn = {Shape(None, 'x/1'): b'dx', Shape(None, 'y'): b'dy'}; pack.write_data(out, dict(top=top, dwn=dwn, glv={Shape('S'): b'g'}), '1', 'Rue+')
        with ZipFile(out) as z:
            self.assertEqual(len(set(z.namelist())), len(z.namelist())); base = json.loads(z.read('default_mod.json')); r = {}
            for n in sorted(z.namelist()):
                if n.startswith('group_'): g = json.loads(z.read(n)); r[g['Name']] = {o['Name']: ''.join(z.read(v.replace('\\', '/')).decode() for _, v in sorted(o['Files'].items())) for o in g['Options']}
            return r, base, [z.read(v.replace('\\', '/')) for v in base['Files'].values()]

    def test_menus_of_the_pack(self):
        """One menu for the chest and one for the legs; a single menu of pairs as soon as a garment depends on both; no menu for what has one size."""
        p = self.written(); r, base, files = self.menus(p, 'two', {Shape('S'): b's', Shape('L'): b'l'}); self.assertEqual(sorted(map(sorted, r.values())), [['L', 'S'], ['x/1', 'y']]); self.assertEqual(files, [b'g'])
        r, _, files = self.menus(p, 'one', {Shape(c, l): (c + l[0]).encode() for c in 'SL' for l in ('x/1', 'y')}); (g,) = r.values(); self.assertEqual(g, {f'{c} / {l}': f'd{l[0]}{c}{l[0]}' for c in 'SL' for l in ('x/1', 'y')}); self.assertEqual(files, [b'g'])
        r, _, _ = self.menus(p, 'legs', {Shape('S'): b's'}); self.assertEqual([list(g) for g in r.values()], [['x/1', 'y']])
        with self.assertRaises(FileExistsError): self.menus(p, 'legs', {Shape('S'): b's'})       # nothing is ever overwritten

    def test_who_wears_it(self):
        """The model is written for its owner; the races that share it lose theirs, and those left out keep the clothes of the game."""
        for race, sex, owner, others, never in (('0201', 'Female', 'Midlander', {'Highlander', 'Elezen', 'Miqote', 'Roegadyn', 'AuRa', 'Viera', 'Hrothgar'}, {'Lalafell'}), ('0101', 'Male', 'Midlander', {'Highlander', 'Elezen', 'Miqote', 'AuRa', 'Viera'}, {'Roegadyn', 'Hrothgar', 'Lalafell'}), ('0901', 'Male', 'Roegadyn', {'Hrothgar'}, {'Midlander', 'Lalafell'})):
            _, base, _ = self.menus(self.written(race), 'who' + race, {Shape('S'): b's'}); self.assertEqual(list(base['Files']), [f'chara/equipment/e0011/model/c{race}e0011_glv.mdl', f'chara/equipment/e0010/model/c{race}e0010_top.mdl'][::-1])
            m = [x['Manipulation'] for x in base['Manipulations'] if x['Manipulation']['Slot'] == 'Body']; self.assertEqual({x['Gender'] for x in m}, {sex}); self.assertEqual({x['Race']: x['Entry'] for x in m}, {owner: 8} | dict.fromkeys(others, 0)); self.assertFalse(never & {x['Race'] for x in m})

    def test_highlander_men(self):
        """Their own file and their own entry when the body has a top for them; otherwise the entry that makes the game reshape the common one."""
        p = self.written('0101'); b = b's'
        for high, entry, name in (({id(b): b'h'}, 8, 'own'), ({}, 0, 'none')):
            out = self.d / f'{name}.pmp'; p.write_data(out, dict(top={Shape('S'): b}, dwn={Shape('S'): b'd'}), '1', high=high)
            with ZipFile(out) as z:
                base = json.loads(z.read('default_mod.json')); f = base['Files'].get('chara/equipment/e0010/model/c0301e0010_top.mdl'); self.assertEqual(f and z.read(f.replace('\\', '/')), b'h' if high else None)
                self.assertEqual({m['Manipulation']['Slot']: m['Manipulation']['Entry'] for m in base['Manipulations'] if m['Manipulation']['Race'] == 'Highlander'}, dict(Body=entry, Legs=0))

    def test_clothes_of_a_pack(self):
        c = self.game_with([('Coat', 'e0010', 'top', 0, 0), ('Dress', 'e0012', 'top', 16, 2), ('Hat', 'e0013', 'dwn', 0, 0), ('Gloves', 'e0011', 'glv', 0, 0)], [('e0010', '0201', 'top'), ('e0012', '0201', 'top'), ('e0011', '0101', 'glv')])
        for l in ([], [c[0], c[1]], [c[2]]): self.assertRaises(ValueError, Pack, l, '0201')       # none, twice the same place, no model
        p = Pack([c[3], c[1]], '0201'); self.assertEqual(list(p.options), ['top', 'glv']); self.assertEqual(len(p.notice), 2); self.assertEqual(p.options['glv'][0]['race'], '0101'); self.assertEqual(Pack([c[0]], '0201').notice, [])

    def test_outfit_put_together(self):
        """A one-piece garment takes off what it replaces, and the other way round; the matching set only fills the empty places."""
        from gearweave import wardrobe
        e = lambda n, eq, p, c=0, v=1: dict(name=n, eq=eq, place=p, category=c, variant=v, icon=0); coat, legs, robe, shoes = e('Magic Coat', 'e1', 'top'), e('Magic Legs', 'e1', 'dwn'), e('Robe', 'e2', 'top', 16), e('Magic Shoes', 'e1', 'sho')
        o = wardrobe.add(wardrobe.add({}, legs), coat); self.assertEqual(list(o), ['top', 'dwn']); self.assertEqual(wardrobe.add(o, robe), dict(top=robe)); self.assertEqual(wardrobe.add(dict(top=robe), legs), dict(dwn=legs))
        other = e('Old Boots', 'e1', 'sho', v=2); self.assertEqual(wardrobe.matching(dict(top=coat), [other, legs, robe, shoes, coat]), dict(top=coat, dwn=legs, sho=shoes)); self.assertEqual(wardrobe.matching(dict(top=robe), [e('Robe Legs', 'e2', 'dwn')]), dict(top=robe))

    def test_search_of_clothes(self):
        from gearweave import wardrobe
        w = wardrobe.Wardrobe(); w.fill([dict(name=n, place=p, category=0) for n, p in (('Bas-de-corps d’œuvre', 'dwn'), ('Épée brodée', 'top'), ('Veste brodée', 'top'))]); self.assertEqual([w.search(*x) for x in (('', ''), ('oeuvre bas', ''), ('BRODEE', ''), ('brodee ep', 'top'), ('brodée', 'dwn'))], [3, 1, 2, 1, 0])

    def test_names_without_codes(self):
        """The game cuts long words and binds others with codes: the name shown and searched has none of them."""
        from gearweave import game
        for b, name in ((b'Chemise\x02\x1d\x01\x03traditionnelle', 'Chemise traditionnelle'), (b'Panzer\x02\x16\x01\x03handschuhe', 'Panzerhandschuhe'), (b'\x02\x1a\x02\x02\x03Gration\x02\x1a\x02\x01\x03', 'Gration'), ('Épée brodée '.encode(), 'Épée brodée')): self.assertEqual(game.plain_name(b), name)

    def pieces(self):
        """A coat (0) with a buckle close to it (1), a pouch on that buckle (2), its twin buckle (3), and a hood as large as half the coat (4)."""
        from gearweave import geo
        Y, T, n = [], [], 0
        for w, x, z in ((.40, 0, 0), (.03, .10, .008), (.02, .10, .016), (.03, -.10, .10), (.36, 0, .005)): Y.append(np.array([(x - w / 2, 0, z), (x + w / 2, 0, z), (x + w / 2, w, z), (x - w / 2, w, z)])); T.append(np.array([(0, 1, 2), (0, 2, 3)]) + n); n += 4
        Y, T = np.concatenate(Y), np.concatenate(T); f = geo.Fabric(Y, T); q = Y[T]; area = np.linalg.norm(np.cross(q[:, 1] - q[:, 0], q[:, 2] - q[:, 0]), axis=1) / 2; p = SimpleNamespace(id='top:0', place='top', Y=Y, T=T, fabric=f); p.area_of_pieces = lambda: np.bincount(f.lab[f.w[T[:, 0]]], area, f.lab.max() + 1); return p

    def test_piece_taken_off(self):
        from gearweave import removals
        p = self.pieces(); lab = lambda i: int(p.fabric.lab[p.fabric.w[4 * i]]); at = lambda *i: sorted(map(lab, i)); self.assertEqual(removals.piece_at(p, 0), [lab(0)]); self.assertEqual(sorted(removals.piece_at(p, 0, .012)), at(0, 1, 2)); self.assertEqual(removals.piece_at(p, 8, .012), [lab(2)])       # step by step, never something as large as itself
        self.assertEqual(sorted(removals.piece_at(p, 0, .012, np.array([i // 2 != 1 for i in range(10)]))), at(0)); self.assertEqual(sorted(removals.both_sides(p, [lab(1)])), at(1)); p.Y[12:16, 2] = .008; self.assertEqual(sorted(removals.both_sides(p, [lab(1)])), at(1, 3))

    def test_pieces_unchecked_in_the_list(self):
        """Every piece is in one line of the list and only one; checking a line again brings back this piece, not the others."""
        from gearweave import removals
        p = self.pieces(); groups, little = removals.piece_groups(p, .012); self.assertEqual(sorted(sum(groups, little)), list(range(len(p.area_of_pieces())))); lab = p.fabric.lab[p.fabric.w[p.T[:, 0]]]
        off = lambda g, **k: dict(tool='remove', ids=['top:0'], pieces=list(g), **k); every = range(len(p.area_of_pieces()))
        self.assertEqual((~removals.remaining(p, [off([0]), off([1]), off([0], back=True)])).tolist(), (lab == 1).tolist()); self.assertTrue(removals.remaining(p, [dict(off([]), pieces=None), dict(tool='erase', ids=['top:0'], faces=[0]), off(every, back=True)]).all())

    def test_what_is_left(self):
        """Pieces and rubbed triangles go, and undo brings them back."""
        p = self.pieces(); q = Project.__new__(Project); q._faces = {}; q.T = SimpleNamespace(part_list=[p]); q.edits = [dict(tool='remove', ids=['top:0'], pieces=[int(p.fabric.lab[p.fabric.w[4]])]), dict(tool='erase', ids=['top:0'], faces=[0]), dict(tool='remove', ids=['top:0'], pieces=None)]; left = []
        for q.pos in range(4): left.append(np.flatnonzero(~q.faces(p)).tolist())
        self.assertEqual(left, [[], [2, 3], [0, 2, 3], list(range(10))]); q.pos = 0; self.assertFalse(q.lightened('top')); q.pos = 1; self.assertTrue(q.lightened('top')); self.assertFalse(q.lightened('dwn'))

    def test_foot_flat_in_the_shoe(self):
        """A foot that points up is laid like the foot of the game, and nothing moves above the ankle."""
        from gearweave import bodies
        z, y, x = map(np.ravel, np.meshgrid(np.linspace(-.06, .14, 41), np.linspace(.01, .25, 40), [-.1, .1], indexing='ij')); k = (y < .06) | (np.abs(z + .02) < .04); P = np.stack([x, y, z], 1)[k]; toe = (P[:, 2] > .09).astype(float); foot = lambda P: dict(P=P, W=np.stack([toe, 1 - toe], 1), bone_names=['j_asi_e_l', 'j_asi_d_l'])
        up = P.copy(); up[:, 1] += np.clip(P[:, 2], 0, None) * .13 * (P[:, 1] < .06); r = bodies.lay_flat(foot(up), bodies.flat_foot(foot(up), foot(P))); low = P[:, 1] < .012; self.assertGreater(np.abs(up - P)[low, 1].max(), .015); self.assertLess(np.abs(r - P)[low, 1].max(), .005); np.testing.assert_allclose(r[P[:, 1] > .16], up[P[:, 1] > .16], atol=1e-12)

    def test_sole_on_the_ground(self):
        g = np.linspace(0, .1, 11); x, z = map(np.ravel, np.meshgrid(g, g)); c = (np.arange(10)[:, None] * 11 + np.arange(10)).ravel(); F = np.concatenate([np.stack([c, c + 1, c + 12], 1), np.stack([c, c + 12, c + 11], 1)]); T = Outfit.__new__(Outfit); T.Y = np.concatenate([np.stack([x, 0 * x + h, z], 1) for h in (0, .03)]); T.T = np.concatenate([F, F + 121]); T.covers = {}
        for place, kept in (('sho', True), ('dwn', False)): T.part_list = [SimpleNamespace(Y=T.Y, place=place)]; X = T._ground(T.Y + [0, .01, .002]); self.assertTrue(np.allclose(X[:121, 1], 0 if kept else .01)); self.assertTrue(np.allclose(X[121:, 1], .04)); self.assertTrue(np.allclose(X[:, 2], T.Y[:, 2] + .002))

    def test_known_bodies(self):
        """Names met in real packs: only the known bodies themselves are read, never the bodies derived from them."""
        from gearweave.known_bodies import family_of, race_of, table
        for name, family in (('[HS] The Body SE', 'TBSE'), ('TBSE', 'TBSE'), ('TBSE+', 'TBSE'), ('The Body SE-X IVCS2 V1_1_0', None), ('TBSE-X', None), ('The hrBody 3 IVCS2 4K V1_0_0', 'HR3'), ('HR3', 'HR3'), ('[HS] Tre (Body)', 'Tre+'), ('[HS] [YAS] Tre (Body)', None), ('Rue+', 'Rue+'), ('Bibo+', 'Bibo+'), ('Yet Another Body+', 'YAB+'), ('[HS] LavaBod+', 'LavaBod+'), ('LaRue for YAB+', 'LavaBod+'), ('Uranus Redux (YAB+)', None), ('Yet Another Rue+', None), ('Rue-B', None), ('Bibo+ Yara', None), ('Street Idol', None)): self.assertEqual(family_of(name), family, name)
        self.assertEqual([race_of(f) for f in ('TBSE', 'HR3', 'YAB+')], ['0101', '0901', '0201']); self.assertEqual({r[1]: r[2] for r in table(['Tre+'])}, {f: 'ready' if f == 'Tre+' else 'available' for f in ('TBSE', 'HR3', 'Tre+', 'Bibo+', 'YAB+', 'Rue+', 'LavaBod+')}); self.assertTrue(all(len(r) == 7 for r in table([])))

    def test_one_body_is_enough(self):
        """Any body, with its four places: ready. None, or without gloves: a clear message."""
        from gearweave import bodies, known_bodies
        def index(*f): return [dict(family=x, place=p, race=known_bodies.race_of(x), target=True) for x in f for p in bodies.PLACES]
        for f in ('TBSE', 'HR3', 'Tre+'): bodies._check_complete(index(f))
        for l, word in (([], 'LavaBod'), ([e for e in index('TBSE', 'HR3') if (e['family'], e['place']) != ('HR3', 'glv')], '.')): self.assertRaisesRegex(ValueError, word, bodies._check_complete, l)

    def test_opacity_needs_proof(self):
        from gearweave import game, opacity, textures
        tex = lambda b: struct.pack('<IIHHHH', 0, 0x1450, 8, 8, 1, 1) + bytes(12) + struct.pack('<13I', 80, *[0] * 12) + bytes([b, 0, 0, 255]) * 64
        names = b'chara/x_n.tex\0character.shpk\0'; mtrl = struct.pack('<IHHHHBBBB', 0, 0, 0, len(names), 14, 1, 0, 0, 0) + struct.pack('<HH', 0, 0) + names + struct.pack('<4HI', 0, 0, 0, 1, 0) + struct.pack('<IIB3x', textures.NORMAL, 0, 0)
        def ask(files, attributes=()):
            pack = SimpleNamespace(material_files=lambda part, every: [k for k in files if k.endswith('.mtrl')]); mesh = SimpleNamespace(get=lambda u: np.array([[.1, .1], [.8, .1], [.1, .8]]), tris=np.array([[0, 1, 2]] * 4), subs=[(0, 3, ()), (3, 1, attributes)])
            with patch.object(game, 'read', files.get): return bool(opacity.opaque(pack, SimpleNamespace(T=mesh.tris, ms=[mesh]))[-1])       # the optional piece is the last triangle
        M = 'chara/mt_a.mtrl'; N = 'chara/x_n.tex'; self.assertTrue(ask({M: mtrl, N: tex(255)}))
        for f in ({M: mtrl, N: tex(120)}, {M: mtrl}, {N: tex(255)}, {M: mtrl.replace(b'character.shpk', b'characterglass'), N: tex(255)}): self.assertFalse(ask(f))
        self.assertFalse(ask({M: mtrl, N: tex(255)}, ('atr_tv_a',)))

    def test_notes_of_this_version(self):
        """Every version has its patch notes in the three languages, shown by GitHub on its page, and its place in the changelog and in the application sheet."""
        from gearweave import config, updates
        d = Path(__file__).parent; s = (d / 'packaging' / 'release_notes.md').read_text(encoding='utf-8'); self.assertEqual(s.splitlines()[0], f'# Patch notes · {config.VERSION}'); self.assertIsNotNone(updates.version_key(config.VERSION))
        for l in ('English', 'Français', 'Deutsch'): self.assertIn('\n- ', s.split(f'\n## {l}\n')[1].split('\n## ')[0], l)
        self.assertIn(f'version="{config.VERSION.replace("-", "~")}"', (d / 'packaging' / 'io.github.rootcaster.Gearweave.metainfo.xml').read_text(encoding='utf-8'))
        c = (d / 'CHANGELOG.md').read_text(encoding='utf-8'); self.assertEqual(re.findall(r'(?m)^## \[(\d[^]]*)\]', c)[0], config.VERSION); self.assertIn(f'\n[{config.VERSION}]: ', c)


if __name__ == '__main__': unittest.main()
