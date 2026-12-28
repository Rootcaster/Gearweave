"""Check that every displayed text exists in French and German, with the same {…} fields. python check_texts.py"""
import ast, re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from gearweave import checks, known_bodies, phrases, tools, pack, outfit, interface, own
from gearweave.texts import TEXTS


def used_texts():
    r = {}
    for f in sorted((Path(__file__).parent / 'gearweave').glob('*.py')):
        if f.name == 'texts.py': continue
        for n in ast.walk(ast.parse(f.read_text(encoding='utf-8'))):
            if not isinstance(n, ast.Call): continue
            title = getattr(n.func, 'id', getattr(n.func, 'attr', ''))
            if title in ('txt', 'label', 'make_button', 'slider', 'ch', 'run_job', 'show_outfit'):
                for a in [*n.args, *[k.value for k in n.keywords if k.arg == 'help_text']]:
                    for c in ([a.body, a.orelse] if isinstance(a, ast.IfExp) else [a]):
                        if isinstance(c, ast.Constant) and isinstance(c.value, str) and (title == 'txt' or len(c.value) > 2): r.setdefault(c.value, f.name)
    [r.setdefault(x, 'own') for x in own.SAY.values()]
    for l in ([x for v in tools.TOOLS.values() for x in v], [z for z, _ in tools.AREAS], list(tools.GROUPS), phrases.PHRASES, checks.SENTENCES.values(), pack.NAMES.values(), [x for v in pack.SIZES.values() for x in v], outfit.DEFAULT_NAMES.values(), interface.MainWindow.WEARERS.values()): [r.setdefault(x, 'tables') for x in l]
    s = (Path(__file__).parent / 'gearweave/outfit.py').read_text(encoding='utf-8'); [r.setdefault(x, 'outfit') for x in ('Small details', 'Lower body', 'top', 'legs', 'hands', 'feet', 'Dress', 'Skirt', 'Panties', 'Trousers')]
    [r.setdefault(x, 'interface') for x in ('Every place', 'The same on the other side', 'With the small pieces that touch it', 'Front', 'Back', 'Side', 'Other side', 'Left or right', 'Down or up', 'Back or front', 'Tilt forward or back', 'Turn around itself', 'Tilt sideways', 'Width', 'Height', 'Depth')]
    [r.setdefault(x, 'help_text') for x in ('A 3D studio for fitting, adjusting and exporting outfits.', 'Compare the original and the fitted garment, adjust individual pieces and save your work as a project.', 'The program runs on your computer. Check the result in motion before using the exported outfit.', 'Open source · MIT license', 'Hands', 'Feet')]
    [r.setdefault(x, 'known_bodies') for k in known_bodies.KNOWN for x in (k[2], *k[5:6])]; [r.setdefault(x, 'known_bodies') for x in known_bodies.GAME.values()]; [r.setdefault(x, 'interface') for x in ('All bodies', 'Ready', 'To download', 'Not found', 'Your other bodies', 'free, no account', 'the site may ask you to sign in', 'named by some outfits, no page found')]
    [r.pop(x, None) for x in ('alpha', 'dimension', 'Gearweave', 'eyebrow', 'phrase', 'brand', 'body_name', 'warn')]
    return r


if __name__ == '__main__':
    k = used_texts(); missing = [x for x in k if x not in TEXTS]; placeholders = lambda t: sorted(re.findall(r'\{(\w*)\}', t)); tags = lambda t: sorted(re.findall(r'</?\w+>', t))
    for x in missing: print('MISSING', k[x], repr(x))
    wrong = [x for x, v in TEXTS.items() if any(placeholders(x) != placeholders(t) or tags(x) != tags(t) or not t.strip() for t in v)]; too_much = [x for x in TEXTS if x not in k]
    for x in wrong: print('FIELDS', repr(x))
    for x in too_much: print('UNUSED', repr(x))
    print(len(k), 'texts,', len(missing), 'missing,', len(wrong), 'inconsistent'); sys.exit(bool(missing or wrong))
