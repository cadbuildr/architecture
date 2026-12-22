"""Flying buttresses and the piers that carry them.

Elevation in XZ, centred on y = 0. ``Flyer``: the wall face on x = 0, the
strut running out to the buttress pier at x = ``reach``.
"""

from __future__ import annotations

import math
from typing import Sequence, Tuple

from cadbuildr.foundation import Part
from cadbuildr.foundation.library import Num

from .._library import part
from ..elements import ArchitectureError
from . import _kit as k
from .ashlar import Bond, Stones, count_prism, polygon_area

BOND = Bond()


@part(category="Architecture/Masonry", name="Flying buttress strut", configurations={
    "Reach 6 m": dict(reach=6000, head=7000, foot=2500),
    "Reach 12 m": dict(reach=12000, head=11000, foot=3000),
})  # fmt: skip
class Flyer(Part):
    """One arched strut. The soffit is an arc from the pier at z = 0 to the
    wall; the top is a straight raking coping.

    Args:
        reach: wall face to pier face.
        head: top of the strut at the wall.
        foot: top of the strut at the pier.
        crown: depth of the strut at the wall, soffit to coping.
        width: thickness of the strut along Y.
        bow: sagitta of the soffit over its chord.
    """

    def __init__(
        self,
        reach: Num(min=500, max=20000, step=10) = 6000,
        head: Num(min=500, max=25000, step=10) = 7000,
        foot: Num(min=100, max=20000, step=10) = 2500,
        crown: Num(min=100, max=5000, step=10) = 900,
        width: Num(min=100, max=3000, step=10) = 700,
        bow: Num(min=0.02, max=0.45, step=0.01) = 0.1,
        bond: Bond = BOND,
    ):
        lo = float(head) - crown
        if lo <= 0 or foot <= 0:
            raise ArchitectureError("flyer: the soffit must rise from the pier to the wall")
        c = math.hypot(reach, lo)
        for i in range(1, 20):  # clear depth between the bowed soffit and the coping
            u, s = i / 20, 4 * bow * c * (i / 20) * (1 - i / 20)
            x, z = reach * u + s * lo / c, lo * (1 - u) + s * reach / c
            if head + (foot - head) * x / reach - z < .25 * min(crown, foot):
                raise ArchitectureError(f"flyer: bow {bow:g} brings the soffit into the coping; lower it or deepen the strut")
        # Soffit from the pier (reach, 0) back up to the wall (0, lo), bowed up.
        pts = [(0.0, float(head)), (0.0, lo), (float(reach), 0.0), (float(reach), float(foot))]
        k.prism_y(self, pts, -width / 2, width / 2, [0.0, -2 * bow, 0.0, 0.0])
        k.prism_y(self, [(0, head), (reach, foot), (reach, foot + .12 * width), (0, head + .12 * width)],
                  -.62 * width, .62 * width)  # fmt: skip
        r = c * (.25 + bow * bow) / (2 * bow)
        q = 2 * math.asin(min(1.0, c / 2 / r))
        segment = r * r / 2 * (q - math.sin(q))
        self.stones = count_prism(max(polygon_area(pts) - segment, 1.0), width, Bond(bond.bed, bond.block, bond.course, bond.joint))


class ButtressPier(Part):
    """A stepped buttress: stages set back upward with weathered slopes.
    Its inner face stays on x = 0; it projects toward +X.

    Args:
        width: thickness along Y.
        stages: ``(top height, projection)`` from the ground up.
        slope: rise of each weathering over its set-back.
    """

    def __init__(self, width: float, stages: Sequence[Tuple[float, float]], slope: float = 1.2, bond: Bond = BOND):
        pts, z = [(0.0, 0.0), (float(stages[0][1]), 0.0)], 0.0
        for i, (top, out) in enumerate(stages):
            if top <= z:
                raise ArchitectureError("buttress stages must rise")
            pts.append((float(out), float(top)))
            if i + 1 < len(stages):
                nxt = stages[i + 1][1]
                if nxt >= out:
                    raise ArchitectureError("buttress stages must set back")
                pts.append((float(nxt), top + (out - nxt) * slope))
                z = top + (out - nxt) * slope
        pts.append((0.0, float(stages[-1][0])))
        k.prism_y(self, pts, -width / 2, width / 2)
        area = polygon_area(pts)
        self.stones = Stones(max(1, round(area / (bond.course * bond.block))) * max(1, round(width / bond.bed)), area * width * 1e-9)
