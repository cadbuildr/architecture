"""Riveted iron and steel: rivets, rivet patterns and built-up members.

Two layers, millimetres and kilograms:

- **Member data** (no geometry): :func:`lattice_girder`, :func:`box_column`,
  :func:`plate_girder` and :func:`gusset` return a :class:`Member`, the list
  of rolled pieces it is made of and the position of every rivet. Piece lists,
  masses and rivet counts come from here, for one member or for a structure
  of thousands (:class:`Tally`).
- **CAD configurables** (``@part``): :class:`StructuralRivet`,
  :class:`AngleBar`, :class:`FlatBar`, :class:`LatticeGirder`,
  :class:`BoxColumn`, :class:`PlateGirder`, :class:`GussetPlate`. A member is
  one part that holds all its pieces; :func:`detail_assembly` builds the same
  member piece by piece, with drilled holes and a solid for each rivet.

Only ``cadbuildr-foundation`` is needed (no ``[analysis]`` extra).
"""

from .members import (
    Member,
    Piece,
    angle_between,
    angle_piece,
    box_column,
    flat_between,
    gusset,
    lattice_girder,
    plate_girder,
    plate_piece,
)
from .parts import (
    AngleBar,
    BoxColumn,
    FlatBar,
    GussetPlate,
    LatticeGirder,
    MemberPart,
    PlateGirder,
    StructuralRivet,
    detail_assembly,
    member_part,
    place,
    place_between,
)
from .patterns import RivetGroup, Tally, grid, line
from .standards import DENSITIES, RIVETS, RivetSize, minimum_spacing, rivet_size

LIBRARY_ID = "architecture.riveted"
LIBRARY_NAME = "CADbuildr riveted iron"
LIBRARY_TAB = "Riveted"

__all__ = [
    "AngleBar",
    "BoxColumn",
    "DENSITIES",
    "FlatBar",
    "GussetPlate",
    "LatticeGirder",
    "Member",
    "MemberPart",
    "Piece",
    "PlateGirder",
    "RIVETS",
    "RivetGroup",
    "RivetSize",
    "StructuralRivet",
    "Tally",
    "angle_between",
    "angle_piece",
    "box_column",
    "detail_assembly",
    "flat_between",
    "grid",
    "gusset",
    "lattice_girder",
    "line",
    "member_part",
    "minimum_spacing",
    "place",
    "place_between",
    "plate_girder",
    "plate_piece",
    "rivet_size",
]
