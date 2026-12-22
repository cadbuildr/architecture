"""Stone walls with arched openings, arch rings and single blocks.

Elevation frame: X along the wall centred on it, Z up from its base, the
outer face on y = 0, the thickness toward +Y. ``ArchRing`` has its springing
line on z = 0. Every part carries ``stones``, the blocks it stands for.
"""

from __future__ import annotations

from typing import Optional, Sequence, Tuple

from cadbuildr.foundation import Part
from cadbuildr.foundation.library import Num, OneOf

from .._library import part
from ..elements import ArchitectureError
from . import _kit as k
from .arches import ARCH_KINDS, arch, cusped
from .ashlar import Bond, Stones, count_wall, polygon_area, wall_blocks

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


def ashlar_panel(name: str, width: float, height: float, bond: Bond = BOND, holes: Sequence[Hole] = (),
                 ring: float = 0.0, *, chamfer: float = 6.0, **finish):  # fmt: skip
    """Detail view: a :class:`~.tree.Group` with every face block of a wall
    panel as its own solid. ``ring`` draws the voussoirs, that deep, round
    each arched hole. ``finish`` goes to ``item`` (colour, material)."""
    from .tree import Group, item

    g = Group(name)
    outline = [(-width / 2, 0.0), (width / 2, 0.0), (width / 2, height), (-width / 2, height)]
    clear = []
    for h in holes:
        if ring and h[4]:
            a = arch(h[4], h[2], h[5]).offset(ring)
            wide = (h[0], h[1], a.span, h[3], None, None)
            pts = [(h[0] - a.span / 2, h[1])] + [(h[0] + x, h[1] + h[3] + z) for x, z in a.points(12)]
            clear.append(pts + [(h[0] + a.span / 2, h[1])] if wide else pts)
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
        w, h = b.size
        g.add(item(AshlarBlock, "Block", length=round(w, 1), height=round(h, 1), bed=bond.bed, chamfer=chamfer, **finish),
              at=(b.x0, 0, b.z0))  # fmt: skip
    return g
