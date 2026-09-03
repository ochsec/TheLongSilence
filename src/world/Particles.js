import * as THREE from 'three';
import { HULL_LIGHT } from '../gfx/greeble.js';
import { rockGeometry, rockMaterial } from './Asteroids.js';
import { LOGD_V_PARS, LOGD_V, LOGD_F_PARS, LOGD_F } from '../gfx/glsl/noise.js';

/* ============================================================================
   Matter near the hull.

   Everything that moved around this ship used to be emissive geometry: the
   torch is a cone, the beacons are quads, the dust is a line field. What sells
   a spacecraft in a photograph is the *stuff* — a thruster puff that catches
   the key and drifts, a spray of embers off the drive, frost venting from a
   relief valve and glinting as it tumbles, a shard of something going past the
   lens. None of it is bright and none of it is big; all of it moves.

   Four populations, three draws:

     puffs   RCS exhaust. Cold gas, lit like a cloud: a sphere normal from the
             sprite footprint against the key, planetshine as fill. Fired from
             the four quads by the same commands the flight model integrates,
             so a yaw fires the bow and the stern in opposite senses and a
             translation fires everything the same way. Premultiplied alpha.
     embers  Unburnt droplets off the torch, hot for half a second. Additive,
             authored in HDR so the bright ones clip and bloom.
     frost   A relief valve on the flank vents every few seconds. Ice, so it
             is a *glint*: a hard specular flash as each crystal turns through
             the sun, on an otherwise faint grain. Additive.
     shards  Debris in the near field, a wrapped box around the ship like the
             dust but two orders of magnitude sparser and *lit*: tumbling
             flecks that flash as a facet passes the sun. World space.

   The hull-local sets ride under ship.object in hull metres scaled to world
   units, so they turn with the ship and a puff fired from a bow quad stays on
   the bow. Sprites are floored at three pixels with the flux conserved — a
   sub-pixel sprite is not dim, it is absent (see the beacon shader in Fleet.js
   and the motes in Asteroids.js for the same rule).
   ========================================================================== */

const M = 0.001;                     // hull metres -> world units

// hull-local positions, metres. The carved hull's RCS quads (hull.js) and the
// nacelle throats (plume cones start 7.4 m aft of these, pointing +Z).
const RCS = [
  { p: [4.6, 2.6, -44], bow: true, side: 1 },
  { p: [-4.6, 2.6, -44], bow: true, side: -1 },
  { p: [5.6, 3.6, 6], bow: false, side: 1 },
  { p: [-5.6, 3.6, 6], bow: false, side: -1 },
];
// the bell mouths: the carved bell runs z 23.6 (throat) to 28.6 (lip)
const NACELLES = [[11.0, -3.4, 28.6], [-11.0, -3.4, 28.6]];
const VENTS = [
  { p: [5.4, 0.4, -12.0], d: [1.0, 0.35, 0.1] },
  { p: [-5.4, -1.2, -4.0], d: [-1.0, -0.2, 0.15] },
];

/* ---------------------------------------------------------------- shaders */

const SPRITE_VERT = /* glsl */`
${LOGD_V_PARS}
attribute vec4 aData;      // size (local units), fade 0..1, kind, seed
uniform float uScale;      // drawing-buffer height * 0.5 * P[1][1]
uniform float uUnit;       // local units -> world units (the group's scale)
uniform float uTime;
varying float vFade;
varying float vKind;
varying float vSeed;
varying float vSpread;
varying vec3  vVdir;
void main(){
  vec4 mv = modelViewMatrix * vec4(position, 1.0);
  float dv = max(length(mv.xyz), 1e-4);
  /* The pools under the ship are authored in hull metres and ride a group
     scaled by M; the position picks the scale up through modelViewMatrix but
     a size attribute does not. Without uUnit a 20 cm ember was a 200 m
     sprite — clamped to 96 px, hundreds of them overlapping into two soft
     orange balls that were what the whole drive read as from the chase
     camera. */
  float px = aData.x * uUnit * uScale / dv;
  // three pixels, and the flux paid back: widening a sprite dims it by the
  // area it gained, short of exact so the faint end still exists
  const float MIN_PX = 3.0;
  float want = max(px, MIN_PX);
  vSpread = pow((px*px)/(want*want), 0.60);
  gl_PointSize = min(want, 96.0);
  vFade = aData.y;
  vKind = aData.z;
  vSeed = aData.w;
  vVdir = normalize(mv.xyz);
  gl_Position = projectionMatrix * mv;
  ${LOGD_V}
}
`;

/* Lit gas: a sphere normal from the footprint, the key from the hull's own
   light block (view space), planetshine as the fill. Premultiplied, so the
   colour is already scaled by alpha and the blend is ONE, ONE_MINUS_SRC_ALPHA. */
const PUFF_FRAG = /* glsl */`
precision highp float;
${LOGD_F_PARS}
uniform vec3  uSunV;
uniform vec3  uSunTint;
uniform vec3  uBounce;
uniform float uTime;
varying float vFade;
varying float vKind;
varying float vSeed;
varying float vSpread;
varying vec3  vVdir;
float h21(vec2 p){ return fract(sin(dot(p, vec2(127.1, 311.7)))*43758.5453); }
float vn(vec2 p){
  vec2 i = floor(p), f = fract(p); f = f*f*(3.0-2.0*f);
  return mix(mix(h21(i), h21(i+vec2(1,0)), f.x), mix(h21(i+vec2(0,1)), h21(i+vec2(1,1)), f.x), f.y);
}
void main(){
  ${LOGD_F}
  vec2 d = (gl_PointCoord - 0.5)*2.0;
  float r2 = dot(d, d);
  if(r2 > 1.0) discard;
  // a lumpy edge: gas is never a disc
  float n = vn(d*2.6 + vSeed*17.0 + uTime*0.4)*0.55 + vn(d*6.1 - vSeed*9.0)*0.45;
  float edge = 1.0 - smoothstep(0.10 + n*0.55, 1.0, sqrt(r2));
  /* Faint. A thruster firing in vacuum is a cone of gas a few molecules
     thick that you see only because a hundred of them overlap; each sprite
     is nearly transparent and the plume is the sum. At 0.55 they were
     marshmallows. */
  float a = edge * vFade * vSpread * (vKind < 0.5 ? 0.09 : 0.05);
  vec3 N = vec3(d.x, -d.y, sqrt(max(0.0, 1.0 - r2)));
  float ndl = max(dot(N, uSunV), 0.0);
  // forward scatter: a puff between the eye and the key glows at the rim
  float fwd = pow(max(dot(-vVdir, uSunV), 0.0), 4.0);
  vec3 alb = vec3(0.86, 0.88, 0.92);
  vec3 col = alb*(uSunTint*(0.30 + ndl*0.45 + fwd*1.2) + uBounce*6.0 + vec3(0.010, 0.012, 0.016));
  gl_FragColor = vec4(col*a, a);
}
`;

/* Additive sparks: embers off the torch, frost glinting, shards flashing. */
const SPARK_FRAG = /* glsl */`
precision highp float;
${LOGD_F_PARS}
uniform vec3  uSunV;
uniform vec3  uSunTint;
uniform vec3  uBounce;
uniform float uTime;
varying float vFade;
varying float vKind;
varying float vSeed;
varying float vSpread;
varying vec3  vVdir;
void main(){
  ${LOGD_F}
  vec2 d = (gl_PointCoord - 0.5)*2.0;
  float r2 = dot(d, d);
  if(r2 > 1.0) discard;
  float r = sqrt(r2);
  float core = exp(-r2*6.0);
  float skirt = exp(-r2*1.6)*0.30;
  vec3 col = vec3(0.0);
  if(vKind < 0.5){
    /* ember: a droplet of hot plasma leaving the core, white at birth and
       cooling through the recombination blue to violet, gone. There is no
       soot in a fusion exhaust, so nothing here is ever orange — the orange
       the old ramp cooled through was the one warm thing in the frame and it
       read as sparks off a grinder. Authored in HDR: the young ones clip. */
    float t = 1.0 - vFade;
    vec3 hot = vec3(1.00, 0.97, 0.94), warm = vec3(0.55, 0.72, 1.00), cold = vec3(0.22, 0.20, 0.60);
    vec3 c = mix(hot, warm, smoothstep(0.0, 0.35, t));
    c = mix(c, cold, smoothstep(0.35, 1.0, t));
    float k = pow(vFade, 2.2)*(1.0 - smoothstep(0.85, 1.0, t));
    col = c*(core + skirt)*k*40.0;
  } else if(vKind < 1.5){
    // frost: a faint lit grain and a hard flash when a facet turns to the key
    float ph = fract(vSeed*7.31 + uTime*(0.6 + vSeed*1.9));
    float flash = pow(smoothstep(0.965, 1.0, 1.0 - abs(ph*2.0 - 1.0)), 2.0);
    float sun = max(dot(vec3(d.x, -d.y, sqrt(max(0.0, 1.0 - r2))), uSunV), 0.0);
    // a grain you can barely see, and one in thirty flashing as its facet
    // crosses the key. The brightness is in the count, not the crystal.
    col = uSunTint*(0.012*sun*(core + skirt) + flash*core*0.6)*vFade + uBounce*0.35*core*vFade;
  } else {
    // shard: a dark fleck lit by the key, flashing as it tumbles
    float ph = fract(vSeed*3.17 + uTime*(0.25 + vSeed*0.9));
    float flash = pow(smoothstep(0.86, 1.0, 1.0 - abs(ph*2.0 - 1.0)), 1.5);
    float sun = max(dot(vec3(d.x, -d.y, sqrt(max(0.0, 1.0 - r2))), uSunV), 0.0);
    col = (uSunTint*(0.22*sun + flash*0.9) + uBounce*4.0)*(core + skirt)*vFade;
  }
  gl_FragColor = vec4(col*vSpread, 1.0);
}
`;

/* The shards live in a wrapped box around the ship, in world units, so the
   position is folded in the vertex stage like the dust. */
const SHARD_VERT = /* glsl */`
${LOGD_V_PARS}
attribute vec4 aData;
uniform vec3  uOffset;
uniform float uBox;
uniform float uScale;
uniform float uFade;
varying float vFade;
varying float vKind;
varying float vSeed;
varying float vSpread;
varying vec3  vVdir;
void main(){
  float L = uBox;
  vec3 p = mod(position - uOffset + L*0.5, L) - L*0.5;
  vec4 mv = modelViewMatrix * vec4(p, 1.0);
  float dv = max(length(mv.xyz), 1e-4);
  float a = (1.0 - smoothstep(L*0.30, L*0.5, dv)) * smoothstep(0.06, 0.20, dv);
  float px = aData.x * uScale / dv;
  const float MIN_PX = 3.0;
  float want = max(px, MIN_PX);
  vSpread = pow((px*px)/(want*want), 0.60);
  gl_PointSize = min(want, 40.0);
  vFade = a * uFade;
  vKind = 2.0;
  vSeed = aData.w;
  vVdir = normalize(mv.xyz);
  gl_Position = projectionMatrix * mv;
  ${LOGD_V}
}
`;


/* Wisps: the parallax layer. Interstellar dust is not a backdrop, it is a
   medium the ship moves through, and the one cue for that is near-field
   structure sliding against the far field. Large, very faint, forward-lit
   puffs in a box tens of kilometres across; at cruise they drift past over
   seconds, at rest they hang. Additive and dim enough that the void stays
   teal-black — they exist to *move*, not to be seen still. */
const WISP_FRAG = /* glsl */`
precision highp float;
${LOGD_F_PARS}
uniform vec3  uSunV;
uniform vec3  uSunTint;
uniform vec3  uTint;
uniform float uTime;
varying float vFade;
varying float vKind;
varying float vSeed;
varying float vSpread;
varying vec3  vVdir;
float h21(vec2 p){ return fract(sin(dot(p, vec2(127.1, 311.7)))*43758.5453); }
float vn(vec2 p){
  vec2 i = floor(p), f = fract(p); f = f*f*(3.0-2.0*f);
  return mix(mix(h21(i), h21(i+vec2(1,0)), f.x), mix(h21(i+vec2(0,1)), h21(i+vec2(1,1)), f.x), f.y);
}
void main(){
  ${LOGD_F}
  vec2 d = (gl_PointCoord - 0.5)*2.0;
  float r2 = dot(d, d);
  if(r2 > 1.0) discard;
  float n = vn(d*1.8 + vSeed*31.0)*0.6 + vn(d*4.3 + vSeed*7.0)*0.4;
  float body = pow(max(0.0, 1.0 - r2), 1.6) * (0.55 + 0.9*n);
  float fwd = pow(max(dot(-vVdir, uSunV), 0.0), 3.0);
  vec3 col = uTint*(0.10 + fwd*0.35);
  gl_FragColor = vec4(col*body*vFade*vSpread, 1.0);
}
`;

/* ------------------------------------------------------------------ pools */

class Pool {
  constructor(n, kind) {
    this.n = n;
    this.kind = kind;
    this.pos = new Float32Array(n * 3);
    this.vel = new Float32Array(n * 3);
    this.age = new Float32Array(n);
    this.life = new Float32Array(n);
    this.size0 = new Float32Array(n);
    this.size1 = new Float32Array(n);
    this.data = new Float32Array(n * 4);   // size, fade, kind, seed
    this.alive = 0;
    this.head = 0;
    for (let i = 0; i < n; i++) { this.age[i] = 1; this.life[i] = 1; this.data[i * 4 + 1] = 0; }
    const geo = new THREE.BufferGeometry();
    this.posAttr = new THREE.BufferAttribute(this.pos, 3);
    this.dataAttr = new THREE.BufferAttribute(this.data, 4);
    this.posAttr.setUsage(THREE.DynamicDrawUsage);
    this.dataAttr.setUsage(THREE.DynamicDrawUsage);
    geo.setAttribute('position', this.posAttr);
    geo.setAttribute('aData', this.dataAttr);
    geo.boundingSphere = new THREE.Sphere(new THREE.Vector3(), 1e9);
    this.geo = geo;
  }
  emit(px, py, pz, vx, vy, vz, life, s0, s1, kind) {
    const i = this.head; this.head = (this.head + 1) % this.n;
    this.pos[i * 3] = px; this.pos[i * 3 + 1] = py; this.pos[i * 3 + 2] = pz;
    this.vel[i * 3] = vx; this.vel[i * 3 + 1] = vy; this.vel[i * 3 + 2] = vz;
    this.age[i] = 0; this.life[i] = life;
    this.size0[i] = s0; this.size1[i] = s1;
    this.data[i * 4 + 2] = kind === undefined ? this.kind : kind;
    this.data[i * 4 + 3] = Math.random();
  }
  /** Integrate; `drag` per second, `shape` maps age fraction to fade. */
  step(dt, drag, shape) {
    const n = this.n, p = this.pos, v = this.vel, d = this.data;
    const k = Math.max(0, 1 - drag * dt);
    for (let i = 0; i < n; i++) {
      let t = this.age[i];
      if (t >= 1) { d[i * 4 + 1] = 0; continue; }
      t += dt / this.life[i];
      this.age[i] = t;
      if (t >= 1) { d[i * 4 + 1] = 0; continue; }
      p[i * 3] += v[i * 3] * dt; p[i * 3 + 1] += v[i * 3 + 1] * dt; p[i * 3 + 2] += v[i * 3 + 2] * dt;
      v[i * 3] *= k; v[i * 3 + 1] *= k; v[i * 3 + 2] *= k;
      d[i * 4] = this.size0[i] + (this.size1[i] - this.size0[i]) * t;
      d[i * 4 + 1] = shape(t);
    }
    this.posAttr.needsUpdate = true;
    this.dataAttr.needsUpdate = true;
  }
}

const puffShape = (t) => (t < 0.12 ? t / 0.12 : 1 - (t - 0.12) / 0.88);
const emberShape = (t) => 1 - t;
const frostShape = (t) => Math.min(1, t * 6) * (1 - t * t);

function spriteMat(frag, blending) {
  const m = new THREE.ShaderMaterial({
    vertexShader: SPRITE_VERT, fragmentShader: frag,
    transparent: true, depthWrite: false, depthTest: true,
    uniforms: {
      uScale: { value: 500 },
      uUnit: { value: M },
      uTime: { value: 0 },
      uSunV: HULL_LIGHT.uSunV,
      uSunTint: HULL_LIGHT.uSunTint,
      uBounce: HULL_LIGHT.uBounce,
    },
  });
  if (blending === 'add') {
    m.blending = THREE.AdditiveBlending;
  } else {
    // premultiplied alpha
    m.blending = THREE.CustomBlending;
    m.blendEquation = THREE.AddEquation;
    m.blendSrc = THREE.OneFactor;
    m.blendDst = THREE.OneMinusSrcAlphaFactor;
    m.blendSrcAlpha = THREE.OneFactor;
    m.blendDstAlpha = THREE.OneMinusSrcAlphaFactor;
  }
  return m;
}

export class SpaceParticles {
  /**
   * @param ship     the Ship — quats, throttle/power, RCS commands
   * @param quality  'low' | 'medium' | 'high'
   */
  constructor(ship, quality = 'high') {
    this.ship = ship;
    const low = quality === 'low', hi = quality === 'high';
    this.puffs = new Pool(low ? 260 : hi ? 700 : 450, 0);
    this.embers = new Pool(low ? 300 : hi ? 900 : 600, 0);
    this.frost = new Pool(low ? 260 : hi ? 700 : 450, 1);

    // one group under the ship, hull metres scaled to world units
    this.local = new THREE.Group();
    this.local.scale.setScalar(M);
    this.local.frustumCulled = false;

    this.puffMat = spriteMat(PUFF_FRAG, 'premul');
    this.sparkMat = spriteMat(SPARK_FRAG, 'add');
    const mk = (pool, mat, order) => {
      const pts = new THREE.Points(pool.geo, mat);
      pts.frustumCulled = false;
      pts.renderOrder = order;
      this.local.add(pts);
      return pts;
    };
    this.puffPts = mk(this.puffs, this.puffMat, 11);
    this.emberPts = mk(this.embers, this.sparkMat, 13);
    this.frostPts = mk(this.frost, this.sparkMat, 13);

    // ---- shards: a sparse wrapped box in world units
    {
      const n = low ? 60 : hi ? 180 : 120;
      const box = 0.9;              // 900 m on a side
      const pos = new Float32Array(n * 3), dat = new Float32Array(n * 4);
      for (let i = 0; i < n; i++) {
        pos[i * 3] = (Math.random() - 0.5) * box;
        pos[i * 3 + 1] = (Math.random() - 0.5) * box;
        pos[i * 3 + 2] = (Math.random() - 0.5) * box;
        const r = Math.random();
        dat[i * 4] = (0.15 + r * r * 1.1) * M;   // 0.15 - 1.25 m
        dat[i * 4 + 1] = 1; dat[i * 4 + 2] = 2; dat[i * 4 + 3] = Math.random();
      }
      const geo = new THREE.BufferGeometry();
      geo.setAttribute('position', new THREE.BufferAttribute(pos, 3));
      geo.setAttribute('aData', new THREE.BufferAttribute(dat, 4));
      geo.boundingSphere = new THREE.Sphere(new THREE.Vector3(), 1e9);
      this.shardMat = new THREE.ShaderMaterial({
        vertexShader: SHARD_VERT, fragmentShader: SPARK_FRAG,
        transparent: true, depthWrite: false, depthTest: true,
        blending: THREE.AdditiveBlending,
        uniforms: {
          uOffset: { value: new THREE.Vector3() },
          uBox: { value: box },
          uScale: { value: 500 },
          uFade: { value: 1 },
          uTime: { value: 0 },
          uSunV: HULL_LIGHT.uSunV,
          uSunTint: HULL_LIGHT.uSunTint,
          uBounce: HULL_LIGHT.uBounce,
        },
      });
      this.shardBox = box;
      this.shards = new THREE.Points(geo, this.shardMat);
      this.shards.frustumCulled = false;
      this.shards.renderOrder = 9;
      this.world = new THREE.Group();
      this.world.add(this.shards);
    }

    // ---- wisps: the parallax layer, tens of kilometres across
    {
      const n = low ? 60 : hi ? 150 : 100;
      const box = 60;               // 60 km on a side
      const pos = new Float32Array(n * 3), dat = new Float32Array(n * 4);
      for (let i = 0; i < n; i++) {
        pos[i * 3] = (Math.random() - 0.5) * box;
        pos[i * 3 + 1] = (Math.random() - 0.5) * box;
        pos[i * 3 + 2] = (Math.random() - 0.5) * box;
        const r = Math.random();
        dat[i * 4] = 0.5 + r * r * 3.5;        // 0.5 - 4 km across
        dat[i * 4 + 1] = 1; dat[i * 4 + 2] = 3; dat[i * 4 + 3] = Math.random();
      }
      const geo = new THREE.BufferGeometry();
      geo.setAttribute('position', new THREE.BufferAttribute(pos, 3));
      geo.setAttribute('aData', new THREE.BufferAttribute(dat, 4));
      geo.boundingSphere = new THREE.Sphere(new THREE.Vector3(), 1e9);
      this.wispMat = new THREE.ShaderMaterial({
        vertexShader: SHARD_VERT, fragmentShader: WISP_FRAG,
        transparent: true, depthWrite: false, depthTest: true,
        blending: THREE.AdditiveBlending,
        uniforms: {
          uOffset: { value: new THREE.Vector3() },
          uBox: { value: box },
          uScale: { value: 500 },
          uFade: { value: 1 },
          uTime: { value: 0 },
          uSunV: HULL_LIGHT.uSunV,
          uSunTint: HULL_LIGHT.uSunTint,
          uBounce: HULL_LIGHT.uBounce,
          uTint: { value: new THREE.Color(0.030, 0.048, 0.078) },
        },
      });
      this.wispBox = box;
      this.wisps = new THREE.Points(geo, this.wispMat);
      this.wisps.frustumCulled = false;
      this.wisps.renderOrder = 5;
      this.world.add(this.wisps);
    }

    /* ---- debris: real geometry. A sprite cannot tumble and a fleck that
       does not tumble does not read as a thing. Forty-odd chips of carved
       rock, half a metre to five, in a box a kilometre across around the
       ship, wrapped on the CPU the way the dust is wrapped in its shader.
       The same rock material as the belts, so they shade, rim and glint like
       stone rather than like sprites. */
    {
      const n = low ? 50 : hi ? 150 : 100;
      const box = 0.8;
      this.debrisBox = box;
      this.debrisN = n;
      const geo = rockGeometry(9173, { detail: 2, flat: true, cuts: 6, cutMin: 0.5, cutSpan: 0.34, craters: 0 });
      this.debrisMat = rockMaterial(new THREE.Color(0x5e5a54));
      const a0 = new THREE.InstancedBufferAttribute(new Float32Array(n * 4), 4);
      const a1 = new THREE.InstancedBufferAttribute(new Float32Array(n * 4), 4);
      geo.setAttribute('aRock0', a0);
      geo.setAttribute('aRock1', a1);
      this.debris = new THREE.InstancedMesh(geo, this.debrisMat, n);
      this.debris.frustumCulled = false;
      this.debris.instanceMatrix.setUsage(THREE.DynamicDrawUsage);
      this._db = [];
      for (let i = 0; i < n; i++) {
        const r = Math.random();
        this._db.push({
          b: new THREE.Vector3((Math.random() - 0.5) * box, (Math.random() - 0.5) * box, (Math.random() - 0.5) * box),
          q: new THREE.Quaternion().setFromEuler(new THREE.Euler(Math.random() * 6.3, Math.random() * 6.3, Math.random() * 6.3)),
          w: new THREE.Vector3((Math.random() - 0.5) * 1.6, (Math.random() - 0.5) * 1.6, (Math.random() - 0.5) * 1.6),
          s: (0.7 + r * r * 7.5) * M,     // 0.7 - 8 m
        });
        a0.setXYZW(i, Math.random() * 40, Math.random() * 40, Math.random() * 40, 0.15 + Math.random() * 0.3);
        const roll = Math.random();
        a1.setXYZW(i, roll < 0.2 ? 0.7 : 0, roll > 0.85 ? 0.8 : 0, (Math.random() - 0.5) * 0.06, 0.5);
      }
      this.world.add(this.debris);
      this._dm = new THREE.Matrix4(); this._dq = new THREE.Quaternion(); this._de = new THREE.Euler();
      this._dp = new THREE.Vector3(); this._ds = new THREE.Vector3();
    }

    // every sprite material sizes itself from the drawing buffer
    const onBefore = (mat) => (renderer, scene, camera) => {
      const s = renderer.getDrawingBufferSize(this._dbs || (this._dbs = new THREE.Vector2()));
      mat.uniforms.uScale.value = s.y * 0.5 * camera.projectionMatrix.elements[5];
    };
    this.puffPts.onBeforeRender = onBefore(this.puffMat);
    this.emberPts.onBeforeRender = onBefore(this.sparkMat);
    this.frostPts.onBeforeRender = onBefore(this.sparkMat);
    this.shards.onBeforeRender = onBefore(this.shardMat);
    this.wisps.onBeforeRender = onBefore(this.wispMat);

    this._ventT = [3.0, 7.5];
    this._ventOn = [0, 0];
    this._rcsAcc = 0;
    this._emAcc = 0;
    this._lastAng = new THREE.Vector3();
    this.enabled = true;
  }

  /** Puffs from one quad's nozzle along a hull axis (`dx,dy,dz` unit). */
  _puff(q, dx, dy, dz, strength, dt) {
    // 46 puffs a second per active nozzle at full command
    this._rcsAcc += 110 * strength * dt;
    while (this._rcsAcc >= 1) {
      this._rcsAcc -= 1;
      const j = () => (Math.random() - 0.5) * 0.42;
      // the nozzle sits 0.9 m off the quad centre along its own axis
      const px = q.p[0] + dx * 0.9, py = q.p[1] + dy * 0.9, pz = q.p[2] + dz * 0.9;
      const sp = 22 + Math.random() * 14;
      this.puffs.emit(px + j() * 0.2, py + j() * 0.2, pz + j() * 0.2,
        (dx + j()) * sp, (dy + j()) * sp, (dz + j()) * sp,
        0.22 + Math.random() * 0.16, 0.5, 2.4 + Math.random() * 1.8, 0);
    }
  }

  /**
   * @param dt        seconds
   * @param ctrl      {pitch, yaw, roll, strafeX, strafeY} as fed to Ship.update
   * @param time      game time
   * @param shipAbs   ship absolute position (for the shard box)
   */
  update(dt, ctrl, time, shipAbs) {
    const ship = this.ship;
    if (!this.enabled) return;
    dt = Math.min(dt, 0.05);
    const c = ctrl || { pitch: 0, yaw: 0, roll: 0, strafeX: 0, strafeY: 0 };
    const dead = (x) => (Math.abs(x) < 0.12 ? 0 : (Math.abs(x) - 0.12) / 0.88);

    // ---- RCS. Exhaust goes the opposite way to the thrust it produces.
    if (!ship.foldMode) {
      const yaw = dead(c.yaw), pitch = dead(c.pitch), roll = dead(c.roll);
      const sy = Math.sign(c.yaw), sp = Math.sign(c.pitch), sr = Math.sign(c.roll);
      const up = dead(c.strafeY || 0), su = Math.sign(c.strafeY || 0);
      for (const q of RCS) {
        // yaw left (+): bow pushed to -X, so bow exhaust +X; stern the reverse
        if (yaw > 0) this._puff(q, (q.bow ? 1 : -1) * sy, 0, 0, yaw, dt);
        // pitch up (+): bow pushed +Y, so bow exhaust -Y; stern +Y
        if (pitch > 0) this._puff(q, 0, (q.bow ? -1 : 1) * sp, 0, pitch, dt);
        // roll (+): the +X side rises, so +X quads exhaust -Y, -X quads +Y
        if (roll > 0) this._puff(q, 0, -q.side * sr, 0, roll * 0.8, dt);
        // translation: every quad exhausts against the motion
        if (up > 0) this._puff(q, 0, -su, 0, up * 0.9, dt);
      }
    }
    this.puffs.step(dt, 1.6, puffShape);

    /* ---- embers off the torch. Sparse and fast: a few droplets a second
       flung out of the core at a good fraction of the exhaust speed, alive
       for a third of a second. They are a garnish on the plume, not the
       plume — the volume in hull.js is the effect, and at the old 110 a
       second these were most of what the drive looked like. */
    {
      const pw = ship.power || 0;
      const rate = pw > 0.30 ? 14 * Math.min(1.6, pw) : 0;
      this._emAcc += rate * NACELLES.length * dt;
      while (this._emAcc >= 1) {
        this._emAcc -= 1;
        const n = NACELLES[Math.floor(Math.random() * NACELLES.length)];
        const a = Math.random() * Math.PI * 2, rr = 0.4 + Math.random() * 1.0;
        const spd = 90 + Math.random() * 160 * Math.min(1.6, pw);
        this.embers.emit(n[0] + Math.cos(a) * rr * 0.6, n[1] + Math.sin(a) * rr * 0.6, n[2] + Math.random() * 3.0,
          Math.cos(a) * rr * 6.0 + (Math.random() - 0.5) * 4, Math.sin(a) * rr * 6.0 + (Math.random() - 0.5) * 4, spd,
          0.18 + Math.random() * 0.30, 0.30 + Math.random() * 0.35, 0.10);
      }
      this.embers.step(dt, 0.2, emberShape);
    }

    // ---- frost: a valve vents for a second every several seconds
    for (let vi = 0; vi < VENTS.length; vi++) {
      this._ventT[vi] -= dt;
      if (this._ventT[vi] <= 0) { this._ventOn[vi] = 1.1 + Math.random() * 0.6; this._ventT[vi] = 7 + Math.random() * 9; }
      if (this._ventOn[vi] > 0) {
        this._ventOn[vi] -= dt;
        const v = VENTS[vi];
        const n = 120 * dt;
        for (let k = 0; k < n; k++) {
          if (Math.random() > n - k) break;
          const j = () => (Math.random() - 0.5) * 0.7;
          const spd = 3 + Math.random() * 7;
          this.frost.emit(v.p[0], v.p[1], v.p[2],
            (v.d[0] + j()) * spd, (v.d[1] + j()) * spd, (v.d[2] + j()) * spd,
            1.6 + Math.random() * 1.6, 0.03 + Math.random() * 0.06, 0.05);
        }
        // and the mist the crystals ride in: a faint cone, lit like a cloud
        const nm = 26 * dt;
        for (let k = 0; k < nm; k++) {
          if (Math.random() > nm - k) break;
          const j = () => (Math.random() - 0.5) * 0.5;
          const spd = 4 + Math.random() * 5;
          this.puffs.emit(v.p[0], v.p[1], v.p[2],
            (v.d[0] + j()) * spd, (v.d[1] + j()) * spd, (v.d[2] + j()) * spd,
            0.9 + Math.random() * 0.6, 0.6, 4.0 + Math.random() * 2.5, 1);
        }
      }
    }
    this.frost.step(dt, 0.15, frostShape);

    // ---- shards and wisps ride wrapped boxes around the ship
    if (shipAbs) {
      const wrap = (u, L) => u.set(((shipAbs.x % L) + L) % L, ((shipAbs.y % L) + L) % L, ((shipAbs.z % L) + L) % L);
      wrap(this.shardMat.uniforms.uOffset.value, this.shardBox);
      wrap(this.wispMat.uniforms.uOffset.value, this.wispBox);
      // thin out in fold: the tunnel owns the transit
      const want = ship.foldMode ? 0.0 : 1.0;
      for (const m of [this.shardMat, this.wispMat]) {
        const f = m.uniforms.uFade;
        f.value += (want - f.value) * Math.min(1, dt * 3);
      }
      // debris: the same wrap on the CPU, plus a tumble
      const L = this.debrisBox;
      this.debris.position.copy(ship.object.position);
      this.debris.visible = !ship.foldMode;
      for (let i = 0; i < this.debrisN; i++) {
        const d = this._db[i];
        const p = this._dp;
        p.x = ((d.b.x - shipAbs.x + L * 0.5) % L + L) % L - L * 0.5;
        p.y = ((d.b.y - shipAbs.y + L * 0.5) % L + L) % L - L * 0.5;
        p.z = ((d.b.z - shipAbs.z + L * 0.5) % L + L) % L - L * 0.5;
        d.q.multiply(this._dq.setFromEuler(this._de.set(d.w.x * dt, d.w.y * dt, d.w.z * dt)));
        this._dm.compose(p, d.q, this._ds.setScalar(d.s));
        this.debris.setMatrixAt(i, this._dm);
      }
      this.debris.instanceMatrix.needsUpdate = true;
    }

    this.puffMat.uniforms.uTime.value = time;
    this.sparkMat.uniforms.uTime.value = time;
    this.shardMat.uniforms.uTime.value = time;
    this.wispMat.uniforms.uTime.value = time;
  }

  setVisible(on) {
    this.local.visible = on;
    this.world.visible = on;
  }

  dispose() {
    for (const p of [this.puffs, this.embers, this.frost]) p.geo.dispose();
    this.shards.geometry.dispose(); this.wisps.geometry.dispose(); this.debris.geometry.dispose();
    this.puffMat.dispose(); this.sparkMat.dispose(); this.shardMat.dispose();
    this.wispMat.dispose(); this.debrisMat.dispose();
  }
}
