"""Suspension bridges: cable geometry, parallel-wire main cables, cable bands,
tower saddles, suspenders and stiffening trusses.

The geometry comes first and draws nothing: :func:`cable_profile` solves a
three-span cable from span, sag and tower height, with side-span sags that
give the same horizontal tension as the main span. Everything placed on the
bridge (band slope, suspender length, saddle angles, wire quantities) is read
from that profile.

Drawings are :mod:`cadbuildr.architecture.kit` pieces and trees. A main cable
is drawn as one solid with its wires counted; :meth:`ParallelWireCable.section`
draws the wires one by one over a short length. Millimetres, X along the
bridge, Y across, Z up, loads in N.

    >>> p = cable_profile(1_280_160, 143_256, 227_381, [(346_848, 64_160)] * 2)
    >>> round(p.main.sag / p.main.span, 4)
    0.1119
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from functools import lru_cache
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np

from .kit import Piece, Pt, Tree, Vec, circle, polygon_area, rect, signed_area, triangulate

LIBRARY_ID = "architecture.suspension"
LIBRARY_NAME = "CADbuildr suspension bridges"
LIBRARY_TAB = "Suspension"

#: Values this module fills in when none is given. They are proportions for a
#: drawing, not design values.
ESTIMATED: Dict[str, float] = {
    "compacted void ratio": 0.20,
    "band wall / cable diameter": 0.055,
    "saddle web / cable diameter": 0.075,
    "socket length / rope diameter": 5.2,
    "socket diameter / rope diameter": 3.0,
}


# ------------------------------------------------------------------ geometry
@dataclass(frozen=True)
class CableSpan:
    """A cable between two points under a load uniform along the span: a
    parabola. ``sag`` is measured from the chord at mid-span."""

    x0: float
    z0: float
    x1: float
    z1: float
    sag: float

    def __post_init__(self) -> None:
        if self.x1 <= self.x0:
            raise ValueError("a span runs towards +X")
        if self.sag < 0:
            raise ValueError("sag is positive downwards")

    @property
    def span(self) -> float:
        return self.x1 - self.x0

    def z(self, x: Any) -> Any:
        """Height of the cable axis at ``x``."""
        u = (np.asarray(x, float) - self.x0) / self.span
        r = self.z0 + (self.z1 - self.z0) * u - 4 * self.sag * u * (1 - u)
        return float(r) if np.ndim(r) == 0 else r

    def slope(self, x: float) -> float:
        """dz/dx at ``x``."""
        u = (x - self.x0) / self.span
        return (self.z1 - self.z0 - 4 * self.sag * (1 - 2 * u)) / self.span

    def length(self, a: Optional[float] = None, b: Optional[float] = None) -> float:
        """Length along the cable between ``a`` and ``b`` (exact)."""
        a, b = self.x0 if a is None else a, self.x1 if b is None else b
        k = 8 * self.sag / self.span**2
        s0, s1 = self.slope(a), self.slope(b)
        if k * self.span < 1e-12:
            return (b - a) * math.hypot(1, s0)

        def f(s: float) -> float:
            return (s * math.hypot(1, s) + math.asinh(s)) / 2

        return (f(s1) - f(s0)) / k

    def horizontal_tension(self, w: float) -> float:
        """N, for ``w`` N per mm of span: H = w L^2 / 8 f."""
        return w * self.span**2 / (8 * self.sag)

    def points(self, n: int = 40) -> np.ndarray:
        x = np.linspace(self.x0, self.x1, n + 1)
        return np.c_[x, np.zeros(n + 1), self.z(x)]


@dataclass(frozen=True)
class CableProfile:
    """Side span, main span, side span of one cable. ``x = 0`` is mid-span."""

    left: CableSpan
    main: CableSpan
    right: CableSpan

    def at(self, x: float) -> CableSpan:
        """The span over ``x``."""
        for s in (self.left, self.main, self.right):
            if s.x0 - 1e-6 <= x <= s.x1 + 1e-6:
                return s
        raise ValueError(f"x = {x:.0f} is off the cable")

    def z(self, x: float) -> float:
        return self.at(x).z(x)

    def slope(self, x: float) -> float:
        return self.at(x).slope(x)

    @property
    def length(self) -> float:
        return self.left.length() + self.main.length() + self.right.length()

    def tower_slopes(self, side: int = 1) -> Tuple[float, float]:
        """Fall per unit length away from the +X (``side=1``) or -X tower:
        (main span side, side span side), both positive."""
        if side > 0:
            return self.main.slope(self.main.x1), -self.right.slope(self.right.x0)
        return -self.main.slope(self.main.x0), self.left.slope(self.left.x1)


def cable_profile(
    main_span: float,
    sag: float,
    z_tower: float,
    sides: Sequence[Tuple[float, float]],
    load_ratio: float = 1.0,
) -> CableProfile:
    """Solve a three-span cable. ``sides`` gives (horizontal length, height of
    the far end) of the -X and the +X side span. The side sag follows from the
    same horizontal tension in every span, f1 = f (L1 / L)^2 (w1 / w), with
    ``load_ratio`` = w1 / w. Unloaded backstays: ``load_ratio=0``."""
    if min(main_span, sag) <= 0 or len(sides) != 2:
        raise ValueError("give a main span, a sag and two side spans")
    h = main_span / 2
    (la, za), (lb, zb) = sides

    def f(length: float) -> float:
        return sag * (length / main_span) ** 2 * load_ratio

    return CableProfile(
        CableSpan(-h - la, za, -h, z_tower, f(la)),
        CableSpan(-h, z_tower, h, z_tower, sag),
        CableSpan(h, z_tower, h + lb, zb, f(lb)),
    )


# ------------------------------------------------------------------- meshes
@lru_cache(512)
def _ears(q: Tuple[Pt, ...]) -> Tuple[Tuple[int, int, int], ...]:
    return tuple(triangulate(q))


def _cap(q: np.ndarray) -> np.ndarray:
    """Triangles of a counter-clockwise outline: a fan when it is convex."""
    a, b = np.roll(q, -1, 0) - q, np.roll(q, -2, 0) - np.roll(q, -1, 0)
    turn = a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]
    angle = np.arctan2(turn, (a * b).sum(1)).sum()
    if (turn > 1e-9).all() and abs(angle - 2 * math.pi) < 1e-6:
        k = np.arange(1, len(q) - 1)
        return np.c_[np.zeros_like(k), k, k + 1]
    return np.array(_ears(tuple((float(x), float(y)) for x, y in q)))


def prism_mesh(outlines: Sequence[Sequence[Pt]], runs: Any, up: Vec = (0, 0, 1)) -> Tuple[np.ndarray, np.ndarray, float]:
    """Vertices, faces and volume of straight members, every outline along
    every run (n, 2, 3). First outline axis to the side, second towards
    ``up``. Built-up sections drawn plate by plate stay one mesh."""
    r = np.asarray(runs, float).reshape(-1, 2, 3)
    a, d = r[:, 0], r[:, 1] - r[:, 0]
    ln = np.linalg.norm(d, axis=1)
    if not len(r) or ln.min() < 1e-6:
        raise ValueError("a member needs a length")
    w = d / ln[:, None]
    u = np.broadcast_to(np.asarray(up, float), w.shape).copy()
    u[np.linalg.norm(np.cross(w, u), axis=1) < 1e-6] = (0.0, 1.0, 0.0)
    s = np.cross(u, w)
    s /= np.linalg.norm(s, axis=1)[:, None]
    t = np.cross(w, s)
    vs, fs, vol, base = [], [], 0.0, 0
    for o in outlines:
        q = np.asarray(o, float)
        if signed_area(o) < 0:
            q = q[::-1]
        n = len(q)
        cap = _cap(q)
        i = np.arange(n)
        j = (i + 1) % n
        f1 = np.concatenate([np.c_[i, j, j + n], np.c_[i, j + n, i + n], cap[:, ::-1], cap + n])
        p0 = a[:, None, :] + q[None, :, :1] * s[:, None, :] + q[None, :, 1:] * t[:, None, :]
        v = np.concatenate([p0, p0 + d[:, None, :]], axis=1)
        vs.append(v.reshape(-1, 3))
        fs.append((f1[None] + (2 * n * np.arange(len(r)))[:, None, None]).reshape(-1, 3) + base)
        base += 2 * n * len(r)
        vol += polygon_area(o) * float(ln.sum())
    return np.concatenate(vs), np.concatenate(fs), vol


def _round_mesh(outlines: Sequence[Sequence[Pt]], runs: Any, up: Vec) -> Tuple[np.ndarray, np.ndarray]:
    """As :func:`prism_mesh`, with the caps cut loose from the sides."""
    v, f, _ = prism_mesh(outlines, runs, up)
    count = len(np.asarray(runs, float).reshape(-1, 2, 3))
    caps, k = [], 0
    for o in outlines:
        n = len(o)
        block = np.r_[np.zeros(2 * n, bool), np.ones(2 * (n - 2), bool)]
        caps.append(np.tile(block, count))
        k += len(block) * count
    cap = np.concatenate(caps)
    g = f.copy()
    g[cap] = len(v) + np.arange(3 * int(cap.sum())).reshape(-1, 3)
    return np.concatenate([v, v[f[cap]].reshape(-1, 3)]), g


def _flat_mesh(outlines: Sequence[Sequence[Pt]], v: np.ndarray, f: np.ndarray, count: int) -> Tuple[np.ndarray, np.ndarray]:
    """The mesh of :func:`prism_mesh` with every side and cap on its own
    corners, so a viewer keeps the edges sharp."""
    vs, fs, k, base = [], [], 0, 0
    for o in outlines:
        n = len(o)
        block = 4 * n - 4
        g = f[k : k + block * count].reshape(count, block, 3)
        k += block * count
        side = np.stack([g[:, :n, 0], g[:, :n, 1], g[:, :n, 2], g[:, n : 2 * n, 2]], axis=2).reshape(count, -1)
        lo = g[:, 0, 0][:, None] + np.arange(2 * n)
        vs.append(v[np.concatenate([side, lo], axis=1)].reshape(-1, 3))
        q = 4 * np.arange(n)[:, None]
        cap = g[0, 2 * n :] - g[0, 0, 0] + 4 * n
        one = np.concatenate([q + [0, 1, 2], q + [0, 2, 3], cap])
        fs.append((one[None] + 6 * n * np.arange(count)[:, None, None]).reshape(-1, 3) + base)
        base += 6 * n * count
    return np.concatenate(vs), np.concatenate(fs)


def built_up(piece: Piece, outlines: Sequence[Sequence[Pt]], runs: Any, up: Vec = (0, 0, 1)) -> Piece:
    """Draw every outline along every run as the whole piece."""
    v, f, vol = prism_mesh(outlines, runs, up)
    if min(len(o) for o in outlines) >= 10:
        piece.mesh(*_round_mesh(outlines, runs, up))
    else:
        piece.mesh(*_flat_mesh(outlines, v, f, len(np.asarray(runs, float).reshape(-1, 2, 3))))
    piece.volume = vol
    return piece


def tube_mesh(path: Any, r: float, n: int = 16) -> Tuple[np.ndarray, np.ndarray]:
    """Closed round tube along a polyline; the rings sit square to the path."""
    p = np.asarray(path, float)
    t = np.gradient(p, axis=0)
    t /= np.linalg.norm(t, axis=1)[:, None]
    ref = np.array([0.0, 1.0, 0.0]) if abs(t[0][1]) < 0.9 else np.array([1.0, 0.0, 0.0])
    ring, phi = [], 2 * math.pi * np.arange(n) / n
    for q, w in zip(p, t):
        ref = ref - (ref @ w) * w
        ref = ref / np.linalg.norm(ref)
        b = np.cross(w, ref)
        ring.append(q + r * (np.cos(phi)[:, None] * ref + np.sin(phi)[:, None] * b))
    v = np.concatenate(ring + [p[:1], p[-1:]])
    i = np.arange(n)
    j = (i + 1) % n
    f = [np.concatenate([np.c_[i, j, j + n], np.c_[i, j + n, i + n]]) + n * k for k in range(len(p) - 1)]
    m = n * len(p)
    f += [np.c_[np.full(n, m), j, i], np.c_[np.full(n, m + 1), i + m - n, j + m - n]]
    return v, np.concatenate(f)


def tubes(piece: Piece, paths: Sequence[Any], r: float, n: int = 16) -> Piece:
    """Draw round bars or ropes along polylines as the whole piece."""
    vs, fs, base, vol = [], [], 0, 0.0
    for p in paths:
        v, f = tube_mesh(p, r, n)
        end = f[-2 * n :]  # the two caps get their own corners
        f = np.concatenate([f[: -2 * n], len(v) + np.arange(6 * n).reshape(-1, 3)])
        v = np.concatenate([v, v[end].reshape(-1, 3)])
        vs.append(v)
        fs.append(f + base)
        base += len(v)
        vol += math.pi * r * r * float(np.linalg.norm(np.diff(np.asarray(p, float), axis=0), axis=1).sum())
    piece.mesh(np.concatenate(vs), np.concatenate(fs))
    piece.volume = vol
    return piece


# --------------------------------------------------------------- main cable
def hexagon_strands(rows: int) -> List[Pt]:
    """Centres of strands in a hexagon with a vertex at the bottom, in strand
    diameters: ``rows`` strands on a side, 3 rows (rows - 1) + 1 in all.
    Vertical columns, as spun between spacers."""
    if rows < 1:
        raise ValueError("rows starts at 1")
    out = []
    for c in range(-(rows - 1), rows):
        n = 2 * rows - 1 - abs(c)
        out += [(c * math.sqrt(3) / 2, k - (n - 1) / 2) for k in range(n)]
    return out


@dataclass(frozen=True)
class ParallelWireCable:
    """A cable of parallel wires. ``diameter`` is over the wires, without the
    wrapping; without it the :data:`ESTIMATED` void ratio gives it."""

    wires: int
    wire_d: float
    strands: int
    diameter: Optional[float] = None
    wrap_wire_d: float = 0.0
    density: float = 7850.0

    @property
    def d(self) -> float:
        if self.diameter:
            return self.diameter
        return 2 * math.sqrt(self.steel_area / (1 - ESTIMATED["compacted void ratio"]) / math.pi)

    @property
    def outside_d(self) -> float:
        """Over the wrapping wire."""
        return self.d + 2 * self.wrap_wire_d

    @property
    def steel_area(self) -> float:
        return self.wires * math.pi * self.wire_d**2 / 4

    @property
    def void_ratio(self) -> float:
        return 1 - self.steel_area / (math.pi * self.d**2 / 4)

    @property
    def mass_per_m(self) -> float:
        return self.steel_area * self.density * 1e-6

    def strand_wires(self) -> List[int]:
        """Wires of each strand, as even as the total allows."""
        q, r = divmod(self.wires, self.strands)
        return [q + (i < r) for i in range(self.strands)]

    def wrapping_length(self, length: float) -> float:
        """Wire to wrap ``length`` of cable, turns touching."""
        if not self.wrap_wire_d:
            return 0.0
        return length / self.wrap_wire_d * math.pi * (self.d + self.wrap_wire_d)

    def wire_centres(self) -> np.ndarray:
        """One point per wire on the hexagonal lattice that fills the
        compacted circle. Exact in number and diameter; in a real cable the
        wires lie less regularly."""
        a = self.d
        pitch = math.sqrt(math.pi * (a - self.wire_d) ** 2 / 4 * 2 / math.sqrt(3) / self.wires)
        n = int(a / pitch) + 2
        i, j = np.meshgrid(np.arange(-n, n + 1), np.arange(-n, n + 1))
        p = np.c_[(i + j / 2).ravel() * pitch, (j * math.sqrt(3) / 2).ravel() * pitch]
        return p[np.argsort(np.hypot(*p.T), kind="stable")[: self.wires]]

    def draw(self, path: Any, name: str = "Main cable", color: str = "#c0362c", n: int = 24) -> Piece:
        """The wrapped cable as one solid along a polyline."""
        p = Piece(name, "structural steel", color, unit="ea", note=f"{self.wires:,} wires of {self.wire_d:.3f} mm in {self.strands} strands; wires counted")
        tubes(p, [path], self.outside_d / 2, n)
        ln = float(np.linalg.norm(np.diff(np.asarray(path, float), axis=0), axis=1).sum())
        p._mass = self.mass_per_m * ln / 1000
        return p

    def section(self, length: float = 600.0, sector: float = 180.0, colors: Sequence[str] = ("#c9ccd0", "#9da2a8", "#757b82")) -> Tree:
        """A cable end: the wires of a ``sector`` (degrees) drawn one by one
        and standing proud, the rest as one body, and the wrapping turn by
        turn. Neighbouring strands take different ``colors``. +X along the
        cable."""
        t = Tree("Cable section")
        w = self.wire_centres()
        ang = np.degrees(np.arctan2(w[:, 1], w[:, 0])) % 360
        w = w[ang < sector]
        if not len(w):
            raise ValueError("the sector holds no wire")
        core = Piece("Cable body", "structural steel", colors[0], note="wires not drawn singly")
        built_up(core, [circle(self.d / 2 - 0.5, 72)], [((0, 0, 0), (length, 0, 0))])
        t.add(core)
        rows = round((3 + math.sqrt(12 * self.strands - 3)) / 6)
        hexa = np.array(hexagon_strands(rows)) if 3 * rows * (rows - 1) + 1 == self.strands else None
        if hexa is None:
            tone = np.zeros(len(w), int)
        else:
            # strands squeezed from the spun hexagon to the round cable
            reach = np.hypot(*hexa.T)
            c = hexa * (self.d / 2 / (reach.max() + 0.5))
            near = np.argmin(((w[:, None] - c[None]) ** 2).sum(2), axis=1)
            col = np.round(hexa[:, 0] / (math.sqrt(3) / 2)).astype(int)
            row = np.round(hexa[:, 1] * 2).astype(int)
            tone = (((row - col) // 2 + 2 * col) % 3)[near] if len(colors) > 2 else np.zeros(len(w), int)
        for k in sorted(set(tone.tolist())):
            q = w[tone == k]
            runs = np.zeros((len(q), 2, 3))
            runs[:, :, 1:] = q[:, None, :]
            runs[:, 0, 0], runs[:, 1, 0] = length, length + 0.35 * self.d
            p = Piece("Cable wire", "structural steel", colors[k % len(colors)], qty=len(q), note="drawn over the open sector only")
            t.add(built_up(p, [circle(self.wire_d / 2, 6)], runs))
        if self.wrap_wire_d:
            turns = int(length * 0.6 / self.wrap_wire_d)
            k, a = 48, np.linspace(0, 2 * math.pi, 49)
            r = self.d / 2 + self.wrap_wire_d / 2
            th = np.concatenate([a[:-1] + 2 * math.pi * i for i in range(turns)])
            x = th / (2 * math.pi) * self.wrap_wire_d
            q = Piece("Wrapping wire", "structural steel", "#e4e5e6", note=f"{turns} turns, {k} chords each")
            t.add(tubes(q, [np.c_[x, r * np.cos(th), r * np.sin(th)]], self.wrap_wire_d / 2, 6))
        return t


# --------------------------------------------------------------- cable band
def cable_band(
    bore: float,
    length: float,
    bolts: int,
    bolt_d: float,
    bolt_length: float,
    slope: float = 0.0,
    ropes: int = 2,
    rope_d: float = 0.0,
    rope_pitch: float = 0.0,
    wall: Optional[float] = None,
    color: str = "#c0362c",
) -> Tree:
    """A split cable band: two cast halves clamped by bolts through flanges
    top and bottom, with a groove for each suspender rope. +X along the
    cable, origin on its axis. ``slope`` is that of the cable: the grooves
    lean against it, so the ropes hang plumb. ``bolts`` counts both rows."""
    if bolts < 2 or bolts % 2:
        raise ValueError("bolts come in pairs, top and bottom")
    if ropes and rope_d <= 0:
        raise ValueError("give rope_d for the grooves")
    t = Tree("Cable band")
    wall = wall or ESTIMATED["band wall / cable diameter"] * bore
    r0, r1, gap = bore / 2, bore / 2 + wall, 0.02 * bore
    k = math.atan(slope)
    lug = max(1.6 * bolt_d, wall)
    e = bolt_length / 2 - 1.1 * bolt_d  # outer face of the lugs
    for side in (1, -1):
        a0 = math.asin(gap / r0)
        th = np.linspace(-math.pi / 2 + a0, math.pi / 2 - a0, 25)
        half = [(r1 * math.cos(v), r1 * math.sin(v)) for v in th] + [(r0 * math.cos(v), r0 * math.sin(v)) for v in th[::-1]]
        lugs = [rect((gap + e) / 2, s * (r0 + wall * 0.5 + lug), e - gap, 2 * lug) for s in (1, -1)]
        p = Piece("Cable band half", "cast iron", color, pn=f"BAND-HALF-{length:.0f}")
        built_up(p, [[(side * y, z) for y, z in o] for o in [half] + lugs], [((-length / 2, 0, 0), (length / 2, 0, 0))])
        t.add(p)
        if ropes:
            ridges = []
            for i in range(ropes):
                x0 = (i - (ropes - 1) / 2) * (rope_pitch or 2.2 * rope_d)
                for edge in (-1, 1):
                    q = np.linspace(-0.42 * math.pi, 0.42 * math.pi, 17)
                    r = r1 + 0.3 * rope_d
                    ridges.append(np.c_[x0 + edge * 0.75 * rope_d + r * np.sin(q) * math.tan(k), side * r * np.cos(q), r * np.sin(q)])
            g = Piece("Rope groove rib", "cast iron", color, qty=len(ridges), note="cast with the half band")
            t.add(tubes(g, ridges, 0.3 * rope_d, 8))
    xs = np.linspace(-length / 2 + 1.5 * bolt_d, length / 2 - 1.5 * bolt_d, bolts // 2) if bolts > 2 else [0.0]
    pts = [(x, s * (r0 + wall * 0.5 + lug)) for x in xs for s in (1, -1)]
    b = Piece("Cable band bolt", "structural steel", color, pn=f"BAND-BOLT-{bolt_d:.0f}", qty=len(pts))
    t.add(built_up(b, [circle(bolt_d / 2, 12)], [((x, -bolt_length / 2, z), (x, bolt_length / 2, z)) for x, z in pts]))
    n = Piece("Cable band nut", "structural steel", color, pn=f"BAND-NUT-{bolt_d:.0f}", qty=2 * len(pts))
    t.add(built_up(n, [circle(0.95 * bolt_d, 6)], [((x, s * e, z), (x, s * (e + 0.8 * bolt_d), z)) for x, z in pts for s in (1, -1)]))
    return t


# --------------------------------------------------------------- suspenders
def suspender_paths(x: float, z_cable: float, z_seat: float, sheave_r: float, half_spread: float, ropes: int = 2, pitch: float = 0.0, y: float = 0.0) -> List[np.ndarray]:
    """Centre lines of ropes looped over the cable at ``x`` and hanging to
    ``z_seat``: up one side, over a half circle of ``sheave_r``, down the
    other, closing in or opening out to ``half_spread`` at the seat."""
    if z_cable - z_seat <= sheave_r:
        raise ValueError("no room for a suspender")
    a = np.linspace(math.pi, 0, 13)
    out = []
    for i in range(ropes):
        xi = x + (i - (ropes - 1) / 2) * pitch
        yy = np.concatenate([[-half_spread], sheave_r * np.cos(a), [half_spread]])
        zz = np.concatenate([[z_seat], z_cable + sheave_r * np.sin(a), [z_seat]])
        out.append(np.c_[np.full(len(yy), xi), y + yy, zz])
    return out


def suspender_length(z_cable: float, z_seat: float, sheave_r: float, half_spread: float) -> float:
    """Length of one looped rope from seat to seat."""
    return 2 * math.hypot(z_cable - z_seat, sheave_r - half_spread) + math.pi * sheave_r


def suspender(x: float, z_cable: float, z_seat: float, sheave_r: float, half_spread: float, rope_d: float, ropes: int = 2, pitch: float = 0.0, y: float = 0.0, color: str = "#c0362c") -> Tree:
    """One suspender point: looped ropes and the zinc-filled sockets under
    their seats."""
    t = Tree("Suspender")
    paths = suspender_paths(x, z_cable, z_seat, sheave_r, half_spread, ropes, pitch, y)
    p = Piece("Suspender rope", "structural steel", color, pn=f"ROPE-{rope_d:.0f}", qty=ropes, note="wire rope drawn as a round bar")
    t.add(tubes(p, paths, rope_d / 2, 12))
    h, r = ESTIMATED["socket length / rope diameter"] * rope_d, ESTIMATED["socket diameter / rope diameter"] * rope_d / 2
    ends = [q[i] for q in paths for i in (0, -1)]
    s = Piece("Rope socket", "cast iron", color, pn=f"SOCKET-{rope_d:.0f}", qty=len(ends))
    t.add(built_up(s, [circle(r, 14)], [(e - (0, 0, h), e) for e in ends]))
    return t


# ------------------------------------------------------------------- saddle
@dataclass(frozen=True)
class TowerSaddle:
    """A cast tower saddle on rollers. ``slope_main`` and ``slope_side`` are
    the falls of the cable on +X and -X (positive); ``length`` the casting
    along the bridge. The trough radius is the one whose arc turns the cable
    from one slope to the other over that length. The roller nest may
    be longer than the casting, which is jacked along it during erection."""

    cable_d: float
    slope_main: float
    slope_side: float
    length: float
    width: float
    height: float
    rollers: int = 0
    roller_d: float = 0.0
    roller_length: float = 0.0
    roller_pitch: float = 0.0
    segments: int = 1

    @property
    def angles(self) -> Tuple[float, float]:
        return math.atan(self.slope_main), math.atan(self.slope_side)

    @property
    def radius(self) -> float:
        """Radius of the cable axis over the saddle."""
        a, b = self.angles
        return self.length / (math.sin(a) + math.sin(b))

    @property
    def intersection_rise(self) -> float:
        """Height of the cable tangents' intersection over the crown of the
        cable axis."""
        a, b = self.angles
        r = self.radius
        ta = r * math.tan((a + b) / 2)
        xi = -r * math.sin(b) + ta * math.cos(b)
        return -r * (1 - math.cos(b)) + ta * math.sin(b) if abs(xi) < self.length else 0.0

    def arc(self, r: Optional[float] = None, n: int = 24) -> np.ndarray:
        """(x, z) of the cable axis (or of radius ``r``), crown at (0, 0)."""
        a, b = self.angles
        q = np.linspace(-b, a, n + 1)
        r0 = self.radius
        r = r0 if r is None else r
        return np.c_[r * np.sin(q), r * np.cos(q) - r0]

    def tree(self, crown: float, color: str = "#c0362c") -> Tree:
        """The saddle with its base at z = 0 and the crown of the cable axis
        at ``crown``. Rollers lie under the base."""
        t = Tree("Tower saddle")
        rc, w = self.cable_d / 2, ESTIMATED["saddle web / cable diameter"] * self.cable_d
        x0, x1 = self.arc()[0][0], self.arc()[-1][0]
        base = 1.6 * w
        cuts = np.linspace(x0, x1, self.segments + 1)
        bed = self.radius - rc
        zt = lambda x: crown - self.radius + math.sqrt(max(bed**2 - x * x, 0.0))  # noqa: E731
        for i, (a, b) in enumerate(zip(cuts, cuts[1:]), 1):
            xs = np.linspace(a, b, 13)
            q = Piece(f"Saddle casting {i}", "cast iron", color, pn=f"SADDLE-{i}")
            out, runs = [], []
            # vertical planes across the trough: (x, z) outlines swept in Y
            def plate(y0: float, y1: float, top: Callable[[float], float]) -> None:
                out.append([(a, base), (b, base)] + [(x, top(x)) for x in xs[::-1]])
                runs.append(((0, y0, 0), (0, y1, 0)))

            plate(-rc - w, rc + w, lambda x: max(zt(x), base + 1))
            for s in (1, -1):
                plate(*sorted((s * rc, s * (rc + w))), lambda x: min(max(zt(x) + 1.7 * rc, base + 2), self.height))
            vs, fs, vol, n0 = [], [], 0.0, 0
            for o, r in zip(out, runs):
                v, f, dv = prism_mesh([[(-x, z) for x, z in o]], [r])
                vs.append(v)
                fs.append(f + n0)
                n0 += len(v)
                vol += dv
            slab = prism_mesh([rect(0, base / 2, self.width, base)], [((a, 0, 0), (b, 0, 0))])
            ribs = []
            for x in np.linspace(a + w, b - w, max(2, round((b - a) / (1.1 * self.cable_d)))):
                h = max(min(zt(x) + rc, self.height), base + 5)
                for s in (1, -1):
                    ribs.append(prism_mesh([[(s * (rc + w), base), (s * self.width / 2, base), (s * (rc + w), h)]], [((x - w / 2, 0, 0), (x + w / 2, 0, 0))]))
            for v, f, dv in [slab] + ribs:
                vs.append(v)
                fs.append(f + n0)
                n0 += len(v)
                vol += dv
            q.mesh(np.concatenate(vs), np.concatenate(fs), flat=True)
            q.volume = vol
            t.add(q)
        if self.rollers:
            r = self.roller_d / 2
            p = Piece("Saddle roller", "structural steel", "#8d9196", pn="SADDLE-ROLLER", qty=self.rollers)
            pitch = self.roller_pitch or (x1 - x0 - 2 * r) / max(self.rollers - 1, 1)
            if self.rollers > 1 and pitch < self.roller_d:
                raise ValueError("the rollers touch: fewer of them, or a longer nest")
            xs = (x0 + x1) / 2 + (np.arange(self.rollers) - (self.rollers - 1) / 2) * pitch
            h = self.roller_length / 2
            t.add(built_up(p, [circle(r, 16)], [((x, -h, -r), (x, h, -r)) for x in xs]))
        return t


# --------------------------------------------------------- stiffening truss
@dataclass(frozen=True)
class BoxChord:
    """A riveted chord: two webs, four angles, one cover plate, and lacing on
    the open side. Outline axes: across the truss, then up."""

    depth: float
    web_t: float
    spread: float
    angle: Tuple[float, float, float]
    cover: Tuple[float, float] = (0.0, 0.0)
    cover_up: bool = True

    def outlines(self) -> List[List[Pt]]:
        """Every plate and angle on its own."""
        from .kit import angle_outline

        s, d, t = self.spread / 2, self.depth / 2, self.web_t
        a, b, k = self.angle
        out = [rect(e * s, 0, t, self.depth) for e in (1, -1)]
        for e in (1, -1):
            for v in (1, -1):
                out.append(angle_outline(a, b, k, e * (s - t / 2), v * d, -e, -v))
        if self.cover[0]:
            z = (d + self.cover[1] / 2) * (1 if self.cover_up else -1)
            out.append(rect(0, z, self.cover[0], self.cover[1]))
        return out

    def light(self) -> List[List[Pt]]:
        """The same envelope as one box, for drawings of whole spans."""
        c = self.cover[1] if self.cover[0] else 0.0
        return [rect(0, (c / 2) * (1 if self.cover_up else -1), self.spread + self.web_t, self.depth + c)]

    @property
    def area(self) -> float:
        return sum(polygon_area(o) for o in self.outlines())


def truss_runs(
    xs: Sequence[float],
    z: Callable[[float], float],
    depth: float,
    y: float = 0.0,
    first_up: bool = True,
) -> Dict[str, List[Tuple[Vec, Vec]]]:
    """Members of a Warren truss with verticals. ``xs`` are the panel points,
    ``z(x)`` the top chord axis. Returns runs for ``top``, ``bottom``,
    ``vertical`` and ``diagonal``; the first diagonal rises from the bottom
    chord when ``first_up``."""
    if len(xs) < 2:
        raise ValueError("a truss needs a panel")
    u = [(x, y, z(x)) for x in xs]
    low = [(x, y, z(x) - depth) for x in xs]
    diag = []
    for i in range(len(xs) - 1):
        up = first_up == (i % 2 == 0)
        diag.append((low[i], u[i + 1]) if up else (u[i], low[i + 1]))
    return {
        "top": list(zip(u, u[1:])),
        "bottom": list(zip(low, low[1:])),
        "vertical": list(zip(low, u)),
        "diagonal": diag,
    }


__all__ = [
    "BoxChord",
    "CableProfile",
    "CableSpan",
    "ESTIMATED",
    "ParallelWireCable",
    "TowerSaddle",
    "built_up",
    "cable_band",
    "cable_profile",
    "hexagon_strands",
    "prism_mesh",
    "suspender",
    "suspender_length",
    "suspender_paths",
    "truss_runs",
    "tube_mesh",
    "tubes",
]
