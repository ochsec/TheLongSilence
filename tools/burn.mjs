// The burn shot: the ship under full throttle from the chase camera with a
// planet behind it — the reel's `07-flight` framing — played at a fixed step
// so two builds shoot the same frames.
//
//   GAME_URL=http://localhost:5303 node tools/burn.mjs --out shots/burn --tag new
//     [--boost 1] [--dpr 2] [--frames 60,120,200,300] [--view chase|aft|side|quarter]
//
// `--view aft` re-derives an inspect camera behind and below the nozzles each
// frame, close enough to judge the throat, the shock cells and the bell glow;
// `side` looks across the plume from abeam; `quarter` is a rear three-quarter.
import { chromium } from 'playwright';
import fs from 'node:fs';

const args = process.argv.slice(2);
const opt = (k, d) => { const i = args.indexOf('--' + k); return i >= 0 ? args[i + 1] : d; };
const URL = process.env.GAME_URL || 'http://localhost:5173';
const FPS = 30;
const OUT = opt('out', 'shots/burn');
const TAG = opt('tag', 'new');
const BOOST = +opt('boost', 0);
const DPR = +opt('dpr', 1);
const VIEW = opt('view', 'chase');
const FRAMES = opt('frames', '45,90,150,240').split(',').map(Number);
const W = +opt('w', 1600), H = +opt('h', 900);
const OFF = opt('off', '').split(',').filter(Boolean);   // layers to hide, e.g. dust,fx
const JS = opt('js', '');       // run against g every frame before the step (defeats re-asserted visibility)
const SUFFIX = opt('suffix', '');
fs.mkdirSync(OUT, { recursive: true });

const SETUP = `
  g.director.stop(); g.setLayer('hud', false); g.inspect({ off: true });
  g.mode = 'exterior';
  g.pose({ kind: 'terran', dist: 2.4, phase: 60, elev: 6 });
  const V = g.ship.absPos.constructor;
  const tp = new V().copy(g.target.absPos).sub(g.ship.absPos).normalize();
  const M4 = g.camera.matrixWorld.constructor;
  const f = tp.clone().applyAxisAngle(new V(0, 1, 0), 0.55);
  g.ship.quat.setFromRotationMatrix(new M4().lookAt(new V(0, 0, 0), f, new V(0, 1, 0)));
`;

/* The close views are hull-relative: inspect() with no subject takes az/el in
   hull space (az 0 is astern, +Z), so the same numbers frame the stern
   whichever way the ship points. dist is in hull lengths. */
const VIEWS = {
  chase: null,
  aft: { az: 8, el: -10, dist: 0.9, fov: 40 },
  side: { az: -64, el: 5, dist: 1.25, fov: 40 },   // port: the star stays out of frame
  quarter: { az: 32, el: 14, dist: 1.05, fov: 42 },
};

const browser = await chromium.launch({
  headless: true,
  args: ['--use-angle=metal', '--enable-gpu', '--ignore-gpu-blocklist', '--hide-scrollbars'],
});
const page = await browser.newPage({ viewport: { width: W, height: H }, deviceScaleFactor: DPR });
page.on('pageerror', (e) => console.log('[pageerror]', e.message));
page.on('console', (m) => { if (m.type() === 'error') console.log('[err]', m.text()); });
await page.goto(`${URL}/?record=${FPS}`, { waitUntil: 'domcontentloaded' });
await page.waitForFunction(() => { const b = document.getElementById('bootStart'); return b && !b.hidden; }, null, { timeout: 240000 });
await page.evaluate(() => document.getElementById('bootStart').click());
await page.waitForFunction(() => window.__game && window.__game.started, { timeout: 120000 });
await page.waitForTimeout(800);
await page.evaluate(() => { for (let i = 0; i < 240; i++) window.__step(); });
await page.evaluate(new Function('g', `return (async () => {${SETUP}})()`), await page.evaluateHandle(() => window.__game));
await page.evaluate(() => { for (let i = 0; i < 90; i++) window.__step(); });

for (const l of OFF) await page.evaluate((l) => window.__game.setLayer(l, false), l);
const view = VIEWS[VIEW];
if (view) {
  await page.evaluate((v) => {
    const g = window.__game;
    /* inspect() with an explicit subject re-derives the camera every frame;
       without one az/el are hull-local. Aim at the stern, not the origin. */
    g.inspect({ az: v.az, el: v.el, dist: v.dist, fov: v.fov });
  }, view);
}

const last = Math.max(...FRAMES);
const shots = [];
for (let i = 0; i <= last; i++) {
  await page.evaluate(([i, boost, js]) => {
    const g = window.__game, inp = g.input;
    inp.keys.clear();
    inp.keys.add('thrUp');
    if (boost && i > 20) inp.keys.add('boost');
    if (js) new Function('g', 'i', js)(g, i);
    window.__step();
  }, [i, BOOST, JS]);
  if (FRAMES.includes(i)) {
    const path = `${OUT}/${TAG}-${VIEW}${BOOST ? '-boost' : ''}${OFF.length ? '-no' + OFF.join('') : ''}${SUFFIX}-f${String(i).padStart(3, '0')}.png`;
    await page.screenshot({ path });
    const st = await page.evaluate(() => {
      const g = window.__game, s = g.ship;
      return { fps: +g.engine.fps.toFixed(0), calls: g.engine.drawCalls, thr: +s.throttle.toFixed(2),
        boost: +s.boost.toFixed(2), power: +(s.power || 0).toFixed(2), v: +s.speed.toFixed(1) };
    });
    console.log(`${path}  thr=${st.thr} boost=${st.boost} power=${st.power} v=${st.v} km/s  calls=${st.calls}`);
    shots.push(path);
  }
}
await browser.close();
console.log(shots.join(' '));
