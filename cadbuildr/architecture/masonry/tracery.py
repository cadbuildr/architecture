"""Tracery and stained glass: rose windows and pointed windows.

Elevation frame: X across, Z up, the outer face of the stone on y = 0, the
thickness toward +Y. A rose is centred on the origin; a traceried window
stands on its sill. Colours are data of the building: every pane takes its
colour from ``palette(ring, light, band)``.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Callable, List, Sequence, Tuple

from cadbuildr.foundation import Part

from ..elements import ArchitectureError
from . import _kit as k
from .arches import ArchProfile, arch
from .ashlar import Stones, crossings, polygon_area
from .tree import Group, item

Pt = Tuple[float, float]
Outline = Tuple[Tuple[Pt, ...], Tuple[float, ...]]
Palette = Callable[[int, int, int], str]
LIGHTS = ("petal", "round", "spoke")


@dataclass(frozen=True)
class RoseRing:
    """``count`` lights between radii ``inner`` and ``outer``.

    ``kind``: ``petal`` (straight sides, round outer head), ``round``
    (circles) or ``spoke`` (both ends arcs of the ring). ``phase`` turns the
    ring by that share of one light."""

    count: int
    inner: float
    outer: float
    kind: str = "petal"
    phase: float = 0.0


def sample(o: Outline, n: int = 6) -> List[Pt]:
    """Points of a closed outline, its arcs split into ``n`` chords."""
    pts, bul = o
    out = []
    for i, p in enumerate(pts):
        q, b = pts[(i + 1) % len(pts)], bul[i] if bul else 0.0
        out.append(tuple(p))
        if abs(b) > 1e-9:
            c, sweep = math.dist(p, q), 4 * math.atan(b)
            r = c / (2 * math.sin(sweep / 2))
            mx, my = (p[0] + q[0]) / 2, (p[1] + q[1]) / 2
            d = r * math.cos(sweep / 2)
            ux, uy = (q[0] - p[0]) / c, (q[1] - p[1]) / c
            cx, cy = mx - uy * d, my + ux * d
            a = math.atan2(p[1] - cy, p[0] - cx)
            out += [(cx + abs(r) * math.cos(a + sweep * j / n), cy + abs(r) * math.sin(a + sweep * j / n)) for j in range(1, n)]
    return out


def ring_light(g: RoseRing, bar: float) -> Outline:
    """Outline of the ring's first light, on the +X axis, ``bar`` of stone
    between neighbours."""
    s = math.sin(math.pi / g.count)
    lo, hi = g.inner + bar / 2, g.outer - bar / 2
    if g.kind == "round":
        mid = (lo + hi) / 2
        r = min((hi - lo) / 2, mid * s - bar / 2)
        if r <= 0:
            raise ArchitectureError(f"rose ring {g}: no room for the lights")
        return ((mid - r, 0.0), (mid + r, 0.0)), (1.0, 1.0)
    w0 = lo * s - bar / 2
    if w0 <= 0:
        raise ArchitectureError(f"rose ring {g}: the lights close at radius {lo:g}")
    if g.kind == "spoke":
        w1 = hi * s - bar / 2
        a0, a1 = math.asin(w0 / lo), math.asin(w1 / hi)
        x0, x1 = lo * math.cos(a0), hi * math.cos(a1)
        return ((x0, -w0), (x1, -w1), (x1, w1), (x0, w0)), (0.0, math.tan(a1 / 2), 0.0, -math.tan(a0 / 2))
    if g.kind != "petal":
        raise ArchitectureError(f"rose light kind must be one of {LIGHTS}")
    x1 = (hi + bar / 2 / (1 + s)) / (1 + s)  # the round head stops at hi
    w1 = min(x1 * s - bar / 2, hi - lo)
    return ((lo, -w0), (hi - w1, -w1), (hi - w1, w1), (lo, w0)), (0.0, 1.0, 0.0, 0.0)


def turn(o: Outline, deg: float) -> Outline:
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    return tuple((x * c - y * s, x * s + y * c) for x, y in o[0]), o[1]


class TraceryPlate(Part):
    """Stone plate: an outline with lights cut through it, and a narrower
    ``roll`` standing proud of the face round the edge of each light."""

    def __init__(self, outline: Outline, lights: Sequence[Outline], thickness: float, bar: float = 0.0):
        k.prism_y(self, outline[0], 0.0, thickness, outline[1])
        for pts, b in lights:
            k.prism_y(self, pts, -1.0, thickness + 1.0, b, cut=True)
        area = polygon_area(sample(outline, 24)) - sum(polygon_area(sample(o, 12)) for o in lights)
        self.stones = Stones(max(1, 2 * len(lights) + round(math.sqrt(area) / 600)), area * thickness * 1e-9)


class GlassPane(Part):
    """One pane or panel of glass, ``thickness`` thick, in the plane of the
    window. ``area_m2`` is its glazed area."""

    def __init__(self, points: Sequence[Pt], bulges: Sequence[float] = (), thickness: float = 8.0):
        k.prism_y(self, points, 0.0, thickness, list(bulges) or None)
        self.area_m2 = polygon_area(sample((tuple(points), tuple(bulges)), 12)) * 1e-6


def bands(o: Outline, n: int, gap: float = 0.0) -> List[List[Pt]]:
    """Cut a light into ``n`` panels up its longest direction (Z for a
    window light), ``gap`` left for the saddle bars."""
    p = sample(o, 10)
    z0, z1 = min(q[1] for q in p), max(q[1] for q in p)
    out = []
    for i in range(n):
        a, b = z0 + (z1 - z0) * i / n + gap / 2, z0 + (z1 - z0) * (i + 1) / n - gap / 2
        left, right = [], []
        for j in range(9):
            z = min(max(a + (b - a) * j / 8, z0 + 1e-3), z1 - 1e-3)
            run = crossings(p, z)
            if run:
                left.append((run[0][0], z))
                right.append((run[-1][1], z))
        if len(left) > 1:
            q = right + left[::-1]
            if polygon_area(q) > 1.0:
                out.append([v for u, v in enumerate(q) if u == 0 or math.dist(v, q[u - 1]) > 1e-3])
    return out


def rose_window(name: str, diameter: float, rings: Sequence[RoseRing], palette: Palette, *, eye: float = 0.0,
                bar: float = 120.0, rim: float = 300.0, thickness: float = 350.0, panels: int = 3,
                stone: dict = {}, glass_alpha: float = 0.75) -> Group:  # fmt: skip
    """A rose window: one stone plate and its glass.

    Args:
        diameter: outside of the stone rim.
        rings: from the eye outward.
        palette: ``palette(ring, light, panel) -> "#rrggbb"``; ring 0 is
            the eye, panel 0 the innermost panel of a light.
        eye: diameter of the round centre light.
        bar: stone between lights; ``rim`` the outer ring of stone.
        panels: panels of glass along each petal or spoke.
    """
    R = diameter / 2
    if rings and rings[-1].outer > R - rim + 1e-6:
        raise ArchitectureError(f"rose: the last ring ({rings[-1].outer:g}) runs into the rim (opening radius {R - rim:g})")
    lights: List[Tuple[int, int, float, Outline]] = []
    if eye:
        e = eye / 2
        lights.append((0, 0, 0.0, (((-e, 0.0), (e, 0.0)), (1.0, 1.0))))
    for i, g in enumerate(rings, 1):
        o = ring_light(g, bar)
        for j in range(g.count):
            lights.append((i, j, 90.0 - 360.0 * (j + g.phase) / g.count, o))
    disc = (((-R, 0.0), (R, 0.0)), (1.0, 1.0))
    cuts = tuple(turn(o, a) for _, _, a, o in lights)
    out = Group(name)
    out.add(item(TraceryPlate, "Rose tracery", outline=disc, lights=cuts, thickness=thickness, bar=bar, **stone))
    y = thickness * .45
    for i, j, a, o in lights:
        # cut each light into panels along its radius, then turn it in place
        if i == 0 or panels < 2 or rings[i - 1].kind == "round":
            parts = [o]
        else:
            flip = tuple((v, u) for u, v in o[0])  # radius up, for bands()
            back = tuple(-b for b in o[1])
            parts = [(tuple((v, u) for u, v in q), ()) for q in bands((flip, back), panels, 15.0)]
        for n, (pts, bul) in enumerate(parts):
            pane = item(GlassPane, "Rose glass", points=tuple((round(u, 2), round(v, 2)) for u, v in pts), bulges=tuple(bul),
                        material="stained glass", color=palette(i, j, n), alpha=glass_alpha)  # fmt: skip
            out.add(pane, m=_spin(a, y))
    return out


def _spin(deg: float, y: float):
    """Turn in the XZ plane, anticlockwise seen from -Y (from outside)."""
    import numpy as np

    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    m = np.eye(4)
    m[0, 0], m[0, 2], m[2, 0], m[2, 2], m[1, 3] = c, -s, s, c, y
    return m


def _shift(o: Outline, x: float, z: float) -> Outline:
    return tuple((u + x, v + z) for u, v in o[0]), o[1]


def window_lights(a: ArchProfile, jamb: float, lights: int, bar: float) -> List[Outline]:
    """Lights of a traceried window: ``lights`` (1, 2, 4...) lancets under
    round oculi, halved again and again (bar tracery). Sill on z = 0."""

    def fill(cx: float, prof: ArchProfile, spring: float, n: int) -> List[Outline]:
        if n == 1:
            p, b = prof.outline(spring)
            return [_shift((tuple(p), tuple(b)), cx, spring)]
        half = (prof.span - bar) / 2
        sub = arch("pointed" if prof.kind != "round" else "round", half, None)
        drop = spring - max(0.0, .15 * prof.span)
        out = []
        for s in (-1, 1):
            out += fill(cx + s * (half + bar) / 2, sub, drop, n // 2)
        # the largest circle on the centre line clear of the arch and lancets
        main = [q for q in prof.points(24)]
        subs = [((half + bar) / 2 + u, v + drop - spring) for u, v in sub.offset(bar).points(24)]
        best = (0.0, 0.0)
        for i in range(1, 120):
            z = prof.rise * i / 120
            d = min(min(math.dist((0, z), q) for q in main) - bar, min(math.dist((0, z), q) for q in subs))
            if min(q[1] for q in subs) < z and d > best[0] and z > subs[0][1]:
                best = (d, z)
        r, z = best
        if r > bar * .6:
            out.append((((cx - r, spring + z), (cx + r, spring + z)), (1.0, 1.0)))
        return out

    if lights < 1 or lights & (lights - 1):
        raise ArchitectureError("window lights must be 1, 2, 4 or 8")
    inner = a.offset(-bar) if lights > 1 else a
    return fill(0.0, inner, jamb, lights)


def tracery_window(name: str, span: float, jamb: float, palette: Palette, *, rise: float = 0.0, kind: str = "pointed",
                   lights: int = 2, bar: float = 120.0, thickness: float = 300.0, panels: int = 8,
                   sill: float = 0.0, stone: dict = {}, glass_alpha: float = 0.75) -> Group:  # fmt: skip
    """A window filling an opening of ``span`` with ``jamb`` to the
    springing: stone tracery and glass panels. ``palette(light, band, 0)``
    colours the panels; oculi follow the lancets in the light order."""
    a = arch(kind, span, rise or None)
    ls = window_lights(a, jamb, lights, bar)
    if lights == 1:  # a frame of bar width round the single light
        q = a.offset(-bar)
        p, b = q.outline(jamb - bar)
        ls = [_shift((tuple(p), tuple(b)), 0.0, jamb)]
    p, b = a.outline(jamb)
    out = Group(name)
    clip = [_raise_sill(o, sill or bar) for o in ls]
    out.add(item(TraceryPlate, "Window tracery", outline=_shift((tuple(p), tuple(b)), 0.0, jamb),
                 lights=tuple(clip), thickness=thickness, bar=bar, **stone))  # fmt: skip
    for i, o in enumerate(clip):
        for n, pts in enumerate(bands(o, panels if len(o[0]) > 2 else 2, 12.0)):
            out.add(item(GlassPane, "Glass panel", points=tuple((round(u, 2), round(v, 2)) for u, v in pts),
                         material="stained glass", color=palette(i, n, 0), alpha=glass_alpha), at=(0, thickness * .45, 0))  # fmt: skip
    return out


def _raise_sill(o: Outline, z: float) -> Outline:
    """Lift the bottom edge of a light to ``z``."""
    lo = min(q[1] for q in o[0])
    if len(o[0]) < 4 or lo >= z:
        return o
    return tuple((u, z if v <= lo + 1e-6 else v) for u, v in o[0]), o[1]


def cycle(*colours: str) -> Palette:
    """A palette that repeats ``colours`` over lights and panels."""
    return lambda ring, light, panel: colours[(ring * 5 + light + 2 * panel) % len(colours)]
