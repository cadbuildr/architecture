"""Timber roof frames on bays: trussed rafters under a steep stone-vault roof.

A frame lies in the YZ plane, centred on y = 0, its wall plates on z = 0;
frames repeat along X. The members are ``SquaredTimber``, the member contract
of ``cadbuildr.architecture.timber`` with a free section, so this module needs
``cadbuildr-analysis`` (which that package imports).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import List, Sequence, Tuple

from ..elements import ArchitectureError
from ..timber.parts import _TimberMember
from .tree import Group, item

OAK = "#8a6b45"
#: mean density of oak at about 12 % moisture, kg/m3 (EN 338 class D30: 640)
OAK_DENSITY = 640.0


class SquaredTimber(_TimberMember):
    """A hewn or sawn timber ``thickness`` x ``depth`` cut to ``length``.
    It carries no strength class: grade it before any structural check."""

    KIND = "beam"

    def __init__(self, thickness: float, depth: float, length: float):
        self.section_name = f"{thickness:g}x{depth:g}"
        self.grade = None
        self._build(thickness, depth, length, OAK)

    @property
    def mass_kg(self) -> float:
        return self.thickness * self.depth * self.length * 1e-9 * OAK_DENSITY


@dataclass(frozen=True)
class Member:
    """A timber of a frame, by its axis ``(y, z)`` ends; ``b`` along X,
    ``h`` in the frame plane."""

    name: str
    a: Tuple[float, float]
    c: Tuple[float, float]
    b: float
    h: float

    @property
    def length(self) -> float:
        return math.dist(self.a, self.c)


@dataclass(frozen=True)
class FrameShape:
    """Sizes of a common-rafter roof, mm.

    ``span``: between the outer faces of the wall plates; ``rise``: plates to
    ridge; ``collars``: heights of the collar beams; ``post``: a king post
    from the tie beam to the ridge; ``inner``: a second pair of rafters that
    far inside the first (0: none); ``ashlar``: height of the ashlar pieces
    standing on the plates. Sections are ``(breadth, depth)``."""

    span: float
    rise: float
    collars: Tuple[float, ...] = ()
    post: bool = True
    inner: float = 0.0
    ashlar: float = 0.0
    rafter: Tuple[float, float] = (180.0, 200.0)
    tie: Tuple[float, float] = (260.0, 320.0)
    collar: Tuple[float, float] = (180.0, 200.0)
    king: Tuple[float, float] = (240.0, 240.0)


def frame_members(s: FrameShape, principal: bool) -> List[Member]:
    """Members of a principal frame (tie beam, king post, inner rafters) or
    of a common frame between principals."""
    half = s.span / 2
    if s.rise <= 0 or any(not 0 < z < s.rise for z in s.collars):
        raise ArchitectureError("roof frame: collars lie between the plates and the ridge")

    def y_at(z: float, inset: float = 0.0) -> float:
        return half * (1 - z / s.rise) - inset

    out = [Member("Rafter", (e * half, 0.0), (0.0, s.rise), *s.rafter) for e in (-1, 1)]
    out += [Member("Collar beam", (-y_at(z), z), (y_at(z), z), *s.collar) for z in s.collars]
    if s.ashlar:
        out += [Member("Ashlar piece", (e * y_at(s.ashlar), 0.0), (e * y_at(s.ashlar), s.ashlar), s.collar[0], s.collar[0]) for e in (-1, 1)]
    if principal:
        out.append(Member("Tie beam", (-half, 0.0), (half, 0.0), *s.tie))
        if s.inner:
            top = s.rise * (1 - s.inner / half)
            out += [Member("Inner rafter", (e * (half - s.inner), 0.0), (0.0, top), *s.rafter) for e in (-1, 1)]
        if s.post:
            out.append(Member("King post", (0.0, 0.0), (0.0, s.rise - s.rafter[1]), *s.king))
    elif not s.collars:
        raise ArchitectureError("roof frame: a common frame needs a collar beam")
    return out


def roof_frame(name: str, shape: FrameShape, principal: bool, **finish) -> Group:
    """One frame as a group of timbers."""
    kw = dict(material="oak", color=OAK)
    kw.update(finish)
    g = Group(name)
    for m in frame_members(shape, principal):
        (y0, z0), (y1, z1) = m.a, m.c
        g.add(item(SquaredTimber, m.name, thickness=m.b, depth=m.h, length=round(m.length, 1), **kw),
              at=(0, y0, z0), z=(0, y1 - y0, z1 - z0), x=(1, 0, 0))  # fmt: skip
    return g


def timber_roof(name: str, length: float, shape: FrameShape, *, spacing: float, principal_every: int = 5,
                purlins: Sequence[float] = (), braces: bool = True, **finish) -> Group:  # fmt: skip
    """Frames along ``length`` (x from 0), wall plates, ridge and purlins.

    Args:
        spacing: target distance between frames.
        principal_every: every n-th frame is a principal.
        purlins: heights of the longitudinal timbers.
        braces: wind braces between the king posts.
    """
    kw = dict(material="oak", color=OAK)
    kw.update(finish)
    g, n = Group(name), max(1, round(length / spacing))
    main, common = roof_frame("Principal frame", shape, True, **finish), roof_frame("Common frame", shape, False, **finish)
    posts = []
    for i in range(n + 1):
        x = length * i / n
        full = i % principal_every == 0 or i == n
        g.add(main if full else common, at=(x, 0, 0))
        if full:
            posts.append(x)
    b, d = shape.collar

    def rail(label, y, z, w=b, h=d):
        g.add(item(SquaredTimber, label, thickness=w, depth=h, length=round(length, 1), **kw), at=(0, y, z), z=(1, 0, 0), x=(0, 1, 0))

    for e in (-1, 1):
        rail("Wall plate", e * shape.span / 2 * .985, -d, 1.3 * b, d)
        for z in purlins:
            rail("Purlin", e * shape.span / 2 * (1 - z / shape.rise) - e * .9 * d, z)
    if shape.post:
        for z in list(shape.collars) + [shape.rise - 1.4 * d]:
            rail("Ridge rail", 0.0, z - d if z < shape.rise - 2 * d else z)
        if braces:
            for x0, x1 in zip(posts, posts[1:]):
                run, lift = (x1 - x0) / 2, min(shape.rise * .3, (x1 - x0) / 2)
                q = item(SquaredTimber, "Wind brace", thickness=.8 * b, depth=.8 * d, length=round(math.hypot(run, lift), 1), **kw)
                top = shape.rise - 1.4 * d
                g.add(q, at=(x0, 0, top - lift), z=(run, 0, lift), x=(0, 1, 0))
                g.add(q, at=(x1, 0, top - lift), z=(-run, 0, lift), x=(0, 1, 0))
    return g
