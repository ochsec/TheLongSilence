"""
Headless-Blender helpers for the cabin's carved props (tools/build_navtable.py,
tools/build_cabin_props.py). Imported *inside* Blender, so `bpy` and `bmesh`
are available; the driver half of each build script never imports this.

Everything is authored in the game's cabin frame - X to starboard, Y up,
Z aft, metres - and converted to Blender's Z-up frame on the way into a
mesh, so the numbers here are the numbers in src/ship/Interior.js. The glTF
exporter is run with export_yup=True, which swaps them back.

A `Part` is one exported object: one bmesh, one material slot (`slot` in the
node's extras, which interiorAssets.js reads), one baked occlusion channel.
Slots are the cabin's material families: dark, panel, hull, rail, rubber,
accent, seat, emit, emitwarm, paper, stencil.
"""
import bpy
import bmesh
import math
from mathutils import Vector, Matrix


def G(x, y, z):
    """game (x, y up, z aft) -> blender (x, y, z up)"""
    return Vector((x, -z, y))


def _basis(axis, ref=None):
    """Orthonormal (u, v, w) with w along `axis`, all in game coords."""
    w = Vector(axis).normalized()
    if ref is None:
        ref = Vector((0, 1, 0)) if abs(w.y) < 0.9 else Vector((1, 0, 0))
    u = Vector(ref).cross(w)
    if u.length < 1e-6:
        u = Vector((1, 0, 0)).cross(w)
    u.normalize()
    v = w.cross(u).normalized()
    return u, v, w


class Part:
    def __init__(self, name, slot, bevel=0.003, segs=2, smooth=35.0):
        self.name = name
        self.slot = slot
        self.bevel = bevel
        self.segs = segs
        self.smooth = smooth
        self.bm = bmesh.new()

    # ---- primitives -------------------------------------------------------
    def _v(self, p):
        return self.bm.verts.new(G(*p))

    def box(self, x0, y0, z0, x1, y1, z1, r=0.0, rsegs=2, axis=None):
        """Axis-aligned box in game coords; r > 0 rounds every edge (or only
        the four edges parallel to `axis` when given: 'x', 'y' or 'z')."""
        if x0 > x1: x0, x1 = x1, x0
        if y0 > y1: y0, y1 = y1, y0
        if z0 > z1: z0, z1 = z1, z0
        # built in a scratch bmesh so a bevel (which rebuilds every face it
        # touches) can be merged in as a known set of faces
        tb = bmesh.new()
        vs = [tb.verts.new(G(*p)) for p in
              [(x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1),
               (x0, y1, z0), (x1, y1, z0), (x1, y1, z1), (x0, y1, z1)]]
        F = [(0, 1, 2, 3), (7, 6, 5, 4), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)]
        faces = [tb.faces.new([vs[i] for i in f]) for f in F]
        bmesh.ops.recalc_face_normals(tb, faces=faces)
        if r > 0:
            edges = list(tb.edges)
            if axis:
                ai = 'xyz'.index(axis)
                def along(e):
                    a, b = e.verts[0].co, e.verts[1].co
                    d = Vector(self._back(b)) - Vector(self._back(a))
                    d = [abs(d.x), abs(d.y), abs(d.z)]
                    return d[ai] > 0.99 * max(d)
                edges = [e for e in edges if along(e)]
            r = min(r, (x1 - x0) * 0.49, (y1 - y0) * 0.49, (z1 - z0) * 0.49)
            bmesh.ops.bevel(tb, geom=edges, offset=r, segments=rsegs,
                            profile=0.5, affect='EDGES', clamp_overlap=True)
        return self._merge(tb)

    def _merge(self, tb):
        """Copy a scratch bmesh into this part; returns the new faces."""
        bm = self.bm
        vmap = {v: bm.verts.new(v.co) for v in tb.verts}
        faces = []
        for f in tb.faces:
            try:
                faces.append(bm.faces.new([vmap[v] for v in f.verts]))
            except ValueError:
                pass
        tb.free()
        bmesh.ops.recalc_face_normals(bm, faces=faces)
        return faces

    @staticmethod
    def _back(p):
        """blender -> game"""
        return (p.x, p.z, -p.y)

    def lathe(self, profile, origin, axis, seg=32, ref=None, cap0=True, cap1=True, close=False):
        """Revolve profile [(radius, t)] about `axis` through `origin`, t along
        the axis. Zero-radius points become poles. `close` joins last to first."""
        bm = self.bm
        u, v, w = _basis(axis, ref)
        o = Vector(origin)
        rings = []
        for (r, t) in profile:
            if r < 1e-6:
                p = o + w * t
                rings.append([self._v(p)] * seg)
                continue
            ring = []
            for i in range(seg):
                a = i / seg * math.tau
                p = o + u * (math.cos(a) * r) + v * (math.sin(a) * r) + w * t
                ring.append(self._v(p))
            rings.append(ring)
        pairs = list(zip(rings, rings[1:]))
        if close:
            pairs.append((rings[-1], rings[0]))
        faces = []
        for A, B in pairs:
            for i in range(seg):
                j = (i + 1) % seg
                quad = [A[i], A[j], B[j], B[i]]
                uniq = []
                for q in quad:
                    if q not in uniq:
                        uniq.append(q)
                if len(uniq) < 3:
                    continue
                try:
                    faces.append(bm.faces.new(uniq))
                except ValueError:
                    pass
        if not close:
            if cap0 and profile[0][0] > 1e-6:
                faces.append(bm.faces.new(list(reversed(rings[0]))))
            if cap1 and profile[-1][0] > 1e-6:
                faces.append(bm.faces.new(rings[-1]))
        bmesh.ops.recalc_face_normals(bm, faces=faces)
        return faces

    def cyl(self, p0, p1, r, seg=16, r1=None, cap=True):
        """Cylinder from p0 to p1 (game coords)."""
        d = Vector(p1) - Vector(p0)
        L = d.length
        return self.lathe([(r, 0.0), (r1 if r1 is not None else r, L)], p0, d, seg=seg,
                          cap0=cap, cap1=cap)

    def disc(self, centre, axis, r, r_in=0.0, seg=24, t=0.0):
        """Flat annulus/disc facing +axis."""
        prof = [(r_in, t), (r, t)] if r_in > 0 else [(0.0, t), (r, t)]
        return self.lathe(prof, centre, axis, seg=seg, cap0=False, cap1=False)

    def torus(self, centre, axis, R, r, seg=32, rseg=10, ref=None, arc=None):
        """Torus (or an arc of one when arc=(a0, a1) radians)."""
        bm = self.bm
        u, v, w = _basis(axis, ref)
        o = Vector(centre)
        a0, a1 = arc if arc else (0.0, math.tau)
        n = seg if arc is None else max(3, int(seg * (a1 - a0) / math.tau) + 1)
        rings = []
        for i in range(n if arc is None else n + 1):
            a = a0 + (a1 - a0) * (i / n)
            c = o + u * (math.cos(a) * R) + v * (math.sin(a) * R)
            rad = (u * math.cos(a) + v * math.sin(a))
            ring = []
            for k in range(rseg):
                b = k / rseg * math.tau
                p = c + rad * (math.cos(b) * r) + w * (math.sin(b) * r)
                ring.append(self._v(p))
            rings.append(ring)
        faces = []
        m = len(rings) if arc else len(rings)
        for i in range(m if arc is None else m - 1):
            A, B = rings[i], rings[(i + 1) % m]
            for k in range(rseg):
                j = (k + 1) % rseg
                faces.append(bm.faces.new([A[k], A[j], B[j], B[k]]))
        if arc:
            faces.append(bm.faces.new(list(reversed(rings[0]))))
            faces.append(bm.faces.new(rings[-1]))
        bmesh.ops.recalc_face_normals(bm, faces=faces)
        return faces

    def tube(self, pts, r, seg=12, bend=0.0, bsub=4, cap=True):
        """Sweep a circle along a polyline (game coords). `bend` rounds the
        corners with arcs of that radius."""
        P = [Vector(p) for p in pts]
        if bend > 0 and len(P) > 2:
            Q = [P[0]]
            for i in range(1, len(P) - 1):
                a, b, c = P[i - 1], P[i], P[i + 1]
                d0 = (a - b).normalized()
                d1 = (c - b).normalized()
                t0 = min(bend, (a - b).length * 0.5, (c - b).length * 0.5)
                p0, p1 = b + d0 * t0, b + d1 * t0
                for k in range(bsub + 1):
                    s = k / bsub
                    # quadratic bezier through the corner
                    q = (1 - s) ** 2 * p0 + 2 * (1 - s) * s * b + s * s * p1
                    Q.append(q)
            Q.append(P[-1])
            P = Q
        return self._sweep(P, r, seg, cap)

    def helix(self, centre, axis, R, r, pitch, turns, seg=12, steps=24, lead_in=None, lead_out=None, ref=None):
        """A coiled cord/hose: a helix about `axis` (game coords), optional
        straight leads at each end (points in game coords)."""
        u, v, w = _basis(axis, ref)
        o = Vector(centre)
        pts = []
        if lead_in:
            pts.append(Vector(lead_in))
        n = int(turns * steps)
        for i in range(n + 1):
            a = i / steps * math.tau
            t = i / steps * pitch
            pts.append(o + u * (math.cos(a) * R) + v * (math.sin(a) * R) + w * t)
        if lead_out:
            pts.append(Vector(lead_out))
        return self._sweep(pts, r, seg, True)

    def _sweep(self, P, r, seg, cap):
        bm = self.bm
        n = len(P)
        tangents = []
        for i in range(n):
            if i == 0:
                t = P[1] - P[0]
            elif i == n - 1:
                t = P[-1] - P[-2]
            else:
                t = (P[i + 1] - P[i - 1])
            tangents.append(t.normalized())
        # parallel transport
        t0 = tangents[0]
        ref = Vector((0, 1, 0)) if abs(t0.y) < 0.9 else Vector((1, 0, 0))
        u = ref.cross(t0).normalized()
        rings = []
        for i in range(n):
            t = tangents[i]
            u = (u - t * u.dot(t))
            if u.length < 1e-6:
                u = Vector((1, 0, 0)).cross(t)
            u.normalize()
            v = t.cross(u).normalized()
            ring = []
            for k in range(seg):
                a = k / seg * math.tau
                ring.append(self._v(P[i] + u * (math.cos(a) * r) + v * (math.sin(a) * r)))
            rings.append(ring)
        faces = []
        for i in range(n - 1):
            A, B = rings[i], rings[i + 1]
            for k in range(seg):
                j = (k + 1) % seg
                faces.append(bm.faces.new([A[k], A[j], B[j], B[k]]))
        if cap:
            faces.append(bm.faces.new(list(reversed(rings[0]))))
            faces.append(bm.faces.new(rings[-1]))
        bmesh.ops.recalc_face_normals(bm, faces=faces)
        return faces

    def text(self, body, origin, size, normal=(0, 0, -1), up=(0, 1, 0), extrude=0.0015, align='CENTER'):
        """Stencil lettering as thin extruded geometry standing `extrude` proud
        of the plane at `origin` facing `normal` (game coords)."""
        cu = bpy.data.curves.new('txt', 'FONT')
        cu.body = body
        cu.size = size
        cu.extrude = extrude * 0.5
        cu.align_x = align
        cu.align_y = 'CENTER'
        cu.resolution_u = 4
        ob = bpy.data.objects.new('txt', cu)
        bpy.context.scene.collection.objects.link(ob)
        bpy.context.view_layer.objects.active = ob
        for o in bpy.context.scene.objects:
            o.select_set(o is ob)
        bpy.ops.object.convert(target='MESH')
        me = ob.data
        # local frame of the text: +x right, +y up, +z out of the face
        n = Vector(normal).normalized()
        upv = Vector(up).normalized()
        right = upv.cross(n).normalized()
        upv = n.cross(right).normalized()
        o = Vector(origin)
        vmap = {}
        for vt in me.vertices:
            p = o + right * vt.co.x + upv * vt.co.y + n * (vt.co.z + extrude * 0.5)
            vmap[vt.index] = self._v(p)
        faces = []
        for poly in me.polygons:
            ids = [vmap[i] for i in poly.vertices]
            try:
                faces.append(self.bm.faces.new(ids))
            except ValueError:
                pass
        bpy.data.objects.remove(ob)
        bpy.data.meshes.remove(me)
        # A converted glyph is not a solid recalc_face_normals can reason
        # about (measured: every cap came out facing into the wall). The two
        # cap planes are known, so wind them by hand: the proud one out along
        # the normal, the base one back into the surface.
        nb = G(*n) - G(0, 0, 0)
        ob_ = G(*o)
        self.bm.normal_update()
        for f in faces:
            d = f.normal.dot(nb)
            if abs(d) < 0.9:
                continue
            want = 1.0 if (f.calc_center_median() - ob_).dot(nb) > extrude * 0.5 else -1.0
            if d * want < 0:
                f.normal_flip()
        self.bm.normal_update()
        return faces

    def rot(self, faces, axis, angle, centre=(0, 0, 0)):
        """Rotate the verts of `faces` by `angle` (radians) about `axis` through
        `centre`, both in game coords."""
        verts = list({v for f in faces for v in f.verts})
        ax = G(*axis) - G(0, 0, 0)
        m = Matrix.Rotation(angle, 3, ax.normalized())
        bmesh.ops.rotate(self.bm, cent=G(*centre), matrix=m, verts=verts)
        return faces

    def move(self, faces, d):
        verts = list({v for f in faces for v in f.verts})
        bmesh.ops.translate(self.bm, vec=G(*d) - G(0, 0, 0), verts=verts)
        return faces

    def hexa(self, pts):
        """A six-sided solid through eight game-space corners, ordered as
        box(): bottom ring 0-3 then top ring 4-7 above each."""
        vs = [self._v(p) for p in pts]
        F = [(0, 1, 2, 3), (7, 6, 5, 4), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)]
        faces = [self.bm.faces.new([vs[i] for i in f]) for f in F]
        bmesh.ops.recalc_face_normals(self.bm, faces=faces)
        return faces

    def sheet(self, origin, du, dv, nx=6, ny=6, lift=None, uv=((0, 0), (1, 1)), thick=0.0, up=None):
        """A paper sheet: origin corner, edge vectors du/dv (game coords), an
        nx*ny grid of quads with `lift(s, t)` metres of displacement along the
        face normal, uv-mapped over the rect `uv`. `thick` adds a back face.
        `up` says which way the printed face looks; the winding follows it."""
        o, U, V = Vector(origin), Vector(du), Vector(dv)
        n = U.cross(V).normalized()
        flip = False
        if up is not None and n.dot(Vector(up)) < 0:
            n = -n
            flip = True
        mkface = (lambda vs: self.bm.faces.new(list(reversed(vs)))) if flip else (lambda vs: self.bm.faces.new(vs))
        (u0, v0), (u1, v1) = uv
        uvl = self.bm.loops.layers.uv.verify()
        grid = []
        for j in range(ny + 1):
            row = []
            for i in range(nx + 1):
                s, t = i / nx, j / ny
                h = lift(s, t) if lift else 0.0
                row.append(self._v(o + U * s + V * t + n * h))
            grid.append(row)
        faces = []
        for j in range(ny):
            for i in range(nx):
                f = mkface([grid[j][i], grid[j][i + 1], grid[j + 1][i + 1], grid[j + 1][i]])
                st = ((i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1))
                if flip:
                    st = tuple(reversed(st))
                for loop, (s, t) in zip(f.loops, st):
                    loop[uvl].uv = (u0 + (u1 - u0) * s / nx, v0 + (v1 - v0) * t / ny)
                faces.append(f)
        if thick > 0:
            back = []
            for j in range(ny + 1):
                row = []
                for i in range(nx + 1):
                    s, t = i / nx, j / ny
                    h = (lift(s, t) if lift else 0.0) - thick
                    row.append(self._v(o + U * s + V * t + n * h))
                back.append(row)
            for j in range(ny):
                for i in range(nx):
                    f = mkface([back[j][i], back[j + 1][i], back[j + 1][i + 1], back[j][i + 1]])
                    for loop in f.loops:
                        loop[uvl].uv = (u0, v0)
                    faces.append(f)
            # edges
            def strip(a, b):
                for k in range(len(a) - 1):
                    f = mkface([a[k], a[k + 1], b[k + 1], b[k]])
                    for loop in f.loops:
                        loop[uvl].uv = (u0, v0)
                    faces.append(f)
            strip([grid[0][i] for i in range(nx + 1)][::-1], [back[0][i] for i in range(nx + 1)][::-1])
            strip([grid[ny][i] for i in range(nx + 1)], [back[ny][i] for i in range(nx + 1)])
            strip([grid[j][0] for j in range(ny + 1)], [back[j][0] for j in range(ny + 1)])
            strip([grid[j][nx] for j in range(ny + 1)][::-1], [back[j][nx] for j in range(ny + 1)][::-1])
        # winding is explicit here: a recalc on a sheet this thin is a coin toss
        return faces

    def quad(self, corners, uvs=None):
        """One face through four game-space corners; optional per-corner uv."""
        vs = [self._v(c) for c in corners]
        f = self.bm.faces.new(vs)
        if uvs:
            uv_layer = self.bm.loops.layers.uv.verify()
            for loop, uv in zip(f.loops, uvs):
                loop[uv_layer].uv = uv
        return [f]

    # ---- finish -----------------------------------------------------------
    def build(self, scene):
        bm = self.bm
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
        if self.bevel > 0:
            edges = [e for e in bm.edges if len(e.link_faces) == 2
                     and e.calc_face_angle(0.0) > math.radians(30)]
            if edges:
                bmesh.ops.bevel(bm, geom=edges, offset=self.bevel, segments=self.segs,
                                profile=0.7, affect='EDGES', clamp_overlap=True)
        me = bpy.data.meshes.new(self.name)
        bm.to_mesh(me)
        bm.free()
        for p in me.polygons:
            p.use_smooth = True
        ob = bpy.data.objects.new(self.name, me)
        scene.collection.objects.link(ob)
        ob['slot'] = self.slot
        bpy.context.view_layer.objects.active = ob
        for o in scene.objects:
            o.select_set(o is ob)
        bpy.ops.object.shade_smooth_by_angle(angle=math.radians(self.smooth))
        return ob


class Kit:
    """A set of Parts headed for one GLB, baked and exported together."""

    def __init__(self):
        bpy.ops.wm.read_factory_settings(use_empty=True)
        self.scene = bpy.context.scene
        self.parts = []
        self.objs = []
        self.occluders = []

    def part(self, name, slot, **kw):
        p = Part(name, slot, **kw)
        self.parts.append(p)
        return p

    def occluder(self, name, fn):
        """Context geometry that the bake sees and the export does not."""
        p = Part(name, 'none', bevel=0.0)
        fn(p)
        self.occluders.append(p)
        return p

    def bake(self, samples=48, seed=0):
        scene = self.scene
        for p in self.parts:
            self.objs.append(p.build(scene))
        occ = [p.build(scene) for p in self.occluders]
        for ob in self.objs:
            ob.data.color_attributes.new(name='ao', type='BYTE_COLOR', domain='CORNER')
            ob.data.color_attributes.active_color = ob.data.color_attributes['ao']
            m = bpy.data.materials.new('m_' + ob['slot'])
            ob.data.materials.append(m)
        scene.render.engine = 'CYCLES'
        scene.cycles.device = 'CPU'
        scene.cycles.samples = samples
        scene.cycles.seed = seed
        scene.render.bake.target = 'VERTEX_COLORS'
        scene.world = bpy.data.worlds.new('w')
        scene.world.use_nodes = True
        bg = scene.world.node_tree.nodes.get('Background')
        if bg:
            bg.inputs[0].default_value = (1, 1, 1, 1)
        scene.world.light_settings.distance = 1.6
        for ob in scene.objects:
            ob.select_set(ob in self.objs)
        bpy.context.view_layer.objects.active = self.objs[0]
        bpy.ops.object.bake(type='AO')
        for ob in occ:
            bpy.data.objects.remove(ob)
        # sanity: report the occlusion range so an unbaked part is noticed
        lo, hi = 1.0, 0.0
        for ob in self.objs:
            ca = ob.data.color_attributes['ao']
            n = len(ca.data)
            if n == 0:
                continue
            s = 0.0
            for i in range(0, n, max(1, n // 200)):
                c = ca.data[i].color[0]
                s += c
                lo = min(lo, c); hi = max(hi, c)
        print('ao range %.2f .. %.2f' % (lo, hi))

    def export(self, path):
        for ob in self.scene.objects:
            ob.select_set(ob in self.objs)
        bpy.ops.export_scene.gltf(filepath=path, export_format='GLB', use_selection=True,
                                  export_apply=True, export_normals=True, export_vertex_color='ACTIVE',
                                  export_materials='EXPORT', export_yup=True, export_extras=True)
        print('exported', len(self.objs), 'parts',
              sum(len(o.data.polygons) for o in self.objs), 'polys')
