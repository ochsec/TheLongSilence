#!/usr/bin/env python3
"""
Pack an image-model leaf cluster (RGBA, transparent background) into the atlas
the tree shader reads: public/models/leaf_<name>.webp, 512x512, lossless.

    python3 tools/pack_leaf.py <name> [shots/matgen/<name>/leaf.png]

Two things happen to the colour. It is normalised so each channel's mean over
the opaque pixels is 0.5 — the shader multiplies it by the world's vegetation
colour, so what the image contributes is the twig's brown, the yellowed
margin and the pale midrib *as variation about the palette* rather than a
green of its own. And it is bled outward into the transparent margin: the
cutout is alpha-tested with bilinear filtering, so the last opaque texel's
colour is averaged with its transparent neighbour's, and if that neighbour is
black every leaf edge gets a dark fringe. Ten dilation passes cover a 512
texel's worth of margin at the largest mip the card is ever seen at.
"""
import os
import sys
import numpy as np
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
name = sys.argv[1]
src = sys.argv[2] if len(sys.argv) > 2 else os.path.join(ROOT, 'shots', 'matgen', name, 'leaf.png')
dst = os.path.join(ROOT, 'public', 'models', 'leaf_%s.webp' % name)

a = np.asarray(Image.open(src).convert('RGBA')).astype(np.float32) / 255
alpha = a[..., 3]
opaque = alpha > 0.5
mean = a[..., :3][opaque].mean(axis=0)
col = np.clip(a[..., :3] * (0.5 / np.maximum(mean, 1e-3)), 0, 1)
known = alpha > 0.1
for _ in range(10):
    acc = np.zeros_like(col)
    cnt = np.zeros(alpha.shape)
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            if dx == 0 and dy == 0:
                continue
            k = np.roll(np.roll(known, dy, 0), dx, 1)
            c = np.roll(np.roll(col, dy, 0), dx, 1)
            acc += c * k[..., None]
            cnt += k
    fill = cnt > 0
    col = np.where((~known)[..., None] & fill[..., None], acc / np.maximum(cnt, 1)[..., None], col)
    known = known | fill
out = (np.dstack([col, alpha]) * 255 + 0.5).astype(np.uint8)
Image.fromarray(out).resize((512, 512), Image.LANCZOS).save(
    dst, 'WEBP', lossless=True, quality=80, method=6, exact=True)
print('%s  %d KB  opaque %.0f%%  mean rgb %s' % (
    os.path.basename(dst), os.path.getsize(dst) // 1024, opaque.mean() * 100, mean.round(3)))
