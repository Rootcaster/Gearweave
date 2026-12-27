"""The bodies known to the program: how to recognise them by their name and where their page is. No body is shipped or downloaded: this is only a list.
The clothes start from the body of the game itself, for men or for women, and arrive at one of these: one is enough. To add another one: a line here, then real clothes tried on it."""
import re
HELIO = 'https://heliosphere.app/mod/'
FREE, ACCOUNT, NOWHERE = 'free', 'account', 'nowhere'; TEXT = 'Also contains: {names}'       # FREE: direct download without an account. ACCOUNT: the site may ask to sign in
MEN, BIG, WOMEN = 'Bodies for men', 'Bodies for Roegadyn and Hrothgar men', 'Bodies for women'
# name, pattern (on the name in lower case, + and _ replaced by a space), role, page, access, remark, names for the remark
KNOWN = (
    ('TBSE', r'(\btbse\b|\bbody se\b)(?! ?-? ?[xzqhf]\b)', MEN, HELIO + '00e1decfyd2aqbhb7x20b9ccbm', FREE),
    ('HR3', r'\bhr ?body ?3\b|\bhr ?3\b', BIG, 'https://www.xivmodarchive.com/search?name=hrbody', ACCOUNT, 'Roegadyn, Hrothgar'),
    ('Tre+', r'\btre\b', WOMEN, HELIO + 'ftaxs2xnvh7d75v2yvwf0tmsb4', FREE),
    ('Bibo+', r'\bbibo\b', WOMEN, HELIO + 'bibo', FREE),
    ('YAB+', r'yet another body|\byab\b', WOMEN, HELIO + 'yab', FREE),
    ('Rue+', r'\brue\b', WOMEN, HELIO + 'rue', FREE),
    ('LavaBod+', r'lava ?bod|\blava\b|\bla ?rue\b|lavarue', WOMEN, HELIO + 'awv0qv39ch0gzavbxxj3js4mb8', FREE, TEXT, 'LaRue, Omoi, Teardrop, Cupcake, Sugar'))
# bodies derived from these ones: they carry the name of their base, but have another shape or other bones
DERIVED = re.compile(r'\byas\b|\bnymph\b|\byara\b|\bvanilla\b|\bplush\b|\bkniku\b|\buranus\b|\bjupiter|\bbacchante\b|\bpythia\b|\bcompat|\brue ?- ?b\b|yet another (?!body)|\bsagii|\bdewdrop\b|\bgaia\b|soft tummy')
FIRST = ('LavaBod+',)       # its packs often name YAB+ or Rue+ too: tried before them
RACE = {MEN: '0101', BIG: '0901', WOMEN: '0201'}       # common model of the men, of the big men, of the women
HIGH = {'0101': '0301'}       # Highlander men: a model of their own for the tops, and the one of the common man, reshaped by the game, for the rest
GAME = {'0101': 'Game body, men', '0901': 'Game body, Roegadyn', '0201': 'Game body, women'}
_by_name = {k[0]: (re.compile(k[1]), RACE[k[2]]) for k in KNOWN}; _order = [*FIRST, *(k[0] for k in KNOWN if k[0] not in FIRST)]
TARGETS = [k[0] for k in KNOWN]


def family_of(name):
    """Which known body a mod is, from its name, or None."""
    n = name.lower().replace('+', ' ').replace('_', ' '); f = next((f for f in _order if _by_name[f][0].search(n)), None); return None if DERIVED.search(n) else f
def race_of(family): return _by_name[family][1]
def for_women(family): return race_of(family) == RACE[WOMEN]


def table(ready):
    """Rows for the list: (group, name, state, page, access, remark, names). `ready`: families already read on this computer."""
    return [(k[2], k[0], 'ready' if k[0] in ready else 'available', k[3], k[4], *(*k[5:], '', '')[:2]) for k in KNOWN]
