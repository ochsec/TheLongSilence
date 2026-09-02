// Before/after montage: the same scripted camera moves recorded against two
// builds, then wiped from one to the other on screen.
//
//   node tools/montage.mjs record --url http://localhost:5174 --tag old
//   node tools/montage.mjs record --url http://localhost:5173 --tag new
//   node tools/montage.mjs compose            # -> shots/montage/montage.mp4
//
// Recording runs the game in ?record=N mode (one fixed step per frame, see
// tools/capture.mjs) so both builds produce identical motion regardless of how
// long a frame takes to grab. The shot list uses only the game API that both
// builds share: pose, inspect, land, the player's position and look.
//
// Composition is ffmpeg: each shot is `old` wiped to `new` with xfade over most
// of its length — the line travels across while both continue to play, which
// is the comparison format everyone knows from upscaler demos — with a label
// in each half, and the shots are concatenated.
import { chromium } from 'playwright';
import { spawn, execFileSync } from 'node:child_process';
import { once } from 'node:events';
import fs from 'node:fs';

const args = process.argv.slice(2);
const cmd = args[0];
const opt = (k, d) => { const i = args.indexOf('--' + k); return i >= 0 ? args[i + 1] : d; };
const FPS = +opt('fps', 30), W = +opt('w', 1600), H = +opt('h', 900);
const URL = opt('url', 'http://localhost:5173');
const TAG = opt('tag', 'new');
const ONLY = opt('only', null);
const OUT = 'shots/montage';
fs.mkdirSync(OUT, { recursive: true });

/* The shots. Each is a camera move a viewer can follow, held long enough for
   the wipe to cross the frame. Impressive first: the flight deck with a world
   in the glass, then the habitat walk, then standing on the planet, then the
   ship, then the deep field. */
const SHOTS = [
  {
    name: '01-deck', secs: 9,
    setup: `
      g.director.stop(); g.setLayer('hud', false);
      g.mode = 'walk'; g.player.mode = 'walk';
      g.pose({ kind: 'terran', dist: 2.3, phase: 62, elev: 8 });
      g.player.pos.set(0.55, 0, -3.0); g.player.yaw = -0.35; g.player.pitch = 0.04;
    `,
    frame: `
      const t = EASE(p);
      g.player.pos.set(LERP(0.55, -0.35, t), 0, LERP(-3.0, -4.9, t));
      g.player.yaw = LERP(-0.35, 0.22, t);
      g.player.pitch = LERP(0.04, -0.02, t);
    `,
  },
  {
    name: '02-habitat', secs: 9,
    setup: `
      g.director.stop(); g.setLayer('hud', false);
      g.mode = 'walk'; g.player.mode = 'walk';
      g.pose({ kind: 'terran', dist: 4.0, phase: 40, elev: 8 });
      g.player.pos.set(-0.2, 0, 0.6); g.player.yaw = Math.PI - 0.3; g.player.pitch = -0.08;
    `,
    frame: `
      const t = EASE(p);
      g.player.pos.set(LERP(-0.2, 0.35, t), 0, LERP(0.6, 4.6, t));
      g.player.yaw = LERP(Math.PI - 0.3, Math.PI + 0.55, t);
      g.player.pitch = LERP(-0.08, 0.06, t);
    `,
  },
  {
    name: '03-orbit', secs: 8,
    setup: `
      g.director.stop(); g.setLayer('hud', false);
      g.mode = 'exterior';
      g.pose({ kind: 'terran', dist: 2.1, phase: 74, elev: 10, frame: 1.6 });
    `,
    frame: `
      const t = EASE(p);
      g.pose({ kind: 'terran', dist: LERP(2.1, 1.75, t), phase: LERP(74, 96, t), elev: LERP(10, 4, t), frame: 1.6 });
    `,
  },
  {
    name: '04-landed', secs: 9,
    setup: `
      g.director.stop(); g.setLayer('hud', false);
      g.mode = 'exterior';
      g.pose({ kind: 'terran', dist: 1.6, phase: 70, elev: 8 });
      await g.land(g.target, { now: true }); g.director.stop();
      g.setSunElevation(0.30);
      const T = g.landed.t;
      Object.defineProperty(g.landed, 't', { get: () => T, set: () => {}, configurable: true });
      g.disembark();
      g.player.pos.set(150, 0, 170); g.player.yaw = Math.atan2(-150, -170); g.player.pitch = -0.04;
    `,
    frame: `
      const t = EASE(p);
      g.player.pos.set(LERP(150, 95, t), 0, LERP(170, 118, t));
      g.player.yaw = Math.atan2(-g.player.pos.x, -g.player.pos.z) + LERP(-0.25, 0.20, t);
      g.player.pitch = LERP(-0.04, 0.02, t);
    `,
  },
  {
    name: '05-ship', secs: 8,
    setup: `
      g.director.stop(); g.setLayer('hud', false);
      if (g.landed) g.liftOff({ now: true });
      g.mode = 'exterior';
      g.pose({ kind: 'terran', dist: 7.0, phase: 84, elev: 8 });
      g.inspect({ dist: 1.5, az: 200, el: 12, fov: 30 });
    `,
    frame: `
      const t = EASE(p);
      g.inspect({ dist: LERP(1.5, 1.15, t), az: LERP(200, 240, t), el: LERP(12, 18, t), fov: 30 });
    `,
  },
  {
    name: '06-deep', secs: 7,
    setup: `
      g.director.stop(); g.setLayer('hud', false); g.inspect({ off: true });
      g.mode = 'exterior';
      g.pose({ bodyRef: g.bodies[0], dist: 60, phase: 150, elev: 20 });
      g.inspect({ dist: 2.2, az: 140, el: 10, fov: 42 });
    `,
    frame: `
      const t = EASE(p);
      g.inspect({ dist: LERP(2.2, 1.6, t), az: LERP(140, 175, t), el: LERP(10, 4, t), fov: 42 });
    `,
  },
];

async function record() {
  const browser = await chromium.launch({
    headless: true,
    args: ['--use-angle=metal', '--enable-gpu', '--ignore-gpu-blocklist',
      '--autoplay-policy=no-user-gesture-required', '--hide-scrollbars'],
  });
  const page = await browser.newPage({ viewport: { width: W, height: H }, deviceScaleFactor: 1 });
  page.on('pageerror', (e) => console.log('[pageerror]', e.message));
  await page.goto(`${URL}/?record=${FPS}`, { waitUntil: 'domcontentloaded' });
  await page.waitForFunction(() => {
    const b = document.getElementById('bootStart'); return b && !b.hidden;
  }, { timeout: 180000 });
  await page.evaluate(() => document.getElementById('bootStart').click());
  await page.waitForTimeout(800);
  await page.evaluate(() => {
    const hud = document.getElementById('hud'); if (hud) hud.style.display = 'none';
    for (let i = 0; i < 240; i++) window.__step();
  });
  for (const shot of SHOTS) {
    if (ONLY && !shot.name.includes(ONLY)) continue;
    const seg = `${OUT}/${TAG}-${shot.name}.mp4`;
    await page.evaluate(
      new Function('g', `return (async () => {${shot.setup}})()`),
      await page.evaluateHandle(() => window.__game));
    // let the set-up settle: exposure, placement, any staged transition
    await page.evaluate(() => { for (let i = 0; i < 90; i++) window.__step(); });
    const ff = spawn('ffmpeg', ['-hide_banner', '-loglevel', 'error', '-y',
      '-f', 'image2pipe', '-framerate', String(FPS), '-i', '-',
      '-c:v', 'libx264', '-preset', 'medium', '-crf', '16', '-pix_fmt', 'yuv420p',
      '-movflags', '+faststart', seg], { stdio: ['pipe', 'inherit', 'inherit'] });
    const n = Math.round(shot.secs * FPS);
    const t0 = Date.now();
    for (let i = 0; i < n; i++) {
      await page.evaluate(([src, p]) => {
        const g = window.__game;
        const EASE = (t) => t * t * (3 - 2 * t);
        const LERP = (a, b, t) => a + (b - a) * t;
        // eslint-disable-next-line no-new-func
        new Function('g', 'p', 'EASE', 'LERP', src)(g, p, EASE, LERP);
        window.__step();
      }, [shot.frame, i / Math.max(1, n - 1)]);
      const buf = await page.screenshot({ type: 'jpeg', quality: 97 });
      if (!ff.stdin.write(buf)) await once(ff.stdin, 'drain');
    }
    ff.stdin.end();
    await once(ff, 'close');
    console.log(`${TAG} ${shot.name.padEnd(12)} ${n}f  ${((Date.now() - t0) / 1000).toFixed(0)}s`);
  }
  await browser.close();
}

function compose() {
  const font = '/System/Library/Fonts/Menlo.ttc';
  const label = (text, x) =>
    `drawtext=fontfile='${font}':text='${text}':fontcolor=white@0.85:fontsize=${Math.round(H * 0.026)}` +
    `:x=${x}:y=h-${Math.round(H * 0.08)}:box=1:boxcolor=black@0.45:boxborderw=${Math.round(H * 0.012)}`;
  const parts = [];
  for (const shot of SHOTS) {
    const a = `${OUT}/old-${shot.name}.mp4`, b = `${OUT}/new-${shot.name}.mp4`;
    if (!fs.existsSync(a) || !fs.existsSync(b)) { console.log('missing', shot.name); continue; }
    const out = `${OUT}/cmp-${shot.name}.mp4`;
    const hold = 1.0, dur = shot.secs - 2 * hold;
    /* The wipe: the new frame slides in from the left over `dur` seconds while
       both keep playing, with a hold on each side; the label under each half
       names the build. A 3 px bright line rides the wipe edge. */
    const fc =
      `[0:v]${label('OPUS 5 · BEFORE', `w-tw-${Math.round(W * 0.03)}`)}[a];` +
      `[1:v]${label('FABLE 5.1 · AFTER', `${Math.round(W * 0.03)}`)}[b];` +
      `[a][b]xfade=transition=wipeleft:duration=${dur.toFixed(2)}:offset=${hold.toFixed(2)}[x];` +
      `color=c=white@0.9:s=4x${H}:d=${shot.secs}[ln];` +
      `[x][ln]overlay=x='if(between(t,${hold},${(hold + dur).toFixed(2)}), W*(t-${hold})/${dur.toFixed(2)}, -10)':y=0[v]`;
    execFileSync('ffmpeg', ['-hide_banner', '-loglevel', 'error', '-y', '-i', a, '-i', b,
      '-filter_complex', fc, '-map', '[v]', '-c:v', 'libx264', '-crf', '16', '-pix_fmt', 'yuv420p', out]);
    parts.push(out);
    console.log('composed', shot.name);
  }
  fs.writeFileSync(`${OUT}/list.txt`, parts.map((p) => `file '${p.replace(OUT + '/', '')}'`).join('\n'));
  execFileSync('ffmpeg', ['-hide_banner', '-loglevel', 'error', '-y', '-f', 'concat', '-safe', '0',
    '-i', `${OUT}/list.txt`, '-c', 'copy', `${OUT}/montage.mp4`]);
  console.log(`${OUT}/montage.mp4`);
}

if (cmd === 'record') await record();
else if (cmd === 'compose') compose();
else console.log('usage: montage.mjs record|compose');
