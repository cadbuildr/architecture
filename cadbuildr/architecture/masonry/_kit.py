"""Drawing helpers of the masonry parts: compact outlines on the part's own
planes, prisms, revolved bodies and lofts. Projects reach them as
``masonry.draw`` for the parts only their building has."""

from __future__ import annotations

import math
from typing import Optional, Sequence, Tuple

from cadbuildr.foundation import (
    Axis,
    CompactPolygon,
    Extrusion,
    Lathe,
    Line,
    Loft,
    Part,
    Point,
    Sketch,
)

from ..elements import ArchitectureError

Pt = Tuple[float, float]


def shape(plane, pts: Sequence[Pt], bulges: Optional[Sequence[float]] = None) -> CompactPolygon:
    if len(pts) == 2:  # a circle from two half turns: a profile needs 3 points
        (x0, y0), (x1, y1) = pts
        cx, cy, dx, dy = (x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) / 2, (y1 - y0) / 2
        pts = [(cx - dx, cy - dy), (cx + dy, cy - dx), (cx + dx, cy + dy), (cx - dy, cy + dx)]
        bulges = [math.tan(math.pi / 8)] * 4
    s = Sketch(plane)
    flat = [float(v) for q in pts for v in q]
    if bulges and any(bulges):
        return CompactPolygon(s, flat, [float(b) for b in bulges])
    return CompactPolygon(s, flat)


def _distinct(pts, bulges):
    """Drop repeated points of a straight-sided outline: a zero-length edge
    has no surface."""
    if bulges and any(bulges):
        return pts
    out = [q for i, q in enumerate(pts) if i == 0 or math.dist(q, pts[i - 1]) > 1e-3]
    return out[:-1] if math.dist(out[0], out[-1]) < 1e-3 else out


def prism_z(p: Part, pts, z0: float, z1: float, bulges=None, cut: bool = False) -> None:
    """Plan outline (x, y) from ``z0`` up to ``z1``."""
    p.add_operation(Extrusion(shape(p.xy(), _distinct(pts, bulges), bulges), float(z1), float(z0), cut=cut))


def prism_y(p: Part, pts, y0: float, y1: float, bulges=None, cut: bool = False) -> None:
    """Elevation outline (x, z) from ``y0`` to ``y1`` (the xz plane's normal
    is -Y)."""
    p.add_operation(Extrusion(shape(p.xz(), _distinct(pts, bulges), bulges), -float(y0), -float(y1), cut=cut))


def revolve(p: Part, rz: Sequence[Pt], bulges=None, cut: bool = False) -> None:
    """Closed meridian (r, z) turned about +Z."""
    if min(q[0] for q in rz) < -1e-6:
        raise ArchitectureError("revolve: the meridian crosses the axis")
    pts = _distinct([(max(r, 0.0), z) for r, z in rz], bulges)
    sh = shape(p.xz(), pts, bulges)
    s = Sketch(p.xz())
    p.add_operation(Lathe(sh, Axis(Line(Point(s, 0.0, 0.0), Point(s, 0.0, 1.0))), cut=cut))


def _loft(p: Part, plane, sections, cut: bool = False) -> None:
    out = []
    for d, pts in sections:
        pl = plane if abs(d) < 1e-9 else plane.get_parallel_plane(float(d))
        out.append(shape(pl, pts))
    p.add_operation(Loft(out, ruled=True, cut=cut))


def loft_z(p: Part, sections: Sequence[Tuple[float, Sequence[Pt]]], cut: bool = False) -> None:
    """Ruled loft through plan outlines ``(z, [(x, y), ...])``; every
    section has the same number of points."""
    _loft(p, p.xy(), sections, cut)


def loft_x(p: Part, sections: Sequence[Tuple[float, Sequence[Pt]]]) -> None:
    """Ruled loft through cross sections ``(x, [(y, z), ...])``."""
    _loft(p, p.yz(), sections)


def ngon(n: int, r: float, phase: float = 0.0, cx: float = 0.0, cy: float = 0.0):
    """Regular polygon by circumradius, ``phase`` in degrees."""
    return [
        (cx + r * math.cos(math.radians(phase) + 2 * math.pi * i / n),
         cy + r * math.sin(math.radians(phase) + 2 * math.pi * i / n))
        for i in range(n)
    ]  # fmt: skip


def flat_ngon(n: int, across: float):
    """Regular polygon ``across`` flats with a flat facing +X and -Y."""
    return ngon(n, across / 2 / math.cos(math.pi / n), 180.0 / n)


def rect(w: float, d: float, cx: float = 0.0, cy: float = 0.0):
    return [(cx - w / 2, cy - d / 2), (cx + w / 2, cy - d / 2), (cx + w / 2, cy + d / 2), (cx - w / 2, cy + d / 2)]


def cylinder(p: Part, cx: float, cy: float, r: float, z0: float, z1: float) -> None:
    prism_z(p, [(cx - r, cy), (cx + r, cy)], z0, z1, [1.0, 1.0])
