"""Arch profiles: one family of curves for every arched thing in a building.

``arch(kind, span, rise)`` returns an :class:`ArchProfile`: the intrados
from the left springer ``(-span/2, 0)`` over the crown ``(0, rise)`` to the
right springer. Openings, archivolts, ribs, vault cells and tracery lights
are all drawn from it, so they stay concentric.

========== ==================================================================
kind       curve
========== ==================================================================
round      semicircle; ``rise`` is ``span / 2``
segmental  one arc flatter than a semicircle; needs ``rise``
pointed    two-centred, centres on the springing line; ``rise`` defaults to
           the equilateral arch (0.866 span)
four       four-centred (Tudor, Persian / Mughal): a tight arc at the haunch,
           a flat one to the point; needs ``rise``
ogee       a haunch arc and a reversed arc to the point; needs ``rise``
parabolic  parabola; needs ``rise``
catenary   hanging chain, inverted; needs ``rise``
========== ==================================================================

The arc kinds are exact arcs (DXF bulges); parabola and catenary are
polylines of ``SAMPLES`` chords a side.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from functools import lru_cache
from typing import List, Optional, Tuple

from ..elements import ArchitectureError

Pt = Tuple[float, float]
SAMPLES = 24
ARCH_KINDS = ("round", "segmental", "pointed", "four", "ogee", "parabolic", "catenary")


@dataclass(frozen=True)
class Arc:
    """Circular arc from angle ``a0`` to ``a1`` (radians), either sense."""

    cx: float
    cy: float
    r: float
    a0: float
    a1: float

    def at(self, t: float) -> Pt:
        a = self.a0 + (self.a1 - self.a0) * t
        return self.cx + self.r * math.cos(a), self.cy + self.r * math.sin(a)

    @property
    def length(self) -> float:
        return self.r * abs(self.a1 - self.a0)


@dataclass(frozen=True)
class ArchProfile:
    kind: str
    span: float
    rise: float
    arcs: Tuple[Arc, ...] = ()  # left half, springer to crown
    chords: Tuple[Pt, ...] = ()  # left half of a sampled curve

    # -- points -----------------------------------------------------------
    def half(self, n: int = 12) -> List[Pt]:
        """Left half, springer to crown: ``n`` chords an arc, or the
        profile's own chords."""
        if self.chords:
            return list(self.chords)
        out = [self.arcs[0].at(0.0)]
        for a in self.arcs:
            out += [a.at(i / n) for i in range(1, n + 1)]
        return out

    def points(self, n: int = 12) -> List[Pt]:
        """Left springer to right springer."""
        h = self.half(n)
        return h + [(-x, y) for x, y in reversed(h[:-1])]

    def vertices(self) -> Tuple[List[Pt], List[float]]:
        """Vertices left to right and one bulge an edge (exact arcs)."""
        if self.chords:
            p = self.points()
            return p, [0.0] * (len(p) - 1)
        h = [self.arcs[0].at(0.0)] + [a.at(1.0) for a in self.arcs]
        b = [math.tan((a.a1 - a.a0) / 4) for a in self.arcs]
        return h + [(-x, y) for x, y in reversed(h[:-1])], b + b[::-1]

    @property
    def length(self) -> float:
        """Developed length of the intrados."""
        if self.arcs:
            return 2 * sum(a.length for a in self.arcs)
        p = self.points()
        return sum(math.dist(p[i], p[i + 1]) for i in range(len(p) - 1))

    @property
    def area(self) -> float:
        """Area between the curve and the springing line."""
        p = self.points(48)
        return sum((p[i + 1][0] - p[i][0]) * (p[i + 1][1] + p[i][1]) / 2 for i in range(len(p) - 1))

    def y_at(self, x: float) -> float:
        """Height of the intrados at ``x`` from the centre line."""
        x = -abs(x)
        p = self.half(48)
        for (x0, y0), (x1, y1) in zip(p, p[1:]):
            if x0 <= x <= x1 and x1 > x0:
                return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
        return 0.0 if x < 0 else self.rise

    def half_width_at(self, y: float) -> float:
        """Half the clear width at height ``y`` (0 above the crown)."""
        if y <= 0:
            return self.span / 2
        if y >= self.rise:
            return 0.0
        p = self.half(48)
        for (x0, y0), (x1, y1) in zip(p, p[1:]):
            if y0 <= y <= y1 and y1 > y0:
                return -(x0 + (x1 - x0) * (y - y0) / (y1 - y0))
        return 0.0

    # -- derived profiles ---------------------------------------------------
    def offset(self, d: float) -> "ArchProfile":
        """The concentric profile ``d`` outside (extrados), or inside for a
        negative ``d``. Same springing line."""
        if not d:
            return self
        if self.chords:
            h, out = self.half(), []
            for i, (x, y) in enumerate(h):
                a, b = h[max(i - 1, 0)], h[min(i + 1, len(h) - 1)]
                tx, ty = b[0] - a[0], b[1] - a[1]
                if i == len(h) - 1:
                    tx, ty = 1.0, 0.0
                m = math.hypot(tx, ty)
                out.append((x - ty / m * d, y + tx / m * d))
            x0, y0 = out[0]
            out = [(x0, 0.0)] + [q for q in out[1:] if q[1] > 1e-6 and q[0] <= 1e-9]
            return ArchProfile(self.kind, -2 * x0, out[-1][1], (), tuple(out))
        arcs = []
        for a in self.arcs:
            r = a.r + (d if a.a1 < a.a0 else -d)
            if r <= 0:
                raise ArchitectureError(f"{self.kind} arch: cannot offset by {d:g}")
            arcs.append(Arc(a.cx, a.cy, r, a.a0, a.a1))
        first, last = arcs[0], arcs[-1]
        if abs(first.cy) > 1e-6:  # segmental: keep the springing line
            s = -first.cy / first.r
            arcs[0] = Arc(first.cx, first.cy, first.r, math.pi - math.asin(s), first.a1)
            last = arcs[-1]
        c = -last.cx / last.r
        if abs(c) > 1:  # an ogee tip: the offset curves pass each other; close to a spike
            p = [q for n, a in enumerate(arcs) for q in (a.at(i / 12) for i in range(min(n, 1), 13)) if q[0] < 0]
            x, y = p[-1]
            p = tuple(p) + ((0.0, y - 2 * x),)
            return ArchProfile(self.kind, -2 * p[0][0], p[-1][1], (), p)
        e = min((math.acos(c), -math.acos(c), 2 * math.pi - math.acos(c)), key=lambda q: abs(q - last.a1))
        arcs[-1] = Arc(last.cx, last.cy, last.r, last.a0, e)
        x0 = arcs[0].at(0.0)[0]
        return ArchProfile(self.kind, -2 * x0, arcs[-1].at(1.0)[1], tuple(arcs))

    # -- closed outlines ------------------------------------------------------
    def outline(self, jamb: float = 0.0) -> Tuple[List[Pt], List[float]]:
        """Closed opening: the arch on straight jambs reaching ``jamb``
        below the springing line. Returns ``(points, bulges)``."""
        p, b = self.vertices()
        if jamb <= 0:
            return p, b + [0.0]
        s = self.span / 2
        return [(-s, -jamb)] + p + [(s, -jamb)], [0.0] + b + [0.0, 0.0]

    def ring(self, depth: float, jamb: float = 0.0) -> Tuple[List[Pt], List[float]]:
        """Closed band ``depth`` thick outside the arch (an archivolt, a
        rib), on jambs of the same thickness."""
        o = self.offset(depth)
        p, b = self.vertices()
        q, c = o.vertices()
        q, c = q[::-1], [-v for v in reversed(c)]
        if jamb > 0:
            s, t = self.span / 2, o.span / 2
            return (
                [(-s, -jamb)] + p + [(s, -jamb), (t, -jamb)] + q + [(-t, -jamb)],
                [0.0] + b + [0.0, 0.0, 0.0] + c + [0.0, 0.0],
            )
        return p + q, b + [0.0] + c + [0.0]

    # -- stones ---------------------------------------------------------------
    def voussoir_count(self, width: float) -> int:
        """Stones of at most ``width`` along the intrados. A pointed crown
        has a joint on the centre line (even count); the others a keystone
        (odd count)."""
        n = max(1, math.ceil(self.length / width - 1e-9))
        even = self.kind in ("pointed", "four", "ogee")
        return n + (n % 2 if even else 1 - n % 2)

    def voussoirs(self, depth: float, width: float) -> List[List[Pt]]:
        """The four corners of every stone of the ring, left to right."""
        n, p = self.voussoir_count(width), self.points(48)
        q = self.offset(depth).points(48)

        def cut(pts, k):
            ds = [0.0]
            for a, b in zip(pts, pts[1:]):
                ds.append(ds[-1] + math.dist(a, b))
            s, j = ds[-1] * k / n, 0
            while j < len(ds) - 2 and ds[j + 1] < s:
                j += 1
            u = (s - ds[j]) / max(ds[j + 1] - ds[j], 1e-12)
            a, b = pts[j], pts[j + 1]
            return a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u

        return [[cut(p, k), cut(q, k), cut(q, k + 1), cut(p, k + 1)] for k in range(n)]


def _pointed(s: float, h: Optional[float]):
    h = h if h is not None else s * math.sqrt(3) / 2
    if h <= s / 2:
        raise ArchitectureError(f"pointed arch: rise {h:g} must exceed half the span {s:g}; use segmental or four")
    cx = (h * h - s * s / 4) / s
    return h, (Arc(cx, 0.0, cx + s / 2, math.pi, math.pi - math.atan2(h, cx)),)


def _four(s: float, h: float, r1: float, flat: float):
    """Haunch arc radius ``r1``, flat arc radius ``flat``."""
    A = -s / 2 + r1

    def k(q):
        den = 2 * (A * math.cos(q) + h * math.sin(q) - r1)
        return (r1 * r1 - A * A - h * h) / den if den < -1e-12 else math.inf

    lo, hi, want = 0.0, math.pi / 2, flat - r1
    if want <= k(0.0):
        raise ArchitectureError("four-centred arch: flat radius too small for this rise")
    for _ in range(80):
        m = (lo + hi) / 2
        lo, hi = (m, hi) if k(m) < want else (lo, m)
    q, big = lo, k(lo) + r1
    c = (A + (big - r1) * math.cos(q), -(big - r1) * math.sin(q))
    a0 = math.pi - q
    a1 = math.atan2(h - c[1], -c[0])
    return h, (Arc(A, 0.0, r1, math.pi, a0), Arc(c[0], c[1], big, a0, a1))


def _ogee(s: float, h: float, r1: float, turn: float):
    A, q = -s / 2 + r1, math.radians(turn)
    den = 2 * (A * math.cos(q) + h * math.sin(q) - r1)
    k = (A * A + h * h - r1 * r1) / den if den > 1e-9 else -1.0
    if k <= r1:
        raise ArchitectureError("ogee arch: raise the rise or the haunch turn")
    c, r2 = (A - k * math.cos(q), k * math.sin(q)), k - r1
    return h, (
        Arc(A, 0.0, r1, math.pi, math.pi - q),
        Arc(c[0], c[1], r2, -q, math.atan2(h - c[1], -c[0])),
    )


@lru_cache(maxsize=4096)
def arch(kind: str, span: float, rise: Optional[float] = None, *, haunch: float = 0.3,
         flat: float = 1.6, turn: float = 60.0) -> ArchProfile:  # fmt: skip
    """An :class:`ArchProfile`.

    Args:
        kind: one of ``ARCH_KINDS``.
        span: clear width at the springing line.
        rise: springing line to the crown of the intrados.
        haunch: haunch radius as a share of the span (``four``, ``ogee``).
        flat: radius of the flat arc as a share of the span (``four``).
        turn: degrees the haunch arc turns before it reverses (``ogee``).
    """
    s = float(span)
    if s <= 0:
        raise ArchitectureError("arch span must be > 0")
    if kind not in ARCH_KINDS:
        raise ArchitectureError(f"arch kind must be one of {ARCH_KINDS}, got {kind!r}")
    if kind == "round":
        if rise is not None and abs(rise - s / 2) > 1e-6 * s:
            raise ArchitectureError("a round arch rises half its span; use segmental or pointed")
        return ArchProfile(kind, s, s / 2, (Arc(0.0, 0.0, s / 2, math.pi, math.pi / 2),))
    if kind == "pointed":
        h, arcs = _pointed(s, rise)
        return ArchProfile(kind, s, h, arcs)
    if rise is None or rise <= 0:
        raise ArchitectureError(f"a {kind} arch needs a rise > 0")
    h = float(rise)
    if kind == "segmental":
        if h >= s / 2:
            raise ArchitectureError("a segmental arch rises less than half its span")
        r = (s * s / 4 + h * h) / (2 * h)
        a = math.asin((r - h) / r)
        return ArchProfile(kind, s, h, (Arc(0.0, h - r, r, math.pi - a, math.pi / 2),))
    if kind == "four":
        h, arcs = _four(s, h, haunch * s, flat * s)
        return ArchProfile(kind, s, h, arcs)
    if kind == "ogee":
        h, arcs = _ogee(s, h, haunch * s, turn)
        return ArchProfile(kind, s, h, arcs)
    xs = [-s / 2 * (1 - i / SAMPLES) for i in range(SAMPLES + 1)]
    if kind == "parabolic":
        ys = [h * (1 - (2 * x / s) ** 2) for x in xs]
    else:  # catenary: h = a (cosh(s / 2a) - 1)
        lo, hi = s / 1400, s * s / h + s
        for _ in range(200):
            a = (lo + hi) / 2
            lo, hi = (a, hi) if a * (math.cosh(s / 2 / a) - 1) > h else (lo, a)
        ys = [h - a * (math.cosh(x / a) - 1) for x in xs]
    ys[0] = 0.0
    return ArchProfile(kind, s, h, (), tuple(zip(xs, ys)))


def cusped(profile: ArchProfile, foils: int, jamb: float = 0.0, depth: float = 0.35):
    """Cusped (multifoil) opening: ``foils`` arcs (odd) strung along the
    profile, ``depth`` the sagitta over half the chord. ``(points, bulges)``."""
    if foils < 3 or foils % 2 == 0:
        raise ArchitectureError("a cusped arch needs an odd number of foils, 3 or more")
    p = profile.points(48)
    ds = [0.0]
    for a, b in zip(p, p[1:]):
        ds.append(ds[-1] + math.dist(a, b))
    cusps = []
    for k in range(foils + 1):
        s, j = ds[-1] * k / foils, 0
        while j < len(ds) - 2 and ds[j + 1] < s:
            j += 1
        u = (s - ds[j]) / (ds[j + 1] - ds[j])
        cusps.append((p[j][0] + (p[j + 1][0] - p[j][0]) * u, p[j][1] + (p[j + 1][1] - p[j][1]) * u))
    b = [-depth] * foils
    if jamb <= 0:
        return cusps, b + [0.0]
    s = profile.span / 2
    return [(-s, -jamb)] + cusps + [(s, -jamb)], [0.0] + b + [0.0, 0.0]
