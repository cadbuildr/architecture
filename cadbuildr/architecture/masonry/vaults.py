"""Rib vaults: four- and six-part bays, severies, ribs and bosses.

Bay frame: X along the vessel, Y across it, the bay centred on the origin,
the springing plane on z = 0. A severy is the web between a wall arch and
the two ribs that meet at the crown; its sections are pointed arches between
those ribs, so the web lands on them all along.
"""

from __future__ import annotations

import math
from typing import Optional

from cadbuildr.foundation import Part

from . import _kit as k
from .arches import arch
from .ashlar import Bond, count_area
from .tree import Group, item
from .walls import ArchRing

BOND = Bond(course=200, block=400, bed=200)


class Severy(Part):
    """One web. Crown at the origin of XY, the wall arch in the plane
    x = ``reach`` from ``ya`` to ``yb``, springing plane on z = 0.

    Args:
        reach: crown to wall plane.
        ya, yb: the two springers on the wall plane, ``ya < yb``.
        crown: height of the crown (both ribs meet there).
        wall_rise: height of the wall arch.
        kind: arch profile of the ribs and the wall arch.
        thickness: web thickness.
        steps, chords: loft sections, and chords in half a section.
    """

    def __init__(self, reach: float, ya: float, yb: float, crown: float, wall_rise: float,
                 kind: str = "pointed", thickness: float = 200.0, steps: int = 8, chords: int = 7, bond: Bond = BOND):  # fmt: skip
        rib = {y: _curve(kind, 2 * math.hypot(reach, y), crown) for y in (ya, yb)}
        wall = _curve(kind, yb - ya, wall_rise)
        sections, area, prev = [], 0.0, None
        for i in range(steps + 1):
            t = 0.02 + 0.98 * i / steps
            a, b = ya * t, yb * t
            za, zb = (rib[y](math.hypot(reach, y) * t) for y in (ya, yb))
            zc = crown + (wall_rise - crown) * t
            m, w = (a + b) / 2, (b - a) / 2
            pts = []
            for j in range(-chords, chords + 1):
                u = j / chords  # -1 at rib a, 0 at the ridge, 1 at rib b
                z0 = za if u < 0 else zb
                # even spacing in angle keeps the steep haunch smooth
                v = math.copysign(math.sin(abs(u) * math.pi / 2), u)
                pts.append((m + w * v, z0 + (zc - z0) * wall((yb - ya) / 2 * abs(v)) / wall_rise))
            top = []
            for j, (y, z) in enumerate(pts):
                p, q = pts[max(j - 1, 0)], pts[min(j + 1, len(pts) - 1)]
                ty, tz = q[0] - p[0], q[1] - p[1]
                n = math.hypot(ty, tz) or 1.0
                top.append((y - tz / n * thickness * min(1, 4 * t), z + ty / n * thickness))
            sections.append((reach * t, pts + top[::-1]))
            girth = sum(math.dist(p, q) for p, q in zip(pts, pts[1:]))
            if prev:
                rise = math.hypot(reach * (t - prev[1]), zc - prev[2])
                area += (girth + prev[0]) / 2 * rise
            prev = (girth, t, zc)
        k.loft_x(self, sections)
        self.stones = count_area(area, thickness, bond)


def _curve(kind: str, span: float, rise: float):
    """Height of a rib over its springing line at ``x`` from its centre. A
    rib lower than a semicircle is segmental-pointed: the pointed profile
    scaled to the rise."""
    if kind == "round" or rise <= span / 2 * 1.001:
        return lambda x: rise * math.sqrt(max(0.0, 1 - (2 * x / span) ** 2))
    a = arch(kind, span, rise)
    return a.y_at


class RibArc(Part):
    """A rib in the XZ plane, centred, following the same curve as the
    severies; ``depth`` hangs below the web and ``up`` runs into it."""

    def __init__(self, span: float, rise: float, depth: float, width: float, kind: str = "pointed", up: float = 60.0, n: int = 20):
        f = _curve(kind, span, rise)
        xs = [-span / 2 * math.cos(math.pi * i / (2 * n)) for i in range(2 * n + 1)]
        pts = [(x, f(abs(x))) for x in xs]
        lo, hi = [], []
        for i, (x, z) in enumerate(pts):
            p, q = pts[max(i - 1, 0)], pts[min(i + 1, 2 * n)]
            tx, tz = q[0] - p[0], q[1] - p[1]
            m = math.hypot(tx, tz)
            nx, nz = -tz / m, tx / m
            if i in (0, 2 * n):
                nx, nz = math.copysign(1.0, x), 0.0
            hi.append((x + nx * up, z + nz * up))
            lo.append((x - nx * depth, z - nz * depth))
        # square roll: the full width above, a narrower nib below
        mid = [((a[0] + 2 * b[0]) / 3, (a[1] + 2 * b[1]) / 3) for a, b in zip(hi, lo)]
        k.prism_y(self, hi + mid[::-1], -width / 2, width / 2)
        k.prism_y(self, hi + lo[::-1], -width / 4, width / 4)
        length = sum(math.dist(p, q) for p, q in zip(pts, pts[1:]))
        self.stones = count_area(length * width, depth, Bond(width, 500, max(depth, 50), 5))


class Boss(Part):
    """Ring boss at the crown, hanging ``drop`` below z = 0."""

    def __init__(self, radius: float, drop: float):
        r, d = float(radius), float(drop)
        k.revolve(self, [(0, 0), (r, 0), (r, -.55 * d), (.92 * r, -.7 * d), (.7 * r, -.8 * d), (.45 * r, -d), (0, -d)])
        from .ashlar import Stones

        self.stones = Stones(1, math.pi * r * r * d * 1e-9)


def rib_vault(name: str, length: float, width: float, rise: float, *, wall_rise: Optional[float] = None,
              transverse_rise: Optional[float] = None, parts: int = 4, kind: str = "pointed",
              rib: tuple = (250.0, 220.0), transverse: tuple = (350.0, 450.0), web: float = 200.0,
              boss: float = 300.0, ends: tuple = (True, False), bond: Bond = BOND, stone: dict = {}, webs: dict = {}) -> Group:  # fmt: skip
    """One vault bay.

    Args:
        length: bay length along X (both sub-bays of a six-part vault).
        width: clear width along Y.
        rise: springing plane to the crown.
        wall_rise: rise of the wall arches (default: ``rise``).
        transverse_rise: rise of the transverse arches (default: ``rise``).
        parts: 4 or 6.
        rib, transverse: ``(depth, width)`` of diagonal ribs and arches.
        ends: draw the transverse arch at x = -length/2 / +length/2, so a row
            of bays shares them.
        stone, webs: finish of the ribs and of the webs, for ``item``.
    """
    if parts not in (4, 6):
        raise ValueError("rib_vault: parts is 4 or 6")
    g, a, b = Group(name), length / 2, width / 2
    wr, tr = wall_rise or rise, transverse_rise or rise
    kw = dict(crown=rise, kind=kind, thickness=web, bond=bond)
    end = item(Severy, "Severy, transverse", reach=a, ya=-b, yb=b, wall_rise=tr, **kw, **webs)
    for rot in (0, 180):
        g.add(end, rot=rot)
    if parts == 4:
        side = item(Severy, "Severy, wall", reach=b, ya=-a, yb=a, wall_rise=wr, **kw, **webs)
        for rot in (90, -90):
            g.add(side, rot=rot)
    else:
        for ya, yb in ((-a, 0.0), (0.0, a)):
            side = item(Severy, "Severy, wall", reach=b, ya=ya, yb=yb, wall_rise=wr, **kw, **webs)
            for rot in (90, -90):
                g.add(side, rot=rot)
        g.add(item(RibArc, "Middle rib", span=width, rise=rise, depth=rib[0], width=rib[1], kind=kind, **stone), rot=90)
    diag = item(RibArc, "Diagonal rib", span=2 * math.hypot(a, b), rise=rise, depth=rib[0], width=rib[1], kind=kind, **stone)
    ang = math.degrees(math.atan2(b, a))
    g.add(diag, rot=ang)
    g.add(diag, rot=-ang)
    if boss:
        g.add(item(Boss, "Boss", radius=boss, drop=rib[0] * 1.3, **stone), at=(0, 0, rise))
    t = item(RibArc, "Transverse arch", span=width, rise=tr, depth=transverse[0], width=transverse[1], kind=kind, **stone)
    for on, x in zip(ends, (-a, a)):
        if on:
            g.add(t, at=(x, 0, 0), rot=90)
    return g


__all__ = ["ArchRing", "Boss", "RibArc", "Severy", "rib_vault"]
