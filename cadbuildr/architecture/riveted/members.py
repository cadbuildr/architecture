"""Built-up members as data: rolled pieces and rivet positions.

Member frame (as :mod:`cadbuildr.architecture.steel`): the member runs along
+Z from the origin, depth along Y, width along X, section centred on Z.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Sequence

from .patterns import RivetGroup, line
from .standards import DENSITIES, minimum_spacing

Vec = tuple[float, float, float]


def _add(a: Sequence[float], b: Sequence[float], s: float = 1.0) -> Vec:
    return (a[0] + s * b[0], a[1] + s * b[1], a[2] + s * b[2])


def _dot(a, b) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(a, b) -> Vec:
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def _unit(a) -> Vec:
    n = math.sqrt(_dot(a, a))
    if n < 1e-9:
        raise ValueError("zero-length direction")
    return (a[0] / n, a[1] / n, a[2] / n)


@dataclass(frozen=True)
class Piece:
    """One rolled piece: ``profile`` (x, y) extruded by ``length`` along
    ``z`` from ``origin``, profile x along ``x``. For a plate or a flat the
    profile is its outline and ``length`` its thickness. ``size`` and
    ``cut_length`` are what a piece list prints."""

    size: str
    profile: tuple[tuple[float, float], ...]
    length: float
    cut_length: float
    origin: Vec = (0.0, 0.0, 0.0)
    z: Vec = (0.0, 0.0, 1.0)
    x: Vec = (1.0, 0.0, 0.0)

    @property
    def area(self) -> float:
        p = self.profile
        return abs(
            sum(
                p[i][0] * p[(i + 1) % len(p)][1] - p[(i + 1) % len(p)][0] * p[i][1]
                for i in range(len(p))
            )
            / 2
        )

    def mass_kg(self, density: float = DENSITIES["wrought_iron"]) -> float:
        return self.area * self.length * 1e-9 * density

    def contains(self, point: Sequence[float]) -> bool:
        """Whether a point of the member frame is inside the piece."""
        d = _add(point, self.origin, -1.0)
        if not 0.0 < _dot(d, self.z) < self.length:
            return False
        u, v = _dot(d, self.x), _dot(d, _cross(self.z, self.x))
        inside, p = False, self.profile
        for i in range(len(p)):
            (x1, y1), (x2, y2) = p[i], p[i - 1]
            if (y1 > v) != (y2 > v) and u < (x2 - x1) * (v - y1) / (y2 - y1) + x1:
                inside = not inside
        return inside


@dataclass(frozen=True)
class Member:
    """Pieces and rivets of one built-up member, ``width`` (X) x ``depth``
    (Y) over the angles, ``length`` along +Z.

    ``light`` is an optional set of merged shapes to draw instead of
    ``pieces`` where thousands of members stand together. Counts and masses
    always come from ``pieces`` and ``rivets``."""

    kind: str
    length: float
    width: float
    depth: float
    pieces: tuple[Piece, ...]
    rivets: tuple[RivetGroup, ...]
    light: tuple[Piece, ...] = ()

    @property
    def rivet_count(self) -> int:
        return sum(g.count for g in self.rivets)

    def mass_kg(self, density: float = DENSITIES["wrought_iron"]) -> float:
        return sum(p.mass_kg(density) for p in self.pieces)


def angle_piece(
    leg: float, t: float, length: float, corner: Vec, sx: int, sy: int
) -> Piece:
    """Equal angle along +Z with its heel at ``corner``; the legs run towards
    ``-sx`` X and ``-sy`` Y, so (+1, +1) sits inside the +X +Y corner."""
    pts = [(0, 0), (-leg, 0), (-leg, -t), (-t, -t), (-t, -leg), (0, -leg)]
    prof = [(sx * x, sy * y) for x, y in pts]
    if sx * sy < 0:
        prof.reverse()
    return Piece(f"L {leg:g}x{leg:g}x{t:g}", tuple(prof), length, length, corner)


def flat_between(a: Vec, b: Vec, normal: Vec, width: float, t: float) -> Piece:
    """Flat bar from ``a`` to ``b``, its thickness along ``normal``."""
    d = _add(b, a, -1.0)
    ln = math.sqrt(_dot(d, d))
    w = width / 2
    prof = ((0.0, -w), (ln, -w), (ln, w), (0.0, w))
    return Piece(f"FL {width:g}x{t:g}", prof, t, ln, a, _unit(normal), _unit(d))


def angle_between(
    a: Vec, b: Vec, x_axis: Sequence[float], leg: float, t: float, centred: bool = False
) -> Piece:
    """Equal angle from ``a`` to ``b``. The heel runs on the line a-b, one leg
    along ``x_axis`` and the other along ``(b - a) x x_axis``. ``centred``
    puts the middle of the first leg's outer face on the line instead."""
    d = _add(b, a, -1.0)
    ln = math.sqrt(_dot(d, d))
    z = _unit(d)
    x = _unit(_add(x_axis, z, -_dot(x_axis, z)))
    pts = ((0, 0), (leg, 0), (leg, t), (t, t), (t, leg), (0, leg))
    s = leg / 2 if centred else 0.0
    prof = tuple((float(u - s), float(v)) for u, v in pts)
    return Piece(f"L {leg:g}x{leg:g}x{t:g}", prof, ln, ln, tuple(a), z, x)


def plate_piece(
    outline: Sequence[tuple[float, float]], t: float, origin: Vec, z: Vec, x: Vec
) -> Piece:
    """Plate of thickness ``t`` along ``z``; ``outline`` in the (x, z cross x) plane."""
    us = [p[0] for p in outline]
    return Piece(
        f"PL {t:g}",
        tuple((float(a), float(b)) for a, b in outline),
        t,
        max(us) - min(us),
        origin,
        z,
        x,
    )


#: outward normal and in-plane "across" direction of the four faces
_FACES = {
    "+x": ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0)),
    "+y": ((0.0, 1.0, 0.0), (-1.0, 0.0, 0.0)),
    "-x": ((-1.0, 0.0, 0.0), (0.0, -1.0, 0.0)),
    "-y": ((0.0, -1.0, 0.0), (1.0, 0.0, 0.0)),
}


def _corners(width, depth, leg, t, length) -> list[Piece]:
    return [
        angle_piece(
            leg, t, length, (sx * width / 2, sy * depth / 2, 0.0), sx, sy
        )
        for sx in (1, -1)
        for sy in (1, -1)
    ]


def zigzag(points: Sequence[tuple[float, float]], width: float) -> list[tuple[float, float]]:
    """Outline of a band of ``width`` along a zigzag line, corners mitred."""
    h, left, right = width / 2, [], []
    last = len(points) - 1
    for i, (x, y) in enumerate(points):
        dirs = []
        for a, b in ((i - 1, i), (i, i + 1)):
            if a >= 0 and b <= last:
                dx, dy = points[b][0] - points[a][0], points[b][1] - points[a][1]
                ln = math.hypot(dx, dy)
                dirs.append((dx / ln, dy / ln))
        (ux, uy), (vx, vy) = dirs[0], dirs[-1]
        nx, ny = -(uy + vy), ux + vx  # sum of the two left normals
        k = h * 2 / (nx * nx + ny * ny)
        left.append((x + nx * k, y + ny * k))
        right.append((x - nx * k, y - ny * k))
    return left + right[::-1]


def _inward(n: Vec) -> Vec:
    return (-n[0], -n[1], -n[2])


def _light_lacing(face, width, depth, length, leg, bars, bar_w, bar_t, clear) -> Piece:
    """The zigzag of :func:`_laced_face` as one band."""
    n, u = _FACES[face]
    half_n = (width if face[1] == "x" else depth) / 2
    g = (depth if face[1] == "x" else width) / 2 - leg / 2
    step = (length - 2 * clear) / bars
    z = _cross(n, u)[2]  # +-1: the band's second axis against +Z
    pts = [
        ((-g if i % 2 == 0 else g) * -1.0, z * (clear + i * step)) for i in range(bars + 1)
    ]
    return plate_piece(
        zigzag(pts, bar_w), bar_t, _add((0, 0, 0), n, half_n), n, u
    )


def _laced_face(
    face, width, depth, length, leg, angle_t, bars, bar_w, bar_t, rivet, cross,
    clear=0.0, angles=False,
):  # fmt: skip
    """Lacing bars on one face, one rivet at each bar end on the angles'
    gauge lines. Crossed bars lie on both sides of the angle legs."""
    n, u = _FACES[face]
    half_n = (width if face[1] == "x" else depth) / 2
    half_u = (depth if face[1] == "x" else width) / 2
    g = half_u - leg / 2  # gauge line at mid leg
    step = (length - 2 * clear) / bars
    e = minimum_spacing(rivet)["end"]  # the bar runs this far past its rivet
    # keeps the ends of neighbouring bars clear of each other at a node
    inset = min(bar_w / 2 + e, step * 0.3)
    pieces, out_pts, in_pts = [], [], []
    for i in range(bars):
        for side in ((1, -1) if cross else ((1,) if i % 2 else (-1,))):
            z0, z1 = clear + i * step + inset, clear + (i + 1) * step - inset
            back = cross and side < 0
            off = half_n - angle_t - bar_t if back else half_n
            a = _add(_add((0, 0, z0), u, -side * g), n, off)
            b = _add(_add((0, 0, z1), u, side * g), n, off)
            d = _unit(_add(b, a, -1.0))
            p, q = _add(a, d, -e), _add(b, d, e)
            pieces.append(
                angle_between(p, q, _cross(n, d), bar_w, bar_t, centred=True)
                if angles
                else flat_between(p, q, n, bar_w, bar_t)
            )
            pts = in_pts if back else out_pts
            for q in (a, b):
                pts.append(_add(q, n, bar_t + (angle_t if back else 0.0)))
    groups = [
        RivetGroup(rivet, angle_t + bar_t, tuple(p), _inward(n))
        for p in (out_pts, in_pts)
        if p
    ]
    return pieces, groups


def lattice_girder(
    length: float,
    width: float = 400.0,
    depth: float = 400.0,
    angle: float = 80.0,
    angle_t: float = 9.0,
    bar: float = 60.0,
    bar_t: float = 8.0,
    bay: float | None = None,
    faces: Sequence[str] = ("+x", "+y", "-x", "-y"),
    rivet: float = 16,
    crossed: bool = False,
    end_clear: float = 0.0,
    bar_angles: bool = False,
) -> Member:
    """Four corner angles laced with flat bars on ``faces``.

    ``bay`` is the longest lacing bay (default: 0.9 x the larger side, near
    45 degrees); ``crossed`` laces each bay with an X instead of a zigzag.
    ``end_clear`` keeps the lacing off both ends, where joint plates go.
    ``bar_angles`` laces with equal angles ``bar`` x ``bar`` x ``bar_t``,
    their free legs outwards.
    """
    if min(length, width, depth, angle, angle_t, bar, bar_t) <= 0:
        raise ValueError("lattice_girder: dimensions must be > 0")
    if 2 * angle >= min(width, depth):
        raise ValueError("lattice_girder: the corner angles overlap")
    unknown = set(faces) - set(_FACES)
    if unknown:
        raise ValueError(f"lattice_girder: unknown faces {sorted(unknown)}")
    if crossed and bar_angles:
        raise ValueError("lattice_girder: X lacing takes flat bars only")
    run = length - 2 * end_clear
    if end_clear < 0 or run <= 0:
        raise ValueError("lattice_girder: end_clear leaves no length to lace")
    bars = max(1, math.ceil(run / (bay or 0.9 * max(width, depth)) - 1e-9))
    pieces = _corners(width, depth, angle, angle_t, length)
    rivets: list[RivetGroup] = []
    for f in faces:
        p, g = _laced_face(
            f, width, depth, length, angle, angle_t, bars, bar, bar_t, rivet, crossed,
            end_clear, bar_angles,
        )  # fmt: skip
        pieces += p
        rivets += g
    light = tuple(pieces[:4]) + tuple(
        _light_lacing(f, width, depth, length, angle, bars, bar, bar_t, end_clear)
        for f in faces
    )
    return Member(
        "lattice girder", length, width, depth, tuple(pieces), tuple(rivets),
        () if crossed else light,
    )  # fmt: skip


def box_column(
    length: float,
    width: float = 800.0,
    depth: float = 800.0,
    plate_t: float = 12.0,
    plies: int = 1,
    angle: float = 100.0,
    angle_t: float = 12.0,
    plated: Sequence[str] = ("+x", "+y", "-x", "-y"),
    laced: Sequence[str] = (),
    bar: float = 80.0,
    bar_t: float = 10.0,
    rivet: float = 20,
    pitch: float = 120.0,
) -> Member:
    """Box of four corner angles with ``plies`` web plates on the ``plated``
    faces and lacing bars on the ``laced`` ones; other faces stay open."""
    if min(length, width, depth, plate_t, angle, angle_t, pitch) <= 0 or plies < 1:
        raise ValueError("box_column: dimensions must be > 0")
    if 2 * angle >= min(width, depth):
        raise ValueError("box_column: the corner angles overlap")
    if set(plated) & set(laced) or (set(plated) | set(laced)) - set(_FACES):
        raise ValueError("box_column: a face is plated or laced, one of +x +y -x -y")
    end = max(1.5 * rivet, minimum_spacing(rivet)["end"])
    pieces = _corners(width, depth, angle, angle_t, length)
    rivets = []
    for f in plated:
        n, u = _FACES[f]
        half_n = (width if f[1] == "x" else depth) / 2
        half_u = (depth if f[1] == "x" else width) / 2
        # x faces lie between the y plates' edges, y faces cover them
        hw = half_u + (plies * plate_t if f[1] == "y" else 0.0)
        for k in range(plies):
            pieces.append(
                plate_piece(
                    [(0, -hw), (length, -hw), (length, hw), (0, hw)],
                    plate_t,
                    _add((0, 0, 0), n, half_n + k * plate_t),
                    n,
                    (0.0, 0.0, 1.0),
                )
            )
        z = line(length, pitch, end)
        if f[1] == "y":  # staggered from the x faces, so shanks clear
            z = [(a + b) / 2 for a, b in zip(z, z[1:])] or z
        top = half_n + plies * plate_t
        pts = [
            _add(_add((0, 0, zi), u, s * (half_u - angle * 0.55)), n, top)
            for s in (-1, 1)
            for zi in z
        ]
        rivets.append(
            RivetGroup(rivet, plies * plate_t + angle_t, tuple(pts), _inward(n))
        )
    for f in laced:
        side = depth if f[1] == "x" else width
        bars = max(1, math.ceil(length / (0.9 * side) - 1e-9))
        p, g = _laced_face(
            f, width, depth, length, angle, angle_t, bars, bar, bar_t, rivet, False
        )
        pieces += p
        rivets += g
    return Member("box column", length, width, depth, tuple(pieces), tuple(rivets))


def plate_girder(
    length: float,
    depth: float = 900.0,
    web_t: float = 10.0,
    angle: float = 90.0,
    angle_t: float = 10.0,
    cover: float = 300.0,
    cover_t: float = 10.0,
    covers: int = 1,
    rivet: float = 20,
    pitch: float = 120.0,
) -> Member:
    """I-shaped girder: a web plate (in the YZ plane), two angles and
    ``covers`` cover plates on each flange. ``depth`` is over the angles."""
    if min(length, depth, web_t, angle, angle_t, pitch) <= 0 or covers < 0:
        raise ValueError("plate_girder: dimensions must be > 0")
    if covers and cover < 2 * angle + web_t:
        raise ValueError("plate_girder: cover plates narrower than the angles")
    h, w = depth / 2, web_t / 2
    end = max(1.5 * rivet, minimum_spacing(rivet)["end"])
    pieces = [
        plate_piece(
            [(0, -h), (length, -h), (length, h), (0, h)],
            web_t,
            (-w, 0, 0),
            (1.0, 0.0, 0.0),
            (0.0, 0.0, 1.0),
        )
    ]
    zs = line(length, pitch, end)
    mids = [(a + b) / 2 for a, b in zip(zs, zs[1:])] or zs
    web_pts, rivets = [], []
    for sy in (1, -1):
        for sx in (1, -1):
            pieces.append(
                angle_piece(angle, angle_t, length, (sx * w, sy * h, 0.0), -sx, sy)
            )
        web_pts += [(w + angle_t, sy * (h - angle * 0.55), z) for z in zs]
        for k in range(covers):
            y = h + k * cover_t if sy > 0 else -h - (k + 1) * cover_t
            c = cover / 2
            pieces.append(
                plate_piece(
                    [(0, -c), (length, -c), (length, c), (0, c)],
                    cover_t,
                    (0, y, 0),
                    (0.0, 1.0, 0.0),
                    (0.0, 0.0, 1.0),
                )
            )
        if covers:
            pts = [
                (sx * (w + angle * 0.55), sy * (h + covers * cover_t), z)
                for sx in (1, -1)
                for z in mids
            ]
            rivets.append(
                RivetGroup(
                    rivet, covers * cover_t + angle_t, tuple(pts), (0.0, -float(sy), 0.0)
                )
            )
    rivets.insert(
        0, RivetGroup(rivet, web_t + 2 * angle_t, tuple(web_pts), (-1.0, 0.0, 0.0))
    )
    width = cover if covers else 2 * angle + web_t
    return Member("plate girder", length, width, depth, tuple(pieces), tuple(rivets))


def gusset(
    outline: Sequence[tuple[float, float]],
    thickness: float = 12.0,
    holes: Sequence[tuple[float, float]] = (),
    rivet: float = 20,
    grip: float | None = None,
) -> Member:
    """Joint plate on ``z = 0 .. thickness`` with a rivet at each of ``holes``.
    ``grip`` is the whole stack (default: the plate plus one 10 mm ply below)."""
    edge = minimum_spacing(rivet)["edge"]
    pl = plate_piece(outline, thickness, (0, 0, 0), (0.0, 0.0, 1.0), (1.0, 0.0, 0.0))
    for h in holes:
        for i in range(len(outline)):
            (x1, y1), (x2, y2) = outline[i - 1], outline[i]
            ln = math.hypot(x2 - x1, y2 - y1)
            t = max(0, min(1, ((h[0] - x1) * (x2 - x1) + (h[1] - y1) * (y2 - y1)) / ln**2))
            gap = math.hypot(h[0] - x1 - t * (x2 - x1), h[1] - y1 - t * (y2 - y1))
            if gap < edge or not pl.contains((h[0], h[1], thickness / 2)):
                raise ValueError(
                    f"gusset: rivet at {h} is closer than {edge:.1f} mm to the edge"
                )
    us, vs = [p[0] for p in outline], [p[1] for p in outline]
    groups = ()
    if holes:
        groups = (
            RivetGroup(
                rivet,
                grip or thickness + 10.0,
                tuple((x, y, thickness) for x, y in holes),
                (0.0, 0.0, -1.0),
            ),
        )
    return Member(
        "gusset", thickness, max(us) - min(us), max(vs) - min(vs), (pl,), groups
    )


