// The two seated console framings the console pass is judged on, from one boot.
//   GAME_URL=http://localhost:5301 node tools/cockshot.mjs --dpr 2 --out shots/console/new
// Writes <out>-a.png (helm, pitch -0.42) and <out>-b.png (panned, yaw 0.46 pitch -0.30).
import { chromium } from 'playwright';
import { bootGame } from './boot.mjs';
const args = process.argv.slice(2);
const opt = (k, d) => { const i = args.indexOf('--' + k); return i >= 0 ? args[i + 1] : d; };
const DPR = +opt('dpr', 1), OUT = opt('out', 'shots/console/shot');
const URL = process.env.GAME_URL || 'http://localhost:5173';
const browser = await chromium.launch({
  headless: true,
  args: ['--use-angle=metal', '--enable-gpu', '--ignore-gpu-blocklist',
    '--autoplay-policy=no-user-gesture-required', '--hide-scrollbars'],
});
const page = await browser.newPage({ viewport: { width: +opt('w', 1600), height: +opt('h', 900) }, deviceScaleFactor: DPR });
page.on('pageerror', (e) => console.log('[pageerror]', e.message));
page.on('console', (m) => { if (m.type() === 'error') console.log('[err]', m.text()); });
await page.goto(URL + '/', { waitUntil: 'domcontentloaded' });
await bootGame(page, {
  setup: `(g.mode='walk', g.player.mode='walk', g.pose({kind:'terran',dist:1.5,phase:55,elev:8}),
    g.player.station=g.interior.stations.find(x=>x.id==='seat'),
    g.player.pos.copy(g.player.station.pos), g.player.pos.y=0, g.interact(), 1)`,
  settle: +opt('settle', 3000),
});
const shots = [['a', 0, -0.42], ['b', 0.46, -0.30]];
const only = opt('only', null);
const extra = opt('eval', null);
for (const [tag, yaw, pitch] of shots) {
  if (only && only !== tag) continue;
  await page.evaluate(([y, p, ex]) => {
    const g = window.__game; g.input.keys.add('look'); g.player.freeLook = true;
    g.player.yaw = y; g.player.pitch = p;
    if (ex) (new Function('g', ex))(g);
  }, [yaw, pitch, extra]);
  await page.waitForTimeout(+opt('hold', 600));
  const path = `${OUT}-${tag}.png`;
  await page.screenshot({ path });
  const st = await page.evaluate(() => ({
    fps: +window.__game.engine.fps.toFixed(0), calls: window.__game.engine.drawCalls,
    mode: window.__game.player.mode,
  }));
  console.log(`shot ${path}  fps=${st.fps} calls=${st.calls} mode=${st.mode}`);
}
/* --perf N: hold the last framing and sample the frame rate for N seconds.
   fps swings with whatever else is on the machine, so read the median and
   compare two builds measured back to back, never against a remembered number. */
const PERF = +opt('perf', 0);
if (PERF > 0) {
  const fps = [];
  for (let i = 0; i < PERF * 2; i++) {
    await page.waitForTimeout(500);
    fps.push(await page.evaluate(() => window.__game.engine.fps));
  }
  fps.sort((a, b) => a - b);
  const px = await page.evaluate(() => { const c = window.__game.engine.renderer.domElement; return c.width * c.height / 1e6; });
  console.log(`perf ${URL}: median ${fps[fps.length >> 1].toFixed(0)} fps, min ${fps[0].toFixed(0)}, max ${fps[fps.length - 1].toFixed(0)} at ${px.toFixed(1)} Mpx`);
}
await browser.close();
