"""Regions beyond the valley: the Rocky Highlands and the Underground (Prompt 20).

Every region is a 768x480 map like the valley, so the runtime swaps a region's layers in place of the valley's
(preview/world.js). A region's ground is not drawn from Wang tiles: it is composed at pixel resolution from smooth
fields (blobs plus a gentle wobble) and filled with PixelLab ground textures (the full tiles of the ts_heath3,
ts_heather3, ts_cave3 and ts_marsh3 sets, on the game palette), so every edge is organic.

Each builder returns a Scene with extra attributes the exporter (tools/build_regions.py) reads:
    region        id
    walls         bool mask of impassable ground (cave rock, cliff faces)
    interactables list of dicts (travel exits, inspect / gather spots)
    spawn         [x, y] where you arrive from the valley
    dark          True underground: the runtime keeps the night table and no weather
"""
from __future__ import annotations
import os, json, math, random
import numpy as np
from PIL import Image
from .canvas import Canvas
from .palette import PAL
from .render import Scene, Light
from .pl_pilot import to_palette, despeckle

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SRC = os.path.join(ROOT, 'assets/pixellab/src')
W, H = 768, 480
T = 16


# ---------------------------------------------------------------- ground textures
_FILL = {}
def fill(ts, which):
    """The full upper ('u') or lower ('l') tile of a PixelLab tileset on the palette, quietened, tiled over the map."""
    key = (ts, which)
    if key in _FILL: return _FILL[key]
    db = json.load(open(os.path.join(ROOT, 'assets/pixellab/pilot.json')))
    fams = db[ts]['palette_families']
    sheet = np.array(Image.open(os.path.join(SRC, ts, 'sheet.png')).convert('RGBA'))
    meta = json.load(open(os.path.join(SRC, ts, 'metadata.json')))
    want = 'upper' if which == 'u' else 'lower'
    for t in meta['tileset_data']['tiles']:
        if all(t['corners'][q] == want for q in ('NW', 'NE', 'SW', 'SE')):
            bb = t['bounding_box']; c, _ = to_palette(sheet[bb['y']:bb['y'] + bb['height'], bb['x']:bb['x'] + bb['width']], fams)
            c = despeckle(c, 2)
            a = c.a.copy()                                                        # two lone marks in three go back to the base tone
            pa = np.pad(a, 1, mode='wrap'); h, w = a.shape
            nb = np.stack([pa[1 + dy:1 + dy + h, 1 + dx:1 + dx + w] for dy in (-1, 0, 1) for dx in (-1, 0, 1) if (dy, dx) != (0, 0)])
            same = (nb == a[None]).sum(0)
            for y, x in zip(*np.nonzero(same <= 1)):
                if (x * 7 + y * 13) % 3: v, n = np.unique(nb[:, y, x], return_counts=True); a[y, x] = v[n.argmax()]
            big = np.tile(a, (H // h + 1, W // w + 1))[:H, :W].copy()
            v, n = np.unique(big, return_counts=True); base = v[n.argmax()]
            keep = wobble(sum(map(ord, ts + which)) % 97 + 5, 22.0) > 0.12               # marks only in loose drifts: a repeating grid of them reads as wallpaper
            big[(big != base) & ~keep] = base
            _FILL[key] = big
            return _FILL[key]
    raise KeyError(key)


def base_tone(ts, which):
    v, n = np.unique(fill(ts, which), return_counts=True); return int(v[n.argmax()])


# ---------------------------------------------------------------- fields
_WOB = {}
def wobble(seed, scale=10.0):
    if (seed, scale) in _WOB: return _WOB[(seed, scale)]
    from .noise import value_noise
    yy, xx = np.mgrid[0:H:2, 0:W:2]
    w = np.vectorize(lambda x, y: value_noise(x, y, scale, seed))(xx, yy)
    _WOB[(seed, scale)] = np.repeat(np.repeat(w, 2, 0), 2, 1)[:H, :W] - 0.5
    return _WOB[(seed, scale)]


def blobs(items, seed=1, amp=0.35, scale=10.0):
    """items: (x, y, rx, ry) ellipses in px. Returns a mask: inside where the summed falloff, wobbled, passes 1."""
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    f = np.zeros((H, W), np.float32)
    for it in items:
        x, y, rx = it[:3]; ry = it[3] if len(it) > 3 else rx
        d2 = ((xx - x) / rx) ** 2 + ((yy - y) / ry) ** 2
        f += np.exp(-d2 * 1.4) * 2.0
    return (f + wobble(seed, scale) * amp * 2) > 1.0


def trail(points, width, seed=3):
    """A winding trail through the points: capsules between them, edges wobbled."""
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    d = np.full((H, W), 1e9, np.float32)
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        vx, vy = x1 - x0, y1 - y0; L2 = vx * vx + vy * vy
        t = np.clip(((xx - x0) * vx + (yy - y0) * vy) / L2, 0, 1)
        d = np.minimum(d, np.hypot(xx - (x0 + t * vx), yy - (y0 + t * vy)))
    return d + wobble(seed, 7.0) * width * 0.6 < width


def grow(m, n):
    from PIL import ImageFilter
    im = Image.fromarray(m.astype(np.uint8) * 255)
    for _ in range(n): im = im.filter(ImageFilter.MaxFilter(3))
    return np.array(im) > 0


def water_into(a, mask, deep_mask=None):
    """The valley's water look: deep heart, shallow band at every bank, a dark wet line on the land side."""
    WR, G = PAL.ramp('water'), PAL.ramp('grass')
    a[mask] = WR[2]
    if deep_mask is not None: a[deep_mask & mask] = WR[1]
    a[mask & grow(~mask, 3)] = WR[3]
    a[~mask & grow(mask, 1)] = PAL.ramp('mud')[0]


def snow_over(a, rng_seed, cover=0.8, keep=None):
    """Winter: snow lies over most open ground in soft drifts; under pines and on dark rock it stays thin."""
    S = PAL.ramp('snow')
    m = (wobble(rng_seed, 40.0) + wobble(rng_seed + 1, 13.0) * 0.4) < (cover - 0.5)
    if keep is not None: m &= ~keep
    a[m] = S[-2]
    a[m & ~grow(~m, 2)] = S[-1]


def cliff(x0, x1, y, height=14, seed=61):
    """A rock face across x0..x1 whose top edge wanders around y: returns (lip, face, foot) masks. The face is the
    elevation step between two tiers; the lip is the grass edge above it, the foot the shadow on the ground below."""
    yy, xx = np.mgrid[0:H, 0:W]
    edge = y + wobble(seed, 30.0)[0:1, :] * 34 + wobble(seed + 1, 9.0)[1:2, :] * 6          # one wandering line per column
    inside = (xx >= x0) & (xx <= x1)
    face = inside & (yy >= edge) & (yy < edge + height)
    lip = inside & (yy >= edge - 2) & (yy < edge)
    foot = inside & (yy >= edge + height) & (yy < edge + height + 2)
    shade = inside & (yy >= edge + height + 2) & (yy < edge + height + 9 + (wobble(seed + 2, 6.0) * 6).astype(int))
    return lip, face, foot, edge, shade


def paint_cliff(a, lip, face, foot, edge, shade=None):
    S, M = PAL.ramp('stone'), PAL.ramp('moss')
    yy, xx = np.mgrid[0:H, 0:W]
    k = (yy - edge)
    a[face] = S[2]
    a[face & (k < 3)] = S[3]                                                           # the lit top of the face
    a[face & (k > 9)] = S[1]
    a[face & (k > 18)] = S[0]
    crack = ((xx * 7 + (yy // 5) * 3) % 23 == 0) | ((xx + 11) % 37 == 0)                 # a few vertical joints, not noise
    a[face & crack & (k > 2)] = S[0]
    a[lip] = M[1]
    a[foot] = S[0]
    if shade is not None:                                                             # the ground just below lies in the cliff's shadow: one step darker
        for f in ('reed', 'worn', 'grass', 'stone', 'pebble', 'flower_p', 'earth'):
            R = PAL.ramp(f)
            for i in range(1, len(R)): a[shade & (a == R[i])] = R[i - 1]


def put_all(sc, lib, items):
    for it in items:
        nm, x, y = it[:3]; fl = it[3] if len(it) > 3 else False
        if nm in lib: sc.add(lib[nm], x, y, flip=fl)


# ---------------------------------------------------------------- THE ROCKY HIGHLANDS
def build_highland(lib) -> Scene:
    """Above the stony rise: wind and stone. Wiry heath grass, bare rock shelves, carpets of heather and scree under a
    cliff that splits the map into a lower and an upper tier. Sparse wind-bent pines; a tarn; a cairn on the summit
    and a forgotten ring of standing stones on the high plateau."""
    sc = Scene(48, 30); sc.lib = lib; sc.region = 'highland'; sc.dark = False
    sc.terrain_style = 'pixellab'; sc.playable = (32, 48, 704, 400)
    # the path: up from the valley (south-west), through the gap in the cliff, on to the summit; a branch to the ring
    path = trail([(170, 470), (200, 420), (250, 372), (330, 336), (412, 306), (430, 270), (470, 236), (530, 196), (566, 150), (588, 128)], 7, 3)
    path |= trail([(470, 236), (400, 214), (320, 196), (250, 178)], 6, 5)
    stone = blobs([(110, 340, 52, 36), (676, 232, 60, 40), (700, 118, 44, 30), (96, 118, 50, 34), (384, 92, 40, 26), (560, 420, 40, 24)], 11)
    heather = blobs([(170, 250, 60, 30), (300, 392, 56, 30), (520, 430, 44, 22), (330, 140, 44, 22), (660, 170, 34, 20), (60, 220, 34, 26), (440, 360, 30, 18)], 13)
    tarn = blobs([(604, 344, 62, 34), (650, 362, 34, 22)], 17, amp=0.25)
    deep = blobs([(612, 346, 34, 16)], 19, amp=0.2)
    CLIFF_Y = 280
    # the elevation steps: a long face across the map with one gap where the path climbs, and a higher crag
    c1 = cliff(36, 404, CLIFF_Y, 24, 61); c2 = cliff(452, 740, CLIFF_Y - 6, 24, 63); c3 = cliff(52, 300, 126, 18, 65)
    faces = [c for c in (c1, c2, c3)]
    scree = blobs([(x, CLIFF_Y + 24, 36, 10) for x in (90, 210, 300, 520, 640)], 23) & ~path
    def ground(scene):
        season = scene.season
        a = fill('ts_heath3', 'u').copy()
        a[heather] = fill('ts_heather3', 'l')[heather]
        a[scree] = fill('ts_heather3', 'u')[scree]
        a[stone] = fill('ts_heath3', 'l')[stone]
        d = fill('ts_grass_dirt3', 'l') if os.path.exists(os.path.join(SRC, 'ts_grass_dirt3')) else None
        a[path] = PAL.ramp('earth')[2] if d is None else d[path]
        a[~path & grow(path, 1) & ~stone] = PAL.ramp('earth')[1]                    # a worn lip along the path
        water_into(a, tarn, deep)
        if season == 'winter': snow_over(a, 31, 0.85, keep=tarn | stone)
        for (lip, face, foot, edge, sh) in faces: paint_cliff(a, lip, face & ~path, foot & ~path, edge, sh & ~face)
        c = Canvas(W, H); c.a = a.astype(np.uint8); return c
    sc.ground_fn = ground
    # the cliff: a rock face across the map with one gap where the path climbs; a short higher crag in the north-west
    # where the faces end, the rock breaks into boulders; one jutting buttress on each long face
    for (nm, x, y, fl) in (('cliff_1', 392, CLIFF_Y + 18, False), ('cliff_0', 470, CLIFF_Y + 12, True), ('rock_l0', 46, CLIFF_Y + 16, False),
                           ('rock_m1', 734, CLIFF_Y + 10, True), ('cliff_0', 190, CLIFF_Y + 18, False), ('cliff_1', 610, CLIFF_Y + 12, True),
                           ('rock_m0', 300, 142, False), ('rock_s2', 60, 140, True)):
        sc.add(lib[nm], x, y, flip=fl)
    put_all(sc, lib, [
        # THE SUMMIT: the cairn where the path ends, a lone wind pine on the crag beside it, heather in the cracks
        ('cairn', 590, 122), ('wind_pine_0', 636, 104, True), ('heather_0', 612, 134), ('rock_s1', 566, 128), ('juniper_0', 552, 108),
        # THE STANDING STONES on the high plateau: nobody remembers who raised them
        ('menhir_ring', 236, 172), ('heather_1', 196, 188), ('tuft_2', 280, 186), ('patch_blue', 210, 152),
        # pines come in small wind-shaped groups, never in rows
        ('wind_pine_1', 92, 232), ('wind_pine_0', 128, 214, True), ('wind_pine_1', 676, 424, True), ('wind_pine_0', 712, 398),
        ('wind_pine_1', 470, 86), ('wind_pine_0', 66, 410, True), ('pine_0', 40, 120), ('pine_1', 734, 210, True),
        # rocks where the ground breaks open
        ('rock_xl', 104, 336), ('rock_l1', 140, 352, True), ('rock_m0', 74, 352), ('rock_l0', 676, 238), ('rock_m1', 704, 248, True),
        ('rock_s2', 650, 222), ('rock_l1', 700, 124), ('rock_s0', 392, 96), ('rock_m0', 560, 426), ('rock_s1', 584, 432),
        # low shrubs in clusters: juniper on the stone, gorse at the path's edge
        ('juniper_0', 160, 328), ('juniper_1', 728, 236), ('gorse_0', 272, 356), ('gorse_1', 290, 350, True), ('gorse_0', 480, 262),
        ('juniper_1', 424, 102), ('gorse_1', 350, 214), ('juniper_0', 506, 400, True),
        # heather tufts at the edges of the heather carpets; a few tough flowers
        ('heather_0', 140, 262), ('heather_1', 210, 240), ('heather_0', 330, 404), ('heather_1', 274, 384, True), ('heather_0', 540, 440),
        ('heather_1', 352, 150), ('patch_butter', 380, 372), ('patch_blue', 452, 410), ('tuft_1', 236, 410), ('tuft_0', 520, 330),
        # the tarn: reeds on the sheltered side, stones in the shallows
        ('reeds_0', 560, 330), ('reeds_1', 566, 360, True), ('rocks_shallow_2', 640, 350), ('iris_1', 660, 330),
    ])
    sc.walls = (c1[1] | c2[1] | c3[1]) & ~path
    sc.interactables = [
        {'id': 'to_valley', 'label': 'Walk down to the valley', 'x': 176, 'y': 452, 'r': 26, 'travel': ['valley', 104, 100], 'text': 'The trail drops back toward the trees.'},
        {'id': 'cairn', 'label': 'Read the cairn', 'x': 590, 'y': 130, 'r': 24, 'activity': 'inspect', 'text': 'Every stone was carried up here by someone. The top one is newer than the rest.'},
        {'id': 'menhirs', 'label': 'Walk among the stones', 'x': 236, 'y': 182, 'r': 34, 'activity': 'inspect', 'text': 'Five stones, one fallen. Their shadows meet at the centre at noon.'},
        {'id': 'hl_stones', 'label': 'Gather stones', 'x': 110, 'y': 348, 'r': 30, 'activity': 'gather_stones', 'text': 'Frost has split the rock into good flat pieces.'},
        {'id': 'hl_stones2', 'label': 'Gather stones', 'x': 676, 'y': 244, 'r': 30, 'activity': 'gather_stones', 'text': 'Loose stones at the foot of the shelf.'},
        {'id': 'tarn', 'label': 'Look into the tarn', 'x': 580, 'y': 352, 'r': 30, 'activity': 'inspect', 'text': 'Cold, clear water. You can see the bottom, and then you cannot.'},
    ]
    sc.spawn = [190, 428]
    # the stones keep a faint glow after dark
    for (x, y) in ((214, 160), (240, 154), (262, 166), (226, 184)): sc.lights.append(Light(x, y, 12, color=(0.62, 0.86, 0.95), intensity=0.45))
    return sc


# ---------------------------------------------------------------- THE UNDERGROUND
def build_cave(lib) -> Scene:
    """Under the stony rise: chambers joined by tunnels in dark rock. Each chamber is its own small world: a crystal
    grotto, a hollow of glowing mushrooms, a still black pool, a forgotten shrine, and a pocket of rare crystals behind
    a squeeze only the curious find. No sun, no weather: what light there is comes from the place itself."""
    sc = Scene(48, 30); sc.lib = lib; sc.region = 'cave'; sc.dark = True
    sc.terrain_style = 'pixellab'; sc.playable = (24, 40, 720, 416)
    rooms = [(384, 396, 86, 46), (174, 236, 84, 60), (604, 300, 80, 56), (404, 168, 96, 58), (624, 110, 64, 44), (106, 98, 40, 30)]
    floor = blobs([r for r in rooms], 41, amp=0.3)
    floor |= trail([(384, 380), (380, 320), (396, 240), (404, 190)], 18, 43)
    floor |= trail([(384, 300), (330, 296), (250, 262), (200, 240)], 17, 45)
    floor |= trail([(384, 300), (440, 300), (520, 304), (590, 300)], 17, 47)
    floor |= trail([(430, 170), (470, 160), (560, 124), (610, 112)], 16, 49)
    floor |= trail([(160, 214), (150, 196), (128, 150), (110, 108)], 9, 51)                      # the squeeze to the hidden pocket
    floor &= ~blobs([(0, 0, 1, 1)], 1)
    yy, _ = np.mgrid[0:H, 0:W]
    floor &= (yy > 50) & (yy < 470)
    wall = ~floor
    face = np.zeros_like(wall)                                                        # the visible south face of each wall
    for k in range(1, 9): face |= floor & np.roll(wall, k, 0)
    pool = blobs([(404, 150, 54, 24)], 53, amp=0.2) & floor & ~face
    deep = blobs([(404, 148, 30, 12)], 55, amp=0.2)
    moss = blobs([(560, 330, 40, 20), (640, 280, 30, 16), (200, 270, 30, 16)], 57) & floor & ~face
    def ground(scene):
        a = fill('ts_cave3', 'u').copy()
        a[wall] = fill('ts_cave3', 'l')[wall]
        S = PAL.ramp('stone')
        # the wall face: lit edge at the top, falling into shadow at the floor
        for k in range(1, 9):
            band = floor & np.roll(wall, k, 0) & ~np.roll(wall, k - 1, 0) if k > 1 else floor & np.roll(wall, 1, 0)
            a[band] = S[3] if k == 1 else S[2] if k < 4 else S[1] if k < 7 else S[0]
        a[wall & grow(floor & ~face, 1)] = S[0]                                     # a dark rim where rock meets floor at the sides
        a[moss] = PAL.ramp('forest')[0]; a[moss & ~grow(~moss, 2)] = PAL.ramp('moss')[0]
        water_into(a, pool, deep)
        a[~pool & grow(pool, 1)] = S[0]
        c = Canvas(W, H); c.a = a.astype(np.uint8); return c
    sc.ground_fn = ground
    put_all(sc, lib, [
        # the way in: worn steps up to the daylight
        ('cave_exit', 384, 452), ('stalagmite_0', 318, 400), ('rock_s0', 448, 408), ('rubble_1', 340, 370),
        # THE CRYSTAL GROTTO (west)
        ('crystals_0', 150, 218), ('crystals_1', 190, 206, True), ('crystals_2', 216, 252), ('crystals_0', 126, 262, True), ('stalagmite_1', 238, 214),
        ('cave_pillar_0', 104, 238), ('rock_m0', 170, 280),
        # THE MUSHROOM HOLLOW (east): pale caps that light themselves
        ('cave_shrooms_0', 584, 284), ('cave_shrooms_1', 626, 312, True), ('cave_shrooms_0', 652, 280), ('glowshroom_0', 560, 320), ('glowshroom_1', 606, 336),
        ('glowshroom_0', 668, 318), ('stalagmite_0', 548, 268), ('cave_pillar_1', 676, 300),
        # THE BLACK POOL (north): still water under a low roof
        ('stalagmite_1', 334, 166), ('stalagmite_0', 470, 178, True), ('rock_m1', 356, 196), ('crystals_1', 456, 140),
        # THE SHRINE (north-east): someone carved this, long ago, and set a crystal in it
        ('shrine', 624, 104), ('rubble_0', 590, 120), ('rubble_1', 660, 122, True), ('cave_shrooms_1', 676, 108),
        # THE HIDDEN POCKET (north-west, behind the squeeze): the rare crystals
        ('crystals_2', 98, 92), ('crystals_0', 118, 104, True), ('crystals_1', 86, 112),
        # the tunnels: stalagmites and fallen rock at the bends
        ('stalagmite_1', 280, 290), ('rock_s2', 508, 318), ('stalagmite_0', 520, 112), ('rock_s1', 410, 262),
    ])
    sc.walls = wall | face
    sc.interactables = [
        {'id': 'to_valley_cave', 'label': 'Climb back to daylight', 'x': 384, 'y': 440, 'r': 24, 'travel': ['valley', 150, 150], 'text': 'Daylight, and the smell of grass.'},
        {'id': 'crystals', 'label': 'Look at the crystals', 'x': 176, 'y': 236, 'r': 34, 'activity': 'inspect', 'text': 'They hum, very faintly, when you hold your breath.'},
        {'id': 'pool', 'label': 'Kneel by the pool', 'x': 404, 'y': 186, 'r': 30, 'activity': 'inspect', 'text': 'Your lantern finds no bottom. Something small and pale turns away.'},
        {'id': 'shrine', 'label': 'Examine the shrine', 'x': 624, 'y': 118, 'r': 28, 'activity': 'inspect', 'text': 'The same spiral as the stone in the lake. The crystal is warm.'},
        {'id': 'pocket', 'label': 'Look closer', 'x': 104, 'y': 104, 'r': 22, 'activity': 'inspect', 'text': 'A pocket of violet crystal no lantern has touched before yours.'},
        {'id': 'cave_stones', 'label': 'Gather stones', 'x': 340, 'y': 380, 'r': 26, 'activity': 'gather_stones', 'text': 'Fallen rock, sharp-edged. Good stone.'},
    ]
    sc.spawn = [384, 420]
    for (x, y) in ((150, 212), (210, 248), (98, 96)): sc.lights.append(Light(x, y, 44, color=(0.62, 0.78, 1.0), intensity=0.75))
    for (x, y) in ((594, 290), (640, 304)): sc.lights.append(Light(x, y, 42, color=(0.52, 1.0, 0.9), intensity=0.7))
    sc.lights.append(Light(624, 92, 40, color=(0.7, 0.9, 1.0), intensity=0.8))
    sc.lights.append(Light(384, 444, 56, color=(1.0, 0.95, 0.8), intensity=0.6))       # daylight down the steps
    return sc


REGIONS = {'highland': build_highland, 'cave': build_cave}
