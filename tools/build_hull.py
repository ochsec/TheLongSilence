#!/usr/bin/env python3
"""
Build the Pale Seeker's hull in headless Blender and export public/models/hull.glb.

    python3 tools/build_hull.py             # build + export
    python3 tools/build_hull.py --preview   # also render three framings to shots/hull/

The procedural hull was a truss with tanks on it — a spine of cylinders, a
drum, a hammerhead box and two outriggers — and however well it was surfaced
it read as parts, not as a vessel. This is one lofted body. A stepped
octagonal cross-section is swept from a blunt faceted bow to a deep stern,
with a brow for the flight deck glazing, a shoulder where the pressure hull
begins, and a keel; panel bays, the dorsal trench, the keel channel, the
airlock pocket and the intake troughs are cut *into* that skin with insets so
one light describes one object, and a fine tier of greebles at about a
sixtieth of the length sits only where the plate is otherwise clean. The
engine outriggers become lofted booms carrying faceted nacelles with proper
bells; the sail is a lofted fin. Every edge is bevelled.

Coordinates are the game's: metres, X starboard, Y up, Z aft (forward is -Z),
origin on the ship datum, so the constants hull.js keys everything else to
are honoured: the pressure hull is 10.4 m across about z -21..9 (the
registration stripe is a cylindrical decal at r 5.2), the nacelle datums are
at (±11, -3.4, 17) with the bell mouths at z 24.4, the sail cap carries the
strobe at (0, 15.9, 15.4), the dish gimbal is at (-4.2, 7.2, -14), soot
starts aft of z 6, and the gear trunnions are at y -4.9. Exported with
export_yup=False so the numbers here are the numbers in the game.

Meshes are joined per material and named for hull.js's buckets: paint,
paint_big, paint_fine, structure, metal, machinery, accent, trim, glass, lit.
No textures: the game's dress() supplies plating, bleach, soot, decals and
wear from ship-space position, and bakes occlusion from the geometry.
"""
import math
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(ROOT, 'public', 'models', 'hull.glb')
PREVIEW = os.path.join(ROOT, 'shots', 'hull')
BLENDER = os.environ.get('BLENDER', '/Applications/Blender.app/Contents/MacOS/Blender')


def drive(args):
    cmd = [BLENDER, '--background', '--factory-startup', '--python', __file__, '--', 'BUILD'] + args
    r = subprocess.run(cmd, capture_output=True, text=True)
    out = r.stdout or ''
    for l in out.splitlines():
        if l.startswith('[hull]'):
            print(l)
    err = [l for l in (r.stderr or '').splitlines() if 'Warning' not in l and 'Deprecat' not in l]
    if err:
        print('\n'.join(err[-25:]))
    if not os.path.exists(OUT):
        raise SystemExit('blender failed')
    print('%s  %d KB' % (OUT, os.path.getsize(OUT) // 1024))


def blender_main(args):
    import bpy
    import bmesh
    import random
    from mathutils import Vector

    random.seed(1101)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    MATS = {}

    def mat(name):
        if name not in MATS:
            m = bpy.data.materials.new(name)
            MATS[name] = m
        return MATS[name]

    parts = []   # (object, material name)

    # ------------------------------------------------------------ helpers
    def oct_ring(w, h, cx, cy, y0=0.0):
        """An octagon in the XY plane (game: X across, Y up) with independent
        chamfer widths cx (across) and cy (up). Returns [(x, y)]."""
        a, b = w * 0.5, h * 0.5
        return [(a, y0 + b - cy), (a - cx, y0 + b), (-(a - cx), y0 + b), (-a, y0 + b - cy),
                (-a, y0 - (b - cy)), (-(a - cx), y0 - b), (a - cx, y0 - b), (a, y0 - (b - cy))]

    def loft(name, sections, mname, cap_a=True, cap_b=True, ring=oct_ring):
        """sections: (z, w, h, cx, cy, y_offset). Swept along Z."""
        bm = bmesh.new()
        rings = []
        for (z, w, h, cx, cy, dy) in sections:
            rings.append([bm.verts.new((x, y, z)) for (x, y) in ring(w, h, cx, cy, dy)])
        n = len(rings[0])
        for A, B in zip(rings, rings[1:]):
            for i in range(n):
                j = (i + 1) % n
                bm.faces.new((A[i], B[i], B[j], A[j]))
        if cap_a:
            bm.faces.new(rings[0])
        if cap_b:
            bm.faces.new(list(reversed(rings[-1])))
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        me = bpy.data.meshes.new(name)
        bm.to_mesh(me)
        bm.free()
        ob = bpy.data.objects.new(name, me)
        scene.collection.objects.link(ob)
        ob.data.materials.append(mat(mname))
        parts.append(ob)
        return ob

    def edit(ob, fn):
        bm = bmesh.new()
        bm.from_mesh(ob.data)
        bm.faces.ensure_lookup_table()
        fn(bm)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bm.to_mesh(ob.data)
        bm.free()
        ob.data.update()

    def subdivide(ob, cuts=2):
        def go(bm):
            bmesh.ops.subdivide_edges(bm, edges=list(bm.edges), cuts=cuts, use_grid_fill=True)
        edit(ob, go)

    def add_slot(ob, mname):
        ob.data.materials.append(mat(mname))
        return len(ob.data.materials) - 1

    def recess(ob, pick, thickness=0.8, depth=-0.4, slot=None):
        def go(bm):
            sel = [f for f in bm.faces if pick(f)]
            if not sel:
                return
            bmesh.ops.inset_region(bm, faces=sel, thickness=thickness, depth=0.0,
                                   use_even_offset=True, use_boundary=True)
            for f in sel:
                bmesh.ops.translate(bm, verts=list(f.verts), vec=f.normal.normalized() * depth)
                if slot is not None:
                    f.material_index = slot
        edit(ob, go)

    def greeble(ob, pick, count=80, lo=0.15, hi=0.5, depth=0.22, slot=None):
        def go(bm):
            cand = [f for f in bm.faces if pick(f)]
            random.shuffle(cand)
            for f in cand[:count]:
                bmesh.ops.inset_individual(bm, faces=[f], thickness=random.uniform(lo, hi),
                                           depth=0.0, use_even_offset=True)
                d = random.choice((depth, -depth, depth * 0.5, -depth * 0.7))
                bmesh.ops.translate(bm, verts=list(f.verts), vec=f.normal.normalized() * d)
                if slot is not None and random.random() < 0.4:
                    f.material_index = slot
        edit(ob, go)

    def slab(name, size, loc, rot=(0, 0, 0), mname='metal'):
        bpy.ops.mesh.primitive_cube_add(size=1, location=loc, rotation=rot)
        ob = bpy.context.active_object
        ob.name = name
        ob.scale = size
        bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
        ob.data.materials.append(mat(mname))
        parts.append(ob)
        return ob

    def bevel(ob, w=0.12, seg=2, angle=40):
        m = ob.modifiers.new('bev', 'BEVEL')
        m.width = w
        m.segments = seg
        m.limit_method = 'ANGLE'
        m.angle_limit = math.radians(angle)
        m.harden_normals = False

    def center(f):
        return f.calc_center_median()

    # ------------------------------------------------------------ the body
    # (z, width, height, chamfer x, chamfer y, y offset). Blunt faceted bow,
    # a brow for the glazing, a shoulder into the deep pressure hull, a long
    # parallel midbody the eye can measure against, and a stern step. Stations
    # every couple of metres so every face is a ring quad: a bay cut across a
    # z-range is then a clean rectangle, not a staircase.
    KEY = [
        (-54.0, 3.6, 3.2, 1.0, 0.9, 1.2),
        (-52.5, 5.4, 4.6, 1.4, 1.2, 1.3),
        (-49.0, 7.0, 6.0, 1.8, 1.5, 1.4),
        (-44.0, 8.0, 6.8, 2.0, 1.6, 1.3),
        (-40.0, 8.2, 7.0, 2.0, 1.6, 1.0),
        (-30.0, 8.4, 7.4, 2.0, 1.7, 0.4),
        (-24.0, 9.6, 8.8, 2.4, 2.0, 0.1),
        (-22.0, 10.4, 10.4, 2.6, 2.4, 0.0),
        (  9.0, 10.4, 10.4, 2.6, 2.4, 0.0),
        ( 10.5,  9.6,  9.8, 2.4, 2.2, 0.2),
        ( 16.0,  9.0,  9.2, 2.2, 2.0, 0.4),
        ( 20.0,  7.8,  8.0, 2.0, 1.8, 0.5),
        ( 22.5,  6.2,  6.4, 1.6, 1.5, 0.5),
    ]
    def densify(key, step=1.6):
        out = []
        for a, b in zip(key, key[1:]):
            n = max(1, int(round((b[0] - a[0]) / step)))
            for i in range(n):
                t = i / n
                out.append(tuple(a[k] + (b[k] - a[k]) * t for k in range(6)))
        out.append(key[-1])
        return out
    BODY = densify(KEY)
    body = loft('body', BODY, 'paint')
    i_struct = add_slot(body, 'structure')
    i_accent = add_slot(body, 'accent')
    i_dark = add_slot(body, 'machinery')
    i_glass = add_slot(body, 'glass')

    def flank(f, z0, z1, sx, ny=0.55):
        c = center(f)
        return z0 < c.z < z1 and f.normal.x * sx > 0.72 and abs(f.normal.y) < ny

    # flight-deck glazing: a recessed band across the brow, both sides and top
    recess(body, lambda f: (-52.0 < center(f).z < -46.0 and center(f).y > 2.0
                            and (f.normal.y > 0.35 or abs(f.normal.x) > 0.5)),
           thickness=0.30, depth=-0.28, slot=i_glass)
    # medium tier: flank panel bays on the pressure hull and the forebody
    for (z0, z1, sx, sl) in ((-21, -13, 1, i_struct), (-21, -13, -1, i_struct),
                             (-5, 6, 1, i_accent), (-5, 6, -1, i_accent),
                             (-40, -31, 1, i_struct), (-40, -31, -1, i_struct)):
        recess(body, lambda f, a=z0, b=z1, s=sx: flank(f, a, b, s), thickness=0.5, depth=-0.45, slot=sl)
    # the airlock pocket, starboard, where the hatch stencil lands (z -9..-5.8)
    recess(body, lambda f: flank(f, -10.5, -6.5, 1, 0.35) and 0.0 < center(f).y < 3.5,
           thickness=0.35, depth=-1.4, slot=i_dark)
    # dorsal trench down the spine of the pressure hull (the name decal runs here)
    recess(body, lambda f: (-19 < center(f).z < 8 and f.normal.y > 0.85 and abs(center(f).x) < 2.8),
           thickness=0.45, depth=-0.7, slot=i_struct)
    # ventral keel channel
    recess(body, lambda f: (-20 < center(f).z < 12 and f.normal.y < -0.85 and abs(center(f).x) < 2.6),
           thickness=0.5, depth=-0.6, slot=i_struct)
    # intake troughs either side of the stern step
    recess(body, lambda f: (12 < center(f).z < 20 and abs(f.normal.x) > 0.6 and 0.0 < center(f).y < 3.0),
           thickness=0.35, depth=-1.0, slot=i_dark)
    # panel seams: shallow grooves inset into every remaining plate, which is
    # what a rolled-plate hull actually shows at this scale
    recess(body, lambda f: f.material_index == 0 and f.calc_area() > 0.8 and center(f).z > -46,
           thickness=0.07, depth=-0.06)
    # a few hatches and housings, small and shallow, flanks only
    greeble(body, lambda f: (f.calc_area() > 1.5 and center(f).z > -44 and abs(f.normal.y) < 0.6
                             and f.material_index == 0),
            count=28, lo=0.18, hi=0.36, depth=0.08, slot=i_dark)
    bevel(body, 0.08, 2)

    # ------------------------------------------------------------ chines
    # A pair of long strakes down the lower flanks: they break the barrel and
    # carry the RCS quads and handrails hull.js still adds.
    for sx in (1, -1):
        ch = loft('chine%+d' % sx, [
            (-38.0, 0.9, 0.6, 0.2, 0.15, -2.6), (-30.0, 1.6, 1.0, 0.35, 0.25, -3.2),
            (-22.0, 2.0, 1.2, 0.4, 0.3, -4.4), (0.0, 2.0, 1.2, 0.4, 0.3, -4.4),
            (12.0, 1.6, 1.0, 0.35, 0.25, -3.8), (18.0, 0.9, 0.6, 0.2, 0.15, -3.0)], 'metal')
        for v in ch.data.vertices:
            v.co.x += sx * 4.9
        bevel(ch, 0.06, 2)

    # ------------------------------------------------------------ dorsal sail
    # A lofted fin from the spine, thin, raked, carrying the strobe at its cap.
    def fin_ring(w, h, cx, cy, y0):
        a, b = w * 0.5, h * 0.5
        return [(a, y0 - b), (a * 0.55, y0 + b - cy), (0.0, y0 + b), (-a * 0.55, y0 + b - cy),
                (-a, y0 - b)]
    sail = loft('sail', [
        (3.0, 2.4, 0.8, 0.0, 0.2, 5.4), (5.5, 2.0, 4.2, 0.0, 0.5, 7.4),
        (9.0, 1.5, 7.6, 0.0, 0.8, 9.4), (13.0, 1.1, 8.4, 0.0, 0.8, 9.8),
        (16.5, 0.9, 6.8, 0.0, 0.7, 9.4), (18.8, 0.7, 3.0, 0.0, 0.3, 7.6),
        (19.6, 0.5, 0.9, 0.0, 0.15, 6.4)], 'paint_big', ring=fin_ring)
    i_sail_dark = add_slot(sail, 'structure')
    subdivide(sail, 1)
    recess(sail, lambda f: abs(f.normal.x) > 0.8 and 8.0 < center(f).y < 14.0 and f.calc_area() > 1.0,
           thickness=0.3, depth=-0.18, slot=i_sail_dark)
    bevel(sail, 0.06, 2)
    # a phased-array plate on the leading face
    slab('sail_array', (0.8, 3.2, 0.35), (0.0, 10.6, 5.8), rot=(math.radians(-10), 0, 0), mname='structure')

    # ------------------------------------------------------------ outriggers
    # Booms from the pressure hull out to the nacelle datums at (±11, -3.4, 17).
    for sx in (1, -1):
        boom = loft('boom%+d' % sx, [
            (2.0, 3.6, 3.2, 0.8, 0.7, -1.2), (8.0, 3.2, 2.8, 0.7, 0.6, -2.4),
            (13.0, 2.8, 2.4, 0.6, 0.5, -3.1), (18.0, 2.6, 2.2, 0.55, 0.5, -3.4)], 'structure')
        # lean the boom outward: x runs from the hull flank to the nacelle
        for v in boom.data.vertices:
            t = (v.co.z - 4.0) / 15.0
            v.co.x += sx * (5.0 + 6.0 * min(1.0, max(0.0, t)))
        bevel(boom, 0.08, 2)
        # nacelle: a faceted pod, wider aft, with a collar and a bell
        nac = loft('nacelle%+d' % sx, [
            (4.5, 3.4, 3.4, 0.9, 0.9, 0.0), (7.0, 5.4, 5.4, 1.5, 1.5, 0.0),
            (10.0, 6.2, 6.2, 1.7, 1.7, 0.0), (19.5, 6.2, 6.2, 1.7, 1.7, 0.0),
            (22.5, 5.4, 5.4, 1.5, 1.5, 0.0), (24.4, 4.4, 4.4, 1.2, 1.2, 0.0)], 'paint_fine')
        for v in nac.data.vertices:
            v.co.x += sx * 11.0
            v.co.y += -3.4
        i_nd = add_slot(nac, 'structure')
        subdivide(nac, 2)
        recess(nac, lambda f: (11 < center(f).z < 18 and abs(f.normal.y) > 0.7 and f.calc_area() > 0.6),
               thickness=0.35, depth=-0.3, slot=i_nd)
        greeble(nac, lambda f: f.calc_area() > 0.5 and f.material_index == 0, count=30, lo=0.1, hi=0.35, depth=0.12)
        bevel(nac, 0.07, 2)
        # containment collar and the bell, flaring aft; the mouth is the plume datum
        loft('collar%+d' % sx, [(19.6, 6.8, 6.8, 1.9, 1.9, 0.0), (21.0, 6.8, 6.8, 1.9, 1.9, 0.0)],
             'accent', cap_a=False, cap_b=False)
        bell = loft('bell%+d' % sx, [
            (23.6, 3.4, 3.4, 0.9, 0.9, 0.0), (25.5, 4.2, 4.2, 1.1, 1.1, 0.0),
            (27.5, 5.6, 5.6, 1.5, 1.5, 0.0), (28.6, 6.3, 6.3, 1.7, 1.7, 0.0)], 'metal',
            cap_a=True, cap_b=False)
        # the bell is a shell: an inner liner wound the other way, slightly smaller
        liner = loft('liner%+d' % sx, [
            (23.9, 3.0, 3.0, 0.8, 0.8, 0.0), (25.5, 3.8, 3.8, 1.0, 1.0, 0.0),
            (27.5, 5.2, 5.2, 1.4, 1.4, 0.0), (28.6, 5.9, 5.9, 1.6, 1.6, 0.0)], 'machinery',
            cap_a=False, cap_b=False)
        edit(liner, lambda bm: bmesh.ops.reverse_faces(bm, faces=bm.faces))
        for ob in (bell, liner):
            for v in ob.data.vertices:
                v.co.x += sx * 11.0
                v.co.y += -3.4
        for ob in (parts[-3], bell):
            for v in ob.data.vertices:
                if ob is parts[-3]:
                    v.co.x += sx * 11.0
                    v.co.y += -3.4
        bevel(bell, 0.05, 2)

    # ------------------------------------------------------------ sensor cheeks + boom root
    for sx in (1, -1):
        cheek = loft('cheek%+d' % sx, [
            (-50.0, 0.8, 1.2, 0.2, 0.3, 0.6), (-46.0, 1.4, 1.8, 0.35, 0.45, 0.4),
            (-41.0, 1.4, 1.8, 0.35, 0.45, 0.2), (-38.0, 0.7, 1.0, 0.2, 0.25, 0.0)], 'machinery')
        for v in cheek.data.vertices:
            v.co.x += sx * 4.3
        bevel(cheek, 0.05, 2)
    # the boom hull.js runs forward to z -66 needs a root socket on the bow
    root_sock = loft('boomroot', [(-56.5, 1.2, 1.2, 0.3, 0.3, 1.2), (-54.0, 1.8, 1.8, 0.45, 0.45, 1.2)],
                     'machinery')
    bevel(root_sock, 0.04, 2)

    # ------------------------------------------------------------ lit apertures
    # Portholes along the pressure hull, both flanks, staggered; and a lit
    # slot under the brow where the flight deck's lower glazing is.
    for sx in (1, -1):
        for i in range(6):
            z = -18.0 + i * 4.2 + (0.9 if sx > 0 else 0.0)
            slab('port%+d_%d' % (sx, i), (0.25, 0.9, 0.9), (sx * 5.28, 1.6 + 0.6 * ((i + (sx > 0)) % 2), z),
                 mname='lit')
    slab('deck_glass_l', (0.25, 0.8, 4.0), (0.0, 3.05, -49.6), mname='glass')

    # ------------------------------------------------------------ apply, join per material, export
    bpy.ops.object.select_all(action='DESELECT')
    for ob in parts:
        bpy.context.view_layer.objects.active = ob
        for m in list(ob.modifiers):
            bpy.ops.object.modifier_apply(modifier=m.name)
        for p in ob.data.polygons:
            p.use_smooth = True
        ob.select_set(True)
        bpy.ops.object.shade_smooth_by_angle(angle=math.radians(38))
        ob.select_set(False)

    # split every object by material into per-slot objects, then join by material
    bpy.ops.object.select_all(action='DESELECT')
    for ob in list(parts):
        if len(ob.data.materials) > 1:
            ob.select_set(True)
            bpy.context.view_layer.objects.active = ob
            bpy.ops.object.mode_set(mode='EDIT')
            bpy.ops.mesh.select_all(action='SELECT')
            bpy.ops.mesh.separate(type='MATERIAL')
            bpy.ops.object.mode_set(mode='OBJECT')
            ob.select_set(False)
    groups = {}
    for ob in scene.objects:
        if ob.type != 'MESH' or not ob.data.materials:
            continue
        groups.setdefault(ob.data.materials[0].name, []).append(ob)
    joined = []
    for mname, obs in groups.items():
        bpy.ops.object.select_all(action='DESELECT')
        for o in obs:
            o.select_set(True)
        bpy.context.view_layer.objects.active = obs[0]
        if len(obs) > 1:
            bpy.ops.object.join()
        j = bpy.context.active_object
        j.name = mname
        j.data.name = mname
        joined.append(j)
        tris = sum(len(p.vertices) - 2 for p in j.data.polygons)
        print('[hull] %-12s %7d tris' % (mname, tris))

    bpy.ops.object.select_all(action='DESELECT')
    for j in joined:
        j.select_set(True)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    bpy.ops.export_scene.gltf(filepath=OUT, export_format='GLB', use_selection=True,
                              export_apply=True, export_normals=True, export_materials='EXPORT',
                              export_yup=False, export_texcoords=False, export_vertex_color='NONE')

    if '--preview' in args:
        os.makedirs(PREVIEW, exist_ok=True)
        LIN = lambda h: tuple(((h >> s & 255) / 255) ** 2.2 for s in (16, 8, 0))
        COL = {'paint': 0x8e8d86, 'paint_big': 0x8e8d86, 'paint_fine': 0x8e8d86, 'structure': 0x23252a,
               'metal': 0x7b746a, 'machinery': 0x62655f, 'accent': 0x8c4418, 'trim': 0x9a9a97,
               'glass': 0x203040, 'lit': 0xffffff}
        for j in joined:
            m = j.data.materials[0]
            m.use_nodes = True
            b = m.node_tree.nodes.get('Principled BSDF')
            if b:
                b.inputs['Base Color'].default_value = (*LIN(COL.get(m.name, 0x808080)), 1)
                b.inputs['Roughness'].default_value = 0.75
                if m.name == 'lit':
                    b.inputs['Emission Color'].default_value = (0.6, 0.8, 1, 1)
                    b.inputs['Emission Strength'].default_value = 8
        sun = bpy.data.lights.new('sun', 'SUN'); sun.energy = 5; sun.angle = 0.01
        so = bpy.data.objects.new('sun', sun); scene.collection.objects.link(so)
        so.rotation_euler = (math.radians(50), math.radians(-20), math.radians(140))
        w = bpy.data.worlds.new('w'); scene.world = w; w.use_nodes = True
        w.node_tree.nodes['Background'].inputs[0].default_value = (0.02, 0.03, 0.05, 1)
        w.node_tree.nodes['Background'].inputs[1].default_value = 1.0
        cam = bpy.data.cameras.new('c'); cam.lens = 60
        co = bpy.data.objects.new('c', cam); scene.collection.objects.link(co); scene.camera = co
        scene.render.engine = 'CYCLES'; scene.cycles.samples = 48; scene.cycles.device = 'CPU'
        scene.render.resolution_x = 1400; scene.render.resolution_y = 800
        views = [('three_quarter', (62, 38, -118), (0, 2, -12)), ('profile', (110, 6, -14), (0, 1, -14)),
                 ('bow', (30, 14, -140), (0, 1, -20)), ('stern', (-48, 22, 96), (0, 0, 8))]
        for name, pos, look in views:
            co.location = pos
            # a look-at with the ship's own up (+Y): to_track_quat assumes Z-up
            from mathutils import Matrix
            f = (Vector(look) - Vector(pos)).normalized()
            r = f.cross(Vector((0, 1, 0))).normalized()
            u = r.cross(f)
            m = Matrix((r, u, -f)).transposed()
            co.rotation_euler = m.to_euler()
            scene.render.filepath = os.path.join(PREVIEW, name + '.png')
            bpy.ops.render.render(write_still=True)
            print('[hull] rendered', name)


if __name__ == '__main__':
    if 'BUILD' in sys.argv:
        blender_main(sys.argv[sys.argv.index('BUILD') + 1:])
    else:
        drive(sys.argv[1:])
