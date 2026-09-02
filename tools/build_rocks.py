#!/usr/bin/env python3
"""
Build the scatter's rock library in Blender and export it as one GLB.

    python3 tools/build_rocks.py            # -> public/models/rocks.glb
    python3 tools/build_rocks.py --n 8 --tris 900

Every stone in the landed scene used to be one icosphere deformed in its
vertex shader — a support function of a box and two cut planes, a fractal
radius, a bedding step. That gives a *convex-ish* lump every time, and a field
of them at every size from grit to outcrop is the "potatoes" a reviewer
called it. A broken stone is not a deformed sphere: it has flat fracture
faces meeting at edges, chips missing from its corners, and one long axis.

So this carves them. Each variant starts as a dense icosphere, is cut by a
handful of random planes (the fracture faces), has smaller planes taken off
its corners (the chips), is displaced by two octaves of noise (the grain and
the weathering), then remeshed and decimated to a fixed triangle budget with
flat-ish shading preserved. Ambient occlusion is baked to a colour attribute
so a stone's own creases darken without a texture; the surface detail itself
comes from the terrain material the rock shader already samples triplanar.

Eight variants, in three families the placement code can pick by seed: slabs
(one short axis), blocks (roughly equant, sharp) and boulders (rounded,
weathered). The GLB carries positions, normals and COLOR_0 (AO in R). Each
variant is normalised so its longest axis is 1 unit and it sits on y = 0 at
its lowest point; the shader scales it by the instance's radii as before.

Runs headless in its own Blender, like bake_terrain.py, so it touches nobody's
open scene.
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(ROOT, 'public', 'models', 'rocks.glb')
BLENDER = os.environ.get('BLENDER', '/Applications/Blender.app/Contents/MacOS/Blender')


def drive(args):
    cmd = [BLENDER, '--background', '--factory-startup', '--python', __file__, '--', 'BUILD'] + args
    r = subprocess.run(cmd, capture_output=True, text=True)
    print((r.stdout or '')[-1500:])
    # Blender exits 0 even when the script raised; the traceback is on stderr
    err = [l for l in (r.stderr or '').splitlines() if 'Warning' not in l]
    if err:
        print('\n'.join(err[-25:]))
    if r.returncode != 0 or not os.path.exists(OUT):
        raise SystemExit('blender failed')
    print('%s  %d KB' % (OUT, os.path.getsize(OUT) // 1024))


def blender_main(args):
    import bpy
    import bmesh
    import random
    import math
    from mathutils import Vector, noise

    opt = lambda k, d: type(d)(args[args.index(k) + 1]) if k in args else d
    N = opt('--n', 11)
    TRIS = opt('--tris', 900)

    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene

    def cut(bm, origin, normal):
        """Bisect and delete the outer half: one fracture face."""
        geom = bm.verts[:] + bm.edges[:] + bm.faces[:]
        res = bmesh.ops.bisect_plane(bm, geom=geom, plane_co=origin, plane_no=normal,
                                     clear_outer=True, clear_inner=False)
        # close the hole the cut left
        edges = [e for e in res['geom_cut'] if isinstance(e, bmesh.types.BMEdge)]
        if edges:
            bmesh.ops.holes_fill(bm, edges=edges, sides=0)

    def make_rock(i, family, rnd):
        bm = bmesh.new()
        bmesh.ops.create_icosphere(bm, subdivisions=5, radius=1.0)
        # the three radii of the family
        if family == 'slab':
            sc = Vector((1.0, rnd.uniform(0.22, 0.38), rnd.uniform(0.55, 0.85)))
        elif family == 'block':
            sc = Vector((1.0, rnd.uniform(0.6, 0.95), rnd.uniform(0.6, 0.95)))
        elif family == 'column':
            # a jointed column: long axis, near-equant section, six vertical facets
            sc = Vector((1.0, rnd.uniform(0.30, 0.42), rnd.uniform(0.30, 0.42)))
        elif family == 'shard':
            # a thin tall wedge, the piece that splits off a column
            sc = Vector((1.0, rnd.uniform(0.34, 0.5), rnd.uniform(0.12, 0.2)))
        else:
            sc = Vector((1.0, rnd.uniform(0.55, 0.85), rnd.uniform(0.7, 0.95)))
        for v in bm.verts:
            v.co = Vector((v.co.x * sc.x, v.co.y * sc.y, v.co.z * sc.z))
        # fracture faces: a few large planes, mostly around the sides
        ncut = {'slab': rnd.randint(6, 9), 'block': rnd.randint(9, 13), 'boulder': rnd.randint(3, 5),
                'column': 2, 'shard': rnd.randint(4, 6)}[family]
        if family == 'column':
            # six facets round the long (x) axis, then two end joints
            ph = rnd.uniform(0, 1)
            for k in range(6):
                a = (k + ph) * 6.2831853 / 6.0
                n = Vector((0.0, math.cos(a), math.sin(a)))
                cut(bm, n * (Vector((0, sc.y * abs(n.y), sc.z * abs(n.z))).length * rnd.uniform(0.80, 0.92)), n)
        for _ in range(ncut):
            n = Vector((rnd.gauss(0, 1), rnd.gauss(0, 0.6), rnd.gauss(0, 1))).normalized()
            if family == 'column':
                n = Vector((rnd.choice((-1.0, 1.0)), rnd.gauss(0, 0.12), rnd.gauss(0, 0.12))).normalized()
            depth = rnd.uniform(0.55, 0.85) if family != 'column' else rnd.uniform(0.86, 0.96)
            cut(bm, n * (Vector((sc.x * abs(n.x), sc.y * abs(n.y), sc.z * abs(n.z))).length * depth), n)
        # chips off the corners: small cuts far out
        for _ in range(rnd.randint(6, 11)):
            n = Vector((rnd.gauss(0, 1), rnd.gauss(0, 1), rnd.gauss(0, 1))).normalized()
            cut(bm, n * rnd.uniform(0.74, 0.92) * max(sc), n)
        bm.normal_update()
        # weathering: two octaves of noise along the normal; boulders more, slabs less
        amp = {'slab': 0.012, 'block': 0.010, 'boulder': 0.085, 'column': 0.014, 'shard': 0.008}[family]
        seed = Vector((i * 7.3, i * 1.9, i * 3.1))
        for v in bm.verts:
            p = v.co * 1.8 + seed
            d = noise.noise(p) * 0.65 + noise.noise(p * 2.7 + seed) * 0.35
            v.co += v.normal * (d * amp)
        # bedding on some blocks: quantise y a little
        if family == 'block' and rnd.random() < 0.5:
            step = rnd.uniform(0.12, 0.22)
            for v in bm.verts:
                q = round(v.co.y / step) * step
                v.co.y = v.co.y * 0.55 + q * 0.45
        me = bpy.data.meshes.new('rock%d' % i)
        bm.to_mesh(me)
        bm.free()
        ob = bpy.data.objects.new('rock%d' % i, me)
        scene.collection.objects.link(ob)
        return ob

    def finish(ob):
        """Remesh (to heal the cuts into one clean manifold), decimate to the
        budget, shade with an angle split so fracture edges stay sharp, bake AO
        to a colour attribute, normalise size and rest on y = 0."""
        bpy.context.view_layer.objects.active = ob
        ob.select_set(True)
        rm = ob.modifiers.new('remesh', 'REMESH')
        rm.mode = 'VOXEL'
        rm.voxel_size = 0.016
        rm.use_smooth_shade = False
        bpy.ops.object.modifier_apply(modifier='remesh')
        dec = ob.modifiers.new('dec', 'DECIMATE')
        dec.ratio = max(0.01, min(1.0, TRIS / max(len(ob.data.polygons), 1)))
        bpy.ops.object.modifier_apply(modifier='dec')
        # sharp fracture edges, smooth weathered faces
        for p in ob.data.polygons:
            p.use_smooth = True
        bpy.ops.object.shade_smooth_by_angle(angle=0.6)
        # normalise: longest axis 1, lowest point on y = 0
        xs = [v.co.x for v in ob.data.vertices]; ys = [v.co.y for v in ob.data.vertices]; zs = [v.co.z for v in ob.data.vertices]
        L = max(max(xs) - min(xs), max(ys) - min(ys), max(zs) - min(zs))
        cx = (max(xs) + min(xs)) * 0.5; cz = (max(zs) + min(zs)) * 0.5; y0 = min(ys)
        for v in ob.data.vertices:
            v.co = Vector(((v.co.x - cx) / L, (v.co.y - y0) / L, (v.co.z - cz) / L))
        # AO to a colour attribute
        ob.data.color_attributes.new(name='ao', type='BYTE_COLOR', domain='CORNER')
        ob.data.color_attributes.active_color = ob.data.color_attributes['ao']
        mat = bpy.data.materials.new('m'); mat.use_nodes = True
        ob.data.materials.append(mat)
        ob.select_set(False)

    rnd = random.Random(1234)
    fams = ['slab', 'slab', 'slab', 'block', 'block', 'block', 'boulder', 'boulder',
            'column', 'column', 'shard']
    rocks = []
    for i in range(N):
        ob = make_rock(i, fams[i % len(fams)], rnd)
        finish(ob)
        rocks.append(ob)

    # Spread them out *before* the bake — eight stones stacked on the origin
    # occlude each other and bake to a mean of 0.2
    for i, ob in enumerate(rocks):
        ob.location = (i * 3.0, 0, 0)

    # Bake AO for all at once
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.cycles.samples = 64
    scene.render.bake.target = 'VERTEX_COLORS'
    world = bpy.data.worlds.new('w'); scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get('Background')
    if bg:
        bg.inputs[0].default_value = (1, 1, 1, 1)
    for ob in rocks:
        ob.select_set(True)
    bpy.context.view_layer.objects.active = rocks[0]
    bpy.ops.object.bake(type='AO')
    for ob in rocks:
        ob.select_set(False)
        col = ob.data.color_attributes['ao'].data
        vals = [c.color[0] for c in col]
        print(ob.name, 'ao mean %.3f min %.3f max %.3f' % (sum(vals) / len(vals), min(vals), max(vals)))

    # Two coarser LODs per stone, for the bands whose instances are a few
    # pixels across: the same carved silhouette at about 500 and 160 triangles.
    # Decimate keeps the colour attribute, so the AO travels with them.
    lods = []
    for i, ob in enumerate(rocks):
        for li, tris in ((1, 500), (2, 160)):
            d = ob.copy(); d.data = ob.data.copy(); d.name = '%s_lod%d' % (ob.name, li)
            scene.collection.objects.link(d)
            bpy.context.view_layer.objects.active = d
            for o in scene.objects: o.select_set(o is d)
            dec = d.modifiers.new('dec', 'DECIMATE')
            dec.ratio = max(0.01, min(1.0, tris / max(len(d.data.polygons) * 2, 1)))
            bpy.ops.object.modifier_apply(modifier='dec')
            d.location = (i * 3.0, li * 3.0, 0)
            lods.append(d)
    for o in scene.objects: o.select_set(False)
    for i, ob in enumerate(rocks):
        ob['family'] = fams[i % len(fams)]
        ob.select_set(True)
    for d in lods: d.select_set(True)
    bpy.ops.export_scene.gltf(filepath=OUT, export_format='GLB', use_selection=True,
                              export_apply=True, export_normals=True, export_vertex_color='ACTIVE',
                              export_materials='NONE', export_yup=True)
    print('exported', len(rocks), 'rocks',
          [len(o.data.polygons) for o in rocks], 'lods', [len(o.data.polygons) for o in lods])


if __name__ == '__main__':
    if 'BUILD' in sys.argv:
        blender_main(sys.argv[sys.argv.index('BUILD') + 1:])
    else:
        drive(sys.argv[1:])
