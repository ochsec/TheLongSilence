/* A/B the landed scene's tonal range: land once, apply each variant's patch,
 * screenshot, and hand the set to levels.mjs.
 *
 *   node tools/gndlevels.mjs [--kind desert] [--out shots/levels]
 *
 * Variants are JS run against `g` after each frame's surface update, so they
 * can rescale uniforms the update rewrites every frame (the key, the sky fill)
 * as well as post settings that persist. The camera is the hero vista pose,
 * the sun pinned at the hero elevation, so the numbers compare across runs.
 */
import { chromium } from 'playwright';
import { execFileSync } from 'node:child_process';
import { mkdirSync } from 'node:fs';
import { bootGame } from './boot.mjs';

const args = process.argv.slice(2);
const opt = (k, d) => { const i = args.indexOf('--' + k); return i >= 0 ? args[i + 1] : d; };
const KIND = opt('kind', 'desert');
const OUT = opt('out', 'shots/levels');
mkdirSync(OUT, { recursive: true });

const SETS = {
  haze: [
    ['base', ''],
    ['inscatter-0.5', 'for (const k of ["uInsR","uInsM","uInsD"]) g.surface.U[k].value.multiplyScalar(0.5);'],
    ['dust-0.3', 'g.surface.U.uInsD.value.multiplyScalar(0.3); g.surface.U.uExtD.value.multiplyScalar(0.3);'],
    ['both', 'for (const k of ["uInsR","uInsM"]) g.surface.U[k].value.multiplyScalar(0.5); g.surface.U.uInsD.value.multiplyScalar(0.3); g.surface.U.uExtD.value.multiplyScalar(0.3);'],
  ],
};
const VARIANTS = SETS[opt('set', '')] || [
  ['base', ''],
  ['sky-fill-0.6', 'g.surface.U.uSkyColor.value.multiplyScalar(0.6); g.surface.U.uGndColor.value.multiplyScalar(0.75);'],
  ['key-1.3', 'g.surface.U.uSunColor.value.multiplyScalar(1.3);'],
  ['both', 'g.surface.U.uSkyColor.value.multiplyScalar(0.6); g.surface.U.uGndColor.value.multiplyScalar(0.75); g.surface.U.uSunColor.value.multiplyScalar(1.3);'],
];

const browser = await chromium.launch({
  headless: true,
  args: ['--use-angle=metal', '--enable-gpu', '--ignore-gpu-blocklist',
    '--autoplay-policy=no-user-gesture-required', '--hide-scrollbars'],
});
const page = await browser.newPage({ viewport: { width: 1600, height: 900 }, deviceScaleFactor: 1 });
page.on('pageerror', (e) => console.log('[pageerror]', e.message));
await page.goto((process.env.GAME_URL || (process.env.GAME_URL || 'http://localhost:5173')) + '/', { waitUntil: 'domcontentloaded' });
await bootGame(page, {
  setup: `(()=>{ const g = window.__game;
    g.director.stop(); g.inspect({off:true}); if (g.landed) g.liftOff({now:true});
    g.mode='exterior';
    g.pose({kind:${JSON.stringify(KIND)}, dist:1.6, phase:70, elev:8});
    g.land(g.target, {now:true}); g.director.stop();
    g.setSunElevation(0.34);
    const T = g.landed.t;
    Object.defineProperty(g.landed, 't', { get:()=>T, set:()=>{}, configurable:true });
    g.setLayer('hud', false);
    g.disembark();
    g.player.pos.set(120,0,190); g.player.yaw = 2.30; g.player.pitch = -0.05;
    // a hook the variants patch: runs after every surface update
    g.__post = () => {};
    const u0 = g.surface.update.bind(g.surface);
    g.surface.update = (dt, ctx) => { u0(dt, ctx); g.__post(); };
    return g.landed.body.name; })()`,
  settle: 3500,
});
const files = [];
for (const [name, js] of VARIANTS) {
  await page.evaluate(`(()=>{ const g = window.__game; g.__post = () => { ${js} }; })()`);
  await page.waitForTimeout(1800);   // let the adaptation settle
  const f = `${OUT}/${KIND}-${name}.png`;
  await page.screenshot({ path: f });
  files.push(f);
}
await browser.close();
console.log(execFileSync('node', ['tools/levels.mjs', ...files]).toString());
