#!/usr/bin/env python3
"""
Author a ground material with an image model, then finish it with matlib.

    python3 tools/gen_material.py <name> [--stage height|colour|albedo|build|all] [--work DIR]
    python3 tools/gen_material.py --list

Registration is the whole problem. A PBR set is only a set if the normal,
the occlusion and the colour all describe the *same* surface — a photographic
albedo with an unrelated bump under it is exactly the "texture painted on"
look this is replacing. The obvious plan, height first and then an albedo
painted onto a render of it, does not work with this image model: handed a
reference it reproduces the *style* and redraws the geometry (measured on a
fractured-rock tile — same polygonal look, every cell somewhere else). So the
flow is albedo first, and everything else is derived from that one image:

  1. albedo   text -> image. A flat-lit, top-down, photographic tile.
  2. build    matlib: seam removal (gradient domain), height from the albedo
              (dark is deep, band-passed — matlib.height_from_albedo), then
              normal, occlusion and roughness from that height, packed to
              public/models/mat_<name>_{a,n}.webp.

There is a second, exact route that the same measurement opened up. Asked to
*colourise a greyscale photograph* rather than to paint over a relief render,
the model keeps every stone where it was. So: `height` (text -> greyscale
displacement), then `colour` (a flat occlusion-and-elevation render of it,
handed in and colourised) gives an albedo registered to a real height. If a
height.png is present in the work dir, `build` uses it instead of deriving
one. Which route gives the better material is decided per material by eye.

Everything the model is told is in MATERIALS below, so a material is a
paragraph and a few numbers, and re-running a stage overwrites only that
stage's output. Codex is driven through `codex exec`; the prompt goes on
stdin because `-i` is variadic and eats a positional prompt as a filename.

Art direction, baked into every prompt: matte and mineral, never shiny; a
restricted palette (bone, oxide, rust, grey) — the shader retints albedo
about each world's palette anyway, so what matters in the image is the
*relative* colour: which parts are paler, which are stained, not the hue.
"""
import os
import subprocess
import sys
import time

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import matlib  # noqa: E402

OUT_DIR = os.path.join(ROOT, 'public', 'models')
SIZE = 1024

COMMON_H = (
    'Generate ONE image with your image generation tool: a {size}x{size} greyscale '
    'HEIGHT MAP (displacement map) of a {tile} m x {tile} m patch of ground seen exactly '
    'top-down, orthographic. White is high, black is low, mid-grey is the mean level. '
    'No lighting, no shading, no colour, no shadows, no text, no border: pure elevation. '
    'The full grey range should be used. The patch must read as continuous ground with no '
    'visible edges, as if cut from a much larger area, so that it can be tiled. '
    'Content: {content} '
    'Save it as height.png in the current directory and then reply with the single word DONE.'
)

COMMON_A = (
    'Generate ONE image with your image generation tool: a {size}x{size} photograph of a '
    '{tile} m x {tile} m patch of natural ground, taken exactly top-down (orthographic, camera '
    'pointing straight down, no perspective), evenly lit by an overcast sky so there are no '
    'cast shadows, no specular highlights and no vignetting: an ALBEDO texture for a game. '
    'Photorealistic, high detail, sharp focus everywhere, no motion blur, no depth of field. '
    'Matte mineral surfaces only, nothing glossy or wet. Muted, natural, slightly desaturated '
    'colours. The patch must read as continuous ground with no visible edges, as if cut from '
    'a much larger area, so that it can be tiled: no large single feature in the middle, no '
    'border, no text. Content: {content} '
    'Save it as albedo.png in the current directory and then reply with the single word DONE.'
)

COMMON_C = (
    'Colourise the attached greyscale photograph. It is a top-down, flat-lit (overcast, no cast '
    'shadows) photograph of a {tile} m x {tile} m patch of natural ground. Produce a full-colour '
    'version of THIS SAME PHOTOGRAPH at {size}x{size}: do not redraw, move, add or remove '
    'anything; every edge, stone, crack and grain must stay exactly where it is, as if you had '
    'only added colour to the existing pixels. Keep the lighting flat: no new shadows, no '
    'highlights, matte mineral surfaces. Muted, natural, slightly desaturated colours. '
    'Colours and materials: {content} '
    'Save it as albedo.png in the current directory and then reply with the single word DONE.'
)

# name -> dict(tile m, relief m (peak-to-peak of the height image), sat, content_h, content_a)
MATERIALS = {
    'rock': dict(tile=2.0, relief=0.16, sat=0.9,
        h='fractured sedimentary bedrock: flat-topped polygonal blocks 10 to 40 cm across '
          'separated by deep narrow cracks, a few blocks tipped so one edge stands proud, '
          'faint horizontal bedding steps across the faces, small spalled chips lying in the cracks.',
        a='grey-buff siltstone bedrock, block tops bleached pale, crack interiors dark with '
          'iron-brown staining, thin pale mineral veins, a little dust in the low spots.'),
    'basalt': dict(tile=2.0, relief=0.30, sat=0.8,
        h='dark vesicular basalt pavement: rounded lobes and slabs 15 to 50 cm across, '
          'contraction cracks between them, scattered small pits and vesicles, a few '
          'angular broken fragments lying on top.',
        a='very dark grey to black basalt with a matte weathered skin, rust-brown oxidation on '
          'exposed lobes, pale grey dust settled in the pits and cracks, a few paler grey clasts.'),
    'sand': dict(tile=2.0, relief=0.035, sat=0.9,
        h='fine dune sand: asymmetric wind ripples 6 to 10 cm apart running diagonally, '
          'gentle stoss slopes and sharper crests, the ripples forking and dying out, '
          'a sparse scatter of coarse granules lying in the troughs, one or two small scour pits.',
        a='pale oxide-orange to bone-coloured fine sand, ripple crests slightly paler and '
          'troughs slightly darker with a few darker coarse grains, uniform matte.'),
    'regolith': dict(tile=2.0, relief=0.045, sat=0.7,
        h='fine grey powder regolith with scattered small angular fragments 1 to 6 cm across '
          'half-buried in it, a few shallow depressions, subtle clumped texture of the powder, '
          'no vegetation, no water features.',
        a='neutral grey regolith powder, slightly warmer on the fragments, fragments a mix of '
          'darker grey and pale grey stone, matte, airless-world look.'),
    'scree': dict(tile=2.0, relief=0.20, sat=0.85,
        h='a packed bed of angular rock clasts of mixed sizes from 2 to 30 cm, larger ones '
          'partly overlapping, deep gaps between clasts, no soil visible, no rounded pebbles.',
        a='angular grey and buff stone clasts, each a slightly different shade, some with rust '
          'stains, some pale bleached, deep gaps between them dark with fine dust.'),
    'crust': dict(tile=2.0, relief=0.08, sat=0.85,
        h='desiccated clay pan: polygonal mud plates 10 to 25 cm across with upcurled edges, '
          'deep cracks between plates, plate surfaces slightly domed, a little fine sand '
          'collected in the widest cracks.',
        a='pale bone and light tan dried clay, plate edges paler where they curl up, crack '
          'interiors darker and browner, fine pale sand in the widest cracks.'),
    'soil': dict(tile=2.0, relief=0.06, sat=0.75,
        h='dry compact soil with sparse dead grass stubble and rootlets pressed flat, a few '
          'small stones 1 to 5 cm across half buried, fine cracks, small hoof-print-like '
          'depressions, no living plants.',
        a='dry dun-coloured earth, dead straw-coloured grass stubble and rootlets, small grey '
          'and brown stones, slightly darker damp-looking soil in the depressions.'),
    'lichen': dict(tile=2.0, relief=0.15, sat=0.8,
        h='weathered bedrock outcrop surface: rounded knobs and shallow basins, a network of '
          'fine joints, some flakes of stone standing slightly proud, crusty raised patches '
          'where lichen colonies sit on the rock.',
        a='grey weathered granite-like rock, patches of pale sage and ochre lichen, dark '
          'olive moss in the joints, rust staining downslope of the joints, matte.'),
    'snow': dict(tile=2.0, relief=0.08, sat=0.6,
        h='wind-sculpted snow surface: sastrugi ridges 10 to 30 cm apart aligned diagonally, '
          'scalloped hollows between them, a hard wind crust with small broken plates, a few '
          'blown snow granules.',
        a='white to very pale blue-grey snow, crust slightly greyer and more granular than '
          'the fresh hollows, faint blue in the deepest hollows, matte, no sparkle.'),
    'ice': dict(tile=2.0, relief=0.06, sat=0.7,
        h='old glacier ice surface: irregular fracture network with cracks of varied depth, '
          'smooth slightly undulating plates between them, trapped bubble clusters as fine '
          'pitting, a dusting of frost in the hollows.',
        a='pale glacial blue-white ice, cracks deeper blue-grey, frost patches white and '
          'granular, occasional thin dark dust bands, matte frosted surface not glossy.'),
    'lava': dict(tile=2.0, relief=0.20, sat=0.8,
        h='cooled ropy lava crust: folded rope-like ridges 5 to 15 cm apart bending around '
          'each other, broken slabs where the crust cracked and tilted, sharp clinker '
          'fragments in the gaps.',
        a='black to very dark brown-grey lava crust with a dull iridescent grey sheen on the '
          'rope crests, rust-red oxidation in the folds, pale grey ash in the gaps, matte.'),
    'rust': dict(tile=2.0, relief=0.11, sat=0.9,
        h='iron-oxide gravel plain: rounded hematite concretions 1 to 8 cm across half '
          'buried in fine dust, small ridges of coarser gravel, shallow scours, no vegetation.',
        a='deep rust-red and brown hematite pebbles with dark purplish-grey ones among them, '
          'fine pale orange dust between and on them, matte.'),
    'salt': dict(tile=2.0, relief=0.06, sat=0.7,
        h='evaporite salt pan: polygonal plates 20 to 40 cm across with raised crystalline '
          'ridges along the plate edges, plate centres slightly sunken and smooth, a few '
          'small crystalline lumps.',
        a='off-white to pale bone salt crust, ridges brighter white and crystalline, plate '
          'centres slightly grey-tan with fine dust, faint ochre staining in places, matte.'),
}


def shade(height_png, out_png, tile_m, relief_m):
    """A *flat* render of the height for the colourise stage: occlusion and
    elevation only, no directional light. Handed a lit relief render the model
    redrew the geometry; handed something that reads as an overcast photograph
    and asked to colourise it, it kept every stone where it was."""
    h = matlib.load_gray(height_png)
    h = matlib.make_seamless(h, 3)
    hm = (h - h.mean()) * relief_m
    mpp = tile_m / h.shape[1]
    ao = matlib.ao_from_height(hm, mpp, radius_px=40)
    hn = (h - h.min()) / max(h.max() - h.min(), 1e-6)
    img = np.clip(0.30 + 0.45 * ao + 0.25 * hn, 0, 1)
    Image.fromarray((img * 255).astype(np.uint8)).save(out_png)


def codex(prompt, workdir, image=None, timeout=1500):
    cmd = ['codex', 'exec', '--skip-git-repo-check', '--sandbox', 'workspace-write', '-C', workdir]
    if image:
        cmd += ['-i', image]
    cmd += ['-']
    t0 = time.time()
    r = subprocess.run(cmd, input=prompt, capture_output=True, text=True, timeout=timeout)
    tail = (r.stdout or '')[-600:]
    print('  codex %.0fs  %s' % (time.time() - t0, tail.strip().replace('\n', ' | ')[-300:]))
    if r.returncode != 0:
        print(r.stderr[-1500:])
    return r.returncode == 0


def run(name, stage, work):
    m = MATERIALS[name]
    wd = os.path.join(work, name)
    os.makedirs(wd, exist_ok=True)
    if not os.path.isdir(os.path.join(wd, '.git')):
        subprocess.run(['git', 'init', '-q', wd], check=False)
    hp = os.path.join(wd, 'height.png')
    ap = os.path.join(wd, 'albedo.png')
    sp = os.path.join(wd, 'shaded.png')

    if stage in ('height', 'all'):
        print('%s: height' % name)
        ok = codex(COMMON_H.format(size=SIZE, tile=m['tile'], content=m['h']), wd)
        if not ok or not os.path.exists(hp):
            raise SystemExit('%s: height stage produced nothing' % name)
    if stage in ('albedo', 'all'):
        print('%s: albedo' % name)
        ok = codex(COMMON_A.format(size=SIZE, tile=m['tile'], content=m['a']), wd)
        if not ok or not os.path.exists(ap):
            raise SystemExit('%s: albedo stage produced nothing' % name)
    if stage == 'colour':
        # height -> flat grey reference -> colourised albedo, registered
        if not os.path.exists(hp):
            raise SystemExit('%s: no height.png; run the height stage first' % name)
        shade(hp, sp, m['tile'], m['relief'])
        print('%s: colourise' % name)
        ok = codex(COMMON_C.format(size=SIZE, tile=m['tile'], content=m['a']), wd, image=sp)
        if not ok or not os.path.exists(ap):
            raise SystemExit('%s: colour stage produced nothing' % name)
    if stage in ('build', 'all'):
        if not os.path.exists(ap):
            raise SystemExit('%s: need albedo.png' % name)
        print('%s: build%s' % (name, '' if os.path.exists(hp) else ' (height derived from albedo)'))
        matlib.build('mat_' + name, hp if os.path.exists(hp) else None, ap, OUT_DIR,
                     tile_m=m['tile'], relief_m=m['relief'], size=SIZE, sat=m['sat'])


if __name__ == '__main__':
    args = sys.argv[1:]
    if not args or '--list' in args:
        for k, v in MATERIALS.items():
            print('%-10s tile %.1f m  relief %.3f m' % (k, v['tile'], v['relief']))
        sys.exit(0)
    opt = lambda k, d: args[args.index(k) + 1] if k in args else d
    stage = opt('--stage', 'all')
    work = opt('--work', os.path.join(ROOT, 'shots', 'matgen'))
    names = [a for a in args if not a.startswith('--') and a not in (stage, work)]
    for n in names:
        if n not in MATERIALS:
            raise SystemExit('unknown material %s' % n)
        run(n, stage, work)
