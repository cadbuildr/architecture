"""Structural rivet sizes, spacing rules and densities."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class RivetSize:
    """Round-head rivet: shank ``d``, head diameter ``dk``, head height ``k``
    and the ``hole`` it is driven in."""

    d: float
    dk: float
    k: float
    hole: float


# DIN 124:2011 nominal dk (h16) and k (https://fasten.it/en/Norms/Norm/DIN%20124).
# hole = d + 1 mm: workshop convention, the hot rivet fills it when driven.
_DIN_124 = {
    10: (16, 6.5),
    12: (19, 7.5),
    14: (22, 9),
    16: (25, 10),
    18: (28, 11.5),
    20: (32, 13),
    22: (36, 14),
    24: (40, 16),
    27: (43, 17),
    30: (48, 19),
    33: (53, 21),
    36: (58, 23),
}
RIVETS: dict[str, RivetSize] = {
    str(d): RivetSize(float(d), float(dk), float(k), d + 1.0)
    for d, (dk, k) in _DIN_124.items()
}

#: kg/m3. Wrought iron: usual handbook value; steel: EN 1991-1-1 Table A.4.
DENSITIES = {"wrought_iron": 7700.0, "steel": 7850.0}


def rivet_size(diameter) -> RivetSize:
    key = f"{float(diameter):g}"
    if key not in RIVETS:
        raise KeyError(f"no DIN 124 rivet of {key} mm (known: {', '.join(RIVETS)})")
    return RIVETS[key]


def minimum_spacing(diameter) -> dict[str, float]:
    """EN 1993-1-8 Table 3.3 minimum distances for a rivet, in mm:
    ``end`` and ``edge`` (1.2 d0), ``pitch`` along the force (2.2 d0) and
    ``gauge`` across it (2.4 d0), d0 the hole diameter."""
    d0 = rivet_size(diameter).hole
    return {"end": 1.2 * d0, "edge": 1.2 * d0, "pitch": 2.2 * d0, "gauge": 2.4 * d0}
