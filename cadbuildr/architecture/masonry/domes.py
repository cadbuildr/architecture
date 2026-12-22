"""Domes, drums, finials and the chhatri. Base centred on the origin, Z up."""

from __future__ import annotations

import math
from typing import List, Optional, Sequence, Tuple

from cadbuildr.foundation import Part
from cadbuildr.foundation.library import Num, OneOf

from .._library import part
from ..elements import ArchitectureError
from . import _kit as k
from .arches import arch
from .ashlar import Bond, Stones, count_revolved
from .piers import Column
from .tree import Group, item
from .walls import CuspedPanel

BOND = Bond()
DOME_KINDS = ("hemisphere", "pointed", "onion")


def dome_meridian(kind: str, radius: float, height: float, bulge: float = 1.0, reverse: float = 1.5, n: int = 14) -> List[Tuple[float, float]]:
    """Outer ``(r, z)`` meridian, base to apex.

    ``hemisphere`` (an ellipse when ``height`` differs from the radius),
    ``pointed`` (two-centred) or ``onion``: from the base radius out to
    ``bulge`` times it, round and over, then reversed to the point on an arc
    of ``reverse`` times the largest radius."""
    r, h = float(radius), float(height)
    if kind == "hemisphere":
        return [(r * math.cos(a), h * math.sin(a)) for a in (math.pi / 2 * i / (2 * n) for i in range(2 * n + 1))]
    if kind == "pointed":
        return [(-x, z) for x, z in arch("pointed", 2 * r, h).half(2 * n)]
    if kind != "onion":
        raise ArchitectureError(f"dome kind must be one of {DOME_KINDS}, got {kind!r}")
    R = r * bulge
    zc = math.sqrt(max(R * R - r * r, 0.0))  # centre of the swelling above the base
    # The reversed arc (centre ``c`` from the swelling's) passes the apex.
    up, c = h - zc, R * (1 + reverse)
    s = (up * up - R * R + 2 * c * R) / (2 * c * up) if up > 0 else 2.0
    if s >= 1:
        raise ArchitectureError(f"onion dome: height {h:g} does not suit radius {R:g}; keep it over the bulge and change reverse")
    q = math.asin(s)
    a0, r2 = -math.acos(min(1.0, r / R)), c - R
    out = [(R * math.cos(a0 + (q - a0) * i / (2 * n)), zc + R * math.sin(a0 + (q - a0) * i / (2 * n))) for i in range(2 * n + 1)]
    cx, cz = c * math.cos(q), zc + c * math.sin(q)
    b0, b1 = math.pi + q, math.atan2(h - cz, -cx)
    b1 += 2 * math.pi if b1 < 0 else 0
    out += [(cx + r2 * math.cos(b0 + (b1 - b0) * i / n), cz + r2 * math.sin(b0 + (b1 - b0) * i / n)) for i in range(1, n + 1)]
    out[-1] = (0.0, h)
    return out


def inset(m: Sequence[Tuple[float, float]], t: float) -> List[Tuple[float, float]]:
    """The meridian ``t`` inside, ending on the axis."""
    out = []
    for i, (r, z) in enumerate(m):
        a, b = m[max(i - 1, 0)], m[min(i + 1, len(m) - 1)]
        tr, tz = b[0] - a[0], b[1] - a[1]
        n = math.hypot(tr, tz) or 1.0
        q = (r - tz / n * t, z + tr / n * t)
        if i == 0:
            q = (r - t, z)
        if q[0] <= 1.0:
            prev = out[-1]
            u = prev[0] / max(prev[0] - q[0], 1e-9)
            out.append((0.0, prev[1] + (q[1] - prev[1]) * u))
            break
        out.append(q)
    return out


@part(category="Architecture/Masonry", name="Dome", configurations={
    "Onion": dict(kind="onion", radius=8000, height=16000, bulge=1.08, thickness=1000),
    "Hemisphere": dict(kind="hemisphere", radius=5000, height=5000, thickness=600),
    "Pointed": dict(kind="pointed", radius=5000, height=7000, thickness=600),
})  # fmt: skip
class Dome(Part):
    """Masonry dome shell.

    Args:
        kind: ``hemisphere``, ``pointed`` or ``onion``.
        radius: outer radius at the springing.
        height: springing to apex, outside.
        thickness: shell thickness (0 draws the dome solid).
        bulge: largest radius over the springing radius (``onion``).
        reverse: radius of the arc to the point over the largest radius
            (``onion``); smaller is more hollow.
    """

    def __init__(
        self,
        kind: OneOf[DOME_KINDS] = "onion",
        radius: Num(min=50, max=40000, step=10) = 8000,
        height: Num(min=50, max=60000, step=10) = 16000,
        thickness: Num(min=0, max=6000, step=10) = 1000,
        bulge: Num(min=1.0, max=1.5, step=0.01) = 1.08,
        reverse: Num(min=0.3, max=8, step=0.1) = 1.5,
        bond: Bond = BOND,
    ):
        m = dome_meridian(kind, radius, height, bulge, reverse)
        inner = inset(m, float(thickness))[::-1] if thickness else [(0.0, 0.0)]
        k.revolve(self, m + inner)
        self.stones = count_revolved(m, float(thickness) or float(radius), bond)


class Ring(Part):
    """A moulded ring, drum or solid of revolution from a closed ``(r, z)``
    outline."""

    def __init__(self, outline: Sequence[Tuple[float, float]], bond: Optional[Bond] = BOND):
        k.revolve(self, list(outline))
        if bond:
            a = [(r, z) for r, z in outline]
            area = sum(a[i][0] * a[(i + 1) % len(a)][1] - a[(i + 1) % len(a)][0] * a[i][1] for i in range(len(a))) / 2
            cr = sum((a[i][0] + a[(i + 1) % len(a)][0]) * (a[i][0] * a[(i + 1) % len(a)][1] - a[(i + 1) % len(a)][0] * a[i][1]) for i in range(len(a))) / (6 * area)
            v = abs(area) * 2 * math.pi * cr
            self.stones = Stones(max(1, round(v / (bond.course * bond.block * bond.bed))), v * 1e-9)


def drum(radius: float, height: float, thickness: float):
    """Closed ``(r, z)`` outline of a plain drum, for :class:`Ring`."""
    return ((radius, 0.0), (radius, float(height)), (radius - thickness, float(height)), (radius - thickness, 0.0))


class Finial(Part):
    """A stem carrying bulbs: ``bulbs`` are ``(centre z, radius, squash)``
    with ``squash`` the height of the bulb over its width. ``lotus`` opens
    an inverted lotus of that radius under it."""

    def __init__(self, height: float, stem: float, bulbs: Sequence[Tuple[float, float, float]], lotus: float = 0.0, lotus_drop: float = 0.0):
        k.revolve(self, [(0, 0), (stem, 0), (stem * .35, height), (0, height)])
        for z, r, q in bulbs:
            k.revolve(self, [(0, z - r * q)] + [(r * math.cos(a), z + r * q * math.sin(a)) for a in (math.pi * (i / 12 - .5) for i in range(1, 12))] + [(0, z + r * q)])
        if lotus:
            d = lotus_drop or .35 * lotus
            k.revolve(self, [(0, -d * .2), (lotus * .55, -d * .35), (lotus * .9, -d * .8), (lotus, -d), (lotus * .97, -d * .6), (lotus * .7, d * .1), (stem * 1.4, d * .45), (0, d * .45)])


class PolygonSlab(Part):
    """A slab on a regular polygon, tapered from ``across`` at the bottom to
    ``top`` at the top; ``hollow`` leaves the middle open."""

    def __init__(self, sides: int, across: float, height: float, top: float = 0.0, hollow: float = 0.0, bond: Bond = BOND):
        t = top or across
        k.loft_z(self, [(0, k.flat_ngon(sides, across)), (height, k.flat_ngon(sides, t))])
        if hollow:
            k.prism_z(self, k.flat_ngon(sides, hollow), -1, height + 1, cut=True)
        area = sides * math.tan(math.pi / sides) * (((across + t) / 4) ** 2 - (hollow / 2) ** 2)
        self.stones = Stones(max(sides, round(area * height / (bond.course * bond.block * bond.bed))), area * height * 1e-9)


class Chhajja(Part):
    """Sloping eaves slab round a polygon: from ``inner`` across flats at
    the top out to ``outer`` at the drip, ``thickness`` thick."""

    def __init__(self, sides: int, inner: float, outer: float, drop: float, thickness: float):
        k.loft_z(self, [(-drop, k.flat_ngon(sides, outer)), (-drop + thickness * .6, k.flat_ngon(sides, outer)), (thickness, k.flat_ngon(sides, inner))])
        k.loft_z(self, [(-drop, k.flat_ngon(sides, outer - 2 * thickness)), (0, k.flat_ngon(sides, inner - 2 * thickness))])
        k.prism_z(self, k.flat_ngon(sides, inner - 2 * thickness), -drop - 1, thickness + 1, cut=True)
        area = sides * math.tan(math.pi / sides) * (outer**2 - inner**2) / 4
        self.stones = Stones(sides * 3, area * thickness * 1e-9)


def chhatri(name: str, across: float, column_height: float, *, sides: int = 8, column: float = 0.0,
            dome: Tuple[str, float, float] = ("onion", 0.0, 1.1), plinth: float = 0.0, stone: dict = {},
            metal: dict = {}, foils: int = 9, eaves: float = 1.45, total: float = 0.0,
            crown: dict = {}) -> Group:  # fmt: skip
    """A domed kiosk: ``sides`` columns on a polygon ``across`` flats,
    cusped arches between them, sloping eaves, a drum, a dome and a finial.

    Args:
        column: shaft radius (default ``across`` / 40).
        dome: ``(kind, height, bulge)``; a height of 0 suits an onion.
        stone, metal: finishes for ``item``.
        eaves: width across the eaves over ``across``.
        total: overall height, finial included; sets the columns instead of
            ``column_height``.
        crown: finish of the dome and its lotus where it is not ``stone``.
    """
    g, w = Group(name), float(across)
    r = column or w / 40
    side = w * math.tan(math.pi / sides)
    kind, dh, bulge = dome
    rd = .44 * w
    big = rd * bulge
    dh = dh or math.sqrt(big**2 - rd**2) + 1.3 * big
    zc = float(column_height)
    if total:
        rest = total - plinth - .45 * w - dh  # what columns and arch heads share
        zc = max(rest / (1.06 + .45), (rest - .62 * side) / 1.06)
        if zc < .3 * w:
            raise ArchitectureError(f"chhatri: {total:g} is too low for a kiosk {w:g} across; give at least {.9 * w + dh + plinth:g}")
    if plinth:
        g.add(item(PolygonSlab, "Chhatri plinth", sides=sides, across=w * 1.12, height=plinth, **stone))
    corner = w / 2 / math.cos(math.pi / sides) - r * 1.6
    post = item(Column, "Chhatri column", radius=r, height=zc, base=3 * r, capital=3 * r, flare=1.5, **stone)
    head = min(.62 * side, .45 * zc)
    panel = item(CuspedPanel, "Cusped arch", width=round(side * .96, 1), height=round(head + .16 * zc, 1), thickness=round(1.4 * r, 1),
                 opening=round(side - 5 * r, 1), jamb=round(.1 * zc, 1), rise=round(max(.8 * head, .56 * (side - 5 * r)), 1) if head < .7 * side else round(.9 * head, 1), foils=foils, **stone)  # fmt: skip
    for i in range(sides):
        a = 360.0 * i / sides
        c = math.radians(a + 180.0 / sides)
        g.add(post, at=(corner * math.cos(c), corner * math.sin(c), plinth), rot=a)
        q = math.radians(a)
        d = w / 2 - .9 * r
        # the panel's outer face looks along -Y; turn it to face outward
        g.add(panel, at=(d * math.cos(q), d * math.sin(q), plinth + zc - .1 * zc), rot=a + 90)
    top = plinth + zc - .1 * zc + head + .16 * zc
    slab = .05 * w
    g.add(item(PolygonSlab, "Chhatri roof slab", sides=sides, across=w * 1.02, height=slab, **stone), at=(0, 0, top))
    g.add(item(Chhajja, "Chhatri eaves", sides=sides, inner=w * 1.02, outer=w * eaves, drop=.09 * w, thickness=.025 * w, **stone), at=(0, 0, top + slab * .4))
    neck = .1 * w
    g.add(item(Ring, "Chhatri drum", outline=((0.0, 0.0), (rd * 1.05, 0.0), (rd * 1.05, neck * .5), (rd, neck * .6), (rd, neck), (0.0, neck)), **(crown or stone)), at=(0, 0, top + slab))
    g.add(item(Dome, "Chhatri dome", kind=kind, radius=rd, height=dh, thickness=.12 * rd, bulge=bulge, **(crown or stone)), at=(0, 0, top + slab + neck))
    f, tip = .3 * w, top + slab + neck + dh
    d = .12 * rd
    lotus = ((0, -.2 * d), (.19 * rd, -.35 * d), (.31 * rd, -.8 * d), (.34 * rd, -d), (.33 * rd, -.6 * d), (.24 * rd, .1 * d), (.07 * rd, .45 * d), (0, .45 * d))
    g.add(item(Ring, "Chhatri lotus", outline=lotus, bond=None, **(crown or stone)), at=(0, 0, tip))
    g.add(item(Finial, "Chhatri finial", height=f, stem=.05 * rd, bulbs=((.3 * f, .12 * rd, 1.0), (.58 * f, .08 * rd, 1.1)), **(metal or stone)), at=(0, 0, tip))
    return g
