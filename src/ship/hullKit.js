import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';

/* ============================================================================
   The carved hull.

   tools/build_hull.py lofts the Pale Seeker's body in Blender and exports it
   as one GLB, joined per material and named for the buckets hull.js already
   has: paint, paint_big, paint_fine, structure, metal, machinery, accent,
   trim, glass, lit. The geometry is in ship metres with the game's axes and
   no node transforms, which is exactly what dress() wants: vShipPos is the
   raw vertex position, and the occlusion bake runs over the positions after
   load like it does over the procedural parts.

   buildHull() is synchronous, so the kit is loaded before the Game is
   constructed (main.js awaits loadHullKit()) and read from here. If it is
   missing the procedural hull is built exactly as before.
   ========================================================================== */
export const hullKit = { ready: false, parts: null };

export function loadHullKit() {
  if (hullKit._p) return hullKit._p;
  hullKit._p = new GLTFLoader().loadAsync('models/hull.glb').then((gltf) => {
    const parts = {};
    gltf.scene.updateMatrixWorld(true);
    gltf.scene.traverse((o) => {
      if (!o.isMesh) return;
      const name = (o.material && o.material.name) || o.name;
      // bake any node transform into the vertices: the shader reads position
      const g = o.geometry.clone().applyMatrix4(o.matrixWorld);
      for (const k of Object.keys(g.attributes)) if (k !== 'position' && k !== 'normal') g.deleteAttribute(k);
      (parts[name] = parts[name] || []).push(g);
    });
    hullKit.parts = parts;
    hullKit.ready = Object.keys(parts).length > 0;
    return hullKit;
  }).catch((e) => {
    console.warn('[hull] carved hull unavailable, building the procedural one:', e);
    return hullKit;
  });
  return hullKit._p;
}
