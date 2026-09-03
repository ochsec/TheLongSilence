import * as THREE from 'three';
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js';
import { INTERIOR_LAYER, stripLogDepth, skipDeadLights } from './interiorMaterials.js';

/* ============================================================================
   Placards, stencils, key legends and hazard frames on the flight deck.

   The console is a Blender kit surfaced by a triplanar projection of a
   two-metre bulkhead tile, and at cockpit scale that projection is paint
   mottle and nothing else: every switch, every rotary and every plate on the
   deck sat on the same anonymous grey, and the whole thing measured as "a
   lighting change". What a real panel has that a rendered one lacks is not
   more geometry, it is *print*: a data plate next to every control, a column
   of engraved captions, a hazard frame round the one switch you must not
   touch, a stencil with the airframe number half rubbed off. Print is also the
   one thing that cannot be projected from a tile, because it has to be in a
   particular place saying a particular thing.

   So this is a decal sheet: one canvas atlas rasterised at boot — bone data
   plates with charcoal type, charcoal plates with bone type, worn stencils,
   an oxide-and-black hazard frame, a bearing scale — and one merged mesh of
   quads, each standing a millimetre proud of the surface it is printed on,
   sharing one lit material. One draw call for all of it.

   Every position is a measured hit on the kit's surface (tools/surf.mjs), not a
   guess from the Blender script: the coaming's aft band, for one, is fourteen
   millimetres tall and leans a different way at every station. The frames
   duplicated from Interior.js are the three fascias and the lower tray, and
   the numbers have to agree with tools/interior_bake/42_cockpit.py's PANELS.

   Palette: bone, charcoal and oxide, and nothing else. Print on a flight deck
   is the one place bone is allowed to be nearly white.
   ========================================================================== */

const BONE = '#cdc5b3';
const BONE_INK = '#d9d2c0';
const CHAR = '#2a2b2d';
const CHAR_INK = '#232325';
const OXIDE = '#8a4a22';

const FONT = '"Futura", "Avenir Next Condensed", "Arial Narrow", "Helvetica Neue", Arial, sans-serif';
const HAND = '"Marker Felt", "Chalkboard SE", "Bradley Hand", cursive';

/* ------------------------------------------------------------- the atlas */

class Atlas {
  constructor(size = 2048) {
    this.size = size;
    this.canvas = document.createElement('canvas');
    this.canvas.width = this.canvas.height = size;
    this.c = this.canvas.getContext('2d');
    this.c.clearRect(0, 0, size, size);
    this.queue = [];
    this.rects = new Map();
    this._seed = 7;
  }

  rnd() {
    this._seed = (this._seed * 1664525 + 1013904223) >>> 0;
    return this._seed / 4294967296;
  }

  /** Queue a cell to be drawn by `fn(c, w, h, atlas)` in its own coordinates. */
  draw(name, w, h, fn) {
    this.queue.push({ name, w: Math.ceil(w), h: Math.ceil(h), fn });
    return name;
  }

  /** Shelf-pack, tallest first, and rasterise. */
  build() {
    const S = this.size, c = this.c;
    const q = this.queue.slice().sort((a, b) => b.h - a.h);
    let x = 2, y = 2, rowH = 0;
    for (const d of q) {
      if (x + d.w + 2 > S) { x = 2; y += rowH + 4; rowH = 0; }
      if (y + d.h + 2 > S) throw new Error('decal atlas full');
      c.save();
      c.translate(x, y);
      c.beginPath(); c.rect(0, 0, d.w, d.h); c.clip();
      d.fn(c, d.w, d.h, this);
      c.restore();
      this.rects.set(d.name, {
        u0: x / S, u1: (x + d.w) / S, v0: 1 - (y + d.h) / S, v1: 1 - y / S,
      });
      x += d.w + 4;
      rowH = Math.max(rowH, d.h);
    }
    this.queue.length = 0;
  }
}

/* --------------------------------------------------------- drawing helpers */

function rrect(c, x, y, w, h, r) {
  c.beginPath();
  c.moveTo(x + r, y);
  c.arcTo(x + w, y, x + w, y + h, r);
  c.arcTo(x + w, y + h, x, y + h, r);
  c.arcTo(x, y + h, x, y, r);
  c.arcTo(x, y, x + w, y, r);
  c.closePath();
}

/** Age a cell: scratches, grime along the bottom, speckle erosion at the rim. */
function age(c, w, h, A, { scratches = 6, grime = 0.14, chip = 0.5, light = '#efe9dc' } = {}) {
  c.save();
  c.globalAlpha = 0.22;
  c.strokeStyle = light;
  c.lineWidth = 1;
  for (let i = 0; i < scratches; i++) {
    const x0 = A.rnd() * w, y0 = A.rnd() * h;
    const l = 4 + A.rnd() * Math.min(w, 60);
    const a = (A.rnd() - 0.5) * 0.6;
    c.beginPath(); c.moveTo(x0, y0); c.lineTo(x0 + Math.cos(a) * l, y0 + Math.sin(a) * l); c.stroke();
  }
  c.globalAlpha = 1;
  const g = c.createLinearGradient(0, h * 0.55, 0, h);
  g.addColorStop(0, 'rgba(20,16,10,0)');
  g.addColorStop(1, `rgba(20,16,10,${grime})`);
  c.fillStyle = g;
  c.fillRect(0, 0, w, h);
  // chipped rim: knock pixels out along the edges
  c.globalCompositeOperation = 'destination-out';
  const n = Math.floor((w + h) * 0.08 * chip);
  for (let i = 0; i < n; i++) {
    const side = A.rnd();
    let x, y;
    if (side < 0.25) { x = A.rnd() * w; y = A.rnd() * 2.5; }
    else if (side < 0.5) { x = A.rnd() * w; y = h - A.rnd() * 2.5; }
    else if (side < 0.75) { x = A.rnd() * 2.5; y = A.rnd() * h; }
    else { x = w - A.rnd() * 2.5; y = A.rnd() * h; }
    c.beginPath(); c.arc(x, y, 0.8 + A.rnd() * 1.8, 0, 6.2832); c.fill();
  }
  c.restore();
}

/** Tracked, centred type. `weight` is a CSS weight; size in px. */
function type(c, s, x, y, size, color, { weight = 700, track = 0, align = 'center', font = FONT } = {}) {
  c.save();
  c.font = `${weight} ${size}px ${font}`;
  c.fillStyle = color;
  c.textBaseline = 'middle';
  const str = String(s);
  if (track) {
    let total = 0;
    for (const ch of str) total += c.measureText(ch).width + track;
    total -= track;
    let cx = align === 'center' ? x - total / 2 : align === 'right' ? x - total : x;
    for (const ch of str) { c.fillText(ch, cx, y); cx += c.measureText(ch).width + track; }
  } else {
    c.textAlign = align;
    c.fillText(str, x, y);
  }
  c.restore();
}

/** Four countersunk screws, one in each corner. */
function screws(c, w, h, inset, r, A) {
  for (const [sx, sy] of [[0, 0], [1, 0], [0, 1], [1, 1]]) {
    const x = sx ? w - inset : inset, y = sy ? h - inset : inset;
    c.save();
    c.fillStyle = 'rgba(0,0,0,0.55)';
    c.beginPath(); c.arc(x, y, r, 0, 6.2832); c.fill();
    c.fillStyle = '#8c8a84';
    c.beginPath(); c.arc(x, y, r * 0.72, 0, 6.2832); c.fill();
    c.strokeStyle = 'rgba(0,0,0,0.7)';
    c.lineWidth = Math.max(1, r * 0.28);
    const a = A.rnd() * Math.PI;
    c.beginPath();
    c.moveTo(x + Math.cos(a) * r * 0.6, y + Math.sin(a) * r * 0.6);
    c.lineTo(x - Math.cos(a) * r * 0.6, y - Math.sin(a) * r * 0.6);
    c.stroke();
    c.restore();
  }
}

/* ------------------------------------------------------------ decal kinds */

/** A data plate: bone with charcoal type, or charcoal with bone type. */
function plate(A, name, text, wm, hm, { bg = 'bone', px = 5000, sub = null, track = 0, screw = true } = {}) {
  const w = wm * px, h = hm * px;
  A.draw(name, w, h, (c) => {
    const bone = bg === 'bone';
    const fill = bone ? BONE : CHAR;
    const ink = bone ? CHAR_INK : BONE_INK;
    rrect(c, 0.5, 0.5, w - 1, h - 1, Math.min(6, h * 0.18));
    const g = c.createLinearGradient(0, 0, 0, h);
    g.addColorStop(0, bone ? '#d6cfbe' : '#333436');
    g.addColorStop(1, bone ? '#c2baa8' : '#242527');
    c.fillStyle = g; c.fill();
    c.strokeStyle = bone ? 'rgba(40,36,30,0.75)' : 'rgba(200,192,176,0.55)';
    c.lineWidth = Math.max(1, h * 0.035);
    rrect(c, 3, 3, w - 6, h - 6, Math.min(4, h * 0.14)); c.stroke();
    const size = sub ? h * 0.40 : h * 0.56;
    const y = sub ? h * 0.36 : h * 0.52;
    // engraved: a light offset under the ink on a dark plate, a dark one on bone
    type(c, text, w / 2, y + 1, size, bone ? 'rgba(255,255,255,0.35)' : 'rgba(0,0,0,0.6)', { track });
    type(c, text, w / 2, y, size, ink, { track });
    if (sub) type(c, sub, w / 2, h * 0.74, h * 0.26, ink, { weight: 500, track: track * 0.6 });
    if (screw && w > 3.2 * h) screws(c, w, h, h * 0.3, h * 0.13, A);
    age(c, w, h, A, { scratches: Math.round(w / 60), grime: bone ? 0.16 : 0.10 });
  });
  return name;
}

/** Type alone, on whatever the decal is stuck to. */
function stencil(A, name, text, wm, hm, { ink = 'bone', px = 5000, bridges = true, wear = 0.5, font = FONT, weight = 800 } = {}) {
  const w = wm * px, h = hm * px;
  A.draw(name, w, h, (c) => {
    const col = ink === 'bone' ? BONE_INK : ink === 'oxide' ? OXIDE : CHAR_INK;
    type(c, text, w / 2, h * 0.52, h * 0.78, col, { weight, track: h * 0.06, font });
    c.save();
    c.globalCompositeOperation = 'destination-out';
    if (bridges) {
      c.fillStyle = '#000';
      c.fillRect(0, h * 0.36, w, Math.max(1, h * 0.05));
      c.fillRect(0, h * 0.64, w, Math.max(1, h * 0.05));
    }
    // rubbed: the paint has gone in patches, more at the ends
    const n = Math.floor(w * h * 0.004 * wear);
    for (let i = 0; i < n; i++) {
      const x = A.rnd() * w, y = A.rnd() * h;
      const edge = Math.abs(x / w - 0.5) * 2;
      if (A.rnd() > 0.35 + edge * 0.6) continue;
      c.beginPath(); c.arc(x, y, 0.6 + A.rnd() * 1.6, 0, 6.2832); c.fill();
    }
    c.restore();
  });
  return name;
}

/** Oxide-and-charcoal diagonal stripes as a frame with a clear window. */
function hazard(A, name, wm, hm, iwm, ihm, { px = 5000 } = {}) {
  const w = wm * px, h = hm * px, iw = iwm * px, ih = ihm * px;
  A.draw(name, w, h, (c) => {
    c.fillStyle = CHAR;
    c.fillRect(0, 0, w, h);
    c.save();
    c.beginPath(); c.rect(0, 0, w, h); c.clip();
    c.fillStyle = OXIDE;
    const p = Math.max(8, h * 0.28);
    for (let x = -h; x < w + h; x += p * 2) {
      c.beginPath();
      c.moveTo(x, 0); c.lineTo(x + p, 0); c.lineTo(x + p - h, h); c.lineTo(x - h, h);
      c.closePath(); c.fill();
    }
    c.restore();
    // the window
    c.save();
    c.globalCompositeOperation = 'destination-out';
    c.fillRect((w - iw) / 2, (h - ih) / 2, iw, ih);
    c.restore();
    c.strokeStyle = 'rgba(0,0,0,0.6)';
    c.lineWidth = 2;
    c.strokeRect((w - iw) / 2, (h - ih) / 2, iw, ih);
    c.strokeRect(1, 1, w - 2, h - 2);
    age(c, w, h, A, { scratches: 10, grime: 0.18, chip: 0.9, light: '#d8b89a' });
  });
  return name;
}

/** Throttle detent scale: three captions up the strip, ticks down the inboard edge. */
function detents(A, name, wm, hm, { px = 5000 } = {}) {
  const w = wm * px, h = hm * px;
  A.draw(name, w, h, (c) => {
    c.fillStyle = BONE_INK;
    c.fillRect(w - 4, 0, 2, h);
    const labels = [['BST', 0.12], ['CRZ', 0.50], ['IDLE', 0.88]];
    for (const [t, f] of labels) {
      c.fillRect(w - 16, h * f - 1, 12, 2);
      type(c, t, w * 0.40, h * f, h * 0.075, BONE_INK, { weight: 800, track: 1 });
    }
    for (let i = 0; i <= 12; i++) {
      const y = h * (0.12 + 0.76 * i / 12);
      c.fillRect(w - 10, y - 0.5, 6, 1);
    }
    c.save();
    c.globalCompositeOperation = 'destination-out';
    for (let i = 0; i < w * h * 0.001; i++) {
      c.beginPath(); c.arc(A.rnd() * w, A.rnd() * h, 0.6 + A.rnd() * 1.2, 0, 6.2832); c.fill();
    }
    c.restore();
  });
  return name;
}

/**
 * A bearing scale on the pedestal plate, outside the radar well's bezel.
 *
 * Drawn in the decal's own metres: the well centre is at (cx, cy) relative to
 * the decal's centre, x right, y up (y is forward on the plate, since the quad
 * is placed with up = -Z). Ticks every five degrees, numerals every thirty,
 * bearing 000 forward and 090 to starboard, only where the plate is actually
 * flat — which the caller expresses through the cell's extent.
 */
function bearingArc(A, name, wm, hm, cx, cy, r0, r1, { px = 3000, a0 = 0, a1 = 360 } = {}) {
  const w = wm * px, h = hm * px;
  A.draw(name, w, h, (c) => {
    const X = (mx) => (mx + wm / 2) * px;
    const Y = (my) => (hm / 2 - my) * px;
    c.strokeStyle = BONE_INK;
    c.fillStyle = BONE_INK;
    c.lineWidth = 2;
    const inA = (deg) => {
      let d = ((deg - a0) % 360 + 360) % 360;
      return d <= ((a1 - a0) % 360 + 360) % 360;
    };
    // the rim line
    c.beginPath();
    c.arc(X(cx), Y(cy), r0 * px, -(a1 - 90) * Math.PI / 180, -(a0 - 90) * Math.PI / 180);
    c.stroke();
    for (let b = 0; b < 360; b += 5) {
      if (!inA(b)) continue;
      const a = b * Math.PI / 180;
      const dx = Math.sin(a), dy = Math.cos(a);
      const l = b % 30 === 0 ? r1 - r0 : b % 10 === 0 ? (r1 - r0) * 0.62 : (r1 - r0) * 0.36;
      c.lineWidth = b % 30 === 0 ? 3 : 1.5;
      c.beginPath();
      c.moveTo(X(cx + dx * r0), Y(cy + dy * r0));
      c.lineTo(X(cx + dx * (r0 + l)), Y(cy + dy * (r0 + l)));
      c.stroke();
      if (b % 30 === 0) {
        const rt = r1 + 0.009;
        c.save();
        c.translate(X(cx + dx * rt), Y(cy + dy * rt));
        c.rotate(a);
        type(c, String(b).padStart(3, '0'), 0, 0, 0.0075 * px, BONE_INK, { weight: 700, track: 1 });
        c.restore();
      }
    }
    c.save();
    c.globalCompositeOperation = 'destination-out';
    for (let i = 0; i < w * h * 0.0006; i++) {
      c.beginPath(); c.arc(A.rnd() * w, A.rnd() * h, 0.5 + A.rnd() * 1.3, 0, 6.2832); c.fill();
    }
    c.restore();
  });
  return name;
}

/** Hand wear: paint rubbed back toward primer where a glove rests. */
function wear(A, name, wm, hm, { px = 2500, k = 0.30 } = {}) {
  const w = wm * px, h = hm * px;
  A.draw(name, w, h, (c) => {
    const g = c.createRadialGradient(w / 2, h / 2, 0, w / 2, h / 2, Math.min(w, h) / 2);
    g.addColorStop(0, `rgba(196,190,178,${k})`);
    g.addColorStop(0.55, `rgba(196,190,178,${k * 0.45})`);
    g.addColorStop(1, 'rgba(196,190,178,0)');
    c.fillStyle = g;
    c.beginPath(); c.ellipse(w / 2, h / 2, w / 2, h / 2, 0, 0, 6.2832); c.fill();
    c.save();
    c.globalCompositeOperation = 'destination-out';
    for (let i = 0; i < w * h * 0.02; i++) {
      c.beginPath(); c.arc(A.rnd() * w, A.rnd() * h, 0.5 + A.rnd() * 1.5, 0, 6.2832); c.fill();
    }
    c.restore();
  });
  return name;
}

/** A strip of inspection tape with a scrawl on it. */
function tape(A, name, text, wm, hm, { px = 5000 } = {}) {
  const w = wm * px, h = hm * px;
  A.draw(name, w, h, (c) => {
    c.fillStyle = '#d9d0b8';
    // torn ends
    c.beginPath();
    c.moveTo(4, 0);
    for (let y = 0; y <= h; y += h / 6) c.lineTo(A.rnd() * 5, y);
    c.lineTo(w - 4, h);
    for (let y = h; y >= 0; y -= h / 6) c.lineTo(w - A.rnd() * 5, y);
    c.closePath(); c.fill();
    c.fillStyle = 'rgba(120,60,30,0.35)';
    c.fillRect(0, h * 0.42, w, 1.5);
    type(c, text, w / 2, h * 0.5, h * 0.62, '#3a3028', { weight: 400, font: HAND });
    age(c, w, h, A, { scratches: 2, grime: 0.2, chip: 0.3 });
  });
  return name;
}

/* --------------------------------------------------------------- frames */

/** Interior.js's panel frame: Euler XYZ of (rx, ry) about an origin. */
function frame(o, rx, ry) {
  const m = new THREE.Matrix4().makeRotationFromEuler(new THREE.Euler(rx, ry, 0, 'XYZ'));
  const u = new THREE.Vector3(1, 0, 0).applyMatrix4(m);
  const v = new THREE.Vector3(0, 1, 0).applyMatrix4(m);
  const n = new THREE.Vector3(0, 0, 1).applyMatrix4(m);
  const O = new THREE.Vector3().fromArray(o);
  return {
    u, v, n,
    at: (a, b, d) => O.clone().addScaledVector(u, a).addScaledVector(v, b).addScaledVector(n, d),
  };
}

const MAIN = frame([0, 0.805, -6.30], -0.60, 0);
const PORT = frame([-0.735, 0.775, -6.24], -0.60, 0.42);
const STBD = frame([0.735, 0.775, -6.24], -0.60, -0.42);
const LOWER = frame([0, 0.858, -5.4625], -0.534, 0);
const FACE = 0.024;          // screen_bay's fascia front, in panel n
const LIFT = 0.0008;         // how proud a decal stands

/* -------------------------------------------------------------- the mesh */

export function buildConsoleDecals() {
  const A = new Atlas(2048);
  const parts = [];
  const V = (x, y, z) => new THREE.Vector3(x, y, z);

  /**
   * One quad. `up` is the direction the print's top edge points, in world;
   * it is projected into the plane of `n`.
   */
  const placements = [];
  const put = (name, pos, n, up, wm, hm) => placements.push({ name, pos, n, up, wm, hm });
  const place = ({ name, pos, n, up, wm, hm }) => {
    const r = A.rects.get(name);
    if (!r) throw new Error('no decal ' + name);
    const geo = new THREE.PlaneGeometry(wm, hm, 1, 1);
    const uv = geo.attributes.uv;
    for (let i = 0; i < uv.count; i++) {
      uv.setXY(i, r.u0 + uv.getX(i) * (r.u1 - r.u0), r.v0 + uv.getY(i) * (r.v1 - r.v0));
    }
    const N = n.clone().normalize();
    const U = up.clone().addScaledVector(N, -up.dot(N)).normalize();
    const R = new THREE.Vector3().crossVectors(U, N).normalize();
    const m = new THREE.Matrix4().makeBasis(R, U, N);
    m.setPosition(pos.clone().addScaledVector(N, LIFT));
    geo.applyMatrix4(m);
    parts.push(geo);
  };

  /* ===================================================== port console wing */
  plate(A, 'port_pad', 'PORT CONSOLE   ·   BUS A', 0.118, 0.011, { bg: 'char', track: 2, screw: false });
  put('port_pad', PORT.at(-0.23, 0.217, FACE + 0.0048), PORT.n, PORT.v, 0.118, 0.011);
  plate(A, 'port_ties', 'ELECTRICAL   ·   BUS TIES', 0.19, 0.009, { bg: 'char', track: 2 });
  put('port_ties', PORT.at(-0.055, -0.2085, FACE), PORT.n, PORT.v, 0.19, 0.009);
  ['GEN 1', 'GEN 2', 'BATT', 'EXT'].forEach((t, i) => {
    plate(A, 'port_sw' + i, t, 0.040, 0.009, { bg: 'bone', track: 1, screw: false });
    put('port_sw' + i, PORT.at(-0.127 + i * 0.048, -0.343, FACE), PORT.n, PORT.v, 0.040, 0.009);
  });
  stencil(A, 'port_id', 'IS · 1101   PORT', 0.15, 0.012, { ink: 'bone', wear: 0.9 });
  put('port_id', PORT.at(-0.335, 0.02, FACE), PORT.n, PORT.u.clone().negate(), 0.15, 0.012);
  tape(A, 'port_tape', 'insp 22·09  ok', 0.062, 0.014);
  put('port_tape', PORT.at(-0.30, -0.255, FACE), PORT.n, PORT.v, 0.062, 0.014);

  /* ================================================ starboard console wing */
  plate(A, 'stbd_pad', 'STBD CONSOLE   ·   BUS B', 0.118, 0.011, { bg: 'char', track: 2, screw: false });
  put('stbd_pad', STBD.at(0.23, 0.217, FACE + 0.0048), STBD.n, STBD.v, 0.118, 0.011);
  plate(A, 'stbd_fold', 'FOLD DRIVE   ARM', 0.052, 0.009, { bg: 'bone', track: 1, screw: false });
  put('stbd_fold', STBD.at(0.148, -0.337, FACE), STBD.n, STBD.v, 0.052, 0.009);
  hazard(A, 'stbd_haz', 0.054, 0.046, 0.032, 0.026);
  put('stbd_haz', STBD.at(0.148, -0.288, FACE), STBD.n, STBD.v, 0.054, 0.046);
  plate(A, 'stbd_gauge', 'CABIN   kPa', 0.062, 0.009, { bg: 'char', track: 1, screw: false });
  put('stbd_gauge', STBD.at(0.262, -0.348, FACE), STBD.n, STBD.v, 0.062, 0.009);
  plate(A, 'stbd_keys', 'DATA ENTRY   ·   NAV', 0.16, 0.009, { bg: 'char', track: 2 });
  put('stbd_keys', STBD.at(-0.138, -0.2085, FACE), STBD.n, STBD.v, 0.16, 0.009);
  const KEYS = [['7', '8', '9', '0'], ['4', 'ENT', '6', 'CLR'], ['1', '2', '3', 'FN']];
  KEYS.forEach((row, ri) => row.forEach((k, c) => {
    const r = 2 - ri;
    const acc = (r * 4 + c) === 5;
    stencil(A, `key${r}${c}`, k, 0.024, 0.016, { ink: acc ? 'bone' : 'char', bridges: false, wear: 0.15, weight: 700 });
    put(`key${r}${c}`, STBD.at(-0.222 + c * 0.056, -0.324 + r * 0.050, 0.040), STBD.n, STBD.v, 0.024, 0.016);
  }));
  stencil(A, 'stbd_id', 'IS · 1101   STBD', 0.15, 0.012, { ink: 'bone', wear: 0.7 });
  put('stbd_id', STBD.at(0.335, 0.02, FACE), STBD.n, STBD.u, 0.15, 0.012);

  /* ============================================ the glareshield's aft band
     Fourteen millimetres of near-vertical casting between the fascia's top
     edge and the crown roll. Positions and normals are measured hits. */
  plate(A, 'coam_a', 'DEMIST  ·  PORT', 0.072, 0.009, { bg: 'char', track: 2, screw: false });
  put('coam_a', V(-0.7331, 1.0535, -6.4023), V(0.205, 0.07, 0.976), V(0, 1, 0), 0.072, 0.009);
  plate(A, 'coam_b', 'GLARESHIELD  ·  NO STOWAGE', 0.094, 0.010, { bg: 'char', track: 2, screw: false });
  put('coam_b', V(-0.465, 1.0585, -6.4481), V(0.131, 0, 0.991), V(0, 1, 0), 0.094, 0.010);
  plate(A, 'coam_c', 'VENT  ·  SEL', 0.070, 0.010, { bg: 'char', track: 2, screw: false });
  put('coam_c', V(0.5397, 1.0598, -6.4375), V(-0.15, 0.015, 0.988), V(0, 1, 0), 0.070, 0.010);
  plate(A, 'coam_d', 'DEMIST  ·  STBD', 0.072, 0.009, { bg: 'char', track: 2, screw: false });
  put('coam_d', V(0.7579, 1.0515, -6.3969), V(-0.219, 0.077, 0.973), V(0, 1, 0), 0.072, 0.009);

  /* ==================================================== the pedestal plate */
  plate(A, 'ped_a', 'TACTICAL PLOT', 0.066, 0.014, { bg: 'bone', sub: 'RANGE SEL · MFD 1', track: 2 });
  put('ped_a', V(-0.235, 0.786, -5.955), V(0, 1, 0), V(0, 0, -1), 0.066, 0.014);
  plate(A, 'ped_b', 'PROJECTOR  P4', 0.066, 0.014, { bg: 'char', sub: 'LENS CLEAN 200 h', track: 2 });
  put('ped_b', V(0.235, 0.786, -5.955), V(0, 1, 0), V(0, 0, -1), 0.066, 0.014);
  /* bearing scale round the well, forward quadrants only: aft of the beam the
     plate rises into the well surround, and the flange covers r < 0.222. The
     decal spans x 0.17..0.26 by z -6.01..-5.73; the well centre is at
     (0, -5.80), so in decal metres it is at (-0.215, -0.07) for starboard. */
  bearingArc(A, 'arc_s', 0.09, 0.28, -0.215, -0.07, 0.228, 0.246, { a0: 40, a1: 105 });
  put('arc_s', V(0.215, 0.786, -5.87), V(0, 1, 0), V(0, 0, -1), 0.09, 0.28);
  bearingArc(A, 'arc_p', 0.09, 0.28, 0.215, -0.07, 0.228, 0.246, { a0: 255, a1: 320 });
  put('arc_p', V(-0.215, 0.786, -5.87), V(0, 1, 0), V(0, 0, -1), 0.09, 0.28);

  /* ====================================================== the lower tray */
  plate(A, 'low_hdr', 'FLIGHT CONTROL UNIT   ·   P3', 0.17, 0.011, { bg: 'char', track: 2 });
  put('low_hdr', LOWER.at(-0.19, 0.055, 0), LOWER.n, LOWER.v, 0.17, 0.011);
  stencil(A, 'low_fold', 'FOLD  ·  SAFE', 0.068, 0.009, { ink: 'bone', bridges: false, wear: 0.3 });
  put('low_fold', LOWER.at(0.023, -0.0697, 0.0058), LOWER.n, LOWER.v, 0.068, 0.009);
  hazard(A, 'low_haz', 0.088, 0.060, 0.072, 0.046);
  put('low_haz', LOWER.at(-0.065, -0.048, 0), LOWER.n, LOWER.v, 0.088, 0.060);

  /* ================================================ the control heads */
  plate(A, 'stick', 'SIDESTICK', 0.064, 0.013, { bg: 'char', sub: 'TRIM CTR  ·  FORCE 12 N', track: 2 });
  put('stick', V(0.356, 0.8556, -5.826), V(0, 1, 0), V(0, 0, -1), 0.064, 0.013);
  detents(A, 'thr', 0.024, 0.10);
  put('thr', V(-0.418, 0.9115, -5.80), V(-0.205, 0.979, 0), V(0, 0, -1), 0.024, 0.10);

  /* ================================================ where the hands go */
  wear(A, 'wear_a', 0.11, 0.08, { k: 0.26 });
  put('wear_a', V(0.356, 0.8556, -5.79), V(0, 1, 0), V(0, 0, -1), 0.11, 0.08);
  wear(A, 'wear_b', 0.07, 0.11, { k: 0.22 });
  put('wear_b', V(-0.292, 0.9105, -5.78), V(0.205, 0.979, 0), V(0, 0, -1), 0.05, 0.11);
  wear(A, 'wear_c', 0.09, 0.05, { k: 0.18 });
  put('wear_c', LOWER.at(-0.20, 0.03, 0), LOWER.n, LOWER.v, 0.09, 0.05);
  put('wear_c', LOWER.at(0.24, 0.02, 0), LOWER.n, LOWER.v, 0.07, 0.05);

  /* ------------------------------------------------------------ assemble */
  A.build();
  placements.forEach(place);
  const merged = mergeGeometries(parts, false);
  parts.forEach((p) => { if (p !== merged) p.dispose(); });

  const tex = new THREE.CanvasTexture(A.canvas);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.anisotropy = 8;
  tex.generateMipmaps = true;
  tex.minFilter = THREE.LinearMipmapLinearFilter;

  const mat = new THREE.MeshStandardMaterial({
    map: tex, transparent: true, depthWrite: false,
    roughness: 0.58, metalness: 0.0, envMapIntensity: 0.18,
    polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2,
  });
  mat.onBeforeCompile = (sh) => { skipDeadLights(sh); };
  stripLogDepth(mat);

  const mesh = new THREE.Mesh(merged, mat);
  mesh.layers.set(INTERIOR_LAYER);
  mesh.frustumCulled = false;
  mesh.userData.noShadow = true;
  mesh.receiveShadow = true;
  mesh.name = 'consoleDecals';
  mesh.userData.atlas = A.canvas;
  return mesh;
}
