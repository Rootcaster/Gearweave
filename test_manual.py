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
        w.p=SimpleNamespace(shape_list=('Medium',), T=SimpleNamespace(part_list=[self.part]),part_names={self.part.id:'Test'},pos=0)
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

    @unittest.skipUnless(os.getenv('QT_QPA_PLATFORM')=='offscreen','offscreen Qt')
    def test_failed_save(self):
        """A project that cannot be written: the window says it, keeps saying it, and asks before leaving."""
        import errno, tempfile
        from pathlib import Path
        from gearweave import interface as ui
        app = ui.QApplication.instance() or ui.application()
        class Outfit:
            full = True; saves = 0; file_path = None
            def save_project(self):
                if self.full: raise OSError(errno.ENOSPC, 'No space left on device')
                self.saves += 1
            def export_pack(self, f): return f
        with tempfile.TemporaryDirectory() as d, patch.object(ui.config, 'BASE', Path(d)), patch.object(ui.config, 'SETTINGS', Path(d) / 'settings.json'), patch.object(ui.config, 'PROJECTS', Path(d) / 'projects'):
            w = ui.MainWindow(); w.show(); w.go_to(w.p_outfit); said = []; asked = []; answers = []
            def answer(b):       # stands for the click of the user
                asked.append(b.text() + b.informativeText()); wanted = answers.pop(0)
                if wanted == 'Save again': w.p.full = False
                b.answer = next(x for x in b.buttons() if x.text() == ui.txt(wanted)); return 0
            with patch.object(ui.QMessageBox, 'exec', answer), patch.object(ui.QMessageBox, 'clickedButton', lambda b: b.answer), patch.object(w, 'show_error', lambda m, d='': said.append(m)):
                # an edit: one message, and a bar that stays
                w.p = p = Outfit(); self.assertFalse(w.save_project()); w.save_project(); app.processEvents(); self.assertEqual(len(said), 1); self.assertIn(ui.txt('The disk is full. Free some space, then try again.'), said[0]); self.assertTrue(w.unsaved_bar.isVisible())
                # leaving or closing: the user can stay, and nothing is lost
                answers[:] = ['Stay here']; w.leave(); self.assertIs(w.p, p); self.assertIs(w.pages.currentWidget(), w.p_outfit)
                answers[:] = ['Stay here']; self.assertFalse(w.close()); self.assertTrue(w.isVisible())
                # the pack is made, the project is not: both are said
                answers[:] = ['Close']; w.write_data(str(Path(d) / 'a.pmp'))
                while w.busy or answers: app.processEvents()
                self.assertIn('a.pmp', asked[-1]); self.assertIn(ui.txt('The pack is complete, but your project could not be saved.'), asked[-1])
                # solved: saved at once, and the bar goes away
                answers[:] = ['Save again']; self.assertTrue(w.save_or_leave()); self.assertEqual(p.saves, 1); self.assertFalse(w.unsaved_bar.isVisible()); n = len(asked)
                p.full = True; w.save_project(quiet=True); p.full = False; w.save_project(); self.assertFalse(w.unsaved_bar.isVisible())
                # given up: the window closes; and a window with nothing to save closes without a question
                p.full = True; w.save_project(quiet=True); answers[:] = ['Leave without saving']; self.assertTrue(w.close()); self.assertIsNone(w.p); self.assertEqual(len(asked), n + 1)
                w.show(); self.assertTrue(w.close()); self.assertEqual(len(asked), n + 1); app.processEvents(); self.assertEqual(len(said), 1)
                # closing during a job that ends without being able to save
                w.show(); w.p = p = Outfit(); w.run_job(lambda d: ui.time.sleep(.1), lambda r: None); answers[:] = ['Stay here']; self.assertFalse(w.close())
                while w.busy: app.processEvents()
                self.assertFalse(w.closing); self.assertTrue(w.isVisible()); self.assertIs(w.p, p); self.assertEqual(answers, [])
                # settings: habits never stop the work, choices are explained
                with patch.object(ui.config, 'write_whole', side_effect=PermissionError(errno.EACCES, 'x', str(Path(d) / 'abc.tmp'))):
                    self.assertEqual(ui.config.remember(a=1), dict(ui.config.read_data(), a=1)); said.clear(); self.assertFalse(w.keep_settings(a=1)); self.assertIn(d, said[0]); self.assertNotIn('.tmp', said[0])
                w.p = None; w.unsaved = ''; w.close()

    def test_stopping_changes_nothing(self):
        """A computation that can be stopped gives the same result, and does stop."""
        from gearweave import geo
        rng = np.random.default_rng(1); g = geo.Grid(rng.random((3000, 3)), .1); Q = rng.random((2500, 3)); calls = []
        class Stop(Exception): pass
        def stop(): raise Stop
        a = g.closest(Q); b = geo.interruptible(lambda: calls.append(1), lambda: g.closest(Q)); self.assertTrue(calls and all(np.array_equal(x, y) for x, y in zip(a, b)))
        with self.assertRaises(Stop): geo.interruptible(stop, lambda: g.closest(Q))
        n = len(calls); g.closest(Q); self.assertEqual(len(calls), n)       # nothing is left behind

    @unittest.skipUnless(os.getenv('QT_QPA_PLATFORM')=='offscreen','offscreen Qt')
    def test_skin_follows_the_fabric(self):
        """The window is free while the skin is computed; other work stops it, waits for its end, and the last state wins."""
        from types import SimpleNamespace
        from gearweave import interface as ui
        app = ui.QApplication.instance() or ui.application(); running = []; done = []; seen = []; broken = []
        class Outfit:
            T = SimpleNamespace(target=lambda f: (dict(P='body', T='faces'), None))
            def frozen(self): return self
            def save_project(self): pass
        def skin_view(p, f, X):
            if broken: raise KeyError('x')
            running.append(1)
            try:
                for _ in range(40): ui.geo._pause(); ui.time.sleep(.005)
                done.append(X['n']); return X['n'], 'skin'
            finally: running.pop()
        def until(c):
            end = ui.time.time() + 10
            while not c(): app.processEvents(); self.assertLess(ui.time.time(), end)
        with patch.object(ui.project, 'skin_view', skin_view), patch.object(ui.MainWindow, 'draw', lambda w: seen.append(w._skin()[0])), patch.object(ui.MainWindow, 'shape_name', lambda w: 'M'):
            w = ui.MainWindow(); w.show(); w.go_to(w.p_outfit); w.skin_wait.setInterval(10); w.p = p = Outfit(); w.X = dict(n=1); w.computed = p, 'M'; idle = lambda: not w.skin_job and not w.l_skin.isVisible()
            self.assertEqual(w._skin()[0], 'body'); w.follow_skin(); until(lambda: running); self.assertFalse(w.busy); self.assertTrue(w.l_skin.isVisible()); until(idle); self.assertEqual((done, seen[-1]), ([1], 1))
            w.follow_skin(); self.assertIsNone(w.skin_job)       # already up to date
            w.X = dict(n=2); w.follow_skin(); until(lambda: running); together = []
            def edited(r): w.X = r; w.draw(); w.follow_skin()
            w.run_job(lambda d: (together.append(len(running)), dict(n=3))[1], edited); until(lambda: 3 in done); until(idle); self.assertEqual((together, done, seen[-1]), ([0], [1, 3], 3)); self.assertIn(1, seen[-3:])       # the former skin in the meantime
            said = []; w.show_error = lambda m, d='': said.append(m); broken.append(1); w.X = dict(n=4); w.follow_skin(); until(lambda: said); until(idle); self.assertEqual((len(said), seen[-1]), (1, 3)); broken.clear()       # said once, not again and again
            w.X = dict(n=5); w.follow_skin(); until(lambda: running); w.go_to(w.p_home); w.stop_skin(); until(idle); self.assertNotIn(5, done)       # another page
            w.go_to(w.p_outfit); w.follow_skin(); until(lambda: running); self.assertFalse(w.close()); until(lambda: not w.isVisible()); self.assertEqual(running, [])
