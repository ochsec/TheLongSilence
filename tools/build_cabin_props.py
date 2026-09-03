#!/usr/bin/env python3
"""
Carve the habitat's aft bulkhead fittings and the starboard-wall dressing in
headless Blender and export them as public/models/cabin_props.glb.

    python3 tools/build_cabin_props.py

Three pieces, each a set of parts named <piece>_<detail> that interiorAssets.js
groups by prefix and Interior.js places with placeProp():

  aft   the aft pressure bulkhead. The resonance wall (interior_kit.glb) is
        plating with the instrument drum sunk in it; this is what stands in
        front of it. A hatch coaming round the instrument bay - four bars,
        corner bosses, eight dogs on pivots, two hinge barrels - so the drum
        reads as a sealed door rather than a dial. Two pipe drops from the
        deckhead with clamps and flanges, a hand-wheel valve and a gauge on
        the starboard one; an intercom with its handset hung on a cradle and
        the coiled cord dropping off it; an emergency lamp in a wire cage;
        the placard; and the frame stencilled across the top plate.
  wall  the starboard wall at z 4.8-6.4, which the reel is the middle of: a
        hose reel on a bracket with the hose wound on the drum and its nozzle
        clipped below, a tool rail with a wrench, a torch, a driver and a
        pair of pliers in spring clips, and a wire cage over the sconce.
  pin   the pinboard, its papers a generated print with real UVs, pins
        standing where the print says they are.

Authored in absolute cabin coordinates (X starboard, Y up, Z aft, metres),
occlusion baked to a colour attribute against the deck, deckhead and the
two walls the pieces hang on. `slot` in each node's extras names the cabin
material family Interior.js draws it with.
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(ROOT, 'public', 'models', 'cabin_props.glb')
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
    X, Y, Z = (1, 0, 0), (0, 1, 0), (0, 0, 1)
    HW = 2.05

    def hexbolt(P, c, axis, r=0.007, h=0.006):
        P.lathe([(0.0, 0.0), (r, 0.0), (r, h), (r * 0.7, h + 0.002), (0.0, h + 0.002)], c, axis, seg=6, cap0=False)

    # ====================================================== aft bulkhead ====
    ZW = 7.082                               # the plating face (the wall plane is 7.10)
    zf = lambda d: ZW - d                    # d metres proud of the plating
    CY = 1.30                                # the instrument's centre

    # ---- hatch coaming round the instrument bay: four bars, corner bosses
    fr = K.part('aft_frame', 'dark', bevel=0.006, segs=3)
    RI, RO, D = 0.735, 0.885, 0.108
    for (x0, y0, x1, y1) in ((-RO, CY - RO, RO, CY - RI), (-RO, CY + RI, RO, CY + RO),
                             (-RO, CY - RI, -RI, CY + RI), (RI, CY - RI, RO, CY + RI)):
        fr.box(x0, y0, zf(D), x1, y1, zf(-0.016))
    boss = K.part('aft_bosses', 'dark', bevel=0.004)
    hw = K.part('aft_hardware', 'rail', bevel=0.0015, segs=1)
    for sx in (-1, 1):
        for sy in (-1, 1):
            c = (sx * 0.81, CY + sy * 0.81)
            boss.lathe([(0.0, 0.0), (0.095, 0.0), (0.095, D + 0.028), (0.085, D + 0.038), (0.0, D + 0.038)],
                       (c[0], c[1], zf(-0.016)), (0, 0, -1), seg=28, cap0=False)
            hexbolt(hw, (c[0], c[1], zf(D + 0.022)), (0, 0, -1), r=0.018, h=0.012)
    # eight dogs: a pivot boss on the bar and a lever across it, each clocked
    # a little differently - eight identical levers read as a pattern
    dog = K.part('aft_dogs', 'rail', bevel=0.002, segs=1)
    lev = K.part('aft_levers', 'dark', bevel=0.003)
    dogs = [(-0.32, CY - 0.81, 0), (0.32, CY - 0.81, 0), (-0.32, CY + 0.81, 0), (0.32, CY + 0.81, 0),
            (-0.81, CY - 0.34, 1), (-0.81, CY + 0.34, 1), (0.81, CY - 0.34, 1), (0.81, CY + 0.34, 1)]
    for i, (x, y, vert) in enumerate(dogs):
        dog.lathe([(0.0, 0.0), (0.032, 0.0), (0.032, 0.028), (0.026, 0.034), (0.0, 0.034)],
                  (x, y, zf(D)), (0, 0, -1), seg=20, cap0=False)
        f = lev.box(-0.016, -0.11, zf(D + 0.020), 0.016, 0.05, zf(D + 0.044), r=0.006, rsegs=2)
        ang = (math.radians(90) if vert else 0.0) + math.radians(-14 + 9 * (i % 3))
        lev.rot(f, Z, ang, (0, 0, 0))
        lev.move(f, (x, y, 0))
        hexbolt(hw, (x, y, zf(D + 0.044)), (0, 0, -1), r=0.010, h=0.006)
    # hinge barrels on the port bar, strapped to it
    hinge = K.part('aft_hinges', 'dark', bevel=0.003)
    for y in (CY - 0.50, CY + 0.50):
        hinge.cyl((-0.915, y - 0.11, zf(D * 0.55)), (-0.915, y + 0.11, zf(D * 0.55)), 0.030, seg=18)
        hinge.box(-0.90, y - 0.045, zf(D + 0.006), -0.74, y + 0.045, zf(D - 0.012), r=0.006, rsegs=2)
        for x in (-0.86, -0.78):
            hexbolt(hw, (x, y, zf(D + 0.006)), (0, 0, -1), r=0.008, h=0.006)
        hw.cyl((-0.915, y - 0.13, zf(D * 0.55)), (-0.915, y + 0.13, zf(D * 0.55)), 0.010, seg=10)

    # ---- pipe drops from the deckhead. Port: straight into a flange at the
    #      deck. Starboard: through a hand-wheel valve and past a gauge.
    pipe = K.part('aft_pipes', 'dark', bevel=0.0, smooth=60)
    clamp = K.part('aft_clamps', 'rail', bevel=0.002, segs=1)
    PR = 0.042
    pipe.tube([(-1.63, 2.50, zf(0.105)), (-1.63, 0.36, zf(0.105)), (-1.63, 0.36, zf(-0.02))], PR, seg=18, bend=0.07)
    pipe.tube([(1.60, 2.50, zf(0.105)), (1.60, 0.36, zf(0.105)), (1.60, 0.36, zf(-0.02))], PR, seg=18, bend=0.07)
    for x in (-1.63, 1.60):
        # collar where it comes through the deckhead plating, flange at the wall
        pipe.lathe([(PR + 0.018, 0.0), (PR + 0.018, 0.03), (PR + 0.006, 0.04)], (x, 2.44, zf(0.105)), (0, -1, 0), seg=18, cap0=True, cap1=False)
        clamp.lathe([(PR + 0.004, 0.0), (PR + 0.032, 0.0), (PR + 0.032, 0.022), (PR + 0.004, 0.022)], (x, 0.36, zf(0.016)), (0, 0, -1), seg=18, cap0=True, cap1=True)
        for k in range(6):
            a = k / 6 * TAU
            hexbolt(hw, (x + math.cos(a) * (PR + 0.020), 0.36 + math.sin(a) * (PR + 0.020), zf(0.038)), (0, 0, -1), r=0.006, h=0.005)
        for y in ((2.05, 1.55) if x < 0 else (2.05, 0.70)):
            clamp.box(x - PR - 0.014, y, zf(0.13), x + PR + 0.014, y + 0.034, zf(-0.01), r=0.004, rsegs=2)
            clamp.box(x - PR - 0.030, y - 0.012, zf(0.03), x + PR + 0.030, y + 0.046, zf(-0.01), r=0.004, rsegs=2)
    # the valve: body on the pipe, stem out to the room, hand-wheel on it
    valve = K.part('aft_valve', 'dark', bevel=0.003)
    valve.lathe([(0.0, 0.0), (0.070, 0.0), (0.074, 0.02), (0.074, 0.12), (0.070, 0.14), (0.0, 0.14)],
                (1.60, 0.93, zf(0.105)), Y, seg=24)
    valve.lathe([(0.0, 0.0), (0.052, 0.0), (0.052, 0.05), (0.034, 0.06), (0.030, 0.10), (0.0, 0.10)],
                (1.60, 1.00, zf(0.105)), (0, 0, -1), seg=20, cap0=False)
    hw.cyl((1.60, 1.00, zf(0.20)), (1.60, 1.00, zf(0.27)), 0.011, seg=10)
    wheel = K.part('aft_wheel', 'accent', bevel=0.0, smooth=60)
    wheel.torus((1.60, 1.00, zf(0.255)), Z, 0.088, 0.010, seg=36, rseg=10)
    wheel.lathe([(0.0, 0.0), (0.024, 0.0), (0.024, 0.02), (0.016, 0.028), (0.0, 0.028)], (1.60, 1.00, zf(0.245)), (0, 0, -1), seg=14, cap0=False)
    for k in range(4):
        a = k / 4 * TAU + TAU / 8
        wheel.cyl((1.60 + math.cos(a) * 0.02, 1.00 + math.sin(a) * 0.02, zf(0.255)),
                  (1.60 + math.cos(a) * 0.085, 1.00 + math.sin(a) * 0.085, zf(0.255)), 0.006, seg=8)
    # gauge on a stub above the valve, face to the room
    gauge = K.part('aft_gauge', 'dark', bevel=0.002)
    hw.cyl((1.60, 1.34, zf(0.105)), (1.60, 1.34, zf(0.16)), 0.012, seg=10)
    gauge.lathe([(0.0, 0.0), (0.050, 0.0), (0.054, 0.010), (0.054, 0.040), (0.046, 0.046), (0.0, 0.046)],
                (1.60, 1.34, zf(0.155)), (0, 0, -1), seg=24, cap0=False)
    dial = K.part('aft_dial', 'panel', bevel=0.0)
    dial.disc((1.60, 1.34, zf(0.202)), (0, 0, -1), 0.040, seg=24)
    needle = K.part('aft_needle', 'accent', bevel=0.0)
    f = needle.box(-0.0015, -0.008, zf(0.206), 0.0015, 0.030, zf(0.203))
    needle.rot(f, Z, math.radians(-40), (0, 0, 0))
    needle.move(f, (1.60, 1.34, 0))

    # ---- intercom on the port plate, handset on its cradle, cord coiled off it
    ic = K.part('aft_intercom', 'panel', bevel=0.004)
    ic.box(-1.44, 1.14, zf(0.062), -1.20, 1.46, zf(-0.01), r=0.010, rsegs=3, axis='z')
    icd = K.part('aft_intercomface', 'dark', bevel=0.0015, segs=1)
    for k in range(7):                                 # speaker grille bars
        y = 1.33 + k * 0.014
        icd.box(-1.40, y, zf(0.066), -1.24, y + 0.007, zf(0.060))
    icd.lathe([(0.0, 0.0), (0.020, 0.0), (0.020, 0.010), (0.016, 0.014), (0.0, 0.014)], (-1.36, 1.22, zf(0.062)), (0, 0, -1), seg=16, cap0=False)  # PTT
    icd.box(-1.31, 1.19, zf(0.066), -1.24, 1.25, zf(0.062))       # label plate
    led = K.part('aft_intercomled', 'emit', bevel=0.0)
    led.lathe([(0.0, 0.0), (0.004, 0.0), (0.004, 0.003), (0.0, 0.003)], (-1.245, 1.43, zf(0.062)), (0, 0, -1), seg=8, cap0=False)
    for (x, y) in ((-1.425, 1.155), (-1.215, 1.155), (-1.425, 1.445), (-1.215, 1.445)):
        hexbolt(hw, (x, y, zf(0.062)), (0, 0, -1), r=0.005, h=0.004)
    # cradle: two hooks off the panel's starboard cheek, handset hung in them
    cr = K.part('aft_cradle', 'rail', bevel=0.0, smooth=60)
    for y in (1.19, 1.41):
        cr.tube([(-1.205, y, zf(0.03)), (-1.14, y, zf(0.03)), (-1.14, y, zf(0.085)), (-1.10, y, zf(0.085))], 0.006, seg=10, bend=0.012)
    hs = K.part('aft_handset', 'rubber', bevel=0.0, smooth=50)
    hs.tube([(-1.12, 1.47, zf(0.10)), (-1.13, 1.30, zf(0.135)), (-1.12, 1.13, zf(0.10))], 0.016, seg=14, bend=0.12)
    for y in (1.47, 1.13):
        hs.lathe([(0.0, 0.0), (0.024, 0.0), (0.030, 0.012), (0.030, 0.032), (0.024, 0.040), (0.0, 0.040)], (-1.12, y, zf(0.075)), (0, 0, -1), seg=18, cap0=False)
    cord = K.part('aft_cord', 'rubber', bevel=0.0, smooth=60)
    cord.helix((-1.16, 1.09, zf(0.085)), (0, -1, 0), 0.017, 0.0035, 0.011, 14.0, seg=8, steps=18,
               lead_in=(-1.12, 1.12, zf(0.09)), lead_out=(-1.30, 1.14, zf(0.03)))

    # ---- emergency lamp in a wire cage, top of the port plate
    el = K.part('aft_emlamp', 'dark', bevel=0.004)
    el.box(-1.34, 2.24, zf(0.075), -1.06, 2.36, zf(-0.01), r=0.012, rsegs=3, axis='z')
    ell = K.part('aft_emlens', 'accent', bevel=0.002)
    ell.box(-1.30, 2.265, zf(0.092), -1.10, 2.335, zf(0.070), r=0.014, rsegs=3, axis='z')
    elc = K.part('aft_emcage', 'rail', bevel=0.0, smooth=60)
    for k in range(5):
        x = -1.30 + k * 0.05
        elc.tube([(x, 2.24, zf(0.075)), (x, 2.24, zf(0.115)), (x, 2.36, zf(0.115)), (x, 2.36, zf(0.075))], 0.003, seg=6, bend=0.012)
    elc.tube([(-1.31, 2.30, zf(0.115)), (-1.09, 2.30, zf(0.115))], 0.003, seg=6)
    pilot = K.part('aft_empilot', 'emit', bevel=0.0)
    pilot.lathe([(0.0, 0.0), (0.004, 0.0), (0.004, 0.003), (0.0, 0.003)], (-1.045, 2.30, zf(0.04)), (0, 0, -1), seg=8, cap0=False)

    # ---- placard, low on the port plate
    pl = K.part('aft_placardplate', 'dark', bevel=0.002)
    pl.box(-1.47, 0.44, zf(0.018), -1.17, 0.74, zf(-0.01), r=0.006, rsegs=2, axis='z')
    pp = K.part('aft_placard', 'placard', bevel=0.0)
    # a viewer facing aft has -x on their right, so the print runs that way
    pp.sheet((-1.18, 0.45, zf(0.0185)), (-0.28, 0, 0), (0, 0.28, 0), nx=2, ny=2, thick=0.0006, up=(0, 0, -1))
    for (x, y) in ((-1.445, 0.465), (-1.185, 0.465), (-1.445, 0.725), (-1.185, 0.725)):
        hexbolt(hw, (x, y, zf(0.019)), (0, 0, -1), r=0.004, h=0.003)

    # ---- the frame, stencilled across the top plate above the coaming
    st = K.part('aft_stencil', 'stencil', bevel=0.0, smooth=80)
    st.text('AFT PRESSURE BULKHEAD', (0.0, 2.33, zf(0.001)), 0.058, normal=(0, 0, -1), up=Y, extrude=0.0012)
    st.text('FR 14', (0.0, 2.255, zf(0.001)), 0.040, normal=(0, 0, -1), up=Y, extrude=0.0012)
    st.text('NO STOWAGE', (0.0, 0.29, zf(0.001)), 0.034, normal=(0, 0, -1), up=Y, extrude=0.0012)

    # ================================================= starboard wall ====
    XW = HW - 0.03                           # the wall face the kit hangs on
    xo = lambda d: XW - d                    # d metres into the room

    # ---- hose reel on its bracket, centred (1.25, 5.05)
    RY, RZ = 1.25, 5.05
    br = K.part('wall_reelbracket', 'dark', bevel=0.004)
    br.box(xo(0.0), RY - 0.20, RZ - 0.10, xo(0.022), RY + 0.20, RZ + 0.10, r=0.012, rsegs=3, axis='x')
    br.box(xo(0.02), RY - 0.05, RZ - 0.03, xo(0.20), RY + 0.05, RZ + 0.03, r=0.010, rsegs=3, axis='x')
    br.box(xo(0.02), RY + 0.05, RZ - 0.03, xo(0.09), RY + 0.16, RZ + 0.03, r=0.008, rsegs=2, axis='x')
    whw = K.part('wall_hardware', 'rail', bevel=0.0015, segs=1)
    for (y, z) in ((RY - 0.17, RZ - 0.075), (RY + 0.17, RZ - 0.075), (RY - 0.17, RZ + 0.075), (RY + 0.17, RZ + 0.075)):
        hexbolt(whw, (xo(0.022), y, z), (-1, 0, 0), r=0.007, h=0.006)
    whw.cyl((xo(0.02), RY, RZ), (xo(0.235), RY, RZ), 0.013, seg=12)          # axle
    drum = K.part('wall_reeldrum', 'dark', bevel=0.003)
    # back flange solid against the bracket; the core; the front flange is a
    # rim on six spokes so the hose wound on the core is what the eye meets
    drum.lathe([(0.0, 0.0), (0.185, 0.0), (0.185, 0.006), (0.100, 0.010), (0.100, 0.135), (0.0, 0.135)],
               (xo(0.055), RY, RZ), (-1, 0, 0), seg=40)
    spoke = K.part('wall_reelspokes', 'rail', bevel=0.0, smooth=60)
    spoke.torus((xo(0.195), RY, RZ), X, 0.185, 0.007, seg=40, rseg=8)
    spoke.lathe([(0.0, 0.0), (0.045, 0.0), (0.045, 0.014), (0.036, 0.018), (0.0, 0.018)], (xo(0.188), RY, RZ), (-1, 0, 0), seg=18, cap0=False)
    for k in range(6):
        a = k / 6 * TAU + 0.26
        spoke.cyl((xo(0.195), RY + math.sin(a) * 0.04, RZ + math.cos(a) * 0.04),
                  (xo(0.195), RY + math.sin(a) * 0.182, RZ + math.cos(a) * 0.182), 0.005, seg=8)
    hose = K.part('wall_hose', 'panel', bevel=0.0, smooth=60)   # bone canvas jacket, so it reads against the dark drum
    hose.helix((xo(0.068), RY, RZ), (-1, 0, 0), 0.114, 0.012, 0.025, 4.6, seg=10, steps=22)
    hose.helix((xo(0.080), RY, RZ), (-1, 0, 0), 0.138, 0.012, 0.025, 3.7, seg=10, steps=22,
               lead_out=(xo(0.19), RY - 0.30, RZ + 0.16))
    hose.tube([(xo(0.19), RY - 0.30, RZ + 0.16), (xo(0.10), RY - 0.36, RZ + 0.19), (xo(0.06), RY - 0.44, RZ + 0.19)], 0.012, seg=10, bend=0.03)
    noz = K.part('wall_nozzle', 'rail', bevel=0.0015, segs=1)
    noz.lathe([(0.013, 0.0), (0.018, 0.012), (0.018, 0.045), (0.024, 0.060), (0.024, 0.075), (0.012, 0.085), (0.008, 0.11), (0.0, 0.11)],
              (xo(0.06), RY - 0.44, RZ + 0.19), (0, -1, 0), seg=16, cap0=True)
    whw.tube([(xo(0.0), RY - 0.48, RZ + 0.14), (xo(0.07), RY - 0.48, RZ + 0.14), (xo(0.07), RY - 0.48, RZ + 0.24)], 0.005, seg=8, bend=0.02)  # the hook
    crank = K.part('wall_crank', 'rail', bevel=0.0, smooth=60)
    crank.tube([(xo(0.205), RY, RZ), (xo(0.215), RY + 0.12, RZ + 0.07), (xo(0.30), RY + 0.12, RZ + 0.07)], 0.007, seg=10, bend=0.02)
    grip = K.part('wall_crankgrip', 'rubber', bevel=0.0)
    grip.lathe([(0.0, 0.0), (0.012, 0.0), (0.012, 0.06), (0.0, 0.06)], (xo(0.235), RY + 0.12, RZ + 0.07), (-1, 0, 0), seg=12)
    lab = K.part('wall_reellabel', 'accent', bevel=0.001)
    lab.box(xo(0.022), RY - 0.19, RZ - 0.085, xo(0.026), RY - 0.15, RZ + 0.085)
    stw = K.part('wall_stencil', 'stencil', bevel=0.0, smooth=80)
    stw.text('H2O SVC', (xo(0.026), RY - 0.17, RZ), 0.024, normal=(-1, 0, 0), up=Y, extrude=0.0010)

    # ---- tool rail under the pinboard: spring clips, four tools
    TY, TZ0, TZ1 = 1.10, 5.30, 5.94
    tr = K.part('wall_toolrail', 'dark', bevel=0.003)
    tr.box(xo(0.0), TY - 0.014, TZ0, xo(0.030), TY + 0.014, TZ1, r=0.006, rsegs=2, axis='z')
    for z in (TZ0 + 0.03, TZ1 - 0.03):
        hexbolt(whw, (xo(0.030), TY, z), (-1, 0, 0), r=0.006, h=0.005)
    clips = K.part('wall_clips', 'rail', bevel=0.0, smooth=60)
    tools_z = (5.40, 5.55, 5.70, 5.86)
    for z in tools_z:
        clips.torus((xo(0.030), TY - 0.02, z), Z, 0.022, 0.003, seg=20, rseg=6, arc=(math.radians(200), math.radians(520)))
    # wrench: shank and jaw, hung by the handle
    wr = K.part('wall_wrench', 'rail', bevel=0.0015, segs=1)
    wr.box(xo(0.028), TY - 0.28, tools_z[0] - 0.012, xo(0.036), TY - 0.02, tools_z[0] + 0.012, r=0.003, rsegs=1)
    wr.box(xo(0.026), TY - 0.34, tools_z[0] - 0.030, xo(0.038), TY - 0.27, tools_z[0] + 0.030, r=0.004, rsegs=2)
    wr.box(xo(0.020), TY - 0.335, tools_z[0] - 0.026, xo(0.044), TY - 0.305, tools_z[0] - 0.008)
    # torch: knurled body, lens head down
    to = K.part('wall_torch', 'rubber', bevel=0.002)
    to.lathe([(0.0, 0.0), (0.014, 0.0), (0.016, 0.02), (0.016, 0.16), (0.022, 0.19), (0.022, 0.21), (0.0, 0.21)],
             (xo(0.036), TY - 0.24, tools_z[1]), Y, seg=16)
    lens = K.part('wall_torchlens', 'rail', bevel=0.0)
    lens.disc((xo(0.036), TY - 0.241, tools_z[1]), (0, -1, 0), 0.016, seg=16)
    # driver: shaft, handle
    dr = K.part('wall_driver', 'accent', bevel=0.002)
    dr.lathe([(0.0, 0.0), (0.010, 0.0), (0.013, 0.02), (0.013, 0.08), (0.009, 0.10), (0.0, 0.10)],
             (xo(0.034), TY - 0.10, tools_z[2]), (0, -1, 0), seg=14)
    whw.cyl((xo(0.034), TY - 0.20, tools_z[2]), (xo(0.034), TY - 0.34, tools_z[2]), 0.0035, seg=8)
    # pliers: two crossed limbs, jaws up in the clip
    plr = K.part('wall_pliers', 'rail', bevel=0.0015, segs=1)
    for s in (-1, 1):
        f = plr.box(-0.004, -0.13, -0.006, 0.004, 0.05, 0.006, r=0.002, rsegs=1)
        plr.rot(f, X, math.radians(8 * s), (0, 0, 0))
        plr.move(f, (xo(0.034), TY - 0.05, tools_z[3]))
    grips = K.part('wall_pliergrips', 'rubber', bevel=0.002)
    for s in (-1, 1):
        f = grips.box(-0.006, -0.20, -0.008, 0.006, -0.11, 0.008, r=0.004, rsegs=2)
        grips.rot(f, X, math.radians(8 * s), (0, 0, 0))
        grips.move(f, (xo(0.034), TY - 0.05, tools_z[3]))
    stw.text('TOOLS', (xo(0.031), TY, (TZ0 + TZ1) * 0.5), 0.016, normal=(-1, 0, 0), up=Y, extrude=0.0008)

    # ---- wire cage over the sconce at (1.62, 6.20)
    SY, SZ = 1.62, 6.20
    cage = K.part('wall_cage', 'rail', bevel=0.0, smooth=60)
    cage.torus((xo(0.020), SY, SZ), X, 0.098, 0.0035, seg=32, rseg=6)
    cage.torus((xo(0.120), SY, SZ), X, 0.072, 0.0035, seg=28, rseg=6)
    for k in range(6):
        a = k / 6 * TAU + TAU / 12
        cage.tube([(xo(0.020), SY + math.sin(a) * 0.098, SZ + math.cos(a) * 0.098),
                   (xo(0.100), SY + math.sin(a) * 0.088, SZ + math.cos(a) * 0.088),
                   (xo(0.135), SY + math.sin(a) * 0.060, SZ + math.cos(a) * 0.060),
                   (xo(0.145), SY + math.sin(a) * 0.020, SZ + math.cos(a) * 0.020)], 0.0035, seg=6, bend=0.02)
    for k in range(3):
        a = k / 3 * TAU + TAU / 6
        cage.box(xo(0.0), SY + math.sin(a) * 0.098 - 0.008, SZ + math.cos(a) * 0.098 - 0.008,
                 xo(0.024), SY + math.sin(a) * 0.098 + 0.008, SZ + math.cos(a) * 0.098 + 0.008, r=0.003, rsegs=1)

    # =================================================== the pinboard ====
    PY, PZ, PS = 1.58, 5.62, 0.66
    bd = K.part('pin_board', 'hull', bevel=0.004)
    bd.box(xo(-0.006), PY - PS / 2 - 0.02, PZ - PS / 2 - 0.02, xo(0.016), PY + PS / 2 + 0.02, PZ + PS / 2 + 0.02, r=0.014, rsegs=3, axis='x')
    for (y, z) in ((PY - 0.34, PZ - 0.34), (PY + 0.34, PZ - 0.34), (PY - 0.34, PZ + 0.34), (PY + 0.34, PZ + 0.34)):
        hexbolt(whw, (xo(0.016), y, z), (-1, 0, 0), r=0.006, h=0.005)
    felt = K.part('pin_papers', 'pinboard', bevel=0.0, smooth=80)
    # image right is +z (aft) for a viewer facing the wall; image top is +y
    felt.sheet((xo(0.016), PY - PS / 2, PZ - PS / 2), (0, 0, PS), (0, PS, 0), nx=12, ny=12,
               lift=lambda s, t: 0.0025 + 0.002 * math.sin(s * 9.1) * math.sin(t * 7.3),
               thick=0.0025, up=(-1, 0, 0))
    pins = K.part('pin_pins', 'accent', bevel=0.0, smooth=60)
    heads = K.part('pin_heads', 'rail', bevel=0.0, smooth=60)
    # where the print puts them, in image pixels of the 1024 square
    for (px, py) in ((215, 40), (545, 75), (855, 68), (688, 404), (235, 610), (720, 578), (492, 912)):
        y = PY - PS / 2 + (1.0 - py / 1024.0) * PS
        z = PZ - PS / 2 + (px / 1024.0) * PS
        heads.lathe([(0.0, 0.0), (0.006, 0.0), (0.006, 0.006), (0.004, 0.009), (0.0, 0.009)], (xo(0.020), y, z), (-1, 0, 0), seg=12, cap0=False)
    # a pencil on a string, hung off the lower starboard bolt
    string = K.part('pin_string', 'rubber', bevel=0.0, smooth=60)
    string.tube([(xo(0.022), PY - 0.34, PZ + 0.34), (xo(0.030), PY - 0.46, PZ + 0.38), (xo(0.030), PY - 0.58, PZ + 0.37)], 0.0015, seg=6, bend=0.03)
    pins.cyl((xo(0.030), PY - 0.58, PZ + 0.37), (xo(0.030), PY - 0.71, PZ + 0.35), 0.0038, seg=8)

    # ---- bake against the deck, the deckhead and the two walls
    K.occluder('floor', lambda p: p.box(-2.2, 0.0, 3.0, 2.2, 0.08, 7.3))
    K.occluder('aftwall', lambda p: p.box(-2.2, 0.0, ZW - 0.018, 2.2, 2.6, ZW + 0.2))
    K.occluder('stbdwall', lambda p: p.box(XW, 0.0, 3.0, XW + 0.2, 2.6, 7.3))
    K.occluder('deckhead', lambda p: p.box(-2.2, 2.55, 3.0, 2.2, 2.7, 7.3))
    K.bake(samples=48)
    K.export(OUT)


if __name__ == '__main__':
    if 'BUILD' in sys.argv:
        blender_main()
    else:
        drive()
