"""Stone walls with arched openings, arch rings and single blocks.

Elevation frame: X along the wall centred on it, Z up from its base, the
outer face on y = 0, the thickness toward +Y. ``ArchRing`` has its springing
line on z = 0. Every part carries ``stones``, the blocks it stands for.
"""

from __future__ import annotations

import math
from typing import Optional, Sequence, Tuple

from cadbuildr.foundation import Part
from cadbuildr.foundation.library import Num, OneOf

from .._library import part
from ..elements import ArchitectureError
from . import _kit as k
from .arches import ARCH_KINDS, arch, cusped
from .ashlar import Bond, Stones, count_area, count_wall, polygon_area, wall_blocks

BOND = Bond()

#: (centre x, sill z, clear width, jamb height, arch kind or None, rise)
Hole = Tuple[float, float, float, float, Optional[str], Optional[float]]


def hole_outline(h: Hole, n: int = 0):
    """Closed ``(points, bulges)`` of a :data:`Hole` in wall coordinates;
    with ``n`` the arcs are sampled and only the points come back."""
    x, z, w, jamb, kind, rise = h
    if kind is None:
        pts = [(x - w / 2, z), (x + w / 2, z), (x + w / 2, z + jamb), (x - w / 2, z + jamb)]
        return pts if n else (pts, None)
    a = arch(kind, w, rise)
    if n:
        s = w / 2
        return [(x - s, z)] + [(x + u, z + jamb + v) for u, v in a.points(n)] + [(x + s, z)]
    p, b = a.outline(jamb)
    return [(x + u, z + jamb + v) for u, v in p], b


class StoneWall(Part):
    """A wall of coursed stone, drawn as one solid with its openings cut.

    Args:
        width, height, thickness: overall sizes (``width`` across a round wall
            is not supported; use ``domes.Drum``).
        gable: extra height of a triangular gable on top.
        holes: openings, ``(x, sill, width, jamb, arch kind | None, rise)``.
        bond: coursing the stones are counted with.
    """

    def __init__(self, width: float, height: float, thickness: float, gable: float = 0.0,
                 holes: Sequence[Hole] = (), bond: Bond = BOND):  # fmt: skip
        w = float(width)
        out = [(-w / 2, 0.0), (w / 2, 0.0), (w / 2, float(height))]
        out += [(0.0, height + gable)] if gable else []
        out += [(-w / 2, float(height))]
        k.prism_y(self, out, 0.0, thickness)
        sampled = []
        for h in holes:
            p, b = hole_outline(h)
            if min(q[0] for q in p) < -w / 2 or max(q[0] for q in p) > w / 2 or min(q[1] for q in p) < 0:
                raise ArchitectureError(f"opening {h} leaves the wall")
            k.prism_y(self, p, -1.0, thickness + 1.0, b, cut=True)
            sampled.append(hole_outline(h, 12))
        self.stones = count_wall(out, thickness, bond, sampled)


@part(category="Architecture/Masonry", name="Arch ring", configurations={
    "Pointed rib 6 m": dict(arch_kind="pointed", span=6000, rise=5200, depth=350, width=300),
    "Round archivolt 2 m": dict(arch_kind="round", span=2000, rise=1000, depth=300, width=400),
    "Four-centred 5 m": dict(arch_kind="four", span=5000, rise=3000, depth=400, width=600),
})  # fmt: skip
class ArchRing(Part):
    """A ring of voussoirs: an archivolt, a transverse arch, a vault rib.
    Elevation in XZ, springing line on z = 0, centred on y = 0.

    Args:
        arch_kind: profile, one of ``ARCH_KINDS``.
        span: clear span of the intrados.
        rise: springing line to the crown (half the span for ``round``).
        depth: ring depth, radially.
        width: ring width, along Y.
        jamb: straight jambs below the springing line.
        voussoir: longest stone along the intrados.
    """

    def __init__(
        self,
        arch_kind: OneOf[ARCH_KINDS] = "pointed",
        span: Num(min=200, max=40000, step=10) = 6000,
        rise: Num(min=50, max=40000, step=10) = 5200,
        depth: Num(min=20, max=4000, step=5) = 350,
        width: Num(min=20, max=8000, step=5) = 300,
        jamb: Num(min=0, max=40000, step=10) = 0,
        voussoir: Num(min=50, max=2000, step=10) = 400,
    ):
        a = arch(arch_kind, float(span), None if arch_kind == "round" else float(rise))
        p, b = a.ring(float(depth), float(jamb))
        k.prism_y(self, p, -width / 2, width / 2, b)
        o = a.offset(float(depth))
        n = a.voussoir_count(float(voussoir)) + (2 * max(1, round(jamb / voussoir)) if jamb else 0)
        self.stones = Stones(n, (o.area - a.area + (o.span - a.span) * jamb) * width * 1e-9)


#: (centre x, sill z, width, jamb height, arch kind, rise, depth)
Niche = Tuple[float, float, float, float, str, float, float]


class NicheWall(Part):
    """A thick wall with arched recesses under half vaults: the iwans and
    alcoves of Persian and Mughal fronts. In plan a recess is half an
    octagon; the vault follows the arch of its front edge back to the crown.

    The stones are the dressed facing, ``bond.bed`` thick, on the front, the
    recesses and the jambs of the openings; ``core`` is the masonry behind
    it, m3. Frame of ``StoneWall``.

    Args:
        mitre: how much shorter the back is than the face, at the left and
            the right end, so walls meet round a corner.
        niches: recesses, ``(x, sill, width, jamb, arch kind, rise, depth)``.
        holes: openings through the whole wall (:data:`Hole`), a door at the
            back of a recess for one.
        slices: levels the half vault is drawn with.
    """

    def __init__(self, width: float, height: float, thickness: float, niches: Sequence[Niche] = (), holes: Sequence[Hole] = (),
                 mitre: Tuple[float, float] = (0.0, 0.0), bond: Bond = BOND, slices: int = 9):  # fmt: skip
        w, t = float(width), float(thickness)
        k.prism_z(self, [(-w / 2, 0), (w / 2, 0), (w / 2 - mitre[1], t), (-w / 2 + mitre[0], t)], 0.0, height)
        face = [(-w / 2, 0.0), (w / 2, 0.0), (w / 2, float(height)), (-w / 2, float(height))]
        out, lining = [], 0.0
        for x, z, nw, jamb, kind, rise, depth in niches:
            if x - nw / 2 < -w / 2 or x + nw / 2 > w / 2 or z < 0 or z + jamb + rise > height or depth >= t:
                raise ArchitectureError(f"niche at x {x:g}, sill {z:g} leaves the wall")
            a = arch(kind, float(nw), float(rise))

            def plan(f):
                h, d = nw / 2 * f, depth * f
                return [(x - h, -5.0), (x + h, -5.0), (x + h, .42 * d), (x + .5 * h, d), (x - .5 * h, d), (x - h, .42 * d)]

            secs = [(z, plan(1.0))]
            for i in range(slices + 1):
                y = rise * (1 - (1 - i / slices) ** 1.6) * .995
                secs.append((z + jamb + y, plan(max(a.half_width_at(y) / (nw / 2), .01))))
            if jamb <= 0:
                secs = secs[1:]
            k.loft_z(self, secs, cut=True)
            hole = (x, z, nw, jamb, kind, rise)
            out.append(hole_outline(hole, 12))
            girth = nw * .5 + 2 * .42 * depth + 2 * math.hypot(nw * .25, .58 * depth)
            lining += girth * (jamb + .6 * rise)
        for h in holes:
            p, b = hole_outline(h)
            k.prism_y(self, p, -1.0, t + 1.0, b, cut=True)
            q = hole_outline(h, 12)
            if not any(n[0] - n[2] / 2 <= h[0] <= n[0] + n[2] / 2 and n[1] <= h[1] + 1 <= n[1] + n[3] + n[5] for n in niches):
                out.append(q)
        net = polygon_area(face) - sum(polygon_area(o) for o in out)
        self.stones = Stones(len(wall_blocks(face, bond, out)), net * bond.bed * 1e-9)
        if lining:
            self.stones = self.stones + count_area(lining, bond.bed, bond)
        voids = sum(polygon_area(hole_outline(n[:6], 12)) * n[6] * .72 for n in niches)
        body = (w - (mitre[0] + mitre[1]) / 2) * t * height - voids - sum(polygon_area(hole_outline(h, 12)) * t for h in holes)
        self.core = max(body * 1e-9 - self.stones.volume, 0.0)


class CuspedPanel(Part):
    """Rectangular slab with a cusped arch cut through it (a chhatri side, a
    blind arcade). Frame of ``StoneWall``."""

    def __init__(self, width: float, height: float, thickness: float, opening: float, jamb: float,
                 rise: float, kind: str = "four", foils: int = 9, bond: Bond = BOND):  # fmt: skip
        k.prism_y(self, [(-width / 2, 0), (width / 2, 0), (width / 2, height), (-width / 2, height)], 0, thickness)
        # The cusps bulge outside the profile, so it is drawn on a smaller arch.
        a = arch(kind, opening * 0.9, rise * 0.94)
        p, b = cusped(a, foils, jamb)
        if max(q[1] for q in p) + jamb > height:
            raise ArchitectureError("cusped arch taller than its panel")
        k.prism_y(self, [(x, z + jamb) for x, z in p], -1.0, thickness + 1.0, b, cut=True)
        self.stones = Stones(1, (width * height - polygon_area(p)) * thickness * 1e-9)


class AshlarBlock(Part):
    """One dressed block: X along the wall, bed on z = 0, face on y = 0.
    ``chamfer`` bevels the edges of the face, so the joints read."""

    def __init__(self, length: float, height: float, bed: float, chamfer: float = 0.0):
        c = float(chamfer)
        k.prism_y(self, [(0, 0), (length, 0), (length, height), (0, height)], c, bed)
        if c:
            k.prism_y(self, [(c, c), (length - c, c), (length - c, height - c), (c, height - c)], 0.0, c)
        self.stones = Stones(1, length * height * bed * 1e-9)


class Voussoir(Part):
    """One stone of an arch ring from its four corners (x, z), centred on
    y = 0."""

    def __init__(self, corners: Sequence[Tuple[float, float]], width: float):
        k.prism_y(self, [tuple(c) for c in corners], -width / 2, width / 2)
        self.stones = Stones(1, polygon_area(corners) * width * 1e-9)


def _over_arch(b, crown: Sequence[Tuple[float, float]], bond: Bond):
    """Corners of block ``b`` once it is cut to sit on an arch ring, whose
    back is ``crown`` (left springing to right springing), or None where the
    ring leaves it square."""
    j = bond.joint
    spring, tip = crown[0][1], max(z for _, z in crown)
    if b.z1 <= spring or b.z0 >= tip:
        return None
    n = max(range(len(crown)), key=lambda i: crown[i][1])
    left, right = crown[: n + 1], crown[n:][::-1]

    def x_at(side, z):  # where one half of the back is at height z
        for (x0, z0), (x1, z1) in zip(side, side[1:]):
            if z0 <= z <= z1 and z1 > z0:
                return x0 + (x1 - x0) * (z - z0) / (z1 - z0)
        return side[0][0] if z < spring else side[-1][0]

    mid, x0, x1 = (b.z0 + b.z1) / 2, b.x0, b.x1
    top = b.z1 - j
    if mid < tip and abs(x1 + j / 2 - x_at(left, mid)) < 2:
        x1 = max(x1, x_at(left, top) - (j if top > tip else 0))
    if mid < tip and abs(x0 - j / 2 - x_at(right, mid)) < 2:
        x0 = min(x0, x_at(right, top) + (j if top > tip else 0))
    lo, hi = crown[0][0] - j, crown[-1][0] + j

    def under(x):  # the lowest the block may reach at x
        if not lo < x < hi:
            return b.z0
        for (u, zu), (v, zv) in zip(crown, crown[1:]):
            if u <= x <= v and v > u:
                return max(b.z0, zu + (zv - zu) * (x - u) / (v - u) + j)
        return max(b.z0, spring + j)

    xs = {x0, x1, *(x for x, _ in crown if x0 < x < x1)}
    for side in (left, right):
        q = x_at(side, b.z0 - j)
        if b.z0 - j > spring and x0 < q < x1:
            xs.add(q)
    bed = []
    for x in sorted(xs):
        bed.append((x, under(x)))
    for e in (lo, hi):  # the ring stands upright at its springing
        if x0 < e < x1:
            i = 1e-3 if e == lo else -1e-3
            bed += [(e, b.z0), (e + i, under(e + i))]
    bed = sorted(bed)
    if all(z <= b.z0 + .5 for _, z in bed):
        return None
    pts = [(x1, b.z1), (x0, b.z1)] + [(x, min(z, b.z1)) for x, z in bed]
    out = []
    for q in pts:
        if not out or math.dist(q, out[-1]) > 1:
            out.append((round(q[0], 2), round(q[1], 2)))
    if math.dist(out[0], out[-1]) <= 1:
        out.pop()
    return out if len(out) > 2 and polygon_area(out) > 500 else []


def ashlar_panel(name: str, width: float, height: float, bond: Bond = BOND, holes: Sequence[Hole] = (),
                 ring: float = 0.0, *, chamfer: float = 6.0, **finish):  # fmt: skip
    """Detail view: a :class:`~.tree.Group` with every face block of a wall
    panel as its own solid. ``ring`` draws the voussoirs, that deep, round
    each arched hole, and cuts the blocks above to sit on them. ``finish`` goes to ``item`` (colour, material)."""
    from .tree import Group, item

    g = Group(name)
    outline = [(-width / 2, 0.0), (width / 2, 0.0), (width / 2, height), (-width / 2, height)]
    clear, rings = [], []
    for h in holes:
        if ring and h[4]:
            a = arch(h[4], h[2], h[5]).offset(ring)
            pts = [(h[0] - a.span / 2, h[1])] + [(h[0] + x, h[1] + h[3] + z) for x, z in a.points(12)]
            clear.append(pts + [(h[0] + a.span / 2, h[1])])
            rings.append(pts[1:])
            for v in arch(h[4], h[2], h[5]).voussoirs(ring, bond.course):
                c = tuple((round(x + h[0], 2), round(z + h[1] + h[3], 2)) for x, z in v)
                g.add(item(Voussoir, "Voussoir", corners=c, width=bond.bed, **finish), at=(0, bond.bed / 2, 0))
            for side in (-1, 1):
                q = max(1, round(h[3] / bond.course))
                for i in range(q):
                    x0 = h[0] + (h[2] / 2 if side > 0 else -h[2] / 2 - ring)
                    b = item(AshlarBlock, "Jamb stone", length=round(ring, 2), height=round(h[3] / q - bond.joint, 2),
                             bed=bond.bed, chamfer=chamfer, **finish)  # fmt: skip
                    g.add(b, at=(x0, 0, h[1] + i * h[3] / q))
        else:
            clear.append(hole_outline(h, 12))
    for b in wall_blocks(outline, bond, clear):
        cut = next((c for c in (_over_arch(b, r, bond) for r in rings) if c is not None), None)
        if cut is not None:
            if cut:
                g.add(item(Voussoir, "Cut block", corners=tuple(cut), width=bond.bed, **finish), at=(0, bond.bed / 2, 0))
            continue
        w, h = b.size
        g.add(item(AshlarBlock, "Block", length=round(w, 1), height=round(h, 1), bed=bond.bed, chamfer=chamfer, **finish),
              at=(b.x0, 0, b.z0))  # fmt: skip
    return g
