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
  /* Organic motion is *all* in the target, never in the actuator.

     There used to be a tremor term added straight to the mouse delta, after
     the velocity filter: two sines at 23 and 37 rad/s, which at a 30 Hz fixed
     step is eight and five samples per cycle. That is not a tremor, it is a
     shake a hair under Nyquist, and it came out as a per-frame jitter over
     every shot — the one thing a real operator's hand does not do, and the
     more obvious the slower the rest of the move. A head sways; it does not
     buzz. So the wander is three sines between 0.075 and 0.31 Hz added to
     the *aim point*, and everything the camera does then comes out through
     the same first-order lag, which cannot produce a frequency the lag does
     not pass. */
  const drift = (k) => Math.sin(t * 0.47 + k) * 0.55 + Math.sin(t * 1.09 + k * 2.1) * 0.30
    + Math.sin(t * 1.93 + k * 0.7) * 0.15;
  K.env = (a, b, r = 14) => {
    const up = Math.min(1, Math.max(0, (i - a) / r)), dn = Math.min(1, Math.max(0, (b - i) / r));
    const ss = (x) => x * x * (3 - 2 * x);
    return ss(up) * ss(dn);
  };
  // pursue a head target in radians (yaw, pitch) with inertia; px/frame capped
  K.lookTo = (Y, P, gain = 0.09, vmax = 18, wander = 1.0) => {
    const ey = wrap(Y + drift(1.0) * 0.055 * wander - g.player.yaw);
    const ep = (P + drift(4.0) * 0.026 * wander) - g.player.pitch;
    const dx = -ey / 0.0024 * gain, dy = -ep / 0.0024 * gain;
    // 0.12 is about a third of a second of lag: enough that a turn eases in
    // and rolls out, slow enough that nothing in the wander survives as jitter
    H.vx += (dx - H.vx) * 0.12; H.vy += (dy - H.vy) * 0.12;
    const cl = (v) => Math.max(-vmax, Math.min(vmax, v));
    K.mouse(cl(H.vx), cl(H.vy));
  };
  // a stick input, as the same hand: envelope-shaped, with a slow wander on it
  K.stick = (dx, dy, k = 1.0) => K.mouse(dx * k + drift(0.5) * 0.30 * k, dy * k + drift(3.3) * 0.20 * k);
  K.walk = (on = true) => { if (on) K.hold('thrUp'); };
  K.at = (f) => i === f;
  K.drift = drift;
}`;

/* ---- the comparison shots: old build wiped to new -------------------
   The order is the argument the montage makes: a beat in the cockpit, the
   ship arriving on a planet and the walk out of it, then flight, then the
   habitat. Each shot may set its own wipe timing (hold, wipe) and its own
   warm-up (warm, in frames, run before the first recorded frame). */
/* The sun on the ground, pinned by *direction* rather than by elevation.

   `Game.setSunElevation` bisects the landed clock for a target `uSunDir.y`,
   and an elevation happens twice a day. Which of the two the bisection lands
   on depends on where the clock started, so two shots that both asked for
   0.30 got morning and evening — the same height of sun, the azimuth mirrored.
   In one of them a ridge two hundred metres off threw a marched shadow
   diagonally across half the frame and the lit side blew out against it,
   which reads as a rendering bug and is really a different time of day.

   The ground clock rotates the sun rigidly in the local x-y plane, so the
   whole thing is one angle: sample it at two clocks to measure the rate, then
   solve for the clock that puts it where it is wanted. Two evaluations, exact,
   and identical in both builds — which matters more than being pretty, because
   this runs against the baseline too. */
const SUN = `(g, tx, ty) => {
  const wrap = (a) => { while (a > Math.PI) a -= Math.PI * 2; while (a < -Math.PI) a += Math.PI * 2; return a; };
  const at = (t) => { g.landed.t = t; g.updateSurface(0.001);
    const v = g.surface.skyMat.uniforms.uSunDir.value; return Math.atan2(v.y, v.x); };
  const a0 = at(0), rate = wrap(at(100) - a0) / 100;
  const T = wrap(Math.atan2(ty, tx) - a0) / rate;
  at(T);
  Object.defineProperty(g.landed, 't', { get: () => T, set: () => {}, configurable: true });
  return T;
}`;
/* Where the sun stands for every ground shot: about seventeen degrees up and
   almost square on the port beam of a ship parked nose-north, which is a
   cross light with the shadows running across the frame rather than at the
   lens or behind it. */
const SUN_DIR = '-0.953, 0.300';

const VISTA_UP = `
      g.mode = 'exterior';
      g.pose({ kind: 'terran', dist: 1.6, phase: 70, elev: 8 });
      await g.land(g.target, { now: true }); g.director.stop();
      SUN(g, ${SUN_DIR});
      g.disembark();`;
const HAB_OPEN = `
      g.director.stop(); g.setLayer('hud', false);
      g.mode = 'walk'; g.player.mode = 'walk';
      g.pose({ kind: 'terran', dist: 1.35, phase: 50, elev: 8 });
      DECK_AIM(g);
      // the open floor aft of the table: more than a metre from every wall
      g.player.pos.set(0.35, 0, 6.30); g.player.yaw = 0.0; g.player.pitch = -0.04;`;
/* The cabin's detail shots. Each one is a locked-off close framing with the
   hand's drift and tremor under it and nothing else: the point is a single
   fitting or a single run of pipework seen clearly, not a tour. Three short
   plain comparisons read the difference far better than one sweeping
   walk-around did — a moving camera gives the eye something else to do while
   the line is crossing, and the improvement goes past unnoticed. */
const CABIN = (x, z, yaw, pitch) => `
      g.director.stop(); g.setLayer('hud', false);
      g.mode = 'walk'; g.player.mode = 'walk';
      g.pose({ kind: 'terran', dist: 1.35, phase: 50, elev: 8 });
      DECK_AIM(g);
      g.player.pos.set(${x}, 0, ${z}); g.player.yaw = ${yaw}; g.player.pitch = ${pitch};`;
const HOLD = (yaw, pitch) => `
      K.lookTo(${yaw} + Math.sin(i * 0.0075) * 0.055, ${pitch} + Math.sin(i * 0.0052 + 1.1) * 0.022, 0.05, 6);`;

const SHOTS = [
  {
    name: '01-touchdown', secs: 7.5, hold: 1.5, wipe: 1.2, warm: 0,
    /* The arrival, and the most dramatic thing in the montage, so it opens.
       `land({now:true})` builds the ground scene in one frame and still plays
       the touchdown crane, which is the landing without the six seconds of
       descent through space in front of it: the ship comes down the last
       ninety metres on its gear while the camera lets go of it.

       7.5 s is deliberate — the director's shot is 7.6 — because the frame
       after it releases cuts to the idle landed crane, which is a different
       camera looking at the hull side-on, and that read as a one-frame
       flicker in the middle of the shot. Ending before the release removes
       the seam rather than papering over it. Warm-up is zero for the same
       reason the shot exists: the recorder's 90 settling frames would be
       spent on the crane, so the settling happens in the set-up instead,
       before the ship is on its way down. */
    setup: `
      g.director.stop(); g.setLayer('hud', false); g.inspect({ off: true });
      g.mode = 'exterior';
      g.pose({ kind: 'terran', dist: 1.6, phase: 70, elev: 8 });
      for (let k = 0; k < 90; k++) window.__step();
      await g.land(g.target, { now: true });     // leaves the touchdown crane running
      SUN(g, ${SUN_DIR});
    `,
    drive: '',
  },
  {
    name: '02-surface', secs: 11, hold: 1.4, wipe: 1.2,
    /* Out of the airlock and away from the ship. The set-up lands, releases
       the director and steps out, so the 90 warm frames are spent letting the
       scatter re-centre on the new camera — the first frame after a
       disembark has a leaf placed at the lens that is gone by the second. */
    setup: `
      g.director.stop(); g.setLayer('hud', false); g.inspect({ off: true });
      g.mode = 'exterior';
      g.pose({ kind: 'terran', dist: 1.6, phase: 70, elev: 8 });
      await g.land(g.target, { now: true }); g.director.stop();
      SUN(g, ${SUN_DIR});
      g.disembark();
      // the route scored clear of the placed rocks, walking in on the hull
      g.player.pos.set(2.0, 0, 78); g.player.yaw = 0.0; g.player.pitch = 0.04;
    `,
    drive: `
      if (i > 24 && i < 300) K.walk();
      const up = 0.04 + 0.20 * K.env(210, 320, 40);
      K.lookTo(Math.sin(i * 0.022) * 0.11, up, 0.08);
    `,
  },
  {
    name: '03-cockpit', secs: 10, hold: 2.9, wipe: 1.1,
    /* Walking up to the chair and sitting in it. The old opening started an
       arm's length behind the backrest, which put the seat's fabric across
       half of the first frame and then flew the camera through it; from the
       middle of the deck the seat is a thing you approach, and `_seatPath`
       has room to bow the eye around the headrest the way a body would. */
    setup: `
      g.director.stop(); g.setLayer('hud', false);
      g.mode = 'walk'; g.player.mode = 'walk';
      g.pose({ kind: 'terran', dist: 1.5, phase: 55, elev: 8 });
      DECK_AIM(g, 0.12);
      // mid-deck, three metres back, the chair and the glass dead ahead
      g.player.pos.set(0.10, 0, -1.85); g.player.yaw = -0.18; g.player.pitch = -0.05;
    `,
    drive: `
      // up to the chair: 38 frames of walk is 2.2 m, which stops inside the
      // station's 1.25 m reach without walking into the pedestal
      if (i > 8 && i < 46) K.walk();
      if (i < 52) K.lookTo(-0.18, -0.04, 0.07, 12, 0.7);
      if (K.at(56)) K.tap('KeyE');
      /* Seated, the mouse flies the ship — LOOK (Alt) is what hands the head
         back, so every seated pan holds it. Nothing until the line is across. */
      if (i >= 128) K.hold('look');
      if (i >= 128 && i < 196) K.lookTo(0.46, -0.30, 0.09);   // across the console
      if (i >= 204 && i < 262) K.lookTo(-0.52, -0.06, 0.09);  // port side, out
      if (i >= 270) K.lookTo(0.02, 0.12, 0.09);               // and up into the glass
    `,
  },
  {
    /* Aft down the length of the cabin. The overhead was a bare tube and two
       strip lights; it carries a pipe run, cable trays, conduit boxes and
       sconces now, and the deck under it has crates and grating on it. */
    name: '04-corridor', secs: 7, hold: 1.3, wipe: 1.1,
    setup: CABIN(0.10, -1.20, 3.14, -0.02),
    drive: HOLD(3.14, -0.02),
  },
  {
    /* The port-side wall at arm's length: the boxed wall lamp is a lathed
       sconce with a bulb in it, and the blank panel beside it is a rack, a
       coiled hose and a stowed bag. */
    name: '05-fittings', secs: 6.5, hold: 1.2, wipe: 1.1,
    setup: CABIN(0.55, 5.60, -1.57, 0.02),
    drive: HOLD(-1.57, 0.02),
  },
  {
    name: '06-flight', secs: 11, hold: 2.0, wipe: 1.2,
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
      if (i > 40 && i < 300) K.hold('thrUp');
      // no roll: the chase camera follows the hull's roll and the world
      // would wheel round the frame. Yaw and pitch carry the turn.
      K.stick(-3.2 * K.env(60, 250, 24), -0.9 * K.env(150, 270, 20));
      K.stick(-1.0 * K.env(280, 330, 20), 1.6 * K.env(275, 330, 20));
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
      g.player.pos.set(89.9, 0, -191.4); g.player.yaw = 0.037; g.player.pitch = 0.0;
    `,
    drive: `
      if (i > 4 && i < 290) K.walk();
      let Y = 0.037 + Math.sin(i * 0.025) * 0.10, P = 0.02;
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
    await page.evaluate(new Function('g', `const DECK_AIM = ${DECK_AIM}; const SUN = ${SUN}; return (async () => {${PRE}${shot.setup}})()`),
      await page.evaluateHandle(() => window.__game));
    await page.evaluate((w) => { for (let i = 0; i < w; i++) window.__step(); }, shot.warm ?? 90);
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
      new Function('g', `const DECK_AIM = ${DECK_AIM}; const SUN = ${SUN}; return (async () => {${PRE}${shot.setup}})()`),
      await page.evaluateHandle(() => window.__game));
    // let the set-up settle: exposure, placement, any staged transition. A
    // shot that has to record from its own first frame — a landing plays out
    // in the seconds this would eat — settles inside its set-up instead.
    await page.evaluate((w) => { for (let i = 0; i < w; i++) window.__step(); }, shot.warm ?? 90);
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
    if (!fs.existsSync(a) || !fs.existsSync(b)) { console.log('missing', shot.name); continue; }
    const out = `${OUT}/cmp-${shot.name}.mp4`;
    const hold = shot.hold ?? 0.8, wipe = shot.wipe ?? 1.4;
    /* The wipe: the new frame advances from the left over wipe seconds while
       both keep playing.

       It is a `blend`, not an `xfade`, and that is the whole difference
       between a comparison and a mess. `xfade` restarts its *second* input at
       the transition — the new half plays from its own frame zero while the
       old half is `offset` seconds in — so with a 3 s hold the two sides of
       the line were three seconds apart: on one side of the seam the pilot
       was sitting in the chair and on the other he was still walking towards
       it. `blend` matches the two streams by presentation time and picks
       between them per pixel, so frame k is always against frame k and the
       only thing the line changes is the rendering. Both builds are driven by
       the identical input stream at the identical fixed step, so this holds
       through a walk or a burn — the wipe no longer has to wait for a moment
       where nothing is moving.

       A caption in each top corner and a white line riding the edge. */
    const prog = `min(1,max(0,(T-${hold.toFixed(2)})/${wipe.toFixed(2)}))`;
    const fc =
      `[0:v][2:v]overlay=W-w-${m}:${my}:shortest=1[a];` +
      `[1:v][3:v]overlay=${m}:${my}:shortest=1[b];` +
      `[a][b]blend=all_expr='if(lte(X,W*(${prog})),B,A)'[x];` +
      `color=c=white@0.9:s=4x${H}:d=${shot.secs}[ln];` +
      `[x][ln]overlay=x='if(between(t,${hold},${(hold + wipe).toFixed(2)}), W*(t-${hold})/${wipe.toFixed(2)}, -10)':y=0:shortest=1[v]`;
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
  /* Dissolved, not cut. Each comparison ends on the new build and the next
     opens on the old one, and a hard cut between those two makes the reel
     look like it is going backwards every ten seconds; half a second of
     dissolve reads as a scene change instead. */
  if (parts.length) chain(parts, cmpAll, 0.5);
  if (reel.length) chain(reel, reelAll, 0.5);
  const final = [cmpAll, reelAll].filter((f) => fs.existsSync(f) && ((f === cmpAll && parts.length) || (f === reelAll && reel.length)));
  chain(final, `${OUT}/montage.mp4`, 0.8);
  console.log(`${OUT}/montage.mp4`);
}

if (cmd === 'record') await record();
else if (cmd === 'trace') await trace();
else if (cmd === 'compose') compose();
else console.log('usage: montage.mjs record|compose');
