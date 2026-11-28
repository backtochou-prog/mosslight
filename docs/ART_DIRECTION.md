# MOSSlight art direction and asset system

One hand for the whole world. Every environment sprite is generated in code at its final pixel size (never resampled),
from the shared palette in `tools/pixelart/palette.py`, and follows the same rules.

## Rules
- **Scale.** The camper is 22 x 36 px, about two 16 px tiles tall. A tent is crawl-in size (~57 x 50), a fire ring a
  stride across (~34), a seat log sits two (~40), an oak is 52-62 x 64-72, a birch slimmer and taller, a fir 26-30 x 46-52.
- **Light.** From the upper left. Every form: lit plane, mid tone, shaded side, dark foot.
- **Outline.** Selective: the boundary in the material's darkest tone, one step lighter on the lit upper/left edge.
  No black outlines; each material outlines in its own colour.
- **Palette.** Families with 3-7 ranks. Shading moves along a family, never across into another hue. The game adds
  a daylight saturation lift at runtime (`SAT_BOOST`), so source colours stay moderate.
- **Material detail, not noise.** Leaf clumps with lit crescents and shaded rims; wood with grain, nail heads, end
  grain rings; stone in planes with crevices; dressed stone in coursed blocks with mortar. Texture comes from authored
  marks on a jittered grid (ground_art), never per-pixel random pepper.
- **Grounding.** Every object has a cast shadow (`shadow`, live at runtime, follows the sun) and a contact footprint
  (`contact`, baked); plants and rocks get grass leaning over their base (`ground_blend`).
- **Seasons keep identity.** A tree's winter self is the same skeleton with the leaves gone (`tree_art.py`); flowers
  give way to mushrooms and leaf drifts in autumn in the same spots; tall plants go to straw in winter (`winter_dry`).

## Where things live
| Module | Contents |
|---|---|
| `tools/pixelart/ground_art.py` | grass clumps, trodden dirt, camp ground, forest-floor fringe, deep-forest canopy, edge tidying |
| `tools/pixelart/camp_art.py` | camp props, faceted rocks (`faceted`), ferns, grass clumps, flower patches, mushrooms, bushes, rowan, fir, `winter_dry`, `ALIASES` |
| `tools/pixelart/tree_art.py` | grown trees: oak x4, birch x2, willow x2, dead snag, each with a bare winter version |
| `tools/pixelart/world_art.py` | cattails, lily pads, arrowhead, sedge, tufts, glow-caps, hollow log, branches, dock, footbridge, fences, way-sign, the ruin (arched wall with steps down, pillar, low wall, rubble, beam), hanging lantern, rock outcrops, heather, leaf heaps |
| `tools/pixelart/composition.py` | placement rules (forest edge, understorey, pond margin) and `season_sprite` |
| `tools/pixelart/scene_clearing.py` | the valley, composed by hand for every landmark |

`ALIASES` maps the older sprite names the rules ask for onto the new art, so the whole map uses one set.

## The valley's places
- **The camp**: the hand-dressed centre (see the campsite pass).
- **Dense woodland** (west and south): edge oaks and birches over a deep canopy, bushes, ferns and long grass between.
- **Open meadow**: flower patches in the sun, a lone rowan, butterflies by day.
- **Pond and riverside**: dock, cattails and lily pads, a willow on the far bank, a big rock at the water's edge.
- **Sedge marsh** (south-east, below the bridge): mud flats and pools, sedge tussocks, cattails, a willow and a drowned
  silver tree, more fireflies at night, a fence keeping the path off the soft edge.
- **Stony rise** (north-west): rock outcrops pushed up through thin soil, dark firs, heather.
- **The ruin** (north-east): coursed stone, ivy, an arched doorway with steps going down into a cold glow.

## Fast look while working
`python3 tools/preview_camp.py [night|summer|autumn|winter]` renders the valley in ~20 s to `/tmp/camp_*.png`.
Full build: `tools/build_scene.py`, `tools/build_atmosphere.py`, `tools/build_play.py` (in that order).

## Biomes, part 1: woodland and lakeside (Prompt 20)

The valley is one map, so each biome is a region with its own ground, species, objects and light.

**Ground** (`pl_terrain._organic`). Wherever only grass, forest floor and water meet, the ground is cut at pixel
resolution from smooth fields, so the edges are organic and never 16 px steps.
- Forest floor: the darkest grass, with broad cool patches. No repeating specks.
- Water: a deep heart, a lighter shallow band along every bank, and a dark wet line on the land side.
- Paths keep their Wang shapes, but their verges take the surrounding ground, so a path through the woods is edged
  by forest floor, not meadow grass.

**Woodland identities** (`species()` in `scene_clearing.py`):

| Region | Character |
|---|---|
| North birch grove | white trunks and airy crowns, firs where it meets the stony rise |
| South and west deep wood | tall grey-trunked beeches among old oaks |
| Meadow edge | the familiar oaks and rowans |

- **Forest floor:** roots, leaf drifts, fallen branches, mossy stumps and mushrooms, at most one per deep-wood tree,
  and many trees get nothing.
- **The hidden glade:** a pool of light in the west wood around an ancient hollow oak, with wood sorrel, mushrooms
  and a mossy stump. Nothing points to it.

**Lakeside.** Stones half-sunk in the shallows, driftwood on the sand bank, water iris on the soft banks, and a carved
standing stone off the far bank, seen from the dock.

## Biomes, part 2: marsh, highlands, underground; corrections (Prompt 20)

**Corrections.**
- The hidden glade moved deep into the south-west wood, about 290 px from the fire, behind a thicket that screens it
  from the path.
- The deep wood's own tree is now the copper beech: a tall oval crown in copper-maroon (the berry reds remapped onto
  the mushroom-cap reds). It is mixed with green beeches and oaks, so the woods are not all red.

**The marsh** (valley south-east, `pl_terrain._marsh`).
- Its own ground: the PixelLab marsh set's tussock grass one step darker, wet peat with standing puddles, and dark
  pools with no bright shallows.
- Grown from a corner into a place, with silver snags, bog cotton, sedge, a boardwalk carrying the east path, and an
  abandoned stilt hut (a landmark you can inspect).
- Marsh-lamps: curled plants whose bulbs glow green after dark.

**More maps.** Regions are separate 768×480 maps (`tools/pixelart/regions.py`, exported by `tools/build_regions.py`
to `assets/regions/<id>/`). The runtime `World` in `play.html` swaps a region's layers in place of the valley's. While
you are away, the valley's folk, festivals, building, fishing, gathering nodes and night creatures stay home. Saves
record the region; older saves open in the valley. Region ground is composed at pixel resolution from smooth fields
and PixelLab ground textures, with marks gathered in loose drifts, never a repeating grid.

**The Rocky Highlands.** Reached by the trail at the signpost on the stony rise.
- Wiry olive heath, bare stone shelves, carpets of purple heather, and scree under the cliffs.
- Two tiers split by long wandering cliff faces: a lit top, strata, a shadowed foot. The path climbs through one gap.
- Wind-bent pines in small groups, with juniper and gorse.
- Landmarks: a tarn, a cairn on the summit, and a forgotten ring of standing stones that glow faintly at night.

**The Underground.** Reached through the cave mouth on the stony rise.
- Chambers and tunnels in dark rock, with lit wall faces.
- Each chamber is its own place: a crystal grotto, a hollow of glowing mushrooms, a still black pool, a shrine
  carved with the same spiral as the lake stone, and a pocket of rare crystals behind a squeeze.
- No sun and no weather. It is always night down there, lit only by what grows and shines in it (the player's
  lantern helps).

Tests: `tests/biome_tests.js` (16 checks).

### Part 2 follow-up: rough edges and gameplay in the regions

**Fixes.**
- Heather keeps its full floret texture, with a soft darker rim.
- The standing-stone ring moved into the open, and the crag above it is shorter.
- The marsh pools stay dark and still at runtime (the moving-water pass skips them).
- The night is darkest in the small hours: a deep-night keyframe holds full dark until a couple of hours before
  dawn. Before, it peaked at nightfall and lightened all the way to morning.

**Gameplay in the regions.**
- Gathering nodes carry a `region` (tools/build_items.py) and only appear there:
  - Highlands: scree, an iron and quartz shelf, upland moss, a feather by the cairn, and a starshard in the ring on
    clear nights.
  - Cave: a crystal seam, the violet pocket, glowing spores, cave mushrooms, and fallen rock.
- You can fish the tarn (lake fish) and the black pool (the reservoir's cave fish).
