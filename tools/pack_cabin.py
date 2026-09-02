#!/usr/bin/env python3
"""Pack an image-model albedo into the cabin's tiling PBR format:
   <name>_albedo.webp (sRGB), <name>_normal.webp (tangent, +Y up), <name>_orm.webp
   (occlusion, roughness, metalness). Height, normal and occlusion are derived
   from the albedo (matlib.height_from_albedo), roughness from the same
   cavity/brightness heuristic the ground uses, metalness a constant per set.

    python3 tools/pack_cabin.py panel shots/matgen/cabinpanel/albedo.png 2048 2.0 0.010
    python3 tools/pack_cabin.py deck  shots/matgen/cabindeck/albedo.png  1024 1.5 0.006
"""
import os, sys
import numpy as np
from PIL import Image
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import matlib

name, src, size, tile_m, relief_m = sys.argv[1], sys.argv[2], int(sys.argv[3]), float(sys.argv[4]), float(sys.argv[5])
metal = float(sys.argv[6]) if len(sys.argv) > 6 else 0.0
out = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'public', 'models')
a = matlib.load_rgb(src)
a = np.asarray(Image.fromarray((a * 255).astype(np.uint8)).resize((size, size), Image.LANCZOS)).astype(np.float32) / 255
a = matlib.make_seamless(a, 3)
h = matlib.height_from_albedo(a)
hm = (h - h.mean()) * relief_m
mpp = tile_m / size
n = matlib.normal_from_height(matlib.blur_wrap(hm, 0.8), mpp)
ao = matlib.ao_from_height(hm, mpp, radius_px=max(24, size // 24))
rough = matlib.roughness_heuristic(hm, a, matlib.blur_wrap(ao, 2.0), floor=0.55)
Image.fromarray((np.clip(a, 0, 1) * 255 + 0.5).astype(np.uint8)).save(f'{out}/{name}_albedo.webp', 'WEBP', quality=92, method=6)
nrm = np.dstack([n[..., 0] * 0.5 + 0.5, n[..., 1] * 0.5 + 0.5, n[..., 2] * 0.5 + 0.5])
Image.fromarray((nrm * 255 + 0.5).astype(np.uint8)).save(f'{out}/{name}_normal.webp', 'WEBP', lossless=True, quality=80, method=6, exact=True)
orm = np.dstack([ao, rough, np.full_like(ao, metal)])
Image.fromarray((orm * 255 + 0.5).astype(np.uint8)).save(f'{out}/{name}_orm.webp', 'WEBP', quality=92, method=6)
for k in ('albedo', 'normal', 'orm'):
    print('%s_%s.webp %d KB' % (name, k, os.path.getsize(f'{out}/{name}_{k}.webp') // 1024))
