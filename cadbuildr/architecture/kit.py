"""Large nested assemblies: ``Piece`` (one part drawing) and ``Tree`` (one
sub-assembly holding pieces, further trees and counted lines).

A building has tens of thousands of beams and hundreds of thousands of
fasteners. Three rules keep it loadable and countable:

* a ``Piece`` may draw many equal members at once (every floor beam of a bay
  row in one extrusion) and says how many with ``qty``;
* a ``Tree`` places the same piece or tree many times; the shape is built once;
* ``Tree.count`` adds a line that is counted and not drawn (rivets, bolts,
  bricks), with the rule the quantity follows from in ``basis``.

``Tree.bom()`` rolls drawn and counted lines up; ``Tree.assembly()`` gives the
foundation assembly. Millimetres, kilograms, Z up.
"""

from __future__ import annotations

import copy
import math
from collections import OrderedDict
from dataclasses import dataclass
from typing import Any, Dict, Iterator, List, Optional, Sequence, Tuple

import numpy as np
from cadbuildr.foundation import (
    Assembly,
    Circle,
    CompactPolygon,
    Extrusion,
    Loft,
    Material,
    MeshBody,
    Part,
    Point,
    Sketch,
    plane_from_normal,
)

Pt = Tuple[float, float]
Vec = Sequence[float]

#: kg/m3 by material name. Sources: EN 1991-1-1 Annex A bands for concrete,
#: steel, stone, brick and glass; metals from ``cadbuildr.foundation`` figures.
DENSITY: Dict[str, float] = {
    "structural steel": 7850.0,
    "wrought iron": 7700.0,
    "cast iron": 7200.0,
    "stainless steel": 7900.0,
    "copper": 8940.0,
    "gold leaf on copper": 8940.0,
    "bronze": 8800.0,
    "aluminium": 2700.0,
    "concrete": 2400.0,
    "cinder concrete": 1760.0,
    "limestone": 2400.0,
    "granite": 2700.0,
    "brick": 1900.0,
    "terra cotta block": 1000.0,
    "glass": 2500.0,
    "rock": 2700.0,
    "timber": 600.0,
}


def polygon_area(pts: Sequence[Pt]) -> float:
    """Area of a simple polygon."""
    n = len(pts)
    s = sum(pts[i][0] * pts[(i + 1) % n][1] - pts[(i + 1) % n][0] * pts[i][1] for i in range(n))
    return abs(s) / 2.0


def signed_area(pts: Sequence[Pt]) -> float:
    """Positive for a counter-clockwise outline."""
    n = len(pts)
    return sum(pts[i][0] * pts[(i + 1) % n][1] - pts[(i + 1) % n][0] * pts[i][1] for i in range(n)) / 2.0


def triangulate(pts: Sequence[Pt]) -> List[Tuple[int, int, int]]:
    """Ear clipping of a simple counter-clockwise outline."""
    left, out = list(range(len(pts))), []

    def cross(a: Pt, b: Pt, c: Pt) -> float:
        return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])

    while len(left) > 3:
        for k in range(len(left)):
            i, j, m = left[k - 1], left[k], left[(k + 1) % len(left)]
            a, b, c = pts[i], pts[j], pts[m]
            if cross(a, b, c) <= 1e-9:
                continue
            if any(min(cross(a, b, pts[q]), cross(b, c, pts[q]), cross(c, a, pts[q])) >= -1e-9 for q in left if q not in (i, j, m)):
                continue
            out.append((i, j, m))
            del left[k]
            break
        else:
            raise ValueError("outline crosses itself")
    return out + [(left[0], left[1], left[2])]


def _angular(o: np.ndarray) -> bool:
    """True when the outline has real corners (turns over 40 degrees), so its
    faces must not be shaded as one round surface."""
    d = np.roll(o, -1, 0) - o
    a = np.arctan2(d[:, 1], d[:, 0])
    turn = np.abs((np.roll(a, -1) - a + math.pi) % (2 * math.pi) - math.pi)
    return bool((turn > math.radians(40)).any())


def circle(r: float, n: int = 12, cx: float = 0.0, cy: float = 0.0) -> List[Pt]:
    """Regular polygon standing in for a round bar in :meth:`Piece.members`."""
    return [(cx + r * math.cos(2 * math.pi * i / n), cy + r * math.sin(2 * math.pi * i / n)) for i in range(n)]


def rect(cx: float, cy: float, w: float, h: float) -> List[Pt]:
    """Rectangle outline about (cx, cy)."""
    return [(cx - w / 2, cy - h / 2), (cx + w / 2, cy - h / 2), (cx + w / 2, cy + h / 2), (cx - w / 2, cy + h / 2)]


def i_outline(d: float, b: float, tw: float, tf: float, cx: float = 0.0, cy: float = 0.0) -> List[Pt]:
    """I section, web along the second axis."""
    x, w, y, t = b / 2, tw / 2, d / 2, d / 2 - tf
    p = [(-x, -y), (x, -y), (x, -t), (w, -t), (w, t), (x, t), (x, y), (-x, y), (-x, t), (-w, t), (-w, -t), (-x, -t)]
    return [(cx + u, cy + v) for u, v in p]


def angle_outline(a: float, b: float, t: float, cx: float = 0.0, cy: float = 0.0, sx: int = 1, sy: int = 1) -> List[Pt]:
    """Angle section with its heel at (cx, cy); ``sx`` / ``sy`` point the legs."""
    p = [(0, 0), (a, 0), (a, t), (t, t), (t, b), (0, b)]
    q = [(cx + sx * u, cy + sy * v) for u, v in p]
    return q if sx * sy > 0 else q[::-1]


def unit(v: Vec) -> np.ndarray:
    a = np.asarray(v, float)
    n = float(np.linalg.norm(a))
    if n < 1e-12:
        raise ValueError("zero-length direction")
    return a / n


def pose(at: Vec = (0, 0, 0), z: Vec = (0, 0, 1), x: Optional[Vec] = None) -> np.ndarray:
    """4x4 place: local +Z along ``z``, local +X as near ``x`` as it can be."""
    zz = unit(z)
    if x is None or np.linalg.norm(np.cross(zz, unit(x))) < 1e-6:
        x = (1, 0, 0) if abs(zz[0]) < 0.9 else (0, 1, 0)
    xx = np.asarray(x, float)
    xx = unit(xx - (xx @ zz) * zz)
    m = np.eye(4)
    m[:3, 0], m[:3, 1], m[:3, 2], m[:3, 3] = xx, np.cross(zz, xx), zz, np.asarray(at, float)
    return m


class Piece(Part):
    """One part drawing with its BOM line. ``qty`` is the number of separate
    members it draws. ``volume`` (mm3) sums the features exactly; overlapping
    features count twice, so keep them face to face."""

    def __init__(
        self,
        name: str,
        material: str,
        color: str,
        *,
        pn: str = "",
        qty: int = 1,
        unit: str = "ea",
        note: str = "",
        mass: Optional[float] = None,
        alpha: float = 1.0,
        standard: str = "",
    ):
        super().__init__()
        if material not in DENSITY:
            raise ValueError(f"unknown material {material!r}; one of {sorted(DENSITY)}")
        self.name.value = name
        self.label, self.pn, self.qty, self.unit = name, pn or name, int(qty), unit
        self.note, self.standard, self.material_name = note, standard, material
        self.volume, self._mass = 0.0, mass
        self.lo = np.full(3, np.inf)
        self.hi = np.full(3, -np.inf)
        m = Material(name=material)
        m.set_diffuse_color([int(color[i : i + 2], 16) / 255.0 for i in (1, 3, 5)])
        if alpha < 1.0:
            m.options.transparency = 1.0 - float(alpha)
        self.set_material(m)

    @property
    def mass(self) -> float:
        """kg of everything the piece draws."""
        return self._mass if self._mass is not None else self.volume * DENSITY[self.material_name] * 1e-9

    def _box(self, pts: np.ndarray) -> None:
        self.lo = np.minimum(self.lo, pts.min(0))
        self.hi = np.maximum(self.hi, pts.max(0))

    def prisms(
        self,
        outlines: Sequence[Sequence[Pt]],
        length: float,
        at: Vec = (0, 0, 0),
        z: Vec = (0, 0, 1),
        x: Optional[Vec] = None,
        cut: bool = False,
    ) -> "Piece":
        """Extrude closed outlines, drawn in the plane at ``at`` with normal
        ``z``, by ``length`` along the normal, as one feature."""
        m = pose(at, z, x)
        if np.allclose(m[:3, :3], np.eye(3)):
            s, start = Sketch(self.xy()), float(at[2])
            off = (float(at[0]), float(at[1]))
        else:
            s, start, off = Sketch(plane_from_normal(self, tuple(map(float, at)), tuple(m[:3, 2]), tuple(m[:3, 0]))), 0.0, (0.0, 0.0)
        shapes = [CompactPolygon.from_points(s, [(float(u) + off[0], float(v) + off[1]) for u, v in o]) for o in outlines]
        self.add_operation(Extrusion(shapes, start + float(length), start=start, cut=cut))
        self.volume += (-1 if cut else 1) * sum(polygon_area(o) for o in outlines) * abs(length)
        if not cut:
            p = np.array([q for o in outlines for q in o], float)
            for h in (0.0, length):
                q = np.c_[p, np.full(len(p), h)]
                self._box(q @ m[:3, :3].T + m[:3, 3])
        return self

    def prism(self, outline: Sequence[Pt], length: float, at: Vec = (0, 0, 0), z: Vec = (0, 0, 1), x: Optional[Vec] = None, cut: bool = False) -> "Piece":
        return self.prisms([outline], length, at, z, x, cut)

    def box(self, lo: Vec, hi: Vec, cut: bool = False) -> "Piece":
        return self.prisms([[(lo[0], lo[1]), (hi[0], lo[1]), (hi[0], hi[1]), (lo[0], hi[1])]], hi[2] - lo[2], (0, 0, lo[2]), cut=cut)

    def bar(self, outline: Sequence[Pt], a: Vec, b: Vec, up: Vec = (0, 0, 1)) -> "Piece":
        """Member from ``a`` to ``b``; the outline's second axis is as near
        ``up`` as it can be."""
        d = np.asarray(b, float) - np.asarray(a, float)
        w = unit(d)
        u = np.asarray(up, float)
        if np.linalg.norm(np.cross(w, u)) < 1e-6:
            u = np.array([0.0, 1.0, 0.0]) if abs(w[1]) < 0.9 else np.array([1.0, 0.0, 0.0])
        return self.prism(outline, float(np.linalg.norm(d)), a, w, np.cross(u, w))

    def rods(self, points: Sequence[Pt], r: float, length: float, at: Vec = (0, 0, 0), z: Vec = (0, 0, 1), x: Optional[Vec] = None, cut: bool = False) -> "Piece":
        """Round bars of radius ``r`` on ``points`` of the plane at ``at``."""
        m = pose(at, z, x)
        s = Sketch(plane_from_normal(self, tuple(map(float, at)), tuple(m[:3, 2]), tuple(m[:3, 0])))
        self.add_operation(Extrusion([Circle(Point(s, float(u), float(v)), float(r)) for u, v in points], float(length), cut=cut))
        self.volume += (-1 if cut else 1) * len(points) * math.pi * r * r * abs(length)
        if not cut:
            for u, v in points:
                for du, dv in ((r, 0), (-r, 0), (0, r), (0, -r)):
                    for h in (0.0, length):
                        self._box((m @ np.array([u + du, v + dv, h, 1.0]))[None, :3])
        return self

    def rod(self, a: Vec, b: Vec, r: float) -> "Piece":
        d = np.asarray(b, float) - np.asarray(a, float)
        return self.rods([(0, 0)], r, float(np.linalg.norm(d)), a, d)

    def members(self, outline: Sequence[Pt], runs: Sequence[Tuple[Vec, Vec]], up: Vec = (0, 0, 1)) -> "Piece":
        """Many straight members of one section, each from ``a`` to ``b`` as
        :meth:`bar` draws it, written as one mesh: the whole piece. Use it
        for the bracing of a frame, where every member has its own
        direction; a hundred members cost what one does."""
        o = np.asarray(outline, float)
        if signed_area(outline) < 0:
            o = o[::-1]
        n, cap = len(o), np.array(triangulate([tuple(q) for q in o]))
        i = np.arange(n)
        j = (i + 1) % n
        f1 = np.concatenate([np.c_[i, j, j + n], np.c_[i, j + n, i + n], cap[:, ::-1], cap + n])
        vs, length = [], 0.0
        for a, b in runs:
            a, b = np.asarray(a, float), np.asarray(b, float)
            w = unit(b - a)
            u = np.asarray(up, float)
            if np.linalg.norm(np.cross(w, u)) < 1e-6:
                u = np.array([0.0, 1.0, 0.0]) if abs(w[1]) < 0.9 else np.array([1.0, 0.0, 0.0])
            m = pose(a, w, np.cross(u, w))
            q = a + o[:, :1] * m[:3, 0] + o[:, 1:] * m[:3, 1]
            vs += [q, q + (b - a)]
            length += float(np.linalg.norm(b - a))
        v = np.concatenate(vs)
        f = np.concatenate([f1 + 2 * n * k for k in range(len(runs))])
        self.mesh(v, f, flat=_angular(o))
        self.volume = polygon_area(outline) * length
        return self

    def posts(self, outlines: Sequence[Sequence[Pt]], z0: float, z1: float) -> "Piece":
        """Upright prisms from ``z0`` to ``z1``, one per outline, written as
        one mesh: the whole piece. For the piers, glass and trim of a storey,
        where every outline differs. Outlines must not touch or overlap."""
        return self.stacks([(o, z0, z1) for o in outlines])

    def stacks(self, prisms: Sequence[Tuple[Sequence[Pt], float, float]]) -> "Piece":
        """As :meth:`posts`, with its own ``z0`` and ``z1`` per outline."""
        vs, fs, base, volume = [], [], 0, 0.0
        for outline, z0, z1 in prisms:
            o = np.asarray(outline, float)
            if signed_area(outline) < 0:
                o = o[::-1]
            n, cap = len(o), np.array(triangulate([tuple(q) for q in o]))
            i = np.arange(n)
            j = (i + 1) % n
            vs += [np.c_[o, np.full(n, z0)], np.c_[o, np.full(n, z1)]]
            fs.append(base + np.concatenate([np.c_[i, j, j + n], np.c_[i, j + n, i + n], cap[:, ::-1], cap + n]))
            base += 2 * n
            volume += polygon_area(outline) * (z1 - z0)
        self.mesh(np.concatenate(vs), np.concatenate(fs), flat=True)
        self.volume = volume
        return self

    def loft(self, rings: Any) -> "Piece":
        """Ruled loft through planar rings of 3D points (stations, points, 3)."""
        rings = np.asarray(rings, float)
        shapes, area = [], []
        for ring in rings:
            o = ring.mean(0)
            u = unit(ring[0] - o)
            n = np.cross(ring - o, np.roll(ring, -1, 0) - o).sum(0)
            area.append(np.linalg.norm(n) / 2)
            n = unit(n)
            v = np.cross(n, u)
            sk = Sketch(plane_from_normal(self, tuple(o), tuple(n), tuple(u)))
            shapes.append(CompactPolygon.from_points(sk, [(float((p - o) @ u), float((p - o) @ v)) for p in ring]))
            self._box(ring)
        self.add_operation(Loft(shapes, ruled=True))
        step = np.linalg.norm(np.diff(rings.mean(1), axis=0), axis=1)
        for a, b, h in zip(area, area[1:], step):
            self.volume += (a + b + math.sqrt(a * b)) * h / 3
        return self

    def mesh(self, v: Any, f: Any, flat: bool = False) -> "Piece":
        """A closed triangle mesh as the whole piece (sculpted surfaces).
        ``flat`` keeps the edges of faceted work sharp: faces share corners
        only within one plane, so the viewer does not blend the shading over
        the edges."""
        v, f = np.asarray(v, float), np.asarray(f, int)
        if flat:
            n = np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]])
            n = np.round(n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12), 3) + 0.0
            key = np.c_[f.reshape(-1), np.repeat(n, 3, axis=0)]
            u, back = np.unique(key, axis=0, return_inverse=True)
            v, f = v[u[:, 0].astype(int)], back.reshape(-1, 3)
        a, b, c = v[f[:, 0]], v[f[:, 1]], v[f[:, 2]]
        self.volume += abs(float(np.einsum("ij,ij->i", a, np.cross(b, c)).sum()) / 6)
        self._box(v)
        self.add_operation(MeshBody.from_arrays(v, f, self.label))
        return self


@dataclass(frozen=True)
class Counted:
    """A BOM line that is counted and not drawn."""

    pn: str
    description: str
    qty: float
    basis: str
    unit: str = "ea"
    mass_each: float = 0.0
    material: str = ""


class Tree:
    """One sub-assembly: placed pieces and trees plus counted lines."""

    def __init__(self, name: str, pn: str = ""):
        self.name, self.pn = name, pn or name
        self.kids: List[Tuple[Any, np.ndarray]] = []
        self.counted: List[Counted] = []

    def __repr__(self) -> str:
        return f"<Tree {self.name}: {len(self.kids)}>"

    def add(self, child: Any, at: Vec = (0, 0, 0), z: Vec = (0, 0, 1), x: Optional[Vec] = None) -> Any:
        """Place a piece or a tree; the same object may be placed many times."""
        if not isinstance(child, (Piece, Tree)):
            raise TypeError(f"a Tree holds Piece and Tree objects, got {type(child).__name__}")
        self.kids.append((child, pose(at, z, x)))
        return child

    def count(self, pn: str, description: str, qty: float, basis: str, **kw: Any) -> None:
        """A counted line (see :class:`Counted`). Zero quantities are dropped."""
        if qty:
            self.counted.append(Counted(pn, description, qty, basis, **kw))

    def walk(self, m: Optional[np.ndarray] = None, path: Tuple[str, ...] = ()) -> Iterator[Tuple[Tuple[str, ...], Piece, np.ndarray]]:
        """(path, piece, place) of every drawn piece."""
        m = np.eye(4) if m is None else m
        for k, t in self.kids:
            if isinstance(k, Tree):
                yield from k.walk(m @ t, path + (k.name,))
            else:
                yield path, k, m @ t

    def placed(self) -> int:
        """Number of drawn pieces."""
        return sum(1 if isinstance(k, Piece) else k.placed() for k, _ in self.kids)

    def bounds(self) -> Tuple[np.ndarray, np.ndarray]:
        """Axis-aligned box of the drawn pieces (corners of each piece's box)."""
        lo, hi = np.full(3, np.inf), np.full(3, -np.inf)
        for _, p, m in self.walk():
            c = np.array([[(p.lo, p.hi)[i >> k & 1][k] for k in range(3)] for i in range(8)])
            q = c @ m[:3, :3].T + m[:3, 3]
            lo, hi = np.minimum(lo, q.min(0)), np.maximum(hi, q.max(0))
        return lo, hi

    def totals(self) -> "OrderedDict[str, dict]":
        """Flat roll-up by part number: quantity and mass, drawn and counted."""
        out: "OrderedDict[str, dict]" = OrderedDict()

        def visit(t: "Tree", times: float) -> None:
            for k, _ in t.kids:
                if isinstance(k, Tree):
                    visit(k, times)
                    continue
                r = out.setdefault(k.pn, dict(part_number=k.pn, description=k.label, quantity=0, unit=k.unit, material=k.material_name, mass_kg=0.0, source="drawn", basis=k.note, standard=k.standard))
                r["quantity"] += k.qty * times
                r["mass_kg"] += k.mass * times
            for c in t.counted:
                r = out.setdefault(c.pn, dict(part_number=c.pn, description=c.description, quantity=0, unit=c.unit, material=c.material, mass_kg=0.0, source="counted", basis=c.basis, standard=""))
                r["quantity"] += c.qty * times
                r["mass_kg"] += c.qty * c.mass_each * times

        visit(self, 1)
        return out

    def bom(self) -> List[dict]:
        """Indented rows: one per sub-assembly and per part number in it."""
        rows: List[dict] = []

        def visit(t: "Tree", num: str, parent: str, qty: int) -> None:
            rows.append(dict(item=num, parent=parent, part_number=t.pn, description=t.name, kind="assembly", quantity=qty, unit="ea", material="", mass_kg="", basis=""))
            lines: "OrderedDict[Any, list]" = OrderedDict()
            for k, _ in t.kids:
                lines.setdefault(k.pn, []).append(k)
            i = 0
            for ks in lines.values():
                i += 1
                k, sub = ks[0], f"{num}.{i}"
                if isinstance(k, Tree):
                    visit(k, sub, num, len(ks))
                else:
                    rows.append(dict(item=sub, parent=num, part_number=k.pn, description=k.label, kind="drawn", quantity=sum(q.qty for q in ks), unit=k.unit, material=k.material_name, mass_kg=round(sum(q.mass for q in ks), 2), basis=k.note))
            for c in t.counted:
                i += 1
                rows.append(dict(item=f"{num}.{i}", parent=num, part_number=c.pn, description=c.description, kind="counted", quantity=round(c.qty, 3), unit=c.unit, material=c.material, mass_kg=round(c.qty * c.mass_each, 2), basis=c.basis))

        visit(self, "1", "", 1)
        return rows

    @property
    def mass(self) -> float:
        return sum(k.mass for k, _ in self.kids) + sum(c.qty * c.mass_each for c in self.counted)

    def assembly(self) -> Assembly:
        """The foundation assembly. Every placement gets its own copy of the
        part (a component is placed once); equal copies share one shape."""
        a = Assembly()
        a.name.value = self.name
        for k, m in self.kids:
            c = k.assembly() if isinstance(k, Tree) else copy.deepcopy(k)
            a.add_component(c, tf=m.tolist())
        return a
