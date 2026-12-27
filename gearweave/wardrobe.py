"""The clothes of the game as a list with icons, and the outfit being put together."""
import unicodedata
from PySide6.QtCore import QAbstractListModel, QModelIndex, QSize, Qt
from PySide6.QtGui import QIcon, QImage, QPixmap
from . import game, textures
from .bodies import PLACES
from .language import txt
from .pack import NAMES


def plain(t): return unicodedata.normalize('NFKD', t.replace('œ', 'oe').replace('’', "'").casefold()).encode('ascii', 'ignore').decode()


_icons = {}
def icon(e):
    """Picture of a garment, read from the game, or an empty one."""
    n = e.get('icon', 0)
    if n not in _icons:
        try: a = textures.decode(game.read(game.icon(n))); _icons[n] = QIcon(QPixmap.fromImage(QImage(a.tobytes(), a.shape[1], a.shape[0], 4 * a.shape[1], QImage.Format_RGBA8888)))
        except Exception: _icons[n] = QIcon()
    return _icons[n]


class Wardrobe(QAbstractListModel):
    """Clothes that match a search. The icons are only read for the rows on screen."""
    def __init__(self, parent=None): super().__init__(parent); self.every = []; self.words = []; self.shown = []
    def fill(self, items): self.beginResetModel(); self.every = items; self.words = [plain(e['name']) for e in items]; self.shown = items; self.endResetModel()
    def search(self, text, place):
        w = plain(text).split(); self.beginResetModel(); self.shown = [e for e, n in zip(self.every, self.words) if (not place or e['place'] == place) and all(x in n for x in w)]; self.endResetModel(); return len(self.shown)
    def rowCount(self, parent=QModelIndex()): return 0 if parent.isValid() else len(self.shown)
    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid(): return None
        e = self.shown[index.row()]
        if role == Qt.DisplayRole: return f"{e['name']}\n{txt(NAMES[e['place']])}"
        if role == Qt.DecorationRole: return icon(e)
        if role == Qt.UserRole: return e
        if role == Qt.SizeHintRole: return QSize(100, 52)


def add(outfit, e):
    """The outfit with this garment in its place. {place: garment}. A one-piece garment takes off what it replaces, and the other way round."""
    r = {p: x for p, x in outfit.items() if p not in covered(e) and e['place'] not in covered(x)}; r[e['place']] = e; return {p: r[p] for p in PLACES if p in r}
def covered(e): return game.COVERS.get(e['category'], ())


def matching(outfit, items):
    """Garments of the same set for the empty places: same model number, then same variant and the closest name."""
    r = dict(outfit)
    for e in list(outfit.values())[:1]:
        for p in PLACES:
            l = [x for x in items if x['place'] == p and x['eq'] == e['eq']]
            if p in r or not l or any(p in covered(x) for x in r.values()): continue
            words = set(plain(e['name']).split()); r = add(r, max(l, key=lambda x: (x['variant'] == e['variant'], len(words & set(plain(x['name']).split())), -len(x['name']))))
    return r
