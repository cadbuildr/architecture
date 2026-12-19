"""ISO shipping containers as building modules.

``ContainerShell("1CC")`` is one ISO 668 box: ISO 1161 corner castings at
the S x P spacing, corner posts and rails, corrugated side and end walls,
a plywood floor, a roof sheet and the double end doors. Openings are cut
through the corrugated walls, capped at 50 % of each wall's length and
framed in steel hollow sections whose area replaces the steel removed
(IBC 3115 simplified method, Florida text [S35]).

Blocks for container buildings, composed by the project that owns the
arrangement: ``stack_origin`` (side by side and casting on casting),
``build_shell`` (one box with framed openings), ``line_shell`` /
``fill_openings`` / ``furnish`` (fit-out inside a placed box),
``pier_foundation`` / ``grade_pad`` and ``mono_roof``. The fit-out items
and ``ExteriorStair`` are in ``fitout``.

Frame: the box's floor centre at the origin (underside z = 0), length
along X, the doors on the east end (+X), south = the -Y long side.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

from cadbuildr.foundation import Assembly, Extrusion, Part, Sketch
from cadbuildr.foundation.library import OneOf, assembly

from . import standards as std
from .codes import Finding
from .elements import ArchitectureError, box, face, polygon


class ContainerError(ArchitectureError):
    """An opening or layout an ISO container shell cannot take."""


@dataclass(frozen=True)
class ContainerSize:
    """ISO 668 external size and corner-fitting centre spacing (mm)."""

    code: str
    name: str
    length: float
    width: float
    height: float
    s: float  # casting centre spacing along the length (ISO 668 Annex A)
    p: float  # across the width
    min_door_height: float  # ISO 668 minimum door-opening height

    @property
    def internal_height_min(self) -> float:
        """ISO 668 minimum internal height: external - 241 [S20]."""
        return self.height - 241.0


# ISO 668 Table 2 + Annex A [S20][S21][S22][S23][S29]; door heights
# HC 2566, 8'6" 2261, 8' 2134 [S20]
ISO_668: Dict[str, ContainerSize] = {
    "1D": ContainerSize("1D", "10 ft", 2991.0, 2438.0, 2438.0, 2787.0, 2259.0, 2134.0),
    "1CC": ContainerSize("1CC", "20 ft", 6058.0, 2438.0, 2591.0, 5853.0, 2259.0, 2261.0),
    "1AA": ContainerSize("1AA", "40 ft", 12192.0, 2438.0, 2591.0, 11985.0, 2259.0, 2261.0),
    "1AAA": ContainerSize("1AAA", "40 ft high cube", 12192.0, 2438.0, 2896.0, 11985.0, 2259.0, 2566.0),
    "1EEE": ContainerSize("1EEE", "45 ft high cube", 13716.0, 2438.0, 2896.0, 13509.0, 2259.0, 2566.0),
}  # fmt: skip
ISO_SIZES = tuple(ISO_668)
ISO_MIN_INTERNAL_WIDTH = 2330.0  # [S20]
ISO_MIN_DOOR_WIDTH = 2286.0  # [S20]

# ISO 1161 corner fitting: 178 x 162 x 118 overall [S28]; top aperture
# 124 x 63.5, centre 101.5 from the end face and 89 from the side face,
# top plate 28.5 [S27]
CASTING = (178.0, 162.0, 118.0)
TOP_APERTURE = (124.0, 63.5)
TOP_APERTURE_CENTRE = (101.5, 89.0)
TOP_PLATE = 28.5


# Corrugated wall profile of one maker's 40 ft HC spec: 2.0 mm sheet,
# 209 pitch, 20 deep, 91 faces, 13.5 slopes [S136]. Profiles vary by maker
# (36 deep at 278 is another [S137]): pass ``Corrugation(...)``.
@dataclass(frozen=True)
class Corrugation:
    pitch: float = 209.0
    depth: float = 20.0
    face: float = 91.0
    slope: float = 13.5
    sheet: float = 2.0
    source: str = "[S136]"

    def __post_init__(self):
        if abs(2 * self.face + 2 * self.slope - self.pitch) > 0.5:
            raise ContainerError(
                f"corrugation: 2 x face + 2 x slope = {2 * self.face + 2 * self.slope:g} "
                f"must equal the pitch {self.pitch:g}"
            )

    @property
    def developed(self) -> float:
        """Sheet length per unit wall length (derived)."""
        s = math.hypot(self.slope, self.depth)
        return (2 * self.face + 2 * s) / self.pitch


SIDE_WALL = Corrugation()
FLOOR_PLY = 28.0  # 1-1/8 in hardwood ply on cross members [S30][S31]
# Corner posts / rails: their sections have no published source. Drawn square,
# as deep as the ISO door opening allows: (2438 - 2286) / 2 = 76 (derived).
POST = (2438.0 - ISO_MIN_DOOR_WIDTH) / 2
RAIL_HEIGHT = CASTING[2]  # rails drawn at the casting height (section unknown)
OPENING_MAX_FRACTION = 0.5  # <= 50 % of any wall's length [S35]
SHEAR_SEGMENT_MIN = 4 * 304.8  # segments < 4 ft do not count [S35]
WALLS = ("south", "north", "west", "east")
CASTING_COLOR = "#6b6b6b"
FLOOR_COLOR = "#8a6a45"


@dataclass(frozen=True)
class ContainerOpening:
    """A clear opening in a container wall.

    ``offset``: centre along the wall from its left end seen from outside;
    ``sill``: above the floor top. ``kind`` is for the plan / labels.
    ``openable``: share of a window's opening that opens (``None``: the
    estimate ``container_cluster.OPENABLE_FRACTION_EST``)."""

    wall: str
    offset: float
    width: float
    height: float
    sill: float = 0.0
    kind: str = "window"
    openable: Optional[float] = None

    @staticmethod
    def door(offset, wall="south", width=914.0, height=2032.0):
        # US 36 x 80 in leaf [S14]: the clear opening, framed
        return ContainerOpening(wall, offset, width, height, 0.0, "door")

    @staticmethod
    def window(offset, wall="south", width=1200.0, height=1200.0, sill=900.0,
               openable=None):  # fmt: skip
        return ContainerOpening(wall, offset, width, height, sill, "window", openable)

    @staticmethod
    def passage(offset, wall="north", width=914.0, height=2032.0):
        """A framed doorway with no door set, e.g. between two boxes."""
        return ContainerOpening(wall, offset, width, height, 0.0, "passage")


def _wall_axes(size: ContainerSize, wall: str):
    """(origin outer corner at the wall's left end, along, inward normal,
    wall length) in plan."""
    L, W = size.length, size.width
    return {
        "south": ((-L / 2, -W / 2), (1.0, 0.0), (0.0, 1.0), L),
        "north": ((L / 2, W / 2), (-1.0, 0.0), (0.0, -1.0), L),
        "west": ((-L / 2, W / 2), (0.0, -1.0), (1.0, 0.0), W),
        "east": ((L / 2, -W / 2), (0.0, 1.0), (-1.0, 0.0), W),
    }[wall]


def _profile_line(u0, u1, prof: Corrugation):
    """Outer-skin polyline (u, v) of a corrugated sheet over u0..u1,
    whole periods centred on the span."""
    n = int((u1 - u0) // prof.pitch)
    lead = ((u1 - u0) - n * prof.pitch) / 2
    pts = [(u0, 0.0)]
    u = u0 + lead
    if lead > 1e-6:
        pts.append((u, 0.0))
    for _ in range(n):
        for du, v in ((prof.face, 0.0), (prof.slope, prof.depth),
                      (prof.face, prof.depth), (prof.slope, 0.0)):  # fmt: skip
            u += du
            pts.append((u, v))
    if u1 - pts[-1][0] > 1e-6:
        pts.append((u1, 0.0))
    return pts


def _clip(line, a, b):
    """The polyline between u = a and u = b (interpolated ends)."""

    def v_at(u):
        for (ua, va), (ub, vb) in zip(line, line[1:]):
            if ua - 1e-9 <= u <= ub + 1e-9:
                return va if ub - ua < 1e-9 else va + (vb - va) * (u - ua) / (ub - ua)
        return line[-1][1]

    inner = [(u, v) for u, v in line if a + 1e-6 < u < b - 1e-6]
    return [(a, v_at(a))] + inner + [(b, v_at(b))]


def _corrugated(part, size, wall, u0, u1, z0, z1, prof: Corrugation, origin, span=None):
    """Corrugated sheet on ``wall`` between u0..u1 along it, z0..z1; the
    rib pattern is laid out over ``span`` (default u0..u1) so pieces of one
    wall line up round an opening."""
    (ox, oy), (dx, dy), (nx, ny), _ = _wall_axes(size, wall)
    sa, sb = span or (u0, u1)
    outer = _clip(_profile_line(sa, sb, prof), u0, u1)
    inner = [(uu, v + prof.sheet) for uu, v in reversed(outer)]
    X, Y, Z = origin
    pts = [
        (X + ox + dx * uu + nx * v, Y + oy + dy * uu + ny * v)
        for uu, v in outer + inner
    ]
    sk = Sketch(part.xy())
    part.add_operation(Extrusion(polygon(sk, pts), Z + z1, Z + z0))


def _wall_box(size, wall, u0, u1, v0, v1, z0, z1, origin):
    """Axis-aligned box (lo, hi) for a wall-local u / v range."""
    (ox, oy), (dx, dy), (nx, ny), _ = _wall_axes(size, wall)
    xs = [ox + dx * u + nx * v for u in (u0, u1) for v in (v0, v1)]
    ys = [oy + dy * u + ny * v for u in (u0, u1) for v in (v0, v1)]
    X, Y, Z = origin
    return (X + min(xs), Y + min(ys), Z + z0), (X + max(xs), Y + max(ys), Z + z1)


def pick_frame_section(removed_area: float) -> Tuple[str, float]:
    """The lightest EN 10219 hollow section (``cadbuildr.architecture.steel``) whose two
    jambs replace ``removed_area`` mm2 of sheet [S35]."""
    from cadbuildr.architecture.steel.standards import HOLLOW_SECTIONS, steel_section

    rows = sorted((steel_section(n).area, n) for n in HOLLOW_SECTIONS)
    for a, n in rows:
        if 2 * a >= removed_area:
            return n, a
    raise ContainerError(
        f"no hollow section in cadbuildr.architecture.steel replaces {removed_area:.0f} mm2: "
        "make the opening narrower"
    )


@dataclass
class ShellPlan:
    """What ``build_shell`` placed (and ``floor_top``, the floor top above
    the origin): for checks, fit-out and drawings."""

    size: ContainerSize
    origin: Tuple[float, float, float]
    openings: List[ContainerOpening] = field(default_factory=list)
    frames: List[dict] = field(default_factory=list)
    findings: List[Finding] = field(default_factory=list)


def build_shell(
    asm: Assembly,
    size: ContainerSize,
    origin=(0.0, 0.0, 0.0),
    openings: Sequence[ContainerOpening] = (),
    doors: bool = True,
    color: str = std.CONTAINER_STEEL,
    profile: Corrugation = SIDE_WALL,
    tag: str = "",
    skip_walls: Sequence[str] = (),
    roof_sheet: bool = True,
    door_hardware: bool = True,
) -> ShellPlan:
    """Add one container's parts to ``asm`` at ``origin`` (its floor
    centre underside) and return what it placed."""
    L, W, H = size.length, size.width, size.height
    X, Y, Z = origin
    o = (X, Y, Z)
    cl, cw, ch = CASTING
    plan = ShellPlan(size, o, list(openings))

    # castings with the top apertures
    cast = Part()
    for sx in (-1, 1):
        for sy in (-1, 1):
            x0, x1 = sorted((sx * L / 2, sx * (L / 2 - cl)))
            y0, y1 = sorted((sy * W / 2, sy * (W / 2 - cw)))
            for z0 in (0.0, H - ch):
                box(cast, (X + x0, Y + y0, Z + z0), (X + x1, Y + y1, Z + z0 + ch))
            ax = sx * (L / 2 - TOP_APERTURE_CENTRE[0])
            ay = sy * (W / 2 - TOP_APERTURE_CENTRE[1])
            a, b = TOP_APERTURE[0] / 2, TOP_APERTURE[1] / 2
            box(cast, (X + ax - a, Y + ay - b, Z + H - TOP_PLATE),
                (X + ax + a, Y + ay + b, Z + H + 1), cut=True)  # fmt: skip
    cast.paint(CASTING_COLOR)
    face(cast, "base", (X, Y, Z), z_axis=(0.0, 0.0, -1.0))
    face(cast, "top", (X, Y, Z + H))
    asm.ground(cast)

    # posts and rails (sections unknown: drawn at the door-limited depth)
    fr = Part()
    for sx in (-1, 1):
        for sy in (-1, 1):
            x0, x1 = sorted((sx * L / 2, sx * (L / 2 - POST)))
            y0, y1 = sorted((sy * W / 2, sy * (W / 2 - POST)))
            box(fr, (X + x0, Y + y0, Z + ch), (X + x1, Y + y1, Z + H - ch))
    for z0 in (0.0, H - RAIL_HEIGHT):
        for sy in (-1, 1):
            y0, y1 = sorted((sy * W / 2, sy * (W / 2 - POST)))
            box(
                fr,
                (X - L / 2 + cl, Y + y0, Z + z0),
                (X + L / 2 - cl, Y + y1, Z + z0 + RAIL_HEIGHT),
            )
        for sx in (-1, 1):
            x0, x1 = sorted((sx * L / 2, sx * (L / 2 - POST)))
            box(
                fr,
                (X + x0, Y - W / 2 + cw, Z + z0),
                (X + x1, Y + W / 2 - cw, Z + z0 + RAIL_HEIGHT),
            )
    fr.paint(color)
    asm.ground(fr)

    # floor: top at H - 241 below the top rail (ISO internal height) [S20]
    floor_top = H - RAIL_HEIGHT - size.internal_height_min
    fl = Part()
    box(fl, (X - L / 2 + POST, Y - W / 2 + POST, Z + floor_top - FLOOR_PLY),
        (X + L / 2 - POST, Y + W / 2 - POST, Z + floor_top))  # fmt: skip
    fl.paint(FLOOR_COLOR)
    asm.ground(fl)
    if roof_sheet:
        roof = Part()
        box(roof, (X - L / 2 + POST, Y - W / 2 + POST, Z + H - profile.sheet),
            (X + L / 2 - POST, Y + W / 2 - POST, Z + H))  # fmt: skip
        roof.paint(color)
        asm.ground(roof)
    plan.floor_top = floor_top

    by_wall: Dict[str, List[ContainerOpening]] = {w: [] for w in WALLS}
    for op in openings:
        if op.wall not in WALLS:
            raise ContainerError(
                f"opening wall must be one of {WALLS}, got {op.wall!r}"
            )
        if op.wall == "east" and doors:
            raise ContainerError("the east end holds the doors: doors=False to open it")
        if op.kind not in ("door", "window", "passage"):
            raise ContainerError(
                f"opening kind must be door / window / passage, got {op.kind!r}"
            )
        by_wall[op.wall].append(op)

    z_lo, z_hi = RAIL_HEIGHT, H - RAIL_HEIGHT
    for wall in WALLS:
        if wall in skip_walls:
            continue
        _, _, _, wl = _wall_axes(size, wall)
        u0, u1 = POST, wl - POST
        if wall == "east" and doors:
            # two leaves closing the end, the side-wall profile (the door
            # profile's pitch has no published source)
            mid = wl / 2
            for a, b in ((u0, mid - 2), (mid + 2, u1)):
                leaf = Part()
                _corrugated(leaf, size, wall, a, b, z_lo, z_hi, profile, o)
                leaf.paint(color)
                asm.ground(leaf)
            if door_hardware:
                _door_hardware(asm, size, o, z_lo, z_hi, floor_top)
            plan.findings.append(Finding(
                "door opening width", wl - 2 * POST, f">= {ISO_MIN_DOOR_WIDTH:.0f}",
                wl - 2 * POST >= ISO_MIN_DOOR_WIDTH - 1e-6, "ISO 668 [S20]"))  # fmt: skip
            plan.findings.append(Finding(
                "door opening height", z_hi - floor_top, f">= {size.min_door_height:.0f}",
                z_hi - floor_top >= size.min_door_height - 1e-6, "ISO 668 [S20]"))  # fmt: skip
            continue
        p = Part()
        ops = by_wall[wall]
        cut_total, spans = 0.0, []
        for k, op in enumerate(ops):
            removed = profile.sheet * profile.developed * op.width
            sec, area = pick_frame_section(removed)
            from cadbuildr.architecture.steel.standards import HOLLOW_SECTIONS

            d = HOLLOW_SECTIONS[sec]
            b, h = float(d["b"]), float(d["h"])
            a0, a1 = op.offset - op.width / 2 - b, op.offset + op.width / 2 + b
            # a door has no sill member: its cut starts at the floor top
            sill_b = 0.0 if op.kind != "window" else b
            zs0, zs1 = floor_top + op.sill - sill_b, floor_top + op.sill + op.height + b
            if a0 < u0 - 1e-6 or a1 > u1 + 1e-6:
                raise ContainerError(
                    f"{wall} opening at {op.offset:.0f}: its framed width "
                    f"{a0:.0f}..{a1:.0f} cuts a corner post (wall {u0:.0f}..{u1:.0f}); "
                    "do not cut rails, castings or posts [S35]"
                )
            if zs0 < z_lo - 1e-6 or zs1 > z_hi + 1e-6:
                raise ContainerError(
                    f"{wall} opening at {op.offset:.0f}: framed height {zs0:.0f}..{zs1:.0f} "
                    f"cuts a rail (wall {z_lo:.0f}..{z_hi:.0f}); do not cut rails [S35]"
                )
            cut_total += a1 - a0
            spans.append((a0, a1))
            plan.frames.append(dict(wall=wall, opening=op, section=sec, b=b, h=h,
                                    span=(a0, a1, zs0, zs1), removed=removed, area=area))  # fmt: skip
            plan.findings.append(Finding(
                f"{wall} opening {k + 1} frame {sec} (2 jambs)", 2 * area,
                f">= {removed:.0f} mm2 steel removed", True, "IBC 3115 simplified [S35]"))  # fmt: skip
        # the sheet in pieces round the framed openings (no boolean cuts)
        cuts = sorted(
            (f["span"] for f in plan.frames if f["wall"] == wall), key=lambda r: r[0]
        )
        for (a0, a1), (b0, b1) in zip(sorted(spans), sorted(spans)[1:]):
            if b0 < a1 + 1e-6:
                raise ContainerError(f"{wall} wall: framed openings overlap")
        a = u0
        for c0, c1, zc0, zc1 in cuts:
            if c0 > a + 1e-6:
                _corrugated(p, size, wall, a, c0, z_lo, z_hi, profile, o, (u0, u1))
            if zc0 > z_lo + 1e-6:
                _corrugated(p, size, wall, c0, c1, z_lo, zc0, profile, o, (u0, u1))
            if zc1 < z_hi - 1e-6:
                _corrugated(p, size, wall, c0, c1, zc1, z_hi, profile, o, (u0, u1))
            a = c1
        if u1 > a + 1e-6:
            _corrugated(p, size, wall, a, u1, z_lo, z_hi, profile, o, (u0, u1))
        p.paint(color)
        asm.ground(p)
        if ops:
            frac = cut_total / wl
            if frac > OPENING_MAX_FRACTION + 1e-9:
                raise ContainerError(
                    f"{wall} wall: openings take {frac:.0%} of its {wl:.0f} mm length, "
                    f"over the {OPENING_MAX_FRACTION:.0%} limit [S35]"
                )
            plan.findings.append(Finding(
                f"{wall} wall openings", round(100 * frac, 1), "<= 50 % of the wall length",
                True, "IBC 3115 simplified, Florida text [S35]"))  # fmt: skip
            edges = [u0] + [e for s in sorted(spans) for e in s] + [u1]
            segs = [edges[i + 1] - edges[i] for i in range(0, len(edges), 2)]
            short = min(segs)
            plan.findings.append(Finding(
                f"{wall} wall shortest solid segment", short,
                f">= {SHEAR_SEGMENT_MIN:.0f} to count as shear wall",
                None if short < SHEAR_SEGMENT_MIN else True,
                "IBC 3115 simplified [S35]"))  # fmt: skip
    _frame_openings(asm, size, plan, o, tag)
    iw = W - 2 * (profile.depth + profile.sheet)
    plan.findings.insert(0, Finding(
        "internal width", iw, f">= {ISO_MIN_INTERNAL_WIDTH:.0f}",
        iw >= ISO_MIN_INTERNAL_WIDTH - 1e-6, "ISO 668 [S20]"))  # fmt: skip
    return plan


def _frame_openings(asm, size, plan: ShellPlan, origin, tag):
    """Steel hollow-section jambs, head and sill round every cut."""
    from cadbuildr.analysis import ground_member
    from cadbuildr.architecture.steel import HollowSection

    X, Y, Z = origin
    for i, f in enumerate(plan.frames):
        (ox, oy), (dx, dy), (nx, ny), _ = _wall_axes(size, f["wall"])
        b, h = f["b"], f["h"]
        a0, a1, z0, z1 = f["span"]
        v = h / 2  # outer face flush with the sheet's outer face

        def at(u, z):
            return (X + ox + dx * u + nx * v, Y + oy + dy * u + ny * v, Z + z)

        n = (nx, ny, 0.0)
        for j, u in enumerate((a0 + b / 2, a1 - b / 2)):
            m = HollowSection(section=f["section"], length=z1 - z0)
            m.name.value = f"opening_frame{tag}_{i}_jamb{j}"  # type: ignore[attr-defined]
            ground_member(asm, m, at(u, z0), at(u, z1), depth=n)
        rails = (
            [z1 - b / 2] if f["opening"].kind != "window" else [z0 + b / 2, z1 - b / 2]
        )
        for j, z in enumerate(rails):
            m = HollowSection(section=f["section"], length=a1 - a0 - 2 * b)
            m.name.value = f"opening_frame{tag}_{i}_rail{j}"  # type: ignore[attr-defined]
            ground_member(asm, m, at(a0 + b, z), at(a1 - b, z), depth=n)


# --------------------------------------------------------------------------- #
# finishing a shell: door hardware, lining, glazing, fit-out, foundations, roof
# --------------------------------------------------------------------------- #

# Cargo-door locking bars: HZ Containers quote rod diameters from 22-27 to
# 32-36 (no single ISO value); 27 drawn. Cam keeper 127 x 76 x 26 [S150].
LOCK_BAR_D = 27.0
CAM_KEEPER = (76.0, 127.0, 26.0)
LOCK_BAR_FRACTIONS = (0.22, 0.72)  # along each leaf from its hinge (estimate)
LOCK_HANDLE_EST = 400.0  # handle length: not published (estimate)
LOCK_HANDLE_HEIGHT_EST = 1100.0  # handle above the floor (estimate)
HINGE_EST = (60.0, 110.0, 45.0)  # hinge block across x height x out (estimate)
HARDWARE_COLOR = "#4a4a4a"
# Insulation + lining inside the corrugation: 51 closed-cell foam (GBA
# forum practice) + 12.5 plasterboard [S151].
INSULATION = 51.0
BOARD = 12.5
LINING = INSULATION + BOARD
PARTITION = std.INTERIOR_WALL
LINING_COLOR = std.PLASTER
ROOF_PITCH = 5.0  # over the 4 deg trapezoidal-sheet minimum [S122]
ROOF_OVERHANG = 300.0  # south / east / west (estimate, a design choice)
ROOF_OVERHANG_LOW = 100.0  # gutter side: keeps the downpipes near the wall
ROOF_PURLIN = "RHS 100x50x5"
ROOF_POST = "SHS 50x50x4"
ROOF_PURLIN_SPACING = 1200.0  # purlin centres (sheet span; estimate)
FASCIA_DROP = 200.0  # verge flashing depth below the sheet (estimate)
GRADE_MARGIN = 2500.0
GRADE_COLOR = "#8c9a6b"


def _door_hardware(asm, size: ContainerSize, origin, z_lo, z_hi, floor_top):
    """Four locking bars with cam keepers top and bottom, a handle on each
    bar, and four hinge blocks per leaf on the east doors."""
    from .fitout import _cyl, _slab

    W = size.width
    X, Y, Z = origin
    x0 = X + size.length / 2  # door outer plane
    p = Part()
    leaves = (
        (POST, W / 2 - 2, 1.0),
        (W - POST, W / 2 + 2, -1.0),
    )  # hinge u, mid u, dir
    kx, kh, kt = CAM_KEEPER
    for hinge, mid, d in leaves:
        width = abs(mid - hinge)
        for fr in LOCK_BAR_FRACTIONS:
            y = Y - W / 2 + hinge + d * fr * width
            xc = x0 + 30.0
            _cyl(p, xc, y, LOCK_BAR_D / 2, Z + z_lo - kh / 2, Z + z_hi + kh / 2)
            for zc in (Z + z_lo - kh / 2, Z + z_hi + kh / 2 - kh):
                _slab(p, x0, x0 + 60.0, y - kx / 2, y + kx / 2, zc, zc + kh)
            zh = Z + floor_top + LOCK_HANDLE_HEIGHT_EST
            ya, yb = sorted((y, y + d * LOCK_HANDLE_EST))
            _slab(p, xc - 8, xc + 8, ya, yb, zh - 15, zh + 15)
            ra, rb = (yb - 40.0, yb) if d > 0 else (ya, ya + 40.0)
            _slab(p, x0, x0 + 45.0, ra, rb, zh - 40, zh + 40)  # handle retainer
        hx, hh, ho = HINGE_EST
        ue = hinge + d * 40.0
        for j in range(4):
            zc = Z + z_lo + (j + 0.5) * (z_hi - z_lo) / 4
            ya, yb = sorted((Y - W / 2 + ue, Y - W / 2 + ue + d * hx))
            _slab(p, x0, x0 + ho, ya, yb, zc - hh / 2, zc + hh / 2)
    p.paint(HARDWARE_COLOR)
    p.name.value = "door_hardware"  # type: ignore[attr-defined]
    asm.ground(p)


def stack_origin(
    size: ContainerSize, box: int, level: int, boxes: int, plinth: float = 0.0
) -> Tuple[float, float, float]:
    """Where box ``box`` of ``boxes`` side by side (along Y) on ``level``
    stands: its floor-centre underside, for ``build_shell(origin=...)``.

    Boxes in a row touch side to side; an upper box stands casting on
    casting on the one below, which lines up because every ISO 668 box of
    one width has the same S x P fitting spacing [S20]. ``plinth`` lifts
    the whole stack off grade (see ``pier_foundation``)."""
    if not (0 <= box < boxes) or level < 0:
        raise ContainerError(f"box {box} / level {level} is not in a {boxes}-box row")
    y = (box - (boxes - 1) / 2) * size.width
    return (0.0, y, plinth + level * size.height)


def line_shell(asm, plan: ShellPlan, ceiling: bool = True,
               profile: Corrugation = SIDE_WALL,
               insulation: float = INSULATION) -> float:  # fmt: skip
    """Insulation + board lining (``insulation`` + ``BOARD`` thick, by
    default ``LINING`` [S151]) inside the corrugation on every wall of a
    placed shell, cut round each framed opening, and a lined ceiling unless
    ``ceiling=False``. Returns the lining's inner face offset from the
    outer skin (the room edge)."""
    lining = insulation + BOARD
    size = plan.size
    L, W, H = size.length, size.width, size.height
    X, Y, Z = plan.origin
    o = plan.origin
    v0 = profile.depth + profile.sheet
    v1 = v0 + lining
    z0, z1 = plan.floor_top, H - RAIL_HEIGHT - (lining if ceiling else 0.0)
    p = Part()
    for wall in WALLS:
        _, _, _, wl = _wall_axes(size, wall)
        u0, u1 = v0, wl - v0
        cuts = sorted(
            (f["span"] for f in plan.frames if f["wall"] == wall), key=lambda r: r[0]
        )
        a, pieces = u0, []
        for c0, c1, zc0, zc1 in cuts:
            if c0 > a + 1e-6:
                pieces.append((a, c0, z0, z1))
            if zc0 > z0 + 1e-6:
                pieces.append((c0, c1, z0, zc0))
            if zc1 < z1 - 1e-6:
                pieces.append((c0, c1, zc1, z1))
            a = c1
        if u1 > a + 1e-6:
            pieces.append((a, u1, z0, z1))
        for ua, ub, za, zb in pieces:
            lo, hi = _wall_box(size, wall, ua, ub, v0, v1, za, zb, o)
            box(p, lo, hi)
    if ceiling:
        box(p, (X - L / 2 + v0, Y - W / 2 + v0, Z + z1),
            (X + L / 2 - v0, Y + W / 2 - v0, Z + z1 + lining))  # fmt: skip
    p.paint(LINING_COLOR)
    p.name.value = "lining"  # type: ignore[attr-defined]
    asm.ground(p)
    return v1


def fill_openings(asm, plan: ShellPlan):
    """A ``fitout.GlazedWindow`` in every window and a ``fitout.EntranceDoor``
    in every door of a placed shell, at the opening's size (passages stay
    open)."""
    from .fitout import EntranceDoor, GlazedWindow

    size = plan.size
    X, Y, Z = plan.origin
    for f in plan.frames:
        op = f["opening"]
        if op.kind == "passage":
            continue
        (ox, oy), (dx, dy), _, _ = _wall_axes(size, op.wall)
        u = op.offset
        at = (X + ox + dx * u, Y + oy + dy * u, Z + plan.floor_top + op.sill)
        item = (
            GlazedWindow(width=op.width, height=op.height)
            if op.kind == "window"
            else EntranceDoor(width=op.width, height=op.height)
        )
        asm.ground(item, at=at, z_axis=(0.0, 0.0, 1.0), x_axis=(dx, dy, 0.0))


def furnish(asm, plan: ShellPlan, items, inner: float):
    """Place fit-out items in a placed shell, on its floor top.

    ``inner`` is the room edge from the outer skin (``line_shell``'s
    return). Positions are in the box frame from its centre: ``xi, yi =
    length / 2 - inner, width / 2 - inner`` are the room's half sizes.
    Each entry of ``items`` is one of:

    * ``(item, wall, s)``: ``item`` (e.g. ``fitout.KitchenRun``) with its
      back on wall ``"N" | "S" | "W" | "E"`` at ``s`` along it (x for N / S,
      y for W / E), facing into the room;
    * ``(item, "table", (x, y))``: a free-standing item (``DiningTable``)
      centred on (x, y), long side across the box;
    * ``("partition", x, (y0, y1))``: a lined stud partition across the box
      at ``x``, floor to ceiling, with a door gap from y0 to y1."""
    size = plan.size
    X, Y, Z = plan.origin
    L, W, H = size.length, size.width, size.height
    xi, yi = L / 2 - inner, W / 2 - inner
    zf = Z + plan.floor_top
    up = (0.0, 0.0, 1.0)
    # wall -> (back point for an along-wall position s, item +X direction)
    walls = {
        "N": (lambda s: (X + s, Y + yi), (-1.0, 0.0, 0.0)),
        "S": (lambda s: (X + s, Y - yi), (1.0, 0.0, 0.0)),
        "W": (lambda s: (X - xi, Y + s), (0.0, -1.0, 0.0)),
        "E": (lambda s: (X + xi, Y + s), (0.0, 1.0, 0.0)),
    }
    for item in items:
        if item[0] == "partition":
            _, xp, (g0, g1) = item
            p = Part()
            zt = Z + H - RAIL_HEIGHT - LINING
            for ya, yb in ((-yi, g0), (g1, yi)):
                box(p, (X + xp, Y + ya, zf), (X + xp + PARTITION, Y + yb, zt))
            box(p, (X + xp, Y + g0, zf + 2100.0), (X + xp + PARTITION, Y + g1, zt))
            p.paint(LINING_COLOR)
            p.name.value = "partition"  # type: ignore[attr-defined]
            asm.ground(p)
            continue
        obj, wall, s = item
        if wall == "table":
            x, y = s
            # long side across the box, centred on (x, y): its back edge
            # (local y = 0) on the +X side
            at = (X + x + obj.width / 2, Y + y, zf)
            asm.ground(obj, at=at, z_axis=up, x_axis=(0.0, 1.0, 0.0))
            continue
        if wall not in walls:
            raise ContainerError(
                f"furnish: wall must be N / S / W / E / 'table', got {wall!r}"
            )
        pt, ax = walls[wall]
        px, py = pt(s)
        asm.ground(obj, at=(px, py, zf), z_axis=up, x_axis=ax)


def pier_foundation(asm, size: ContainerSize, boxes: int, plinth: float) -> int:
    """A ``fitout.PierFooting`` (with its embed plates) under every
    corner-casting line of a row of ``boxes`` laid out by ``stack_origin``,
    tops at ``plinth``: the two castings of neighbouring boxes share one
    footing. Returns the number of footings."""
    from .fitout import PierFooting, _EmbedPlates

    L, W = size.length, size.width
    cx = L / 2 - CASTING[0] / 2
    cy = W / 2 - CASTING[1] / 2
    Wt = boxes * W
    lines = [([-Wt / 2 + W / 2 - cy], -Wt / 2 + W / 2 - cy)]
    for k in range(1, boxes):
        yb = -Wt / 2 + k * W
        lines.append(([yb - CASTING[1] / 2, yb + CASTING[1] / 2], yb))
    lines.append(([Wt / 2 - W / 2 + cy], Wt / 2 - W / 2 + cy))
    n = 0
    for x in (-cx, cx):
        for ys, yc in lines:
            sp = ys[1] - ys[0] if len(ys) > 1 else 0.0
            pf = PierFooting(above_grade=plinth, piers=len(ys), spacing=sp)
            pf.name.value = f"pier_{n}"  # type: ignore[attr-defined]
            asm.ground(pf, at=(x, yc, plinth))
            ep = _EmbedPlates([y - yc for y in ys])
            ep.name.value = f"embed_plates_{n}"  # type: ignore[attr-defined]
            asm.ground(ep, at=(x, yc, plinth))
            n += 1
    return n


def grade_pad(asm, size: ContainerSize, boxes: int, south_extra: float = 0.0):
    """A 40 mm grade pad, top at z = 0, ``GRADE_MARGIN`` round a row of
    ``boxes`` and ``south_extra`` further on the south (e.g. a stair)."""
    p = Part()
    L, Wt = size.length, boxes * size.width
    m = GRADE_MARGIN
    box(p, (-L / 2 - m, -Wt / 2 - m - south_extra, -40.0), (L / 2 + m, Wt / 2 + m, 0.0))
    p.paint(GRADE_COLOR)
    p.name.value = "grade"  # type: ignore[attr-defined]
    asm.ground(p)


def mono_roof(asm, size: ContainerSize, boxes: int, z_top: float,
              profile_name: str = "Falk 1000/32 TR") -> dict:  # fmt: skip
    """A ``ROOF_PITCH`` monopitch roof over a row of ``boxes`` whose tops
    are at ``z_top``: stub posts on the end top rails, RHS purlins,
    trapezoidal sheet falling to the north (+Y), high-edge and verge
    flashings, a half-round gutter and two downpipes to grade (z = 0).
    Returns pitch, purlin count, sheet heights (``high`` / ``low``) and
    profile; ``roofs.check_covering`` checks the pitch."""
    from cadbuildr.analysis import ground_member
    from cadbuildr.architecture.steel import HollowSection
    from cadbuildr.architecture.steel.standards import HOLLOW_SECTIONS

    from .cladding import (
        FLASHING_COLOR,
        Downpipe,
        HalfRoundGutter,
        TrapezoidalSheet,
        sheet_profile,
    )
    from .elements import prism_x

    L, Wt = size.length, boxes * size.width
    o, ol = ROOF_OVERHANG, ROOF_OVERHANG_LOW
    t = math.radians(ROOF_PITCH)
    prof = sheet_profile(profile_name)
    ph = HOLLOW_SECTIONS[ROOF_PURLIN]["h"]
    y_hi, y_lo = -Wt / 2 - o, Wt / 2 + ol
    z_base = z_top + 100.0  # sheet underside over the north wall line

    def z_sheet(y):  # sheet underside at plan y
        return z_base + (Wt / 2 - y) * math.tan(t)

    k = max(1, math.ceil(Wt / ROOF_PURLIN_SPACING))
    ys = [-Wt / 2 + 60.0 + j * (Wt - 120.0) / k for j in range(k + 1)]
    xp = L / 2 - POST / 2
    for j, y in enumerate(ys):
        zc = z_sheet(y) - ph / 2
        m = HollowSection(section=ROOF_PURLIN, length=L + 2 * o - 200.0)
        m.name.value = f"roof_purlin_{j}"  # type: ignore[attr-defined]
        ground_member(asm, m, (-L / 2 - o + 100.0, y, zc), (L / 2 + o - 100.0, y, zc))
        for x in (-xp, xp):
            hpost = zc - ph / 2 - z_top
            pst = HollowSection(section=ROOF_POST, length=hpost)
            pst.name.value = f"roof_post_{j}_{'w' if x < 0 else 'e'}"  # type: ignore[attr-defined]
            ground_member(asm, pst, (x, y, z_top), (x, y, z_top + hpost))
    slope = (y_lo - y_hi) / math.cos(t)
    sheet = TrapezoidalSheet(profile=prof.name, width=L + 2 * o, length=slope)
    sheet.name.value = "roof_sheet"  # type: ignore[attr-defined]
    asm.ground(
        sheet,
        at=(0.0, y_hi, z_sheet(y_hi)),
        z_axis=(0.0, math.sin(t), math.cos(t)),
        x_axis=(1.0, 0.0, 0.0),
    )
    # flashings: the high (south) edge and both verges, down to the box tops
    fl = Part()
    top = prof.height + 30.0
    box(fl, (-L / 2 - o - 2, y_hi - 2, z_top - 50.0),
        (L / 2 + o + 2, y_hi, z_sheet(y_hi) + top))  # fmt: skip
    for x0 in (-L / 2 - o - 2, L / 2 + o):
        pts = [(y_hi, z_sheet(y_hi) + top), (y_hi, z_top - 50.0), (-Wt / 2, z_top - 50.0),
               (Wt / 2, z_top - 50.0), (y_lo, z_sheet(y_lo) - FASCIA_DROP),
               (y_lo, z_sheet(y_lo) + top)]  # fmt: skip
        prism_x(fl, pts, x0, x0 + 2.0)
    fl.paint(FLASHING_COLOR)
    fl.name.value = "roof_flashings"  # type: ignore[attr-defined]
    asm.ground(fl)
    g = HalfRoundGutter(size="R125", length=L + 2 * o)
    g.name.value = "gutter"  # type: ignore[attr-defined]
    zg = z_sheet(y_lo) - 20.0
    asm.ground(g, at=(-L / 2 - o, y_lo - 30.0, zg))
    r = (g.width - 17.0) / 2
    for x in (-L / 2 - o + 250.0, L / 2 + o - 250.0):
        dp = Downpipe(diameter=87.0, length=zg - r)
        dp.name.value = f"downpipe_{'w' if x < 0 else 'e'}"  # type: ignore[attr-defined]
        asm.ground(dp, at=(x, y_lo - 30.0 + r, zg - r))
    return dict(pitch=ROOF_PITCH, purlins=len(ys), high=z_sheet(y_hi), low=z_sheet(y_lo),
                profile=prof.name)  # fmt: skip


def _size(size) -> ContainerSize:
    if isinstance(size, ContainerSize):
        return size
    if size not in ISO_668:
        raise ContainerError(f"size must be one of {ISO_SIZES} (ISO 668), got {size!r}")
    return ISO_668[size]


@assembly(
    category="Architecture",
    name="Container shell",
    standard="ISO 668 box: ISO 1161 castings, corrugated walls, end doors, framed openings",
)
class ContainerShell(Assembly):
    """One ISO 668 container: castings, posts, rails, corrugated walls,
    floor, roof sheet and end doors, with framed openings.

    Args:
        size: ``1D`` (10 ft), ``1CC`` (20 ft), ``1AA`` (40 ft), ``1AAA``
            (40 ft HC), ``1EEE`` (45 ft HC).
        openings: ``ContainerOpening.door / window(...)``; each framed in
            the lightest hollow section that replaces the steel removed,
            at most 50 % of any wall [S35].
        doors: keep the ISO double doors on the east end.
    """

    def __init__(
        self,
        size: OneOf[ISO_SIZES] = "1CC",
        openings: Optional[Sequence[ContainerOpening]] = None,
        doors: bool = True,
        color: str = std.CONTAINER_STEEL,
        name: str = "container",
    ):
        super().__init__()
        self.name.value = name
        self.size = _size(size)
        self.plan = build_shell(
            self, self.size, openings=list(openings or []), doors=doors, color=color
        )
        self.width, self.depth, self.height = (
            self.size.length,
            self.size.width,
            self.size.height,
        )

    def check(self) -> List[Finding]:
        s = self.size
        return [Finding(f"{s.code} external size", s.length, f"{s.length:.0f} x {s.width:.0f} x {s.height:.0f}",
                        True, "ISO 668 Table 2 [S20]")] + self.plan.findings  # fmt: skip


__all__ = [
    "CASTING",
    "LINING",
    "ROOF_PITCH",
    "ContainerError",
    "ContainerOpening",
    "ContainerShell",
    "ContainerSize",
    "Corrugation",
    "ISO_668",
    "ISO_SIZES",
    "ShellPlan",
    "build_shell",
    "fill_openings",
    "furnish",
    "grade_pad",
    "line_shell",
    "mono_roof",
    "pick_frame_section",
    "pier_foundation",
    "stack_origin",
]
