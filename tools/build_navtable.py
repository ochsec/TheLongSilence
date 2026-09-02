#!/usr/bin/env python3
"""
Build the habitat's nav table (the holo-map projector) in headless Blender and
export it as public/models/navtable.glb.

    python3 tools/build_navtable.py

The table was the last all-primitive fitting in the cabin: a cylinder, a ring,
a torus and a circle, with no chamfer anywhere and no baked occlusion — the
centrepiece of the compartment and the one object in it that still read as
placeholder. This carves it the way the cockpit kit was carved: a lofted
pedestal with a waisted profile, a machined rim with a groove for the light
ring, twelve projector-lens bosses recessed into the rim's inner wall, a
cable spine up the back of the pedestal, and a floor flange with bolt heads.
Every edge gets a bevel; occlusion is baked to a colour attribute.

Units are metres, the game's cabin frame: Y up, the top surface at 0.72, the
rim outer radius 0.80, the well radius 0.70 — the numbers Interior.js places
the hologram against, so nothing above the table has to move.
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(ROOT, 'public', 'models', 'navtable.glb')
BLENDER = os.environ.get('BLENDER', '/Applications/Blender.app/Contents/MacOS/Blender')


def drive():
    cmd = [BLENDER, '--background', '--factory-startup', '--python', __file__, '--', 'BUILD']
    r = subprocess.run(cmd, capture_output=True, text=True)
    err = [l for l in (r.stderr or '').splitlines() if 'Warning' not in l and 'Deprecat' not in l]
    if err:
        print('\n'.join(err[-20:]))
    if not os.path.exists(OUT):
        print((r.stdout or '')[-2000:])
        raise SystemExit('blender failed')
    print('%s  %d KB' % (OUT, os.path.getsize(OUT) // 1024))


def blender_main():
    import bpy
    import bmesh
    import math
    from mathutils import Vector

    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    made = []

    def finish(ob, bevel=0.004, segs=3, mat='dark'):
        ob['slot'] = mat
        bpy.context.view_layer.objects.active = ob
        for o in scene.objects:
            o.select_set(o is ob)
        if bevel > 0:
            bv = ob.modifiers.new('bevel', 'BEVEL')
            bv.width = bevel
            bv.segments = segs
            bv.limit_method = 'ANGLE'
            bv.angle_limit = math.radians(40)
            bpy.ops.object.modifier_apply(modifier='bevel')
        for p in ob.data.polygons:
            p.use_smooth = True
        bpy.ops.object.shade_smooth_by_angle(angle=math.radians(35))
        made.append(ob)
        return ob

    def mesh_from_bm(name, bm):
        me = bpy.data.meshes.new(name)
        bm.to_mesh(me)
        bm.free()
        ob = bpy.data.objects.new(name, me)
        scene.collection.objects.link(ob)
        return ob

    def lathe(name, profile, segs=64, cap=True):
        """profile: list of (radius, y). Revolve about Y (Blender Z here; the
        exporter's y-up swap puts it back)."""
        bm = bmesh.new()
        rings = []
        for (r, y) in profile:
            ring = []
            for i in range(segs):
                a = i / segs * math.tau
                ring.append(bm.verts.new((math.cos(a) * r, math.sin(a) * r, y)))
            rings.append(ring)
        for A, B in zip(rings, rings[1:]):
            for i in range(segs):
                j = (i + 1) % segs
                if A[i].co.xy.length < 1e-6 and A[j].co.xy.length < 1e-6:
                    continue
                bm.faces.new((A[i], A[j], B[j], B[i]))
        if cap:
            for ring, rev in ((rings[0], True), (rings[-1], False)):
                if ring[0].co.xy.length > 1e-6:
                    bm.faces.new(list(reversed(ring)) if rev else ring)
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        return mesh_from_bm(name, bm)

    # ---- pedestal: waisted, with a flange at the deck and a shoulder under the top
    ped = lathe('nav_pedestal', [
        (0.44, 0.000), (0.44, 0.030), (0.36, 0.045), (0.30, 0.070),
        (0.26, 0.160), (0.245, 0.300), (0.25, 0.420), (0.30, 0.520),
        (0.42, 0.590), (0.62, 0.620), (0.70, 0.640), (0.70, 0.660), (0.0, 0.660)])
    finish(ped, bevel=0.006, mat='dark')

    # ---- rim: the table top as a machined annulus with a groove for the light ring
    rim = lathe('nav_rim', [
        (0.700, 0.640), (0.700, 0.700), (0.712, 0.712), (0.760, 0.712),
        (0.770, 0.702), (0.790, 0.702), (0.800, 0.712), (0.820, 0.712),
        (0.830, 0.700), (0.830, 0.660), (0.815, 0.640), (0.700, 0.640)], cap=False)
    finish(rim, bevel=0.003, mat='panel')

    # ---- the light ring in its groove
    ring = lathe('nav_lightring', [
        (0.771, 0.703), (0.771, 0.716), (0.789, 0.716), (0.789, 0.703), (0.771, 0.703)], cap=False)
    finish(ring, bevel=0.0, mat='emit')

    # ---- well wall: inward-facing, stepped
    well = lathe('nav_well', [
        (0.700, 0.700), (0.690, 0.690), (0.690, 0.664), (0.660, 0.658), (0.660, 0.650)], cap=False)
    finish(well, bevel=0.002, mat='dark')

    # ---- projector lens bosses, twelve, recessed into the well wall
    for i in range(12):
        a = i / 12 * math.tau
        bpy.ops.mesh.primitive_cylinder_add(vertices=24, radius=0.022, depth=0.030,
                                            location=(math.cos(a) * 0.678, math.sin(a) * 0.678, 0.676),
                                            rotation=(math.radians(90), 0, a + math.pi / 2))
        ob = bpy.context.active_object
        ob.name = 'nav_lens_%02d' % i
        finish(ob, bevel=0.003, segs=2, mat='rail')
        bpy.ops.mesh.primitive_cylinder_add(vertices=24, radius=0.015, depth=0.006,
                                            location=(math.cos(a) * 0.664, math.sin(a) * 0.664, 0.676),
                                            rotation=(math.radians(90), 0, a + math.pi / 2))
        ob = bpy.context.active_object
        ob.name = 'nav_lensglass_%02d' % i
        finish(ob, bevel=0.0, mat='emit')

    # ---- cable spine up the back of the pedestal, three conduits with clamps
    for k, (dx, r) in enumerate(((-0.05, 0.016), (0.0, 0.020), (0.05, 0.016))):
        bpy.ops.mesh.primitive_cylinder_add(vertices=16, radius=r, depth=0.52,
                                            location=(dx, -0.30, 0.31))
        ob = bpy.context.active_object
        ob.name = 'nav_conduit_%d' % k
        finish(ob, bevel=0.0, mat='rubber')
    for y in (0.14, 0.32, 0.48):
        bpy.ops.mesh.primitive_cube_add(size=1, location=(0, -0.295, y))
        ob = bpy.context.active_object
        ob.scale = (0.16, 0.05, 0.03)
        bpy.ops.object.transform_apply(scale=True)
        ob.name = 'nav_clamp_%d' % int(y * 100)
        finish(ob, bevel=0.005, mat='rail')

    # ---- bolt heads on the flange
    for i in range(8):
        a = (i + 0.5) / 8 * math.tau
        bpy.ops.mesh.primitive_cylinder_add(vertices=12, radius=0.016, depth=0.012,
                                            location=(math.cos(a) * 0.40, math.sin(a) * 0.40, 0.036))
        ob = bpy.context.active_object
        ob.name = 'nav_bolt_%d' % i
        finish(ob, bevel=0.003, segs=2, mat='rail')

    # ---- occlusion, baked to a colour attribute on everything
    for ob in made:
        ob.data.color_attributes.new(name='ao', type='BYTE_COLOR', domain='CORNER')
        ob.data.color_attributes.active_color = ob.data.color_attributes['ao']
        m = bpy.data.materials.new('m_' + ob['slot'])
        ob.data.materials.append(m)
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.cycles.samples = 48
    scene.render.bake.target = 'VERTEX_COLORS'
    world = bpy.data.worlds.new('w'); scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get('Background')
    if bg:
        bg.inputs[0].default_value = (1, 1, 1, 1)
    # a floor plane so the flange and pedestal foot occlude against the deck
    bpy.ops.mesh.primitive_plane_add(size=4, location=(0, 0, 0))
    floor = bpy.context.active_object
    for ob in made:
        ob.select_set(True)
    floor.select_set(False)
    bpy.context.view_layer.objects.active = made[0]
    bpy.ops.object.bake(type='AO')
    bpy.data.objects.remove(floor)

    for ob in made:
        ob.select_set(True)
    bpy.ops.export_scene.gltf(filepath=OUT, export_format='GLB', use_selection=True,
                              export_apply=True, export_normals=True, export_vertex_color='ACTIVE',
                              export_materials='EXPORT', export_yup=True, export_extras=True)
    print('exported', len(made), 'parts', sum(len(o.data.polygons) for o in made), 'polys')


if __name__ == '__main__':
    if 'BUILD' in sys.argv:
        blender_main()
    else:
        drive()
