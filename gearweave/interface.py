"""Gearweave window: what is particular to this program. The rest is in window.py and to_bodies.py."""
from .window import *
from .to_bodies import *
from .by_size import *
from PySide6.QtWidgets import QListView
from . import game, removals, toggles, wardrobe
from .bodies import PLACES
from .pack import NAMES, Pack


class MainWindow(BySize, ToBodies, Window):
    def __init__(self):
        super().__init__()
        if bodies.ready() and bodies.outdated() and Path(self.e_mods.text().strip() or '?').is_dir(): self.run_setup()
    def start(self): self.outfit = {}; self.marked = None

    # ----- clothes of the game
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
        icon.setPixmap(QIcon(str(Path(__file__).with_name(f'{NAME.lower()}.svg'))).pixmap(46,46))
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
        rail = page(column(row(icon,label(NAME,'brand',False),None), motto,
            *nav, *self._home_buttons(), None, make_button('Settings',lambda: self.go_to(self.p_setup)),
            row(make_button('Help',self.help_text),make_button('About',self.about)),
            self.language_menu(), label(version_text(), 's', False), margin=20,gap=14))
        rail.setObjectName('rail')
        rail.setFixedWidth(266)
        layout = QHBoxLayout(w)
        layout.setContentsMargins(18,18,18,18)
        layout.setSpacing(16)
        layout.addWidget(rail)
        layout.addWidget(self.library,1)

    def fill_home(self): self.fill_clothes()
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

    # ----- choosing the body
    def _build_choices(self, w):
        self.g_choices = QVBoxLayout(); self.l_notice = label('', 's'); g = QScrollArea(); g.setWidgetResizable(True); g.setWidget(page(self.g_choices))
        options = page(column(label(txt('01    /    YOUR OUTFIT'),'eyebrow'), g, self.l_notice, margin=22,gap=14))
        options.setObjectName('card')
        self.g_choices.setSpacing(14)
        self.l_wearers = label('', 's')
        w.setLayout(column(row(make_button(own.SAY['home'], self.show_home),None,label(txt('{name}    /    SETUP', name=NAME.upper()),'eyebrow',False)),
            row(options,self._build_goal(self.l_wearers)),margin=26,gap=18))
        w.layout().setStretch(1,1)

    def check_shapes(self, *_): super().check_shapes(); getattr(self, 'pack', None) is None and self.convert_action.setEnabled(False)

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

    # ----- outfit
    def _build_side(self):
        self.side_toggle = self.pieces_toggle = make_button('Remove pieces'); self.pieces_toggle.setCheckable(True)
        self.skin_later = QTimer(self); self.skin_later.setSingleShot(True); self.skin_later.setInterval(1200); self.skin_later.timeout.connect(self._skin_after_boxes)
        self.pieces_list = QVBoxLayout(); self.pieces_list.setSpacing(3)
        scroll = QScrollArea(); scroll.setWidgetResizable(True); scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff); scroll.setWidget(page(self.pieces_list))
        by_hand = [make_button(tools.TOOLS[k][0], lambda k=k: self.take_off_pieces(k), help_text=tools.TOOLS[k][1]) for k in ('remove', 'erase')]; [b.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed) for b in by_hand]
        self.all_back = make_button('Put everything back', self.put_all_back)
        self.options = page(column(label('Remove pieces', 'q'), label('Uncheck a piece to take it off. Point at it to see it in red.', 's'), scroll, label('Directly on the outfit', 'eyebrow'), column(*by_hand, gap=6), self.all_back, margin=12))
        self.options.layout().setStretch(2, 1); self.options.setMinimumWidth(240); self.options.setMaximumWidth(440)
        self.pieces_toggle.toggled.connect(self.options.setVisible)
    def fill_side(self): self.marked = None; self.stroke = None; self.list_pieces(); self.pieces_toggle.setChecked(self.width() >= 1250)
    def dressed(self, q): return pictures.dress(self.p.pack, q)
    def seen_faces(self, p): return p.T[self.p.seen_faces(p)]
    def skeletons(self): return (f'c{self.p.pack.race}',) * 2
    def skin_rests(self): return self.skin_later.isActive()
    def refresh(self): self.skin_later.stop(); super().refresh()
    def after_replay(self): self.update_pieces()
    def usual_folder(self): return QStandardPaths.writableLocation(QStandardPaths.DownloadLocation) or Path.home()
    FRAME = {game.MEN: (.86, 2.0), game.BIG: (1.05, 2.4), game.WOMEN: (.80, 1.85)}       # middle and height of the picture
    def turn(self, a):
        y, h = self.FRAME[self.p.pack.race] if self.p else (.80, 1.85); self.cam.yaw, self.cam.pitch, self.cam.cam_height = a, 0., h; self.cam.centre = np.array([0, y, 0]); c, s = np.cos(np.radians(a)), np.sin(np.radians(a)); self.cam.whole = 2.12 * max((np.abs(q.Y[:, 0] * c - q.Y[:, 2] * s).max() for q in self.p.T.part_list), default=0.) if self.p else 0.; self.v1.update(); self.v2.update()
    def render_items(self, X, source=False, selected=None):
        T = self.p.T; r = []; cl = []; c = T.src_view if source else T.target(self.shape_name())[0]
        for i, p in enumerate(T.part_list):
            P = p.Y if source else X[p.id]; t = p.texture if self.textured else None; seen = toggles.visible(p, self.p.pack.mask(p.place)) if source else self.p.seen_faces(p); mark = np.zeros(len(p.T), bool)
            if not source and self.marked and self.marked[0] == p.id: mark = self.marked[1] & seen       # about to be taken off
            if not source and self.stroke and self.stroke.get('gone') is not None and self.stroke['id'] == p.id: seen = seen & ~self.stroke['gone']
            N = geo.normals_of(P, p.T, p.fabric.w); alpha = 0. if p.id in self.hidden_items else 1.; r.append(renderer.RenderItem(P, p.T[seen & ~mark], N, (.62, .62, .62) if self.textured else COLOURS[i % len(COLOURS)], None, alpha, p.id == selected, p.double, p.UV if t else None, t)); cl.append(p.id)
            if mark.any(): r.append(renderer.RenderItem(P, p.T[mark], N, (.95, .16, .22), None, alpha, False, True)); cl.append(p.id)
        P, F = (c['P'], c['T']) if source else self._skin(); r.append(renderer.RenderItem(P, F, geo.normals_of(P, F, geo.weld_vertices(P)), SKIN)); return self.mark_piece(r, cl + ['skin'], source)

    # ----- pieces to take off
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
    def mode(self, keep=False):
        if self.marked and not (keep and self.tool == 'remove'): self.marked = None; self.stroke = None; self.draw()
        super().mode(keep)
    def own_settings(self, o, l):
        if o == 'remove':
            whole = make_button('Take off the whole part', lambda: self.take(None)); self.marked = None
            if self.v2.point is None: l.addWidget(label('Click the piece to take off in “Your outfit”.', 's')); self.tool_actions.addWidget(whole); self.draw(); return
            for key, title in (('attached', 'With the small pieces that touch it'), ('both', 'The same on the other side')): k = QCheckBox(txt(title)); k.setChecked(getattr(self, 'cut_' + key)); k.toggled.connect(lambda v, key=key: (setattr(self, 'cut_' + key, v), self.mark())); l.addWidget(k)
            self.l_mark = label('', 's'); l.addWidget(self.l_mark); self.tool_actions.addLayout(row(whole, make_button('Take off this piece', lambda: self.take(self.pieces), True))); self.mark()
        elif o == 'erase':
            q = QDoubleSpinBox(); q.setRange(.5, 15); q.setValue(self.eraser_size); q.setSuffix(' cm'); q.valueChanged.connect(lambda v: setattr(self, 'eraser_size', v)); self.inputs['r'] = q; l.addLayout(row(label('Brush size', folded=False), q)); m = QCheckBox(txt('Do the same on the other side')); m.setChecked(self.eraser_mirror); m.toggled.connect(lambda v: setattr(self, 'eraser_mirror', v)); self.inputs['mirror'] = m; l.addWidget(m)
            l.addWidget(label('Rub what you want to take off in “Your outfit” with the left button held down. To turn the view, start next to the outfit.', 's'))
    eraser_size, eraser_mirror, cut_attached, cut_both, pieces = 3., False, True, False, []
    def mark(self):
        """Remove a piece: shows in red what the click has found."""
        p = self.p.T.component(self.sel[0]); left = self.p.seen_faces(p); self.pieces = removals.piece_at(p, self.sel[1], (.018 if self.p.pack.race == game.BIG else .012) if self.cut_attached else 0., left)
        if self.cut_both: self.pieces = removals.both_sides(p, self.pieces)
        self.marked = p.id, np.isin(p.fabric.lab[p.fabric.w[p.T[:, 0]]], self.pieces); self.l_mark.setText(txt('In red: what will be taken off.')); self.draw()
    def take(self, pieces): self.marked = None; self.v2.point = None; self.do_edit(dict(tool='remove', ids=[self.sel[0]], pieces=pieces))
    def rub_fabric(self, spot, is_last): self.rub_out(spot, is_last) if self.tool == 'erase' and not self.busy and 'r' in self.inputs else super().rub_fabric(spot, is_last)
    def rub_out(self, spot, is_last):
        """Eraser: the triangles under the brush disappear at once; the skin comes back when the button is released."""
        if not is_last:
            id, v, P = spot; P = self.at_rest(id, v, P); p = self.p.T.component(id)
            if self.stroke is None: self.stop_skin(); self.stroke = dict(id=id, vertex=v, gone=np.zeros(len(p.T), bool), middle=self.X[id][p.T].mean(1))
            for m in ([1, -1] if self.inputs['mirror'].isChecked() else [1]): self.stroke['gone'] |= np.linalg.norm(self.stroke['middle'] - P * [m, 1, 1], axis=1) < self.inputs['r'].value() / 100
            self.draw(); return
        s, self.stroke = self.stroke, None
        if s is None: return
        k = np.flatnonzero(s['gone'] & self.p.faces(self.p.T.component(s['id'])))
        if len(k): self.sel = (s['id'], s['vertex']); self.v2.point = None; self.do_edit(dict(tool='erase', ids=[s['id']], faces=k.tolist()))


def main(file_path=None, lang=None): return run(MainWindow, file_path, lang)
