"""What is particular to this program in the tools: the measures of its bodies (m) and the tools that only it has."""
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


def title(op): return txt('Put back') if op.get('back') else ''       # another name for an edit in the history
