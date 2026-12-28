"""Pages of the programs that fit several bodies: list of the bodies, sizes to convert to, skin that follows the fabric. Used together with window.py."""
from .widgets import *
from . import known_bodies, worn


class ToBodies:
    def known(self): return bodies.Catalogue().known()       # bodies with a line in the list
    def choose_family(self, family): self.show_target(family)

    # ----- list of the bodies
    def _build_more(self): super()._build_more(); self.p_bodies = self._page(self._build_bodies); self.list_bodies()
    def _setup_lines(self): self.l_bodies = label('', 's'); return [self.l_bodies]
    def _setup_buttons(self): return [make_button('Add a body from a file…', self.add_body, help_text='For a body that is not installed in Penumbra: choose its .pmp file.')]
    def _home_buttons(self): return [make_button('Bodies', self.show_bodies, help_text=own.SAY['bodies_hint'])]
    def list_bodies(self):
        f = ', '.join(self.known()); self.l_bodies.setText('' if not f else txt('Bodies ready: {items_list}', items_list=f) if bodies.ready() else txt('Added: {items_list}. Now click Read the bodies.', items_list=f))
    def add_body(self):
        f, _ = QFileDialog.getOpenFileName(self, txt('Choose a body'), str(Path.home()), txt('Penumbra pack (*.pmp)'))
        if f: self.run_job(lambda d: bodies.add_body(f), lambda n: (self.list_bodies(), self.show_bodies() if bodies.ready() else self.go_to(self.p_setup)), 'Reading the installed bodies')       # at the first launch, the bodies are still to be read
    def _build_bodies(self, w):
        self.body_filter = QLineEdit(); self.body_filter.setPlaceholderText(txt('Search a body…')); self.body_filter.setClearButtonEnabled(True); self.body_filter.textChanged.connect(lambda _: self.fill_bodies())
        self.body_state = QComboBox(); [self.body_state.addItem(txt(t), k) for k, t in (('', 'All bodies'), ('ready', 'Ready'), ('available', 'To download'), ('missing', 'Not found'))]; self.body_state.activated.connect(lambda _: self.fill_bodies())
        self.body_legend = QHBoxLayout(); self.body_rows = QVBoxLayout(); self.body_rows.setSpacing(6); g = QScrollArea(); g.setWidgetResizable(True); g.setWidget(page(self.body_rows)); self.body_scroll = g
        w.setLayout(column(row(make_button(own.SAY['home'], self.show_home), None, make_button('Read my bodies again', self.run_setup, help_text='After installing a body in Penumbra.'), make_button('Add a body from a file…', self.add_body, True, 'For a body that is not installed in Penumbra: choose its .pmp file.')), label(txt(own.SAY['bodies']), 't'), label(own.SAY['bodies_intro'], 's'), self.body_legend, row(self.body_filter, self.body_state), g, margin=24, gap=12))
    def show_bodies(self): self.fill_bodies(); self.go_to(self.p_bodies)
    def fill_bodies(self):
        empty(self.body_rows); empty(self.body_legend); l = known_bodies.table(self.known()); states = dict(ready=('dot_ready', 'Ready'), available=('dot_available', 'To download'), missing=('dot_missing', 'Not found')); word, only = self.body_filter.text().strip().lower(), self.body_state.currentData(); last = 0; shown = 0
        for k, (dot, t) in states.items(): self.body_legend.addWidget(label('●', dot, False)); self.body_legend.addWidget(label(f'{txt(t)}  {sum(x[2] == k for x in l)}', '', False)); self.body_legend.addSpacing(18)
        self.body_legend.addStretch(1)
        for group, name, state, url, access, remark, names in l:
            if word not in f'{name} {names}'.lower() or only and state != only: continue
            if group != last: self.body_rows.addWidget(label(txt(group or 'Your other bodies'), 'q')); last = group
            detail = [txt(states[state][1])] + ([txt('free, no account' if access == known_bodies.FREE else 'the site may ask you to sign in')] if state == 'available' else [txt('named by some outfits, no page found')] if state == 'missing' else []) + ([txt(remark, names=names) if names else txt(remark)] if remark else [])
            line = row_widget(label('●', states[state][0], False), label(name, 'body_name', False), label('  ·  '.join(detail), 's', False), None, *([make_button('Open its page', lambda u=url: QDesktopServices.openUrl(QUrl(u)))] if url else [])); line.setObjectName('body_row'); self.body_rows.addWidget(line); shown += 1
        if not shown: self.body_rows.addWidget(label('No body with this name.', 's'))
        self.body_rows.addStretch(1)

    # ----- sizes to convert to
    def _build_goal(self, *more):
        """Card of the new body. more: what comes below its name."""
        self.c_family = QComboBox(); self.c_family.activated.connect(lambda _: self.choose_family(self.c_family.currentData())); self.g_target = QVBoxLayout(); self.g_target.setSpacing(10); self.c_shapes = {}; self.c_legs = {}; self.c_pieces = {}
        t = QScrollArea(); t.setWidgetResizable(True); t.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff); t.setWidget(page(self.g_target)); self.convert_action = make_button('Convert', self.convert_all, True)
        shapes = page(column(label(txt('02    /    NEW BODY'),'eyebrow'), self.c_family, *more, t, self.convert_action, margin=22, gap=12))
        shapes.setObjectName('card')
        shapes.setFixedWidth(380)
        return shapes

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
        self.convert_action.setEnabled(all(any(c.isChecked() for c in l.values()) for l in (self.c_shapes, self.c_legs)))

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

    # ----- sizes shown
    def _build_sizes(self):
        self.c_shape, self.c_legs_shown = QComboBox(), QComboBox(); self.l_shape, self.l_legs = label('Chest', folded=False), label('Legs', folded=False)
        for c in (self.c_shape, self.c_legs_shown): c.setToolTip(txt('Size shown')); c.setMaximumWidth(260)
        return [(self.l_shape, self.c_shape), (self.l_legs, self.c_legs_shown)]
    def size_names(self, p): return p.chests(), p.shown_legs()
    def shape_name(self): return self.p.shape(self.c_shape.currentText(), self.c_legs_shown.currentText())

    # ----- the skin follows the fabric
    def _skin_line(self):
        self.l_skin = label('The skin is being adjusted…', 's', False); self.l_skin.hide(); self.skin_wait = QTimer(self); self.skin_wait.setSingleShot(True); self.skin_wait.setInterval(600); self.skin_wait.timeout.connect(self.follow_skin); self.skins_shown = {}       # {shape: (positions of the fabric, its skin)}
        return [self.l_skin]
    def skin_rests(self): return False       # True: more changes are about to come
    def show_outfit(self, p, message=None): self.skins_shown = {}; super().show_outfit(p, message)
    def _skin(self):
        """Last known skin of this shape, as in the created pack; the plain body until it is known."""
        r = self.skins_shown.get(self.shape_name())
        if r: return r[1]
        c = self.p.T.target(self.shape_name())[0]; return c['P'], c['T']
    def follow_skin(self):
        """Bring the skin up to date without holding back the window. Any other work stops it, and it starts again after a short rest."""
        if not self.p or self.closing or self.pages.currentWidget() is not self.p_outfit or not self.computed or self.computed[0] is not self.p: self.l_skin.hide(); return       # nothing on screen yet: refresh() calls again
        f, X = self.shape_name(), self.X; r = self.skins_shown.get(f)
        if self.busy or self.skin_job or self.stroke or self.computed[1] != f or self.skin_rests(): self.skin_wait.start(); return
        exact = bool(r) and r[0] is X       # the outfit at rest is up to date: an animation, which uncovers more, needs the skin of the pack
        if exact and (self.moving is None or self.exact): self.l_skin.hide(); return
        p, s = self.p, self.p.frozen(); self.l_skin.show(); t = self.skin_job = Job(lambda d: geo.interruptible(d.tick, lambda: worn.worn_skin(s, f, X, False) if exact else project.skin_view(s, f, X)), True)
        def ended(skin=None):
            self.skin_job = None
            if self.closing: self.jobs or self.close(); return
            if skin is not None and exact: self.put_exact_skin(p, f, X, skin)
            elif skin and p is self.p: self.skins_shown[f] = X, skin; self.draw()
            self.follow_skin()
        def failed(m, d):
            if exact: self.exact = True
            elif p is self.p: self.skins_shown[f] = X, self._skin()       # not again for this state
            ended(); self.show_error(m, d)
        t.completed.connect(ended); t.stopped.connect(ended); t.failed.connect(failed); self._guard = getattr(self, '_guard', [])[-6:] + [t]; t.start()
    def stop_skin(self):
        """Give way to other work. Returns what must be over before it starts: both use the same outfit."""
        if self.skin_job: self.skin_job.cancelled = True; self.skin_wait.start()
        return self.skin_job
    def after_skin(self, f):
        """The same work, once the skin has stopped."""
        t = self.stop_skin(); return (lambda d: (t.wait(), f(d))[1]) if t else f
