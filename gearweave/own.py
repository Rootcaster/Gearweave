"""What is particular to this program: the measures of its bodies (m), the tools that only it has, its colours and its sentences."""
from .language import txt
AREAS = [('Chest', 1.22), ('Waist', 1.10), ('Hips', .95), ('Knees', .52), ('Hem', .09)]       # height of each region
LEAN = -100, 100, 10, 'mm', .5; HEM = -100, 100, 10, 'mm', .5; TRAIN = -150, 150, 25, 'mm', .5       # range, first value, unit and step of these tools
LEG = .086, 0, .01; SHOULDER = .128, 1.345, -.014; ARM = .342, -.342, 0       # left side: middle of the thigh, shoulder, direction of the arm
ARMPITS = 1.26; WAIST = 1.04; WAIST_BLEND = .10       # heights: no straight fall above the first; a garment is lengthened below the second, gradually over the third
SCALE = 1.       # size of a part compared with the original, when nothing can be measured
TRIMS = .0006, .0014, .005       # belts and straps: smallest and largest gap above the fabric, largest move
ZOOM = .05, 9.       # height of the picture, closest and farthest
# tools that only this program has, their group, and those that rub the fabric
TOOLS = {
    'remove': ('Remove a piece', 'Take off a pouch, a collar, a cape… The skin of your body appears below.'),
    'erase': ('Eraser', 'Rub what you want to take off: a sleeve, the bottom of a coat.'),
}
GROUPS = {'Remove': ('remove','erase')}; BRUSHES = 'erase',
SHAPE_KEYS = True       # keep the spare vertices with which the game flattens a garment below another
VIEW = .80, 1.85, 1.       # 3D views: height of the centre, height of the picture, size of the original body compared with the new one
BRUSH = 3.       # Smooth Brush, first size in cm
PALETTE = ('#131d0c', '#222d19', '#527c33', '#a4c783')       # window, fields, selection, outline of the boxes
BONES = 'c0201', 'c0201'       # races whose skeletons carry the original and the new outfit, in the animations
SAY = dict(       # sentences of the window that are not the same in every program
    setup='This program fits the clothes of the game to the body you installed. Before you start, it has to read this body on your computer. None of your files leave your computer.',
    mods_folder='<b>Your Penumbra mod folder</b> (it must contain at least one of the supported bodies)',
    read_bodies='Read the bodies',
    home='‹  Clothes',
    delete_pack='Delete the converted pack…',
    delete_hint='Only the pack created by Gearweave. The game is never touched.',
    removed='The packs already created stay on your computer. To correct this outfit again, you will have to convert it again.',
    trash='They go to the trash. The outfit in this list and what is already installed in Penumbra are not touched.',
    textures='The real colours of the game. The skin stays plain, and dyes are not shown.',
    start='Uncheck a piece on the left to take it off. For the other tools, choose a part.',
    created='<b>{pack}</b> is ready.<br><br>1. Import it into Penumbra.<br>2. Choose the same chest size as your body.<br>3. Try the outfit while moving.<br><br>If you see a problem, go back to the home page and click “I saw a problem in game”.',
    version='Version {number} · Alpha {alpha}',
    bodies='Bodies',
    bodies_intro='Gearweave needs at least one of these bodies. To add one, download it from its page, then install it in Penumbra or add its file here.',
    bodies_hint='The bodies Gearweave knows, with a dot: ready or to download.',
)


def title(op): return txt('Put back') if op.get('back') else ''       # another name for an edit in the history
