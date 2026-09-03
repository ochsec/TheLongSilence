import * as THREE from 'three';
import { NOISE, LOGD_V_PARS, LOGD_V, LOGD_F_PARS, LOGD_F } from './glsl/noise.js';

/* ============================================================================
   Deep-sky background.

   Two parts, because one alone never looks right:
     1. A baked nebula cubemap — large, soft, mostly *dark* structure. Real
        astrophotography is 95% black; the moment the sky is full of purple
        clouds it reads as a screensaver. Density is kept low and the dynamic
        range high so bloom does the work.
     2. A real HDR point-star field with a physical magnitude distribution and
        blackbody colours, so the bright ones bloom and streak like a lens.
   ========================================================================== */

const NEBULA_FRAG = /* glsl */`
precision highp float;
${NOISE}
varying vec3 vDir;
uniform float uSeed;
uniform vec3  uColA;
uniform vec3  uColB;
uniform vec3  uColC;
uniform float uDensity;
uniform vec3  uGalAxis;
uniform vec3  uGalUp;

/* Unresolved stars: a hashed point field at three cell sizes, gaussian
   footprints so they survive the cubemap's own filtering, biased toward the
   plane. This is what real deep frames are made of below the resolved
   magnitudes — a grain of thousands of faint points — and its absence is why
   the void read as a black rectangle. */
float starHaze(vec3 d, float cells, float thresh, float seed){
  vec3 q = d*cells;
  vec3 c = floor(q);
  float acc = 0.0;
  for(int i = -1; i <= 1; i++) for(int j = -1; j <= 1; j++) for(int k = -1; k <= 1; k++){
    vec3 cc = c + vec3(float(i), float(j), float(k));
    vec3 h = fract(sin(vec3(dot(cc, vec3(127.1, 311.7, 74.7)),
                             dot(cc, vec3(269.5, 183.3, 246.1)),
                             dot(cc, vec3(113.5, 271.9, 124.6))) + seed)*43758.5453);
    if(h.z < thresh) continue;
    vec3 sp = cc + h;                       // a star somewhere in the cell
    float r = length(q - sp)*(1.6 + 2.4*h.x);
    float b = (h.z - thresh)/(1.0 - thresh);
    acc += exp(-r*r*3.0)*(0.25 + 2.2*b*b*b);
  }
  return acc;
}

void main(){
  vec3 d = normalize(vDir);
  vec3 s = vec3(uSeed*11.7, uSeed*4.1, -uSeed*7.9);
  vec3 p = d*1.15 + s;

  float x = dot(d, uGalAxis);
  float ax = abs(x);

  /* ---- the galactic plane -------------------------------------------------
     Wide, structured, and *dark in the middle*: what makes the Milky Way read
     as a galaxy seen edge-on rather than a smear is the dust lane that splits
     it, and the bulge that fattens it toward the core direction. */
  float toward = dot(d, uGalUp);                       // +1 toward the core
  float bulge  = 0.55 + 0.45*smoothstep(-0.6, 1.0, toward);
  float bandCore = exp(-x*x*90.0/bulge);
  float bandWide = exp(-x*x*14.0/bulge);
  float rag = fbm(d*2.6 + uSeed*3.3, 4)*0.5 + 0.5;
  /* Hotter core, darker rift. The band read as a faint smear: at a glance a
     galaxy seen edge-on is a bright ridge with a black lane cut through it,
     and the contrast between those two is what the eye keys on. */
  /* ...but well below a sunlit hull. At 1.25 a chase frame facing the plane
     came back with the band as a bank of white cumulus behind the ship: the
     exposure keys on the hull, and the band was within a stop of it. A
     galaxy is a faint ridge behind a lit object, so it sits at a quarter. */
  float band = (bandCore*0.62 + bandWide*0.30)*mix(0.30, 1.0, rag)*(0.6 + 0.9*bulge);

  /* ---- dark absorption ----------------------------------------------------
     Two scales: the great rift along the plane, and clumpy molecular dust
     everywhere the band is. Dust is what the eye reads as structure. */
  float rift = exp(-pow(x*9.0 + (fbm(d*1.8 + 5.0, 3))*0.9, 2.0)*2.2);
  float dustF = fbm(warp3(p*2.2 - 9.0, 0.5, 3)*1.3, 5)*0.5 + 0.5;
  float dust = smoothstep(0.36, 0.86, dustF);
  float absorb = clamp(rift*0.97*bandWide + dust*0.78*mix(0.15, 1.0, bandWide), 0.0, 0.96);

  /* ---- emission complexes ------------------------------------------------
     Still isolated — most of any sky is dark — but larger, more of them, and
     each with an ionised core, a filamentary shell and a cooler outer glow, so
     the three palette colours read as three physical things: H-alpha,
     forbidden oxygen, reflection off dust. */
  float region = fbm(p*0.36 + 3.0, 4)*0.5 + 0.5;
  region = smoothstep(0.46, 0.86, region);
  region *= region;
  region *= mix(0.16, 1.0, bandWide);

  vec3 q = warp3(p*1.5 + 11.0, 0.6, 3);
  float fine = fbm(q*1.8, 6)*0.5 + 0.5;
  float fil  = ridged(q*3.1 + 21.0, 5);
  float emis = region*pow(max(fine, 0.0), 2.0);
  float filaments = region*pow(max(fil, 0.0), 3.4);
  float glow = region*pow(max(fbm(p*0.9 + 77.0, 4)*0.5 + 0.5, 0.0), 1.6);

  /* ---- integrated starlight + unresolved stars ---------------------------- */
  float wash = fbm(p*0.62 + 47.0, 5)*0.5 + 0.5;
  wash = pow(max(wash, 0.0), 2.0);
  float haze = starHaze(d, 90.0, 0.72, uSeed)*0.35
             + starHaze(d, 220.0, 0.80, uSeed + 3.0)*0.55
             + starHaze(d, 520.0, 0.86, uSeed + 7.0)*0.80;
  haze *= mix(0.30, 1.6, bandWide)*(0.8 + 0.7*bulge);

  /* ---- distant galaxies ----------------------------------------------
     Two or three, well away from the plane where the dust would hide them:
     an inclined disc with a bright core and a faint outer envelope, tilted by
     the seed. Small — a galaxy is a smudge with a hard middle, and at more
     than a couple of degrees it reads as a nebula. */
  float gal = 0.0;
  vec3 galCol = vec3(0.0);
  for(int gi = 0; gi < 3; gi++){
    float fi = float(gi);
    vec3 gd = normalize(vec3(sin(uSeed*1.3 + fi*2.1), cos(uSeed*0.7 + fi*1.7), sin(uSeed*2.9 + fi*0.9)));
    // keep them out of the plane
    gd = normalize(gd - uGalAxis*dot(gd, uGalAxis)*0.4 + uGalAxis*sign(dot(gd, uGalAxis))*0.55);
    float cosA = dot(d, gd);
    if(cosA < 0.995) continue;
    vec3 t1 = normalize(cross(gd, vec3(0.31, 0.77, 0.55)));
    vec3 t2 = cross(gd, t1);
    vec2 uv = vec2(dot(d, t1), dot(d, t2))/0.028;          // ~1.6 degrees radius
    float ca = cos(fi*1.9 + uSeed), sa = sin(fi*1.9 + uSeed);
    uv = vec2(uv.x*ca - uv.y*sa, uv.x*sa + uv.y*ca);
    uv.y *= 2.6 + 1.4*sin(fi*3.3 + uSeed);                 // inclination
    float rr = length(uv);
    float disc = exp(-rr*rr*1.4)*0.55 + exp(-rr*3.5)*1.2;
    // a hint of arm structure in the disc
    float ang = atan(uv.y, uv.x);
    disc *= 1.0 + 0.35*sin(ang*2.0 + rr*4.0 + fi)*smoothstep(0.3, 1.2, rr)*(1.0 - smoothstep(1.2, 2.2, rr));
    gal += disc*(0.8 + 0.5*fract(fi*0.618));
    galCol += vec3(0.95, 0.90, 0.80)*disc*(1.0 - smoothstep(0.0, 1.8, rr)*0.4)
            + vec3(0.55, 0.65, 0.95)*disc*smoothstep(0.4, 1.8, rr)*0.5;
  }

  /* ---- compose -------------------------------------------------------- */
  vec3 col = vec3(0.0);
  col += uColA*emis*0.85;
  col += uColB*filaments*0.62;
  col += uColC*pow(emis*filaments, 0.7)*1.00;
  col += mix(uColB, uColA, 0.4)*glow*0.26;
  col += galCol*0.045;

  // ionised cores: tiny, rare, bright enough for bloom to find them
  float core = pow(max(fbm(q*4.2 + 41.0, 4)*0.5 + 0.5, 0.0), 20.0)*region;
  col += (uColC*0.5 + vec3(0.85, 0.72, 0.58))*core*11.0;

  col *= uDensity;

  // the plane's own light: warm toward the core, cold in the arms
  vec3 planeCol = mix(vec3(0.060, 0.072, 0.105), vec3(0.105, 0.098, 0.090), smoothstep(-0.2, 1.0, toward));
  col += planeCol*band*0.70;
  // the all-sky wash, tinted cold so the void stays teal-black
  col += vec3(0.0075, 0.0098, 0.0155)*wash*mix(0.55, 1.6, bandWide);
  // unresolved stars, slightly warm in the bulge
  col += mix(vec3(0.040, 0.046, 0.060), vec3(0.060, 0.050, 0.040), bulge - 0.55)*haze;

  // dust cuts into everything, including the band and the haze
  col *= (1.0 - absorb);

  // cosmic floor: never pure black, never visible as a colour
  col += vec3(0.0008, 0.0011, 0.0019);

  gl_FragColor = vec4(max(col, 0.0), 1.0);
}
`;

const NEBULA_VERT = /* glsl */`
varying vec3 vDir;
void main(){
  vDir = position;
  gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
}
`;

/** Palettes chosen to read as real deep-sky objects rather than candy. */
export const NEBULA_PALETTES = [
  { name: 'Carina',    a: [0.42, 0.13, 0.10], b: [0.10, 0.16, 0.30], c: [0.60, 0.30, 0.16] },
  { name: 'Cygnus',    a: [0.09, 0.20, 0.34], b: [0.30, 0.12, 0.26], c: [0.24, 0.34, 0.46] },
  { name: 'Orion',     a: [0.34, 0.16, 0.30], b: [0.10, 0.22, 0.36], c: [0.46, 0.34, 0.28] },
  { name: 'Rho',       a: [0.36, 0.20, 0.09], b: [0.08, 0.14, 0.32], c: [0.44, 0.28, 0.34] },
  { name: 'Veil',      a: [0.08, 0.26, 0.28], b: [0.24, 0.10, 0.30], c: [0.20, 0.38, 0.40] },
  { name: 'Tarantula', a: [0.30, 0.11, 0.22], b: [0.13, 0.18, 0.34], c: [0.50, 0.26, 0.22] },
];

export function bakeNebulaCube(renderer, size, seed, paletteIndex = 0) {
  const pal = NEBULA_PALETTES[paletteIndex % NEBULA_PALETTES.length];
  const cubeRT = new THREE.WebGLCubeRenderTarget(size, {
    type: THREE.HalfFloatType,
    format: THREE.RGBAFormat,
    colorSpace: THREE.LinearSRGBColorSpace,
    minFilter: THREE.LinearMipmapLinearFilter,
    magFilter: THREE.LinearFilter,
    generateMipmaps: true,
  });

  const galAxis = new THREE.Vector3(
    Math.sin(seed * 1.7), Math.cos(seed * 2.3) * 0.8, Math.sin(seed * 0.9 + 1.1)
  ).normalize();
  // the direction of the galactic core within the plane: the band fattens and
  // warms toward it and thins away from it, which is what stops it being a ring
  const galUp = new THREE.Vector3(Math.cos(seed * 0.7), Math.sin(seed * 1.3), Math.cos(seed * 2.9))
    .projectOnPlane(galAxis).normalize();

  const mat = new THREE.ShaderMaterial({
    vertexShader: NEBULA_VERT,
    fragmentShader: NEBULA_FRAG,
    side: THREE.BackSide,
    depthTest: false,
    depthWrite: false,
    uniforms: {
      uSeed: { value: seed },
      uColA: { value: new THREE.Vector3(...pal.a) },
      uColB: { value: new THREE.Vector3(...pal.b) },
      uColC: { value: new THREE.Vector3(...pal.c) },
      uDensity: { value: 1.35 },
      uGalAxis: { value: galAxis },
      uGalUp: { value: galUp },
    },
  });

  const scene = new THREE.Scene();
  const box = new THREE.Mesh(new THREE.BoxGeometry(10, 10, 10), mat);
  box.frustumCulled = false;
  scene.add(box);

  const cam = new THREE.CubeCamera(0.1, 100, cubeRT);
  const prevTarget = renderer.getRenderTarget();
  cam.update(renderer, scene);
  renderer.setRenderTarget(prevTarget);

  box.geometry.dispose();
  mat.dispose();

  cubeRT.texture.name = pal.name;
  return cubeRT;
}

/* --------------------------------------------------------------- stars */

const STAR_VERT = /* glsl */`${LOGD_V_PARS}
attribute float aSize;
attribute vec3  aColor;
attribute float aPhase;
uniform float uPixel;
uniform float uTime;
uniform float uBoost;
varying vec3 vCol;
varying float vCore;
void main(){
  vec4 mv = modelViewMatrix * vec4(position, 1.0);
  gl_Position = projectionMatrix * mv;
  ${LOGD_V}
  // very slight scintillation keeps the field from looking like static
  float tw = 0.94 + 0.06*sin(uTime*0.7 + aPhase*40.0);

  /* Every star gets at least a few pixels to spread over. A one-pixel point
     cannot express a point-spread function — it is a hard square, and a sky
     full of hard squares reads as dead pixels or sensor noise rather than as
     stars. Widening them alone would make the faint ones *brighter*, so the
     flux is held constant: spreading a star over more pixels dims it in
     proportion, which is what finally lets the faint end fall away below the
     noise floor instead of carpeting the frame at uniform brightness. */
  /* Sizing the quad is not enough on its own, and that is the trap here.
     Widening the sprite while conserving flux exactly divides the peak by the
     area gained, and the peak is what the display sees: on a 6 px quad a
     mid-magnitude star ends up with everything except its centre texel *below
     black*, so it still renders as a hard 1-2 pixel dot with cut corners no
     matter how soft the profile is. The visible size of a star is set by where
     its profile crosses the display floor, not by the quad.

     So: size scales with brightness, the way a real point spread does, and the
     flux is only *partly* conserved — enough that the faint end still falls
     away, not so much that the skirt is extinguished before it can be seen. */
  /* Four, not seven. The floor exists so the profile has samples to resolve
     itself in; seven was chosen when the renderer shaded exactly one sample per
     output pixel, and it made a star seven *screen* pixels across — a bokeh
     blob. With supersampling the shading rate is well above one per output
     pixel, so the profile resolves at a much smaller quad and the floor can go
     back to something that looks like a star. */
  float want = max(aSize * 1.15, 4.0);
  float spread = pow((aSize*aSize) / (want*want), 0.78);
  /* The quad is twice the star. A dark frame opens the exposure up until the
     brighter stars clip, and a clipped star drawn on a quad the size of its
     core is a hard four-pixel square with cut corners — a sky full of them
     read as a particle effect in every burn shot. The profile below carries
     a wing out to the quad edge, so a star that saturates grows a round halo
     instead of a square. The core itself is no wider than it was. */
  gl_PointSize = want * 2.0 * uPixel * tw;
  vCol  = aColor * uBoost * tw * spread;
  vCore = aSize;
}
`;

const STAR_FRAG = /* glsl */`
precision highp float;
${LOGD_F_PARS}
varying vec3 vCol;
varying float vCore;
void main(){
  ${LOGD_F}
  vec2 d = gl_PointCoord - 0.5;
  float r2 = dot(d, d);
  if(r2 > 0.25) discard;
  float r = sqrt(r2)*2.0;
  // A real point spread: a tight Gaussian core, a wider Airy-ish skirt, and a
  // faint outer wing. The wing is what makes a bright star read as bright
  // rather than as a bigger dot.
  // Widened. At 13 the core's half-maximum sat inside a pixel and a star
  // resolved to one hot texel with cut corners — an octagon, which magnifies
  // into the little squares-with-an-x that made the sky look like stuck
  // pixels. The flux is conserved in the vertex stage, so spreading the core
  // costs brightness rather than adding it.
  // r is 1 at the quad edge, which is two star radii out
  float core  = exp(-r*r*20.0);
  float skirt = exp(-r*r*5.6)*0.38;
  float wing  = exp(-r*4.2)*0.14;
  float a = (core + skirt + wing) * (1.0 - smoothstep(0.75, 1.0, r));
  gl_FragColor = vec4(vCol * a, 1.0);
}
`;

/**
 * Physical-ish star field: power-law magnitude distribution, blackbody colours,
 * clustered toward a galactic plane. Radius is huge; the object is re-centred
 * on the camera every frame so it behaves as an infinite backdrop.
 */
export function makeStarField(count, seed, radius = 4.0e6) {
  const pos = new Float32Array(count * 3);
  const col = new Float32Array(count * 3);
  const siz = new Float32Array(count);
  const pha = new Float32Array(count);

  let s = seed * 9301 + 49297;
  const rnd = () => { s = (s * 9301 + 49297) % 233280; return s / 233280; };

  const galAxis = new THREE.Vector3(
    Math.sin(seed * 1.7), Math.cos(seed * 2.3) * 0.8, Math.sin(seed * 0.9 + 1.1)
  ).normalize();
  // the direction of the galactic core within the plane: the band fattens and
  // warms toward it and thins away from it, which is what stops it being a ring
  const galUp = new THREE.Vector3(Math.cos(seed * 0.7), Math.sin(seed * 1.3), Math.cos(seed * 2.9))
    .projectOnPlane(galAxis).normalize();
  const tmp = new THREE.Vector3();
  const c = new THREE.Color();

  /* Open clusters. A uniformly scattered field — however carefully its
     magnitudes are distributed — reads as television static, because the one
     thing a real sky is *not* is uniform. Real stars come in groups: a dozen
     obvious clumps near the plane, each a few dozen stars within a couple of
     degrees. Putting a modest fraction of the field into clusters is the single change
     that makes the backdrop look photographed. Keep the fraction low and the
     spread generous: a fifth of the field packed into fourteen tight knots
     reads as confetti, not as sky. */
  const CLUSTERS = 14;
  const clusterAt = [];
  for (let i = 0; i < CLUSTERS; i++) {
    const t = new THREE.Vector3(rnd() * 2 - 1, rnd() * 2 - 1, rnd() * 2 - 1).normalize();
    const along = t.dot(galAxis);
    t.addScaledVector(galAxis, -along * (0.80 + rnd() * 0.18)).normalize();
    /* Looser than they were. At 0.03-0.075 rad a cluster of a hundred stars
       sat inside three degrees and at Retina drew as a splash of hot pixels
       the eye read as an artefact, not a Pleiades. Twice the spread and half
       the membership: still a knot, no longer a spill. */
    clusterAt.push({ dir: t, spread: 0.060 + rnd() * 0.12, n: 0 });
  }

  for (let i = 0; i < count; i++) {
    // uniform on sphere, then biased toward the galactic plane
    let x, y, z, l;
    do {
      x = rnd() * 2 - 1; y = rnd() * 2 - 1; z = rnd() * 2 - 1;
      l = x * x + y * y + z * z;
    } while (l > 1 || l < 1e-6);
    l = Math.sqrt(l); x /= l; y /= l; z /= l;

    tmp.set(x, y, z);
    const roll = rnd();
    if (roll < 0.065) {
      // in a cluster: jitter a small angle off its centre
      const cl = clusterAt[Math.floor(rnd() * CLUSTERS)];
      cl.n++;
      tmp.copy(cl.dir)
        .addScaledVector(new THREE.Vector3(rnd() * 2 - 1, rnd() * 2 - 1, rnd() * 2 - 1), cl.spread)
        .normalize();
    } else if (roll < 0.82) {
      // pull toward the plane — harder than before, so the band actually reads
      const along = tmp.dot(galAxis);
      tmp.addScaledVector(galAxis, -along * (0.70 + rnd() * 0.28)).normalize();
    }

    pos[i * 3] = tmp.x * radius;
    pos[i * 3 + 1] = tmp.y * radius;
    pos[i * 3 + 2] = tmp.z * radius;

    /* Magnitudes. Star counts go as N(<m) ~ 10^(0.6 m) and flux as
       10^(-0.4 m), so the flux of the u-th brightest fraction of the sky is
       u^(-2/3): the faintest star is 1, the median 1.6, the brightest of
       fourteen thousand about 590. The old u^5.5 ramp was far too flat at
       the top — the top five per cent of the field sat within a stop of the
       brightest star, so seven hundred stars saturated whenever the frame
       was dark, and a cluster crossing a burn shot drew as a spray of hot
       blobs. Under this law a handful blaze, a few hundred are pinpoints,
       and the rest are a haze that comes and goes with the exposure. */
    const u = rnd();
    const lum = Math.pow(Math.max(u, 1 / count), -2 / 3);
    const bright = Math.min(1, Math.log10(lum) / 2.77);     // 0..1 on a log scale
    const size = 1.05 + bright * 6.5;
    siz[i] = size;
    pha[i] = rnd();

    // spectral type distribution skewed to cool dwarfs, rare hot giants
    const t = rnd();
    let kelvin;
    if (t < 0.70) kelvin = 2900 + rnd() * 1500;
    else if (t < 0.90) kelvin = 4400 + rnd() * 1600;
    else if (t < 0.975) kelvin = 6000 + rnd() * 2200;
    else kelvin = 8500 + rnd() * 13000;

    kelvinToRGB(kelvin, c);
    /* Couple brightness to temperature. Cool dwarfs genuinely outnumber hot
       stars four to one, but they are also two orders of magnitude fainter —
       so a real naked-eye sky is mostly white and blue with a few orange
       giants in it. Sampling the *population* without the luminosity leaves
       the field a wash of orange confetti. */
    const lumBias = kelvin < 4000 ? 0.30 : kelvin < 6000 ? 0.70 : kelvin < 9000 ? 1.35 : 2.40;
    const inten = 0.08 * lum * lumBias;
    col[i * 3] = c.r * inten;
    col[i * 3 + 1] = c.g * inten;
    col[i * 3 + 2] = c.b * inten;
  }

  const geo = new THREE.BufferGeometry();
  geo.setAttribute('position', new THREE.BufferAttribute(pos, 3));
  geo.setAttribute('aColor', new THREE.BufferAttribute(col, 3));
  geo.setAttribute('aSize', new THREE.BufferAttribute(siz, 1));
  geo.setAttribute('aPhase', new THREE.BufferAttribute(pha, 1));
  geo.boundingSphere = new THREE.Sphere(new THREE.Vector3(), radius * 1.1);

  const mat = new THREE.ShaderMaterial({
    vertexShader: STAR_VERT,
    fragmentShader: STAR_FRAG,
    uniforms: {
      uPixel: { value: 1 },
      uTime: { value: 0 },
      uBoost: { value: 1 },
    },
    blending: THREE.AdditiveBlending,
    depthWrite: false,
    depthTest: true,
    transparent: true,
  });

  const points = new THREE.Points(geo, mat);
  points.frustumCulled = false;
  points.renderOrder = -900;
  points.matrixAutoUpdate = false;
  return points;
}

function kelvinToRGB(k, out) {
  const t = Math.min(40000, Math.max(1000, k)) / 100;
  let r, g, b;
  if (t <= 66) {
    r = 255;
    g = 99.4708025861 * Math.log(t) - 161.1195681661;
    b = t <= 19 ? 0 : 138.5177312231 * Math.log(t - 10) - 305.0447927307;
  } else {
    r = 329.698727446 * Math.pow(t - 60, -0.1332047592);
    g = 288.1221695283 * Math.pow(t - 60, -0.0755148492);
    b = 255;
  }
  out.setRGB(
    Math.min(1, Math.max(0, r / 255)),
    Math.min(1, Math.max(0, g / 255)),
    Math.min(1, Math.max(0, b / 255)),
    THREE.SRGBColorSpace
  );
  return out;
}
