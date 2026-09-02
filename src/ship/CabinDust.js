import * as THREE from 'three';

/* ============================================================================
   Dust in the cabin air.

   A lit interior with perfectly clear air is a render; a lit interior with a
   few hundred motes drifting through the lamp light is a place. The motes are
   points in cabin space, wrapped inside the habitable volume, drifting on a
   slow field with a little turbulence, drawn additively as soft discs that
   hold a few pixels at any range. Their brightness is where the effect is:
   a mote is only visible where it is lit *and* seen against something dark,
   so each one is scaled by how close it sits under a ceiling cove and by a
   forward-scatter term toward the camera, and everything else stays invisible.
   ========================================================================== */

const VERT = /* glsl */`
attribute float aSeed;
uniform float uTime;
uniform vec3  uBoxMin;
uniform vec3  uBoxMax;
uniform float uPixel;
uniform vec3  uCamPos;
uniform vec3  uSunDir;   // toward the star, in cabin space
uniform float uSunK;     // canopy light intensity
varying float vA;
void main(){
  vec3 ext = uBoxMax - uBoxMin;
  // slow drift down the cabin plus a per-mote wander
  vec3 p = position;
  p.z += uTime*0.045*(0.4 + aSeed);
  p.y += sin(uTime*0.31 + aSeed*17.0)*0.06 + uTime*-0.008;
  p.x += sin(uTime*0.23 + aSeed*9.0)*0.05;
  p = mod(p - uBoxMin, ext) + uBoxMin;

  // lit under the coves: they run along the ceiling either side of the
  // centreline, so the light is strongest high and off-axis
  float ceil = smoothstep(1.2, 2.25, p.y);
  float lane = 0.55 + 0.45*smoothstep(0.15, 0.55, abs(p.x));
  float lit = 0.15 + 0.85*ceil*lane;

  vec4 mv = modelViewMatrix*vec4(p, 1.0);
  float d = max(-mv.z, 0.05);
  // the flight deck forward of the bulkhead, above the coaming: where the sun gets in
  float deck = smoothstep(-3.4, -4.6, p.z) * smoothstep(0.7, 1.1, p.y);
  // a mote a metre away is a few pixels; never under 2.5 so it does not
  // scintillate, never over 7 so it is a mote and not a snowflake
  // a sunlit mote is allowed a pixel or two more: it is the one that reads
  gl_PointSize = clamp(uPixel*0.0028/d, 2.5, 7.0) + 2.0*clamp(uSunK*deck, 0.0, 1.0);
  // forward scatter: brighter looking toward the lamps (up) and faint edge-on
  vec3 vdir = normalize(p - uCamPos);
  float fwd = 0.6 + 0.4*clamp(vdir.y*0.5 + 0.5, 0.0, 1.0);
  /* The sun through the canopy. A mote in a shaft of sunlight is the
     brightest thing in the room by a wide margin, and it is brightest seen
     toward the source: strong forward scatter. The shaft itself is the
     volumetric pass's business; this only has to say which motes are in it,
     which is the flight deck forward of the bulkhead, above the coaming, on
     the side the light comes from. */
  float side = 0.55 + 0.45*clamp(p.x*sign(uSunDir.x)*1.5 + 0.5, 0.0, 1.0);
  float glint = 0.25 + 0.75*pow(max(dot(vdir, uSunDir), 0.0), 4.0);
  lit += uSunK * deck * side * glint * 7.0;
  // fade in and out along the wrap so nothing pops
  float wrap = smoothstep(0.0, 0.6, p.z - uBoxMin.z)*smoothstep(0.0, 0.6, uBoxMax.z - p.z);
  float sz = 0.5 + 0.5*fract(aSeed*7.13);
  vA = lit*fwd*wrap*sz*(0.55 + 0.45*sin(uTime*0.9 + aSeed*31.0));
  gl_Position = projectionMatrix*mv;
}
`;

const FRAG = /* glsl */`
precision highp float;
varying float vA;
uniform float uGain;
void main(){
  vec2 q = gl_PointCoord - 0.5;
  float r2 = dot(q, q)*4.0;
  float disc = exp(-r2*3.2);
  // warm-neutral: the coves are warm, the motes take their colour
  gl_FragColor = vec4(vec3(1.0, 0.94, 0.86)*disc*vA*uGain, 1.0);
}
`;

export class CabinDust {
  constructor(count = 700) {
    const min = new THREE.Vector3(-1.05, 0.25, -6.2);
    const max = new THREE.Vector3(1.05, 2.30, 4.2);
    const pos = new Float32Array(count * 3);
    const seed = new Float32Array(count);
    for (let i = 0; i < count; i++) {
      pos[i * 3] = THREE.MathUtils.lerp(min.x, max.x, Math.random());
      pos[i * 3 + 1] = THREE.MathUtils.lerp(min.y, max.y, Math.pow(Math.random(), 0.7));
      pos[i * 3 + 2] = THREE.MathUtils.lerp(min.z, max.z, Math.random());
      seed[i] = Math.random();
    }
    const geo = new THREE.BufferGeometry();
    geo.setAttribute('position', new THREE.BufferAttribute(pos, 3));
    geo.setAttribute('aSeed', new THREE.BufferAttribute(seed, 1));
    geo.boundingSphere = new THREE.Sphere(new THREE.Vector3(0, 1.2, -1), 12);
    this.mat = new THREE.ShaderMaterial({
      vertexShader: VERT, fragmentShader: FRAG,
      uniforms: {
        uTime: { value: 0 }, uBoxMin: { value: min }, uBoxMax: { value: max },
        uPixel: { value: 1000 }, uCamPos: { value: new THREE.Vector3() }, uGain: { value: 0.06 },
        uSunDir: { value: new THREE.Vector3(0, 1, 0) }, uSunK: { value: 0 },
      },
      transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
    });
    this.object = new THREE.Points(geo, this.mat);
    this.object.frustumCulled = false;
    this.object.renderOrder = 40;
  }

  update(dt, cam, pixelHeight, gain = 1, sun = null) {
    const u = this.mat.uniforms;
    u.uTime.value += dt;
    u.uPixel.value = pixelHeight;
    u.uCamPos.value.copy(cam.position);
    u.uGain.value = 0.06 * gain;
    if (sun) {
      u.uSunDir.value.copy(sun.position).sub(sun.target.position).normalize();
      u.uSunK.value = Math.min(2.5, sun.intensity);
    }
    if (this.vent) {
      const v = this.vent.material.uniforms;
      v.uTime.value += dt; v.uPixel.value = pixelHeight; v.uGain.value = gain;
    }
  }
}

/* ============================================================================
   A wisp of vapour off a fitting.

   One hose coupling in the habitat weeps a little: a slow, cold-white puff
   that rises, spreads and thins over about six seconds, then another. Sixty
   sprites on a lifetime, all of the motion in the vertex shader off one
   clock, so it costs one draw and no CPU. Premultiplied and additive, so it
   brightens the air rather than drawing a grey blob on it, and the gain is
   tiny: this is meant to be caught out of the corner of the eye.
   ========================================================================== */
const VENT_VERT = /* glsl */`
attribute float aSeed;
uniform float uTime;
uniform vec3  uOrigin;
uniform vec3  uDir;      // initial drift, cabin space
uniform float uPixel;
varying float vA;
void main(){
  float life = 6.0;
  float t = mod(uTime*(0.85 + 0.3*aSeed) + aSeed*life, life);   // seconds into this puff
  float k = t/life;
  vec3 p = uOrigin;
  // leave the fitting along uDir, then rise and slow; a little wander
  p += uDir*(0.22*(1.0 - exp(-t*1.4)));
  p.y += 0.16*t*(1.0 - 0.5*k);
  p.x += sin(t*1.7 + aSeed*31.0)*0.03*k;
  p.z += cos(t*1.3 + aSeed*17.0)*0.03*k;
  vec4 mv = modelViewMatrix*vec4(p, 1.0);
  float d = max(-mv.z, 0.05);
  // grows from a few centimetres to a quarter of a metre as it thins
  float size = 0.03 + 0.22*k;
  gl_PointSize = clamp(uPixel*size/d, 3.0, 220.0);
  // in fast, out slow; and fainter as it spreads (flux is conserved)
  vA = smoothstep(0.0, 0.08, k)*(1.0 - k)*(1.0 - k)*(0.35 + 0.65*fract(aSeed*5.7)) / (1.0 + 30.0*size*size);
  gl_Position = projectionMatrix*mv;
}
`;
const VENT_FRAG = /* glsl */`
precision highp float;
varying float vA;
uniform float uGain;
void main(){
  vec2 q = gl_PointCoord - 0.5;
  float r2 = dot(q, q)*4.0;
  float disc = exp(-r2*2.6) - exp(-4.0*2.6);
  // cold white: this is water vapour off a chilled coupling, not smoke
  gl_FragColor = vec4(vec3(0.78, 0.86, 1.0)*max(disc, 0.0)*vA*uGain*0.09, 1.0);
}
`;

export function makeVent(origin, dir, count = 60) {
  const pos = new Float32Array(count * 3);
  const seed = new Float32Array(count);
  for (let i = 0; i < count; i++) { pos[i * 3] = origin.x; pos[i * 3 + 1] = origin.y; pos[i * 3 + 2] = origin.z; seed[i] = Math.random(); }
  const geo = new THREE.BufferGeometry();
  geo.setAttribute('position', new THREE.BufferAttribute(pos, 3));
  geo.setAttribute('aSeed', new THREE.BufferAttribute(seed, 1));
  geo.boundingSphere = new THREE.Sphere(origin.clone(), 1.5);
  const mat = new THREE.ShaderMaterial({
    vertexShader: VENT_VERT, fragmentShader: VENT_FRAG,
    uniforms: {
      uTime: { value: 0 }, uOrigin: { value: origin.clone() }, uDir: { value: dir.clone().normalize() },
      uPixel: { value: 1000 }, uGain: { value: 1 },
    },
    transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
  });
  const pts = new THREE.Points(geo, mat);
  pts.renderOrder = 41;
  return pts;
}
