"""Export everything the exploration build needs: player sheet, depth maps,
collision mask, interactables, shade table."""
import sys, os, json
sys.path.insert(0, os.path.dirname(__file__))
import numpy as np
from PIL import Image
from pixelart.terrain_tiles import TerrainTiles
from pixelart.objects import build_library, build_library_extended
from pixelart.scene_clearing import build
from pixelart.palette import PAL
from pixelart.canvas import Canvas
from pixelart import pl_hero as player           # v6: the PixelLab protagonist (pl_hero.py); v5 survivor.py (parts-built), v4 field_camper, v3 camper.py

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
out = os.path.join(ROOT, 'assets/play'); os.makedirs(out, exist_ok=True)
sheet, pmeta = player.export(out)
tiles = TerrainTiles(); lib = build_library_extended(build_library())
sc = build(lib)
W, H = sc.W, sc.H

# ---- depth map: base y of the frontmost y-sorted sprite per pixel (0 = ground, 65535 = foreground)
def depth_map(season):
    sc.season = season
    d = np.zeros((H, W), dtype=np.uint16)
    ysort = [p for p in sc.placements if p.layer == 'ysort']
    for p in sorted(ysort, key=lambda p: (p.y, p.x)):
        s = sc.resolve(p.sprite)
        if s is None: continue
        ox = (s.w - 1 - s.ox) if p.flip else s.ox
        x0, y0 = p.x - ox, p.y - s.oy
        a = s.c.a[:, ::-1] if p.flip else s.c.a
        for yy in range(max(0, y0), min(H, y0 + s.h)):
            row = a[yy - y0]
            xs = np.nonzero(row)[0] + x0
            xs = xs[(xs >= 0) & (xs < W)]
            d[yy, xs] = p.y
    for p in [p for p in sc.placements if p.layer == 'fg']:
        s = sc.resolve(p.sprite)
        if s is None: continue
        ox = (s.w - 1 - s.ox) if p.flip else s.ox
        x0, y0 = p.x - ox, p.y - s.oy
        a = s.c.a[:, ::-1] if p.flip else s.c.a
        for yy in range(max(0, y0), min(H, y0 + s.h)):
            xs = np.nonzero(a[yy - y0])[0] + x0; xs = xs[(xs >= 0) & (xs < W)]
            d[yy, xs] = 65535
    rgb = np.dstack([(d & 255).astype(np.uint8), (d >> 8).astype(np.uint8), np.zeros((H, W), np.uint8)])
    Image.fromarray(rgb, 'RGB').save(os.path.join(out, f'depth_{season}.png'))
depth_map('spring'); depth_map('winter')
# festivals: each gets its own depth map so its decorations sort against the player like anything else
from build_atmosphere_events import FESTIVALS
from pixelart.render import Placement
for name, ev in FESTIVALS.items():
    base = list(sc.extra_placements); sc.extra_placements = [Placement(lib[p['sprite']], p['x'], p['y'], layer=p.get('layer', 'ysort')) for p in ev['props'] if p['sprite'] in lib]
    allp = sc.placements; sc.placements = allp + sc.extra_placements; depth_map(ev['season']) if False else None
    import numpy as _np
    sc.season = ev['season']; d = _np.zeros((H, W), dtype=_np.uint16)
    for p in sorted([p for p in sc.placements if p.layer == 'ysort'], key=lambda p: (p.y, p.x)):
        s_ = sc.resolve(p.sprite)
        if s_ is None: continue
        ox = (s_.w - 1 - s_.ox) if p.flip else s_.ox; x0, y0 = p.x - ox, p.y - s_.oy; a = s_.c.a[:, ::-1] if p.flip else s_.c.a
        for yy in range(max(0, y0), min(H, y0 + s_.h)):
            xs = _np.nonzero(a[yy - y0])[0] + x0; xs = xs[(xs >= 0) & (xs < W)]; d[yy, xs] = p.y
    for p in [p for p in sc.placements if p.layer == 'fg']:
        s_ = sc.resolve(p.sprite)
        if s_ is None: continue
        ox = (s_.w - 1 - s_.ox) if p.flip else s_.ox; x0, y0 = p.x - ox, p.y - s_.oy; a = s_.c.a[:, ::-1] if p.flip else s_.c.a
        for yy in range(max(0, y0), min(H, y0 + s_.h)):
            xs = _np.nonzero(a[yy - y0])[0] + x0; xs = xs[(xs >= 0) & (xs < W)]; d[yy, xs] = 65535
    Image.fromarray(_np.dstack([(d & 255).astype(_np.uint8), (d >> 8).astype(_np.uint8), _np.zeros((H, W), _np.uint8)]), 'RGB').save(os.path.join(out, f'depth_{name}.png'))
    sc.placements = allp; sc.extra_placements = base; sc.season = 'spring'

# ---- collision mask: 1 = blocked
col = np.zeros((H, W), dtype=np.uint8)
c = sc.render_indexed(tiles, night=False, season='spring')
water = np.isin(c.a, PAL.ramp('water') + PAL.ramp('water~'))
# erode water by 2 px so the player can stand on the bank
for _ in range(2):
    p = np.pad(water, 1); water = water & p[:-2, 1:-1] & p[2:, 1:-1] & p[1:-1, :-2] & p[1:-1, 2:]
col[water] = 1
objmeta = json.load(open(os.path.join(ROOT, 'assets/objects/objects.json')))
def ellipse(cx, cy, rx, ry, val=1):
    m = Canvas(W, H); m.ellipse(cx, cy, rx, ry, 1); col[m.a == 1] = val
def rect(x0, y0, x1, y1, val=1):
    col[max(0, y0):min(H, y1), max(0, x0):min(W, x1)] = val
for p in sc.placements:
    s = p.sprite; nm = s.name; meta = objmeta.get(nm, {})
    if not meta.get('solid') or p.layer == 'fg': continue
    tags = s.tags
    if nm == 'dock':
        rect(p.x - 2, p.y - 20, p.x + 64, p.y - 3, 0)           # the pier deck is walkable, over water
        continue
    if 'tree' in tags:
        ellipse(p.x, p.y - 1, max(5, s.w // 9), 3)
    elif nm == 'tent':
        rect(p.x - 36, p.y - 26, p.x + 36, p.y - 3)            # the canvas body; the guy lines are not walls
    elif nm == 'ruin_back':
        rect(p.x - 46, p.y - 12, p.x + 47, p.y + 1); rect(p.x - 13, p.y - 12, p.x + 6, p.y + 1, 0)   # doorway stays open
    elif nm == 'ruin_side':
        rect(p.x - 5, p.y - 48, p.x + 6, p.y + 1)
    elif s.shadow:
        rx, ry, dx, dy = s.shadow; ellipse(p.x + dx * 0.3, p.y - 1, max(3, rx * 0.85), max(2, ry))
for p in sc.placements:
    if p.sprite.name == 'ruin_wall': rect(p.x - 44, p.y - 10, p.x + 44, p.y + 1)
    if p.sprite.name == 'bridge': rect(p.x - 59, p.y - 22, p.x + 59, p.y - 5, 0)   # the deck crosses the river; rails stay solid at the ends of nothing
# world border: outside the playable rect is blocked
px0, py0, pw, ph = sc.playable
col[:py0, :] = 1; col[py0 + ph:, :] = 1; col[:, :px0] = 1; col[:, px0 + pw:] = 1
Image.fromarray(col * 255, 'L').save(os.path.join(out, 'collision.png'))

# ---- interactables: driven by data, not by the player script
inter = [
    {'id': 'tent', 'label': 'Rest until morning', 'x': 262, 'y': 252, 'r': 30, 'sleep': True, 'text': 'A worn canvas tent. The flap is rolled back; your bedroll is inside.'},
    {'id': 'lantern', 'label': 'Inspect lantern', 'x': 240, 'y': 262, 'r': 18, 'activity': 'inspect', 'text': 'An oil lantern on a crooked post. It will burn through the night.'},
    {'id': 'campfire', 'label': 'Tend the fire', 'x': 318, 'y': 272, 'r': 22, 'activity': 'tend_fire', 'text': 'You feed the fire a few sticks. The embers brighten.'},
    {'id': 'dock', 'label': 'Fish from the platform', 'x': 562, 'y': 278, 'r': 30, 'activity': 'fish_attempt', 'text': 'You cast from the weathered platform. Something stirs under the lily pads.'},
    {'id': 'ruin', 'label': 'Examine the ruins', 'x': 612, 'y': 108, 'r': 34, 'activity': 'inspect', 'text': 'Two walls and a lintel, taken back by moss. Someone hung a lantern here recently.'},
    {'id': 'log', 'label': 'Gather branches', 'x': 470, 'y': 360, 'r': 22, 'activity': 'gather_branches', 'text': 'You pull dry branches from beside the hollow log.'},
    {'id': 'rowan', 'label': 'Gather branches', 'x': 418, 'y': 188, 'r': 18, 'activity': 'gather_branches', 'text': 'You snap a few fallen rowan twigs. The berries can wait.'},
    {'id': 'outcrop', 'label': 'Gather stones', 'x': 326, 'y': 230, 'r': 26, 'activity': 'gather_stones', 'text': 'Loose stones around the mossy boulders. Good for a fire ring.'},
    # Prompt 20: the ways out of the valley, and the hidden glade's old tree
    {'id': 'to_highland', 'label': 'Climb the trail to the highlands', 'x': 104, 'y': 90, 'r': 20, 'travel': ['highland', 190, 428], 'text': 'The trail climbs out of the trees into the wind.'},
    {'id': 'to_cave', 'label': 'Go down into the cave', 'x': 150, 'y': 140, 'r': 20, 'travel': ['cave', 384, 420], 'text': 'Cold air, and the drip of water somewhere below.'},
    {'id': 'ancient_oak', 'label': 'Sit under the old oak', 'x': 66, 'y': 414, 'r': 26, 'activity': 'inspect', 'text': 'The hollow is big enough to sit in. Someone carved a spiral inside, long ago.'},
    {'id': 'stilt_hut', 'label': 'Look at the stilt hut', 'x': 716, 'y': 448, 'r': 26, 'activity': 'inspect', 'text': 'Empty. A cup on the table, a net on the wall, the ladder rotted through.'},
    {'id': 'oak', 'label': 'Cut the big oak', 'x': 216, 'y': 212, 'r': 22, 'activity': 'cut_tree', 'text': 'You work at the old oak for a while. It is far from done.'},
]
json.dump({'width': W, 'height': H, 'playable': sc.playable, 'spawn': [300, 318], 'interactables': inter,
           'depth': {'spring': 'depth_spring.png', 'summer': 'depth_spring.png', 'autumn': 'depth_spring.png', 'winter': 'depth_winter.png'},
           'collision': 'collision.png', 'player': 'player.json', 'shade': PAL.shade}, open(os.path.join(out, 'play.json'), 'w'))
print('play exported:', sorted(os.listdir(out)), 'blocked %:', round(col.mean() * 100, 1))
