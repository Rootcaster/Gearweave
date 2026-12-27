"""Gearweave window: a simple path by default, full tools in advanced mode."""
import errno, json, re, sys, threading, time, traceback, zlib
from html import escape
from pathlib import Path
from zipfile import BadZipFile
import numpy as np
from PySide6.QtCore import QBuffer, QEvent, QFile, QLibraryInfo, QLocale, QSize, QStandardPaths, Qt, QThread, QTimer, QTranslator, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QIcon, QPalette, QColor, QPixmap, QSurfaceFormat, QKeySequence, QShortcut
from PySide6.QtWidgets import (QApplication, QButtonGroup, QCheckBox, QComboBox, QDialog, QDoubleSpinBox, QFileDialog, QFrame, QGridLayout, QGroupBox, QHBoxLayout, QInputDialog, QLabel, QLineEdit, QListView, QListWidget, QMainWindow, QMessageBox, QProgressBar, QPushButton, QScrollArea, QSizePolicy, QSlider, QSplitter, QStackedWidget, QTextBrowser, QVBoxLayout, QWidget)
from . import help_text, config, bodies, geo, illustrations, known_bodies, language, tools, pictures, project, removals, renderer, toggles, trims, updates, wardrobe, game
from .phrases import phrase
from .texts import TEXTS
from .bodies import PLACES, menu_order
from .language import LANGUAGES, txt
from .pack import NAMES, Pack
from .viewer import Viewer
from .eta import Estimate, duration
COLOURS = [(.78, .40, .39), (.36, .56, .77), (.85, .70, .34), (.47, .68, .49), (.63, .49, .74), (.85, .57, .34), (.42, .68, .70), (.72, .55, .45)]; SKIN = (.89, .76, .68)
STYLE = Path(__file__).with_name('gearweave.qss').read_text(encoding='utf-8')

class Cancelled(Exception): pass


DAMAGED = BadZipFile, zlib.error, EOFError, NotImplementedError, json.JSONDecodeError, UnicodeDecodeError
def reason(e):
    """What to tell the user about an error, in the language of the interface."""
    if isinstance(e, DAMAGED): return txt('This file cannot be read: it is damaged, incomplete or not a mod. Download it again, then try once more.')
    if isinstance(e, FileNotFoundError) and e.filename: return txt('This file no longer exists: {file_path}', file_path=e.filename)
    if isinstance(e, OSError) and e.errno in (errno.ENOSPC, errno.EDQUOT): return txt('The disk is full. Free some space, then try again.')
    if isinstance(e, OSError) and e.filename and (isinstance(e, PermissionError) or e.errno == errno.EROFS): return txt('Access to this file or folder is denied: {file_path}', file_path=Path(e.filename).parent if str(e.filename).endswith('.tmp') else e.filename)       # .tmp: the name used while writing says nothing to the user
    return str(e) if isinstance(e, (ValueError, OSError)) else txt('An unexpected problem occurred.')


class Job(QThread):
    """Background work. The function receives the job itself: job(text) reports progress, job.tick() stops here if the user cancelled."""
    completed = Signal(object); failed = Signal(str, str); said = Signal(str); stopped = Signal()
    def __init__(self, f, can_cancel=False): super().__init__(); self.f = f; self.can_cancel = can_cancel; self.cancelled = False
    def __call__(self, t): self.tick(); self.said.emit(t)
    def tick(self):
        if self.can_cancel and self.cancelled: raise Cancelled
    def run(self):
        try: r = self.f(self)
        except Cancelled: self.stopped.emit()
        except Exception as e: self.failed.emit(reason(e), traceback.format_exc())
        else: self.completed.emit(r)


def make_button(t, f=None, primary=False, help_text=''):
    b = QPushButton(txt(t) if t in TEXTS else t); b.setObjectName('p' if primary else ''); b.setToolTip(txt(help_text) if help_text else '')
    if f: b.clicked.connect(lambda *_: f())
    return b
def label(t, title='', folded=True): l = QLabel(txt(t) if t in TEXTS else t); l.setObjectName(title); l.setWordWrap(folded); return l
def column(*w, margin=0, gap=8):
    l = QVBoxLayout(); l.setContentsMargins(*(margin,) * 4); l.setSpacing(gap)
    for x in w: l.addLayout(x) if isinstance(x, (QVBoxLayout, QHBoxLayout, QGridLayout)) else l.addStretch(1) if x is None else l.addWidget(x)
    return l
def row(*w): l = QHBoxLayout(); [l.addStretch(1) if x is None else l.addLayout(x) if isinstance(x, (QVBoxLayout, QHBoxLayout)) else l.addWidget(x) for x in w]; return l
def row_widget(*w): x = page(row(*w)); x.layout().setContentsMargins(0, 0, 0, 0); return x
def page(l): w = QWidget(); w.setLayout(l); return w
def empty(l):
    while l.count():
        i = l.takeAt(0)
        if i.widget(): i.widget().hide(); i.widget().deleteLater()
        elif i.layout(): empty(i.layout())


def version_text(): return txt('Version {number} · Alpha {alpha}', number=config.VERSION.split('-')[0], alpha=config.VERSION.rsplit('.', 1)[-1])


class MainWindow(QMainWindow):
    update_read = Signal(object, bool)
    def __init__(self):
        super().__init__(); self.setWindowTitle('Gearweave'); self.resize(1320, 860); self.jobs = []; self.new_version = None; self.update_read.connect(self._update_read); self.p = None; self.busy = False; self.token = 0; self.tmp = None; self.sel = None; self.tool = None; self.hidden_items = set(); self.closing = False; self.outfit = {}; self.marked = None
        self.pages = QStackedWidget(); self.setCentralWidget(self.pages); self.p_setup, self.p_home, self.p_choices, self.p_wait, self.p_outfit, self.p_bodies = [self._page(f) for f in (self._build_setup, self._build_home, self._build_choices, self._build_wait, self._build_outfit, self._build_bodies)]
        for k, f in ((QKeySequence.Undo, self.undo), (QKeySequence.Redo, self.redo)): QShortcut(k, self, f)
        self.show_home() if bodies.ready() else self.go_to(self.p_setup)
        if bodies.ready() and bodies.outdated() and Path(self.e_mods.text().strip() or '?').is_dir(): self.run_setup()
    def _page(self, f): w = QWidget(); self.pages.addWidget(w); f(w); return w
    def go_to(self, w): self.pages.setCurrentWidget(w)

    def language_menu(self):
        c = QComboBox(); [c.addItem(n, k) for k, n in LANGUAGES.items()]; c.setCurrentIndex(c.findData(language.code())); c.setAccessibleName('Language'); c.activated.connect(lambda _: self.change_language(c.currentData())); return c
    def change_language(self, l):
        if l == language.code(): return
        config.remember(language=l)
        language.choose(l); translate_qt(QApplication.instance()); n = MainWindow(); n.new_version = self.new_version; n.setGeometry(self.geometry()); n.show(); QApplication.instance().main_window = n; t = self.stop_skin(); t and t.wait(); self.skin_job = None; self.close(); self.deleteLater()

    # ----- background work
    def run_job(self, f, completed, wait_page=None, failed=None, can_cancel=False, estimate=None):
        if wait_page: self.before = self.pages.currentWidget(); self.l_wait.setText(txt('Converting') if estimate else txt(wait_page)); self.l_det.setText(''); self.go_to(self.p_wait)
        if wait_page:
            self.wait_start = time.monotonic()
            self.time_key, initial = estimate or (wait_page, None)
            self.history = config.read_data().get('durations', {})
            self.forecast = Estimate(self.history.get(self.time_key, []), initial)
            self.wait_bar.setRange(0, 0)
            self.wait_timer.start()
        self.set_busy(True); t = Job(self.after_skin(f), can_cancel); self.jobs.append(t); t.said.connect(self.l_det.setText); self.b_cancel.setVisible(can_cancel); self.b_cancel.setEnabled(True)
        if wait_page:
            self.wait_job = t
            t.fraction = 0.
            self.update_time()
        def ok(r):
            if self._finished(t): return
            if t.can_cancel and t.cancelled:
                if wait_page: self.go_to(self.before)
                return
            try:
                if wait_page:
                    samples = self.history.setdefault(self.time_key, [])
                    samples.append(round(time.monotonic() - self.wait_start, 2))
                    del samples[:-7]
                    try:
                        config.write_data(durations=self.history)
                    except OSError:
                        pass
                completed(r)
            except Exception:
                if wait_page: self.go_to(self.before)
                self.show_error(txt('An unexpected problem occurred.'), traceback.format_exc())
        def halted():
            if not self._finished(t): self.go_to(self.before)
        def ko(m, d):
            if self._finished(t): return
            if wait_page: self.go_to(self.before)
            (failed or self.show_error)(m, d)
        t.completed.connect(ok); t.failed.connect(ko); t.stopped.connect(halted); self._guard = getattr(self, '_guard', [])[-6:] + [t]; t.start()
    def _finished(self, t):
        """Common end of a job. True if the window was waiting for it to close."""
        self.wait_timer.stop()
        self.set_busy(False); self.jobs.remove(t) if t in self.jobs else None
        if self.closing: self.save_project(quiet=True); self.close()
        return self.closing
    def cancel(self):
        self.b_cancel.setEnabled(False); self.l_det.setText(txt('Stopping…'))
        for t in self.jobs: t.cancelled = True
    def set_busy(self, v): self.busy = v; self.c_shape.setEnabled(not v); self.c_legs_shown.setEnabled(not v); self.b_references.setEnabled(not v); self.b_textures.setEnabled(not v); self.toolbar.setVisible(v); self.options.setEnabled(not v); self.advanced.setEnabled(not v); self.footer.setEnabled(not v)
    def show_error(self, m, d=''):
        b = QMessageBox(QMessageBox.Warning, 'Gearweave', m, parent=self)
        if d:
            b.setDetailedText(d)
        self.dialog = b
        b.exec()
    def keep_settings(self, **kw):
        """Settings chosen by the user. True if they were written."""
        try: config.write_data(**kw); return True
        except OSError as e: self.show_error(txt('Your settings could not be saved.') + '\n\n' + reason(e)); return False

    def closeEvent(self, e):
        if self.stop_skin() or any(t.isRunning() for t in self.jobs):       # close by itself as soon as the work is finished or stopped
            self.closing = True; self.cancel(); self.l_info.setText(txt('Gearweave will close as soon as this step is finished.')); self.l_det.setText(txt('Gearweave will close as soon as this step is finished.')); e.ignore(); return
        if not self.save_or_leave(): self.closing = False; self.l_info.setText(''); self.follow_skin(); e.ignore(); return
        e.accept()

    # ----- setup
    def _build_setup(self, w):
        m, j = config.guess_folders(); self.e_mods, self.e_game = QLineEdit(m), QLineEdit(j)
        def ch(e, t): return row(e, make_button('Browse…', lambda: (d := QFileDialog.getExistingDirectory(self, txt(t), e.text())) and e.setText(d)))
        self.l_bodies = label('', 's')
        w.setLayout(column(row(make_button(txt('‹  Clothes'), self.show_home) if bodies.ready() else None, None, self.language_menu()), None, label(txt('Gearweave   /   Settings'), 't'), label('This program fits the clothes of the game to the body you installed. Before you start, it has to read this body on your computer. None of your files leave your computer.', 's'), label('<b>Your Penumbra mod folder</b> (it must contain at least one of the supported bodies)'), ch(self.e_mods, 'Penumbra mod folder'), label('<b>Game folder</b> (the one that contains “game”)'), ch(self.e_game, 'Final Fantasy XIV folder'), self._build_updates(), self.l_bodies, row(make_button('Add a body from a file…', self.add_body, help_text='For a body that is not installed in Penumbra: choose its .pmp file.'), None, make_button('Read the bodies', self.run_setup, True)), None, margin=80, gap=14)); self.list_bodies()
    def list_bodies(self):
        f = ', '.join(bodies.Catalogue().known()); self.l_bodies.setText('' if not f else txt('Bodies ready: {items_list}', items_list=f) if bodies.ready() else txt('Added: {items_list}. Now click Read the bodies.', items_list=f))
    def run_setup(self):
        m, j = self.e_mods.text().strip(), self.e_game.text().strip()
        if self.keep_settings(mods=m, game_dir=j): self.run_job(lambda d: bodies.run_setup(m, j, d), lambda r: (self.list_bodies(), self.show_home()), 'Reading the installed bodies')
    def add_body(self):
        f, _ = QFileDialog.getOpenFileName(self, txt('Choose a body'), str(Path.home()), txt('Penumbra pack (*.pmp)'))
        if f: self.run_job(lambda d: bodies.add_body(f), lambda n: (self.list_bodies(), self.show_bodies() if bodies.ready() else self.go_to(self.p_setup)), 'Reading the installed bodies')       # at the first launch, the bodies are still to be read

    # ----- list of the bodies
    def _build_bodies(self, w):
        self.body_filter = QLineEdit(); self.body_filter.setPlaceholderText(txt('Search a body…')); self.body_filter.setClearButtonEnabled(True); self.body_filter.textChanged.connect(lambda _: self.fill_bodies())
        self.body_state = QComboBox(); [self.body_state.addItem(txt(t), k) for k, t in (('', 'All bodies'), ('ready', 'Ready'), ('available', 'To download'), ('missing', 'Not found'))]; self.body_state.activated.connect(lambda _: self.fill_bodies())
        self.body_legend = QHBoxLayout(); self.body_rows = QVBoxLayout(); self.body_rows.setSpacing(6); g = QScrollArea(); g.setWidgetResizable(True); g.setWidget(page(self.body_rows)); self.body_scroll = g
        w.setLayout(column(row(make_button(txt('‹  Clothes'), self.show_home), None, make_button('Read my bodies again', self.run_setup, help_text='After installing a body in Penumbra.'), make_button('Add a body from a file…', self.add_body, True, 'For a body that is not installed in Penumbra: choose its .pmp file.')), label(txt('Bodies'), 't'), label('Gearweave needs at least one of these bodies. To add one, download it from its page, then install it in Penumbra or add its file here.', 's'), self.body_legend, row(self.body_filter, self.body_state), g, margin=24, gap=12))
    def show_bodies(self): self.fill_bodies(); self.go_to(self.p_bodies)
    def fill_bodies(self):
        empty(self.body_rows); empty(self.body_legend); l = known_bodies.table(bodies.Catalogue().known()); states = dict(ready=('dot_ready', 'Ready'), available=('dot_available', 'To download'), missing=('dot_missing', 'Not found')); word, only = self.body_filter.text().strip().lower(), self.body_state.currentData(); last = 0; shown = 0
        for k, (dot, t) in states.items(): self.body_legend.addWidget(label('●', dot, False)); self.body_legend.addWidget(label(f'{txt(t)}  {sum(x[2] == k for x in l)}', '', False)); self.body_legend.addSpacing(18)
        self.body_legend.addStretch(1)
        for group, name, state, url, access, remark, names in l:
            if word not in f'{name} {names}'.lower() or only and state != only: continue
            if group != last: self.body_rows.addWidget(label(txt(group or 'Your other bodies'), 'q')); last = group
            detail = [txt(states[state][1])] + ([txt('free, no account' if access == known_bodies.FREE else 'the site may ask you to sign in')] if state == 'available' else [txt('named by some outfits, no page found')] if state == 'missing' else []) + ([txt(remark, names=names) if names else txt(remark)] if remark else [])
            line = row_widget(label('●', states[state][0], False), label(name, 'body_name', False), label('  ·  '.join(detail), 's', False), None, *([make_button('Open its page', lambda u=url: QDesktopServices.openUrl(QUrl(u)))] if url else [])); line.setObjectName('body_row'); self.body_rows.addWidget(line); shown += 1
        if not shown: self.body_rows.addWidget(label('No body with this name.', 's'))
        self.body_rows.addStretch(1)

    # ----- home
    def _build_home(self, w):
        self.library = QStackedWidget(); self.wardrobe = wardrobe.Wardrobe(self)
        self.files = QListView(); self.files.setModel(self.wardrobe); self.files.setIconSize(QSize(40, 40)); self.files.setUniformItemSizes(True); self.files.setObjectName('wardrobe')
        self.files.activated.connect(lambda i: self.wear(i.data(Qt.UserRole))); self.files.selectionModel().currentChanged.connect(lambda i, _: self.add_item.setEnabled(i.isValid()))
        self.places = QComboBox(); [self.places.addItem(txt(t), k) for k, t in (('', 'Every place'), *((p, NAMES[p]) for p in PLACES))]; self.places.activated.connect(lambda _: self.filter_clothes())
        self.filter = QLineEdit(); self.filter.setPlaceholderText(txt('Search a garment by its name…')); self.filter.setClearButtonEnabled(True); self.filter.textChanged.connect(lambda _: self.filter_clothes()); self.filter.returnPressed.connect(self.wear_selected)
        self.counter = label('', 's', False); self.add_item = make_button('Add to the outfit', self.wear_selected)
        clothes = page(column(label('Clothes of the game', 't'), label('Choose one garment per place. Double-click to add it to your outfit.', 's'), row(self.filter, self.places), self.files, row(self.counter, None, self.add_item), margin=24, gap=15)); clothes.setObjectName('card')
        self.slots = QVBoxLayout(); self.slots.setSpacing(8); self.b_set = make_button('Take the matching set', self.wear_set, help_text='Adds the garments of the same set to the empty places.'); self.open_item = make_button('Choose the body  →', self.show_choices, True); self.l_slots = label('', 's')
        chosen = page(column(label('Your outfit', 'q'), self.slots, self.b_set, self.l_slots, None, self.open_item, margin=20, gap=12)); chosen.setObjectName('card'); chosen.setFixedWidth(310)
        body = page(row(clothes, chosen)); body.layout().setContentsMargins(0, 0, 0, 0); body.layout().setSpacing(16)
        self.library.addWidget(body)
        self.recent = QVBoxLayout()
        self.t_rec = label('', 'q')
        g = QScrollArea()
        g.setWidgetResizable(True)
        g.setWidget(page(self.recent))
        self.library.addWidget(page(column(label(txt('Saved projects'), 't'), self.t_rec, g, margin=20)))
        icon = QLabel()
        icon.setPixmap(QIcon(str(Path(__file__).with_name('gearweave.svg'))).pixmap(46,46))
        self.sections = QButtonGroup(self)
        nav = []
        for i, name in enumerate((txt('Clothes'), txt('My projects'))):
            b = make_button(name, lambda i=i: self.library.setCurrentIndex(i))
            b.setObjectName('nav')
            self.sections.addButton(b, i)
            b.setCheckable(True)
            nav.append(b)
        nav[0].setChecked(True)
        motto = label(txt(phrase()), 'phrase')
        motto.setMinimumHeight(2 * motto.fontMetrics().lineSpacing())       # one or two lines: the buttons below stay in place
        motto.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        rail = page(column(row(icon,label('Gearweave','brand',False),None), motto,
            *nav, make_button('Bodies', self.show_bodies, help_text='The bodies Gearweave knows, with a dot: ready or to download.'), None, make_button('Settings',lambda: self.go_to(self.p_setup)),
            row(make_button('Help',self.help_text),make_button('About',self.about)),
            self.language_menu(), label(version_text(), 's', False), margin=20,gap=14))
        rail.setObjectName('rail')
        rail.setFixedWidth(266)
        layout = QHBoxLayout(w)
        layout.setContentsMargins(18,18,18,18)
        layout.setSpacing(16)
        layout.addWidget(rail)
        layout.addWidget(self.library,1)

    # ----- the outfit put together
    def filter_clothes(self):
        n = self.wardrobe.search(self.filter.text(), self.places.currentData()); self.counter.setText(txt('{n} garments' if n > 1 else '{n} garment', n=n) if n else txt('No garment with this name.')); self.files.scrollToTop(); i = self.wardrobe.index(0); self.files.setCurrentIndex(i if n and self.filter.text() else self.wardrobe.index(-1)); self.add_item.setEnabled(bool(n and self.filter.text()))
    def fill_clothes(self):
        if self.wardrobe.every: return
        try: self.wardrobe.fill(game.items(language.code()))
        except Exception: return self.show_error(txt('The clothes of the game could not be read. Check the game folder in the settings.'), traceback.format_exc())
        saved = [tuple(x) for x in config.read_data().get('outfit') or []]; self.outfit = {}
        for e in self.wardrobe.every:
            if (e['eq'], e['place'], e['variant'], e['icon']) in saved and e['place'] not in self.outfit: self.outfit = wardrobe.add(self.outfit, e)
        self.filter_clothes(); self.show_slots()
    def wear(self, e): self.outfit = wardrobe.add(self.outfit, e); self.show_slots()
    def wear_selected(self):
        i = self.files.currentIndex()
        if i.isValid(): self.wear(i.data(Qt.UserRole))
    def wear_set(self): self.outfit = wardrobe.matching(self.outfit, self.wardrobe.every); self.show_slots()
    def take_off(self, place): self.outfit = {p: e for p, e in self.outfit.items() if p != place}; self.show_slots()
    def show_slots(self):
        empty(self.slots); config.remember(outfit=[(e['eq'], e['place'], e['variant'], e['icon']) for e in self.outfit.values()])
        for p in PLACES:
            e = self.outfit.get(p); w = next((x for x in self.outfit.values() if p in wardrobe.covered(x)), None); self.slots.addWidget(self._garment(p, e, w))
        self.open_item.setEnabled(bool(self.outfit)); self.b_set.setEnabled(bool(self.outfit) and len(wardrobe.matching(self.outfit, self.wardrobe.every)) > len(self.outfit)); self.l_slots.setText('' if self.outfit else txt('Nothing chosen yet.'))
    def _garment(self, place, e, one_piece=None, fixed=False):
        """One line of the outfit: icon, place, name."""
        c = QFrame(); c.setObjectName('c'); im = QLabel(); im.setFixedSize(40, 40); e and im.setPixmap(wardrobe.icon(e).pixmap(40, 40)); name = label(e['name'] if e else txt('Covered by the one-piece garment') if one_piece else '—', '' if e else 's'); x = make_button('✕', lambda: self.take_off(place)); x.setFixedWidth(34); x.setAccessibleName(txt('Remove')); x.setVisible(bool(e) and not fixed); l = row(im, column(label(NAMES[place], 'eyebrow', False), name, gap=1), x); l.setStretch(1, 1); c.setLayout(l); return c

    def show_home(self):
        self.fill_clothes()
        self.setWindowTitle("Gearweave")
        empty(self.recent); fs = sorted(config.PROJECTS.glob('*.json'), key=lambda f: -f.stat().st_mtime)[:30] if config.PROJECTS.exists() else []; self.t_rec.setText(txt('Your projects will appear here after your first conversion.') if not fs else txt('Resume a conversion'))
        for f in fs:
            try: d = json.loads(f.read_text(encoding='utf-8'))
            except ValueError: continue
            c = QFrame(); c.setObjectName('c'); n = len(d['edits']); packs = project.created_packs(d); c.setLayout(row(column(label(f'<b>{d['title']}</b>', folded=False), label(' · '.join((d['date'], txt('{n} correction' if n < 2 else '{n} corrections', n=n), txt('{n} pack created' if len(d['exports']) < 2 else '{n} packs created', n=len(d['exports'])) if d.get('exports') else txt('no pack yet'))), 's', False), gap=2), None, make_button('Remove from the list', lambda f=f, t=d['title']: self.remove_outfit(f, t), help_text='Your files are not touched.'), *([make_button('Delete the converted pack…', lambda f=f, l=packs: self.delete_packs(f, l), help_text='Only the pack created by Gearweave. The game is never touched.')] if packs else []), make_button('I saw a problem in game' if d.get('exports') else 'Continue', lambda f=f: self.open_project(f)))); self.recent.addWidget(c)
        self.recent.addStretch(1); self.go_to(self.p_home); QTimer.singleShot(0, self.offer_update)
    def remove_outfit(self, f, title):
        b = QMessageBox(QMessageBox.Question, 'Gearweave', txt('Remove <b>{title}</b> from the list?', title=escape(title)), parent=self); b.setInformativeText(txt('The packs already created stay on your computer. To correct this outfit again, you will have to convert it again.')); ok = b.addButton(txt('Remove'), QMessageBox.AcceptRole); b.addButton(txt('Cancel'), QMessageBox.RejectRole); self.dialog = b; b.exec()
        if b.clickedButton() is not ok: return
        try: project.forget(f)
        except OSError as e: return self.show_error(txt('This outfit could not be removed: {reason}', reason=e))
        if self.p and self.p.file_path == f: self.p = None       # otherwise it would be saved again
        self.show_home()
    def delete_packs(self, f, packs):
        """Move created packs to the trash, after the user has seen their names."""
        D = QDialog(self); D.setWindowTitle('Gearweave'); D.setMinimumWidth(560); boxes = {g: QCheckBox(g.name.replace('&', '&&')) for g in packs}; go = make_button('Move to the trash', D.accept, True)
        for g, c in boxes.items(): c.setChecked(len(packs) == 1); c.setToolTip(str(g)); c.toggled.connect(lambda _: go.setEnabled(any(c.isChecked() for c in boxes.values())))
        go.setEnabled(len(packs) == 1); D.setLayout(column(label('<b>Delete these packs created by Gearweave?</b>'), *boxes.values(), label('They go to the trash. The outfit in this list and what is already installed in Penumbra are not touched.', 's'), row(None, make_button('Cancel', D.reject), go), margin=20, gap=12)); self.dialog = D
        if D.exec() != QDialog.Accepted: return
        gone = []; kept = []
        for g, c in boxes.items():
            if c.isChecked(): (gone if QFile(str(g)).moveToTrash() else kept).append(g)
        if gone:
            try: project.forget_packs(f, gone)
            except (OSError, ValueError): pass
            if self.p and self.p.file_path == f: self.p.exports = [e for e in self.p.exports if Path(e) not in gone]
        self.show_home()
        if kept: self.show_error(txt('These packs could not be moved to the trash, so they are still there: {items_list}', items_list=', '.join(str(g) for g in kept)))
    def open_project(self, f): self.run_job(lambda d: project.Project.open_project(f, d), self.show_outfit, 'Reopening your outfit', can_cancel=True)
    # ----- choosing the body
    def _build_choices(self, w):
        self.g_choices = QVBoxLayout(); self.l_notice = label('', 's'); g = QScrollArea(); g.setWidgetResizable(True); g.setWidget(page(self.g_choices))
        options = page(column(label(txt('01    /    YOUR OUTFIT'),'eyebrow'), g, self.l_notice, margin=22,gap=14))
        options.setObjectName('card')
        self.g_choices.setSpacing(14)
        self.c_family = QComboBox(); self.c_family.activated.connect(lambda _: self.choose_family(self.c_family.currentData())); self.g_target = QVBoxLayout(); self.g_target.setSpacing(10); self.c_shapes = {}; self.c_legs = {}; self.c_pieces = {}
        self.l_wearers = label('', 's'); t = QScrollArea(); t.setWidgetResizable(True); t.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff); t.setWidget(page(self.g_target)); self.convert_action = make_button('Convert', self.convert_all, True)
        shapes = page(column(label(txt('02    /    NEW BODY'),'eyebrow'), self.c_family, self.l_wearers, t, self.convert_action, margin=22, gap=12))
        shapes.setObjectName('card')
        shapes.setFixedWidth(380)
        w.setLayout(column(row(make_button('‹  Clothes', self.show_home),None,label(txt('GEARWEAVE    /    SETUP'),'eyebrow',False)),
            row(options,shapes),margin=26,gap=18))
        w.layout().setStretch(1,1)

    def show_target(self, family, last=None):
        """Sizes of the chosen body."""
        empty(self.g_target); cat = bodies.Catalogue(); last = last or (config.read_data().get('targets') or {}).get(family) or {}; self.c_shapes = {}; self.c_legs = {}; self.c_pieces = {}; self.c_family.setCurrentIndex(self.c_family.findData(family)); config.write_data(target_family=family)
        name = lambda e: e['title'] if e['title'] not in ('-', '') else txt('Default')
        def sizes(offered, usual, saved, boxes, title, hint):
            """One box per size: the ticked ones become choices in Penumbra."""
            saved = [saved] if isinstance(saved, str) else saved or []; on = [t for t in saved if any(e['title'] == t for e in offered)] or [usual['title']]
            if len(offered) > 1 or boxes is self.c_shapes: self.g_target.addWidget(label(f'<b>{txt(title)}</b>')); self.g_target.addWidget(hint)
            plain = [e for e in offered if 'yiggle' not in e['title'].lower() or e['title'] in on]; more = [e for e in offered if e not in plain]
            def add(l, to):
                for e in l:
                    c = QCheckBox(name(e)); c.setChecked(e['title'] in on); c.toggled.connect(self.check_shapes); boxes[e['title']] = c
                    if boxes is self.c_shapes: c.toggled.connect(self.match_pieces)
                    if len(offered) > 1 or boxes is self.c_shapes: to.addWidget(c)
                    else: c.setParent(self); c.hide()
            add(plain, self.g_target)
            if more:       # same shapes with extra bones: folded away
                box = page(column(gap=10)); box.layout().setContentsMargins(0, 0, 0, 0); box.hide(); b = make_button(txt('Versions with extra bones (Yiggle)')); b.setCheckable(True); b.toggled.connect(box.setVisible); self.g_target.addWidget(b); add(more, box.layout()); self.g_target.addWidget(box)
            return on
        chests = sizes(cat.offers('top', family), cat.usual('top', family), last.get('top'), self.c_shapes, 'Chest', label('Tick several sizes to choose between them in Penumbra.', 's'))
        sizes(cat.offers('dwn', family), cat.usual('dwn', family, chest=chests[0]), last.get('dwn'), self.c_legs, 'Legs', label('Several sizes too, if you like. A dress or a long coat then gets one model per pair: the conversion takes longer.', 's'))
        for pl, n in (('glv', 'Hands'), ('sho', 'Feet')):
            l = cat.offers(pl, family); u = last.get(pl) or cat.usual(pl, family, chest=chests[0])['title']; c = QComboBox(); [c.addItem(name(e), e['title']) for e in l]; c.setCurrentIndex(max(0, c.findData(u))); c.setMinimumWidth(100); c.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed); self.c_pieces[pl] = c
            if len(l) > 1: self.g_target.addWidget(label(f'<b>{txt(n)}</b>')); self.g_target.addWidget(c)
            else: c.setParent(self); c.hide()
        self.g_target.addStretch(1); self.check_shapes()

    def check_shapes(self, *_):
        self.convert_action.setEnabled(getattr(self, 'pack', None) is not None and all(any(c.isChecked() for c in l.values()) for l in (self.c_shapes, self.c_legs)))

    def match_pieces(self, *_):
        """The legs, hands and feet follow the variant of the first ticked chest (LaRue, Yiggle)."""
        chests = [t for t, c in self.c_shapes.items() if c.isChecked()]; chest = next(iter(chests), None); l = [dict(title=t) for t in self.c_legs]
        for t in [t for t, c in self.c_legs.items() if c.isChecked()] if chests else ():
            if not any(bodies.twin(l, t, x) == t for x in chests): self.c_legs[t].setChecked(False); self.c_legs[bodies.twin(l, t, chest)].setChecked(True)
        for pl, c in self.c_pieces.items() if chest is not None else ():
            c.setCurrentIndex(max(0, c.findData(bodies.twin([dict(title=c.itemData(i)) for i in range(c.count())], c.currentData(), chest))))

    def goal(self):
        family = self.c_family.currentData(); names = [f for f, c in self.c_shapes.items() if c.isChecked()]; legs = [t for t, c in self.c_legs.items() if c.isChecked()]; rest = {p: c.currentData() for p, c in self.c_pieces.items()}
        config.remember(targets={**(config.read_data().get('targets') or {}), family: dict(top=names, dwn=legs, **rest)}); return project.goal_for(family, names, legs, **{p: t if any(e['title'] == t for e in bodies.Catalogue().offers(p, family)) else None for p, t in rest.items()})

    WEARERS = {game.MEN: 'For men of every race except Lalafell, Roegadyn and Hrothgar.', game.BIG: 'For Roegadyn and Hrothgar men.', game.WOMEN: 'For the women of every race except Lalafell.'}
    def show_choices(self):
        """Second page: the garments chosen, and the body to fit them on."""
        if not self.outfit: return
        empty(self.g_choices); [self.g_choices.addWidget(self._garment(p, e, fixed=True)) for p, e in self.outfit.items()]; self.g_choices.addStretch(1)
        families = bodies.Catalogue().families(); self.c_family.clear(); [self.c_family.addItem(f, f) for f in families]
        if not families: return self.show_bodies()
        k = config.read_data().get('target_family'); self.choose_family(k if k in families else families[0]); self.go_to(self.p_choices)
    def choose_family(self, family):
        """The body tells whether the garments are the ones of the men or of the women."""
        self.show_target(family); race = known_bodies.race_of(family); self.l_wearers.setText(txt(self.WEARERS[race])); self.pack = None
        try: self.pack = Pack(self.outfit.values(), race); self.l_notice.setText('\n'.join(self.pack.notice))
        except ValueError as e: self.l_notice.setText(str(e))
        self.check_shapes()
    def convert_all(self):
        pack, goal = self.pack, self.goal()
        def convert(job):
            p = project.Project(pack, goal, job)
            return p.convert_all(progress=lambda fraction: setattr(job, 'fraction', fraction))
        n = len(goal['top']) * len(goal['dwn']); self.run_job(convert, self.show_outfit, 'Converting', can_cancel=True, estimate=(f'conversion-{n}-{len(pack.options)}', 6 + 4 * n * len(pack.options)))

    def update_time(self):
        elapsed = time.monotonic() - self.wait_start
        fraction = self.wait_job.fraction
        self.elapsed.setText(txt('Elapsed time  ') + duration(elapsed))
        self.eta.setText(self.forecast.update(elapsed, fraction, time.time()))
        if fraction:
            self.wait_bar.setRange(0, 100)
            self.wait_bar.setValue(min(99, round(fraction * 100)))

    def _build_wait(self, w):
        self.elapsed = label('', 's')
        self.elapsed.setAlignment(Qt.AlignCenter)
        self.eta = label('', 'q')
        self.eta.setAlignment(Qt.AlignCenter)
        self.wait_timer = QTimer(self)
        self.wait_timer.setInterval(1000)
        self.wait_timer.timeout.connect(self.update_time)
        self.b_cancel = make_button('Cancel', self.cancel); self.wait_bar = b = QProgressBar(); b.setRange(0, 0); b.setFixedSize(400,10); b.setTextVisible(False); self.l_wait, self.l_det = label('', 'q'), label('', 's'); [x.setAlignment(Qt.AlignCenter) for x in (self.l_wait, self.l_det)]; w.setLayout(column(None, self.l_wait, row(None, b, None), self.l_det, self.eta, self.elapsed, row(None, self.b_cancel, None), None, margin=60, gap=18))

    # ----- outfit
    def _build_outfit(self, w):
        self.cam = renderer.Camera((0, .80, 0), 1.85); self.v1, self.v2 = Viewer(txt('Original'), self.cam), Viewer(txt('Your outfit'), self.cam); [v.moved.connect(lambda: (self.v1.update(), self.v2.update())) for v in (self.v1, self.v2)]; self.v2.spot_clicked.connect(self.on_click); self.v2.pulled.connect(self.drag_fabric); self.v2.rubbed.connect(self.rub_fabric); self.stroke = None
        self.l_info = label('', 'ok'); self.toolbar = QProgressBar(); self.toolbar.setRange(0, 0); self.toolbar.setFixedHeight(6); self.toolbar.setTextVisible(False); self.c_shape, self.c_legs_shown = QComboBox(), QComboBox(); self.l_shape, self.l_legs = label('Chest', folded=False), label('Legs', folded=False)
        for c in (self.c_shape, self.c_legs_shown): c.setToolTip(txt('Size shown')); c.setMaximumWidth(260); c.currentTextChanged.connect(lambda f: self.p and f and self.refresh())
        views = [make_button(n, lambda a=a: self.turn(a)) for n, a in (('Front', 0), ('Back', 180), ('Side', 90), ('Other side', -90))]
        self.pan = QVBoxLayout(); self.pan.setSpacing(10); self.panel = QScrollArea(); self.panel.setWidgetResizable(True); self.panel.setWidget(page(self.pan)); self.panel.setMinimumWidth(340); self.panel.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.b_undo, self.b_redo = make_button('Undo', self.undo), make_button('Redo', self.redo)
        self.b_references = make_button('Colour codes', lambda: self.show_textures(False), help_text='One plain colour per part, to tell them apart.'); self.b_textures = make_button('Textures', lambda: self.show_textures(True), help_text='The real colours of the game. The skin stays plain, and dyes are not shown.'); [b.setCheckable(True) for b in (self.b_references, self.b_textures)]
        self.l_skin = label('The skin is being adjusted…', 's', False); self.l_skin.hide(); self.skin_wait = QTimer(self); self.skin_wait.setSingleShot(True); self.skin_wait.setInterval(600); self.skin_wait.timeout.connect(self.follow_skin); self.skins_shown = {}       # {shape: (positions of the fabric, its skin)}
        self.compare_box = QCheckBox(txt('Compare'))
        self.compare_box.setChecked(True)
        self.compare_box.toggled.connect(self.v1.setVisible)
        self.pieces_toggle = make_button('Remove pieces'); self.pieces_toggle.setCheckable(True)
        self.skin_later = QTimer(self); self.skin_later.setSingleShot(True); self.skin_later.setInterval(1200); self.skin_later.timeout.connect(self._skin_after_boxes)
        self.pieces_list = QVBoxLayout(); self.pieces_list.setSpacing(3)
        scroll = QScrollArea(); scroll.setWidgetResizable(True); scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff); scroll.setWidget(page(self.pieces_list))
        by_hand = [make_button(tools.TOOLS[k][0], lambda k=k: self.take_off_pieces(k), help_text=tools.TOOLS[k][1]) for k in ('remove', 'erase')]; [b.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed) for b in by_hand]
        self.all_back = make_button('Put everything back', self.put_all_back)
        self.options = page(column(label('Remove pieces', 'q'), label('Uncheck a piece to take it off. Point at it to see it in red.', 's'), scroll, label('Directly on the outfit', 'eyebrow'), column(*by_hand, gap=6), self.all_back, margin=12))
        self.options.layout().setStretch(2, 1); self.options.setMinimumWidth(240); self.options.setMaximumWidth(440)
        self.pieces_toggle.toggled.connect(self.options.setVisible)
        self.head = column()
        self.tool_actions = column()
        self.search = QLineEdit()
        self.search.setPlaceholderText(txt('Find a tool…'))
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.filter_tools)
        self.advanced = page(column(page(self.head), self.search, self.panel, page(self.tool_actions), margin=8))
        self.advanced.layout().setStretch(2, 1)
        self.panel.setMinimumWidth(300)
        self.pan.setContentsMargins(0, 0, 4, 0)
        self.advanced.setMinimumWidth(360)
        self.advanced.setMaximumWidth(660)
        self.advanced.layout().insertWidget(0,label('Workshop','q'))
        self.project_name = label('', 'eyebrow', False)
        self.project_name.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        self.footer = page(row(make_button('‹  Clothes', self.leave), self.pieces_toggle, self.b_undo, self.b_redo, self.project_name,
            self.l_shape,self.c_shape,self.l_legs,self.c_legs_shown,make_button('Help',self.help_text),make_button(txt('Export PMP'),self.export_pack,True)))
        self.footer.layout().setStretch(5,1)
        self.footer.layout().setContentsMargins(0,0,0,0)
        canvas = QSplitter(Qt.Horizontal)
        canvas.setChildrenCollapsible(False)
        canvas.addWidget(self.v1)
        canvas.addWidget(self.v2)
        stage = page(column(row(*views, None, self.compare_box), canvas,
            row(self.b_references,self.b_textures,None,self.l_skin,make_button(txt('Recenter'),lambda: self.turn(0))), gap=10))
        split = QSplitter(Qt.Horizontal)
        split.setChildrenCollapsible(False)
        split.addWidget(self.options)
        split.addWidget(stage)
        split.addWidget(self.advanced)
        split.setStretchFactor(1,1)
        split.setSizes([265,845,410])
        self.editor_split = split
        self.l_unsaved = label('', 'warn'); self.unsaved_bar = page(row(self.l_unsaved, make_button('Save again', self.save_project))); self.unsaved_bar.layout().setStretch(0, 1); self.unsaved_bar.layout().setContentsMargins(0, 0, 0, 0); self.unsaved_bar.hide()
        self.pieces_toggle.setChecked(True)
        w.setLayout(column(self.footer, self.unsaved_bar, split, self.toolbar, self.l_info, margin=14,gap=10))
        w.layout().setStretch(2,1)

    def show_outfit(self, p, message=None):
        self.search.clear()
        self.panel.verticalScrollBar().setValue(0)
        self.skins_shown = {}; self.p = p; self.sel = None; self.textured = False; self.b_references.setChecked(True); self.b_textures.setChecked(False); self.tool = None; self.tmp = None; self.hidden_items = set(); self.marked = None; self.stroke = None; self.v2.point = None; self.v2.brush = None; self.setWindowTitle('Gearweave · ' + p.pack.title)
        for c, l, names in ((self.c_shape, self.l_shape, p.chests()), (self.c_legs_shown, self.l_legs, p.shown_legs())): c.blockSignals(True); c.clear(); c.addItems(menu_order(names)); c.setVisible(len(names) > 1); l.setVisible(len(names) > 1); c.blockSignals(False)
        self.project_name.setText(self.fontMetrics().elidedText(p.pack.title, Qt.ElideRight, 230))
        self.project_name.setToolTip(p.pack.title)
        self.panel.show()
        self.list_pieces(); self.pieces_toggle.setChecked(self.width() >= 1250)
        self.l_info.setText(txt('Uncheck a piece on the left to take it off. For the other tools, choose a part.'))
        self.turn(0)
        self.go_to(self.p_outfit)
        self.refresh()
        self.save_project()
    def show_textures(self, on):
        p = self.p; self.b_references.setChecked(not on); self.b_textures.setChecked(on)
        def ready(r):
            if p is not self.p: return
            self.textured = on; self.b_references.setChecked(not on); self.b_textures.setChecked(on); self.draw(); lost = [p.part_names[q.id] for q in p.T.part_list if on and q.texture is None]
            if lost: self.l_info.setText(txt('Textures not found, shown in grey: {items_list}', items_list=', '.join(lost)))
        def load(d):
            for q in p.T.part_list:
                if not hasattr(q, 'texture'): q.texture = pictures.dress(p.pack, q)
        def failed(m, d): self.show_textures(False); self.show_error(m, d)
        if on and any(not hasattr(q, 'texture') for q in p.T.part_list): self.run_job(load, ready, failed=failed)
        else: ready(None)
    def shape_name(self): return self.p.shape(self.c_shape.currentText(), self.c_legs_shown.currentText())
    FRAME = {game.MEN: (.86, 2.0), game.BIG: (1.05, 2.4), game.WOMEN: (.80, 1.85)}       # middle and height of the picture
    def turn(self, a):
        y, h = self.FRAME[self.p.pack.race] if self.p else (.80, 1.85); self.cam.yaw, self.cam.pitch, self.cam.cam_height = a, 0., h; self.cam.centre = np.array([0, y, 0]); c, s = np.cos(np.radians(a)), np.sin(np.radians(a)); self.cam.whole = 2.12 * max((np.abs(q.Y[:, 0] * c - q.Y[:, 2] * s).max() for q in self.p.T.part_list), default=0.) if self.p else 0.; self.v1.update(); self.v2.update()
    def leave(self):
        if not self.save_or_leave(True): return
        if hasattr(self, "timer"): self.timer.stop()
        self.tmp = self.tool = None
        self.sections.button(0).setChecked(True)
        self.library.setCurrentIndex(0)
        self.show_home()
    unsaved = ''       # why the last changes are not on the disk
    def save_project(self, quiet=False):
        """Write the project. True if it is on the disk. Otherwise the outfit page says so until it is; the first time, a message too, unless quiet."""
        why = ''
        try: self.p and self.p.save_project()
        except (OSError, ValueError) as e: why = reason(e)
        first = why and not self.unsaved; self.unsaved = why; self.l_unsaved.setText(why and txt('Your changes are not saved.') + ' ' + why); self.unsaved_bar.setVisible(bool(why))
        if first and not quiet: QTimer.singleShot(0, lambda: self.unsaved and self.show_error(txt('Your changes could not be saved.') + '\n\n' + self.unsaved + '\n\n' + txt('Nothing is lost as long as this window stays open. Once the problem is solved, click “Save again”.')))       # once the outfit is drawn
        return not why
    def save_or_leave(self, again=False):
        """Before leaving an outfit. False: the user stays. again: write it even if the last time went well."""
        while self.p and (again or self.unsaved) and not self.save_project(quiet=True):
            b = QMessageBox(QMessageBox.Warning, self.windowTitle(), txt('Your changes could not be saved.') + '\n\n' + self.unsaved, parent=self); b.setInformativeText(txt('If you leave now, the changes made since the last save are lost.')); retry = b.addButton(txt('Save again'), QMessageBox.AcceptRole); out = b.addButton(txt('Leave without saving'), QMessageBox.DestructiveRole); stay = b.addButton(txt('Stay here'), QMessageBox.RejectRole); b.setDefaultButton(retry); b.setEscapeButton(stay); self.dialog = b; b.exec()
            if b.clickedButton() is out: self.p = None; self.unsaved = ''; self.unsaved_bar.hide()
            elif b.clickedButton() is not retry: return False
        return True

    def refresh(self):
        """Replay the current edits without running the retired diagnostic panel."""
        self.skin_later.stop(); p, f = self.p, self.shape_name(); self.token += 1; j = self.token
        def completed(r):
            if j != self.token or p is not self.p: return
            self.X = r
            if self.sel and self.v2.point is not None:
                self.v2.point = self.X[self.sel[0]][self.sel[1]]
            self.tmp = None
            self.update_pieces()
            self.draw()
            self.mode(keep=True)
            self.save_project(); self.computed = p, f; self.follow_skin()       # the skin takes several seconds: it follows
        def replay(d): X = p.state(f); p.T.target(f); return X
        self.run_job(replay, completed)
    def render_items(self, X, source=False, selected=None):
        T = self.p.T; r = []; cl = []; c = T.src_view if source else T.target(self.shape_name())[0]
        for i, p in enumerate(T.part_list):
            P = p.Y if source else X[p.id]; t = p.texture if self.textured else None; seen = toggles.visible(p, self.p.pack.mask(p.place)) if source else self.p.seen_faces(p); mark = np.zeros(len(p.T), bool)
            if not source and self.marked and self.marked[0] == p.id: mark = self.marked[1] & seen       # about to be taken off
            if not source and self.stroke and self.stroke.get('gone') is not None and self.stroke['id'] == p.id: seen = seen & ~self.stroke['gone']
            N = geo.normals_of(P, p.T, p.fabric.w); alpha = 0. if p.id in self.hidden_items else 1.; r.append(renderer.RenderItem(P, p.T[seen & ~mark], N, (.62, .62, .62) if self.textured else COLOURS[i % len(COLOURS)], None, alpha, p.id == selected, p.double, p.UV if t else None, t)); cl.append(p.id)
            if mark.any(): r.append(renderer.RenderItem(P, p.T[mark], N, (.95, .16, .22), None, alpha, False, True)); cl.append(p.id)
        P, F = (c['P'], c['T']) if source else self._skin(); r.append(renderer.RenderItem(P, F, geo.normals_of(P, F, geo.weld_vertices(P)), SKIN)); return r, cl + ['skin']
    # ----- the skin follows the fabric
    skin_job = computed = None       # computation under way; outfit and shape of self.X
    def _skin(self):
        """Last known skin of this shape, as in the created pack; the plain body until it is known."""
        r = self.skins_shown.get(self.shape_name())
        if r: return r[1]
        c = self.p.T.target(self.shape_name())[0]; return c['P'], c['T']
    def follow_skin(self):
        """Bring the skin up to date without holding back the window. Any other work stops it, and it starts again after a short rest."""
        if not self.p or self.closing or self.pages.currentWidget() is not self.p_outfit or not self.computed or self.computed[0] is not self.p: self.l_skin.hide(); return       # nothing on screen yet: refresh() calls again
        f, X = self.shape_name(), self.X; r = self.skins_shown.get(f)
        if self.busy or self.skin_job or self.stroke or self.computed[1] != f or self.skin_later.isActive(): self.skin_wait.start(); return
        if r and r[0] is X: self.l_skin.hide(); return
        p, s = self.p, self.p.frozen(); self.l_skin.show(); t = self.skin_job = Job(lambda d: geo.interruptible(d.tick, lambda: project.skin_view(s, f, X)), True)
        def ended(skin=None):
            self.skin_job = None
            if self.closing: self.jobs or self.close(); return
            if skin and p is self.p: self.skins_shown[f] = X, skin; self.draw()
            self.follow_skin()
        def failed(m, d):
            if p is self.p: self.skins_shown[f] = X, self._skin()       # not again for this state
            ended(); self.show_error(m, d)
        t.completed.connect(ended); t.stopped.connect(ended); t.failed.connect(failed); self._guard = getattr(self, '_guard', [])[-6:] + [t]; t.start()
    def stop_skin(self):
        """Give way to other work. Returns what must be over before it starts: both use the same outfit."""
        if self.skin_job: self.skin_job.cancelled = True; self.skin_wait.start()
        return self.skin_job
    def after_skin(self, f):
        """The same work, once the skin has stopped."""
        t = self.stop_skin(); return (lambda d: (t.wait(), f(d))[1]) if t else f
    def draw(self):
        if not self.p: return
        X = self.tmp or self.X
        self.v1.display(*self.render_items(X, True, selected=self.sel and self.sel[0]))
        self.v2.display(*self.render_items(X, selected=self.sel and self.sel[0]))
        self.b_undo.setEnabled(self.p.pos > 0); self.b_redo.setEnabled(self.p.pos < len(self.p.edits)); self.v2.update()
    def on_click(self, id, v, P):
        if self.busy: return
        if id == 'skin':         # on the skin: the nearest part is most likely the one the skin pokes through
            b = min(((np.linalg.norm(self.X[p.id] - P, axis=1).min(), p.id) for p in self.p.T.part_list if p.id not in self.hidden_items), default=None)
            if not b or b[0] > .03: return
            id = b[1]; v = int(np.linalg.norm(self.X[id] - P, axis=1).argmin())
        self.tmp = None
        self.sel = (id, int(v)); self.v2.point = np.array(self.X[id][v]); self.draw(); self.mode(keep=True)

    # ----- side panel
    def mode(self, keep=False):
        if not keep: self.tool = None
        if hasattr(self, 'timer'):
            self.timer.stop()
            self.timer.deleteLater()
            del self.timer
        self.v2.brush = self.tool if self.sel and self.tool in ('brush', 'smooth_brush', 'erase') else None; self.stroke = None
        if self.marked and self.tool != 'remove': self.marked = None; self.draw()
        empty(self.head)
        empty(self.tool_actions)
        self.search.hide()
        self.catalog = []
        empty(self.pan)
        if not self.p or not hasattr(self, 'X'): return
        self.card = None
        self.panel_generation = generation = getattr(self, "panel_generation", 0) + 1
        self._build_advanced()
        self.pan.addStretch(1)
        w = self.panel.widget()
        card = self.card
        [x.setVisible(True) for x in w.findChildren(QWidget, options=Qt.FindDirectChildrenOnly) if not x.testAttribute(Qt.WA_WState_ExplicitShowHide)]       # visible right away, otherwise the first picture is squashed
        def relayout():
            if generation != self.panel_generation: return
            self.pan.invalidate()
            self.pan.activate()
            w.adjustSize()
            self.panel.verticalScrollBar().setValue(0)
        relayout()
        QTimer.singleShot(0, self.panel, relayout)
    def do_edit(self, *ops):
        if self.busy: return
        if hasattr(self, "timer"): self.timer.stop()
        self.p.add_edit(*ops); self.l_info.setText(txt('Done: {edits}. Undo takes you back.', edits='; '.join(tools.describe(o, self.p.part_names) for o in ops))); self.tmp = None; self.refresh()
    def undo(self):
        if self.p and not self.busy and self.p.undo(): self.l_info.setText(txt('Last correction undone.')); self.refresh()
    def redo(self):
        if self.p and not self.busy and self.p.redo(): self.l_info.setText(txt('Correction restored.')); self.refresh()

    # ----- advanced mode
    def _build_advanced(self):
        n = self.p.part_names
        T = self.p.T
        if not self.sel:
            self.head.addWidget(label('Choose a part', 'q'))
            self.head.addWidget(label('Click the outfit or select a part below.', 's'))
            g = QGridLayout()
            self.pan.addLayout(g)
            for i, p in enumerate(T.part_list):
                v = QCheckBox(); v.setChecked(p.id not in self.hidden_items); v.setToolTip(txt('Show this part')); v.setAccessibleName(txt('Show {component}', component=n[p.id])); v.toggled.connect(lambda on, id=p.id: ((self.hidden_items.discard if on else self.hidden_items.add)(id), self.draw())); pm = QPixmap(16, 16); pm.fill(QColor.fromRgbF(*COLOURS[i % len(COLOURS)])); b = make_button(n[p.id], lambda id=p.id: self.choose_part(id)); b.setIcon(QIcon(self.thumbnail(p, i))); b.setIconSize(QSize(38, 38)); b.setCheckable(True); b.setChecked(bool(self.sel and self.sel[0] == p.id)); b.setStyleSheet('text-align:left'); b.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed); g.addWidget(v, i, 0); g.addWidget(b, i, 1); g.setColumnStretch(1, 1)
            self.tool_actions.addLayout(row(make_button('Show all', self.show_all), self.history_button()))
            return

        parts = QComboBox()
        parts.setAccessibleName(txt('Parts'))
        parts.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        parts.setIconSize(QSize(28,28))
        for i, part in enumerate(T.part_list):
            parts.addItem(QIcon(self.thumbnail(part,i)), n[part.id], part.id)
            if part.id == self.sel[0]:
                parts.setCurrentIndex(i)
        parts.activated.connect(lambda i: self.choose_part(parts.itemData(i)))
        self.head.addLayout(row(parts, make_button('Parts', self.list_parts)))
        self.head.addLayout(row(make_button('Isolate part', self.isolate),
                                make_button('Show all', self.show_all),
                                make_button('Rename', lambda: self.relabel(self.sel[0]))))
        if self.tool:
            self.head.addWidget(make_button('‹ All tools', lambda: self.pick_tool(None), help_text='Discard preview'))
            self._settings()
            return

        self.search.show()
        for group, keys in tools.GROUPS.items():
            title = label(group, 'eyebrow')
            title.setContentsMargins(2, 6, 0, 0)
            grid = QGridLayout()
            grid.setSpacing(5)
            grid.setColumnStretch(0,1)
            grid.setColumnStretch(1,1)
            self.pan.addWidget(title)
            self.pan.addLayout(grid)
            buttons = []
            for key in keys:
                name, hint = tools.TOOLS[key]
                button = make_button(name, lambda key=key: self.pick_tool(key), help_text=hint)
                button.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
                button.setObjectName('catalogTool')
                buttons.append(button)
            self.catalog.append((title,grid,buttons))
        self.no_tools = label('No matching tools.', 's')
        self.pan.addWidget(self.no_tools)
        self.filter_tools(self.search.text())
        self.tool_actions.addWidget(self.history_button())

    def filter_tools(self, query):
        if not getattr(self, 'catalog', None): return
        import unicodedata
        def normalized(text):
            return unicodedata.normalize('NFKD', text.casefold()).encode('ascii','ignore')
        term = normalized(query.strip())
        total = 0
        for title, grid, buttons in self.catalog:
            count = 0
            for button in buttons:
                grid.removeWidget(button)
                match = term in normalized(title.text() + ' ' + button.text())
                if match:
                    grid.addWidget(button, count//2, count%2)
                    count += 1
                button.setVisible(match)
            title.setVisible(bool(count))
            total += count
        self.no_tools.setVisible(not total)
        self.panel.verticalScrollBar().setValue(0)

    def list_parts(self):
        self.sel = self.tmp = self.v2.point = None
        self.search.clear()
        self.draw()
        self.mode()

    def history_button(self):
        button = make_button(txt('Corrections made') + f' ({self.p.pos})', self.history)
        button.setEnabled(bool(self.p.pos))
        return button

    def history(self):
        dialog = QDialog(self)
        dialog.setWindowTitle(txt('Corrections made'))
        items = QListWidget()
        for i, op in enumerate(self.p.edits[:self.p.pos], 1):
            suffix = txt(' (automatic)') if op.get('auto') else ''
            items.addItem(f'{i}. {tools.describe(op, self.p.part_names)}{suffix}')
        dialog.setLayout(column(items,make_button('Close',dialog.accept),margin=12))
        dialog.resize(480,380)
        dialog.exec()

    def isolate(self):
        self.tmp = None
        self.hidden_items = {p.id for p in self.p.T.part_list if p.id != self.sel[0]}
        self.draw()
        self.mode(keep=True)

    def show_all(self):
        self.tmp = None
        self.hidden_items.clear()
        self.draw()
        self.mode(keep=True)

    def thumbnail(self, p, i):
        k = (self.p, p.id); self._thumb_cache = getattr(self, '_thumb_cache', {}); self._thumb_cache = {a: b for a, b in self._thumb_cache.items() if a[0] is self.p}
        if k not in self._thumb_cache: c = (p.Y.min(0) + p.Y.max(0)) / 2; h = max(np.ptp(p.Y[:, 1]), np.ptp(p.Y[:, 0])) * 1.1; self._thumb_cache[k] = QPixmap.fromImage(renderer.Studio.shared().image([renderer.RenderItem(p.Y, p.T, p.N, COLOURS[i % len(COLOURS)], double=p.double)], renderer.Camera(c, h, 25), 76, 76, (1, 1, 1)))
        return self._thumb_cache[k]
    def choose_part(self, id): self.hidden_items.discard(id); X = self.X[id]; self.sel = (id, int(np.linalg.norm(X - np.median(X, 0) - [0, 0, .1], axis=1).argmin())); self.v2.point = None; self.tmp = None; self.draw(); self.mode(keep=True)
    def relabel(self, id):
        t, ok = QInputDialog.getText(self, txt('Rename'), txt('Name of the part:'), text=self.p.part_names[id])
        if ok and t.strip(): self.p.part_names[id] = t.strip()[:40]; self.save_project(); self.mode(keep=True)
    # ----- list of the pieces, on the left
    def list_pieces(self):
        """One box per piece of each part: unchecked, it is taken off."""
        empty(self.pieces_list); self.piece_boxes = []; T = self.p.T; reach = .018 if self.p.pack.race == game.BIG else .012
        for i, p in enumerate(T.part_list):
            if not hasattr(p, 'groups'): p.groups = removals.piece_groups(p, reach)
            groups, little = p.groups; every = list(range(len(p.area_of_pieces()))); self._piece_box(p, self.p.part_names[p.id], every, QIcon(self.thumbnail(p, i)), 'whole')
            if len(groups) + bool(little) < 2: continue
            for k, g in enumerate(groups, 1): self._piece_box(p, txt('Main fabric') if k == 1 else txt('Piece {n}', n=k - 1) + self._place_of(p, g), g, self._piece_picture(p, g, i))
            if little: self._piece_box(p, txt('Small details'), little, self._piece_picture(p, little, i))
        self.pieces_list.addStretch(1); self.update_pieces()
    def _place_of(self, p, g):
        """In the front or in the back, when it is clear."""
        x = p.Y[p.T[self._of_pieces(p, g)]].mean((0, 1)); m = p.Y[:, 2].mean(); return ' · ' + txt('Front' if x[2] > m else 'Back') if abs(x[2] - m) > .05 else ''
    def _of_pieces(self, p, g): return np.isin(p.fabric.lab[p.fabric.w[p.T[:, 0]]], g)
    def _piece_picture(self, p, g, i):
        t = p.T[self._of_pieces(p, g)]; Y = p.Y[t]; c = (Y.min((0, 1)) + Y.max((0, 1))) / 2; behind = c[2] < p.Y[:, 2].mean() - .05
        return QIcon(QPixmap.fromImage(renderer.Studio.shared().image([renderer.RenderItem(p.Y, t, p.N, COLOURS[i % len(COLOURS)], double=True)], renderer.Camera(c, float(np.ptp(Y, axis=(0, 1)).max()) * 1.15, 205 if behind else 25), 76, 76, (1, 1, 1))))
    def _piece_box(self, p, name, g, icon, kind=''):
        b = QCheckBox(name); b.setIcon(icon); b.setIconSize(QSize(34, 34)); b.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed); b.setToolTip(name); b.setContentsMargins(0, 0, 0, 0)
        if kind: f = b.font(); f.setBold(True); b.setFont(f); self.pieces_list.addSpacing(8 if self.piece_boxes else 0)
        self.pieces_list.addLayout(row(b)); self.pieces_list.itemAt(self.pieces_list.count() - 1).layout().setContentsMargins(0 if kind else 14, 0, 0, 0); b.clicked.connect(lambda on: self.keep_pieces(p.id, g, on)); b.installEventFilter(self); self.piece_boxes.append((b, p, g))
    def update_pieces(self):
        for b, p, g in self.piece_boxes: b.setChecked(bool((self.p.faces(p) & self._of_pieces(p, g)).any()))
        self.all_back.setEnabled(any(not self.p.faces(p).all() for p in self.p.T.part_list))
    def keep_pieces(self, id, g, on):
        if self.busy: return self.update_pieces()
        self.stop_skin(); o = dict(tool='remove', ids=[id], pieces=list(g), **(dict(back=True) if on else {})); self.p.add_edit(o); self.marked = None; self.v2.point = None; self.tmp = None; self.l_info.setText(txt('Done: {edits}. Undo takes you back.', edits=tools.describe(o, self.p.part_names)))
        self.save_project(); self.update_pieces(); self.draw(); self.skin_later.start()       # gone at once; the skin below takes several seconds: once, after the last box
    def _skin_after_boxes(self):
        if not self.p or self.pages.currentWidget() is not self.p_outfit: return
        self.skin_later.start() if self.busy else self.refresh()
    def put_all_back(self):
        l = [dict(tool='remove', ids=[p.id], pieces=list(range(len(p.area_of_pieces()))), back=True) for p in self.p.T.part_list if not self.p.faces(p).all()]
        if l: self.marked = None; self.do_edit(*l)
    def eventFilter(self, w, e):
        """The piece under the mouse, in the list, shows in red on the outfit."""
        if e.type() in (QEvent.Enter, QEvent.Leave) and self.p and self.tool != 'remove' and hasattr(self, 'X'):
            found = next(((p, g) for b, p, g in getattr(self, 'piece_boxes', ()) if b is w), None)
            if found: self.marked = (found[0].id, self._of_pieces(*found)) if e.type() == QEvent.Enter else None; self.draw()
        return super().eventFilter(w, e)
    def take_off_pieces(self, o):
        """Remove a piece or Eraser, without choosing a part first: starts on the largest one shown, a click then goes to any other."""
        shown = [p for p in self.p.T.part_list if p.id not in self.hidden_items] or self.p.T.part_list; self.tool = o; self.choose_part(max(shown, key=lambda p: p.area.sum()).id)
        self.l_info.setText(txt('Click the piece to take off in “Your outfit”.' if o == 'remove' else 'Rub what you want to take off in “Your outfit” with the left button held down. To turn the view, start next to the outfit.'))
    def pick_tool(self, o): self.tool = None if self.tool == o else o; self.tmp = None; self.draw(); self.mode(keep=True)
    def _settings(self):
        o = self.tool; t, a = tools.TOOLS[o]; c = QFrame(); c.setObjectName('c'); l = column(label(t, 'q'), label(a, 's'), margin=12); c.setLayout(l); self.pan.addWidget(c); self.card = c; im = QLabel(); im.setPixmap(self._drawing(o)); im.setAlignment(Qt.AlignCenter); l.addWidget(im); self.inputs = {}; id = self.sel[0]
        def slider(title, key, smallest, largest, val, unit_label, step=1.):
            # Count increments from the minimum, including steps larger than one.
            q = QSlider(Qt.Horizontal)
            q.setRange(0, round((largest - smallest) / step))
            q.setAccessibleName(txt(title))
            b = QDoubleSpinBox()
            b.setDecimals(0 if step >= 1 else 1)
            b.setRange(smallest, largest)
            b.setSingleStep(step)
            b.setSuffix(' ' + unit_label)
            b.setValue(val)
            q.setValue(round((val - smallest) / step))

            def sync(value):
                previous = q.blockSignals(True)
                q.setValue(round((value - smallest) / step))
                q.blockSignals(previous)
                self.timer.start(350)

            q.valueChanged.connect(lambda index: b.setValue(smallest + index * step))
            b.valueChanged.connect(sync)
            self.inputs[key] = b
            l.addWidget(label(title))
            l.addLayout(row(q, b))
        self.timer = QTimer(self); self.timer.setSingleShot(True); self.timer.timeout.connect(self.preview); local_weight = False
        if (o in tools.POINT_TOOLS or o == 'lay') and self.v2.point is None:
            l.addWidget(label('Click the fabric in the 3D view to set the centre.', 's'))
            return
        if o == 'lay' and trims.nearest(self.p.T, self.X, *self.sel) is None:
            l.addWidget(label('I cannot find a belt or a braid here. Click closer to it.', 's'))
            return
        if o in tools.SCULPT:
            slider('Strength', 'v', *tools.SCULPT[o])
            local_weight = True
        elif o == 'axis_scale':
            for axis, title in enumerate(('Width', 'Height', 'Depth')):
                slider(title, axis, -50, 60, 0, '%')
            local_weight = True
        elif o == 'move_part': [slider(n, k, -60, 60, 0, 'mm', .5) for n, k in (('Left or right', 0), ('Down or up', 1), ('Back or front', 2))]; local_weight = True
        elif o == 'turn': [slider(n, k, -45, 45, 0, '°') for n, k in (('Tilt forward or back', 0), ('Turn around itself', 1), ('Tilt sideways', 2))]
        elif o == 'resize_part': slider('Size', 'v', -40, 40, 0, '%')
        elif o == 'widen': z = QComboBox(); z.addItem(txt('Whole part'), None); [z.addItem(txt(n), i) for i, (n, _) in enumerate(tools.AREAS)]; z.currentIndexChanged.connect(lambda *_: self.timer.start(100)); self.inputs['region'] = z; l.addLayout(row(label('Area', folded=False), z)); slider('Width', 'v', -30, 30, 0, '%'); local_weight = True
        elif o == 'lengthen': slider('Length', 'v', -40, 40, 0, '%')
        elif o == 'push_off': slider('Distance from the skin', 'v', .5, 8, 1.5, 'mm', .1); local_weight = True
        elif o == 'smooth_out': slider('Strength', 'v', 5, 200, 40, ''); local_weight = True
        elif o == 'lay': slider('Extra gap', 'v', 0, 5, 0, 'mm', .1)
        elif o == 'hang': slider('Strength', 'v', 10, 100, 70, '%', 5)
        elif o == 'softness': slider('Softness (low: follows the body, high: hangs straight)', 'v', .2, 4, 1.6, '', .1)
        elif o == 'original_shape': slider('Size', 'v', 50, 160, 100, '%'); slider('Only treat items smaller than', 'dimension', 2, 60, 20, 'cm')
        elif o == 'on_top':
            z = QComboBox(); x = np.median(self.X[id], 0); [z.addItem(self.p.part_names[p.id], p.id) for p in sorted(self.p.T.part_list, key=lambda p: np.linalg.norm(self.X[p.id][::9] - self.X[id][self.sel[1]], axis=1).min()) if p.id != id]
            if not z.count(): l.addWidget(label('This outfit has only one part.')); return
            self.inputs['other'] = z; z.currentIndexChanged.connect(lambda *_: self.timer.start(100)); l.addWidget(label(txt('“{component}” goes in front of:', component=self.p.part_names[id]))); l.addWidget(z); slider('Gap between the two', 'v', .3, 8, 1, 'mm', .1); local_weight = True
        elif o == 'brush':
            q = QDoubleSpinBox(); q.setRange(.5, 15); q.setValue(4); q.setSuffix(' cm'); self.inputs['r'] = q; m = QCheckBox(txt('Do the same on the other side')); self.inputs['mirror'] = m; l.addLayout(row(label('Brush size', folded=False), q)); l.addWidget(m); l.addWidget(label('Press on the fabric in “Your outfit” and drag. Turn to the side view to pull forward or back.', 's')); return
        elif o == 'smooth_brush':
            q = QDoubleSpinBox(); q.setRange(.5, 15); q.setValue(self.brush_size); q.setSuffix(' cm'); q.valueChanged.connect(lambda v: setattr(self, 'brush_size', v)); self.inputs['r'] = q; l.addLayout(row(label('Brush size', folded=False), q)); slider('Strength', 'v', 10, 100, self.brush_strength, '%', 5); self.timer.timeout.disconnect(); self.inputs['v'].valueChanged.connect(lambda v: setattr(self, 'brush_strength', v))
            m = QCheckBox(txt('Do the same on the other side')); m.setChecked(self.brush_mirror); m.toggled.connect(lambda v: setattr(self, 'brush_mirror', v)); self.inputs['mirror'] = m; l.addWidget(m); l.addWidget(label('Rub the fabric in “Your outfit” with the left button held down. Rub again to smooth more. To turn the view, start next to the outfit.', 's')); return
        elif o == 'remove':
            whole = make_button('Take off the whole part', lambda: self.take(None)); self.marked = None
            if self.v2.point is None: l.addWidget(label('Click the piece to take off in “Your outfit”.', 's')); self.tool_actions.addWidget(whole); self.draw(); return
            for key, title in (('attached', 'With the small pieces that touch it'), ('both', 'The same on the other side')): k = QCheckBox(txt(title)); k.setChecked(getattr(self, 'cut_' + key)); k.toggled.connect(lambda v, key=key: (setattr(self, 'cut_' + key, v), self.mark())); l.addWidget(k)
            self.l_mark = label('', 's'); l.addWidget(self.l_mark); self.tool_actions.addLayout(row(whole, make_button('Take off this piece', lambda: self.take(self.pieces), True))); self.mark(); return
        elif o == 'erase':
            q = QDoubleSpinBox(); q.setRange(.5, 15); q.setValue(self.eraser_size); q.setSuffix(' cm'); q.valueChanged.connect(lambda v: setattr(self, 'eraser_size', v)); self.inputs['r'] = q; l.addLayout(row(label('Brush size', folded=False), q)); m = QCheckBox(txt('Do the same on the other side')); m.setChecked(self.eraser_mirror); m.toggled.connect(lambda v: setattr(self, 'eraser_mirror', v)); self.inputs['mirror'] = m; l.addWidget(m)
            l.addWidget(label('Rub what you want to take off in “Your outfit” with the left button held down. To turn the view, start next to the outfit.', 's')); return
        elif o == 'hide_skin': l.addWidget(label('Skin closely covered by this part is removed from the pack. If the fabric is see-through, you would see a hole.')); self.tool_actions.addWidget(make_button('Apply', lambda: self.do_edit(dict(tool='hide_skin', ids=[id])), True)); return
        if local_weight: k = QCheckBox(txt('Only around the clicked point')); k.setChecked(o in tools.POINT_TOOLS); k.setEnabled(self.v2.point is not None and o not in tools.POINT_TOOLS); k.toggled.connect(lambda *_: self.timer.start(100)); self.inputs['local_weight'] = k; r = QDoubleSpinBox(); r.setRange(2, 40); r.setValue(9); r.setSuffix(' cm'); r.valueChanged.connect(lambda *_: self.timer.start(350)); self.inputs['reach'] = r; l.addWidget(k); l.addLayout(row(label('Radius', folded=False), r))
        self.tool_actions.addLayout(row(make_button('Preview', self.preview), make_button('Apply', lambda: self.do_edit(self.edit()), True)))
    def _drawing(self, o):
        self._drawing_cache = getattr(self, '_drawing_cache', {})
        if o not in self._drawing_cache: self._drawing_cache[o] = illustrations.drawing(o)
        return self._drawing_cache[o]
    def edit(self):
        o = self.tool; c = self.inputs; g = dict(tool=o, ids=[self.sel[0]]); g['amount'] = [c[k].value() for k in range(3)] if o in ('move_part', 'turn', 'axis_scale') else c['v'].value()
        if o == 'original_shape': g['amount'] /= 100; g['dimension'] = c['dimension'].value() / 100
        if 'region' in c and c['region'].currentData() is not None: g['region'] = c['region'].currentData()
        if 'other' in c: g['other'] = c['other'].currentData()
        if 'local_weight' in c and c['local_weight'].isChecked(): g['centre'] = list(self.sel); g['reach'] = c['reach'].value() / 100
        if o == 'lay': g['centre'] = list(self.sel)
        return g
    def preview(self):
        if self.pages.currentWidget() is not self.p_outfit: return
        if self.busy: self.timer.start(300); return
        if not self.tool or not self.sel: return
        g = self.edit(); T, f, X = self.p.T, self.shape_name(), self.X; o = self.tool
        card = self.card
        def completed(Y):
            if self.card is card and self.tool == o: self.tmp = Y; self.draw(); self.l_info.setText(txt('Preview. Click Apply to keep this change.'))
        self.set_busy(True)
        t = Job(self.after_skin(lambda d: tools.apply_edit(T, f, X, g)))
        self.jobs.append(t)
        t.completed.connect(lambda r: self._finished(t) or completed(r)); t.failed.connect(lambda m, d: self._finished(t) or self.show_error(m, d)); self._guard = getattr(self, '_guard', [])[-6:] + [t]; t.start()
    brush_size, brush_strength, brush_mirror = 3., 50., False       # kept from one stroke to the next
    eraser_size, eraser_mirror, cut_attached, cut_both, pieces = 3., False, True, False, []
    def mark(self):
        """Remove a piece: shows in red what the click has found."""
        p = self.p.T.component(self.sel[0]); left = self.p.seen_faces(p); self.pieces = removals.piece_at(p, self.sel[1], (.018 if self.p.pack.race == game.BIG else .012) if self.cut_attached else 0., left)
        if self.cut_both: self.pieces = removals.both_sides(p, self.pieces)
        self.marked = p.id, np.isin(p.fabric.lab[p.fabric.w[p.T[:, 0]]], self.pieces); self.l_mark.setText(txt('In red: what will be taken off.')); self.draw()
    def take(self, pieces): self.marked = None; self.v2.point = None; self.do_edit(dict(tool='remove', ids=[self.sel[0]], pieces=pieces))
    def rub_out(self, spot, is_last):
        """Eraser: the triangles under the brush disappear at once; the skin comes back when the button is released."""
        if not is_last:
            id, v, P = spot; p = self.p.T.component(id)
            if self.stroke is None: self.stop_skin(); self.stroke = dict(id=id, vertex=v, gone=np.zeros(len(p.T), bool), middle=self.X[id][p.T].mean(1))
            for m in ([1, -1] if self.inputs['mirror'].isChecked() else [1]): self.stroke['gone'] |= np.linalg.norm(self.stroke['middle'] - P * [m, 1, 1], axis=1) < self.inputs['r'].value() / 100
            self.draw(); return
        s, self.stroke = self.stroke, None
        if s is None: return
        k = np.flatnonzero(s['gone'] & self.p.faces(self.p.T.component(s['id'])))
        if len(k): self.sel = (s['id'], s['vertex']); self.v2.point = None; self.do_edit(dict(tool='erase', ids=[s['id']], faces=k.tolist()))
    def rub_fabric(self, spot, is_last):
        """Smooth Brush: the fabric follows the mouse at once; the skin and the belts are checked when the button is released."""
        if self.busy or self.tool not in ('smooth_brush', 'erase') or 'r' not in self.inputs: self.stroke = None; return
        if self.tool == 'erase': return self.rub_out(spot, is_last)
        if not is_last:
            id, v, P = spot; p = self.p.T.component(id); X = self.X[id]; r = self.inputs['r'].value() / 100
            if self.stroke is None: self.stop_skin(); self.stroke = dict(id=id, vertex=v, last=P, left=np.ones(len(X)), rounds=tools.rub_rounds(p, X, r), seams=tools.seam_points(self.p.T, id), limit=round(.15 * r, 5)); amount = 1.
            else: amount = float(np.linalg.norm(P - self.stroke['last'])) / (.5 * r)
            s = self.stroke
            if amount < .1: return
            for m in ([1, -1] if self.inputs['mirror'].isChecked() else [1]):
                a, b = s['last'] * [m, 1, 1], P * [m, 1, 1]; near = v if m == 1 else int(np.linalg.norm(X - b, axis=1).argmin())
                if m == 1 or np.linalg.norm(X[near] - b) < r: s['left'] *= (1 - tools.rub_weight(p, X, a, b, r, .01 * self.inputs['v'].value(), near)) ** min(amount, 4.)
            s['last'] = P; seen = np.zeros(len(X), bool); seen[p.T[self.p.seen_faces(p)]] = True; s['weight'] = np.where(seen, 1 - s['left'], 0)       # not what was taken off
            self.tmp = dict(self.X); self.tmp[id] = tools.rub(p, X, s['weight'], s['rounds'], s['seams'], s['limit']); self.draw(); return
        s, self.stroke = self.stroke, None
        if s is None: return
        k = np.flatnonzero(s['weight'] > .005)
        if len(k): self.sel = (s['id'], s['vertex']); self.do_edit(dict(tool='smooth_brush', ids=[s['id']], where_at=k.tolist(), weight=np.round(s['weight'][k], 3).tolist(), rounds=s['rounds'], limit=s['limit']))
    def drag_fabric(self, grabbing, dep, is_last):
        if self.busy or 'r' not in self.inputs: return
        self.stop_skin(); id, v, P = grabbing; r = self.inputs['r'].value() / 100; X = self.X[id]; dep = np.asarray(dep); ds = np.zeros_like(X)
        for m in ([1, -1] if self.inputs['mirror'].isChecked() else [1]): u = np.clip(np.linalg.norm(X - P * [m, 1, 1], axis=1) / r, 0, 1); ds += ((1 - u * u) ** 2)[:, None] * dep * [m, 1, 1]
        if not is_last: self.tmp = dict(self.X); self.tmp[id] = X + ds; self.draw(); return
        k = np.flatnonzero(np.abs(ds).max(1) > 1e-5)
        if len(k): self.sel = (id, v); self.do_edit(dict(tool='brush', ids=[id], where_at=k.tolist(), vec=np.round(ds[k], 5).ravel().tolist()))

    # ----- end
    def unused_name(self):
        b = re.sub(r'[\\/:*?"<>|]+', ' ', self.p.pack.title).strip(); d = Path(config.read_data().get('outputs') or QStandardPaths.writableLocation(QStandardPaths.DownloadLocation) or Path.home()); i = 1
        n = re.sub(r'[\\/:*?"<>|]+', ' ', self.p.body_name())
        while (d / f'{b} {n} v{i}.pmp').exists(): i += 1
        return d / f'{b} {n} v{i}.pmp'
    def export_pack(self):
        f, _ = QFileDialog.getSaveFileName(self, txt('Create the pack'), str(self.unused_name()), txt('Penumbra pack (*.pmp)'), options=QFileDialog.DontConfirmOverwrite)
        if f: self.write_data(f if f.lower().endswith('.pmp') else f + '.pmp')
    def write_data(self, f):
        config.remember(outputs=str(Path(f).parent)); p = self.p
        def completed(r): saved = self.save_project(quiet=True); self.go_to(self.p_outfit); b = QMessageBox(QMessageBox.Information, txt('Pack created'), txt('<b>{pack}</b> is ready.<br><br>1. Import it into Penumbra.<br>2. Choose the same chest size as your body.<br>3. Try the outfit while moving.<br><br>If you see a problem, go back to the home page and click “I saw a problem in game”.', pack=Path(r).name), parent=self); saved or b.setInformativeText(txt('The pack is complete, but your project could not be saved.') + '\n\n' + self.unsaved); d = b.addButton(txt('Open the folder'), QMessageBox.ActionRole); b.addButton(txt('Close'), QMessageBox.AcceptRole); self.dialog = b; b.exec(); b.clickedButton() is d and QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(r).parent)))
        self.run_job(lambda d: p.export_pack(f), completed, 'Creating the pack')
    def about(self):
        dialog = QDialog(self)
        dialog.setWindowTitle(txt('About') + ' · Gearweave')
        dialog.setMinimumWidth(440)
        icon = QLabel()
        icon.setAlignment(Qt.AlignCenter)
        icon.setPixmap(self.windowIcon().pixmap(88, 88))
        name = label('Gearweave', 't')
        version = label(version_text(), 'eyebrow')
        description = label(help_text.about())
        description.setMaximumWidth(430)
        for item in (name,version,description):
            item.setAlignment(Qt.AlignCenter)
        dialog.setLayout(column(icon,name,version,description,
            make_button('Close',dialog.accept,True),margin=32,gap=15))
        self.dialog = dialog
        dialog.exec()

    def help_text(self):
        D = QDialog(self); D.setWindowTitle(txt('Help')); D.resize(820, 720); t = QTextBrowser(); t.setOpenLinks(False); t.setHtml(help_text.guide())
        def url(u):
            k, v = u.toString().split(':', 1); D.accept()
            if self.pages.currentWidget() is not self.p_outfit: return self.show_error(txt('Open an outfit first to use this tool.'))
            if k != 'tool' or v not in tools.TOOLS: return
            self.tmp = None
            self.tool = v
            self.draw()
            self.mode(keep=True)
        t.anchorClicked.connect(url); D.setLayout(column(t, row(None, make_button('Close', D.accept, True)), margin=14)); self.dialog = D; D.exec()

    # ----- new versions
    def _build_updates(self):
        """Settings: look for a new version now, or once a day when the program opens."""
        self.b_update = make_button('Look for an update', self.look_for_update)
        if updates.in_flatpak(): self.b_update.setText(txt('Open the download page')); return row(self.b_update, None)
        c = QCheckBox(txt('Look for a new version once a day, when the program opens')); c.setToolTip(txt('Only the list of versions on GitHub is read.')); c.setChecked(config.read_data().get('updates', True) is not False); c.toggled.connect(lambda v: self.keep_settings(updates=v)); return row(c, None, self.b_update)
    def look_for_update(self, manual=True):
        if manual and updates.in_flatpak(): QDesktopServices.openUrl(QUrl(updates.PAGE)); return
        if manual: self.b_update.setEnabled(False); self.b_update.setText(txt('Looking…'))
        def work():
            try: r = updates.look()
            except Exception as e: r = e
            try: self.update_read.emit(r, manual)
            except RuntimeError: pass       # window closed in the meantime
        threading.Thread(target=work, daemon=True).start()       # never holds back the window, even without internet
    def _update_read(self, r, manual):
        if manual: self.b_update.setEnabled(True); self.b_update.setText(txt('Look for an update'))
        if isinstance(r, Exception):
            if manual: self.show_error(str(r))
            return
        try: d = config.write_data(update_check=time.time())
        except OSError: d = config.read_data()
        if manual and not r: b = QMessageBox(QMessageBox.Information, self.windowTitle(), txt('You already have the latest version: {version}.', version=config.VERSION), parent=self); self.dialog = b; b.exec()
        elif r and (manual or r['version'] != d.get('skipped_version')): self.new_version = r; self.offer_update(manual)
    def offer_update(self, manual=False):
        """Show the new version, once. By itself, only on the home page: never over a conversion or an outfit."""
        d = self.new_version
        if not d or self.busy or self.closing or not (manual or self.pages.currentWidget() is self.p_home): return
        if QApplication.activeModalWidget() or QApplication.activePopupWidget(): QTimer.singleShot(1000, lambda: self.offer_update(manual)); return
        self.new_version = None; D = QDialog(self); D.setWindowTitle(txt('New version')); D.resize(620, 520); t = QTextBrowser(); t.setOpenExternalLinks(True); t.setMarkdown(d['notes']); size = d['file'] and round(d['file']['size'] / 1000000)
        def skip(): config.remember(skipped_version=d['version']); D.reject()
        D.setLayout(column(label(txt('{name} {version} is available', name=updates.NAME, version=d['version']), 't'), label(txt('You have version {version}.', version=config.VERSION), 's'), t, label(txt('The file ({size} MB) goes to your downloads folder. The version you are using stays where it is.', size=size) if size else txt('The download page opens in your browser.'), 's'), row(make_button('Skip this version', skip), None, make_button('Later', D.reject), make_button('Download', D.accept, True)), margin=20, gap=12)); self.dialog = D
        if D.exec() != QDialog.Accepted: return
        if not d['file']: QDesktopServices.openUrl(QUrl(d['page'])); return
        folder = QStandardPaths.writableLocation(QStandardPaths.DownloadLocation) or str(Path.home()); self.run_job(lambda j: updates.download(d, folder, j), self._update_ready, 'Downloading the new version', can_cancel=True)
    def _update_ready(self, f):
        self.go_to(self.before); b = QMessageBox(QMessageBox.Information, txt('New version'), txt('<b>{file}</b> is in your downloads folder.', file=escape(f.name)), parent=self); b.setInformativeText(txt('Close this window, then open the new file. Your projects, your bodies and your settings are kept.')); o = b.addButton(txt('Open the folder'), QMessageBox.AcceptRole); b.addButton(txt('Close'), QMessageBox.RejectRole); self.dialog = b; b.exec()
        if b.clickedButton() is o: QDesktopServices.openUrl(QUrl.fromLocalFile(str(f.parent)))


background_render = (.177, .184, .235)


class EnglishTexts(QTranslator):
    def translate(self, tr_context, source, precision=None, n=-1): return source.replace('%n', str(n)) if source else ''
    def isEmpty(self): return False


def translate_qt(a):
    """Standard Qt buttons (Save, Cancel...) and number format in the chosen language."""
    l = QLocale(language.code()); QLocale.setDefault(l)
    if getattr(a, 'translation', None): a.removeTranslator(a.translation)
    a.translation = t = (EnglishTexts if language.code() == 'en' else QTranslator)(a)       # in English, hide the system translation
    if language.code() == 'en' or t.load(l, 'qtbase', '_', QLibraryInfo.path(QLibraryInfo.TranslationsPath)): a.installTranslator(t)


def application(lang=None):
    QSurfaceFormat.setDefaultFormat(renderer.format_gl()); a = QApplication(sys.argv[:1]); a.setApplicationName('Gearweave'); a.setApplicationVersion(config.VERSION); a.setDesktopFileName('io.github.rootcaster.Gearweave' if getattr(sys, 'frozen', False) else 'local-gearweave'); a.setWindowIcon(QIcon(str(Path(__file__).with_name('gearweave.svg')))); language.choose(lang or config.read_data().get('language') or language.system_language()); translate_qt(a); a.setStyle('Fusion'); a.styleHints().setColorScheme(Qt.ColorScheme.Dark); q = QPalette(QColor('#131d0c'))
    for r, c in ((QPalette.Window, '#131d0c'), (QPalette.WindowText, '#efeffa'), (QPalette.Base, '#222d19'), (QPalette.Text, '#efeffa'), (QPalette.Button, '#222d19'), (QPalette.ButtonText, '#efeffa'), (QPalette.ToolTipBase, '#222d19'), (QPalette.ToolTipText, '#efeffa'), (QPalette.Highlight, '#527c33')): q.setColor(r, QColor(c))
    a.setPalette(q); q.setColor(QPalette.Window, QColor('#a4c783')); a.setPalette(q, 'QCheckBox')       # Fusion draws the outline of the boxes from this colour: an empty box must be visible
    a.setStyleSheet(STYLE); return a


def main(file_path=None, lang=None):
    a = application(lang); a.main_window = f = MainWindow(); f.show()
    if bodies.ready() and updates.is_due(): f.look_for_update(manual=False)
    if file_path and Path(file_path).is_file() and bodies.ready() and Path(file_path).resolve().parent == config.PROJECTS.resolve(): f.open_project(Path(file_path).resolve())
    return a.exec()
