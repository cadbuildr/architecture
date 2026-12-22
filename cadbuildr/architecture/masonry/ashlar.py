"""Coursed stone: blocks from course height, block length and joint.

A cathedral holds hundreds of thousands of stones. They follow rules, so this
module derives them: :func:`wall_blocks` lays out every face block of a wall
round its openings, and the ``count_*`` functions give the number and volume
for a bill of materials. ``AshlarPanel`` in ``walls`` draws the blocks of one
panel as solids for a detail view; whole buildings carry the counts only.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Iterable, List, Sequence, Tuple

from ..elements import ArchitectureError

Pt = Tuple[float, float]


@dataclass(frozen=True)
class Bond:
    """How a wall is coursed, mm.

    ``course``: bed-to-bed height; ``block``: mean length, joint included;
    ``bed``: depth of a block into the wall; ``joint``: mortar joint;
    ``basis``: where the numbers come from, or ``"estimate"``."""

    course: float = 300.0
    block: float = 600.0
    bed: float = 300.0
    joint: float = 5.0
    basis: str = "estimate"

    def __post_init__(self):
        if min(self.course, self.block, self.bed) <= self.joint or self.joint < 0:
            raise ArchitectureError("bond: course, block and bed must exceed the joint")


@dataclass(frozen=True)
class Stones:
    """Derived stones: ``count`` blocks holding ``volume`` m3."""

    count: int = 0
    volume: float = 0.0

    def __add__(self, o: "Stones") -> "Stones":
        return Stones(self.count + o.count, self.volume + o.volume)

    def __mul__(self, n: int) -> "Stones":
        return Stones(self.count * n, self.volume * n)

    __rmul__ = __mul__


@dataclass(frozen=True)
class Block:
    """One face block: ``x0..x1`` by ``z0..z1`` with the joints taken off."""

    course: int
    x0: float
    x1: float
    z0: float
    z1: float

    @property
    def size(self) -> Tuple[float, float]:
        return self.x1 - self.x0, self.z1 - self.z0


def crossings(outline: Sequence[Pt], z: float) -> List[Tuple[float, float]]:
    """Intervals of a closed polygon at height ``z``."""
    xs = []
    n = len(outline)
    for i in range(n):
        (x0, z0), (x1, z1) = outline[i], outline[(i + 1) % n]
        if (z0 <= z < z1) or (z1 <= z < z0):
            xs.append(x0 + (x1 - x0) * (z - z0) / (z1 - z0))
    xs.sort()
    return list(zip(xs[::2], xs[1::2]))


def wall_blocks(outline: Sequence[Pt], bond: Bond, openings: Iterable[Sequence[Pt]] = ()) -> List[Block]:
    """Every face block of a wall ``outline`` (closed (x, z) polygon) round
    its ``openings`` (closed polygons), in half bond. Courses run from the
    lowest point; the last course takes the remainder. A block is cut square
    where it meets an edge, and a piece under a quarter block joins its
    neighbour."""
    holes = [list(o) for o in openings]
    zs = [q[1] for q in outline]
    z, top, k, out = min(zs), max(zs), 0, []
    n = max(1, round((top - z) / bond.course))
    h = (top - z) / n
    for k in range(n):
        z0 = z + k * h
        mid = z0 + h / 2
        runs = crossings(outline, mid)
        for o in holes:
            for a, b in crossings(o, mid):
                nxt = []
                for u, v in runs:
                    if b <= u or a >= v:
                        nxt.append((u, v))
                        continue
                    if a > u:
                        nxt.append((u, a))
                    if b < v:
                        nxt.append((b, v))
                runs = nxt
        for u, v in runs:
            cuts, x = [u], (math.floor(u / bond.block) + (0.5 if k % 2 else 0.0)) * bond.block
            while x < v:
                if x - cuts[-1] >= bond.block / 4 and v - x >= bond.block / 4:
                    cuts.append(x)
                x += bond.block
            cuts.append(v)
            j = bond.joint / 2
            for a, b in zip(cuts, cuts[1:]):
                if b - a > 2 * bond.joint:
                    out.append(Block(k, a + j, b - j, z0 + j, z0 + h - j))
    return out


def polygon_area(p: Sequence[Pt]) -> float:
    return abs(sum(p[i][0] * p[(i + 1) % len(p)][1] - p[(i + 1) % len(p)][0] * p[i][1] for i in range(len(p)))) / 2


def count_wall(outline, thickness: float, bond: Bond, openings=()) -> Stones:
    """Dressed stones of a wall: face blocks through its thickness, one leaf
    every ``bond.bed`` (at least one)."""
    leaves = max(1, round(thickness / bond.bed))
    net = polygon_area(outline) - sum(polygon_area(o) for o in openings)
    return Stones(len(wall_blocks(outline, bond, openings)) * leaves, net * thickness * 1e-9)


def count_area(area: float, thickness: float, bond: Bond) -> Stones:
    """Stones covering ``area`` mm2 of a vault, a paving or a face."""
    leaves = max(1, round(thickness / bond.bed))
    return Stones(math.ceil(area / (bond.course * bond.block) - 1e-9) * leaves, area * thickness * 1e-9)


def count_revolved(profile: Sequence[Pt], thickness: float, bond: Bond, turn: float = 360.0) -> Stones:
    """Stones of a drum, dome, round shaft or cone given by its outer
    ``(r, z)`` meridian: courses along the meridian, blocks round each."""
    ds = [0.0]
    for a, b in zip(profile, profile[1:]):
        ds.append(ds[-1] + math.dist(a, b))
    n = max(1, round(ds[-1] / bond.course))
    count, vol, share = 0, 0.0, turn / 360.0
    for k in range(n):
        s, j = ds[-1] * (k + 0.5) / n, 0
        while j < len(ds) - 2 and ds[j + 1] < s:
            j += 1
        u = (s - ds[j]) / max(ds[j + 1] - ds[j], 1e-12)
        r = profile[j][0] + (profile[j + 1][0] - profile[j][0]) * u
        t = min(thickness, r)
        leaves = max(1, round(t / bond.bed))
        if r <= bond.block / 2:
            leaves, ring = 1, 1
        else:
            ring = max(1, round(2 * math.pi * r * share / bond.block))
        count += ring * leaves
        vol += 2 * math.pi * (r - t / 2) * t * (ds[-1] / n) * share
    return Stones(count, vol * 1e-9)


def count_prism(area: float, height: float, bond: Bond) -> Stones:
    """Stones of a solid pier of plan ``area`` mm2, course by course."""
    each = max(1, round(area / (bond.block * bond.bed)))
    return Stones(each * max(1, round(height / bond.course)), area * height * 1e-9)
