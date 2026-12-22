"""Doubly curved and ruled bodies: hyperboloids, helicoids, hypars and the
double-twist column. Z up, axis through the origin."""

from __future__ import annotations

import math
from typing import List, Sequence, Tuple

from cadbuildr.foundation import Part
from cadbuildr.foundation.library import Num

from .._library import part
from ..elements import ArchitectureError
from . import _kit as k
from .ashlar import Bond, Stones, count_prism, count_revolved
from .domes import inset

BOND = Bond()
P3 = Tuple[float, float, float]


def hyperbola(throat: float, end: float, height: float, n: int = 16) -> List[Tuple[float, float]]:
    """(r, z) of a one-sheet hyperboloid from its throat (z = 0) to radius
    ``end`` at ``height``."""
    if end <= throat or throat <= 0:
        raise ArchitectureError("hyperboloid: the end radius must exceed the throat")
    c = height / math.sqrt((end / throat) ** 2 - 1)
    return [(throat * math.sqrt(1 + (height * i / n / c) ** 2), height * i / n) for i in range(n + 1)]


def hyperboloid_rulings(throat: float, end: float, height: float, n: int) -> List[Tuple[P3, P3]]:
    """``n`` straight lines of one family lying on the hyperboloid between
    z = -height and z = +height."""
    q = math.acos(throat / end)
    out = []
    for i in range(n):
        a = 2 * math.pi * i / n
        out.append(((end * math.cos(a - q), end * math.sin(a - q), -height), (end * math.cos(a + q), end * math.sin(a + q), height)))
    return out


@part(category="Architecture/Masonry", name="Hyperboloid shell", configurations={
    "Vault skylight": dict(throat=600, lower=2500, below=1800, upper=1400, above=900, thickness=120),
})  # fmt: skip
class HyperboloidShell(Part):
    """Shell of a one-sheet hyperboloid of revolution, throat on z = 0.

    Args:
        throat: outer radius at the throat.
        lower, below: outer radius ``below`` mm under the throat.
        upper, above: outer radius ``above`` mm over the throat (0: none).
        thickness: shell thickness, inward.
    """

    def __init__(
        self,
        throat: Num(min=20, max=20000, step=10) = 600,
        lower: Num(min=20, max=40000, step=10) = 2500,
        below: Num(min=0, max=40000, step=10) = 1800,
        upper: Num(min=20, max=40000, step=10) = 1400,
        above: Num(min=0, max=40000, step=10) = 900,
        thickness: Num(min=5, max=2000, step=5) = 120,
        bond: Bond = BOND,
    ):
        lo = [(r, -z) for r, z in reversed(hyperbola(throat, lower, below))] if below else []
        hi = hyperbola(throat, upper, above) if above else []
        m = lo + (hi[1:] if lo else hi)
        if not m:
            raise ArchitectureError("hyperboloid: give below or above")
        if thickness >= throat:
            raise ArchitectureError("hyperboloid: thicker than its throat")
        inner = []
        for i, (r, z) in enumerate(m):  # inward along the normal, level at the rims
            (r0, z0), (r1, z1) = m[max(i - 1, 0)], m[min(i + 1, len(m) - 1)]
            n = math.hypot(r1 - r0, z1 - z0)
            inner.append((r - (z1 - z0) / n * thickness, z + (r1 - r0) / n * thickness))
        if min(r for r, _ in inner) <= 0:
            raise ArchitectureError("hyperboloid: the shell closes at the throat; make it thinner")
        k.revolve(self, m + inner[::-1])
        self.stones = count_revolved(m, thickness, bond)


class Rod(Part):
    """Round bar from the origin up +Z, for rulings, ribs and tie rods."""

    def __init__(self, radius: float, length: float, tip: float = 0.0):
        t = tip or radius
        k.revolve(self, [(0, 0), (radius, 0), (t, length), (0, length)])


class HelicoidRamp(Part):
    """Helical ramp or stair soffit: a slab between two radii that climbs
    ``pitch`` a turn. Starts on +X at z = 0, anticlockwise.

    Args:
        inner, outer: radii.
        pitch: climb of one turn.
        turns: number of turns.
        thickness: slab depth, vertically.
        steps: treads a turn (0 draws the smooth slab).
    """

    def __init__(self, inner: float, outer: float, pitch: float, turns: float, thickness: float, steps: int = 0, bond: Bond = BOND):
        n = steps or 24
        total = max(1, round(n * turns))
        q = 2 * math.pi / n
        rise = pitch / n
        for i in range(total):
            a, b = i * q, (i + 1) * q
            pts = [(inner * math.cos(a), inner * math.sin(a)), (outer * math.cos(a), outer * math.sin(a)),
                   (outer * math.cos(b), outer * math.sin(b)), (inner * math.cos(b), inner * math.sin(b))]  # fmt: skip
            t = math.tan(q / 4)
            k.prism_z(self, pts, i * rise - thickness, (i + 1) * rise, [0, t, 0, -t])
        area = math.pi * (outer**2 - inner**2) / n
        self.stones = Stones(total, area * total * (thickness + rise) * 1e-9)


def twisted_star(n: int, radius: float, dent: float, half: float, samples: int):
    """Plan outline common to two copies of an ``n``-lobed star turned
    ``+half`` and ``-half`` radians: ``r = radius (1 - dent (1 - cos(n a)) / 2)``."""

    def r(a):
        return radius * (1 - dent * (1 - math.cos(n * a)) / 2)

    out = []
    for i in range(samples):
        a = 2 * math.pi * i / samples
        out.append((min(r(a - half), r(a + half)), a))
    return [(q * math.cos(a), q * math.sin(a)) for q, a in out]


class DoubleTwistColumn(Part):
    """Column whose plan is the intersection of two equal stars that turn in
    opposite directions as it rises, so the lobes multiply with height.

    Args:
        lobes: points of the star at the foot.
        radius: circumradius at the foot; ``top`` at the head.
        height: overall height.
        twist: degrees each star has turned at the head.
        dent: depth of the hollows over the radius.
        levels: loft sections.
    """

    def __init__(self, lobes: int, radius: float, height: float, twist: float, dent: float = 0.12, top: float = 0.0,
                 levels: int = 24, samples: int = 0, bond: Bond = BOND):  # fmt: skip
        n = samples or 12 * lobes
        t, secs = top or radius, []
        for i in range(levels + 1):
            u = i / levels
            secs.append((height * u, twisted_star(lobes, radius + (t - radius) * u, dent, math.radians(twist) * u, n)))
        k.loft_z(self, secs)
        self.stones = count_prism(math.pi * ((radius + t) / 2 * (1 - dent / 2)) ** 2, height, bond)


class Hypar(Part):
    """Hyperbolic paraboloid slab: ruled between the edge ``a0 -> a1`` in the
    plane x = ``x0`` and the edge ``b0 -> b1`` in the plane x = ``x1``; points
    are ``(y, z)``. ``thickness`` is measured along Z."""

    def __init__(self, x0: float, a0: Tuple[float, float], a1: Tuple[float, float], x1: float, b0: Tuple[float, float],
                 b1: Tuple[float, float], thickness: float, steps: int = 12, bond: Bond = BOND):  # fmt: skip
        secs = []
        for i in range(steps + 1):
            u = i / steps
            p = [tuple(s + (e - s) * u for s, e in zip(*c)) for c in ((a0, b0), (a1, b1))]
            secs.append((x0 + (x1 - x0) * u, [p[0], p[1], (p[1][0], p[1][1] + thickness), (p[0][0], p[0][1] + thickness)]))
        k.loft_x(self, secs)
        w = (math.dist(a0, a1) + math.dist(b0, b1)) / 2
        area = w * abs(x1 - x0)
        self.stones = Stones(max(1, round(area / (bond.course * bond.block))), area * thickness * 1e-9)


class ParaboloidTower(Part):
    """Hollow tower or spire of revolution on a parabola: radius ``base`` at
    z = 0 falling to ``top`` at ``height``.

    Args:
        thickness: wall thickness.
        lights: rows of ``(z, count, width, height)`` slots cut radially.
    """

    def __init__(self, base: float, top: float, height: float, thickness: float,
                 lights: Sequence[Tuple[float, int, float, float]] = (), bond: Bond = BOND):  # fmt: skip
        # r falls as sqrt(1 - z / H): the parabola with its vertex at H
        H = height / (1 - (top / base) ** 2)
        m = [(base * math.sqrt(1 - height * i / 28 / H), height * i / 28) for i in range(29)]
        inner = [(max(r - thickness, 1.0), z) for r, z in m]
        k.revolve(self, m + inner[::-1])
        for z, n, w, h in lights:
            for i in range(n // 2 if n % 2 == 0 else n):
                a = 180.0 / (n / 2) * i if n % 2 == 0 else 360.0 / n * i
                c, s = math.cos(math.radians(a)), math.sin(math.radians(a))
                L, t = base * 1.1, -base * 1.1 if n % 2 == 0 else 0.0
                k.prism_z(self, [(L * c - w / 2 * s, L * s + w / 2 * c), (t * c - w / 2 * s, t * s + w / 2 * c),
                                 (t * c + w / 2 * s, t * s - w / 2 * c), (L * c + w / 2 * s, L * s - w / 2 * c)],
                          z, z + h, cut=True)  # fmt: skip
        self.stones = count_revolved(m, thickness, bond)


__all__ = ["DoubleTwistColumn", "HelicoidRamp", "Hypar", "HyperboloidShell", "ParaboloidTower", "Rod",
           "hyperbola", "hyperboloid_rulings", "inset", "twisted_star"]  # fmt: skip
