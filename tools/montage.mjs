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
const URL = opt('url', (process.env.GAME_URL || 'http://localhost:5173'));
const TAG = opt('tag', 'new');
const ONLY = opt('only', null);
const OUT = 'shots/montage';
fs.mkdirSync(OUT, { recursive: true });

/* The shots. Each is a camera move a viewer can follow, held long enough for
   the wipe to cross the frame. Impressive first: the flight deck with a world
   in the glass, then the habitat walk, then standing on the planet, then the
   ship, then the deep field. */

/* Aim the hull at the current pose target with the star to screen left and
   the planet pitched up into the glass. Runs in the page; shared by the
   deck and habitat shots. Both builds expose the same ship/star/target. */
const DECK_AIM = `(g) => {
  const V = g.ship.absPos.constructor, M4 = g.camera.matrixWorld.constructor;
  const ts = new V().copy(g.star.absPos).sub(g.ship.absPos).normalize();
  const tp = new V().copy(g.target.absPos).sub(g.ship.absPos).normalize();
  let f = tp.clone();
  const r = new V().copy(ts).addScaledVector(f, -ts.dot(f)).normalize().negate();
  let up = new V().crossVectors(r, f).normalize();
  f = new V().copy(f).addScaledVector(up, -0.30).normalize();
  up = new V().crossVectors(r, f).normalize();
  g.ship.quat.setFromRotationMatrix(new M4().lookAt(new V(0, 0, 0), f, up));
}`;

const SHOTS = [
  {
    name: '01-deck', secs: 9,
    /* The flight deck with a world filling the glass. The hull is aimed at
       the planet and pitched down so the planet rides in the upper two thirds
       of the windscreen and the consoles hold the bottom; rolled so the star,
       130 degrees off to one side at this phase, lights it from screen left.
       The walk comes forward off the deck's aft end so the planet is revealed
       past the seat and grows as the glass fills the frame. */
    setup: `
      g.director.stop(); g.setLayer('hud', false);
      g.mode = 'walk'; g.player.mode = 'walk';
      g.pose({ kind: 'terran', dist: 1.35, phase: 50, elev: 8 });
      DECK_AIM(g);
      g.player.pos.set(0.45, 0, -2.0); g.player.yaw = -0.08; g.player.pitch = 0.02;
    `,
    frame: `
      const t = EASE(p);
      g.player.pos.set(LERP(0.45, -0.2, t), 0, LERP(-2.0, -5.0, t));
      g.player.yaw = LERP(-0.08, 0.05, t);
      g.player.pitch = LERP(0.02, 0.10, t);
    `,
  },
  {
    name: '02-habitat', secs: 9,
    /* The habitat, walked forward toward the flight deck so the corridor's
       fittings pass close and the shot ends on the planet through the hatch. */
    setup: `
      g.director.stop(); g.setLayer('hud', false);
      g.mode = 'walk'; g.player.mode = 'walk';
      g.pose({ kind: 'terran', dist: 1.35, phase: 50, elev: 8 });
      DECK_AIM(g);
      g.player.pos.set(0.4, 0, 5.2); g.player.yaw = 0.35; g.player.pitch = -0.06;
    `,
    frame: `
      const t = EASE(p);
      g.player.pos.set(LERP(0.4, -0.15, t), 0, LERP(5.2, 0.4, t));
      g.player.yaw = LERP(0.35, -0.04, t);
      g.player.pitch = LERP(-0.06, 0.04, t);
    `,
  },
  {
    name: '03-orbit', secs: 8,
    /* Mostly lit, so the wipe crosses planet on both sides of the line: at
       phase 74-96 the terminator sat mid-frame and the old half of the wipe
       was the night side, which the old build draws as nothing at all. */
    setup: `
      g.director.stop(); g.setLayer('hud', false);
      g.mode = 'exterior';
      g.pose({ kind: 'terran', dist: 2.1, phase: 52, elev: 10, frame: 1.6 });
    `,
    frame: `
      const t = EASE(p);
      g.pose({ kind: 'terran', dist: LERP(2.1, 1.75, t), phase: LERP(52, 70, t), elev: LERP(10, 4, t), frame: 1.6 });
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
      g.player.pos.set(88, 0, 104); g.player.yaw = Math.atan2(-88, -104); g.player.pitch = -0.02;
    `,
    frame: `
      const t = EASE(p);
      g.player.pos.set(LERP(88, 42, t), 0, LERP(104, 50, t));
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
    name: '06-deep', secs: 8,
    /* The hull against a crescent world with the star just past its limb.
       inspect()'s az/el are hull-local when there is no subject, so the
       camera is derived from where the star and planet actually are: behind
       the ship on the line between them, swung across the shot so the star
       slides past the silhouette. Phase 140 keeps a sliver of lit surface. */
    setup: `
      g.director.stop(); g.setLayer('hud', false); g.inspect({ off: true });
      g.mode = 'exterior';
      g.pose({ kind: 'terran', dist: 3.0, phase: 140, elev: 0 });
      g.inspect({ dist: 1.5, az: 0, el: 6, fov: 40 });
    `,
    frame: `
      const t = EASE(p);
      const V = g.ship.absPos.constructor, Q = g.ship.quat.constructor;
      const inv = new Q().copy(g.ship.quat).invert();
      const ts = new V().copy(g.star.absPos).sub(g.ship.absPos).normalize().applyQuaternion(inv);
      const tp = new V().copy(g.target.absPos).sub(g.ship.absPos).normalize().applyQuaternion(inv);
      const n = new V().copy(ts).multiplyScalar(0.5).add(tp).normalize().negate();
      const a = new V().crossVectors(n, new V(0, 1, 0)).normalize();
      const up = new V().crossVectors(a, n).normalize();
      const d = n.clone().applyQuaternion(new Q().setFromAxisAngle(up, LERP(-0.12, 0.16, t)))
        .applyQuaternion(new Q().setFromAxisAngle(a, LERP(0.10, 0.16, t)));
      g.inspect({ dist: LERP(1.6, 1.3, t), az: Math.atan2(d.x, d.z) * 180 / Math.PI,
        el: Math.asin(Math.max(-1, Math.min(1, d.y))) * 180 / Math.PI, fov: 40 });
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
  // (fn, arg, options): the options are the third argument, or the default
  // 30 s applies and a cold dev server does not boot in time
  await page.waitForFunction(() => {
    const b = document.getElementById('bootStart'); return b && !b.hidden;
  }, null, { timeout: 240000 });
  await page.evaluate(() => document.getElementById('bootStart').click());
  await page.waitForTimeout(800);
  await page.evaluate(() => {
    const hud = document.getElementById('hud'); if (hud) hud.style.display = 'none';
    // the director's title card lives outside #hud and pose() at a new system plays an arrival
    const st = document.createElement('style'); st.textContent = '#cine{display:none!important}'; document.head.appendChild(st);
    for (let i = 0; i < 240; i++) window.__step();
  });
  for (const shot of SHOTS) {
    if (ONLY && !shot.name.includes(ONLY)) continue;
    const seg = `${OUT}/${TAG}-${shot.name}.mp4`;
    await page.evaluate(
      new Function('g', `const DECK_AIM = ${DECK_AIM}; return (async () => {${shot.setup}})()`),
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
  /* Labels as images: this ffmpeg has no drawtext (no freetype), so the two
     captions are rendered once with Pillow and overlaid as PNGs. */
  const mk = (text, file) => execFileSync('python3', ['-c', `
from PIL import Image, ImageDraw, ImageFont
f = ImageFont.truetype('/System/Library/Fonts/Menlo.ttc', ${Math.round(H * 0.028)})
t = ${JSON.stringify(text)}
pad = ${Math.round(H * 0.014)}
w, h = f.getbbox(t)[2] + pad * 2, f.getbbox(t)[3] + pad * 2
im = Image.new('RGBA', (w, h), (0, 0, 0, 120))
ImageDraw.Draw(im).text((pad, pad // 2), t, font=f, fill=(255, 255, 255, 225))
im.save(${JSON.stringify(file)})`]);
  const la = `${OUT}/label-old.png`, lb = `${OUT}/label-new.png`;
  mk('OPUS 5  ·  BEFORE', la);
  mk('FABLE 5.1  ·  AFTER', lb);
  const m = Math.round(W * 0.03), my = Math.round(H * 0.07);
  const parts = [];
  for (const shot of SHOTS) {
    if (ONLY && !shot.name.includes(ONLY)) continue;
    const a = `${OUT}/old-${shot.name}.mp4`, b = `${OUT}/new-${shot.name}.mp4`;
    if (!fs.existsSync(a) || !fs.existsSync(b)) { console.log('missing', shot.name); continue; }
    const out = `${OUT}/cmp-${shot.name}.mp4`;
    const hold = 1.0, dur = shot.secs - 2 * hold;
    /* The wipe: the new frame slides in from the left over dur seconds while
       both keep playing, a hold on each side, a caption in each half and a
       bright line riding the wipe edge. */
    const pre = shot.flip ? '[0:v]hflip[f0];[1:v]hflip[f1];' : '[0:v]null[f0];[1:v]null[f1];';
    const fc = pre +
      `[f0][2:v]overlay=W-w-${m}:H-h-${my}[a];` +
      `[f1][3:v]overlay=${m}:H-h-${my}[b];` +
      `[a][b]xfade=transition=wiperight:duration=${dur.toFixed(2)}:offset=${hold.toFixed(2)}[x];` +
      `color=c=white@0.9:s=4x${H}:d=${shot.secs}[ln];` +
      `[x][ln]overlay=x='if(between(t,${hold},${(hold + dur).toFixed(2)}), W*(t-${hold})/${dur.toFixed(2)}, -10)':y=0[v]`;
    execFileSync('ffmpeg', ['-hide_banner', '-loglevel', 'error', '-y', '-i', a, '-i', b,
      '-loop', '1', '-t', String(shot.secs), '-i', la, '-loop', '1', '-t', String(shot.secs), '-i', lb,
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
