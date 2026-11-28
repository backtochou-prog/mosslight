"""Export the regions beyond the valley (tools/pixelart/regions.py) for the browser build.

Each region gets its own folder, assets/regions/<id>/, holding the same kinds of layers the valley has (indexed
scene per season, live shadow stencils, night layer, depth maps, collision) plus region.json. preview/world.js
swaps them in when you travel. Every region is 768x480, like the valley, so nothing else in the runtime changes size.

    python3 tools/build_regions.py            # all regions
    python3 tools/build_regions.py cave       # one
"""
import sys, os, json
sys.path.insert(0, os.path.dirname(__file__))
import numpy as np
from PIL import Image
from pixelart.terrain_tiles import TerrainTiles
from pixelart.objects import build_library, build_library_extended
from pixelart.canvas import Canvas
from pixelart.palette import PAL
from pixelart import regions

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
W, H = 768, 480
SEASONS = ('spring', 'summer', 'autumn', 'winter')


def depth_map(sc, season):
    sc.season = season
    d = np.zeros((H, W), dtype=np.uint16)
    for p in sorted([p for p in sc.placements if p.layer == 'ysort'], key=lambda p: (p.y, p.x)):
        s = sc.resolve(p.sprite)
        if s is None: continue
        ox = (s.w - 1 - s.ox) if p.flip else s.ox; x0, y0 = p.x - ox, p.y - s.oy; a = s.c.a[:, ::-1] if p.flip else s.c.a
        for yy in range(max(0, y0), min(H, y0 + s.h)):
            xs = np.nonzero(a[yy - y0])[0] + x0; xs = xs[(xs >= 0) & (xs < W)]; d[yy, xs] = p.y
    return np.dstack([(d & 255).astype(np.uint8), (d >> 8).astype(np.uint8), np.zeros((H, W), np.uint8)])


def collision(sc, c):
    col = np.zeros((H, W), np.uint8)
    water = np.isin(c.a, PAL.ramp('water') + PAL.ramp('water~'))
    for _ in range(2):
        p = np.pad(water, 1); water = water & p[:-2, 1:-1] & p[2:, 1:-1] & p[1:-1, :-2] & p[1:-1, 2:]
    col[water] = 1
    col[sc.walls] = 1
    def ellipse(cx, cy, rx, ry):
        m = Canvas(W, H); m.ellipse(int(cx), int(cy), int(rx), int(ry), 1); col[m.a == 1] = 1
    def rect(x0, y0, x1, y1): col[max(0, y0):min(H, y1), max(0, x0):min(W, x1)] = 1
    for p in sc.placements:
        s = p.sprite; nm = s.name; tags = s.tags
        if nm.startswith('cliff'): rect(p.x - s.w // 2, p.y - 14, p.x + s.w // 2, p.y + 1); continue
        if nm == 'menhir_ring': ellipse(p.x, p.y - 4, 22, 7); continue
        if nm in ('cave_exit',) or 'ground' in tags: continue
        if not ({'solid', 'tree', 'rock', 'structure'} & set(tags)): continue
        if 'tree' in tags: ellipse(p.x, p.y - 1, max(5, s.w // 9), 3)
        elif s.shadow: rx, ry, dx, dy = s.shadow; ellipse(p.x + dx * 0.3, p.y - 1, max(3, rx * 0.85), max(2, ry))
        else: ellipse(p.x, p.y - 1, max(3, s.w // 3), 2)
    px0, py0, pw, ph = sc.playable
    col[:py0, :] = 1; col[py0 + ph:, :] = 1; col[:, :px0] = 1; col[:, px0 + pw:] = 1
    for it in sc.interactables:                                                     # the way out is always reachable
        if it.get('travel'): col[max(0, it['y'] - 10):it['y'] + 10, max(0, it['x'] - 10):it['x'] + 10] = 0
    return col


def light_kind(L):
    return 'firefly' if L.radius <= 7 else ('glow' if L.radius <= 14 else ('fire' if abs(L.color[1] - 0.72) < 0.01 else 'lantern'))


def export(rid, lib, tiles):
    out = os.path.join(ROOT, 'assets/regions', rid); os.makedirs(out, exist_ok=True)
    sc = regions.REGIONS[rid](lib); sc.shadows_baked = False
    seasons = ('spring',) if sc.dark else SEASONS                                  # underground the seasons don't reach
    layers, shadows = {}, {}
    for s in seasons:
        c = sc.render_indexed(tiles, night=False, season=s)
        Image.fromarray(c.a, 'L').save(os.path.join(out, f'scene_{s}_idx.png'))
        for tag, (st, dx) in {'noon': (1.0, 0), 'long': (1.5, 9)}.items():
            Image.fromarray(sc.shadow_mask(st, dx, s).a, 'L').save(os.path.join(out, f'shadow_{s}_{tag}.png'))
        layers[s] = f'scene_{s}_idx.png'; shadows[s] = {'noon': f'shadow_{s}_noon.png', 'long': f'shadow_{s}_long.png'}
        if s == 'spring':
            base = c
    for s in SEASONS:                                                              # every season resolves to a file
        layers.setdefault(s, layers['spring']); shadows.setdefault(s, shadows['spring'])
    nl = Canvas(W, H)
    for (x, y, idx) in sc.night_pixels: nl.put(x, y, idx)
    Image.fromarray(nl.a, 'L').save(os.path.join(out, 'night_idx.png'))
    Image.fromarray(depth_map(sc, 'spring'), 'RGB').save(os.path.join(out, 'depth_spring.png'))
    depth = {s: 'depth_spring.png' for s in SEASONS}
    if not sc.dark:
        Image.fromarray(depth_map(sc, 'winter'), 'RGB').save(os.path.join(out, 'depth_winter.png')); depth['winter'] = 'depth_winter.png'
    col = collision(sc, base)
    Image.fromarray(col * 255, 'L').save(os.path.join(out, 'collision.png'))
    json.dump({'id': rid, 'dark': bool(sc.dark), 'width': W, 'height': H, 'playable': sc.playable, 'spawn': sc.spawn,
               'interactables': sc.interactables, 'layers': layers, 'shadows': shadows, 'night_layer': 'night_idx.png', 'depth': depth,
               'collision': 'collision.png', 'fishing': getattr(sc, 'fishing', None),
               'lights': [{'x': L.x, 'y': L.y, 'radius': L.radius, 'color': L.color, 'intensity': L.intensity, 'kind': light_kind(L)} for L in sc.lights]},
              open(os.path.join(out, 'region.json'), 'w'))
    print(rid, 'exported; blocked %', round(col.mean() * 100, 1), sorted(os.listdir(out)))
    return sc


if __name__ == '__main__':
    tiles = TerrainTiles(); lib = build_library_extended(build_library())
    for rid in (sys.argv[1:] or list(regions.REGIONS)): export(rid, lib, tiles)
