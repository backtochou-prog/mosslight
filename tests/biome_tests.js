// Biome tests (Prompt 20): the regions beyond the valley load, can be reached and left on foot, keep their own look,
// keep the valley's systems at home, stay dark underground, and survive a save and reload.
const { chromium } = require('playwright'); const fs = require('fs'); const PORT = process.env.PORT || 8777;
let fails = 0, total = 0;
const ck = (n, ok, d) => { total++; if (!ok) fails++; console.log((ok ? 'PASS ' : 'FAIL ') + n + (d !== undefined ? '  - ' + String(d).slice(0, 300) : '')); };
(async () => {
  const b = await chromium.launch(); const p = await b.newPage({ viewport: { width: 1600, height: 1000 } }); const errs = []; p.on('pageerror', e => errs.push(e.message));
  await p.goto(`http://127.0.0.1:${PORT}/preview/play.html?lab=1&new=1`); await p.waitForFunction(() => window.World && window.DATA && DATA.player && window.Fishing, null, { timeout: 90000 }); await p.waitForTimeout(1500);
  const ev = (f, a) => p.evaluate(f, a);
  const go = async (id, at) => { await ev(([id, at]) => World.go(id, at), [id, at]); await p.waitForFunction(id => World.current === id && !World.busy, id, { timeout: 60000 }); };
  await ev(() => { setPreset(1); WorldClock.paused = true; Social.setEnabled && Social.setEnabled(false); Festival.setEnabled && Festival.setEnabled(false); });

  // ---- the valley's ways out
  let r = await ev(() => { const it = id => DATA.play.interactables.find(i => i.id === id); const near = t => { for (let a = 0; a < 6.28; a += .2) for (let d = 4; d < t.r; d += 3) if (!Player.blocked(t.x + Math.cos(a) * d, t.y + Math.sin(a) * d)) return true; return false; }; return ['to_highland', 'to_cave', 'ancient_oak', 'stilt_hut'].map(id => !!it(id) && near(it(id))); });
  ck('the valley has a trail up, a cave mouth down, the glade oak and the stilt hut, all reachable', r.every(Boolean), r.join());
  r = await ev(() => { const o = DATA.play.interactables.find(i => i.id === 'ancient_oak'), c = DATA.play.interactables.find(i => i.id === 'campfire'); return Math.round(Math.hypot(o.x - c.x, o.y - c.y)); });
  ck('the hidden glade lies deep in the woods, well away from camp', r > 260, r + ' px from the fire');

  // ---- walking into a region through its exit (the real interaction, not a teleport)
  await ev(() => { const t = DATA.play.interactables.find(i => i.id === 'to_highland'); Player.setPos(t.x, t.y + 6); Input._actionLatch = false; Input.actionPressed = true; });
  await p.waitForFunction(() => World.current === 'highland' && !World.busy, null, { timeout: 60000 }).catch(() => {});
  r = await ev(() => [World.current, Math.round(Player.x), Math.round(Player.y), Player.blocked(Player.x, Player.y)]);
  ck('pressing the action at the trail head takes you up to the highlands, onto open ground', r[0] === 'highland' && !r[3], r.join());
  r = await ev(() => { const s = new Set(); const idx = DATA.idx.spring; for (let i = 0; i < idx.length; i += 7) s.add(DATA.entries.entries[idx[i]].family); return [...s]; });
  ck('the highlands have their own ground: heath, heather and bare stone', ['reed', 'flower_p', 'stone'].every(f => r.includes(f)), r.join());
  r = await ev(() => { const H = DATA.col; let rows = 0; for (let y = 250; y < 330; y++) { let c = 0; for (let x = 60; x < 380; x++) c += H[y * 768 + x] ? 1 : 0; if (c > 200) rows++; } return rows; });
  ck('the cliff is a real step: a band of blocked ground across the map', r >= 8, r + ' blocked rows');
  r = await ev(() => { const s = DATA.play.spawn, t = DATA.play.interactables.find(i => i.id === 'cairn'); let x = s[0], y = s[1]; const seen = new Set([x + ',' + y]); const q = [[x, y]]; while (q.length) { const [a, c] = q.shift(); if (Math.hypot(a - t.x, c - t.y) < 20) return true; for (const [dx, dy] of [[4, 0], [-4, 0], [0, 4], [0, -4]]) { const k = (a + dx) + ',' + (c + dy); if (!seen.has(k) && !Player.blocked(a + dx, c + dy)) { seen.add(k); q.push([a + dx, c + dy]); } } } return false; });
  ck('from where you arrive you can walk through the gap in the cliff to the summit cairn', r, r);
  r = await ev(() => [Gather.Nodes.nearest(300, 300), Monsters.nearest(300, 300), Build.nearest(300, 300), ((Fishing.nearest(600, 350) || {}).id === 'fish:region' ? null : 'valley fishing'), Build.lights().length, Build.place('spikes', { cx: 10, cy: 10, x: 160, y: 160 }).ok]);
  ck('the valley\'s systems stay home: no valley nodes, creatures, buildings or valley fishing here', r.slice(0, 5).every(v => !v) && r[5] === false, JSON.stringify(r));
  await ev(() => { Survival.Clock.setHour(23); }); await p.waitForTimeout(300);
  r = await ev(() => { M = Monsters; M.Director.t = 0; for (let i = 0; i < 200; i++) M.tick(.05); return M.list.length; });
  ck('no night creatures spawn in the highlands', r === 0, r);
  await ev(() => Survival.Clock.setHour(12));

  // ---- down into the cave
  await go('valley', [104, 100]);
  await ev(() => { const t = DATA.play.interactables.find(i => i.id === 'to_cave'); Player.setPos(t.x, t.y + 8); Input._actionLatch = false; Input.actionPressed = true; });
  await p.waitForFunction(() => World.current === 'cave' && !World.busy, null, { timeout: 60000 }).catch(() => {});
  r = await ev(() => [World.current, tableAt(SeasonState.season, 12, true).darkness, tableAt(SeasonState.season, 1, true).darkness]);
  ck('the cave mouth leads underground, where noon is as dark as midnight', r[0] === 'cave' && Math.abs(r[1] - r[2]) < 1e-6 && r[1] > .5, r.join());
  r = await ev(() => DATA.scene.lights.filter(L => L.radius > 14).length);
  ck('underground light comes from the place itself: crystals, mushrooms, the shrine, daylight down the steps', r >= 6, r);
  r = await ev(() => { WeatherState.kind = 'heavy_rain'; WeatherState.intensity = 1; tickParticles(1, 1); tickParticles(1, 2); return P.rain.length; });
  ck('no rain falls underground', r === 0, r);
  await ev(() => { WeatherState.kind = 'clear'; WeatherState.intensity = 0; });
  r = await ev(() => { const want = { crystals: 1, pool: 1, shrine: 1, pocket: 1 }; const s = DATA.play.spawn; const seen = new Set(); const q = [[s[0], s[1]]]; const found = {}; while (q.length) { const [a, c] = q.shift(); for (const it of DATA.play.interactables) if (want[it.id] && Math.hypot(a - it.x, c - it.y) < it.r) found[it.id] = true; for (const [dx, dy] of [[4, 0], [-4, 0], [0, 4], [0, -4]]) { const k = (a + dx) + ',' + (c + dy); if (!seen.has(k) && !Player.blocked(a + dx, c + dy)) { seen.add(k); q.push([a + dx, c + dy]); } } } return Object.keys(found).sort(); });
  ck('every chamber can be reached on foot: the grotto, the pool, the shrine and the hidden pocket', r.length === 4, r.join());
  r = await ev(() => { let w = 0; for (let i = 0; i < DATA.col.length; i++) w += DATA.col[i] ? 1 : 0; return Math.round(w / DATA.col.length * 100); });
  ck('the cave is mostly rock: chambers and tunnels, not an open field', r > 60, r + '% blocked');

  // ---- the regions' own gathering and fishing
  r = await ev(() => { const a = Gather.Nodes.nearest(340, 382), b = Gather.Nodes.nearest(338, 238); return [a && a.def.id, b && b.def.region]; });
  ck('the cave has its own gathering (fallen rock, crystal seams, spores); valley nodes are not here', r[0] === 'cv_rubble' && (r[1] === undefined || r[1] === 'cave' || r[1] === null), r.join());
  r = await ev(() => { const f = Fishing.nearest(404, 182); if (!f) return null; Player.setPos(404, 182); f.buildAct(); const c = Fishing.cast(); const out = [f.label, Fishing.S.habitat, c.ok]; Fishing.S.state = 'idle'; return out; });
  ck('you can fish the black pool, and its fish are the cave fish', r && r[0] === 'Fish the black pool' && r[1] === 'reservoir' && r[2], JSON.stringify(r));
  await go('highland', [560, 352]);
  r = await ev(() => { const f = Fishing.nearest(560, 352), n = Gather.Nodes.nearest(110, 356); return [f && f.label, n && n.def.id]; });
  ck('the highlands have a tarn to fish and scree to gather', r[0] === 'Fish the tarn' && r[1] === 'hl_scree', r.join());
  await go('valley', [300, 318]);
  r = await ev(() => { const n = Gather.Nodes.nearest(338, 238); return [n && n.def.id, Gather.Nodes.list.filter(n => Gather.Nodes.visible(n) && n.def.region).length]; });
  ck('back home the valley nodes return and the region nodes stay in their regions', r[0] === 'stones_outcrop' && r[1] === 0, r.join());
  await go('cave', [384, 420]);
  // ---- saving away from home
  await ev(() => { Player.setPos(384, 400); Survival.SaveState.save(); });
  await p.goto(`http://127.0.0.1:${PORT}/preview/play.html?lab=1`); await p.waitForFunction(() => window.World && DATA.player, null, { timeout: 90000 });
  await p.waitForFunction(() => World.current === 'cave' && !World.busy, null, { timeout: 60000 }).catch(() => {});
  r = await ev(() => [World.current, Math.round(Player.x), Math.round(Player.y)]);
  ck('a game saved underground loads underground, where you left it', r[0] === 'cave' && Math.abs(r[1] - 384) < 3 && Math.abs(r[2] - 400) < 3, r.join());
  r = await ev(() => { const s = Survival.SaveState.read(); delete s.player.region; return Survival.SaveState.load(s) && World.current; });
  await p.waitForFunction(() => World.current === 'valley' && !World.busy, null, { timeout: 60000 }).catch(() => {});
  r = await ev(() => [World.current, DATA.play.interactables.some(i => i.id === 'tent'), !!Gather.Nodes.nearest(DATA.play.spawn[0], DATA.play.spawn[1]) || Gather.Nodes.list.length > 0]);
  ck('an older save without a region opens in the valley, with the valley\'s camp and gathering intact', r[0] === 'valley' && r[1] && r[2], r.join());
  ck('no script errors', errs.length === 0, errs.slice(0, 3).join(' | '));
  console.log(`${total - fails}/${total} passed`); fs.writeFileSync('/root/mosslight/tests/biome_results.json', JSON.stringify({ total, fails }));
  await b.close(); process.exit(fails ? 1 : 0);
})();
