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
  // a mote a metre away is a few pixels; never under 2.5 so it does not
  // scintillate, never over 7 so it is a mote and not a snowflake
  gl_PointSize = clamp(uPixel*0.0028/d, 2.5, 7.0);
  // forward scatter: brighter looking toward the lamps (up) and faint edge-on
  vec3 vdir = normalize(p - uCamPos);
  float fwd = 0.6 + 0.4*clamp(vdir.y*0.5 + 0.5, 0.0, 1.0);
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
      },
      transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
    });
    this.object = new THREE.Points(geo, this.mat);
    this.object.frustumCulled = false;
    this.object.renderOrder = 40;
  }

  update(dt, cam, pixelHeight, gain = 1) {
    const u = this.mat.uniforms;
    u.uTime.value += dt;
    u.uPixel.value = pixelHeight;
    u.uCamPos.value.copy(cam.position);
    u.uGain.value = 0.06 * gain;
  }
}
