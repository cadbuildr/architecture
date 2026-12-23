"""Fastened steel joints: plates and rolled angles stacked up, and the rivets
or bolts that hold them.

Give the plies and the fastener positions. :class:`Joint` finds which plies
each fastener crosses, drills them, sizes the grip, checks spacing and edge
distance, and returns the drawing and the count. The same count can feed a
bill of materials, so the drawing and the list agree.

    j = Joint("Lap")
    j.plate("Plate A", rect(0, 0, 300, 200), 16, (0, 0, 0))
    j.plate("Plate B", rect(100, 0, 300, 200), 16, (0, 0, 16))
    j.fasten("Field rivet", [(50, 50, 16), (50, -50, 16)], (0, 0, 1), 25.4)
    j.count()          # {"Field rivet": 2}
    j.tree().assembly()

A fastener point lies anywhere inside the stack it holds, so one line through
two separate walls takes only the wall the point is in.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

from .kit import Piece, Pt, Tree, polygon_area, rect, signed_area

#: Proportions over the shank diameter. Round head: DIN 124 (24 mm: 40 x 16).
#: Hexagon bolt: ISO 4014 / 4032 (M24: 36 across flats, 15 head, 21.5 nut).
HEAD = {"rivet": (1.67, 0.67), "bolt": (1.5, 0.63)}
NUT = 0.9
WASHER = (1.83, 0.17)
#: EN 1993-1-8 Table 3.3, over the hole diameter.
MIN_EDGE, MIN_PITCH = 1.2, 2.2


# ------------------------------------------------------------ pierced plates
def _inside(p: np.ndarray, poly: np.ndarray) -> np.ndarray:
    """Which points (n, 2) are inside the outline."""
    a, b = poly, np.roll(poly, -1, 0)
    y = p[:, 1:2]
    cross = (a[:, 1] > y) != (b[:, 1] > y)
    with np.errstate(divide="ignore", invalid="ignore"):
        x = a[:, 0] + (y - a[:, 1]) * (b[:, 0] - a[:, 0]) / (b[:, 1] - a[:, 1])
    return ((p[:, :1] < x) & cross).sum(1) % 2 == 1


def _edge_distance(p: np.ndarray, poly: np.ndarray) -> np.ndarray:
    a, d = poly, np.roll(poly, -1, 0) - poly
    w = p[:, None] - a[None]
    t = np.clip((w * d).sum(2) / (d * d).sum(1), 0, 1)
    return np.linalg.norm(w - t[..., None] * d, axis=2).min(1)


def _notched(o: np.ndarray, c: np.ndarray, r: float, n: int = 10) -> np.ndarray:
    """The outline with a round notch where the circle runs over one edge."""
    for i, (a, b) in enumerate(zip(o, np.roll(o, -1, 0))):
        ln = np.linalg.norm(b - a)
        t = (b - a) / ln
        s, h = (c - a) @ t, _cross(t, c - a)
        if abs(h) >= r:
            continue
        k = math.sqrt(r * r - h * h)
        if s + k < 0 or s - k > ln:
            continue
        if s - k < 1e-6 or s + k > ln - 1e-6:
            raise ValueError("a hole cuts a corner of the plate")
        p0, p1 = a + t * (s - k) - c, a + t * (s + k) - c
        a0, a1 = math.atan2(p0[1], p0[0]), math.atan2(p1[1], p1[0])
        w = np.linspace(a0, a1 - 2 * math.pi if a1 > a0 else a1, n)
        return np.concatenate([o[: i + 1], c + r * np.c_[np.cos(w), np.sin(w)], o[i + 1 :]])
    return o


def _cross(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    return a[..., 0] * b[..., 1] - a[..., 1] * b[..., 0]


def _blocked(p: np.ndarray, q: np.ndarray, a: np.ndarray, b: np.ndarray) -> bool:
    """Whether segment p-q touches any edge a-b other than at p or q."""
    d, e = q - p, b - a
    s1, s2 = _cross(d, a - p), _cross(d, b - p)
    s3, s4 = _cross(e, p - a), _cross(e, q - a)
    own = np.zeros(len(a), bool)
    for c in (p, q):
        own |= (np.abs(a - c).max(1) < 1e-7) | (np.abs(b - c).max(1) < 1e-7)
    eps = 1e-7
    hit = (np.minimum(s1, s2) <= eps) & (np.maximum(s1, s2) >= -eps) & (np.minimum(s3, s4) <= eps) & (np.maximum(s3, s4) >= -eps)
    flat = hit & (np.abs(s1) <= eps) & (np.abs(s2) <= eps)
    if flat.any():  # in line: blocked only where they overlap
        n = d @ d
        u, v = (a - p) @ d / n, (b - p) @ d / n
        hit &= ~flat | ((np.minimum(u, v) < 1 - 1e-9) & (np.maximum(u, v) > 1e-9))
        own &= ~flat
    return bool((hit & ~own).any())


def pierced(outline: Sequence[Pt], holes: Sequence[Sequence[Pt]] = ()) -> Tuple[np.ndarray, np.ndarray]:
    """Points and triangles of an outline with holes, counter-clockwise.
    Holes are joined to the outline by cuts, then ears are clipped."""
    o = np.asarray(outline, float)
    if signed_area([tuple(p) for p in o]) < 0:
        o = o[::-1]
    loops = []
    for h in holes:
        h = np.asarray(h, float)
        loops.append(h if signed_area([tuple(p) for p in h]) < 0 else h[::-1])
    pts = np.concatenate([o, *loops]) if loops else o
    ring = list(range(len(o)))
    base = len(o)
    left = []
    for h in loops:
        left.append(np.arange(base, base + len(h)))
        base += len(h)
    left.sort(key=lambda i: -pts[i, 0].max())
    for n, i in enumerate(left):
        r = np.array(ring)
        k = int(np.argmax(pts[i, 0]))
        p = pts[i[k]]
        a, b = [pts[r]], [pts[np.roll(r, -1)]]
        for j in left[n:]:
            a.append(pts[j])
            b.append(pts[np.roll(j, -1)])
        a, b = np.concatenate(a), np.concatenate(b)
        prev, nxt = pts[np.roll(r, 1)], pts[np.roll(r, -1)]
        for m in np.argsort(((pts[r] - p) ** 2).sum(1)):
            q = pts[r[m]]
            # the cut must leave the corner on its inner side
            u, v, w = q - prev[m], nxt[m] - q, p - q
            lu, lv = _cross(u, w) > 1e-9, _cross(v, w) > 1e-9
            if not ((lu and lv) if _cross(u, v) >= 0 else (lu or lv)):
                continue
            if not _blocked(p, q, a, b):
                break
        else:
            raise ValueError("a hole lies outside the outline")
        loop = [int(x) for x in np.roll(i, -k)]
        ring[m + 1 : m + 1] = [*loop, loop[0], ring[m]]
    return pts, _clip(pts, ring)


def _clip(pts: np.ndarray, ring: List[int]) -> np.ndarray:
    """Ear clipping that only tests the reflex corners."""
    out: List[Tuple[int, int, int]] = []
    r = list(ring)
    turn = [0.0] * len(r)

    def corner(k: int) -> float:
        a, b, c = pts[r[k - 1]], pts[r[k]], pts[r[(k + 1) % len(r)]]
        return float((b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0]))

    for k in range(len(r)):
        turn[k] = corner(k)
    k, stuck = 0, 0
    while len(r) > 3:
        k %= len(r)
        ear = turn[k] > 1e-9
        if ear:
            a, b, c = pts[r[k - 1]], pts[r[k]], pts[r[(k + 1) % len(r)]]
            q = pts[[i for i, t in zip(r, turn) if t <= 1e-9]]
            if len(q):
                s = np.stack([_cross(b - a, q - a), _cross(c - b, q - b), _cross(a - c, q - c)])
                own = (np.abs(q[:, None] - np.stack([a, b, c])).max(2) < 1e-9).any(1)
                ear = not ((s.min(0) >= -1e-9) & ~own).any()
        flat = abs(turn[k]) <= 1e-9 and stuck > len(r)
        if ear or flat:
            if ear:
                out.append((r[k - 1], r[k], r[(k + 1) % len(r)]))
            del r[k], turn[k]
            n = len(r)
            turn[(k - 1) % n], turn[k % n] = corner((k - 1) % n), corner(k % n)
            stuck = 0
            k += 1  # move on, so the ears spread round the plate
        else:
            k += 1
            stuck += 1
            if stuck > 2 * len(r) + 2:
                raise ValueError("outline crosses itself")
    out.append((r[0], r[1], r[2]))
    return np.array(out)


# --------------------------------------------------------------------- plies
@dataclass
class Ply:
    """One flat thickness: ``outline`` in (u, v), standing from ``origin``
    along the unit normal ``w`` by ``t``."""

    outline: np.ndarray
    t: float
    origin: np.ndarray
    u: np.ndarray
    v: np.ndarray
    w: np.ndarray
    holes: List[Tuple[float, float, float]] = field(default_factory=list)
    bores: List[Tuple[float, float, float]] = field(default_factory=list)
    #: outline to measure edge distance from, when one side is not a free edge
    free: Optional[np.ndarray] = None

    def local(self, p: np.ndarray) -> np.ndarray:
        d = p - self.origin
        return np.stack([d @ self.u, d @ self.v, d @ self.w], axis=-1)

    @property
    def volume(self) -> float:
        cut = sum(math.pi / 4 * d * d for _, _, d in self.holes + self.bores)
        return (polygon_area([tuple(p) for p in self.outline]) - cut) * self.t

    def mesh(self, sides: int = 8) -> Tuple[np.ndarray, np.ndarray]:
        k = 2 * math.pi * (np.arange(sides) + 0.5) / sides
        r = 1 / math.cos(math.pi / sides)
        loops = [np.c_[x + d / 2 * r * np.cos(k), y + d / 2 * r * np.sin(k)] for x, y, d in self.holes + self.bores]
        p, tri = pierced([tuple(q) for q in self.outline], loops)
        n = len(p)
        vs = [np.c_[p, np.zeros(n)], np.c_[p, np.full(n, self.t)]]
        fs = [tri[:, ::-1], tri + n]
        m = 2 * n
        o = p[: len(self.outline)]
        for a, b in zip(o, np.roll(o, -1, 0)):
            vs.append(np.array([[*a, 0], [*b, 0], [*b, self.t], [*a, self.t]]))
            fs.append(np.array([[0, 1, 2], [0, 2, 3]]) + m)
            m += 4
        i = np.arange(sides)
        j = (i + 1) % sides
        for h in loops:
            vs.append(np.r_[np.c_[h, np.zeros(sides)], np.c_[h, np.full(sides, self.t)]])
            fs.append(np.r_[np.c_[i, j + sides, j], np.c_[i, i + sides, j + sides]] + m)
            m += 2 * sides
        v = np.concatenate(vs)
        return self.origin + v[:, :1] * self.u + v[:, 1:2] * self.v + v[:, 2:] * self.w, np.concatenate(fs)


@dataclass
class _Part:
    label: str
    plies: List[Ply]
    color: str
    material: str
    kw: Dict[str, Any]


@dataclass
class _Group:
    label: str
    points: np.ndarray
    axis: np.ndarray
    d: float
    kind: str
    hole: float
    starts: np.ndarray = field(default_factory=lambda: np.zeros((0, 3)))
    grips: np.ndarray = field(default_factory=lambda: np.zeros(0))
    crossed: List[List[Tuple[int, int]]] = field(default_factory=list)


def _unit(v: Sequence[float]) -> np.ndarray:
    a = np.asarray(v, float)
    return a / np.linalg.norm(a)


class Joint:
    """Plies and fasteners of one connection."""

    def __init__(self, name: str, color: str = "#c0362c", rivet_color: str = "#7d2a1c") -> None:
        self.name, self.color, self.rivet_color = name, color, rivet_color
        self.parts: List[_Part] = []
        self.groups: List[_Group] = []
        self._solved = False

    # -- plies
    def plate(self, label: str, outline: Sequence[Pt], t: float, origin: Sequence[float], u: Sequence[float] = (1, 0, 0), w: Sequence[float] = (0, 0, 1), color: Optional[str] = None, material: str = "structural steel", **kw: Any) -> "Joint":
        """A plate: ``outline`` in (u, w x u) from ``origin``, ``t`` along ``w``."""
        return self._add(label, [self._ply(outline, t, origin, u, w)], color, material, kw)

    def angle(self, label: str, a: Sequence[float], b: Sequence[float], leg1: Sequence[float], leg2: Sequence[float], size: Tuple[float, float, float], color: Optional[str] = None, material: str = "structural steel", **kw: Any) -> "Joint":
        """A rolled angle with its heel on a-b. ``leg1`` and ``leg2`` are the
        directions the legs reach, ``size`` their lengths and thickness."""
        a, b = np.asarray(a, float), np.asarray(b, float)
        x, y, z = _unit(leg1), _unit(leg2), _unit(b - a)
        ln = float(np.linalg.norm(b - a))
        l1, l2, t = size
        plies = [self._along(a, z, x, y, 0, l1, t, ln), self._along(a, z, y, x, t, l2, t, ln)]
        plies[1].free = self._along(a, z, y, x, 0, l2, t, ln).outline
        return self._add(label, plies, color, material, kw)

    def section(self, label: str, a: Sequence[float], b: Sequence[float], x: Sequence[float], y: Sequence[float], walls: Sequence[Tuple[float, float, float, float]], color: Optional[str] = None, material: str = "structural steel", **kw: Any) -> "Joint":
        """A rolled or plated section swept from a to b, wall by wall. Each
        wall is a box (x0, y0, x1, y1) in the ``x``, ``y`` axes; its thin side
        is the one fasteners cross."""
        a, b = np.asarray(a, float), np.asarray(b, float)
        x, y, z = _unit(x), _unit(y), _unit(b - a)
        ln = float(np.linalg.norm(b - a))
        plies = []
        for x0, y0, x1, y1 in walls:
            if x1 - x0 < y1 - y0:
                plies.append(self._along(a + x * x0, z, y, x, y0, y1, x1 - x0, ln))
            else:
                plies.append(self._along(a + y * y0, z, x, y, x0, x1, y1 - y0, ln))
        return self._add(label, plies, color, material, kw)

    def _along(self, a, z, reach, w, r0, r1, t, ln) -> Ply:
        """A wall from a along z, spanning r0..r1 on ``reach``, thick on w."""
        s = 1 if np.dot(np.cross(w, z), reach) > 0 else -1
        lo, hi = sorted((s * r0, s * r1))
        return self._ply([(0, lo), (ln, lo), (ln, hi), (0, hi)], t, a, z, w)

    def _ply(self, outline, t, origin, u, w) -> Ply:
        if t <= 0:
            raise ValueError("a ply needs a thickness")
        o = np.asarray(outline, float)
        if signed_area([tuple(p) for p in o]) < 0:
            o = o[::-1]
        u, w = _unit(u), _unit(w)
        if abs(u @ w) > 1e-6:
            raise ValueError("u must lie in the plate")
        return Ply(o, float(t), np.asarray(origin, float), u, np.cross(w, u), w)

    def _add(self, label, plies, color, material, kw) -> "Joint":
        self.parts.append(_Part(label, plies, color or self.color, material, kw))
        self._solved = False
        return self

    # -- fasteners
    def fasten(self, label: str, points: Any, axis: Sequence[float], d: float, kind: str = "rivet", clearance: Optional[float] = None) -> "Joint":
        """Fasteners of shank ``d`` through ``points`` along ``axis``. Holes
        are 1.6 mm (1/16 in) larger unless ``clearance`` says otherwise."""
        if kind not in HEAD:
            raise ValueError("kind is rivet or bolt")
        p = np.asarray(points, float).reshape(-1, 3)
        self.groups.append(_Group(label, p, _unit(axis), float(d), kind, d + (1.6 if clearance is None else clearance)))
        self._solved = False
        return self

    def bore(self, label: str, points: Any, axis: Sequence[float], d: float) -> "Joint":
        """Open holes, such as a passage for a rope, in every ply that lies
        under ``points`` and belongs to a part whose label starts with ``label``.
        A hole that runs over a straight edge leaves a notch."""
        p, axis = np.asarray(points, float).reshape(-1, 3), _unit(axis)
        for part in self.parts:
            for q in part.plies if part.label.startswith(label) else ():
                if abs(q.w @ axis) > 0.999:
                    for c in q.local(p)[:, :2]:
                        if _edge_distance(c[None], q.outline)[0] <= d / 2:
                            q.outline = _notched(q.outline, c, d / 2)
                        elif _inside(c[None], q.outline)[0]:
                            q.bores.append((float(c[0]), float(c[1]), float(d)))
        self._solved = False
        return self

    def solve(self) -> "Joint":
        """Find the stack each fastener holds and drill it."""
        if self._solved:
            return self
        plies = [(i, k, q) for i, part in enumerate(self.parts) for k, q in enumerate(part.plies)]
        for *_, q in plies:
            q.holes = []
        for g in self.groups:
            n = len(g.points)
            hits: List[List[Tuple[float, float, int, int]]] = [[] for _ in range(n)]
            for i, k, q in plies:
                c = float(q.w @ g.axis)
                if abs(c) < 0.999:
                    continue
                loc = q.local(g.points)
                ok = _inside(loc[:, :2], q.outline)
                for m in np.flatnonzero(ok):
                    s = sorted((-loc[m, 2] * c, (q.t - loc[m, 2]) * c))
                    hits[m].append((s[0], s[1], i, k))
            g.starts, g.grips, g.crossed = np.zeros((n, 3)), np.zeros(n), []
            for m, h in enumerate(hits):
                h.sort()
                stacks: List[List[Tuple[float, float, int, int]]] = []
                for s in h:
                    if stacks and s[0] - max(e[1] for e in stacks[-1]) < 0.5:
                        if s[0] < max(e[1] for e in stacks[-1]) - 0.5:
                            raise ValueError(f"{self.name}: {self.parts[s[2]].label} overlaps another ply at {g.points[m].round(1).tolist()}")
                        stacks[-1].append(s)
                    else:
                        stacks.append([s])
                own = [s for s in stacks if s[0][0] - 0.5 <= 0 <= max(e[1] for e in s) + 0.5]
                if not own or len(own[0]) < 2:
                    raise ValueError(f"{self.name}: {g.label} at {g.points[m].round(1).tolist()} holds {len(own[0]) if own else 0} plies")
                lo, hi = own[0][0][0], max(e[1] for e in own[0])
                g.starts[m], g.grips[m] = g.points[m] + g.axis * lo, hi - lo
                g.crossed.append([(i, k) for _, _, i, k in own[0]])
                for _, _, i, k in own[0]:
                    q = self.parts[i].plies[k]
                    x, y, _ = q.local(g.points[m])
                    q.holes.append((float(x), float(y), g.hole))
        self._solved = True
        return self

    # -- results
    def count(self) -> Dict[str, int]:
        """Fasteners by label."""
        out: Dict[str, int] = {}
        for g in self.groups:
            out[g.label] = out.get(g.label, 0) + len(g.points)
        return out

    def grips(self) -> Dict[Tuple[str, float, float], int]:
        """Fasteners by (kind, diameter, grip): what an order lists."""
        self.solve()
        out: Dict[Tuple[str, float, float], int] = {}
        for g in self.groups:
            for q in g.grips:
                k = (g.kind, round(g.d, 1), round(float(q), 1))
                out[k] = out.get(k, 0) + 1
        return dict(sorted(out.items()))

    def check(self) -> List[str]:
        """Fasteners too close to an edge or to each other, by the minimum
        distances of EN 1993-1-8 Table 3.3. Empty when all pass."""
        self.solve()
        bad = []
        for part in self.parts:
            for q in part.plies:
                if not q.holes:
                    continue
                h = np.array(q.holes)
                gap = _edge_distance(h[:, :2], q.outline if q.free is None else q.free) - MIN_EDGE * h[:, 2]
                if gap.min() < -0.5:
                    bad.append(f"{part.label}: {int((gap < -0.5).sum())} holes under the edge distance, worst by {-gap.min():.1f} mm")
                d = np.linalg.norm(h[:, None, :2] - h[None, :, :2], axis=2) + np.eye(len(h)) * 1e9
                near = d.min(1) - MIN_PITCH * h[:, 2]
                if near.min() < -0.5:
                    bad.append(f"{part.label}: {int((near < -0.5).sum())} holes under the spacing, worst by {-near.min():.1f} mm")
        return bad

    def tree(self, pull: Optional[Dict[str, Sequence[float]]] = None) -> Tree:
        """The drawing. ``pull`` moves the parts whose label starts with a key
        by a vector, and leaves out the fasteners that held them."""
        self.solve()
        pull = pull or {}
        shift = [next((np.asarray(v, float) for k, v in pull.items() if p.label.startswith(k)), None) for p in self.parts]
        t = Tree(self.name)
        for part, s in zip(self.parts, shift):
            p = Piece(part.label, part.material, part.color, **part.kw)
            vs, fs, m = [], [], 0
            for q in part.plies:
                v, f = q.mesh()
                vs.append(v)
                fs.append(f + m)
                m += len(v)
            p.mesh(np.concatenate(vs), np.concatenate(fs))
            p.volume = sum(q.volume for q in part.plies)
            t.add(p, (0, 0, 0) if s is None else tuple(s))
        for g in self.groups:
            keep = [m for m, c in enumerate(g.crossed) if all(shift[i] is None for i, _ in c)]
            if not keep:
                continue
            p = Piece(g.label, "structural steel", self.rivet_color, qty=len(keep))
            v, f, vol = _fasteners(g, keep)
            p.mesh(v, f)
            p.volume = vol
            t.add(p)
        return t


def _fasteners(g: _Group, keep: Sequence[int]) -> Tuple[np.ndarray, np.ndarray, float]:
    """Heads, shanks and nuts of the kept fasteners as one mesh."""
    z = g.axis
    x = _unit(np.cross(z, (0, 0, 1) if abs(z[2]) < 0.9 else (1, 0, 0)))
    y = np.cross(z, x)
    vs, fs, vol, m = [], [], 0.0, 0
    dk, hk = HEAD[g.kind][0] * g.d, HEAD[g.kind][1] * g.d
    for i in keep:
        L = g.grips[i]
        if g.kind == "rivet":
            r = dk / 2
            dome = [(r, 0.0), (r * 0.8, hk * 0.62), (r * 0.42, hk * 0.92)]
            solids = [(8, [(q, -h) for q, h in dome[::-1]]), (8, [(g.d / 2, 0.0), (g.d / 2, L)]), (8, [(q, L + h) for q, h in dome])]
            cap = math.pi * hk * (3 * r * r + hk * hk) / 6
            vol += 2 * cap + math.pi / 4 * g.d**2 * L
        else:
            c, wr, wt = dk / 2 / math.cos(math.pi / 6), WASHER[0] * g.d / 2, WASHER[1] * g.d
            end = L + 2 * wt + NUT * g.d
            solids = [
                (6, [(c, -hk - wt), (c, -wt)]),
                (12, [(wr, -wt), (wr, 0.0)]),
                (8, [(g.d / 2, 0.0), (g.d / 2, end - wt + 0.2 * g.d)]),
                (12, [(wr, L), (wr, L + wt)]),
                (6, [(c, L + wt), (c, L + wt + NUT * g.d)]),
            ]
            hexa = 6 * math.tan(math.pi / 6) * (dk / 2) ** 2
            vol += hexa * (hk + NUT * g.d) + math.pi / 4 * g.d**2 * end + 2 * math.pi * (wr**2 - g.d**2 / 4) * wt
        for n, prof in solids:
            a = 2 * math.pi * np.arange(n) / n
            for (r0, h0), (r1, h1) in zip(prof, prof[1:]):
                ring = [g.starts[i] + np.outer(r * np.cos(a), x) + np.outer(r * np.sin(a), y) + z * h for r, h in ((r0, h0), (r1, h1))]
                vs.append(np.concatenate(ring))
                k = np.arange(n)
                j = (k + 1) % n
                fs.append(np.r_[np.c_[k, j, j + n], np.c_[k, j + n, k + n]] + m)
                m += 2 * n
            for (r, h), up in ((prof[0], False), (prof[-1], True)):
                vs.append(g.starts[i] + np.outer(r * np.cos(a), x) + np.outer(r * np.sin(a), y) + z * h)
                k = np.arange(1, n - 1)
                f = np.c_[np.zeros_like(k), k, k + 1]
                fs.append((f if up else f[:, ::-1]) + m)
                m += n
    return np.concatenate(vs), np.concatenate(fs), vol


def staggered(lines: Sequence[float], start: float, stop: float, pitch: float) -> List[Tuple[float, float]]:
    """(along, across) positions on parallel gauge lines, every other line
    set over by half a pitch."""
    out = []
    for k, g in enumerate(lines):
        s = start + (pitch / 2 if k % 2 else 0.0)
        while s <= stop + 1e-6:
            out.append((s, g))
            s += pitch
    return out


__all__ = ["HEAD", "Joint", "MIN_EDGE", "MIN_PITCH", "Ply", "pierced", "rect", "staggered"]
