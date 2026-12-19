"""Thermal envelope: layer build-ups, their U-values (BS EN ISO 6946) and
the limiting U-values of a code.

A :class:`Buildup` is a list of :class:`Layer` (thickness, conductivity);
``u_value()`` adds the surface resistances for the element's heat-flow
direction. Thermal bridging through studs or steel ribs is not modelled:
the result is the clear-field U-value, the figure a limiting value is
first compared against.

Sources:

* [S156] BS EN ISO 6946:2017 surface resistances (Rsi 0.13 / 0.10 / 0.17
  horizontal / up / down, Rse 0.04 m2K/W), as quoted by the Building
  Research Establishment conventions (BR 443).
* [S157] BS EN ISO 10456:2007 design conductivities (gypsum board 0.25,
  plywood 0.13 W/mK) and manufacturers' declared lambda values for
  PIR board (0.022) and mineral wool (0.035).
* [S158] Approved Document L volume 1 (2021), Table 4.1 limiting U-values
  for new fabric elements: wall 0.26, roof 0.16, floor 0.18, window and
  door 1.6 W/m2K.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

from .codes import Finding, resolve_code
from .elements import ArchitectureError

#: Surface resistances by heat-flow direction (Rsi, Rse), m2K/W [S156].
SURFACE_RESISTANCE: Dict[str, Tuple[float, float]] = {
    "horizontal": (0.13, 0.04),  # walls
    "up": (0.10, 0.04),  # roofs
    "down": (0.17, 0.04),  # floors over a ventilated void
}

#: Design thermal conductivity, W/mK [S157]. Foam and wool are declared
#: manufacturer values (typical, ESTIMATED for a given product).
CONDUCTIVITY: Dict[str, float] = {
    "PIR board": 0.022,
    "closed-cell spray foam": 0.024,
    "mineral wool": 0.035,
    "gypsum board": 0.25,
    "plywood": 0.13,
    "steel": 50.0,
}

#: Limiting U-values per code and element, W/m2K (``None``: not sourced).
LIMITING_U: Dict[str, Dict[str, float]] = {
    "UK": {"wall": 0.26, "roof": 0.16, "floor": 0.18, "window": 1.6, "door": 1.6},
}
LIMITING_U_SOURCE = {"UK": "Approved Document L vol 1 (2021) Table 4.1 [S158]"}

ELEMENTS = ("wall", "roof", "floor")
_FLOW = {"wall": "horizontal", "roof": "up", "floor": "down"}


@dataclass(frozen=True)
class Layer:
    """One layer: ``material`` (a :data:`CONDUCTIVITY` key, or pass
    ``conductivity``) and its thickness in mm."""

    material: str
    thickness: float
    conductivity: Optional[float] = None

    @property
    def k(self) -> float:
        if self.conductivity is not None:
            return self.conductivity
        if self.material not in CONDUCTIVITY:
            raise ArchitectureError(
                f"no conductivity for {self.material!r}: pass Layer(..., conductivity=) "
                f"or one of {sorted(CONDUCTIVITY)}"
            )
        return CONDUCTIVITY[self.material]

    @property
    def resistance(self) -> float:
        """m2K/W."""
        return self.thickness / 1000.0 / self.k


@dataclass(frozen=True)
class Buildup:
    """An element's layers, outside to inside."""

    element: str
    layers: Tuple[Layer, ...]

    def __post_init__(self):
        if self.element not in ELEMENTS:
            raise ArchitectureError(f"element must be one of {ELEMENTS}, got {self.element!r}")

    @property
    def thickness(self) -> float:
        return sum(layer.thickness for layer in self.layers)

    def u_value(self) -> float:
        """Clear-field U-value, W/m2K (BS EN ISO 6946 [S156])."""
        rsi, rse = SURFACE_RESISTANCE[_FLOW[self.element]]
        return 1.0 / (rsi + rse + sum(layer.resistance for layer in self.layers))


@dataclass(frozen=True)
class Envelope:
    """The wall, roof and floor build-ups of a building."""

    wall: Buildup
    roof: Buildup
    floor: Buildup

    def u_values(self) -> Dict[str, float]:
        return {e: getattr(self, e).u_value() for e in ELEMENTS}

    def check(self, code: Optional[str] = None) -> List[Finding]:
        """One finding per element against the code's limiting U-value
        (``ok=None`` where the code's value is not sourced here)."""
        c = resolve_code(code)
        lim = LIMITING_U.get(c)
        src = LIMITING_U_SOURCE.get(c, f"no sourced {c} limiting U-value")
        out = []
        for e in ELEMENTS:
            u = getattr(self, e).u_value()
            if lim is None:
                out.append(Finding(f"{e} U-value (W/m2K)", u, "not sourced", None, src))
            else:
                out.append(Finding(f"{e} U-value (W/m2K)", u, f"<= {lim[e]:g}",
                                   u <= lim[e] + 1e-9, src))  # fmt: skip
        return out


def container_envelope(
    wall_insulation: float = 100.0,
    roof_insulation: float = 140.0,
    floor_insulation: float = 120.0,
    insulation: str = "PIR board",
    board: float = 12.5,
) -> Envelope:
    """The envelope of a lined ISO container: insulation and gypsum board
    inside the corrugated wall, insulation over the roof sheet (under a
    rain-screen roof), insulation under the plywood floor. The 2 mm steel
    skins add no useful resistance and are left out."""
    wall = Buildup("wall", (Layer(insulation, wall_insulation), Layer("gypsum board", board)))
    roof = Buildup("roof", (Layer(insulation, roof_insulation),))
    floor = Buildup("floor", (Layer(insulation, floor_insulation), Layer("plywood", 28.0)))
    return Envelope(wall, roof, floor)


__all__ = [
    "Buildup",
    "CONDUCTIVITY",
    "ELEMENTS",
    "Envelope",
    "LIMITING_U",
    "Layer",
    "SURFACE_RESISTANCE",
    "container_envelope",
]
