# ------------------------------------------------------------------ dressing
#
#  The clutter pass. The kit had *fittings* -- bays, lockers, a hatch, pipes on
#  the corridor ceiling -- and the review's verdict on the result was "still
#  blocky, not photoreal". What crew-space photography actually has, at every
#  scale the eye stops on, is dense, specific, imperfect small stuff: cable
#  bundles clamped to the wall and taped where somebody added one later, a
#  braided hose in a lazy arc between two fittings, a handrail at every bay,
#  soft bags with straps and buckles, quilted blankets snapped over the
#  panels nobody needs to reach, an extinguisher, bottles in a rack, a
#  first-aid box, a checklist on a clip, a headset on a hook, velcro squares
#  and tape everywhere. None of it is load-bearing and all of it is evidence
#  that people live here, which is the read the panels alone never give.
#
#  Conventions, same as 41_kit_props.py: a wall prop is modelled with the wall
#  at local z = 0, the room toward -Z, X along the wall and Y up; it is placed
#  with ry = +pi/2 on the starboard (+X) wall and -pi/2 on the port wall. A
#  floor prop stands on y = 0. Every fitting here is a lathe, a sweep or an
#  rbox -- nothing with four sharp corners (see the rbox rule).

def _tube(B, pts, r, mat, seg=10, up=None):
    """A round cable or hose along a polyline. sweep_path with one radius."""
    sweep_path(B, pts, r, mat, seg=seg, up=up)


def _ring(B, origin, axis, r0, r1, t0, t1, mat, seg=14, ref=None):
    """A band round a tube: clamp, tape wrap, coupling."""
    lathe(B, origin, axis, [(r0, t0), (r1, t0), (r1, t1), (r0, t1)], mat,
          seg=seg, cap0=False, cap1=False, ref=ref)


def _sag(x, L, sag):
    t = (x + L / 2) / L
    return -sag * 4.0 * t * (1.0 - t)


def cable_run(name, L=2.0, n=3, drop=False, seed=0):
    """A bundle of n cables clamped along a wall.

       Not straight: each cable sags a little between clamps and wanders in
       the plane of the wall, so the bundle reads as pulled through by hand
       and not as three parallel cylinders. P-clips every 0.55 m on a small
       cast base; a tape wrap and a tag where the runs were added later; and,
       optionally, a service loop dropping out of the bundle."""
    B = Build()
    DK, AC, RAIL, RUB = MI['KIT_DARK'], MI['KIT_ACCENT'], MI['KIT_RAIL'], MI['KIT_RUBBER']
    rnd = random.Random(31 + seed)
    Z0 = -0.034                                     # standoff from the wall
    N = max(8, int(L / 0.09))
    cables = []
    for k in range(n):
        r = 0.0085 + 0.004 * (k % 3 == 0) + 0.0025 * rnd.random()
        yk = (k - (n - 1) / 2.0) * 0.019
        zk = Z0 - 0.004 * (k % 2)
        ph = rnd.random() * 6.28
        pts = []
        for i in range(N + 1):
            x = -L / 2 + L * i / N
            # a shallow sag between clamps plus a slow wander
            s = 0.010 * abs(math.sin(math.pi * (x + L / 2) / 0.55)) ** 1.6
            w = 0.006 * math.sin(x * 5.1 + ph)
            pts.append((x, yk - s + w, zk + 0.003 * math.sin(x * 7.3 + ph)))
        mat = (DK, DK, RUB, AC)[k % 4]
        _tube(B, pts, r, mat, seg=9)
        cables.append((yk, zk, r))
    ytop = max(c[0] + c[2] for c in cables); ybot = min(c[0] - c[2] for c in cables)
    # P-clips: a cast base on the wall and a saddle over the bundle
    x = -L / 2 + 0.05
    while x < L / 2 - 0.04:
        rbox(B, x - 0.016, ybot - 0.020, -0.012, x + 0.016, ytop + 0.020, 0.0, DK, r=0.005)
        rbox(B, x - 0.012, ybot - 0.012, Z0 - 0.020, x + 0.012, ytop + 0.012, -0.010, RAIL, r=0.006)
        lathe(B, (x, ytop + 0.026, -0.006), (0.0, 0.0, -1.0),
              [(0.0, 0.0), (0.006, 0.0), (0.006, 0.004), (0.0, 0.006)], RAIL, seg=8)
        x += 0.55 + 0.08 * (rnd.random() - 0.5)
    # tape wraps where the runs were added later, and a tag hanging off one
    for k in range(2 + n // 2):
        xt = -L / 2 + L * (0.15 + 0.7 * rnd.random())
        _ring(B, (xt, (ytop + ybot) / 2, Z0 - 0.002), (1.0, 0.0, 0.0),
              (ytop - ybot) / 2 + 0.003, (ytop - ybot) / 2 + 0.006, -0.012, 0.012,
              AC if k == 0 else DK, seg=12)
    xt = -L / 2 + L * 0.62
    pad(B, (xt, ybot - 0.040, Z0), (0.0, 0.0, -1.0), 0.020, 0.013, 0.002, MI['KIT_HULL'],
        r=0.003, up=(1.0, 0.0, 0.0))
    if drop:
        # a service loop dropping out of the bundle, taped at the top
        xl = -L / 2 + L * 0.34
        loop = []
        for k in range(17):
            a = math.pi * k / 16
            loop.append((xl - 0.10 + math.sin(a) * 0.10, ybot - 0.02 - (1 - math.cos(a)) * 0.135,
                         Z0 - 0.010 - 0.02 * math.sin(a)))
        _tube(B, loop, 0.0095, DK, seg=9)
        _ring(B, (xl - 0.10, ybot - 0.02, Z0 - 0.010), (1.0, 0.0, 0.0), 0.011, 0.014, -0.014, 0.014, AC)
    return B.obj(name)


def flex_hose(name, L=0.9, bulge=0.11):
    """A corrugated flex hose in a lazy arc between two flanged fittings.

       The corrugation is real: the radius alternates ring by ring along the
       sweep, so the silhouette scallops and the highlight breaks into a
       ladder. A smooth tube would read as a pipe, and a pipe is a fitting."""
    B = Build()
    DK, RAIL, RUB = MI['KIT_DARK'], MI['KIT_RAIL'], MI['KIT_RUBBER']
    N = int(L / 0.018)
    pts, radii = [], []
    for i in range(N + 1):
        t = i / N
        x = -L / 2 + L * t
        pts.append((x, -0.05 * math.sin(math.pi * t), -0.050 - bulge * math.sin(math.pi * t) ** 0.9))
        radii.append(0.021 if i % 2 else 0.026)
    sweep_path(B, pts, radii, RUB, seg=12)
    # fittings: a boss on the wall, a hex nut and a collar on the hose
    for sx in (-1, 1):
        x = sx * L / 2
        lathe(B, (x, 0.0, 0.0), (0.0, 0.0, -1.0),
              [(0.0, 0.0), (0.048, 0.0), (0.050, 0.010), (0.034, 0.014), (0.034, 0.030),
               (0.030, 0.034), (0.0, 0.034)], DK, seg=16)
        lathe(B, (x, 0.0, -0.034), (0.0, 0.0, -1.0),
              [(0.026, 0.0), (0.036, 0.0), (0.036, 0.016), (0.026, 0.016)], RAIL, seg=6)
        lathe(B, (x, 0.0, -0.050), (0.0, 0.0, -1.0),
              [(0.020, 0.0), (0.030, 0.0), (0.030, 0.012), (0.024, 0.014), (0.0, 0.014)], RAIL, seg=14)
    return B.obj(name)


def handrail(name, L=0.62):
    """An ISS-style handrail: a bar with rolled ends on two cast standoffs,
       rubber-sleeved where the hand goes. The one fitting every real crew
       space has at every bay, and the one this ship had none of."""
    B = Build()
    DK, RAIL, RUB = MI['KIT_DARK'], MI['KIT_RAIL'], MI['KIT_RUBBER']
    Z = -0.062
    pts = [(-L / 2, 0.0, Z), (-L / 2 + 0.012, 0.0, Z), (L / 2 - 0.012, 0.0, Z), (L / 2, 0.0, Z)]
    sweep_path(B, pts, [0.009, 0.0165, 0.0165, 0.009], RAIL, seg=14)
    _ring(B, (0.0, 0.0, Z), (1.0, 0.0, 0.0), 0.0168, 0.0185, -L * 0.22, L * 0.22, RUB, seg=14)
    for sx in (-1, 1):
        x = sx * (L / 2 - 0.055)
        lathe(B, (x, 0.0, 0.0), (0.0, 0.0, -1.0),
              [(0.0, 0.0), (0.030, 0.0), (0.032, 0.006), (0.018, 0.012), (0.012, 0.014),
               (0.012, 0.050), (0.019, 0.055), (0.019, 0.070), (0.0, 0.070)], DK, seg=14)
        for a in (0.7, 2.3, 3.9, 5.5):
            lathe(B, (x + math.cos(a) * 0.022, math.sin(a) * 0.022, 0.0), (0.0, 0.0, -1.0),
                  [(0.0, 0.0), (0.0035, 0.0), (0.0035, 0.007), (0.0, 0.008)], RAIL, seg=6)
    return B.obj(name)


def softbag(name, w=0.42, h=0.30, d=0.18, hung=False, seed=0):
    """A soft stowage bag: a slumped superellipse body, two cinch straps with
       buckles, a grab handle and a zip along the top. Soft goods are the one
       thing a kit of lathes and sweeps never gives you for free, and their
       absence is what makes a cabin read as a machine shop."""
    B = Build()
    SEAT, RUB, RAIL, DK = MI['KIT_SEAT'], MI['KIT_RUBBER'], MI['KIT_RAIL'], MI['KIT_DARK']
    rnd = random.Random(7 + seed)
    hw, hd = w / 2, d / 2
    st = []
    for (t, sw, sd, k) in ((0.0, 0.86, 0.80, 3.2), (0.10, 0.98, 0.96, 3.0), (0.40, 1.04, 1.02, 2.8),
                           (0.72, 1.00, 0.96, 2.7), (0.92, 0.88, 0.82, 2.6), (1.0, 0.62, 0.55, 2.3)):
        wob = 1.0 + 0.03 * math.sin(t * 9.0 + seed)
        st.append(sect(0.012 * math.sin(t * 6.0), t * h, -hd + 0.004 * t, hw * sw * wob, hd * sd, k, 20))
    loft2(B, st, SEAT)
    # zip along the top, with a pull
    rbox(B, -hw * 0.5, h - 0.006, -hd - 0.010, hw * 0.5, h + 0.004, -hd + 0.010, DK, r=0.003)
    rbox(B, hw * 0.5, h - 0.012, -hd - 0.006, hw * 0.5 + 0.030, h + 0.002, -hd + 0.006, RAIL, r=0.003)
    # two cinch straps over the body with buckles
    for k, xs in enumerate((-hw * 0.42, hw * 0.40)):
        for (y0, y1, z0, z1) in ((0.0, h, -hd - hd * 1.03 - 0.006, -hd - hd * 1.03 + 0.004),):
            rbox(B, xs - 0.018, y0 + 0.02, z0, xs + 0.018, y1 - 0.02, z1, RUB, r=0.003)
        rbox(B, xs - 0.024, h * 0.5 - 0.02, -hd * 2.08 - 0.012, xs + 0.024, h * 0.5 + 0.03, -hd * 2.08 + 0.002, RAIL, r=0.005)
    # grab handle, a fabric loop standing off the top
    hp = [(-0.07, h + 0.004, -hd), (-0.05, h + 0.045, -hd), (0.05, h + 0.045, -hd), (0.07, h + 0.004, -hd)]
    sweep_path(B, hp, 0.010, RUB, seg=8, up=(0.0, 0.0, 1.0))
    # a name patch
    pad(B, (-hw * 0.1, h * 0.62, -hd * 2.04), (0.0, 0.0, -1.0), 0.045, 0.018, 0.003, MI['KIT_HULL'],
        r=0.004, up=(1.0, 0.0, 0.0))
    if hung:
        # two hooks on the wall and the loops that hang from them
        for xs in (-hw * 0.5, hw * 0.5):
            lathe(B, (xs, h + 0.06, 0.0), (0.0, 0.0, -1.0),
                  [(0.0, 0.0), (0.020, 0.0), (0.020, 0.006), (0.008, 0.008), (0.008, 0.040), (0.0, 0.040)], DK, seg=10)
            sweep_path(B, [(xs, h + 0.06, -0.040), (xs, h + 0.075, -0.040), (xs, h + 0.070, -0.010)],
                       0.006, RAIL, seg=8)
            sweep_path(B, [(xs - 0.012, h - 0.01, -hd), (xs - 0.006, h + 0.06, -0.045), (xs + 0.006, h + 0.06, -0.045),
                           (xs + 0.012, h - 0.01, -hd)], 0.006, RUB, seg=8, up=(0.0, 0.0, 1.0))
    return B.obj(name)


def blanket(name, w=0.60, h=0.45, nx=5, ny=4, seed=0, foil=False):
    """A quilted insulation blanket snapped over a wall panel. A drafted pad
       with a grid of soft bulges between stitched seams and a snap at each
       corner; the corner tabs curl a little off the wall."""
    B = Build()
    SEAT, DK, RAIL = MI['KIT_SEAT'], MI['KIT_DARK'], MI['KIT_RAIL']
    # foil: a multi-layer insulation blanket in anodised-alloy skin, the one
    # material in the room that is allowed a sheen; otherwise quilted cloth
    if foil: SEAT = RAIL
    rnd = random.Random(11 + seed)
    hw, hh = w / 2, h / 2
    pad(B, (0.0, 0.0, 0.0), (0.0, 0.0, -1.0), hw, hh, 0.016, SEAT, r=0.035, taper=0.97, up=(1.0, 0.0, 0.0))
    cw, ch = (w - 0.04) / nx, (h - 0.04) / ny
    for i in range(nx):
        for j in range(ny):
            cx = -hw + 0.02 + cw * (i + 0.5); cy = -hh + 0.02 + ch * (j + 0.5)
            puff = 0.012 + 0.006 * rnd.random()
            pad(B, (cx, cy, -0.016), (0.0, 0.0, -1.0), cw * 0.46, ch * 0.46, puff, SEAT,
                r=min(cw, ch) * 0.30, taper=0.60, up=(1.0, 0.0, 0.0))
    # stitched seams between the cells
    for i in range(1, nx):
        x = -hw + 0.02 + cw * i
        rbox(B, x - 0.003, -hh + 0.02, -0.021, x + 0.003, hh - 0.02, -0.016, DK, r=0.002)
    for j in range(1, ny):
        y = -hh + 0.02 + ch * j
        rbox(B, -hw + 0.02, y - 0.003, -0.021, hw - 0.02, y + 0.003, -0.016, DK, r=0.002)
    # snaps at the corners
    for sx in (-1, 1):
        for sy in (-1, 1):
            lathe(B, (sx * (hw - 0.022), sy * (hh - 0.022), -0.014), (0.0, 0.0, -1.0),
                  [(0.0, 0.0), (0.009, 0.0), (0.009, 0.004), (0.005, 0.006), (0.0, 0.006)], RAIL, seg=10)
    return B.obj(name)


def extinguisher(name):
    """A hand extinguisher in a wall bracket: lathed bottle with a rolled
       shoulder, valve and lever, a hose clipped down the side, two cradle
       straps. The reddest thing in the ship, which is why there is one."""
    B = Build()
    DK, AC, RAIL, RUB, HULL = MI['KIT_DARK'], MI['KIT_ACCENT'], MI['KIT_RAIL'], MI['KIT_RUBBER'], MI['KIT_HULL']
    R, Hb, Z = 0.070, 0.40, -0.095
    # bracket back plate and two cradles
    rbox(B, -0.045, -0.24, -0.014, 0.045, 0.16, 0.0, DK, r=0.010)
    for y in (-0.16, 0.10):
        _ring(B, (0.0, y, Z), (0.0, 1.0, 0.0), R + 0.002, R + 0.008, -0.012, 0.012, DK, seg=18, ref=(1.0, 0.0, 0.0))
        rbox(B, -0.012, y - 0.012, Z + R - 0.002, 0.012, y + 0.012, 0.0, DK, r=0.004)
    # bottle
    lathe(B, (0.0, -Hb / 2, Z), (0.0, 1.0, 0.0),
          [(0.0, -0.006), (R * 0.72, -0.006), (R, 0.012), (R, Hb - 0.05), (R * 0.72, Hb - 0.010),
           (R * 0.36, Hb + 0.010), (R * 0.36, Hb + 0.030), (0.0, Hb + 0.030)], AC, seg=22, ref=(1.0, 0.0, 0.0))
    # label band
    _ring(B, (0.0, -0.02, Z), (0.0, 1.0, 0.0), R + 0.0005, R + 0.002, -0.055, 0.055, HULL, seg=22, ref=(1.0, 0.0, 0.0))
    # valve body, lever, gauge
    y0 = Hb / 2 + 0.030
    lathe(B, (0.0, y0, Z), (0.0, 1.0, 0.0),
          [(0.012, 0.0), (0.024, 0.006), (0.024, 0.030), (0.016, 0.034), (0.016, 0.050), (0.0, 0.050)], RAIL, seg=14, ref=(1.0, 0.0, 0.0))
    rbox(B, -0.012, y0 + 0.030, Z - 0.030, 0.012, y0 + 0.042, Z + 0.070, DK, r=0.004)       # lever
    rbox(B, -0.010, y0 + 0.042, Z + 0.020, 0.010, y0 + 0.070, Z + 0.070, DK, r=0.004)
    lathe(B, (0.028, y0 + 0.018, Z), (1.0, 0.0, 0.0),
          [(0.0, 0.0), (0.014, 0.0), (0.014, 0.008), (0.011, 0.010), (0.0, 0.010)], RAIL, seg=12)
    lathe(B, (0.042, y0 + 0.018, Z), (1.0, 0.0, 0.0), [(0.0, 0.0), (0.009, 0.0), (0.009, 0.001), (0.0, 0.001)], HULL, seg=12)
    # hose down the side into a clip, nozzle at the bottom
    hose = [(-0.020, y0 + 0.010, Z - 0.010), (-0.075, y0 - 0.010, Z - 0.040), (-0.088, -0.02, Z - 0.030),
            (-0.086, -0.16, Z - 0.010), (-0.080, -0.22, Z + 0.010)]
    sweep_path(B, hose, 0.008, RUB, seg=9, up=(0.0, 0.0, 1.0))
    lathe(B, (-0.080, -0.22, Z + 0.010), (0.0, -1.0, 0.0),
          [(0.008, 0.0), (0.016, 0.010), (0.022, 0.040), (0.0, 0.040)], DK, seg=12, ref=(1.0, 0.0, 0.0))
    rbox(B, -0.100, -0.08, Z - 0.020, -0.072, -0.05, Z + 0.004, DK, r=0.004)                # hose clip
    return B.obj(name)


def bottle_rack(name):
    """Two gas bottles in a floor rack: lathed cylinders with a shoulder, a
       valve and a cap, a bar frame behind them and a strap round each. The
       two are not the same bottle."""
    B = Build()
    DK, AC, RAIL, RUB, HULL = MI['KIT_DARK'], MI['KIT_ACCENT'], MI['KIT_RAIL'], MI['KIT_RUBBER'], MI['KIT_HULL']
    for k, (x, r, hgt, mat, band) in enumerate(((-0.14, 0.105, 0.86, RAIL, AC), (0.14, 0.092, 0.76, HULL, DK))):
        z = -0.16
        lathe(B, (x, 0.0, z), (0.0, 1.0, 0.0),
              [(0.0, 0.0), (r * 0.8, 0.0), (r, 0.03), (r, hgt - 0.10), (r * 0.62, hgt - 0.02),
               (r * 0.30, hgt), (r * 0.30, hgt + 0.02), (0.0, hgt + 0.02)], mat, seg=24, ref=(1.0, 0.0, 0.0))
        _ring(B, (x, hgt * 0.55, z), (0.0, 1.0, 0.0), r + 0.0005, r + 0.0025, -0.03, 0.03, band, seg=24, ref=(1.0, 0.0, 0.0))
        # valve and handwheel
        lathe(B, (x, hgt + 0.02, z), (0.0, 1.0, 0.0),
              [(0.014, 0.0), (0.014, 0.05), (0.020, 0.052), (0.020, 0.062), (0.0, 0.062)], RAIL, seg=12, ref=(1.0, 0.0, 0.0))
        lathe(B, (x, hgt + 0.055, z), (1.0, 0.0, 0.0),
              [(0.0, 0.0), (0.008, 0.0), (0.008, 0.045), (0.024, 0.048), (0.026, 0.056), (0.0, 0.056)], DK, seg=12)
        # strap round the shoulder, bolted to the frame
        _ring(B, (x, hgt * 0.72, z), (0.0, 1.0, 0.0), r + 0.004, r + 0.010, -0.014, 0.014, RUB, seg=24, ref=(1.0, 0.0, 0.0))
        rbox(B, x - 0.020, hgt * 0.72 - 0.020, z + r - 0.004, x + 0.020, hgt * 0.72 + 0.020, 0.0, DK, r=0.005)
    # frame: two uprights and two rails on the wall, a plinth on the deck
    for x in (-0.30, 0.30):
        rbox(B, x - 0.018, 0.0, -0.030, x + 0.018, 0.95, 0.0, DK, r=0.006)
    for y in (0.30, 0.62):
        rbox(B, -0.30, y - 0.012, -0.030, 0.30, y + 0.012, -0.004, DK, r=0.005)
    rbox(B, -0.34, 0.0, -0.32, 0.34, 0.026, 0.0, DK, r=0.008)
    return B.obj(name)


def firstaid(name):
    """A first-aid box: a drafted rounded case, a proud cross, a paddle latch,
       a hinge line. The cross is the only symbol anyone reads at a glance."""
    B = Build()
    DK, AC, RAIL, HULL = MI['KIT_DARK'], MI['KIT_ACCENT'], MI['KIT_RAIL'], MI['KIT_HULL']
    pad(B, (0.0, 0.0, 0.0), (0.0, 0.0, -1.0), 0.17, 0.125, 0.095, HULL, r=0.028, taper=0.94, up=(1.0, 0.0, 0.0))
    # lid line and hinge
    rbox(B, -0.16, 0.030, -0.100, 0.16, 0.036, -0.088, DK, r=0.002)
    rbox(B, -0.16, -0.125, -0.020, 0.16, -0.110, 0.0, RAIL, r=0.005)
    # the cross, proud
    rbox(B, -0.016, -0.055, -0.106, 0.016, 0.055, -0.094, AC, r=0.004)
    rbox(B, -0.055, -0.016, -0.106, 0.055, 0.016, -0.094, AC, r=0.004)
    # paddle latch on the lid
    recess(B, (0.0, 0.070, -0.095), (0.0, 0.0, -1.0), 0.030, 0.014, 0.010, DK, r=0.005, up=(1.0, 0.0, 0.0))
    rbox(B, -0.024, 0.062, -0.101, 0.024, 0.076, -0.094, RAIL, r=0.004)
    return B.obj(name)


def checklist(name):
    """A clipboard on a wall clip: a backing plate, a stack of sheets each a
       little off the last, a spring clip and a pen in a loop."""
    B = Build()
    DK, RAIL, HULL, RUB = MI['KIT_DARK'], MI['KIT_RAIL'], MI['KIT_HULL'], MI['KIT_RUBBER']
    pad(B, (0.0, 0.0, 0.0), (0.0, 0.0, -1.0), 0.115, 0.150, 0.006, DK, r=0.010, up=(1.0, 0.0, 0.0))
    for k in range(4):
        pad(B, (0.003 * (k - 1.5), -0.010 + 0.002 * k, -0.006 - 0.0012 * k), (0.0, 0.0, -1.0),
            0.100, 0.132, 0.0011, HULL, r=0.003, taper=1.0, up=(1.0, 0.0, 0.0))
    rbox(B, -0.050, 0.118, -0.024, 0.050, 0.150, -0.004, RAIL, r=0.006)            # clip
    rbox(B, -0.036, 0.132, -0.030, 0.036, 0.142, -0.022, RAIL, r=0.004)
    # a pen through a loop on the side
    sweep_path(B, [(0.128, -0.06, -0.006), (0.128, 0.08, -0.008)], 0.0045, DK, seg=8)
    rbox(B, 0.120, 0.000, -0.014, 0.136, 0.020, -0.002, RUB, r=0.003)
    # a wall clip behind the board
    rbox(B, -0.030, 0.150, -0.008, 0.030, 0.168, 0.0, RAIL, r=0.004)
    return B.obj(name)


def headset(name):
    """A headset on a hook: a bent band, two cups with soft pads, a boom mic
       and the cable hanging in a loop to a plug on the wall."""
    B = Build()
    DK, RAIL, RUB = MI['KIT_DARK'], MI['KIT_RAIL'], MI['KIT_RUBBER']
    # hook
    sweep_path(B, [(0.0, 0.0, 0.0), (0.0, 0.0, -0.055), (0.0, 0.018, -0.062)], 0.006, RAIL, seg=8, up=(1.0, 0.0, 0.0))
    lathe(B, (0.0, 0.0, 0.0), (0.0, 0.0, -1.0), [(0.0, 0.0), (0.016, 0.0), (0.016, 0.004), (0.0, 0.005)], DK, seg=10)
    # band: an arc hanging over the hook, in the plane of the wall
    band = []
    for k in range(15):
        a = math.pi * k / 14
        band.append((-0.075 * math.cos(a), -0.002 - 0.070 * (1 - math.sin(a)) * 0.0 + 0.0 - (0.070 * (1 - math.sin(a))), -0.055))
    band = [(-0.075 * math.cos(math.pi * k / 14), -0.070 + 0.070 * math.sin(math.pi * k / 14), -0.055) for k in range(15)]
    sweep_path(B, band, 0.007, DK, seg=8, up=(0.0, 0.0, 1.0))
    # cups hanging off the band ends
    for sx in (-1, 1):
        lathe(B, (sx * 0.075, -0.075, -0.055), (sx * 1.0, 0.0, 0.0),
              [(0.0, 0.0), (0.030, 0.0), (0.034, 0.010), (0.034, 0.022), (0.026, 0.028), (0.0, 0.028)], DK, seg=16)
        lathe(B, (sx * 0.075, -0.075, -0.055), (-sx * 1.0, 0.0, 0.0),
              [(0.0, 0.0), (0.032, 0.0), (0.032, 0.010), (0.020, 0.014), (0.0, 0.014)], RUB, seg=16)
    # boom mic off the left cup
    sweep_path(B, [(-0.095, -0.080, -0.060), (-0.115, -0.130, -0.075), (-0.090, -0.165, -0.085)], 0.004, DK, seg=8, up=(0.0, 0.0, 1.0))
    lathe(B, (-0.090, -0.165, -0.085), (0.4, -0.9, -0.2), [(0.0, 0.0), (0.008, 0.0), (0.008, 0.012), (0.0, 0.012)], RUB, seg=10)
    # cable: from the right cup down in a loop to a plug
    cab = [(0.095, -0.090, -0.055), (0.120, -0.200, -0.050), (0.090, -0.300, -0.030), (0.020, -0.330, -0.020), (0.0, -0.300, -0.010)]
    sweep_path(B, cab, 0.0035, DK, seg=8, up=(0.0, 0.0, 1.0))
    lathe(B, (0.0, -0.300, 0.0), (0.0, 0.0, -1.0), [(0.0, 0.0), (0.012, 0.0), (0.012, 0.006), (0.006, 0.010), (0.0, 0.010)], RAIL, seg=10)
    return B.obj(name)


def tape_patch(name, seed=0):
    """Velcro squares and a strip of tape: the smallest, cheapest sign of use,
       and the one that scatters best. Three squares at three angles and a
       torn strip, none of them square to the panel."""
    B = Build()
    DK, AC, HULL = MI['KIT_DARK'], MI['KIT_ACCENT'], MI['KIT_HULL']
    rnd = random.Random(101 + seed)
    for k in range(3):
        x = -0.10 + 0.10 * k + 0.02 * (rnd.random() - 0.5)
        y = 0.02 * (rnd.random() - 0.5) + (0.03 if k == 1 else 0.0)
        a = (rnd.random() - 0.5) * 0.35
        u = (math.cos(a), math.sin(a), 0.0)
        pad(B, (x, y, 0.0), (0.0, 0.0, -1.0), 0.024, 0.024, 0.0035, DK, r=0.004, taper=0.96, up=u)
    a = (rnd.random() - 0.5) * 0.25
    pad(B, (0.04, -0.065, 0.0), (0.0, 0.0, -1.0), 0.085, 0.014, 0.0015, AC if seed % 2 else HULL,
        r=0.003, taper=1.0, up=(math.cos(a), math.sin(a), 0.0))
    return B.obj(name)


def placard(name, w=0.22, h=0.075, seed=0):
    """A data plate: a drafted pad with a sunk legend band and a hex screw at
       each corner. What it says is unreadable at any distance the player
       stands at; what it does is put a machined rectangle with fasteners on
       a wall that was one flat colour."""
    B = Build()
    DK, RAIL, HULL, AC = MI['KIT_DARK'], MI['KIT_RAIL'], MI['KIT_HULL'], MI['KIT_ACCENT']
    hw, hh = w / 2, h / 2
    pad(B, (0.0, 0.0, 0.0), (0.0, 0.0, -1.0), hw, hh, 0.006, HULL if seed % 2 == 0 else DK, r=0.008, taper=0.94, up=(1.0, 0.0, 0.0))
    recess(B, (0.0, hh * 0.15, -0.006), (0.0, 0.0, -1.0), hw - 0.03, hh * 0.42, 0.002, DK if seed % 2 == 0 else HULL,
           r=0.003, up=(1.0, 0.0, 0.0))
    if seed % 3 == 0:
        rbox(B, -hw + 0.02, -hh + 0.010, -0.0075, hw - 0.02, -hh + 0.020, -0.006, AC, r=0.001)
    for sx in (-1, 1):
        for sy in (-1, 1):
            lathe(B, (sx * (hw - 0.012), sy * (hh - 0.012), -0.006), (0.0, 0.0, -1.0),
                  [(0.0, 0.0), (0.0045, 0.0), (0.0045, 0.002), (0.0, 0.003)], RAIL, seg=6)
    return B.obj(name)


def conduit_box(name):
    """A junction box with glands and two conduits leaving it, one bending
       up the wall. The thing a cable run terminates in."""
    B = Build()
    DK, RAIL = MI['KIT_DARK'], MI['KIT_RAIL']
    rbox(B, -0.085, -0.065, -0.062, 0.085, 0.065, 0.0, DK, r=0.012)
    rbox(B, -0.075, -0.055, -0.070, 0.075, 0.055, -0.060, DK, r=0.008)      # lid
    for (x, y) in ((-0.055, 0.040), (0.055, 0.040), (-0.055, -0.040), (0.055, -0.040)):
        lathe(B, (x, y, -0.070), (0.0, 0.0, -1.0), [(0.0, 0.0), (0.006, 0.0), (0.006, 0.003), (0.0, 0.004)], RAIL, seg=6)
    # glands and conduits
    lathe(B, (0.085, 0.0, -0.031), (1.0, 0.0, 0.0), [(0.0, 0.0), (0.024, 0.0), (0.024, 0.016), (0.016, 0.018), (0.016, 0.030)], RAIL, seg=12)
    sweep_path(B, [(0.115, 0.0, -0.031), (0.30, 0.0, -0.031)], 0.014, DK, seg=10)
    lathe(B, (-0.085, 0.020, -0.031), (-1.0, 0.0, 0.0), [(0.0, 0.0), (0.020, 0.0), (0.020, 0.014), (0.012, 0.016), (0.012, 0.026)], RAIL, seg=12)
    bend = [(-0.111, 0.020, -0.031), (-0.150, 0.020, -0.031), (-0.180, 0.035, -0.031), (-0.195, 0.070, -0.031), (-0.198, 0.26, -0.031)]
    sweep_path(B, bend, 0.011, DK, seg=10, up=(0.0, 0.0, 1.0))
    rbox(B, -0.212, 0.19, -0.044, -0.184, 0.21, 0.0, DK, r=0.004)              # a clip holding the riser
    return B.obj(name)


def hook_rag(name):
    """A row of three hooks with a rag hanging off one and a lanyard off
       another. Soft, asymmetric, and clearly somebody's."""
    B = Build()
    DK, RAIL, SEAT, RUB = MI['KIT_DARK'], MI['KIT_RAIL'], MI['KIT_SEAT'], MI['KIT_RUBBER']
    rbox(B, -0.17, -0.014, -0.012, 0.17, 0.014, 0.0, DK, r=0.006)
    for x in (-0.11, 0.0, 0.11):
        sweep_path(B, [(x, 0.0, 0.0), (x, 0.0, -0.045), (x, 0.022, -0.052)], 0.006, RAIL, seg=8, up=(1.0, 0.0, 0.0))
    # the rag: a tapered soft form draped over the middle hook
    st = []
    for (t, sw, sd) in ((0.0, 0.020, 0.030), (0.06, 0.055, 0.032), (0.18, 0.070, 0.030), (0.30, 0.062, 0.024), (0.36, 0.040, 0.016)):
        st.append(sect(0.0 + 0.008 * math.sin(t * 20), 0.020 - t, -0.052 + 0.004 * math.sin(t * 15), sw, sd, 2.6, 14))
    loft2(B, st, SEAT)
    # lanyard off the right hook, with a key tag
    sweep_path(B, [(0.11, 0.015, -0.050), (0.13, -0.10, -0.040), (0.12, -0.20, -0.030)], 0.003, RUB, seg=6, up=(0.0, 0.0, 1.0))
    pad(B, (0.12, -0.225, -0.030), (0.0, 0.0, -1.0), 0.014, 0.022, 0.003, DK, r=0.004, up=(1.0, 0.0, 0.0))
    return B.obj(name)



def cable_tray(name, L=3.0, n=7, seed=0):
    """A wall-mounted cable tray: a slotted back plate and a bottom flange
       carrying a loose bundle of six to eight cables of different gauges and
       jackets, strapped every half metre. This is what breaks a long flat
       wall at every scale the eye stops on -- the plate at a metre, the
       bundle at arm's length, the individual jackets up close."""
    B = Build()
    DK, AC, RAIL, RUB, HULL = MI['KIT_DARK'], MI['KIT_ACCENT'], MI['KIT_RAIL'], MI['KIT_RUBBER'], MI['KIT_HULL']
    rnd = random.Random(53 + seed)
    rbox(B, -L / 2, -0.090, -0.020, L / 2, 0.090, 0.0, DK, r=0.006)              # back plate
    rbox(B, -L / 2, -0.098, -0.118, L / 2, -0.080, -0.012, DK, r=0.004)          # bottom flange
    for sx in (-1, 1):                                                          # end caps
        rbox(B, sx * L / 2 - 0.010, -0.098, -0.118, sx * L / 2 + 0.010, 0.090, -0.004, DK, r=0.004)
    # slots in the plate, a row of sunk ovals
    x = -L / 2 + 0.12
    while x < L / 2 - 0.10:
        recess(B, (x, 0.055, -0.020), (0.0, 0.0, -1.0), 0.030, 0.008, 0.006, RUB, r=0.007, up=(1.0, 0.0, 0.0))
        x += 0.24
    N = max(10, int(L / 0.08))
    mats = (DK, RUB, AC, HULL, DK, RAIL, RUB, DK)
    for k in range(n):
        r = 0.006 + 0.011 * rnd.random()
        layer = k % 2
        yk = -0.060 + 0.120 * (k / max(1, n - 1)) + 0.006 * (rnd.random() - 0.5)
        zk = -0.040 - 0.030 * layer - 0.010 * rnd.random()
        ph = rnd.random() * 6.28
        pts = []
        for i in range(N + 1):
            xx = -L / 2 + 0.01 + (L - 0.02) * i / N
            sag = 0.009 * abs(math.sin(math.pi * (xx + L / 2) / 0.45)) ** 1.5
            pts.append((xx, yk - sag + 0.004 * math.sin(xx * 4.3 + ph), zk + 0.004 * math.sin(xx * 6.1 + ph)))
        sweep_path(B, pts, r, mats[k % len(mats)], seg=9)
    # straps over the bundle, buckled
    x = -L / 2 + 0.22
    while x < L / 2 - 0.10:
        rbox(B, x - 0.012, -0.082, -0.112, x + 0.012, 0.078, -0.098, RUB, r=0.003)
        rbox(B, x - 0.016, 0.030, -0.118, x + 0.016, 0.052, -0.104, RAIL, r=0.003)
        x += 0.45 + 0.06 * (rnd.random() - 0.5)
    # a tag and a bit of tape
    pad(B, (-L / 2 + L * 0.3, -0.050, -0.100), (0.0, 0.0, -1.0), 0.020, 0.012, 0.002, HULL, r=0.003, up=(1.0, 0.0, 0.0))
    return B.obj(name)


def duct(name, L=2.0):
    """A rounded-rectangle air duct hung from the ceiling: flanged joints,
       hanger straps, an inspection hatch and a slatted diffuser on the
       underside. A ceiling with visible services stops being a lid."""
    B = Build()
    DK, RAIL, HULL, AC = MI['KIT_DARK'], MI['KIT_RAIL'], MI['KIT_HULL'], MI['KIT_ACCENT']
    W, Hh = 0.17, 0.11
    sec = rrect(W, Hh, 0.045, 4)
    sweep_profile(B, [(-L / 2, 0.0, 0.0), (L / 2, 0.0, 0.0)], [sec, sec], RAIL, up=(0.0, 1.0, 0.0))
    fl = rrect(W + 0.016, Hh + 0.016, 0.055, 4)
    x = -L / 2 + 0.02
    while x <= L / 2 - 0.01:
        sweep_profile(B, [(x - 0.014, 0.0, 0.0), (x + 0.014, 0.0, 0.0)], [fl, fl], DK, up=(0.0, 1.0, 0.0))
        for a in (0.6, 2.5, 3.7, 5.6):
            lathe(B, (x, math.sin(a) * (Hh + 0.012), -math.cos(a) * (W + 0.012)), (1.0, 0.0, 0.0),
                  [(0.0, -0.020), (0.005, -0.020), (0.005, 0.020), (0.0, 0.020)], RAIL, seg=6)
        x += 0.66
    # hangers up to the deckhead
    for x in (-L * 0.30, L * 0.30):
        rbox(B, x - 0.014, Hh - 0.01, -0.012, x + 0.014, 0.19, 0.012, DK, r=0.004)
        rbox(B, x - 0.030, 0.185, -0.030, x + 0.030, 0.195, 0.030, DK, r=0.003)
    # diffuser on the underside, slats inside a sunk frame
    recess(B, (0.0, -Hh, 0.0), (0.0, -1.0, 0.0), 0.26, 0.10, 0.014, DK, r=0.012, up=(1.0, 0.0, 0.0))
    for k in range(6):
        z = -0.075 + 0.030 * k
        rbox(B, -0.235, -Hh - 0.013, z - 0.004, 0.235, -Hh - 0.002, z + 0.004, RAIL, r=0.002)
    # inspection hatch on one side with two quarter-turn fasteners
    pad(B, (L * 0.12, 0.01, -W), (0.0, 0.0, -1.0), 0.085, 0.055, 0.008, DK, r=0.012, up=(1.0, 0.0, 0.0))
    for sx in (-1, 1):
        lathe(B, (L * 0.12 + sx * 0.065, 0.01, -W - 0.008), (0.0, 0.0, -1.0),
              [(0.0, 0.0), (0.007, 0.0), (0.007, 0.003), (0.0, 0.004)], RAIL, seg=8)
    rbox(B, L * 0.12 - 0.05, -0.02, -W - 0.009, L * 0.12 + 0.05, -0.012, -W - 0.008, AC, r=0.001)
    return B.obj(name)


def grate(name, L=0.92, W=0.90):
    """A floor grating panel: a frame with a field of rounded bars and three
       cross members, bolted at the corners. Laid down the centre lane over
       the deck plate, so the floor has relief you can see and a second
       material where before it had one."""
    B = Build()
    DK, RAIL = MI['KIT_DARK'], MI['KIT_RAIL']
    hl, hw = L / 2, W / 2
    T = 0.032
    for (x0, z0, x1, z1) in ((-hl, -hw, hl, -hw + 0.03), (-hl, hw - 0.03, hl, hw),
                             (-hl, -hw, -hl + 0.03, hw), (hl - 0.03, -hw, hl, hw)):
        rbox(B, x0, 0.0, z0, x1, T, z1, DK, r=0.006)
    n = int((W - 0.06) / 0.046)
    for i in range(n):
        z = -hw + 0.03 + (W - 0.06) * (i + 0.5) / n
        rbox(B, -hl + 0.03, 0.010, z - 0.0045, hl - 0.03, T - 0.002, z + 0.0045, RAIL, r=0.003)
    for x in (-hl * 0.5, 0.0, hl * 0.5):
        rbox(B, x - 0.006, 0.006, -hw + 0.03, x + 0.006, T - 0.008, hw - 0.03, DK, r=0.002)
    for sx in (-1, 1):
        for sz in (-1, 1):
            lathe(B, (sx * (hl - 0.015), T, sz * (hw - 0.015)), (0.0, 1.0, 0.0),
                  [(0.0, 0.0), (0.006, 0.0), (0.006, 0.003), (0.0, 0.004)], RAIL, seg=6, ref=(1.0, 0.0, 0.0))
    return B.obj(name)


def rack(name, w=0.90, hgt=1.62, d=0.40):
    """A floor-standing equipment rack: a lofted carcass, five drawer modules
       with handles, indicator lamps, vent slots and a knob or two, a cable
       loom up one cheek into a conduit, a hazard stripe on the top rail.
       The one large object the habitat had nothing like."""
    B = Build()
    DK, AC, RAIL, RUB, HULL = MI['KIT_DARK'], MI['KIT_ACCENT'], MI['KIT_RAIL'], MI['KIT_RUBBER'], MI['KIT_HULL']
    hw, hd = w / 2, d / 2
    st = []
    for (y, sw, sd, k) in ((0.06, hw, hd, 6.0), (0.10, hw, hd, 5.5), (hgt - 0.06, hw, hd, 5.5),
                           (hgt, hw - 0.010, hd - 0.008, 4.5)):
        st.append(sect(0.0, y, -hd, sw, sd, k, 20))
    loft2(B, st, DK)
    st = [sect(0.0, y, -hd, hw - 0.02, hd - 0.02, 5.0, 16) for y in (0.0, 0.06)]
    loft2(B, st, RUB)
    zf = -d
    ymod = 0.16
    for m in range(5):
        yc = ymod + 0.13 + m * 0.27
        mat = (HULL, DK, HULL, HULL, DK)[m]
        pad(B, (0.0, yc, zf), (0.0, 0.0, -1.0), hw - 0.05, 0.115, 0.030, mat, r=0.014, taper=0.95, up=(1.0, 0.0, 0.0))
        zf2 = zf - 0.030
        for sx in (-1, 1):                                          # handles
            x = sx * (hw - 0.12)
            sweep_path(B, [(x, yc - 0.055, zf2), (x, yc - 0.055, zf2 - 0.030), (x, yc + 0.055, zf2 - 0.030),
                           (x, yc + 0.055, zf2)], 0.0055, RAIL, seg=8, up=(1.0, 0.0, 0.0))
        for k in range(4):                                          # lamps
            pad(B, (-0.16 + k * 0.030, yc + 0.070, zf2), (0.0, 0.0, -1.0), 0.006, 0.006, 0.003,
                AC if (k + m) % 3 == 0 else RAIL, r=0.002, up=(1.0, 0.0, 0.0))
        for k in range(6):                                          # vent slots
            recess(B, (0.10 + k * 0.032, yc + 0.06, zf2), (0.0, 0.0, -1.0), 0.006, 0.030, 0.008, RUB, r=0.004, up=(1.0, 0.0, 0.0))
        if m in (1, 3):
            lathe(B, (-0.02, yc - 0.03, zf2), (0.0, 0.0, -1.0),
                  [(0.0, 0.0), (0.022, 0.0), (0.022, 0.014), (0.016, 0.018), (0.0, 0.018)], DK, seg=14)
            rbox(B, -0.022, yc - 0.03 + 0.008, zf2 - 0.019, -0.018, yc - 0.03 + 0.020, zf2 - 0.016, HULL, r=0.001)
        if m == 2:
            pad(B, (0.02, yc - 0.03, zf2), (0.0, 0.0, -1.0), 0.075, 0.040, 0.004, RUB, r=0.004, up=(1.0, 0.0, 0.0))
        pad(B, (-0.30, yc - 0.075, zf2), (0.0, 0.0, -1.0), 0.045, 0.010, 0.002, HULL if mat is DK else DK,
            r=0.002, up=(1.0, 0.0, 0.0))
    # top rail with a hazard stripe
    for k in range(10):
        pad(B, (-0.32 + k * 0.07, hgt - 0.03, zf), (0.0, 0.0, -1.0), 0.032, 0.020, 0.002, AC if k % 2 else DK,
            r=0.002, taper=1.0, up=(1.0, 0.0, 0.0))
    # a loom up the port cheek into a conduit through the top
    for k in range(3):
        x = -hw - 0.012 - k * 0.012
        sweep_path(B, [(x, 0.30 + k * 0.1, -hd + 0.10 - k * 0.02), (x, hgt * 0.55, -hd + 0.05),
                       (x - 0.02, hgt - 0.04, -hd), (x - 0.02, hgt + 0.06, -hd + 0.02)], 0.006 + 0.002 * k,
                   (DK, RUB, AC)[k], seg=8, up=(0.0, 0.0, 1.0))
    lathe(B, (-hw - 0.030, hgt + 0.06, -hd + 0.02), (0.0, 1.0, 0.0),
          [(0.030, 0.0), (0.030, 0.030), (0.020, 0.034), (0.020, 0.10), (0.0, 0.10)], DK, seg=12, ref=(1.0, 0.0, 0.0))
    return B.obj(name)


def breaker_panel(name):
    """A breaker panel with its door standing open: a drafted case, a sunk
       field of toggles at random states with a label strip beside each,
       hinge barrels and a leaf hanging out at seventy degrees."""
    B = Build()
    DK, AC, RAIL, RUB, HULL = MI['KIT_DARK'], MI['KIT_ACCENT'], MI['KIT_RAIL'], MI['KIT_RUBBER'], MI['KIT_HULL']
    rnd = random.Random(9)
    pad(B, (0.0, 0.0, 0.0), (0.0, 0.0, -1.0), 0.25, 0.35, 0.060, HULL, r=0.020, taper=0.96, up=(1.0, 0.0, 0.0))
    recess(B, (0.0, 0.0, -0.060), (0.0, 0.0, -1.0), 0.215, 0.315, 0.014, DK, r=0.010, up=(1.0, 0.0, 0.0))
    for c in range(3):
        for r in range(8):
            x = -0.14 + c * 0.14; y = -0.26 + r * 0.074
            up = rnd.random() > 0.3
            lathe(B, (x - 0.045, y, -0.046), (0.0, 0.0, -1.0),
                  [(0.0, 0.0), (0.011, 0.0), (0.011, 0.006), (0.006, 0.008), (0.006, 0.020), (0.0, 0.022)], RAIL, seg=10)
            rbox(B, x - 0.049, y + (0.004 if up else -0.016), -0.075, x - 0.041, y + (0.016 if up else -0.004), -0.066, RUB, r=0.002)
            pad(B, (x + 0.020, y, -0.046), (0.0, 0.0, -1.0), 0.032, 0.010, 0.002, HULL, r=0.002, taper=1.0, up=(1.0, 0.0, 0.0))
            if rnd.random() > 0.8:
                pad(B, (x + 0.020, y + 0.022, -0.046), (0.0, 0.0, -1.0), 0.020, 0.005, 0.002, AC, r=0.001, taper=1.0, up=(1.0, 0.0, 0.0))
    # hinge barrels and the open door
    for y in (-0.26, 0.0, 0.26):
        cyl_y(B, -0.256, -0.066, y - 0.035, y + 0.035, 0.009, RAIL, 10, taper=1.0)
    a = math.radians(70)
    n = (-math.sin(a), 0.0, -math.cos(a)); u = (math.cos(a), 0.0, -math.sin(a))
    ctr = (-0.256 + u[0] * 0.25, 0.0, -0.066 + u[2] * 0.25)
    pad(B, ctr, n, 0.245, 0.345, 0.012, HULL, r=0.020, taper=0.97, up=u)
    ctr2 = (ctr[0] + n[0] * 0.012, 0.05, ctr[2] + n[2] * 0.012)
    pad(B, ctr2, n, 0.12, 0.08, 0.002, DK, r=0.004, taper=1.0, up=u)
    return B.obj(name)


def hazard(name, L=0.70, h=0.06):
    """A hazard stripe: alternating pads. Where a crew would paint one."""
    B = Build()
    DK, AC = MI['KIT_DARK'], MI['KIT_ACCENT']
    n = int(L / 0.07)
    for k in range(n):
        x = -L / 2 + 0.035 + k * 0.07
        pad(B, (x, 0.0, 0.0), (0.0, 0.0, -1.0), 0.0345, h / 2, 0.0025, AC if k % 2 else DK,
            r=0.002, taper=1.0, up=(1.0, 0.0, 0.0))
    return B.obj(name)


def cp_loom(name='cp_loom'):
    """Cable looms down both sides of the flight deck roof, beside the
       overhead console, following the roof line as it drops toward the nose.
       Authored in absolute cockpit coordinates like the cp_* pieces, because
       a straight run cannot follow a sloping roof. Four cables a side with
       clamps and tape, a junction box at the aft end, a drop to each side
       console. This is what the pilot sees when they look up."""
    B = Build()
    DK, AC, RAIL, RUB, HULL = MI['KIT_DARK'], MI['KIT_ACCENT'], MI['KIT_RAIL'], MI['KIT_RUBBER'], MI['KIT_HULL']
    rnd = random.Random(77)
    Z0, Z1 = -4.55, -6.05
    for sx in (-1, 1):
        X = sx * 1.14
        def roof(z, dy=0.0):
            return nose_at(z)[1] - 0.115 + dy
        for k in range(4):
            r = 0.007 + 0.006 * (k % 2) + 0.003 * rnd.random()
            dx = (k - 1.5) * 0.024 * sx
            dy = -0.01 * (k % 2)
            ph = rnd.random() * 6.28
            pts = []
            N = 22
            for i in range(N + 1):
                z = Z0 + (Z1 - Z0) * i / N
                sag = 0.008 * abs(math.sin(math.pi * (z - Z0) / 0.5)) ** 1.5
                pts.append((X + dx + 0.003 * math.sin(z * 7.0 + ph), roof(z, dy) - sag - 0.004 * math.sin(z * 5.0 + ph), z))
            sweep_path(B, pts, r, (DK, RUB, AC, DK)[k], seg=9, up=(1.0, 0.0, 0.0))
        # clamps: a saddle over the bundle on a cast foot up to the roof
        z = Z0 + 0.12
        while z > Z1 + 0.05:
            y = roof(z)
            rbox(B, X - 0.052, y - 0.022, z - 0.014, X + 0.052, y + 0.022, z + 0.014, RAIL, r=0.006)
            rbox(B, X - 0.014, y + 0.02, z - 0.016, X + 0.014, y + 0.115, z + 0.016, DK, r=0.005)
            z -= 0.50 + 0.05 * (rnd.random() - 0.5)
        # tape wraps
        for k in range(3):
            zt = Z0 - 0.2 - 1.1 * rnd.random()
            _ring(B, (X, roof(zt) - 0.004, zt), (0.0, 0.0, 1.0), 0.036, 0.040, -0.012, 0.012, AC if k == 0 else DK, seg=12, ref=(1.0, 0.0, 0.0))
        # junction box at the aft end, glands toward the loom
        yb = roof(Z0 + 0.10)
        rbox(B, X - 0.07, yb - 0.05, Z0 + 0.02, X + 0.07, yb + 0.05, Z0 + 0.16, DK, r=0.010)
        for xx in (X - 0.03, X + 0.03):
            lathe(B, (xx, yb, Z0 + 0.02), (0.0, 0.0, -1.0), [(0.0, 0.0), (0.016, 0.0), (0.016, 0.014), (0.010, 0.016), (0.010, 0.026)], RAIL, seg=10)
        # a drop off the loom down toward the side console
        zd = -5.35
        yd = roof(zd)
        drop = [(X, yd - 0.02, zd), (X + sx * 0.25, yd - 0.30, zd - 0.04), (X + sx * 0.55, yd - 0.95, zd - 0.10), (X + sx * 0.62, yd - 1.25, zd - 0.12)]
        sweep_path(B, drop, 0.009, RUB, seg=9, up=(0.0, 0.0, 1.0))
        _ring(B, (X + sx * 0.25, yd - 0.30, zd - 0.04), (sx * 0.5, -1.0, -0.1), 0.010, 0.013, -0.012, 0.012, AC, seg=10)
    return B.obj(name)


DRESSING_MASTERS = {
    'cp_loom': lambda: cp_loom('cp_loom'),
    'cable_a': lambda: cable_run('cable_a', 2.0, 3, False, 0),
    'cable_b': lambda: cable_run('cable_b', 1.4, 2, True, 1),
    'cable_c': lambda: cable_run('cable_c', 1.6, 4, False, 2),
    'tray_l': lambda: cable_tray('tray_l', 3.8, 8, 0),
    'tray_m': lambda: cable_tray('tray_m', 3.0, 7, 1),
    'tray_s': lambda: cable_tray('tray_s', 2.2, 6, 2),
    'tray_xs': lambda: cable_tray('tray_xs', 1.2, 5, 3),
    'duct': lambda: duct('duct', 2.0),
    'grate_h': lambda: grate('grate_h', 0.92, 0.90),
    'grate_c': lambda: grate('grate_c', 0.86, 0.68),
    'rack': lambda: rack('rack'),
    'breaker_panel': lambda: breaker_panel('breaker_panel'),
    'hazard': lambda: hazard('hazard', 0.70, 0.06),
    'flex_hose': lambda: flex_hose('flex_hose', 0.9),
    'handrail': lambda: handrail('handrail', 0.62),
    'softbag': lambda: softbag('softbag', 0.42, 0.30, 0.18, False, 0),
    'softbag_h': lambda: softbag('softbag_h', 0.36, 0.26, 0.15, True, 1),
    'blanket': lambda: blanket('blanket', 0.60, 0.45, 5, 4, 0, foil=True),
    'blanket_b': lambda: blanket('blanket_b', 0.46, 0.60, 4, 5, 1),
    'extinguisher': lambda: extinguisher('extinguisher'),
    'bottle_rack': lambda: bottle_rack('bottle_rack'),
    'firstaid': lambda: firstaid('firstaid'),
    'checklist': lambda: checklist('checklist'),
    'headset': lambda: headset('headset'),
    'tape_a': lambda: tape_patch('tape_a', 0),
    'tape_b': lambda: tape_patch('tape_b', 1),
    'placard_a': lambda: placard('placard_a', 0.22, 0.075, 0),
    'placard_b': lambda: placard('placard_b', 0.16, 0.10, 1),
    'conduit_box': lambda: conduit_box('conduit_box'),
    'hook_rag': lambda: hook_rag('hook_rag'),
}

# Placements, shared with src/ship/Interior.js by being the same numbers:
# (master, x, y, z, ry). HW/CHW/DECK_Y come from 50_assemble.py's constants.
def dressing_placements(HW, CHW, DECK_Y):
    P = math.pi / 2
    PI = math.pi
    out = [
        # ---- corridor, starboard wall
        ('tray_l', CHW - 0.03, 1.85, -1.40, P),
        ('conduit_box', CHW - 0.03, 1.50, -1.30, P),
        ('handrail', CHW - 0.03, 1.02, -1.30, P),
        ('extinguisher', CHW - 0.03, 0.95, -0.55, P),
        ('checklist', CHW - 0.03, 1.30, -2.10, P),
        ('hook_rag', CHW - 0.03, 1.55, -0.25, P),
        ('blanket_b', CHW - 0.03, 1.40, 0.25, P),
        ('tape_a', CHW - 0.03, 1.25, -1.75, P),
        ('placard_a', CHW - 0.03, 1.62, -2.62, P),
        # ---- corridor, port wall
        ('tray_l', -CHW + 0.03, 1.85, -1.40, -P),
        ('conduit_box', -CHW + 0.03, 1.50, 0.10, -P),
        ('handrail', -CHW + 0.03, 1.02, -1.55, -P),
        ('firstaid', -CHW + 0.03, 1.40, -1.75, -P),
        ('breaker_panel', -CHW + 0.03, 1.25, -0.85, -P),
        ('blanket', -CHW + 0.03, 1.72, -3.00, -P),
        ('tape_b', -CHW + 0.03, 0.75, -1.20, -P),
        ('placard_b', -CHW + 0.03, 1.72, -2.30, -P),
        # ---- corridor floor gratings and bulkhead hazard bands
        ('grate_c', 0.0, DECK_Y, -2.78, P), ('grate_c', 0.0, DECK_Y, -1.88, P),
        ('grate_c', 0.0, DECK_Y, -0.98, P), ('grate_c', 0.0, DECK_Y, -0.08, P),
        ('hazard', 0.0, 2.47, 0.405, 0.0), ('hazard', 0.0, 2.47, 0.795, PI), ('hazard', 0.0, 2.47, -3.205, PI),
        # ---- habitat, starboard wall
        ('tray_m', HW - 0.03, 1.95, 2.20, P), ('tray_s', HW - 0.03, 1.95, 5.95, P),
        ('handrail', HW - 0.03, 0.92, 2.62, P), ('handrail', HW - 0.03, 0.92, 5.30, P),
        ('flex_hose', HW - 0.03, 0.55, 3.20, P),
        ('blanket', HW - 0.03, 1.62, 1.62, P), ('blanket_b', HW - 0.03, 1.55, 3.40, P),
        ('blanket', HW - 0.03, 1.60, 6.75, P),
        ('softbag_h', HW - 0.03, 0.85, 6.60, P),
        ('tape_a', HW - 0.03, 1.10, 2.30, P),
        ('placard_a', HW - 0.03, 1.98, 4.30, P),
        ('checklist', HW - 0.03, 1.05, 3.45, P),
        ('conduit_box', HW - 0.03, 1.55, 4.98, P),
        # ---- habitat, port wall
        ('rack', -HW + 0.03, DECK_Y, 2.15, -P),
        ('tray_m', -HW + 0.03, 1.95, 4.55, -P), ('tray_xs', -HW + 0.03, 1.95, 1.90, -P),
        ('blanket', -HW + 0.03, 1.70, 3.75, -P), ('blanket', -HW + 0.03, 1.70, 4.60, -P),
        ('blanket', -HW + 0.03, 1.70, 5.88, -P),
        ('placard_b', -HW + 0.03, 1.98, 3.30, -P), ('placard_a', -HW + 0.03, 1.98, 5.02, -P),
        ('headset', -HW + 0.03, 1.55, 2.72, -P),
        ('tape_b', -HW + 0.17 + 0.15, 1.05, 3.30, -P), ('tape_a', -HW + 0.17 + 0.15, 0.60, 5.88, -P),
        # ---- habitat, floor and ceiling
        ('bottle_rack', -HW + 0.33, DECK_Y, 6.62, -P),
        ('softbag', 1.15, DECK_Y, 2.55, 0.40),
        ('softbag', -1.35, DECK_Y, 6.85, -0.60),
    ]
    # ---- flight deck: looms along the roof, a cross duct over the entry,
    #      foil on the side walls, a handrail each side, placards, tape
    out += [
        ('cp_loom', 0.0, 0.0, 0.0, 0.0),
        ('headset', 1.0, 2.30, -5.00, -P), ('checklist', -1.0, 2.20, -5.30, P),
        ('duct', 0.0, 2.36, -3.90, 0.0),
        ('cable_c', 1.05, 2.42, -4.35, P), ('cable_c', -1.05, 2.42, -4.35, -P),
        ('blanket', 1.99, 1.55, -4.00, P), ('blanket', -1.99, 1.55, -4.00, -P),
        ('handrail', 1.93, 1.35, -4.30, P), ('handrail', -1.93, 1.35, -4.30, -P),
        ('placard_a', 1.99, 1.90, -3.75, P), ('placard_b', -1.99, 1.90, -3.75, -P),
        ('tape_b', 1.99, 1.20, -3.70, P), ('tape_a', -1.99, 1.20, -3.70, -P),
        ('hazard', 0.0, 2.47, -3.595, 0.0),
    ]
    for z in (1.15, 2.10, 3.05, 4.00, 4.95, 5.90):
        out.append(('grate_h', 0.0, DECK_Y, z, P))
    for z in (1.75, 3.75, 5.75):
        out.append(('duct', 0.95, 2.36, z, P)); out.append(('duct', -0.95, 2.36, z, P))
    return out
