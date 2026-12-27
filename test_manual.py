import json
import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch
import numpy as np
from gearweave import geo, illustrations, tools


class ManualTools(unittest.TestCase):
    def setUp(self):
        x, faces = illustrations.tube(illustrations._skirt, 24, 21)
        self.part = SimpleNamespace(id='dwn:0', T=faces, Y=x, fabric=geo.Fabric(x,faces))
        self.model = SimpleNamespace(component=lambda key:self.part, part_list=[self.part])
        p = patch.object(tools.trims, 'lay_parts', lambda T, shape, X, **k: X); p.start(); self.addCleanup(p.stop)       # no belt here

    def run_tool(self, name, value, local=False):
        p = self.part
        x = p.Y.copy()
        op = dict(tool=name, amount=value, ids=[p.id])
        if local:
            op.update(centre=[p.id,250],reach=.05)
        result = tools.apply_edit(self.model,'Middy',{p.id:x},json.loads(json.dumps(op)))[p.id]
        self.assertTrue(np.array_equal(x,p.Y))
        self.assertTrue(np.isfinite(result).all())
        if local:
            far = np.linalg.norm(x-x[250],axis=1)>.061
            np.testing.assert_array_equal(x[far], result[far])
        return result

    def test_controls(self):
        for key,(lo,hi,start,unit,step) in tools.SCULPT.items():
            with self.subTest(tool=key):
                np.testing.assert_allclose(self.run_tool(key,0,key in tools.POINT_TOOLS), self.part.Y,atol=1e-12)
                for amount in (lo,hi,start):
                    self.run_tool(key,amount,True)
                self.assertGreater(np.abs(self.run_tool(key,start,key in tools.POINT_TOOLS)-self.part.Y).max(),1e-7)
        np.testing.assert_allclose(np.ptp(self.run_tool('axis_scale',[10,-20,30]),0),np.ptp(self.part.Y,0)*[1.1,.8,1.3])

    def test_top_stays_fixed(self):
        for name in ('lean','twist','train','hem','flare','cinch'):
            np.testing.assert_allclose(self.run_tool(name,10)[:25],self.part.Y[:25],atol=1e-12)

    def test_groups(self):
        self.assertCountEqual([k for g in tools.GROUPS.values() for k in g],tools.TOOLS.keys())

    @unittest.skipUnless(os.getenv('QT_QPA_PLATFORM')=='offscreen','offscreen Qt')
    def test_editor(self):
        from gearweave import interface as ui
        app=ui.QApplication.instance() or ui.application()
        w=ui.MainWindow()
        self.assertEqual(w.editor_split.indexOf(w.advanced),2); self.assertEqual(w.editor_split.indexOf(w.options),0)
        self.assertIn(ui.txt('Workshop'),[l.text() for l in w.advanced.findChildren(ui.QLabel)])
        self.assertFalse(hasattr(w.v2,'circles'))
        self.assertFalse(hasattr(w,'guide_fix'))
        w.compare_box.click()
        self.assertTrue(w.v1.isHidden())
        w.thumbnail=lambda *args:ui.QPixmap()
        w._drawing=lambda *args:ui.QPixmap()
        w.draw=lambda:None
        w.p=SimpleNamespace(T=SimpleNamespace(part_list=[self.part]),part_names={self.part.id:'Test'},pos=0)
        w.X={self.part.id:self.part.Y}
        w.choose_part(self.part.id)
        w.search.setText(ui.txt(tools.TOOLS['twist'][0]))
        matches=[b for _,_,buttons in w.catalog for b in buttons if not b.isHidden()]
        self.assertEqual(len(matches),1)
        matches[0].click()
        self.assertEqual(w.tool,'twist')
        self.assertEqual(w.tool_actions.count(),1)
        w.pick_tool(None)
        w.search.clear()
        self.assertEqual(sum(not b.isHidden() for _,_,bs in w.catalog for b in bs),len(tools.TOOLS))
        w.list_parts()
        self.assertIsNone(w.sel)
        w.p=None
        w.close()

    @unittest.skipUnless(os.getenv('QT_QPA_PLATFORM')=='offscreen','offscreen Qt')
    def test_manual_top_selection(self):
        from gearweave import interface as ui
        def offers(place, family): return [dict(title=t) for t in ('Medium', 'Large')]
        cat = SimpleNamespace(families=lambda: ['Rue+'], known=lambda: ['Rue+'], offers=offers, usual=lambda place, family, chest=None: offers(place, family)[0])
        kept = {}
        for p in (patch.object(ui.bodies, 'Catalogue', lambda: cat), patch.object(ui.config, 'read_data', lambda: dict(kept)), patch.object(ui.config, 'write_data', lambda **k: kept.update(k))): p.start(); self.addCleanup(p.stop)
        app = ui.QApplication.instance() or ui.application()
        w = ui.MainWindow()
        w.outfit = {'top': dict(name='Coat', place='top', category=0, eq='e0010', variant=1, icon=0)}
        with patch.object(ui, 'Pack', lambda clothes, race: SimpleNamespace(notice=[], race=race, options={'top': [{}]})):
            w.show_choices()
        self.assertEqual(w.pack.race, '0201')
        for box in w.c_shapes.values():
            box.setChecked(False)
        self.assertFalse(w.convert_action.isEnabled())
        next(iter(w.c_shapes.values())).setChecked(True)
        self.assertTrue(w.convert_action.isEnabled())
        self.assertEqual([t for t, c in w.c_legs.items() if c.isChecked()], ['Medium'])
        w.c_legs['Large'].setChecked(True)
        with patch.object(ui.project, 'goal_for', lambda family, chests, legs, **k: (chests, legs)):
            self.assertEqual(w.goal(), (['Medium'], ['Medium', 'Large']))
        self.assertEqual(kept['targets']['Rue+']['dwn'], ['Medium', 'Large'])
        for box in w.c_legs.values():
            box.setChecked(False)
        self.assertFalse(w.convert_action.isEnabled())
        w.close()

    def test_settings_and_messages(self):
        """The settings survive a damaged file, and an error says what is wrong."""
        import tempfile
        from pathlib import Path
        from zipfile import BadZipFile
        from gearweave import config, interface as ui
        with tempfile.TemporaryDirectory() as d, patch.object(config, 'BASE', Path(d)), patch.object(config, 'SETTINGS', Path(d) / 'settings.json'):
            config.write_data(mods='é'); self.assertEqual(config.write_data(game_dir='B'), dict(mods='é', game_dir='B')); self.assertEqual([x.name for x in Path(d).iterdir()], ['settings.json'])
            for damaged in ('[]', '{"mods": "A', ''):
                config.SETTINGS.write_text(damaged, encoding='utf-8'); self.assertEqual(config.read_data(), {}); self.assertEqual(config.write_data(mods='A'), dict(mods='A'))
        self.assertEqual(ui.reason(BadZipFile('x')), ui.reason(EOFError())); self.assertNotIn('Errno', ui.reason(FileNotFoundError(2, 'x', 'a.pmp'))); self.assertIn('a.pmp', ui.reason(PermissionError(13, 'x', 'a.pmp')))
        self.assertEqual(ui.reason(FileNotFoundError('own words')), 'own words'); self.assertEqual(ui.reason(ValueError('own words')), 'own words'); self.assertEqual(ui.reason(KeyError('x')), ui.txt('An unexpected problem occurred.'))

    @unittest.skipUnless(os.getenv('QT_QPA_PLATFORM')=='offscreen','offscreen Qt')
    def test_language_and_boxes(self):
        """The language chosen in the window is kept, and an empty box can be seen."""
        from gearweave import interface as ui
        app = ui.QApplication.instance() or ui.application()
        before = ui.language.code(); kept = {}; w = ui.MainWindow()
        with patch.object(ui.config, 'write_data', lambda **k: kept.update(k)): w.change_language('de')
        self.assertEqual((kept.get('language'), ui.language.code()), ('de', 'de')); app.main_window.close(); ui.language.choose(before)
        box = ui.QCheckBox(''); box.resize(40, 30); box.setStyleSheet(''); box.show(); app.processEvents(); image = box.grab().toImage(); light = [image.pixelColor(x, y).lightnessF() for x in range(image.width()) for y in range(image.height())]
        self.assertGreater(max(light), .5); box.close()

    def test_language_at_start(self):
        """A real start: the option wins, then the language that was kept, then the one of the computer."""
        import json, subprocess, sys, tempfile
        from pathlib import Path
        start = "import sys; from PySide6.QtWidgets import QApplication; QApplication.exec = lambda *a: 0; from gearweave import __main__ as m, language; sys.argv = ['gearweave'] + sys.argv[1:]; m.main(); print('language', language.code())"
        def language_of(kept, *options):
            with tempfile.TemporaryDirectory() as d:
                (Path(d) / 'settings.json').write_text(json.dumps(dict(updates=False, **kept)), encoding='utf-8')
                r = subprocess.run([sys.executable, '-c', start, *options], env={**os.environ, 'GEARWEAVE_HOME': d, 'QT_QPA_PLATFORM': 'offscreen', 'LC_ALL': 'fr_FR.UTF-8', 'LANGUAGE': 'fr'}, cwd=Path(__file__).parent, capture_output=True, text=True, timeout=60)
                self.assertIn('language ', r.stdout, r.stderr); return r.stdout.split('language ')[-1].strip()
        self.assertEqual(language_of(dict(language='de')), 'de'); self.assertEqual(language_of(dict(language='de'), '--lang', 'en'), 'en')
        if sys.platform.startswith('linux'): self.assertEqual(language_of({}), 'fr')
