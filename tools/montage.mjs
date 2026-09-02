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

/* The shots.

   Every one of them is *played*, not posed: the drive() of each shot feeds
   held keys and mouse deltas into the game's own Input each frame, the same
   way a hand would, and the player/ship respond through their real movement,
   collision and flight models. Camera moves that lerp a position through the
   scene clip through seats and trees and read as a rail; a walked one cannot,
   because _tryMove will not let the player into a locker. Both builds get the
   identical key/mouse stream at the identical fixed step, which is what keeps
   the halves of the wipe aligned.

   Conventions: dx>0 turns the head right, dy>0 pitches it down (Player.look).
   At the helm the same deltas go to the flight stick instead. */
/* Aim the hull at the current pose target with the star to screen left and
   the planet pitched up into the glass. Runs in the page; shared by the
   deck and habitat shots. Both builds expose the same ship/star/target. */
const DECK_AIM = `(g, tilt = 0.30) => {
  const V = g.ship.absPos.constructor, M4 = g.camera.matrixWorld.constructor;
  const ts = new V().copy(g.star.absPos).sub(g.ship.absPos).normalize();
  const tp = new V().copy(g.target.absPos).sub(g.ship.absPos).normalize();
  let f = tp.clone();
  const r = new V().copy(ts).addScaledVector(f, -ts.dot(f)).normalize().negate();
  let up = new V().crossVectors(r, f).normalize();
  f = new V().copy(f).addScaledVector(up, -tilt).normalize();
  up = new V().crossVectors(r, f).normalize();
  g.ship.quat.setFromRotationMatrix(new M4().lookAt(new V(0, 0, 0), f, up));
}`;

const SHOTS = [
  {
    name: '01-deck', secs: 9,
    /* Walk forward out of the corridor onto the flight deck with a world
       filling the glass; stop short of the seat and look up into it. */
    setup: `
      g.director.stop(); g.setLayer('hud', false);
      g.mode = 'walk'; g.player.mode = 'walk';
      g.pose({ kind: 'terran', dist: 1.35, phase: 50, elev: 8 });
      DECK_AIM(g);
      g.player.pos.set(0.0, 0, -0.90); g.player.yaw = 0.0; g.player.pitch = 0.0;
    `,
    /* Walkability (probe of _blocked/_halfWidthAt): the corridor is free for
       x in [-0.75, 0.6]; the deck is open at z -4.0 and blocked across the
       middle from z -4.5 forward by the seat (x 0.62, z -4.72) and console.
       So: 3 m forward to z -4.0, a short side-step to port so the glass is
       ahead rather than the seat back, stop, and lift the eyes. */
    drive: `
      if (i > 8 && i < 62) K.hold('thrUp');
      if (i > 30 && i < 42) K.hold('yawL');           // 0.7 m to port
      if (i > 8 && i < 62) K.mouse(Math.sin(i * 0.09) * 1.4, Math.cos(i * 0.07) * 0.4);
      if (i >= 70 && i < 130) K.mouse(0.5, -1.5);      // eyes up into the glass
      if (i >= 150 && i < 200) K.mouse(-1.2, 0.0);     // and a slow look to port
    `,
  },
  {
    name: '02-habitat', secs: 9,
    /* Walk the habitat forward from its aft end, looking left along the
       lockers, right past the porthole, and ahead to the deck. */
    setup: `
      g.director.stop(); g.setLayer('hud', false);
      g.mode = 'walk'; g.player.mode = 'walk';
      g.pose({ kind: 'terran', dist: 1.35, phase: 50, elev: 8 });
      DECK_AIM(g);
      // the port lane: the only way past the table and the crates is x in
      // [-1.35, -1.2] between z 1.5 and 3.5 (walkability probe), and the aft
      // starboard corner is the cargo net
      g.player.pos.set(-1.28, 0, 6.20); g.player.yaw = 0.0; g.player.pitch = -0.04;
    `,
    /* Walking follows the look, so the head turns happen standing still:
       down the port lane past the lockers and the table, stop short of the
       corridor, look right across the habitat and back ahead to the deck. */
    drive: `
      if (i > 6 && i < 50) K.hold('thrUp');                       // 2.5 m to z 3.9
      if (i >= 58 && i < 110) K.mouse(6.2, 0.4);       // right, across the habitat
      if (i >= 122 && i < 174) K.mouse(-6.2, -0.4);    // and back to dead ahead
      if (i >= 182 && i < 206) K.hold('thrUp');        // on down the lane to z 2.3
      if (i >= 182 && i < 206) K.mouse(Math.sin(i * 0.11) * 0.5, 0.0);
      // the bulkhead face is dead ahead from the lane; the corridor opening
      // and the deck beyond it are to the right of it
      if (i >= 212 && i < 250) K.mouse(4.2, -0.3);
    `,
  },
  {
    name: '03-helm', secs: 9,
    /* Take the helm and fly: sit, then swing the nose so the world crosses
       the canopy while the throttle comes up. The hands follow the stick and
       the RCS answers the turn. */
    setup: `
      g.director.stop(); g.setLayer('hud', false);
      g.mode = 'walk'; g.player.mode = 'walk';
      g.pose({ kind: 'terran', dist: 1.6, phase: 55, elev: 8 });
      DECK_AIM(g, 0.10);   // lower in the glass: the console has to stay in frame
      const st = g.interior.stations.find((x) => x.id === 'seat');
      g.player.pos.set(st.pos.x + 0.05, 0, st.pos.z + 0.55); g.player.yaw = 0.0; g.player.pitch = -0.05;
      // the station in reach is resolved during update, so step once before
      // pressing E or interact() finds nothing and the player walks instead
      window.__step();
      g.interact();
    `,
    drive: `
      // a gentle turn to starboard: the world crosses the glass and stays in it
      if (i > 30 && i < 170) K.mouse(1.5, 0.0);
      if (i > 60 && i < 200) K.hold('thrUp');
      if (i > 170 && i < 250) K.mouse(-0.9, -0.25);
    `,
  },
  {
    name: '04-landed', secs: 9,
    /* On the ground: step off toward the landing site across open ground,
       looking around as you go. The route runs over open savannah, not
       through the trees. */
    setup: `
      g.director.stop(); g.setLayer('hud', false);
      g.mode = 'exterior';
      g.pose({ kind: 'terran', dist: 1.6, phase: 70, elev: 8 });
      await g.land(g.target, { now: true }); g.director.stop();
      g.setSunElevation(0.30);
      const T = g.landed.t;
      Object.defineProperty(g.landed, 't', { get: () => T, set: () => {}, configurable: true });
      g.disembark();
      // 78 m aft of the ship on open grass, walking up to it: the hull grows
      // from a shape between the trees to a wall of plating and gear
      g.player.pos.set(2.0, 0, 78); g.player.yaw = 0.0; g.player.pitch = 0.04;
    `,
    drive: `
      if (i > 5 && i < 215) K.hold('thrUp');           // stop short of the tree at z 64
      if (i > 5 && i < 215) K.mouse(Math.sin(i * 0.05) * 1.2, Math.cos(i * 0.06) * 0.4);
      if (i > 150 && i < 230) K.mouse(0.0, -0.9);   // eyes up as the hull fills the frame
    `,
  },
  {
    name: '05-flyby', secs: 8,
    /* Flying, seen from a camera riding just off the sunlit flank: throttle
       up, roll and yaw across a lit world. The camera is fixed to the hull
       (inspect with no subject is hull-local), so every puff, ember and
       tumbling shard the manoeuvre produces is in frame and the hull is lit. */
    setup: `
      g.director.stop(); g.setLayer('hud', false); g.inspect({ off: true });
      g.mode = 'exterior';
      g.pose({ kind: 'terran', dist: 2.6, phase: 118, elev: 6 });
      const V = g.ship.absPos.constructor, Q = g.ship.quat.constructor;
      const ts = new V().copy(g.star.absPos).sub(g.ship.absPos).normalize()
        .applyQuaternion(new Q().copy(g.ship.quat).invert());
      const d = new V().copy(ts).multiplyScalar(0.6).add(new V(0.5, 0.3, -0.6)).normalize();
      g.inspect({ dist: 1.35, az: Math.atan2(d.x, d.z) * 180 / Math.PI,
        el: Math.asin(Math.max(-1, Math.min(1, d.y))) * 180 / Math.PI, fov: 40 });
      g.ship.throttle = 0.25;
    `,
    drive: `
      K.hold('thrUp');
      if (i > 15 && i < 200) K.hold('rollL');
      if (i > 15 && i < 210) K.mouse(4.5, -0.6);
    `,
  },
  {
    name: '06-crescent', secs: 8,
    /* Chase view toward a crescent with the star past its limb; a slow yaw
       walks the star behind the silhouette and out the other side. */
    setup: `
      g.director.stop(); g.setLayer('hud', false); g.inspect({ off: true });
      g.mode = 'exterior';
      g.pose({ kind: 'terran', dist: 3.0, phase: 140, elev: 0 });
      const V = g.ship.absPos.constructor;
      const ts = new V().copy(g.star.absPos).sub(g.ship.absPos).normalize();
      const tp = new V().copy(g.target.absPos).sub(g.ship.absPos).normalize();
      const f = new V().copy(ts).multiplyScalar(0.55).add(tp).normalize();
      g.ship.quat.setFromUnitVectors(new V(0, 0, -1), f);
      // close on the port flank, a little below and behind: the hull is a
      // silhouette full of equipment against the star and the crescent
      g.inspect({ dist: 1.0, az: 150, el: -8, fov: 38 });
    `,
    /* The camera is derived every frame from where the star and the crescent
       actually are in hull space: behind the ship on the line toward them,
       swung to one side so the disc clears the silhouette, close enough that
       the hull's equipment reads against it. The ship yaws under real input
       meanwhile, so the star slides across behind the hull. */
    drive: `
      const V = g.ship.absPos.constructor, Q = g.ship.quat.constructor;
      const inv = new Q().copy(g.ship.quat).invert();
      const ts = new V().copy(g.star.absPos).sub(g.ship.absPos).normalize().applyQuaternion(inv);
      const tp = new V().copy(g.target.absPos).sub(g.ship.absPos).normalize().applyQuaternion(inv);
      const bk = new V().copy(ts).multiplyScalar(0.6).add(tp).normalize().negate();
      const a = new V().crossVectors(bk, new V(0, 1, 0)).normalize();
      const up = new V().crossVectors(a, bk).normalize();
      const d = bk.clone().applyQuaternion(new Q().setFromAxisAngle(up, 0.30))
        .applyQuaternion(new Q().setFromAxisAngle(a, -0.12));
      g.inspect({ dist: 1.0, az: Math.atan2(d.x, d.z) * 180 / Math.PI,
        el: Math.asin(Math.max(-1, Math.min(1, d.y))) * 180 / Math.PI, fov: 38 });
      // turn to port: the star walks behind the hull and out the other side
      if (i > 10) K.mouse(-1.1, 0.0);
      if (i > 40 && i < 160) K.hold('thrUp');
    `,
  },
];

/* trace: play a shot's drive without recording and print where the player
   actually is every half second. A walk that is blocked by a crate shows up
   here as a position that stops changing; it does not show up in three
   frames pulled from the clip. Run it before recording any walked shot. */
async function trace() {
  const browser = await chromium.launch({ headless: true,
    args: ['--use-angle=metal', '--enable-gpu', '--ignore-gpu-blocklist', '--hide-scrollbars'] });
  const page = await browser.newPage({ viewport: { width: 800, height: 450 }, deviceScaleFactor: 1 });
  await page.goto(`${URL}/?record=${FPS}`, { waitUntil: 'domcontentloaded' });
  await page.waitForFunction(() => { const b = document.getElementById('bootStart'); return b && !b.hidden; }, null, { timeout: 240000 });
  await page.evaluate(() => document.getElementById('bootStart').click());
  await page.waitForTimeout(800);
  await page.evaluate(() => { for (let i = 0; i < 240; i++) window.__step(); });
  for (const shot of SHOTS) {
    if (ONLY && !shot.name.includes(ONLY)) continue;
    await page.evaluate(new Function('g', `const DECK_AIM = ${DECK_AIM}; return (async () => {${shot.setup}})()`),
      await page.evaluateHandle(() => window.__game));
    await page.evaluate(() => { for (let i = 0; i < 90; i++) window.__step(); });
    const n = Math.round(shot.secs * FPS);
    console.log(shot.name);
    for (let i = 0; i < n; i++) {
      const row = await page.evaluate(([src, i, n]) => {
        const g = window.__game, inp = g.input;
        inp.keys.clear();
        const K = { hold: (a) => inp.keys.add(a), tap: (c) => inp.pressed.add('code:' + c),
          mouse: (dx, dy) => { inp._mdx += dx; inp._mdy += dy; } };
        new Function('g', 'i', 'n', 'K', src)(g, i, n, K);
        window.__step();
        const p = g.player.pos;
        return `t=${(i / 30).toFixed(1)} pos=(${p.x.toFixed(2)}, ${p.z.toFixed(2)}) yaw=${g.player.yaw.toFixed(2)} pitch=${g.player.pitch.toFixed(2)} mode=${g.player.mode} keys=${[...inp.keys].join('+')}`;
      }, [shot.drive, i, n]);
      if (i % 15 === 0) console.log('  ' + row);
    }
  }
  await browser.close();
}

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
      await page.evaluate(([src, i, n]) => {
        const g = window.__game;
        const inp = g.input;
        // keys are re-asserted every frame: whatever drive() does not hold is up
        inp.keys.clear();
        const K = {
          hold: (a) => inp.keys.add(a),
          tap: (code) => inp.pressed.add('code:' + code),
          mouse: (dx, dy) => { inp._mdx += dx; inp._mdy += dy; },
        };
        // eslint-disable-next-line no-new-func
        new Function('g', 'i', 'n', 'K', src)(g, i, n, K);
        window.__step();
      }, [shot.drive, i, n]);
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
    const hold = 0.8, dur = 1.4;
    /* The wipe: the new frame slides in from the left over dur seconds while
       both keep playing (an upscaler-demo wipe: fast, early, then the new
       build plays out), a caption in each half and a line riding the edge. */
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
else if (cmd === 'trace') await trace();
else if (cmd === 'compose') compose();
else console.log('usage: montage.mjs record|compose');
