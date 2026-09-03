#!/usr/bin/env python3
"""
Build the habitat's nav table (the holo-map projector) in headless Blender and
export it as public/models/navtable.glb.

    python3 tools/build_navtable.py

The table is the most looked-at object in the ship: it sits on the centreline
in the middle of the corridor's one long view, and the first carved version
was still a lathe - a waisted pedestal and a machined annulus, which read
as a bar table with a light in it. This is the same footprint designed as a
piece of *equipment*, the way a chart table on a ship is:

  * a rounded-square pedestal with an access door (hinges, a quarter-turn
    latch, a louvre group and a data plate) on the crew side, a drawer with a
    pull on the starboard face, a rubber kick strip, a footrail on four
    struts, and the cable spine up the aft face into a gland at the deck;
  * a machined rim with the light ring in its groove, a rubber bumper round
    the outside, six knurled hold-down knobs, and three projector turrets
    standing on it with their lenses tilted in over the well;
  * a control wedge on the crew side - keypad, two encoders, a jog wheel, a
    rocker bank, a readout window, three tell-tales - with a coiled lead
    dropping to a socket on the pedestal;
  * and the things somebody left on it: a chart sheet under a spring clip
    with a pencil beside it, and a mug.

Occlusion is baked to a colour attribute per part (Interior.js draws the
`slot` materials with vertexColors on). Units are metres in the cabin frame,
Y up, table centre at the origin: the top surface at 0.72, the well radius
0.70, the light ring at r 0.78 - the numbers Interior.js and HoloMap.js place
the hologram and the glass plate against, so nothing above the table moves.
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
        print('\n'.join(err[-30:]))
    if not os.path.exists(OUT):
        print((r.stdout or '')[-3000:])
        raise SystemExit('blender failed')
    for l in (r.stdout or '').splitlines():
        if l.startswith(('ao range', 'exported')):
            print(l)
    print('%s  %d KB' % (OUT, os.path.getsize(OUT) // 1024))


def blender_main():
    import math
    sys.path.insert(0, HERE)
    from cabinlib import Kit

    if os.path.exists(OUT):
        os.remove(OUT)
    K = Kit()
    TAU = math.tau
    Y = (0, 1, 0)

    # ------------------------------------------------------------ pedestal
    ped = K.part('nav_pedestal', 'dark', bevel=0.004)
    # foot flange, chamfered, and the rounded-square column on it
    ped.lathe([(0.48, 0.0), (0.48, 0.028), (0.44, 0.048), (0.40, 0.060), (0.0, 0.060)],
              (0, 0, 0), Y, seg=48, cap0=True, cap1=False)
    ped.box(-0.31, 0.055, -0.31, 0.31, 0.545, 0.31, r=0.085, rsegs=5, axis='y')
    # shoulder: the column flares to carry the rim
    ped.lathe([(0.0, 0.54), (0.38, 0.54), (0.44, 0.556), (0.56, 0.590), (0.66, 0.616),
               (0.70, 0.632), (0.70, 0.650), (0.0, 0.650)],
              (0, 0, 0), Y, seg=56, cap0=False, cap1=False)
    # the door recess on the crew (forward, -z) face, with the door in it
    ped.box(-0.18, 0.12, -0.325, 0.18, 0.46, -0.298, r=0.016, rsegs=3, axis='z')
    door = K.part('nav_door', 'panel', bevel=0.003)
    door.box(-0.165, 0.135, -0.322, 0.165, 0.445, -0.310, r=0.012, rsegs=3, axis='z')
    for y in (0.19, 0.39):                      # hinge barrels, port side
        door.cyl((-0.175, y - 0.03, -0.322), (-0.175, y + 0.03, -0.322), 0.009, seg=12)
    hw = K.part('nav_hardware', 'rail', bevel=0.0015, segs=1)
    # quarter-turn latch: a boss with a slotted head, and its keeper
    hw.lathe([(0.0, 0.0), (0.018, 0.0), (0.018, 0.012), (0.014, 0.016), (0.0, 0.016)],
             (0.13, 0.29, -0.322), (0, 0, -1), seg=16)
    hw.box(0.121, 0.286, -0.342, 0.139, 0.294, -0.336)
    # louvre group at the foot of the door
    for k in range(5):
        y = 0.155 + k * 0.022
        hw.box(-0.11, y, -0.326, 0.11, y + 0.012, -0.318)
    # data plate above the door, bolted
    plate = K.part('nav_plate', 'accent', bevel=0.001, segs=1)
    plate.box(-0.09, 0.475, -0.316, 0.09, 0.515, -0.310)
    for x in (-0.078, 0.078):
        hw.lathe([(0.0, 0.0), (0.005, 0.0), (0.005, 0.004), (0.0, 0.006)],
                 (x, 0.495, -0.316), (0, 0, -1), seg=8)
    # drawer on the starboard face: a recessed front with a pull
    ped.box(0.298, 0.30, -0.16, 0.325, 0.42, 0.16, r=0.012, rsegs=3, axis='x')
    dfront = K.part('nav_drawer', 'panel', bevel=0.003)
    dfront.box(0.306, 0.312, -0.148, 0.320, 0.408, 0.148, r=0.010, rsegs=3, axis='x')
    hw.tube([(0.322, 0.36, -0.06), (0.352, 0.36, -0.05), (0.352, 0.36, 0.05), (0.322, 0.36, 0.06)],
            0.006, seg=10, bend=0.012)
    # kick strip round the base, rubber
    kick = K.part('nav_kick', 'rubber', bevel=0.003)
    kick.box(-0.322, 0.062, -0.322, 0.322, 0.135, 0.322, r=0.092, rsegs=5, axis='y')
    # footrail on four struts
    rail = K.part('nav_footrail', 'rail', bevel=0.0, smooth=60)
    rail.torus((0, 0.19, 0), Y, 0.60, 0.017, seg=64, rseg=12)
    for k in range(4):
        a = k / 4 * TAU + TAU / 8
        rail.cyl((math.cos(a) * 0.30, 0.19, math.sin(a) * 0.30),
                 (math.cos(a) * 0.60, 0.19, math.sin(a) * 0.60), 0.011, seg=10)
    # cable spine up the aft face into a gland box at the deck
    gland = K.part('nav_gland', 'dark', bevel=0.004)
    gland.box(-0.16, 0.0, 0.30, 0.16, 0.10, 0.44, r=0.012, rsegs=3, axis='y')
    cables = K.part('nav_cables', 'rubber', bevel=0.0, smooth=60)
    for dx, r in ((-0.06, 0.014), (0.0, 0.018), (0.06, 0.014)):
        cables.tube([(dx, 0.09, 0.38), (dx, 0.20, 0.38), (dx, 0.30, 0.335), (dx, 0.52, 0.335)],
                    r, seg=12, bend=0.05)
    for y in (0.24, 0.44):
        hw.box(-0.10, y, 0.318, 0.10, y + 0.03, 0.352, r=0.004, rsegs=2)

    # ------------------------------------------------------------ the rim
    rim = K.part('nav_rim', 'panel', bevel=0.0025)
    rim.lathe([(0.700, 0.640), (0.700, 0.712), (0.712, 0.720), (0.760, 0.720),
               (0.770, 0.708), (0.790, 0.708), (0.800, 0.720), (0.852, 0.720),
               (0.872, 0.712), (0.882, 0.690), (0.882, 0.662), (0.862, 0.640), (0.700, 0.640)],
              (0, 0, 0), Y, seg=96, cap0=False, cap1=False, close=True)
    ring = K.part('nav_lightring', 'emit', bevel=0.0)
    ring.lathe([(0.771, 0.709), (0.771, 0.722), (0.789, 0.722), (0.789, 0.709), (0.771, 0.709)],
               (0, 0, 0), Y, seg=96, cap0=False, cap1=False, close=True)
    bump = K.part('nav_bumper', 'rubber', bevel=0.0, smooth=60)
    bump.torus((0, 0.676, 0), Y, 0.884, 0.015, seg=96, rseg=12)
    # well wall, stepped, and the twelve lens bosses recessed into it
    well = K.part('nav_well', 'dark', bevel=0.002)
    well.lathe([(0.700, 0.700), (0.690, 0.690), (0.690, 0.664), (0.660, 0.658), (0.660, 0.650)],
               (0, 0, 0), Y, seg=72, cap0=False, cap1=False)
    lens = K.part('nav_lens', 'rail', bevel=0.002, segs=1)
    glass = K.part('nav_lensglass', 'emit', bevel=0.0)
    for i in range(12):
        a = i / 12 * TAU
        c = (math.cos(a) * 0.678, 0.676, math.sin(a) * 0.678)
        inward = (-math.cos(a), 0, -math.sin(a))
        lens.lathe([(0.022, 0.0), (0.022, 0.030), (0.0, 0.030)], c, inward, seg=20, cap0=True)
        glass.lathe([(0.0, 0.0), (0.015, 0.0), (0.015, 0.006), (0.0, 0.006)],
                    (math.cos(a) * 0.664, 0.676, math.sin(a) * 0.664), inward, seg=16)
    # six knurled hold-down knobs on the rim
    knob = K.part('nav_knobs', 'rail', bevel=0.0015, segs=1)
    for i in range(6):
        a = i / 6 * TAU + TAU / 12
        c = (math.cos(a) * 0.832, 0.720, math.sin(a) * 0.832)
        knob.lathe([(0.0, 0.0), (0.021, 0.0), (0.021, 0.016), (0.017, 0.022), (0.0, 0.022)],
                   c, Y, seg=18, cap0=False)
        for k in range(8):
            b = k / 8 * TAU
            knob.cyl((c[0] + math.cos(b) * 0.021, 0.722, c[2] + math.sin(b) * 0.021),
                     (c[0] + math.cos(b) * 0.021, 0.736, c[2] + math.sin(b) * 0.021), 0.0025, seg=6)
    # three projector turrets, lenses tilted in over the well
    tur = K.part('nav_turrets', 'dark', bevel=0.002)
    tlens = K.part('nav_turretlens', 'emit', bevel=0.0)
    for i in range(3):
        a = i / 3 * TAU + TAU / 6 + TAU / 4       # none on the crew side
        cx, cz = math.cos(a) * 0.80, math.sin(a) * 0.80
        tur.lathe([(0.0, 0.0), (0.036, 0.0), (0.036, 0.055), (0.030, 0.062), (0.0, 0.062)],
                  (cx, 0.72, cz), Y, seg=20, cap0=False)
        # the head: a short barrel aimed down-and-in at the well centre
        head = tur.lathe([(0.0, 0.0), (0.028, 0.0), (0.030, 0.012), (0.030, 0.060), (0.024, 0.066), (0.0, 0.066)],
                         (0, 0, 0), (0, 0, 1), seg=18, cap0=False)
        g = tlens.lathe([(0.0, 0.0), (0.018, 0.0), (0.018, 0.004), (0.0, 0.004)],
                        (0, 0, 0.066), (0, 0, 1), seg=14)
        # aim: barrel +z -> toward (0, 0.72, 0) from (cx, 0.80, cz), tilted 35 deg down
        yaw = math.atan2(-cx, -cz)
        for f, P in ((head, tur), (g, tlens)):
            P.rot(f, (1, 0, 0), math.radians(35))
            P.rot(f, Y, yaw)
            P.move(f, (cx, 0.795, cz))
        tur.cyl((cx, 0.782, cz), (cx, 0.81, cz), 0.014, seg=10)

    # ------------------------------------------------------ control wedge
    # sits on the rim on the crew side: crew edge low, inner edge high
    W, Z0, Z1 = 0.27, -0.99, -0.735
    wedge = K.part('nav_wedge', 'dark', bevel=0.004)
    wedge.hexa([(-W, 0.70, Z0), (W, 0.70, Z0), (W, 0.70, Z1), (-W, 0.70, Z1),
                (-W, 0.775, Z0), (W, 0.775, Z0), (W, 0.835, Z1), (-W, 0.835, Z1)])
    # the face: a recessed panel in the top, then the controls on it
    slope = math.atan2(0.835 - 0.775, Z1 - Z0)         # tilt of the top face
    face = K.part('nav_face', 'panel', bevel=0.002)
    fl = face.box(-0.245, 0.0, -0.118, 0.245, 0.006, 0.118, r=0.010, rsegs=3, axis='y')
    ctl = K.part('nav_controls', 'rail', bevel=0.0012, segs=1)
    keys = K.part('nav_keys', 'rubber', bevel=0.002, segs=2)
    tell = K.part('nav_telltales', 'emitwarm', bevel=0.0)
    led = K.part('nav_leds', 'emit', bevel=0.0)
    screen = K.part('nav_readout', 'screen', bevel=0.0)
    parts = [(face, fl)]
    # keypad 4 x 3, port half
    for i in range(4):
        for j in range(3):
            x, z = -0.20 + i * 0.030, -0.045 + j * 0.030
            parts.append((keys, keys.box(x - 0.011, 0.005, z - 0.011, x + 0.011, 0.014, z + 0.011, r=0.004, rsegs=2)))
    # readout window over the keypad, in a bezel
    parts.append((ctl, ctl.box(-0.215, 0.004, -0.108, -0.055, 0.010, -0.066, r=0.004, rsegs=2)))
    parts.append((screen, screen.box(-0.208, 0.009, -0.102, -0.062, 0.0115, -0.072)))
    # two encoders with pointer notches, starboard half
    for x in (0.045, 0.115):
        parts.append((ctl, ctl.lathe([(0.0, 0.0), (0.024, 0.0), (0.024, 0.018), (0.020, 0.024), (0.0, 0.024)],
                                     (x, 0.006, -0.06), Y, seg=20, cap0=False)))
        parts.append((keys, keys.box(x - 0.003, 0.024, -0.081, x + 0.003, 0.027, -0.062)))
    # jog wheel, half sunk, rubber rim
    parts.append((keys, keys.lathe([(0.0, 0.0), (0.046, 0.0), (0.050, 0.004), (0.050, 0.012), (0.046, 0.016), (0.0, 0.016)],
                                   (0.19, -0.004, -0.05), Y, seg=32)))
    parts.append((ctl, ctl.lathe([(0.0, 0.0), (0.012, 0.0), (0.012, 0.004), (0.0, 0.006)],
                                 (0.19, 0.012, -0.05), Y, seg=12, cap0=False)))
    # rocker bank of four, accent caps
    for k in range(4):
        x = 0.04 + k * 0.030
        parts.append((ctl, ctl.box(x - 0.010, 0.004, 0.030, x + 0.010, 0.008, 0.075, r=0.002, rsegs=1)))
        cap = keys.box(x - 0.008, 0.008, 0.034, x + 0.008, 0.016, 0.071, r=0.003, rsegs=2)
        keys.rot(cap, (1, 0, 0), math.radians(8 if k % 2 else -8), (x, 0.008, 0.0525))
        parts.append((keys, cap))
    # three tell-tales and a row of small LEDs
    for k, P in enumerate((tell, led, led)):
        x = 0.175 + k * 0.026
        parts.append((ctl, ctl.lathe([(0.0, 0.0), (0.007, 0.0), (0.007, 0.006), (0.0, 0.006)], (x, 0.004, 0.06), Y, seg=10, cap0=False)))
        parts.append((P, P.lathe([(0.0, 0.0), (0.0045, 0.0), (0.0045, 0.003), (0.0, 0.003)], (x, 0.010, 0.06), Y, seg=10, cap0=False)))
    for k in range(6):
        parts.append((led, led.box(-0.20 + k * 0.03, 0.006, 0.086, -0.19 + k * 0.03, 0.008, 0.092)))
    # everything on the face was built flat at y 0 around the origin: tilt to
    # the wedge's slope and carry to its top
    for P, f in parts:
        P.rot(f, (1, 0, 0), -slope)
        P.move(f, (0, 0.805, (Z0 + Z1) * 0.5))
    # a grab bar across the crew edge of the wedge
    hw.tube([(-0.20, 0.72, Z0 + 0.01), (-0.20, 0.72, Z0 - 0.045), (0.20, 0.72, Z0 - 0.045), (0.20, 0.72, Z0 + 0.01)],
            0.008, seg=12, bend=0.02)
    # the coiled lead from under the wedge to a socket on the pedestal
    lead = K.part('nav_lead', 'rubber', bevel=0.0, smooth=60)
    lead.helix((0.20, 0.66, -0.52), (0.40, -0.70, 0.58), 0.020, 0.0045, 0.014, 9.0, seg=8, steps=20,
               lead_in=(0.16, 0.70, -0.80), lead_out=(0.30, 0.40, -0.325))
    hw.lathe([(0.0, 0.0), (0.014, 0.0), (0.014, 0.010), (0.010, 0.014), (0.0, 0.014)],
             (0.30, 0.40, -0.310), (0, 0, -1), seg=12, cap0=False)

    # --------------------------------------------------- left on the table
    # chart sheet under a spring clip on the starboard-forward rim, pencil
    # beside it, and a mug aft on the port side
    a = math.radians(-52)
    cx, cz = math.cos(a) * 0.86, math.sin(a) * 0.86
    paper = K.part('nav_chart', 'paper', bevel=0.0, smooth=80)
    du = (0.30 * math.cos(a + math.pi / 2), 0, 0.30 * math.sin(a + math.pi / 2))
    dv = (-0.24 * math.cos(a), 0, -0.24 * math.sin(a))
    org = (cx - du[0] * 0.5, 0.7235, cz - du[2] * 0.5)
    paper.sheet(org, du, dv, nx=8, ny=8,
                lift=lambda s, t: 0.018 * max(0.0, s - 0.55) ** 2 * max(0.0, 0.5 - t) * 4.0 + 0.0008 * math.sin(s * 6.3),
                thick=0.0008, up=(0, 1, 0))
    hw.tube([(org[0] + du[0] * 0.30, 0.722, org[2] + du[2] * 0.30),
             (org[0] + du[0] * 0.30, 0.740, org[2] + du[2] * 0.30),
             (org[0] + du[0] * 0.30 + dv[0] * 0.10, 0.740, org[2] + du[2] * 0.30 + dv[2] * 0.10),
             (org[0] + du[0] * 0.30 + dv[0] * 0.10, 0.725, org[2] + du[2] * 0.30 + dv[2] * 0.10)],
            0.004, seg=8, bend=0.006)
    pen = K.part('nav_pencil', 'accent', bevel=0.0, smooth=60)
    p0 = (org[0] + du[0] * 1.08, 0.727, org[2] + du[2] * 1.08)
    p1 = (p0[0] + dv[0] * 0.62, 0.727, p0[2] + dv[2] * 0.62)
    pen.cyl(p0, p1, 0.0038, seg=8)
    hw.cyl(p1, (p1[0] + dv[0] * 0.05, 0.727, p1[2] + dv[2] * 0.05), 0.0032, seg=8, r1=0.0012)
    mug = K.part('nav_mug', 'accent', bevel=0.0015, segs=1)
    ma = math.radians(150)
    mx, mz = math.cos(ma) * 0.80, math.sin(ma) * 0.80
    mug.lathe([(0.0, 0.0), (0.036, 0.0), (0.040, 0.006), (0.040, 0.085), (0.036, 0.090), (0.033, 0.090), (0.033, 0.010), (0.0, 0.010)],
              (mx, 0.72, mz), Y, seg=24, cap0=False, cap1=False)
    mug.torus((mx + 0.040, 0.766, mz), Y, 0.022, 0.006, seg=20, rseg=8, ref=(0, 0, 1), arc=(-math.pi / 2, math.pi / 2))

    # ---- bake against the deck the table stands on
    K.occluder('floor', lambda p: p.box(-3, -0.02, -3, 3, 0.0, 3))
    K.bake(samples=48)
    K.export(OUT)


if __name__ == '__main__':
    if 'BUILD' in sys.argv:
        blender_main()
    else:
        drive()
