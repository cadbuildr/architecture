"""Columns, compound piers and pinnacles. Base centred on the origin, Z up."""

from __future__ import annotations

import math
from typing import Sequence, Tuple

from cadbuildr.foundation import Part
from cadbuildr.foundation.library import Num

from .._library import part
from . import _kit as k
from .ashlar import Bond, Stones, count_prism

BOND = Bond()


def column_meridian(r: float, height: float, base: float, capital: float, flare: float, top: float = 0.0):
    """(r, z) outline of a column: an Attic base (torus, scotia, torus), a
    shaft of radius ``r`` (``top`` at the neck) and a bell capital under a
    square-edged abacus."""
    t, w = top or r, r * flare
    p = [(0.0, 0.0)]
    if base:
        b = base
        p += [(w, 0), (w, .28 * b), (w * .985, .30 * b)]
        p += [(w * .93 + w * .055 * math.cos(a), .42 * b + .12 * b * math.sin(a)) for a in (-1.2, -.6, 0, .6, 1.2)]
        p += [(r * 1.10, .60 * b), (r * 1.08, .70 * b)]
        p += [(r * 1.10 + r * .05 * math.cos(a), .84 * b + .10 * b * math.sin(a)) for a in (-1.2, -.6, 0, .6, 1.2)]
        p += [(r, base)]
    else:
        p += [(r, 0)]
    if capital:
        c, z = capital, height - capital
        p += [(t, z), (t * 1.08, z + .02 * c), (t * 1.08, z + .07 * c), (t * 1.01, z + .09 * c)]
        p += [(t + (w * .92 - t) * u ** 2.2, z + (.09 + .66 * u) * c) for u in (.2, .4, .6, .8, 1)]
        p += [(w, z + .78 * c), (w, height)]
    else:
        p += [(t, height)]
    return p + [(0.0, height)]


@part(category="Architecture/Masonry", name="Column", configurations={
    "Round pier 1.3 m": dict(radius=650, height=8000, base=700, capital=1100),
    "Shaft": dict(radius=90, height=4000, base=200, capital=300),
})  # fmt: skip
class Column(Part):
    """Round column with base and bell capital.

    Args:
        radius: shaft radius at the foot.
        height: overall height, base and capital included.
        base: height of the base (0 for none).
        capital: height of the capital (0 for none).
        flare: radius of base and abacus over the shaft radius.
        top_radius: shaft radius at the neck (0: no taper).
    """

    def __init__(
        self,
        radius: Num(min=20, max=3000, step=5) = 650,
        height: Num(min=100, max=50000, step=10) = 8000,
        base: Num(min=0, max=4000, step=10) = 700,
        capital: Num(min=0, max=4000, step=10) = 1100,
        flare: Num(min=1.12, max=2.5, step=0.01) = 1.4,
        top_radius: Num(min=0, max=3000, step=5) = 0,
        bond: Bond = BOND,
    ):
        k.revolve(self, column_meridian(float(radius), float(height), float(base), float(capital), float(flare), float(top_radius)))
        body = count_prism(math.pi * radius**2, max(height - base - capital, 1), bond)
        ends = (1 if base else 0) + (1 if capital else 0)
        self.stones = Stones(body.count + ends, body.volume + math.pi * radius**2 * (base + capital) * 1.4e-9)


class CompoundPier(Part):
    """A core with attached shafts, each with its own base and capital, on a
    common plinth.

    Args:
        core: core radius.
        shafts: ``(x, y, radius)`` of each attached shaft.
        height: overall height.
        plinth: plinth height, ``base`` / ``capital`` as in ``Column``.
    """

    def __init__(self, core: float, shafts: Sequence[Tuple[float, float, float]], height: float,
                 plinth: float = 400.0, base: float = 350.0, capital: float = 600.0, bond: Bond = BOND):  # fmt: skip
        reach = max([core] + [math.hypot(x, y) + 1.25 * r for x, y, r in shafts])
        k.prism_z(self, k.flat_ngon(8, 2 * reach), 0, plinth)
        k.cylinder(self, 0, 0, core, plinth, height)
        h = height - plinth
        for x, y, r in shafts:
            m = column_meridian(r, h, base, capital, 1.25)
            # stacked rings: a shaft off the axis is drawn as cylinders
            zs = sorted({round(z, 3) for _, z in m})
            for z0, z1 in ((0, .3 * base), (.3 * base, base), (base, h - capital), (h - capital, h - .25 * capital), (h - .25 * capital, h)):
                f = {0: 1.25, 1: 1.12, 2: 1.0, 3: 1.1, 4: 1.25}[
                    [0, .3 * base, base, h - capital, h - .25 * capital].index(z0)]
                if z1 > z0 and zs:
                    k.cylinder(self, x, y, r * f, plinth + z0, plinth + z1)
        k.prism_z(self, k.flat_ngon(8, 2 * reach), height - .12 * capital, height)
        area = math.pi * core**2 + sum(.6 * math.pi * r * r for _, _, r in shafts)
        self.stones = count_prism(area, height, bond)


class Pinnacle(Part):
    """Square or octagonal turret under a crocketed spirelet and a finial.

    Args:
        width: width across flats of the turret.
        height: overall height; ``shaft`` of it is the turret.
        crockets: rows of crockets up each edge (0 for none).
    """

    def __init__(self, width: float, height: float, shaft: float, sides: int = 4, crockets: int = 5):
        w = float(width)
        k.prism_z(self, k.flat_ngon(sides, w), 0, shaft)
        k.loft_z(self, [(shaft, k.flat_ngon(sides, w * 1.16)), (shaft + .12 * w, k.flat_ngon(sides, w * 1.16)),
                        (height - .3 * w, k.flat_ngon(sides, w * .10))])  # fmt: skip
        k.prism_z(self, k.flat_ngon(sides, w * .34), height - .34 * w, height - .2 * w)
        k.prism_z(self, k.flat_ngon(sides, w * .14), height - .2 * w, height)
        z0, z1 = shaft + .12 * w, height - .3 * w
        for i in range(crockets):
            u = (i + .7) / (crockets + .4)
            r = (w * 1.16 + (w * .10 - w * 1.16) * u) / 2 / math.cos(math.pi / sides)
            z, c = z0 + (z1 - z0) * u, w * .09 * (1.25 - .5 * u)
            for x, y in k.ngon(sides, r + c * .3, 180 / sides):
                k.prism_z(self, k.ngon(6, c, 0, x, y), z, z + 1.5 * c)
        area = polygon = w * w if sides == 4 else .828 * w * w
        self.stones = Stones(max(2, round(height / 450)), (area * shaft + polygon * (height - shaft) / 3) * 1e-9)
