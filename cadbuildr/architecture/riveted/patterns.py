"""Rivet patterns: positions and counts, without geometry."""

from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass, field

from .standards import DENSITIES, minimum_spacing, rivet_size


@dataclass(frozen=True)
class RivetGroup:
    """Rivets of one size through one stack of plates.

    ``points`` are where the rivet axes enter the stack (on its outer face),
    ``axis`` the unit direction through it, ``grip`` the stack thickness.
    """

    diameter: float
    grip: float
    points: tuple[tuple[float, float, float], ...]
    axis: tuple[float, float, float] = (0.0, 0.0, 1.0)

    def __post_init__(self) -> None:
        rivet_size(self.diameter)
        if self.grip <= 0:
            raise ValueError("RivetGroup: grip must be > 0")

    @property
    def count(self) -> int:
        return len(self.points)


def line(length: float, pitch: float, end: float) -> list[float]:
    """Positions along a seam of ``length``: ``end`` clear at both ends and
    equal steps no longer than ``pitch``."""
    run = length - 2 * end
    if run <= 0:
        return [length / 2]
    n = max(1, math.ceil(run / pitch - 1e-9))
    return [end + run * i / n for i in range(n + 1)]


def grid(
    rows: int, cols: int, pitch: float, gauge: float, diameter=None
) -> list[tuple[float, float]]:
    """``rows`` (along v) x ``cols`` (along u) positions centred on (0, 0).
    With ``diameter``, spacings under EN 1993-1-8 Table 3.3 are refused."""
    if rows < 1 or cols < 1:
        raise ValueError("grid: rows and cols must be >= 1")
    if diameter is not None:
        low = minimum_spacing(diameter)
        if rows > 1 and pitch < low["pitch"] or cols > 1 and gauge < low["gauge"]:
            raise ValueError(
                f"grid: {diameter} mm rivets need pitch >= {low['pitch']:.1f} "
                f"and gauge >= {low['gauge']:.1f} mm"
            )
    return [
        ((c - (cols - 1) / 2) * gauge, (r - (rows - 1) / 2) * pitch)
        for r in range(rows)
        for c in range(cols)
    ]


@dataclass
class Tally:
    """Counts pieces and rivets over a structure from member data.

    ``add(member, times)`` for every use of a member; the totals are what a
    BOM lists. Nothing is meshed, so a whole tower is counted in seconds.
    """

    density: float = DENSITIES["wrought_iron"]
    pieces: Counter = field(default_factory=Counter)  # (size, cut length) -> n
    piece_mass: Counter = field(default_factory=Counter)  # size -> kg
    rivets: Counter = field(default_factory=Counter)  # (diameter, grip) -> n

    def add(self, member, times: int = 1) -> None:
        for p in member.pieces:
            self.pieces[(p.size, round(p.cut_length))] += times
            self.piece_mass[p.size] += times * p.mass_kg(self.density)
        for g in member.rivets:
            self.rivets[(float(g.diameter), round(g.grip, 1))] += times * g.count

    @property
    def piece_count(self) -> int:
        return sum(self.pieces.values())

    @property
    def rivet_count(self) -> int:
        return sum(self.rivets.values())

    @property
    def mass_kg(self) -> float:
        return sum(self.piece_mass.values())

    def rivets_by_diameter(self) -> dict[float, int]:
        out: Counter = Counter()
        for (d, _), n in self.rivets.items():
            out[d] += n
        return dict(sorted(out.items()))
