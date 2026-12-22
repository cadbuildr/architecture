"""Riveted parts: the member data of :mod:`.members` as CADbuildr geometry."""

from __future__ import annotations

import math
import pickle
from typing import Any, ClassVar, Literal, Sequence

from cadbuildr.architecture._library import part  # ids architecture.<sub>:<Class>
from cadbuildr.foundation import (
    Assembly,
    Axis,
    Circle,
    Extrusion,
    Lathe,
    Line,
    MeshBody,
    Part,
    Point,
    Sketch,
    make_anchor,
    plane_from_normal,
)
from cadbuildr.foundation.interfaces import PlaneFace, ScrewHead, ScrewHole
from cadbuildr.foundation.library import Num, OneOf
from cadbuildr.foundation.math_utils import quaternion_from_directions

from .members import (
    Member,
    Piece,
    _add,
    _cross,
    _dot,
    _unit,
    angle_piece,
    box_column,
    gusset,
    lattice_girder,
    plate_girder,
)
from .patterns import grid
from .standards import DENSITIES, RIVETS, rivet_size

IRON = "#6b4a35"

_BLOB = "_riveted_blob"


def place(
    assembly: Assembly,
    component: Any,
    origin: Sequence[float] = (0.0, 0.0, 0.0),
    z_axis: Sequence[float] = (0.0, 0.0, 1.0),
    x_axis: Sequence[float] | None = None,
) -> None:
    """Add a copy of ``component`` with its origin at ``origin``, its +Z along
    ``z_axis`` and its +X towards ``x_axis``.

    The component itself is never placed, so one drawn part can be put down
    any number of times; do not add it to an assembly in another way.
    """
    blob = component.__dict__.get(_BLOB)
    if blob is None:
        blob = pickle.dumps(component, pickle.HIGHEST_PROTOCOL)
        object.__setattr__(component, _BLOB, blob)
    assembly.add_component(
        pickle.loads(blob),
        tf={
            "translation": [float(v) for v in origin],
            "quaternion": [float(v) for v in quaternion_from_directions(z_axis, x_axis)],
        },
    )


def place_between(
    assembly: Assembly,
    component: Any,
    start: Sequence[float],
    end: Sequence[float],
    x_axis: Sequence[float] | None = None,
) -> None:
    """Place a member from ``start`` towards ``end``, centred on that span
    (a member shorter than the span leaves the same gap at both ends)."""
    d = _add(end, start, -1.0)
    gap = (math.sqrt(_dot(d, d)) - component.length) / 2
    z = _unit(d)
    place(assembly, component, _add(start, z, gap), z, x_axis)


def _extrude(p: Part, piece: Piece) -> None:
    s = Sketch(plane_from_normal(p, piece.origin, piece.z, piece.x))
    pencil = s.pencil
    pencil.move_to(*piece.profile[0])
    for q in piece.profile[1:]:
        pencil.line_to(*q)
    p.add_operation(Extrusion(pencil.close(), float(piece.length)))


def _triangles(profile) -> list[tuple[int, int, int]]:
    """Ear clipping of a simple outline that runs counter-clockwise."""

    def turn(a, b, c):
        return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])

    left, out = list(range(len(profile))), []
    while len(left) > 3:
        for k, j in enumerate(left):
            i, m = left[k - 1], left[(k + 1) % len(left)]
            a, b, c = profile[i], profile[j], profile[m]
            if turn(a, b, c) <= 1e-9:
                continue
            others = (profile[n] for n in left if n not in (i, j, m))
            if any(turn(a, b, q) >= 0 and turn(b, c, q) >= 0 and turn(c, a, q) >= 0 for q in others):
                continue
            out.append((i, j, m))
            del left[k]
            break
        else:  # only straight corners are left: they add no area
            return out
    return [*out, tuple(left)]


def light_mesh(pieces: Sequence[Piece]) -> tuple[list, list]:
    """Vertices and triangles of all pieces, each closed on its own, nothing
    merged. Every face has its own corners, so shading keeps edges sharp."""
    vertices: list = []
    faces: list = []
    for piece in pieces:
        ring = zip(piece.profile, piece.profile[1:] + piece.profile[:1])
        area = sum(a[0] * b[1] - b[0] * a[1] for a, b in ring)
        flat = [(float(x), float(y)) for x, y in (piece.profile if area > 0 else piece.profile[::-1])]
        flat = [q for i, q in enumerate(flat) if math.dist(q, flat[i - 1]) > 1e-6]
        y_dir, rise = _cross(piece.z, piece.x), tuple(piece.length * c for c in piece.z)
        foot = [_add(_add(piece.origin, piece.x, u), y_dir, v) for u, v in flat]
        head = [_add(q, rise) for q in foot]
        caps = _triangles(flat)
        n = len(vertices)
        vertices += foot + head
        faces += [(n + a, n + c, n + b) for a, b, c in caps]
        faces += [(n + len(foot) + a, n + len(foot) + b, n + len(foot) + c) for a, b, c in caps]
        for i in range(len(foot)):
            j, n = (i + 1) % len(foot), len(vertices)
            vertices += [foot[i], foot[j], head[j], head[i]]
            faces += [(n, n + 1, n + 2), (n, n + 2, n + 3)]
    return vertices, faces


class MemberPart(Part):
    """Base of the built-up members: one part holding every piece.

    ``member`` keeps the piece list and the rivet positions. Anchors
    ``start``, ``end_a`` and ``end_b`` follow the steel member contract, with
    :class:`PlaneFace` on both ends. Rivet heads are not drawn here; see
    :func:`detail_assembly`.
    """

    def _build(self, member: Member, color: str = IRON, light: bool = False) -> None:
        self.member = member
        self.length = float(member.length)
        if light:
            v, f = light_mesh(member.light or member.pieces)
            self.add_operation(MeshBody.from_arrays(v, f, "light drawing"))
            self.paint(color, transparency=0.0)
            return
        for piece in member.pieces:
            _extrude(self, piece)
        self.paint(color, transparency=0.0)
        self.add_anchor(make_anchor("start", (0.0, 0.0, 0.0)))
        a = self.add_anchor(make_anchor("end_a", (0.0, 0.0, 0.0), z_down=True))
        b = self.add_anchor(make_anchor("end_b", (0.0, 0.0, self.length)))
        self.add_interface(PlaneFace(name="end_a"), a)
        self.add_interface(PlaneFace(name="end_b"), b)

    @property
    def mass_kg(self) -> float:
        return self.member.mass_kg()

    @property
    def rivet_count(self) -> int:
        return self.member.rivet_count


def member_part(
    member: Member, name: str | None = None, color: str = IRON, light: bool = False
) -> MemberPart:
    """One part from any :class:`Member`, for members outside the catalogue.

    ``light`` draws ``member.light`` (when it has one) as one mesh, without
    anchors or CAD faces: for structures of thousands of members."""
    p = MemberPart()
    p._build(member, color, light)
    p.name = name or member.kind.replace(" ", "_")
    return p


Head = Literal["round", "countersunk"]


@part(
    category="Rivets",
    name="Structural rivet",
    standard="DIN 124",
    configurations={
        "20 mm, 24 mm grip": dict(diameter="20", grip=24),
        "16 mm, 17 mm grip": dict(diameter="16", grip=17),
        "22 mm, 40 mm grip": dict(diameter="22", grip=40),
    },
)
class StructuralRivet(Part):
    """Driven structural rivet with two heads, 10 to 36 mm.

    The shank fills the ``grip`` from z = 0 to z = grip. Round heads are
    spherical caps through the DIN 124 head diameter and height; both heads
    are drawn alike, as set by the same snap. ``countersunk`` makes the
    manufactured head (z > grip) flush. ``head_seat`` faces -Z at z = grip
    and carries ``ScrewHead(size="rivet-<d>")``.

    Args:
        diameter: nominal shank diameter (``RIVETS`` key).
        grip: total thickness of the joined plies.
        head: shape of the manufactured head.
    """

    def __init__(
        self,
        diameter: OneOf[RIVETS] = "20",
        grip: Num(min=4, max=200, step=1) = 24,
        head: Head = "round",
    ):
        size = rivet_size(diameter)
        if grip <= 0:
            raise ValueError("StructuralRivet: grip must be > 0")
        if head not in ("round", "countersunk"):
            raise ValueError(f"StructuralRivet: unknown head {head!r}")
        self.diameter, self.grip, self.head = size.d, float(grip), head
        self.head_diameter, self.head_height = size.dk, size.k
        r, rk = size.d / 2, size.dk / 2
        cap = _dome(rk, size.k)
        pts = [(0.0, -size.k)] + [(a, -b) for a, b in reversed(cap[1:-1])]
        pts += [(rk, 0.0), (r, 0.0)]
        if head == "round":
            pts += [(r, self.grip), (rk, self.grip)]
            pts += [(a, self.grip + b) for a, b in cap[1:-1]]
            pts += [(0.0, self.grip + size.k)]
        else:
            sink = min(rk - r, self.grip * 0.8)  # 90 degree countersink
            pts += [(r, self.grip - sink), (r + sink, self.grip), (0.0, self.grip)]
        s = Sketch(self.xz())
        axis = Axis(Line(Point(s, 0.0, 0.0), Point(s, 0.0, 1.0)))
        pencil = s.pencil
        pencil.move_to(*pts[0])
        for q in pts[1:]:
            pencil.line_to(*q)
        self.add_operation(Lathe(pencil.close(), axis))
        seat = self.add_anchor(make_anchor("head_seat", (0.0, 0.0, self.grip), z_down=True))
        self.add_interface(ScrewHead(size=f"rivet-{size.d:g}", length=self.grip), seat)
        self.paint(IRON, transparency=0.0)

    @property
    def mass_kg(self) -> float:
        """Shank and two spherical-cap heads, wrought iron."""
        rk, k = self.head_diameter / 2, self.head_height
        cap = math.pi * k * (3 * rk**2 + k**2) / 6
        heads = 2 * cap if self.head == "round" else cap
        shank = math.pi / 4 * self.diameter**2 * self.grip
        return (shank + heads) * 1e-9 * DENSITIES["wrought_iron"]


def _dome(rk: float, k: float, n: int = 4) -> list[tuple[float, float]]:
    """(r, z) from the rim (rk, 0) to the apex (0, k) on a spherical cap."""
    radius = (rk**2 + k**2) / (2 * k)
    top = math.asin(min(1.0, rk / radius))
    return [
        (radius * math.sin(a), k - radius * (1 - math.cos(a)))
        for a in (top * (1 - i / n) for i in range(n + 1))
    ]


class _Single(MemberPart):
    KIND: ClassVar[str] = ""

    def _single(self, piece: Piece, width: float, depth: float, length: float) -> None:
        self._build(Member(self.KIND, float(length), width, depth, (piece,), ()))


@part(category="Rolled pieces", name="Equal angle")
class AngleBar(_Single):
    """Equal angle along +Z, heel on the Z axis, legs along +X and +Y.

    Args:
        leg: leg length.
        thickness: leg thickness.
        length: cut length.
    """

    KIND: ClassVar[str] = "angle"

    def __init__(
        self,
        leg: Num(min=20, max=250, step=5) = 100,
        thickness: Num(min=3, max=30, step=1) = 12,
        length: Num(min=50, max=15000, step=10) = 2000,
    ):
        if not 0 < thickness < leg or length <= 0:
            raise ValueError("AngleBar: need 0 < thickness < leg and length > 0")
        piece = angle_piece(leg, thickness, float(length), (0.0, 0.0, 0.0), -1, -1)
        self._single(piece, leg, leg, length)


@part(category="Rolled pieces", name="Flat bar")
class FlatBar(_Single):
    """Flat bar along +Z, ``width`` along X, ``thickness`` along Y.

    Args:
        width: bar width.
        thickness: bar thickness.
        length: cut length.
    """

    KIND: ClassVar[str] = "flat"

    def __init__(
        self,
        width: Num(min=10, max=600, step=5) = 80,
        thickness: Num(min=3, max=40, step=1) = 10,
        length: Num(min=50, max=15000, step=10) = 1000,
    ):
        if min(width, thickness, length) <= 0:
            raise ValueError("FlatBar: dimensions must be > 0")
        w, t = width / 2, thickness / 2
        prof = ((-w, -t), (w, -t), (w, t), (-w, t))
        piece = Piece(f"FL {width:g}x{thickness:g}", prof, float(length), float(length))
        self._single(piece, width, thickness, length)


@part(
    category="Built-up members",
    name="Lattice girder",
    configurations={
        "400 x 400 x 5 m": dict(length=5000, width=400, depth=400),
        "300 x 600 crossed": dict(length=6000, width=300, depth=600, crossed=True),
    },
)
class LatticeGirder(MemberPart):
    """Four corner angles joined by riveted lacing bars, along +Z.

    Args:
        length: length along +Z.
        width: size over the angles along X.
        depth: size over the angles along Y.
        angle: leg of the corner angles.
        angle_t: thickness of the corner angles.
        bar: lacing bar width.
        bar_t: lacing bar thickness.
        rivet: rivet diameter.
        crossed: X lacing instead of a zigzag.
    """

    def __init__(
        self,
        length: Num(min=300, max=30000, step=50) = 5000,
        width: Num(min=100, max=3000, step=10) = 400,
        depth: Num(min=100, max=3000, step=10) = 400,
        angle: Num(min=30, max=200, step=5) = 80,
        angle_t: Num(min=4, max=25, step=1) = 9,
        bar: Num(min=30, max=200, step=5) = 60,
        bar_t: Num(min=4, max=20, step=1) = 8,
        rivet: OneOf[RIVETS] = "16",
        crossed: bool = False,
    ):
        self._build(
            lattice_girder(
                float(length), width, depth, angle, angle_t, bar, bar_t,
                rivet=float(rivet), crossed=crossed,
            )
        )  # fmt: skip


@part(
    category="Built-up members",
    name="Riveted box column",
    configurations={
        "800 x 800 x 4 m": dict(length=4000),
        "two laced sides": dict(length=4000, laced_sides=True),
    },
)
class BoxColumn(MemberPart):
    """Box of web plates riveted to four corner angles, along +Z.

    Args:
        length: length along +Z.
        width: size over the angles along X.
        depth: size over the angles along Y.
        plate_t: thickness of one web plate.
        plies: web plates on each face.
        angle: leg of the corner angles.
        angle_t: thickness of the corner angles.
        rivet: rivet diameter.
        pitch: longest rivet pitch along the seams.
        laced_sides: lacing bars instead of plates on the -X and -Y faces.
    """

    def __init__(
        self,
        length: Num(min=300, max=15000, step=50) = 4000,
        width: Num(min=250, max=3000, step=10) = 800,
        depth: Num(min=250, max=3000, step=10) = 800,
        plate_t: Num(min=5, max=40, step=1) = 12,
        plies: Num(min=1, max=6, step=1) = 1,
        angle: Num(min=50, max=200, step=5) = 100,
        angle_t: Num(min=5, max=25, step=1) = 12,
        rivet: OneOf[RIVETS] = "20",
        pitch: Num(min=50, max=400, step=5) = 120,
        laced_sides: bool = False,
    ):
        back = ("-x", "-y")
        self._build(
            box_column(
                float(length), width, depth, plate_t, int(plies), angle, angle_t,
                plated=("+x", "+y") + (() if laced_sides else back),
                laced=back if laced_sides else (),
                rivet=float(rivet), pitch=pitch,
            )
        )  # fmt: skip


@part(
    category="Built-up members",
    name="Riveted plate girder",
    configurations={"900 deep x 6 m": dict(length=6000, depth=900)},
)
class PlateGirder(MemberPart):
    """I-shaped girder of a web plate, flange angles and cover plates.

    Args:
        length: length along +Z.
        depth: depth over the flange angles, along Y.
        web_t: web thickness.
        angle: leg of the flange angles.
        angle_t: thickness of the flange angles.
        cover: width of the cover plates.
        cover_t: thickness of one cover plate.
        covers: cover plates on each flange.
        rivet: rivet diameter.
        pitch: longest rivet pitch along the seams.
    """

    def __init__(
        self,
        length: Num(min=300, max=15000, step=50) = 6000,
        depth: Num(min=200, max=4000, step=10) = 900,
        web_t: Num(min=5, max=30, step=1) = 10,
        angle: Num(min=50, max=200, step=5) = 90,
        angle_t: Num(min=5, max=25, step=1) = 10,
        cover: Num(min=100, max=1000, step=10) = 300,
        cover_t: Num(min=5, max=30, step=1) = 10,
        covers: Num(min=0, max=6, step=1) = 1,
        rivet: OneOf[RIVETS] = "20",
        pitch: Num(min=50, max=400, step=5) = 120,
    ):
        self._build(
            plate_girder(
                float(length), depth, web_t, angle, angle_t, cover, cover_t,
                int(covers), float(rivet), pitch,
            )
        )  # fmt: skip


@part(
    category="Rivets",
    name="Gusset plate",
    configurations={"2 x 4 rivets of 20": dict(rows=4, cols=2, rivet="20")},
)
class GussetPlate(MemberPart):
    """Rectangular joint plate with a rivet grid, drilled, on z = 0 .. t.

    Each hole carries a :class:`ScrewHole` (group ``rivets``) on the top
    face. :func:`.members.gusset` takes any outline.

    Args:
        width: size along X.
        height: size along Y.
        thickness: plate thickness.
        rows: rivets along Y.
        cols: rivets along X.
        pitch: spacing along Y.
        gauge: spacing along X.
        rivet: rivet diameter.
    """

    def __init__(
        self,
        width: Num(min=60, max=3000, step=10) = 200,
        height: Num(min=60, max=3000, step=10) = 360,
        thickness: Num(min=5, max=40, step=1) = 12,
        rows: Num(min=1, max=30, step=1) = 4,
        cols: Num(min=1, max=30, step=1) = 2,
        pitch: Num(min=25, max=300, step=5) = 80,
        gauge: Num(min=25, max=300, step=5) = 90,
        rivet: OneOf[RIVETS] = "20",
    ):
        w, h = width / 2, height / 2
        pts = grid(int(rows), int(cols), pitch, gauge, rivet)
        outline = [(-w, -h), (w, -h), (w, h), (-w, h)]
        self._build(gusset(outline, thickness, pts, float(rivet)))
        size = rivet_size(rivet)
        for i, (x, y) in enumerate(pts):
            _cut_hole(self, (x, y, thickness + 1.0), (0.0, 0.0, -1.0), thickness + 2.0, size.hole)
            a = self.add_anchor(make_anchor(f"rivet_{i}", (x, y, float(thickness))))
            self.add_interface(
                ScrewHole(size=f"rivet-{size.d:g}", depth=float(thickness), drilled=True),
                a,
                group="rivets",
            )


def _cut_hole(p: Part, start, axis, depth: float, diameter: float) -> None:
    s = Sketch(plane_from_normal(p, start, axis))
    p.add_operation(Extrusion(Circle(Point(s, 0.0, 0.0), diameter / 2), float(depth), cut=True))


def detail_assembly(
    member: Member,
    name: str | None = None,
    rivets: bool = True,
    holes: bool = True,
    color: str = IRON,
    rivet_color: str = "#8a6248",
) -> Assembly:
    """The member piece by piece: a part for each angle, bar and plate, holes
    drilled where a rivet passes, and a :class:`StructuralRivet` for each
    rivet. Meant for one joint or a short length: every hole is a cut."""
    asm = Assembly()
    asm.name = name or member.kind.replace(" ", "_") + "_detail"
    for i, piece in enumerate(member.pieces):
        p = Part()
        p.name = f"{piece.size.split()[0].lower()}_{i}"
        _extrude(p, piece)
        if holes:
            for g in member.rivets:
                d = rivet_size(g.diameter).hole
                probes = [g.grip * (j + 0.5) / 12 for j in range(12)]
                for q in g.points:
                    if any(piece.contains(_add(q, g.axis, t)) for t in probes):
                        _cut_hole(p, _add(q, g.axis, -1.0), g.axis, g.grip + 2.0, d)
        p.paint(color, transparency=0.0)
        asm.add_component(p)
    if rivets:
        drawn: dict[tuple[float, float], StructuralRivet] = {}
        for g in member.rivets:
            key = (g.diameter, g.grip)
            if key not in drawn:
                drawn[key] = StructuralRivet(f"{float(g.diameter):g}", g.grip)
                drawn[key].name = f"rivet_{float(g.diameter):g}x{g.grip:g}"
                drawn[key].paint(rivet_color, transparency=0.0)
            for q in g.points:
                place(asm, drawn[key], q, g.axis)
    return asm


__all__ = [
    "AngleBar",
    "BoxColumn",
    "FlatBar",
    "GussetPlate",
    "LatticeGirder",
    "MemberPart",
    "PlateGirder",
    "StructuralRivet",
    "detail_assembly",
    "member_part",
    "place",
    "place_between",
]
