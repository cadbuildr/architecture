"""Simple figures for sculpture programmes: right place, size and identity.

They are stand-ins, not portraits: a robed body with folds, shoulders, head,
arms and the attribute the figure is known by. Feet on z = 0, facing -Y.
Mark them ``placeholder=True`` in ``item``.
"""

from __future__ import annotations

import math
from typing import Sequence, Tuple

from cadbuildr.foundation import Part

from . import _kit as k
from .ashlar import Stones

ATTRIBUTES = ("", "book", "staff", "sword", "cross", "keys", "scroll", "child", "own head", "crozier")
HEADWEAR = ("", "crown", "mitre", "halo", "hood")


def _oval(w: float, d: float, cx: float = 0.0, cy: float = 0.0, folds: int = 0, deep: float = 0.0, n: int = 32):
    out = []
    for i in range(n):
        a = 2 * math.pi * i / n
        q = 1 - deep * (1 - math.cos(folds * a)) / 2 if folds else 1.0
        out.append((cx + w / 2 * q * math.cos(a), cy + d / 2 * q * math.sin(a)))
    return out


class Figure(Part):
    """A standing or seated robed figure.

    Args:
        height: feet to the top of the head (headwear stands above it).
        attribute: one of ``ATTRIBUTES``, held on the figure's right.
        headwear: one of ``HEADWEAR``.
        wings: angel's wings.
        seated: draws the figure enthroned, ``height`` as seated.
        slim: width over the default (jamb statues are narrow).
    """

    def __init__(self, height: float, attribute: str = "", headwear: str = "", wings: bool = False, seated: bool = False, slim: float = 1.0):
        if attribute not in ATTRIBUTES or headwear not in HEADWEAR:
            raise ValueError(f"figure: attribute in {ATTRIBUTES}, headwear in {HEADWEAR}")
        h = float(height)
        w = .27 * h * slim * (1.3 if seated else 1.0)
        d = .19 * h * slim
        F = 9
        if seated:
            k.loft_z(self, [(0, _oval(w, 2 * d, 0, -.35 * d, F, .14)), (.34 * h, _oval(w * .95, 2 * d, 0, -.4 * d, F, .10)),
                            (.42 * h, _oval(w * .9, 1.7 * d, 0, -.3 * d, F, .05)), (.47 * h, _oval(w * .8, d, 0, 0, F, .04))])  # fmt: skip
            k.prism_z(self, k.rect(w * 1.35, 1.3 * d, 0, .75 * d), 0, .62 * h)  # throne
            body = [(.45 * h, .78, .95), (.62 * h, .80, .95), (.74 * h, .92, .92), (.80 * h, .80, .8), (.84 * h, .34, .5)]
        else:
            body = [(0, 1.0, 1.15), (.10 * h, .94, 1.1), (.30 * h, .84, 1.0), (.48 * h, .80, .95), (.60 * h, .74, .9),
                    (.70 * h, .86, .92), (.785 * h, .98, .86), (.83 * h, .80, .7), (.86 * h, .32, .42)]  # fmt: skip
        k.loft_z(self, [(z, _oval(w * a, d * b, 0, 0, F, .13 * max(0.0, 1 - z / (.72 * h)))) for z, a, b in body])
        # head, neck and hair
        hr = .066 * h
        zc = h - 1.2 * hr
        cut = attribute == "own head"
        k.cylinder(self, 0, -.05 * d, .5 * hr, .83 * h, zc - (hr if cut else 0))
        if not cut:
            self._ball(0, -.08 * d, zc, hr * .82, 1.28)
            k.loft_z(self, [(zc - 1.1 * hr, _oval(1.5 * hr, 1.0 * hr, 0, .45 * hr)), (zc + .5 * hr, _oval(1.95 * hr, 1.4 * hr, 0, .35 * hr)), (zc + 1.12 * hr, _oval(1.0 * hr, .9 * hr, 0, .15 * hr))])
        # forearms folded in front
        for s in (-1, 1):
            k.loft_z(self, [(.56 * h, _oval(.22 * w, .4 * d, s * .34 * w, -.42 * d)), (.66 * h, _oval(.28 * w, .5 * d, s * .42 * w, -.18 * d)), (.78 * h, _oval(.24 * w, .5 * d, s * .40 * w, 0))])
        self._ball(-.24 * w, -.62 * d, .575 * h, .03 * h, 1.0)
        self._ball(.24 * w, -.62 * d, .575 * h, .03 * h, 1.0)
        self._attribute(attribute, h, w, d, hr)
        self._headwear(headwear, zc, d, hr)
        if wings:
            for s in (-1, 1):
                p = [(s * .10 * w, .60 * h), (s * .55 * w, .92 * h), (s * .95 * w, .98 * h), (s * 1.0 * w, .72 * h), (s * .85 * w, .42 * h), (s * .55 * w, .26 * h), (s * .30 * w, .40 * h)]
                k.prism_y(self, p if s > 0 else p[::-1], .42 * d, .62 * d)
        self.stones = Stones(1, .55 * w * d * h * 1e-9)

    def _ball(self, x, y, z, r, q):
        n = 8
        k.loft_z(self, [(z + r * q * math.sin(a), _oval(2 * r * math.cos(a), 2 * r * math.cos(a), x, y, n=20))
                        for a in (math.radians(-80 + 160 * i / n) for i in range(n + 1))])  # fmt: skip

    def _attribute(self, a, h, w, d, hr):
        x, y, z = -.30 * w, -.72 * d, .575 * h
        if a == "book":
            k.prism_z(self, k.rect(.30 * w, .16 * d, x + .14 * w, y), z - .02 * h, z + .10 * h)
        elif a == "scroll":
            k.prism_z(self, k.rect(.14 * w, .06 * d, x + .1 * w, y), z - .26 * h, z + .03 * h)
        elif a in ("staff", "crozier", "cross"):
            k.cylinder(self, x - .12 * w, y, .011 * h, .02 * h, 1.02 * h)
            if a == "cross":
                k.prism_z(self, k.rect(.16 * h, .03 * h, x - .12 * w, y), .92 * h, .95 * h)
            if a == "crozier":
                k.prism_y(self, [(x - .12 * w + .035 * h * math.cos(t) + .035 * h, 1.02 * h + .035 * h * math.sin(t)) for t in (math.pi * 2 * i / 12 for i in range(12))], y - .01 * h, y + .01 * h)
        elif a == "sword":
            k.prism_z(self, k.rect(.035 * h, .012 * h, x, y), .06 * h, z + .10 * h)
            k.prism_z(self, k.rect(.13 * h, .02 * h, x, y), z + .03 * h, z + .045 * h)
        elif a == "keys":
            for s in (-1, 1):
                k.prism_z(self, k.rect(.016 * h, .016 * h, x + s * .025 * h, y), z - .02 * h, z + .15 * h)
            k.prism_z(self, k.rect(.08 * h, .02 * h, x, y), z + .11 * h, z + .15 * h)
        elif a == "child":
            c = .24 * h
            k.loft_z(self, [(z, _oval(.4 * c, .34 * c, .26 * w, y)), (z + .5 * c, _oval(.36 * c, .3 * c, .26 * w, y)), (z + .72 * c, _oval(.14 * c, .14 * c, .26 * w, y))])
            self._ball(.26 * w, y, z + .86 * c, .12 * c, 1.15)
        elif a == "own head":
            self._ball(0, y, z + 1.0 * hr, hr * .82, 1.28)

    def _headwear(self, a, zc, d, hr):
        y = -.05 * d
        if a == "crown":
            k.prism_z(self, k.ngon(16, 1.12 * hr, 0, 0, y), zc + .45 * hr, zc + .85 * hr)
            for x, v in k.ngon(8, 1.0 * hr, 0, 0, y):
                k.prism_z(self, k.ngon(4, .17 * hr, 0, x, v), zc + .8 * hr, zc + 1.45 * hr)
        elif a == "mitre":
            k.loft_z(self, [(zc + .5 * hr, _oval(2.1 * hr, 1.7 * hr, 0, y)), (zc + 1.3 * hr, _oval(2.2 * hr, 1.2 * hr, 0, y)), (zc + 2.4 * hr, _oval(.3 * hr, .4 * hr, 0, y))])
        elif a == "halo":
            r = 1.9 * hr
            k.prism_y(self, [(-r, zc + .1 * hr), (r, zc + .1 * hr)], .5 * hr, .72 * hr, [1.0, 1.0])
        elif a == "hood":
            k.loft_z(self, [(zc - 1.3 * hr, _oval(2.6 * hr, 2.0 * hr, 0, .3 * hr)), (zc + .4 * hr, _oval(2.3 * hr, 1.7 * hr, 0, .35 * hr)), (zc + 1.4 * hr, _oval(.8 * hr, .8 * hr, 0, .3 * hr))])


class Gargoyle(Part):
    """Water spout: a crouched beast leaning out along -Y from the wall on
    y = 0, its back on z = 0."""

    def __init__(self, length: float, width: float):
        n, L, w = 10, float(length), float(width)
        pl, secs = self.xz(), []
        for i in range(n + 1):
            u = i / n
            q = .75 + .35 * math.sin(math.pi * u * 1.6) - .28 * u
            secs.append((L * u, _oval(w * q, w * 1.1 * q, 0, -.5 * w + .30 * w * u)))
        k._loft(self, pl, secs)
        for s in (-1, 1):
            k.prism_y(self, [(s * .18 * w, .02 * w), (s * .34 * w, .02 * w), (s * .30 * w, .34 * w)][::s], -.86 * L, -.80 * L)
        self.stones = Stones(1, .6 * w * w * L * 1e-9)


def niche_row(count: int, pitch: float) -> Sequence[Tuple[float, float]]:
    """``(x, angle)`` of ``count`` niches at ``pitch``, centred on x = 0."""
    return [((i - (count - 1) / 2) * pitch, 0.0) for i in range(count)]
