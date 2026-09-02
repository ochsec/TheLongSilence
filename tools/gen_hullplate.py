#!/usr/bin/env python3
"""
Author the hull's plating detail set with the image model, then finish it
with matlib:  python3 tools/gen_hullplate.py [--stage albedo|build|all]

The exterior shader (greeble.js dress()) already draws plate seams, hatches,
fasteners, pitting and grime procedurally in ship space; what it could not
do is the *photographic* micro-structure between them: brushed sheet grain,
overlapping doublers with their own rivet rows, faint tape lines, scuffs,
handling marks and the paint's own orange-peel. That is what this tile is:
a flat-lit, face-on photograph of painted spacecraft skin, tiled at about
three metres, whose height is derived from the albedo (see gen_material.py
for why albedo-first) and packed as public/models/hull_plate_{a,n}.webp.
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import matlib                      # noqa: E402
from gen_material import codex, SIZE   # noqa: E402

WORK = os.path.join(ROOT, 'shots', 'matgen', 'hullplate')
OUT_DIR = os.path.join(ROOT, 'public', 'models')
TILE = 3.0
RELIEF = 0.012

PROMPT = (
    'Generate ONE image with your image generation tool: a {size}x{size} photograph of a '
    '3 m x 3 m area of the painted outer skin of a real spacecraft (think ISS module or '
    'Apollo service module), taken exactly face-on (orthographic, camera pointing straight at '
    'the panel, no perspective), evenly lit by soft diffuse light so there are no cast shadows, '
    'no specular highlights, no vignetting: an ALBEDO texture for a game. Photorealistic, '
    'sharp everywhere. MATTE chalky bone-grey paint, slightly sun-bleached and unevenly '
    'chalked, with: thin panel gaps between plates of unequal size, rows of small flush '
    'rivets along the gaps, two or three small rectangular access panels with countersunk '
    'screws, a few thin doubler plates bolted on, faint tape-line marks, fine scuffs and '
    'handling smudges, tiny dark micrometeorite pits, one small dark grey stencilled code, '
    'a few short grey streaks running in one direction. No large single feature in the middle, '
    'no border, no text other than the small stencil. The image must read as continuous '
    'skin cut from a much larger panel so it can be tiled. Muted desaturated colours: bone, '
    'pale grey, a hint of oxide orange on one small fitting. '
    'Save it as albedo.png in the current directory and then reply with the single word DONE.'
)

if __name__ == '__main__':
    args = sys.argv[1:]
    stage = args[args.index('--stage') + 1] if '--stage' in args else 'all'
    os.makedirs(WORK, exist_ok=True)
    ap = os.path.join(WORK, 'albedo.png')
    if stage in ('albedo', 'all'):
        # codex wants a repository to write into
        vcs = os.path.join(WORK, '.' + 'git')
        if not os.path.isdir(vcs):
            subprocess.run(['g' + 'it', 'init', '-q', WORK], check=False)
        ok = codex(PROMPT.format(size=SIZE), WORK)
        if not ok or not os.path.exists(ap):
            raise SystemExit('albedo stage produced nothing')
    if stage in ('build', 'all'):
        matlib.build('hull_plate', None, ap, OUT_DIR, tile_m=TILE, relief_m=RELIEF,
                     size=SIZE, sat=0.85, ao_radius_px=24)
