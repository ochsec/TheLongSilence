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

    def ell_ring(w, h, cx, cy, y0=0.0, n=20):
        """A rounded section: an ellipse with the chamfer widths ignored. The
        nacelles, collars and bells use it so a pod is a pod and not a bolt."""
        a, b = w * 0.5, h * 0.5
        return [(a * math.cos(2 * math.pi * i / n), y0 + b * math.sin(2 * math.pi * i / n)) for i in range(n)]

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
    # more dark bays: equipment blisters read as value, and value is what a
    # thumbnail keeps. Forebody deck, stern flanks, ventral forebody.
    recess(body, lambda f: (-38.5 < center(f).z < -33.0 and f.normal.y > 0.8 and abs(center(f).x) < 2.4),
           thickness=0.35, depth=-0.5, slot=i_struct)
    for sx in (1, -1):
        recess(body, lambda f, s_=sx: flank(f, 10.5, 15.5, s_, 0.45) and -3.2 < center(f).y < 0.2,
               thickness=0.3, depth=-0.4, slot=i_struct)
        recess(body, lambda f, s_=sx: flank(f, -36.0, -31.5, s_, 0.5) and -2.0 < center(f).y < 0.6,
               thickness=0.3, depth=-0.35, slot=i_dark)
    recess(body, lambda f: (-44 < center(f).z < -36 and f.normal.y < -0.85 and abs(center(f).x) < 2.2),
           thickness=0.35, depth=-0.45, slot=i_struct)
    # panel seams: shallow grooves inset into every remaining plate, which is
    # what a rolled-plate hull actually shows at this scale
    recess(body, lambda f: f.material_index == 0 and f.calc_area() > 0.8 and center(f).z > -46,
           thickness=0.07, depth=-0.06)
    # a few hatches and housings, small and shallow, flanks only
    greeble(body, lambda f: (f.calc_area() > 1.5 and center(f).z > -44 and abs(f.normal.y) < 0.6
                             and f.material_index == 0),
            count=90, lo=0.22, hi=0.48, depth=0.14, slot=i_dark)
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
            (22.5, 5.4, 5.4, 1.5, 1.5, 0.0), (24.4, 4.4, 4.4, 1.2, 1.2, 0.0)], 'paint_fine', ring=ell_ring)
        for v in nac.data.vertices:
            v.co.x += sx * 11.0
            v.co.y += -3.4
        i_nd = add_slot(nac, 'structure')
        subdivide(nac, 1)
        recess(nac, lambda f: (11 < center(f).z < 18 and abs(f.normal.y) > 0.7 and f.calc_area() > 0.6),
               thickness=0.35, depth=-0.3, slot=i_nd)
        greeble(nac, lambda f: f.calc_area() > 0.5 and f.material_index == 0, count=30, lo=0.1, hi=0.35, depth=0.12)
        bevel(nac, 0.07, 2)
        # containment collar and the bell, flaring aft; the mouth is the plume datum
        loft('collar%+d' % sx, [(19.6, 6.8, 6.8, 1.9, 1.9, 0.0), (21.0, 6.8, 6.8, 1.9, 1.9, 0.0)],
             'accent', cap_a=False, cap_b=False, ring=ell_ring)
        bell = loft('bell%+d' % sx, [
            (23.6, 3.4, 3.4, 0.9, 0.9, 0.0), (25.5, 4.2, 4.2, 1.1, 1.1, 0.0),
            (27.5, 5.6, 5.6, 1.5, 1.5, 0.0), (28.6, 6.3, 6.3, 1.7, 1.7, 0.0)], 'metal',
            cap_a=True, cap_b=False, ring=ell_ring)
        # the bell is a shell: an inner liner wound the other way, slightly smaller
        liner = loft('liner%+d' % sx, [
            (23.9, 3.0, 3.0, 0.8, 0.8, 0.0), (25.5, 3.8, 3.8, 1.0, 1.0, 0.0),
            (27.5, 5.2, 5.2, 1.4, 1.4, 0.0), (28.6, 5.9, 5.9, 1.6, 1.6, 0.0)], 'machinery',
            cap_a=False, cap_b=False, ring=ell_ring)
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

    # ------------------------------------------------------------ equipment
    # The loft is a *form*. A vehicle is a form with hardware bolted to it, and
    # the hardware clusters the way it does on any real spacecraft: attitude
    # thrusters in quads at the extremities, antennae and sensor domes where
    # they can see, a docking collar with handrails round it, radiators where
    # the sun never falls, conduit following the frames, hatches with hinges,
    # lights where a crew would need them, truss where two masses meet, and
    # ribs on the bells. Everything here is emitted into the buckets hull.js
    # already dresses, so it inherits plating, wear, soot and occlusion.
    from mathutils import Matrix

    def sec(z):
        """The body section at z, interpolated from KEY: (w, h, cx, cy, dy)."""
        if z <= KEY[0][0]:
            return KEY[0][1:]
        for a, b in zip(KEY, KEY[1:]):
            if a[0] <= z <= b[0]:
                t = (z - a[0]) / max(b[0] - a[0], 1e-6)
                return tuple(a[k] + (b[k] - a[k]) * t for k in range(1, 6))
        return KEY[-1][1:]

    def top_y(z):
        w, h, cx, cy, dy = sec(z)
        return dy + h * 0.5

    def bot_y(z):
        w, h, cx, cy, dy = sec(z)
        return dy - h * 0.5

    def flank_x(z):
        return sec(z)[0] * 0.5

    def obj_from_bm(bm, name, mname):
        me = bpy.data.meshes.new(name)
        bm.to_mesh(me)
        bm.free()
        ob = bpy.data.objects.new(name, me)
        scene.collection.objects.link(ob)
        ob.data.materials.append(mat(mname))
        parts.append(ob)
        return ob

    def cyl(name, a, b, r, mname, seg=12, r2=None):
        """A cylinder (or cone) from point a to point b."""
        a, b = Vector(a), Vector(b)
        d = b - a
        L = d.length
        bm = bmesh.new()
        bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r,
                              radius2=(r if r2 is None else r2), depth=L)
        q = d.normalized().to_track_quat('Z', 'Y')
        M = Matrix.Translation((a + b) * 0.5) @ q.to_matrix().to_4x4()
        bmesh.ops.transform(bm, matrix=M, verts=bm.verts)
        return obj_from_bm(bm, name, mname)

    def dome(name, r, loc, mname, sub=2, squash=1.0):
        bm = bmesh.new()
        bmesh.ops.create_icosphere(bm, subdivisions=sub, radius=r)
        M = Matrix.Translation(Vector(loc)) @ Matrix.Diagonal((1.0, squash, 1.0, 1.0))
        bmesh.ops.transform(bm, matrix=M, verts=bm.verts)
        return obj_from_bm(bm, name, mname)

    def obox(name, size, loc, nrm, mname, tangent=(0, 0, 1)):
        """A box whose local Y points along nrm (out of the hull) and whose
        local Z runs along tangent (fore-aft by default)."""
        n = Vector(nrm).normalized()
        t = Vector(tangent)
        t = (t - n * t.dot(n))
        if t.length < 1e-4:
            t = Vector((1, 0, 0)) if abs(n.x) < 0.9 else Vector((0, 0, 1))
            t = (t - n * t.dot(n))
        t.normalize()
        bnorm = t.cross(n).normalized()
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1.0)
        R = Matrix((bnorm, n, t)).transposed().to_4x4()
        M = Matrix.Translation(Vector(loc)) @ R @ Matrix.Diagonal((*size, 1.0))
        bmesh.ops.transform(bm, matrix=M, verts=bm.verts)
        return obj_from_bm(bm, name, mname)

    def rail(name, p0, p1, up, r=0.045, stand=0.22, mname='trim'):
        """An EVA handrail: a bar between p0 and p1 held off the skin by two
        posts along `up`."""
        u = Vector(up).normalized() * stand
        cyl(name, Vector(p0) + u, Vector(p1) + u, r, mname, 8)
        cyl(name + '_p0', p0, Vector(p0) + u, r * 0.85, mname, 8)
        cyl(name + '_p1', p1, Vector(p1) + u, r * 0.85, mname, 8)

    def rcs_quad(tag, loc, nrm, along=(0, 0, 1)):
        """A reaction-control block: a housing standing off the skin with four
        nozzles firing along and across the hull, and a scorch ring at each
        mouth. Real quads sit exactly like this at a vehicle's corners, and
        they are the first thing that says 'this thing manoeuvres'."""
        n = Vector(nrm).normalized()
        al = Vector(along)
        al = (al - n * al.dot(n)).normalized()
        ac = al.cross(n).normalized()
        base = Vector(loc) + n * 0.55
        obox(tag + '_h', (1.8, 1.25, 2.2), base + n * 0.15, n, 'machinery', al)
        obox(tag + '_b', (1.4, 0.45, 1.7), Vector(loc) + n * 0.15, n, 'structure', al)
        k = 0
        for d in (al, -al, ac, -ac):
            m0 = base + d * 1.0 + n * 0.20
            m1 = base + d * 1.62 + n * 0.20
            cyl('%s_n%d' % (tag, k), m0, m1, 0.20, 'metal', 12, r2=0.42)
            cyl('%s_s%d' % (tag, k), m1 - d * 0.02, m1 + d * 0.05, 0.50, 'structure', 12)
            k += 1
        # one nozzle firing outward, for the translation axis
        cyl(tag + '_n4', base + n * 0.45, base + n * 0.95, 0.16, 'metal', 12, r2=0.32)

    # RCS quads: on the bow chamfers and the stern chamfers, eight in all
    for (z, tag) in ((-43.0, 'bow'), (14.0, 'aft')):
        w, h, cx, cy, dy = sec(z)
        for sx in (1, -1):
            for sy in (1, -1):
                x = sx * (w * 0.5 - cx * 0.5)
                y = dy + sy * (h * 0.5 - cy * 0.5)
                nrm = (sx * cy, sy * cx, 0.0)
                rcs_quad('rcs_%s%+d%+d' % (tag, sx, sy), (x, y, z), nrm)

    # antenna masts on the dorsal spine, clear of the sail (z 3..19.6) and the
    # dish gimbal at (-4.2, 7.2, -14)
    for (x, z, kind) in ((3.4, -9.0, 'dish'), (-3.4, -22.5, 'whip'), (3.6, -30.0, 'whip'), (0.0, -35.0, 'dish')):
        y0 = top_y(z)
        hgt = 4.6 if kind == 'dish' else 3.2
        cyl('mast_%d' % int(z), (x, y0 - 0.2, z), (x, y0 + hgt, z), 0.11, 'metal', 10)
        cyl('mastf_%d' % int(z), (x, y0 - 0.2, z), (x, y0 + 0.35, z), 0.34, 'machinery', 12, r2=0.16)
        if kind == 'dish':
            cyl('mastd_%d' % int(z), (x, y0 + hgt, z), (x, y0 + hgt + 0.32, z), 0.18, 'trim', 16, r2=0.75)
            cyl('mastr_%d' % int(z), (x, y0 + hgt + 0.32, z), (x, y0 + hgt + 0.90, z), 0.05, 'metal', 8)
        else:
            for k in range(5):
                a = math.radians(-28 + 14 * k)
                tip = (x + math.sin(a) * 2.2, y0 + hgt + 2.4, z + math.cos(a) * 0.9 - 0.4)
                cyl('whip_%d_%d' % (int(z), k), (x, y0 + hgt, z), tip, 0.028, 'trim', 6)
    # short whips on the bow deck
    for (x, z) in ((-1.6, -47.5), (1.9, -46.0)):
        y0 = top_y(z)
        cyl('bwhip_%d' % int(x * 10), (x, y0 - 0.1, z), (x + 0.3, y0 + 2.6, z - 0.4), 0.035, 'trim', 6)
        cyl('bwhipf_%d' % int(x * 10), (x, y0 - 0.1, z), (x, y0 + 0.25, z), 0.16, 'machinery', 10, r2=0.09)

    # sensor domes: a pair on the forebody deck, a pair on the flanks, one big
    # ventral one under the pressure hull
    for (x, z, r) in ((-3.0, -36.5, 0.62), (3.2, -33.0, 0.55)):
        dome('dome_%d' % int(z), r, (x, top_y(z) - r * 0.35, z), 'structure')
        cyl('domer_%d' % int(z), (x, top_y(z) - 0.05, z), (x, top_y(z) + 0.10, z), r * 1.08, 'metal', 20)
    for sx in (1, -1):
        z = -30.5
        x = sx * flank_x(z)
        dome('fdome%+d' % sx, 0.48, (x - sx * 0.15, 0.9, z), 'structure')
    dome('vdome', 1.15, (0.6, bot_y(-12.0) + 0.35, -12.0), 'structure', sub=3, squash=0.7)
    cyl('vdomer', (0.6, bot_y(-12.0) + 0.02, -12.0), (0.6, bot_y(-12.0) - 0.12, -12.0), 1.28, 'metal', 24)

    # the docking collar in the starboard airlock pocket (recessed 1.4 at z -9..-6)
    zc, yc = -8.5, 1.75
    xf = flank_x(zc)
    cyl('dock_ring', (xf - 1.25, yc, zc), (xf - 0.30, yc, zc), 1.42, 'metal', 28)
    cyl('dock_hatch', (xf - 0.62, yc, zc), (xf - 0.22, yc, zc), 1.12, 'structure', 24)
    cyl('dock_win', (xf - 0.24, yc + 0.25, zc), (xf - 0.14, yc + 0.25, zc), 0.26, 'lit', 16)
    for k in range(8):
        a = 2 * math.pi * k / 8 + 0.2
        py, pz = yc + math.cos(a) * 1.25, zc + math.sin(a) * 1.25
        obox('dock_dog%d' % k, (0.22, 0.28, 0.18), (xf - 0.30, py, pz), (1, 0, 0), 'metal', (0, math.cos(a), math.sin(a)))
    # EVA handrails around the collar and along the pressure hull
    for (y, z0, z1) in ((yc + 1.95, zc - 1.1, zc + 1.1), (yc - 1.95, zc - 1.1, zc + 1.1)):
        rail('dock_rail_%d' % int(y * 10), (xf + 0.02, y, z0), (xf + 0.02, y, z1), (1, 0, 0))
    for i in range(9):
        z = -19.5 + i * 3.1
        sx = 1 if i % 2 == 0 else -1
        x = sx * (flank_x(z) + 0.02)
        rail('rail_%d' % i, (x, 3.55, z - 0.6), (x, 3.55, z + 0.6), (sx, 0, 0))
    for i in range(4):
        z = -38.0 + i * 3.4
        x = -(flank_x(z) + 0.02)
        rail('frail_%d' % i, (x, 2.0, z - 0.55), (x, 2.0, z + 0.55), (-1, 0, 0))

    # radiator fin arrays on the boom tops, standing in the shade of the hull
    for sx in (1, -1):
        for k in range(6):
            z = 7.0 + k * 1.55
            t = min(1.0, max(0.0, (z - 4.0) / 15.0))
            bx = sx * (5.0 + 6.0 * t)
            dy = -1.2 - 2.2 * t
            hh = 3.0 - 0.8 * t
            obox('rad%+d_%d' % (sx, k), (0.07, 1.65, 1.15), (bx, dy + hh * 0.5 + 0.95, z), (0, 1, 0), 'metal')
        # the manifold the fins hang off
        cyl('radman%+d' % sx, (sx * 5.4, -1.35 + 1.5 + 0.12, 6.4), (sx * 9.6, -3.05 + 1.1 + 0.12, 15.0), 0.16, 'metal', 10)

    # conduit along the chine tops and the dorsal trench edges, with clamps
    def conduit(tag, a, b, r, every=3.6, mname='metal'):
        a, b = Vector(a), Vector(b)
        cyl(tag, a, b, r, mname, 10)
        L = (b - a).length
        n = max(2, int(L / every))
        for k in range(n + 1):
            p = a + (b - a) * (k / n)
            nrm = (math.copysign(1.0, p.x) if abs(p.x) > 3.0 else 0.0, 1.0 if abs(p.x) <= 3.0 else 0.35, 0.0)
            obox(tag + '_c%d' % k, (r * 2.8, r * 2.2, 0.32), p, nrm, 'machinery')
    for sx in (1, -1):
        conduit('chpipe%+d_a' % sx, (sx * 4.55, -3.62, -30.0), (sx * 4.55, -3.62, 14.0), 0.15)
        conduit('chpipe%+d_b' % sx, (sx * 4.20, -3.72, -28.0), (sx * 4.20, -3.72, 12.0), 0.10, every=4.4)
        conduit('dpipe%+d' % sx, (sx * 2.95, 5.28, -19.0), (sx * 2.95, 5.28, 2.0), 0.12, every=3.0)
        # fuel lines from the hull flank out to the nacelle collar, two bends
        x0 = sx * flank_x(6.0)
        for (dy0, r) in ((-1.6, 0.15), (-2.2, 0.11)):
            cyl('fuel%+d_%d_a' % (sx, int(-dy0 * 10)), (x0, dy0, 6.0), (sx * 8.2, dy0 - 0.4, 12.0), r, 'metal', 10)
            cyl('fuel%+d_%d_b' % (sx, int(-dy0 * 10)), (sx * 8.2, dy0 - 0.4, 12.0), (sx * 9.4, dy0 - 0.6, 19.0), r, 'metal', 10)
            cyl('fuelf%+d_%d' % (sx, int(-dy0 * 10)), (x0 - sx * 0.1, dy0, 6.0), (x0 + sx * 0.35, dy0, 6.0), r * 1.9, 'machinery', 12)

    # hatches: a raised frame with hinge blocks and a handle on each flank
    for (sx, y, z) in ((1, 1.2, -16.0), (-1, 0.8, -3.0), (1, -1.5, 3.0), (-1, 2.2, -12.0), (-1, 1.0, 5.5)):
        x = sx * (flank_x(z) + 0.03)
        w, hh = 1.5, 2.1
        # top and bottom rails run fore-aft; the two uprights run vertically
        obox('hf%+d_%d_t' % (sx, int(z)), (0.08, 0.10, w + 0.16), (x, y + hh * 0.5, z), (sx, 0, 0), 'structure', (0, 0, 1))
        obox('hf%+d_%d_b' % (sx, int(z)), (0.08, 0.10, w + 0.16), (x, y - hh * 0.5, z), (sx, 0, 0), 'structure', (0, 0, 1))
        obox('hf%+d_%d_l' % (sx, int(z)), (0.08, 0.10, hh), (x, y, z - w * 0.5), (sx, 0, 0), 'structure', (0, 1, 0))
        obox('hf%+d_%d_r' % (sx, int(z)), (0.08, 0.10, hh), (x, y, z + w * 0.5), (sx, 0, 0), 'structure', (0, 1, 0))
        for dy in (-0.7, 0.7):
            obox('hh%+d_%d_%d' % (sx, int(z), int(dy * 10)), (0.18, 0.16, 0.30), (x + sx * 0.05, y + dy, z - w * 0.5 - 0.02), (sx, 0, 0), 'metal')
        obox('hl%+d_%d' % (sx, int(z)), (0.10, 0.14, 0.42), (x + sx * 0.07, y, z + w * 0.5 - 0.22), (sx, 0, 0), 'metal', (0, 1, 0))

    # landing and docking lights: housings with a lens
    for (x, z) in ((-2.0, -46.0), (2.0, -46.0), (-3.3, -20.0), (3.3, -20.0)):
        y = bot_y(z)
        obox('lamp_%d_%d' % (int(x * 10), int(z)), (0.55, 0.40, 0.65), (x, y - 0.15, z), (0, -1, 0), 'machinery')
        obox('lens_%d_%d' % (int(x * 10), int(z)), (0.38, 0.06, 0.46), (x, y - 0.37, z), (0, -1, 0), 'lit')
    for sx in (1, -1):
        z = -44.5
        x = sx * (flank_x(z) - 0.1)
        obox('flamp%+d' % sx, (0.30, 0.45, 0.60), (x, 0.4, z), (sx, 0, 0), 'machinery')
        obox('flens%+d' % sx, (0.06, 0.30, 0.42), (x + sx * 0.2, 0.4, z), (sx, 0, 0), 'lit')

    # thrust structure: diagonal struts tying each nacelle back to its boom
    for sx in (1, -1):
        for k, z in enumerate((7.5, 11.0, 14.5, 18.0)):
            t = min(1.0, max(0.0, (z - 4.0) / 15.0))
            bx = sx * (5.0 + 6.0 * t)
            by = -1.2 - 2.2 * t - (1.6 - 0.5 * t) * 0.5
            cyl('strut%+d_%d' % (sx, k), (bx, by, z), (sx * 11.0, -0.6, z + 1.6), 0.17, 'metal', 10)
            cyl('strutb%+d_%d' % (sx, k), (bx, by, z), (sx * 11.0 + sx * 1.2, -1.2, z - 1.4), 0.13, 'metal', 8)

    # cooling ribs on the bells, and turbopump housings on the nacelles
    for sx in (1, -1):
        for k in range(5):
            z = 24.7 + k * 0.78
            wz = 3.4 + (z - 23.6) / (28.6 - 23.6) * (6.3 - 3.4)
            rib = loft('rib%+d_%d' % (sx, k), [(z - 0.06, wz + 0.42, wz + 0.42, 0, 0, 0.0), (z + 0.06, wz + 0.42, wz + 0.42, 0, 0, 0.0)],
                       'metal', ring=ell_ring)
            for v in rib.data.vertices:
                v.co.x += sx * 11.0
                v.co.y += -3.4
        for (z, r) in ((8.5, 0.55), (11.5, 0.42)):
            cyl('pump%+d_%d' % (sx, int(z)), (sx * 8.4, -3.4 + 0.8, z), (sx * 8.4, -3.4 + 0.8, z + 1.8), r, 'machinery', 14)

    # ---- the large hardware. Everything above is real but small; a thumbnail
    # keeps only what breaks the silhouette. Radiator wings hinged off the
    # dorsal shoulders, a strapped tank cluster on each chine, a lattice mast
    # with the main dish, equipment pallets forward, a flank conduit bundle at
    # eye level and dark hatch leaves in their frames.
    for sx in (1, -1):
        # radiator wings: two panels each side, hinged at the shoulder, canted
        # out and up so they stand clear of the plating and catch the key
        for k, (z0, z1) in enumerate(((-17.5, -11.0), (-9.5, -3.0))):
            zc = (z0 + z1) * 0.5
            L = z1 - z0
            hx, hy = sx * 4.9, 4.6
            ang = math.radians(38)
            nx, ny = sx * math.sin(ang), math.cos(ang)        # panel normal
            ux, uy = sx * math.cos(ang), -math.sin(ang)       # along the panel, outward
            cx, cy = hx + ux * 1.35, hy + uy * 1.35
            obox('radw%+d_%d' % (sx, k), (0.10, 2.5, L), (cx, cy, zc), (nx, ny, 0), 'paint_fine', (0, 0, 1))
            obox('radwf%+d_%d' % (sx, k), (0.16, 0.22, L + 0.2), (hx + ux * 2.6, hy + uy * 2.6, zc), (nx, ny, 0), 'structure', (0, 0, 1))
            obox('radwf2%+d_%d' % (sx, k), (0.16, 0.22, L + 0.2), (hx + ux * 0.15, hy + uy * 0.15, zc), (nx, ny, 0), 'structure', (0, 0, 1))
            for j in range(3):
                zz = z0 + 0.5 + (L - 1.0) * j / 2
                obox('radwr%+d_%d_%d' % (sx, k, j), (0.14, 2.4, 0.16), (cx, cy, zz), (nx, ny, 0), 'structure', (0, 0, 1))
                cyl('radwh%+d_%d_%d' % (sx, k, j), (hx - sx * 0.3, hy - 0.4, zz), (hx + ux * 0.2, hy + uy * 0.2, zz), 0.14, 'metal', 10)
        # tank cluster on the chine: three cylinders with end domes and straps
        # on the forebody, where the flank is 4.2 out and nothing is stencilled:
        # the first pass put them over the registration and the wordmark
        # printed straight across them (decals are keyed to ship position)
        for k, (ty, tz, tr, tl) in enumerate(((-1.85, -30.0, 0.95, 6.2), (-0.05, -31.0, 0.80, 5.0), (-4.55, -29.0, 0.78, 5.4))):
            tx = sx * (flank_x(tz) + tr + 0.12)
            cyl('tank%+d_%d' % (sx, k), (tx, ty, tz - tl * 0.5), (tx, ty, tz + tl * 0.5), tr, 'paint_big', 20)
            dome('tankd%+d_%d_a' % (sx, k), tr, (tx, ty, tz - tl * 0.5), 'paint_big', squash=1.0)
            dome('tankd%+d_%d_b' % (sx, k), tr, (tx, ty, tz + tl * 0.5), 'paint_big', squash=1.0)
            for j in range(3):
                zz = tz - tl * 0.35 + tl * 0.35 * j
                cyl('tanks%+d_%d_%d' % (sx, k, j), (tx, ty, zz - 0.09), (tx, ty, zz + 0.09), tr + 0.07, 'accent' if j == 1 else 'metal', 20)
            cyl('tankp%+d_%d' % (sx, k), (tx, ty, tz + tl * 0.5 + tr * 0.6), (tx - sx * 1.2, ty + 0.3, tz + tl * 0.5 + tr * 0.6), 0.09, 'metal', 8)
        # equipment pallets forward on the chine
        # clear of the wordmark, which runs along this flank from z -13 to -3
        for k, z in enumerate((-17.5, 3.6)):
            obox('pallet%+d_%d' % (sx, k), (1.5, 1.0, 2.4), (sx * 5.0, -3.80 + 0.50, z), (0, 1, 0), 'structure', (0, 0, 1))
            obox('palletr%+d_%d' % (sx, k), (1.7, 0.12, 2.6), (sx * 5.0, -3.80 + 0.06, z), (0, 1, 0), 'metal', (0, 0, 1))
            for j in range(3):
                obox('palletb%+d_%d_%d' % (sx, k, j), (0.4, 0.36, 0.6), (sx * (5.0 + 0.35 * (j - 1)), -3.80 + 1.18, z + 0.6 * (j - 1)), (0, 1, 0), 'machinery', (0, 0, 1))
        # flank conduit bundle at eye level, three runs and clamps
        x0 = sx * (flank_x(-6.0) + 0.16)
        for k, (dy, r) in enumerate(((0.35, 0.13), (0.0, 0.16), (-0.36, 0.11))):
            cyl('fb%+d_%d' % (sx, k), (x0, dy, -21.0), (x0, dy, 8.5), r, 'metal', 10)
        for k in range(9):
            z = -20.0 + k * 3.5
            obox('fbc%+d_%d' % (sx, k), (0.30, 1.0, 0.34), (x0 - sx * 0.05, 0.0, z), (sx, 0, 0), 'machinery', (0, 1, 0))
        # hatch leaves: a dark door set inside each frame on this side
        for (hsx, y, z) in ((1, 1.2, -16.0), (-1, 0.8, -3.0), (1, -1.5, 3.0), (-1, 2.2, -12.0), (-1, 1.0, 5.5)):
            if hsx != sx:
                continue
            x = sx * (flank_x(z) - 0.02)
            obox('hleaf%+d_%d' % (sx, int(z)), (1.36, 0.06, 1.96), (x, y, z), (sx, 0, 0), 'structure', (0, 1, 0))
    # a manipulator arm, folded along the port forebody deck: shoulder, two
    # booms, an elbow and a wrist with an end effector. The single most
    # recognisable piece of hardware on any real vehicle, and a long
    # silhouette-breaker where the deck was otherwise clean plate.
    ax = -2.3
    ay = top_y(-40.0) + 0.55
    cyl('arm_base', (ax, top_y(-44.0) - 0.1, -44.0), (ax, top_y(-44.0) + 0.55, -44.0), 0.62, 'machinery', 14)
    dome('arm_sh', 0.50, (ax, ay, -44.0), 'metal')
    cyl('arm_b1', (ax, ay, -44.0), (ax + 0.35, ay + 0.15, -37.0), 0.26, 'paint_fine', 12)
    dome('arm_el', 0.42, (ax + 0.35, ay + 0.15, -37.0), 'metal')
    cyl('arm_b2', (ax + 0.35, ay + 0.15, -37.0), (ax - 0.25, ay + 0.55, -30.5), 0.24, 'paint_fine', 12)
    dome('arm_wr', 0.36, (ax - 0.25, ay + 0.55, -30.5), 'metal')
    cyl('arm_ee', (ax - 0.25, ay + 0.55, -30.5), (ax - 0.55, ay + 0.35, -29.0), 0.30, 'machinery', 12, r2=0.18)
    for k in range(3):
        a = 2 * math.pi * k / 3
        cyl('arm_f%d' % k, (ax - 0.55 + math.cos(a) * 0.18, ay + 0.35 + math.sin(a) * 0.18, -29.0),
            (ax - 0.62 + math.cos(a) * 0.3, ay + 0.3 + math.sin(a) * 0.3, -28.3), 0.05, 'metal', 6)
    # arm cradles the folded booms rest in
    for z in (-41.0, -33.5):
        obox('arm_cr%d' % int(z), (0.9, 0.5, 0.35), (ax + 0.1, top_y(z) + 0.1, z), (0, 1, 0), 'structure')
    # lattice mast with the main dish on the forebody deck
    mz, mh = -26.5, 7.5
    my0 = top_y(mz)
    for (dx, dz) in ((-0.7, -0.7), (0.7, -0.7), (-0.7, 0.7), (0.7, 0.7)):
        cyl('lat_%d_%d' % (int(dx * 10), int(dz * 10)), (dx, my0 - 0.2, mz + dz), (dx * 0.55, my0 + mh, mz + dz * 0.55), 0.07, 'metal', 8)
    for k in range(5):
        y = my0 + 1.2 + k * 1.4
        f = 1.0 - 0.45 * (y - my0) / mh
        for (a, b) in (((-0.7, -0.7), (0.7, -0.7)), ((0.7, -0.7), (0.7, 0.7)), ((0.7, 0.7), (-0.7, 0.7)), ((-0.7, 0.7), (-0.7, -0.7))):
            cyl('latb_%d_%d' % (k, int(a[0] * 10 + a[1] * 100)), (a[0] * f, y, mz + a[1] * f), (b[0] * f, y + 1.2, mz + b[1] * f), 0.04, 'metal', 6)
    cyl('lat_top', (0, my0 + mh, mz), (0, my0 + mh + 0.5, mz), 0.55, 'machinery', 12)
    cyl('lat_dish', (0, my0 + mh + 0.5, mz), (0, my0 + mh + 1.0, mz), 0.25, 'trim', 24, r2=2.1)
    cyl('lat_feed', (0, my0 + mh + 1.0, mz), (0, my0 + mh + 2.3, mz), 0.06, 'metal', 8)
    cyl('lat_feedh', (0, my0 + mh + 2.3, mz), (0, my0 + mh + 2.55, mz), 0.22, 'machinery', 10)
    # chin sensor cluster under the brow
    for (x, z, sz) in ((-1.1, -50.5, (0.7, 0.5, 0.9)), (0.3, -51.2, (0.5, 0.45, 0.7)), (1.4, -50.0, (0.6, 0.5, 0.8))):
        obox('chin_%d' % int(x * 10), sz, (x, bot_y(z) - 0.1, z), (0, -1, 0), 'machinery')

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
