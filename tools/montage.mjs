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

/* ---- the hand ----------------------------------------------------------
   Everything below is *played*. Inputs come from a small model of a person
   at a mouse and keyboard rather than from constant deltas: a look target is
   pursued with hand inertia (velocity smoothing), so a turn eases in and out
   and overshoots a little; a low-frequency drift and a fine tremor sit under
   every hold; throttle, roll and stick inputs ride smoothstep envelopes. It
   is deterministic (sines of the frame clock, no Math.random), which is what
   keeps the two builds aligned across a wipe. Runs inside the page. */
const HAND = `(g, i, n, K) => {
  const H = window.__hand && window.__hand.n === n && window.__hand.i === i - 1
    ? window.__hand : (window.__hand = { vx: 0, vy: 0, n, i });
  H.i = i; H.n = n;
  const t = i / 30;
  const wrap = (a) => { while (a > Math.PI) a -= Math.PI * 2; while (a < -Math.PI) a += Math.PI * 2; return a; };
  // drift: the head is never still; tremor: the hand is never still
  const drift = (k) => Math.sin(t * 0.61 + k) * 0.5 + Math.sin(t * 1.37 + k * 2.1) * 0.3 + Math.sin(t * 2.9 + k * 0.7) * 0.2;
  const trem = (k) => (Math.sin(t * 23.0 + k) + Math.sin(t * 37.0 + k * 1.7) * 0.6) * 0.35;
  K.env = (a, b, r = 14) => {
    const up = Math.min(1, Math.max(0, (i - a) / r)), dn = Math.min(1, Math.max(0, (b - i) / r));
    const ss = (x) => x * x * (3 - 2 * x);
    return ss(up) * ss(dn);
  };
  // pursue a head target in radians (yaw, pitch) with inertia; px/frame capped
  K.lookTo = (Y, P, gain = 0.09, vmax = 18, wander = 1.0) => {
    const ey = wrap(Y + drift(1.0) * 0.06 * wander - g.player.yaw);
    const ep = (P + drift(4.0) * 0.03 * wander) - g.player.pitch;
    const dx = -ey / 0.0024 * gain, dy = -ep / 0.0024 * gain;
    H.vx += (dx - H.vx) * 0.22; H.vy += (dy - H.vy) * 0.22;
    const cl = (v) => Math.max(-vmax, Math.min(vmax, v));
    K.mouse(cl(H.vx) + trem(0.3) * wander, cl(H.vy) + trem(2.1) * 0.6 * wander);
  };
  // a stick input, as the same hand: envelope-shaped, with tremor on top
  K.stick = (dx, dy, k = 1.0) => K.mouse(dx * k + trem(0.5) * 0.8 * k, dy * k + trem(3.3) * 0.5 * k);
  K.walk = (on = true) => { if (on) K.hold('thrUp'); };
  K.at = (f) => i === f;
  K.drift = drift;
}`;

/* ---- the comparison shots: old build wiped to new -------------------
   Order is the argument: a beat in the seat, then the ground inside five
   seconds, the vista as its own wipe, then the ship and space, then the
   rest. Each shot may set its own wipe timing (hold, wipe). */
const VISTA_UP = `
      g.mode = 'exterior';
      g.pose({ kind: 'terran', dist: 1.6, phase: 70, elev: 8 });
      await g.land(g.target, { now: true }); g.director.stop();
      g.setSunElevation(0.26);
      const T = g.landed.t;
      Object.defineProperty(g.landed, 't', { get: () => T, set: () => {}, configurable: true });
      g.disembark();`;
const HAB_OPEN = `
      g.director.stop(); g.setLayer('hud', false);
      g.mode = 'walk'; g.player.mode = 'walk';
      g.pose({ kind: 'terran', dist: 1.35, phase: 50, elev: 8 });
      DECK_AIM(g);
      // the open floor aft of the table: more than a metre from every wall
      g.player.pos.set(0.35, 0, 6.30); g.player.yaw = 0.0; g.player.pitch = -0.04;`;
const SHOTS = [
  {
    name: '01-seat', secs: 5, hold: 1.9, wipe: 1.0,
    /* Standing at the seat: E, the cockpit takes the player; the wipe waits
       until both builds are seated, because the sit itself swings the camera
       round the chair and the two swings do not match. */
    setup: `
      g.director.stop(); g.setLayer('hud', false);
      g.mode = 'walk'; g.player.mode = 'walk';
      g.pose({ kind: 'terran', dist: 1.5, phase: 55, elev: 8 });
      DECK_AIM(g, 0.12);
      g.player.pos.set(0.05, 0, -4.20); g.player.yaw = -0.42; g.player.pitch = -0.14;
    `,
    drive: `
      if (K.at(3)) K.tap('KeyE');
      K.stick(0.6 * K.env(80, 150, 20), 0.3 * K.env(90, 150, 20), i > 70 ? 1 : 0);
    `,
  },
  {
    name: '02-descent', secs: 13, solo: true, hud: true, trimWhite: true,
    /* L: the descent, as the game plays it, on its own. */
    setup: `
      g.director.stop(); g.setLayer('hud', true); g.inspect({ off: true });
      g.mode = 'exterior';
      g.pose({ kind: 'terran', dist: 1.5, phase: 70, elev: 8 });
    `,
    drive: `
      if (K.at(6)) K.tap('KeyL');
    `,
  },
  {
    name: '03-vista', secs: 8,
    setup: `
      g.director.stop(); g.setLayer('hud', false);${VISTA_UP}
      g.player.pos.set(71.9, 0, -151.4); g.player.yaw = -0.443; g.player.pitch = 0.02;
    `,
    drive: `
      if (i > 4) K.walk();
      let Y = -0.443 + Math.sin(i * 0.025) * 0.10, P = 0.03;
      if (i > 110 && i < 170) { Y += 0.30; P = 0.20; }
      K.lookTo(Y, P, 0.08);
    `,
  },
  {
    name: '04-landed', secs: 8,
    setup: `
      g.director.stop(); g.setLayer('hud', false);
      g.mode = 'exterior';
      g.pose({ kind: 'terran', dist: 1.6, phase: 70, elev: 8 });
      await g.land(g.target, { now: true }); g.director.stop();
      g.setSunElevation(0.30);
      const T = g.landed.t;
      Object.defineProperty(g.landed, 't', { get: () => T, set: () => {}, configurable: true });
      g.disembark();
      g.player.pos.set(2.0, 0, 78); g.player.yaw = 0.0; g.player.pitch = 0.04;
    `,
    drive: `
      if (i > 5 && i < 215) K.walk();
      const up = 0.04 + 0.20 * K.env(140, 400, 40);
      K.lookTo(0.0 + Math.sin(i * 0.03) * 0.10, up, 0.08);
    `,
  },
  {
    name: '05-flight', secs: 10,
    setup: `
      g.director.stop(); g.setLayer('hud', false); g.inspect({ off: true });
      g.mode = 'exterior';
      g.pose({ kind: 'terran', dist: 2.4, phase: 60, elev: 6 });
      const V = g.ship.absPos.constructor;
      const tp = new V().copy(g.target.absPos).sub(g.ship.absPos).normalize();
      const M4 = g.camera.matrixWorld.constructor;
      const f = tp.clone().applyAxisAngle(new V(0, 1, 0), 0.55);
      g.ship.quat.setFromRotationMatrix(new M4().lookAt(new V(0, 0, 0), f, new V(0, 1, 0)));
    `,
    drive: `
      if (i > 5 && i < 275) K.hold('thrUp');
      if (i > 40 && i < 150) K.hold('rollR');
      K.stick(-3.2 * K.env(30, 190, 24), -0.9 * K.env(110, 210, 20));
      K.stick(-1.0 * K.env(220, 300, 20), 1.6 * K.env(215, 295, 20));
    `,
  },
  {
    name: '06-flyby', secs: 8,
    /* A camera riding just off the sunlit flank while the ship is flown. The
       camera is hull-fixed, so the ship must not roll here — with a roll the
       whole sky wheeled round the frame. A gentle weave in yaw and pitch
       fires the RCS and pans the world slowly behind the hull. */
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
      K.stick(1.6 * K.env(20, 110, 20) - 1.4 * K.env(130, 220, 20), 0.5 * K.env(60, 160, 20));
    `,
  },
  {
    name: '07-habitat', secs: 9,
    /* From the open floor by the porthole: a couple of steps in, then look
       along the lockers, across to the port, up at the ducts, and ahead. */
    setup: `${HAB_OPEN}
    `,
    drive: `
      if (i > 6 && i < 42) { K.walk(); K.lookTo(0.0, -0.04); }
      if (i >= 48 && i < 104) K.lookTo(0.95, -0.06, 0.10);       // along the lockers
      if (i >= 112 && i < 172) K.lookTo(-1.05, -0.02, 0.10);     // across to the port
      if (i >= 180 && i < 230) K.lookTo(-0.25, 0.32, 0.10);      // up at the ducts
      if (i >= 232) K.lookTo(0.12, -0.02, 0.09);                 // and ahead
    `,
  },
];

/* ---- the reel: the new build on its own, ship and space first --------- */
const SEAT_UP = `
      const st = g.interior.stations.find((x) => x.id === 'seat');
      g.player.pos.set(st.pos.x + 0.05, 0, st.pos.z + 0.55); g.player.yaw = 0.0; g.player.pitch = -0.05;
      window.__step(); g.interact();
      for (let k = 0; k < 60; k++) window.__step();`;
const REEL = [
  {
    name: 'r1-chase', secs: 10,
    setup: `
      g.director.stop(); g.setLayer('hud', false);
      g.mode = 'walk'; g.player.mode = 'walk';
      g.pose({ kind: 'terran', dist: 2.2, phase: 70, elev: 8 });
      DECK_AIM(g, 0.10);${SEAT_UP}
    `,
    drive: `
      if (K.at(12)) K.tap('KeyV');
      if (i > 20) K.hold('thrUp');
      if (i > 180 && i < 260) K.hold('boost');
      K.stick(3.8 * K.env(40, 200, 24), 1.3 * K.env(90, 220, 24));
      K.stick(-1.5 * K.env(230, 300, 20), -0.7 * K.env(240, 300, 20));
    `,
  },
  {
    name: 'r2-helm', secs: 9,
    setup: `
      g.director.stop(); g.setLayer('hud', false);
      g.mode = 'walk'; g.player.mode = 'walk';
      g.pose({ kind: 'terran', dist: 1.6, phase: 55, elev: 8 });
      DECK_AIM(g, 0.10);${SEAT_UP}
    `,
    drive: `
      if (i > 5) K.hold('thrUp');
      if (i > 120 && i < 200) K.hold('boost');
      K.stick(-3.0 * K.env(20, 120, 20), 1.4 * K.env(60, 140, 20));
      K.stick(2.6 * K.env(150, 250, 20), -0.8 * K.env(170, 240, 20));
    `,
  },
  {
    name: 'r3-walk', secs: 10,
    setup: `
      g.director.stop(); g.setLayer('hud', false);${VISTA_UP}
      g.player.pos.set(71.9, 0, -151.4); g.player.yaw = -0.443; g.player.pitch = 0.0;
    `,
    drive: `
      if (i > 4 && i < 290) K.walk();
      let Y = -0.443 + Math.sin(i * 0.025) * 0.10, P = 0.02;
      if (i > 110 && i < 170) { Y += 0.30; P = 0.22; }
      if (i > 220) { P = 0.10; }
      K.lookTo(Y, P, 0.08);
    `,
  },
  {
    name: 'r4-habitat', secs: 8,
    setup: `${HAB_OPEN}
      g.player.pos.set(-0.3, 0, 6.2); g.player.yaw = 0.25;
    `,
    drive: `
      if (i > 4 && i < 40) { K.walk(); K.lookTo(0.25, -0.04); }
      if (i >= 46 && i < 100) K.lookTo(-1.10, -0.08, 0.10);      // the port and the net
      if (i >= 106 && i < 160) K.lookTo(0.55, 0.30, 0.10);       // up the ducts, lockers
      if (i >= 166) K.lookTo(0.05, -0.02, 0.09);
    `,
  },
];

REEL.forEach((r) => { r.hud = true; r.setup = r.setup.replace("g.setLayer('hud', false);", "g.setLayer('hud', true);"); });
const ALL = [...SHOTS, ...REEL];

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
  await INSTALL(page);
  await page.evaluate(() => { for (let i = 0; i < 240; i++) window.__step(); });
  for (const shot of ALL) {
    if (ONLY && !shot.name.includes(ONLY)) continue;
    await page.evaluate(new Function('g', `const DECK_AIM = ${DECK_AIM}; return (async () => {${PRE}${shot.setup}})()`),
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
        window.__installHand(g, i, n, K);
        new Function('g', 'i', 'n', 'K', src)(g, i, n, K);
        window.__step();
        const p = g.player.pos, sh = g.ship;
        return `t=${(i / 30).toFixed(1)} pos=(${p.x.toFixed(2)}, ${p.z.toFixed(2)}) yaw=${g.player.yaw.toFixed(2)} pitch=${g.player.pitch.toFixed(2)} `
          + `p=${g.player.mode} g=${g.mode}${g.transition ? '/' + g.transition.kind : ''}${g.landed ? '/landed' : ''}${g.director.active ? '/dir' : ''} `
          + `thr=${sh.throttle.toFixed(2)} v=${sh.vel.length().toExponential(1)} keys=${[...inp.keys].join('+')}`;
      }, [shot.drive, i, n]);
      if (i % 15 === 0) console.log('  ' + row);
    }
  }
  await browser.close();
}

/* Before every shot: whatever the previous one left behind is undone. A
   landed shot pins landed.t with a defineProperty and leaves the ship down;
   a pose() on a landed ship does nothing, so the next six clips shot the
   ground. */
const PRE = `
  g.director.stop(); g.inspect({ off: true });
  if (g.landed) { try { delete g.landed.t; } catch (e) {} await g.liftOff({ now: true }); g.director.stop(); }
  for (let k = 0; k < 30; k++) window.__step();
`;

const INSTALL = (page) => page.evaluate((src) => { window.__installHand = eval(src); }, HAND);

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
  await INSTALL(page);
  await page.evaluate(() => {
    const hud = document.getElementById('hud'); if (hud) hud.style.display = 'none';
    // the director's title card lives outside #hud and pose() at a new system plays an arrival
    const st = document.createElement('style'); st.id = 'cinehide'; st.textContent = '#cine{display:none!important}'; document.head.appendChild(st);
    for (let i = 0; i < 240; i++) window.__step();
  });
  for (const shot of ALL) {
    if (ONLY && !shot.name.includes(ONLY)) continue;
    if (shot.solo && TAG === 'old') continue;      // the new build on its own
    const seg = `${OUT}/${TAG}-${shot.name}.mp4`;
    // the comparisons hide the HUD and the title card (two different HUDs
    // would be the loudest thing in a wipe); the reel is the game as played
    await page.evaluate((hud) => {
      const h = document.getElementById('hud'); if (h) h.style.display = hud ? '' : 'none';
      const c = document.getElementById('cinehide'); if (c) c.disabled = !!hud;
    }, !!shot.hud);
    await page.evaluate(
      new Function('g', `const DECK_AIM = ${DECK_AIM}; return (async () => {${PRE}${shot.setup}})()`),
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
        window.__installHand(g, i, n, K);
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

/* The descent spends a couple of seconds inside the cloud deck, which on a
   trailer reads as a dropped signal. A cut from white to white is invisible,
   so the span where the frame's mean luminance is near white is measured
   and all but 0.4 s at either end of it is removed. */
function trimWhite(file, out, thresh = 205, keep = 0.4) {
  const log = execFileSync('ffmpeg', ['-hide_banner', '-i', file, '-vf',
    'signalstats,metadata=print:key=lavfi.signalstats.YAVG:file=-', '-f', 'null', '-'],
    { stdio: ['ignore', 'pipe', 'ignore'], maxBuffer: 1 << 26 }).toString();
  const ts = [], ys = [];
  for (const m of log.matchAll(/pts_time:([\d.]+)[\s\S]*?YAVG=([\d.]+)/g)) { ts.push(+m[1]); ys.push(+m[2]); }
  // relative to the clip's own peak: letterbox bars pull a white frame down
  const cut = Math.max(120, Math.max(...ys) * 0.9);
  let a = -1, z = -1;
  for (let i = 0; i < ys.length; i++) if (ys[i] > cut) { if (a < 0) a = i; z = i; }
  if (a < 0 || ts[z] - ts[a] < keep * 2 + 0.2) { console.log('trimWhite: nothing to cut'); return file; }
  const t1 = ts[a] + keep, t2 = ts[z] - keep;
  const fc = `[0:v]trim=0:${t1.toFixed(3)},setpts=PTS-STARTPTS[p];[0:v]trim=${t2.toFixed(3)},setpts=PTS-STARTPTS[q];[p][q]concat=n=2:v=1:a=0[v]`;
  execFileSync('ffmpeg', ['-hide_banner', '-loglevel', 'error', '-y', '-i', file, '-filter_complex', fc,
    '-map', '[v]', '-c:v', 'libx264', '-crf', '16', '-pix_fmt', 'yuv420p', out]);
  console.log(`trimWhite: cut ${(t2 - t1).toFixed(1)} s of cloud from ${file.split('/').pop()}`);
  return out;
}

function compose() {
  /* Labels as images: this ffmpeg has no drawtext (no freetype), so the
     captions are rendered once with Pillow and overlaid as PNGs. One place
     for every shot: FABLE top-left, OPUS top-right, at 5% of frame height. */
  const mk = (text, file, px = Math.round(H * 0.05)) => execFileSync('python3', ['-c', `
from PIL import Image, ImageDraw, ImageFont
f = ImageFont.truetype('/System/Library/Fonts/Menlo.ttc', ${px})
t = ${JSON.stringify(text)}
pad = ${Math.round(H * 0.018)}
bb = f.getbbox(t)
w, h = bb[2] + pad * 2, bb[3] + pad * 2
im = Image.new('RGBA', (w, h), (0, 0, 0, 150))
ImageDraw.Draw(im).text((pad, pad // 2), t, font=f, fill=(255, 255, 255, 235))
im.save(${JSON.stringify(file)})`]);
  const la = `${OUT}/label-old.png`, lb = `${OUT}/label-new.png`, lr = `${OUT}/label-reel.png`;
  mk('OPUS 5  ·  BEFORE', la);
  mk('FABLE 5.1  ·  AFTER', lb);
  mk('FABLE 5.1  ·  GAMEPLAY', lr, Math.round(H * 0.036));
  const m = Math.round(W * 0.025), my = Math.round(H * 0.045);
  const dur = (f) => +execFileSync('ffprobe', ['-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', f]).toString();
  const enc = ['-c:v', 'libx264', '-crf', '16', '-pix_fmt', 'yuv420p'];

  // ---- the comparisons
  const parts = [];
  for (const shot of SHOTS) {
    if (ONLY && !shot.name.includes(ONLY)) continue;
    const a = `${OUT}/old-${shot.name}.mp4`, b = `${OUT}/new-${shot.name}.mp4`;
    if (shot.solo) {
      if (!fs.existsSync(b)) { console.log('missing', shot.name); continue; }
      const out = `${OUT}/cmp-${shot.name}.mp4`;
      let src = b;
      if (shot.trimWhite) src = trimWhite(b, `${OUT}/trim-${shot.name}.mp4`);
      execFileSync('ffmpeg', ['-hide_banner', '-loglevel', 'error', '-y', '-i', src,
        '-loop', '1', '-t', String(shot.secs), '-i', lr,
        '-filter_complex', `[0:v][1:v]overlay=${m}:${my}:shortest=1[v]`, '-map', '[v]', ...enc, out]);
      parts.push(out);
      console.log('solo', shot.name);
      continue;
    }
    if (!fs.existsSync(a) || !fs.existsSync(b)) { console.log('missing', shot.name); continue; }
    const out = `${OUT}/cmp-${shot.name}.mp4`;
    const hold = shot.hold ?? 0.8, wipe = shot.wipe ?? 1.4;
    /* The wipe: the new frame slides in from the left over wipe seconds while
       both keep playing (fast, early, then the new build plays out), a
       caption in each top corner and a line riding the edge. */
    const fc =
      `[0:v][2:v]overlay=W-w-${m}:${my}[a];` +
      `[1:v][3:v]overlay=${m}:${my}[b];` +
      `[a][b]xfade=transition=wiperight:duration=${wipe.toFixed(2)}:offset=${hold.toFixed(2)}[x];` +
      `color=c=white@0.9:s=4x${H}:d=${shot.secs}[ln];` +
      `[x][ln]overlay=x='if(between(t,${hold},${(hold + wipe).toFixed(2)}), W*(t-${hold})/${wipe.toFixed(2)}, -10)':y=0[v]`;
    execFileSync('ffmpeg', ['-hide_banner', '-loglevel', 'error', '-y', '-i', a, '-i', b,
      '-loop', '1', '-t', String(shot.secs), '-i', la, '-loop', '1', '-t', String(shot.secs), '-i', lb,
      '-filter_complex', fc, '-map', '[v]', ...enc, out]);
    parts.push(out);
    console.log('composed', shot.name);
  }

  // ---- the reel: the new build, labelled, dissolved together
  const reel = [];
  for (const shot of REEL) {
    if (ONLY && !shot.name.includes(ONLY)) continue;
    const b = `${OUT}/new-${shot.name}.mp4`;
    if (!fs.existsSync(b)) { console.log('missing', shot.name); continue; }
    const out = `${OUT}/reel-${shot.name}.mp4`;
    execFileSync('ffmpeg', ['-hide_banner', '-loglevel', 'error', '-y', '-i', b,
      '-loop', '1', '-t', String(shot.secs), '-i', lr,
      '-filter_complex', `[0:v][1:v]overlay=${m}:${my}:shortest=1[v]`, '-map', '[v]', ...enc, out]);
    reel.push(out);
    console.log('labelled', shot.name);
  }
  /* One xfade chain: each clip dissolves into the next over 0.5 s. Offsets
     accumulate along the chain, minus the overlap each dissolve consumes. */
  const chain = (files, out, xd = 0.5) => {
    if (files.length === 1) { fs.copyFileSync(files[0], out); return; }
    const ins = files.flatMap((f) => ['-i', f]);
    let fc = '', prev = '0:v', off = 0;
    for (let k = 1; k < files.length; k++) {
      off += dur(files[k - 1]) - xd;
      const tag = k === files.length - 1 ? 'v' : `x${k}`;
      fc += `[${prev}][${k}:v]xfade=transition=fade:duration=${xd}:offset=${off.toFixed(3)}[${tag}];`;
      prev = tag;
    }
    execFileSync('ffmpeg', ['-hide_banner', '-loglevel', 'error', '-y', ...ins,
      '-filter_complex', fc.replace(/;$/, ''), '-map', '[v]', ...enc, out]);
  };
  const cmpAll = `${OUT}/cmp-all.mp4`, reelAll = `${OUT}/reel-all.mp4`;
  if (parts.length) {
    fs.writeFileSync(`${OUT}/list.txt`, parts.map((p) => `file '${p.replace(OUT + '/', '')}'`).join('\n'));
    execFileSync('ffmpeg', ['-hide_banner', '-loglevel', 'error', '-y', '-f', 'concat', '-safe', '0',
      '-i', `${OUT}/list.txt`, '-c', 'copy', cmpAll]);
  }
  if (reel.length) chain(reel, reelAll, 0.5);
  const final = [cmpAll, reelAll].filter((f) => fs.existsSync(f) && ((f === cmpAll && parts.length) || (f === reelAll && reel.length)));
  chain(final, `${OUT}/montage.mp4`, 0.8);
  console.log(`${OUT}/montage.mp4`);
}

if (cmd === 'record') await record();
else if (cmd === 'trace') await trace();
else if (cmd === 'compose') compose();
else console.log('usage: montage.mjs record|compose');
