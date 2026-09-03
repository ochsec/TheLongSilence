// Where the cabin's surfaces actually are: cast rays against the interior and
// print hit point, normal and material for each. For placing things on kit
// geometry whose numbers live in a Blender script.
//   GAME_URL=... node tools/surf.mjs rays.json
// rays.json: [{ "name": "...", "o": [x,y,z], "d": [x,y,z] }, ...]  (d may be a
// target point when "to": true)
import { chromium } from 'playwright';
import { readFileSync } from 'node:fs';
import { bootGame } from './boot.mjs';
const rays = JSON.parse(readFileSync(process.argv[2], 'utf8'));
const URL = process.env.GAME_URL || 'http://localhost:5173';
const browser = await chromium.launch({
  headless: true,
  args: ['--use-angle=metal', '--enable-gpu', '--ignore-gpu-blocklist', '--hide-scrollbars'],
});
const page = await browser.newPage({ viewport: { width: 800, height: 500 } });
page.on('pageerror', (e) => console.log('[pageerror]', e.message));
await page.goto(URL + '/', { waitUntil: 'domcontentloaded' });
await bootGame(page, { setup: '1', settle: 500 });
const out = await page.evaluate(async (rays) => {
  const T = await import('/@fs/Users/anshu/Code/SpaceGame2/node_modules/three/build/three.module.js');
  const g = window.__game;
  const root = g.interior.root;
  root.updateMatrixWorld(true);
  const meshes = [];
  root.traverse((o) => { if (o.isMesh && o.visible && !o.material.transparent) meshes.push(o); });
  const rc = new T.Raycaster();
  rc.layers.enableAll();
  const res = [];
  for (const r of rays) {
    const o = new T.Vector3().fromArray(r.o);
    const d = new T.Vector3().fromArray(r.d);
    if (r.to) d.sub(o);
    d.normalize();
    rc.set(o, d);
    const hits = rc.intersectObjects(meshes, false);
    const h = hits[0];
    if (!h) { res.push({ name: r.name, hit: null }); continue; }
    const n = h.face.normal.clone().transformDirection(h.object.matrixWorld);
    const key = h.object.material.userData?.dress?.key || h.object.material.name || h.object.material.type;
    res.push({ name: r.name, p: h.point.toArray().map((v) => +v.toFixed(4)),
      n: n.toArray().map((v) => +v.toFixed(3)), d: +h.distance.toFixed(4), mat: key });
  }
  return res;
}, rays);
for (const r of out) console.log(JSON.stringify(r));
await browser.close();
