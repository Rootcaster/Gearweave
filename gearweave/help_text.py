"""One-page guide, sorted by problem. The links open the right tool directly."""
from . import config
from .language import txt
from .tools import TOOLS, GROUPS
def L(o): return f'<a href="tool:{o}">{txt(TOOLS[o][0])}</a>'


def guide():
    lines = ['<h2>Gearweave</h2>', '<p>' + txt('Choose a part in the picture or the list, then select a tool.') + '</p>',
             '<p>' + txt('Click a tool below to open it. Preview the change, then apply it or discard the preview.') + '</p>']
    lines.append('<h3>' + txt('Taking pieces off') + '</h3><p>' + txt('Open <b>Remove pieces</b> and uncheck what you do not want: check it again to put it back. You can also use <b>Remove a piece</b> and click it on the outfit, or rub it with the <b>Eraser</b>. The skin of your body comes back below.') + '</p>')
    lines.append('<h3>' + txt('Animation') + '</h3><p>' + ' '.join(txt(t) for t in ('Choose an animation below the 3D views: the outfit walks, sits or dances beside the original. The slider stops it at any moment.', 'If something comes through, click on it: the part is selected. Then choose a tool.', 'Animations of the game, read on your computer. The game also makes long fabric, hair and chest sway: this is not shown.')) + '</p>')
    for group, keys in GROUPS.items():
        lines.append('<h3>' + txt(group) + '</h3>')
        for key in keys:
            lines.append('<p><b>' + L(key) + '</b> · ' + txt(TOOLS[key][1]) + '</p>')
    return ''.join(lines) + ''.join([
        '<h2>' + txt('Which garments change in game') + '</h2>',
        '<p>' + txt('Many garments of the game share one model: the colours change, not the shape. The pack changes all of them. Gearweave tells you how many before the conversion.') + '</p>',
        '<p>' + txt('Highlander men get a top of their own, in the shape of their body. Lalafell keep the clothes of the game.') + '</p>',
        '<h2>' + txt('After trying it in game') + '</h2>',
        '<p>' + txt('Did you see a problem in game? Go back to the home page and click <b>I saw a problem in game</b> next to your outfit. Everything resumes where you left off. The new pack gets another name: the old one is never replaced.') + '</p>',
        '<p>' + txt('In Penumbra, choose the same chest and legs as your body. A dress or a long coat depends on both: a single menu then lists the pairs.') + '</p>',
        '<p>' + txt('Gearweave starts from the body of the game itself. The textures and the dyes stay those of the game: the pack only holds the shapes.') + '</p>',
        '<h2>' + txt('Good to know') + '</h2>',
        '<p>' + txt('You can always <b>Undo</b>. Your corrections apply to every size you chose. Gearweave never changes the files of the game.') + '</p>',
    ])


def about():
    return ''.join('<p>' + txt(line) + '</p>' for line in ABOUT)


ABOUT = (
    'A 3D studio for fitting, adjusting and exporting outfits.',
    'Compare the original and the fitted garment, adjust individual pieces and save your work as a project.',
    'The program runs on your computer. Check the result in motion before using the exported outfit.',
    'Open source · MIT license',
)
