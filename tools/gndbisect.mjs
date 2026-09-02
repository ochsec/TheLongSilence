/* Where does the landed frame go? Bisect by subtraction and by fill.
 *
 * Lands on a world, pins the clock at the worst pose of the crane orbit and
 * the render scale at --dpr, then measures the median rAF interval for a set
 * of configurations: everything on, then each scene member hidden in turn,
 * then the whole target scaled down (fill-bound if the time falls with pixels,
 * CPU-bound if it plateaus). URL flags (?msaa=0 &ao=0 &post=0) need a reload,
 * so pass them as --q and run the tool once per flag set.
 *
 *   node tools/gndbisect.mjs [--kind terran] [--dpr 2] [--q "msaa=0"] [--t 0]
 */
import { chromium } from 'playwright';
import { bootGame } from './boot.mjs';

const args = process.argv.slice(2);
const opt = (k, d) => { const i = args.indexOf('--' + k); return i >= 0 ? args[i + 1] : d; };
const W = +opt('w', 1512), H = +opt('h', 945), DPR = +opt('dpr', 2);
const KIND = opt('kind', 'terran'), Q = opt('q', ''), T = +opt('t', 0);
const TRIALS = +opt('trials', 5);

const browser = await chromium.launch({
  headless: false,
  args: ['--use-angle=metal', '--enable-gpu', '--ignore-gpu-blocklist',
    '--disable-gpu-vsync', '--autoplay-policy=no-user-gesture-required', '--hide-scrollbars'],
});
const ctx = await browser.newContext({ viewport: { width: W, height: H }, deviceScaleFactor: DPR });
const page = await ctx.newPage();
page.on('pageerror', (e) => console.log('[pageerror]', e.message));
await page.goto((process.env.GAME_URL || (process.env.GAME_URL || 'http://localhost:5173')) + '/' + (Q ? '?' + Q : ''), { waitUntil: 'domcontentloaded' });
await bootGame(page);
await page.waitForTimeout(3000);
await page.evaluate(`(()=>{ const g = window.__game;
  g.director.stop(); g.inspect({off:true}); if (g.landed) g.liftOff({now:true});
  g.mode='exterior';
  g.pose({kind:${JSON.stringify(KIND)}, dist:1.6, phase:70, elev:8});
  g.land(g.target, {now:true}); g.director.stop();
  const e = g.engine;
  e.prFloor = e.prCeil = e.maxPixelRatio = ${DPR};
  e.adapt = () => {};
  try { delete g.landed.t; } catch(err){}
  g.landed.t = ${T};
  g.updateSurface(0.001);
  const TT = g.landed.t;
  Object.defineProperty(g.landed, 't', { get:()=>TT, set:()=>{}, configurable:true });
  g.setLayer('hud', false);
  return 1; })()`);
await page.waitForTimeout(3000);

const sample = async () => {
  let best = 1e9;
  for (let k = 0; k < TRIALS; k++) {
    best = Math.min(best, await page.evaluate(() => new Promise((res) => {
      const t = []; let last = performance.now();
      const t0 = last;
      const step = () => {
        const n = performance.now(); t.push(n - last); last = n;
        if (n - t0 < 1000) requestAnimationFrame(step);
        else { t.sort((a, b) => a - b); res(t[t.length >> 1]); }
      };
      requestAnimationFrame(step);
    })));
  }
  return best;
};

const info = await page.evaluate(() => {
  const g = window.__game; const e = g.engine;
  return {
    world: g.landed.body.name, type: g.landed.body.spec.type,
    sunY: +g.surface.skyMat.uniforms.uSunDir.value.y.toFixed(3),
    px: e.renderer.domElement.width + 'x' + e.renderer.domElement.height,
    draws: e.drawCalls, q: g.quality,
    members: g.surface.root.children.map((c) => c.name || c.type).filter((n, i, a) => a.indexOf(n) === i),
  };
});
console.log(JSON.stringify(info));
const base = await sample();
console.log(`  ALL ON                 ${base.toFixed(2)} ms  (${(1000 / base).toFixed(0)} fps)`);

/* Subtraction: hide one member at a time. `terrain` and `sky` are direct
   fields; everything else is found by name in the root. */
const hide = async (name, on) => page.evaluate(`(()=>{ const g = window.__game;
  const s = g.surface;
  if (${JSON.stringify(name)} === 'terrain') { s.terrain.visible = ${on}; return; }
  if (${JSON.stringify(name)} === 'sky') { s.sky.visible = ${on}; return; }
  if (${JSON.stringify(name)} === 'hull') { g.ship.object.visible = ${on}; return; }
  s.root.children.forEach((c) => { if (c.name === ${JSON.stringify(name)}) c.visible = ${on}; });
})()`);
for (const m of ['terrain', 'sky', 'hull', ...info.members.filter((n) => n !== 'Mesh' && n !== 'Group')]) {
  await hide(m, false);
  await page.waitForTimeout(150);
  const ms = await sample();
  await hide(m, true);
  console.log(`  -${m.padEnd(20)}  ${ms.toFixed(2)} ms   saves ${(base - ms).toFixed(2)}`);
}

/* Renderer-level toggles: the shadow pass, the occlusion pass, the casters. */
const toggles = [
  ['shadowMap off', 'g.engine.renderer.shadowMap.enabled = ON;'],
  ['stochastic off', 'g.surface.U.uStoch.value = ON ? 1 : 0;'],
  ['textures off', 'g.surface.U.uTerK.value.set(ON ? 1 : 0, ON ? 1 : 0);'],
  ['terrain casts off', 'g.surface.terrain.castShadow = ON;'],
  ['ao off', 'g.engine.post.enabled.ao = ON;'],
  ['bloom off', 'g.engine.post.enabled.bloom = ON;'],
  ['hull hidden', 'g.ship.object.visible = ON;'],
  ['placement frozen', 'if(!ON){ g.surface.__up = g.surface.updatePlacement; g.surface.updatePlacement = ()=>{}; } else if(g.surface.__up){ g.surface.updatePlacement = g.surface.__up; }'],
  ['terrain+sky hidden', 'g.surface.terrain.visible = ON; g.surface.sky.visible = ON;'],
];
for (const [name, js] of toggles) {
  await page.evaluate(`(()=>{ const g = window.__game; ${js.replace(/ON/g, 'false')} })()`);
  await page.waitForTimeout(200);
  const ms = await sample();
  await page.evaluate(`(()=>{ const g = window.__game; ${js.replace(/ON/g, 'true')} })()`);
  console.log(`  ${name.padEnd(22)} ${ms.toFixed(2)} ms   saves ${(base - ms).toFixed(2)}`);
}

/* Fill: scale the target. */
for (const pr of [DPR, DPR * 0.7, DPR * 0.5, DPR * 0.35]) {
  await page.evaluate(`(()=>{ const e = window.__game.engine; e.prFloor = e.prCeil = e.maxPixelRatio = ${pr}; e.requestResize?.(); })()`);
  await page.waitForTimeout(600);
  const ms = await sample();
  const px = await page.evaluate(() => { const c = window.__game.engine.renderer.domElement; return ((c.width * c.height) / 1e6).toFixed(2); });
  console.log(`  scale ${pr.toFixed(2)}  ${px} Mpx    ${ms.toFixed(2)} ms  (${(1000 / ms).toFixed(0)} fps)`);
}
await browser.close();
