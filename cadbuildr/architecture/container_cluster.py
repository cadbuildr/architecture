"""Container buildings: a row of ISO boxes, one or more levels, built,
lined, glazed, furnished, founded and roofed in one call, then checked and
drawn.

``ContainerCluster`` composes the blocks of :mod:`.containers`
(``build_shell`` per box, ``line_shell``, ``fill_openings``, ``furnish``,
``pier_foundation``, ``grade_pad``, ``mono_roof``). A project gives the
arrangement: the openings per box, what goes in each room and the code to
check against. Anything else a project adds (a stair, a fitted run, a
service route) is placed in a box's room frame (:meth:`room`).

Frame: plan centre of the row at the origin, boxes side by side along Y
(box 0 on the south, -Y), levels up Z from grade, each box's length along
X with its cargo doors on the east end (+X). Box keys are ``(box, level)``.

Checks (:meth:`ContainerCluster.check`): every shell's opening limits and
frames, the roof covering pitch, and per habitable room the least ceiling
height, the glazed and openable window area against the floor area, the
entrance door width, and the envelope U-values (:mod:`.thermal`).

Drawings: the cluster carries the attributes the :mod:`.drawings` views
read (``width``, ``depth``, ``storeys``, ``openings``...), so
``cluster.permit_set("UK")`` draws plans, elevations and a section. Heights
on the drawings are from the underside of the level-0 boxes (the pier
plinth is not drawn).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Sequence, Tuple, Union

from cadbuildr.foundation import Assembly

from .codes import CEILINGS, Finding, door_rule, resolve_code
from .containers import (
    BOARD,
    INSULATION,
    ROOF_OVERHANG,
    ROOF_OVERHANG_LOW,
    ROOF_PITCH,
    SIDE_WALL,
    ContainerError,
    ContainerOpening,
    ContainerSize,
    ShellPlan,
    _size,
    _wall_axes,
    build_shell,
    fill_openings,
    furnish,
    grade_pad,
    line_shell,
    mono_roof,
    pier_foundation,
    stack_origin,
    RAIL_HEIGHT,
)
from .thermal import Envelope

Key = Tuple[int, int]
RoomItems = Union[Sequence, Callable[[float, float], Sequence]]

# Natural light and ventilation per habitable room, as a fraction of its
# floor area: glazing (IRC R303.1, IBC 1204.2: 8 %) [S159]; openable area
# (IRC R303.1, IBC 1202.5.1: 4 %) [S159]; UK purge ventilation by windows
# opening 30 deg or more: 1/20 (Approved Document F vol 1 2021, App. B)
# [S160]; DE Landesbauordnungen: window area 1/8 of the floor area
# (MBO 47 (2) wording in most Laender) [S161].
GLAZING_MIN = {"IRC": 0.08, "IBC": 0.08, "DE": 1.0 / 8.0}
OPENABLE_MIN = {"IRC": 0.04, "IBC": 0.04, "UK": 1.0 / 20.0}
LIGHT_SOURCE = {
    "IRC": "IRC R303.1 [S159]",
    "IBC": "IBC 1204.2 / 1202.5.1 [S159]",
    "UK": "ADF vol 1 (2021) App. B purge ventilation [S160]",
    "DE": "MBO 47 (2) [S161]",
}
#: Share of a window's clear opening that opens (a side-hung casement over
#: a fixed light): ESTIMATED, pass ``openable=`` per opening when known.
OPENABLE_FRACTION_EST = 0.5


@dataclass
class RoomFrame:
    """A placed box's room: ``origin`` its plan centre on the finished
    floor (world mm), ``xi`` / ``yi`` the lined room's half length / width,
    ``height`` floor to ceiling."""

    key: Key
    name: str
    origin: Tuple[float, float, float]
    xi: float
    yi: float
    height: float

    @property
    def area_m2(self) -> float:
        return 4.0 * self.xi * self.yi / 1e6

    def at(self, x: float, y: float, z: float = 0.0) -> Tuple[float, float, float]:
        """World point of (x, y, z) in the room frame."""
        X, Y, Z = self.origin
        return (X + x, Y + y, Z + z)


@dataclass(frozen=True)
class _PlanOpening:
    offset: float
    width: float
    kind: str


@dataclass
class _PlanWall:
    start: Tuple[float, float]
    direction: Tuple[float, float]
    length: float
    thickness: float
    exterior: bool
    openings: List[_PlanOpening] = field(default_factory=list)


@dataclass(frozen=True)
class _PlanRoom:
    name: str
    x0: float
    y0: float
    x1: float
    y1: float
    circle: Optional[float] = None

    @property
    def area_m2(self) -> float:
        return (self.x1 - self.x0) * (self.y1 - self.y0) / 1e6


@dataclass
class _StoreyPlan:
    walls: List[_PlanWall]
    rooms: List[_PlanRoom]
    stair: None = None
    void: None = None


@dataclass(frozen=True)
class _FacadeOpening:
    wall: str
    offset: float
    width: float
    height: float
    sill: float
    kind: str
    storeys: Tuple[int, ...]


class _Roof:
    parapet = 0.0


class ContainerCluster(Assembly):
    """A container building: ``boxes`` ISO boxes side by side, ``levels``
    high, with framed openings, lining, windows and doors, furniture,
    piers, a grade pad and a monopitch roof.

    Args:
        size: ISO 668 code (``"1CC"`` 20 ft...) or a ``ContainerSize``.
        boxes / levels: the row and the stack.
        openings: ``{(box, level): [ContainerOpening, ...]}``.
        rooms: ``{(box, level): name}`` of the habitable rooms (checked
            and labelled on the plans).
        furnishings: ``{(box, level): items or fn(xi, yi) -> items}`` in the
            form ``containers.furnish`` takes.
        plinth: pier tops above grade (``None``: no foundation).
        roof: add the monopitch roof.
        ceiling: line the ceiling inside the box (False when the roof is
            insulated outside, which keeps the full internal height).
        insulation: wall insulation thickness inside the corrugation (mm).
        envelope: the build-ups checked for U-values (``thermal``).
        code: the code profile for the checks and drawings.
        cutaway: leave the box roof sheets, ceilings and roof off.
        before_grade: called after the fit-out with the cluster, to add
            what stands outside (a stair); returns how far the grade pad
            runs past the south face for it (mm).
    """

    def __init__(
        self,
        size: Union[str, ContainerSize] = "1CC",
        boxes: int = 1,
        levels: int = 1,
        openings: Optional[Dict[Key, Sequence[ContainerOpening]]] = None,
        rooms: Optional[Dict[Key, str]] = None,
        furnishings: Optional[Dict[Key, RoomItems]] = None,
        plinth: Optional[float] = 300.0,
        roof: bool = True,
        ceiling: bool = True,
        insulation: float = INSULATION,
        envelope: Optional[Envelope] = None,
        code: str = "UK",
        use: str = "house",
        cutaway: bool = False,
        before_grade: Optional[Callable[["ContainerCluster"], float]] = None,
        name: str = "container_building",
    ):
        super().__init__()
        self.name.value = name
        if boxes < 1 or levels < 1:
            raise ContainerError("a container building needs at least one box")
        self.size = _size(size)
        self.boxes, self.levels = int(boxes), int(levels)
        self.code, self.use = resolve_code(code), use
        self.box_openings = {k: list(v) for k, v in (openings or {}).items()}
        for (b, lv) in self.box_openings:
            if not (0 <= b < boxes and 0 <= lv < levels):
                raise ContainerError(f"openings for box {(b, lv)} outside {boxes} x {levels}")
        self.room_names = dict(rooms or {})
        self.envelope = envelope
        self.plinth = plinth
        self.has_roof = roof and not cutaway
        self.ceiling = ceiling and not cutaway
        self.insulation = float(insulation)
        base = plinth or 0.0
        S = self.size

        self.plans: Dict[Key, ShellPlan] = {}
        self.findings: List[Finding] = []
        for lv in range(levels):
            for b in range(boxes):
                plan = build_shell(
                    self, S, origin=stack_origin(S, b, lv, boxes, base),
                    openings=self.box_openings.get((b, lv), []), tag=f"_{b}_{lv}",
                    roof_sheet=not cutaway,
                )  # fmt: skip
                plan.key = (b, lv)
                self.plans[(b, lv)] = plan
                _, y, z = plan.origin
                self.findings += [
                    Finding(f"box {b}/{lv}: {f.item}", f.value, f.limit, f.ok, f.source)
                    for f in plan.findings
                ]
        if plinth is not None:
            pier_foundation(self, S, boxes, plinth)

        self.inner = 0.0
        self.frames: Dict[Key, RoomFrame] = {}
        for key, plan in self.plans.items():
            self.inner = line_shell(self, plan, ceiling=self.ceiling, insulation=self.insulation)
            fill_openings(self, plan)
            xi, yi = S.length / 2 - self.inner, S.width / 2 - self.inner
            X, Y, Z = plan.origin
            top = S.height - RAIL_HEIGHT - (BOARD + self.insulation if self.ceiling else 0.0)
            self.frames[key] = RoomFrame(
                key, self.room_names.get(key, ""), (X, Y, Z + plan.floor_top),
                xi, yi, top - plan.floor_top,
            )  # fmt: skip
            items = (furnishings or {}).get(key)
            if items is not None:
                furnish(self, plan, items(xi, yi) if callable(items) else items, self.inner)

        self.south_extra = float(before_grade(self)) if before_grade else 0.0
        if plinth is not None:
            grade_pad(self, S, boxes, self.south_extra)
        self.roof_info = None
        if self.has_roof:
            self.roof_info = mono_roof(self, S, boxes, base + levels * S.height)

    # ------------------------------------------------------------- frames
    def room(self, box: int = 0, level: int = 0) -> RoomFrame:
        """The lined room of box ``(box, level)``."""
        try:
            return self.frames[(box, level)]
        except KeyError:
            raise ContainerError(f"no box {(box, level)} in a {self.boxes} x {self.levels} cluster")

    def wall_start(self, box: int, level: int, wall: str, s: float):
        """``ground`` arguments that put an item's left end on the lined
        face of ``wall`` (``"N" | "S" | "W" | "E"``) at ``s`` along it (x for
        N / S, y for W / E, room frame), facing into the room: the frame of
        ``woodworking`` fitted runs and kitchens (run along +X, room at +Y)."""
        r = self.room(box, level)
        X, Y, Z = r.origin
        pts = {
            "N": ((X + s, Y + r.yi), (-1.0, 0.0)),
            "S": ((X + s, Y - r.yi), (1.0, 0.0)),
            "W": ((X - r.xi, Y + s), (0.0, -1.0)),
            "E": ((X + r.xi, Y + s), (0.0, 1.0)),
        }
        if wall not in pts:
            raise ContainerError(f"wall must be N / S / W / E, got {wall!r}")
        (px, py), (dx, dy) = pts[wall]
        return dict(at=(px, py, Z), z_axis=(0.0, 0.0, 1.0), x_axis=(dx, dy, 0.0))

    # ------------------------------------------------------------- checks
    def check(self) -> List[Finding]:
        """Every check: shells, roof covering, habitable rooms, envelope."""
        from .roofs import check_covering

        out = list(self.findings)
        if self.has_roof:
            out.append(check_covering("trapezoidal_sheeting", ROOF_PITCH, "UK", "monopitch roof"))
        code = self.code
        for key, r in self.frames.items():
            if not r.name:
                continue
            tag = f"{r.name} {key[0]}/{key[1]}"
            lim = CEILINGS.get(code)
            out.append(Finding(f"{tag}: ceiling height", r.height,
                               f">= {lim:g}" if lim else "not sourced",
                               r.height >= lim - 1e-6 if lim else None, f"{code} [codes.CEILINGS]"))  # fmt: skip
            area = 4.0 * r.xi * r.yi
            wins = [o for o in self.plans[key].openings if o.kind == "window"]
            glazed = sum(o.width * o.height for o in wins)
            openable = sum(o.width * o.height * _openable(o) for o in wins)
            src = LIGHT_SOURCE.get(code, f"no sourced {code} rule")
            g = GLAZING_MIN.get(code)
            out.append(Finding(f"{tag}: glazed area / floor area", glazed / area,
                               f">= {g:.3f}" if g else "not sourced",
                               glazed / area >= g - 1e-9 if g else None, src))  # fmt: skip
            v = OPENABLE_MIN.get(code)
            out.append(Finding(f"{tag}: openable area / floor area", openable / area,
                               f">= {v:.3f}" if v else "not sourced",
                               openable / area >= v - 1e-9 if v else None, src))  # fmt: skip
        doors = [o for p in self.plans.values() for o in p.openings if o.kind == "door"]
        if doors:
            try:
                rule = door_rule(code, self.use, "entrance")
                need, rsrc = rule.min_clear, rule.source
            except Exception:  # noqa: BLE001 - no rule for this code / use
                need, rsrc = None, f"no sourced {code} entrance width"
            w = max(o.width for o in doors)
            out.append(Finding("entrance door clear opening", w,
                               f">= {need:g}" if need else "not sourced",
                               w >= need - 1e-6 if need else None, rsrc))  # fmt: skip
        if self.envelope is not None:
            out += self.envelope.check(code)
            wall = self.envelope.wall.thickness
            out.append(Finding("wall insulation + board drawn = envelope wall",
                               self.insulation + BOARD, f"= {wall:g}",
                               abs(self.insulation + BOARD - wall) < 0.5, "model consistency"))  # fmt: skip
        return out

    # ------------------------------------------------- drawing attributes
    @property
    def width(self) -> float:  # along X (south / north facades)
        return self.size.length

    @property
    def depth(self) -> float:  # along Y
        return self.boxes * self.size.width

    @property
    def storeys(self) -> int:
        return self.levels

    @property
    def storey_height(self) -> float:
        return self.size.height

    @property
    def slab_thickness(self) -> float:
        return next(iter(self.plans.values())).floor_top

    @property
    def wall_thickness(self) -> float:
        return self.inner

    @property
    def overhang(self) -> float:
        return ROOF_OVERHANG if self.has_roof else 0.0

    @property
    def pitch(self) -> float:
        return ROOF_PITCH if self.has_roof else 0.0

    @property
    def roof_kind(self) -> str:
        return "skillion" if self.has_roof else "flat"

    @property
    def roof(self):
        return _Roof()

    @property
    def height(self) -> float:
        top = self.levels * self.size.height
        if not self.has_roof:
            return top
        run = self.depth + ROOF_OVERHANG + ROOF_OVERHANG_LOW
        return top + 100.0 + run * math.tan(math.radians(ROOF_PITCH))

    @property
    def openings(self) -> List[_FacadeOpening]:
        """The facade openings in the drawings' facade frame."""
        S, D, t = self.size, self.depth, self.inner
        out = []
        for (b, lv), plan in self.plans.items():
            y_lo = b * S.width  # box's south side from the row's south face
            for o in plan.openings:
                if o.wall == "south" and b == 0 or o.wall == "north" and b == self.boxes - 1:
                    off = o.offset
                elif o.wall == "west":  # left end seen from outside = north
                    off = (D - y_lo - S.width) + o.offset - t
                elif o.wall == "east":  # left end = south
                    off = y_lo + o.offset - t
                else:
                    continue  # a wall between two boxes
                out.append(_FacadeOpening(o.wall, off, o.width, o.height, o.sill,
                                          o.kind, (lv,)))  # fmt: skip
        return out

    def _storey_plan(self, level: int) -> _StoreyPlan:
        S, t = self.size, self.inner
        walls, rooms = [], []
        for (b, lv), plan in self.plans.items():
            if lv != level:
                continue
            X, Y, _ = plan.origin
            for wall in ("south", "north", "west", "east"):
                (ox, oy), (dx, dy), (nx, ny), wl = _wall_axes(S, wall)
                exterior = not (
                    (wall == "north" and b < self.boxes - 1) or (wall == "south" and b > 0)
                )
                pw = _PlanWall((X + ox + nx * t / 2, Y + oy + ny * t / 2), (dx, dy), wl, t, exterior)
                pw.openings = [
                    _PlanOpening(o.offset, o.width, "door" if o.kind == "door" else
                                 ("window" if o.kind == "window" else "passage"))
                    for o in plan.openings if o.wall == wall
                ]  # fmt: skip
                walls.append(pw)
            r = self.frames[(b, lv)]
            rooms.append(_PlanRoom(r.name, X - r.xi, Y - r.yi, X + r.xi, Y + r.yi))
        return _StoreyPlan(walls, rooms)

    @property
    def plans_by_level(self) -> List[_StoreyPlan]:
        return [self._storey_plan(k) for k in range(self.levels)]

    def floor_plan_svg(self, storey: int = 0, title: Optional[str] = None) -> str:
        """Level ``storey`` as an SVG floor plan at 1:100 (``plan.floor_plan_svg``)."""
        from .plan import floor_plan_svg

        view = _PlanView(self, self.plans_by_level)
        return floor_plan_svg(view, storey, title=title)

    def permit_set(self, jurisdiction: Optional[str] = None, **title_block):
        """Plans, elevations and a section on titled sheets (``drawings.permit_set``)."""
        from .drawings import permit_set

        return permit_set(self, jurisdiction or self.code, **title_block)


class _PlanView:
    """What ``plan.floor_plan_svg`` reads from a building."""

    def __init__(self, cluster: ContainerCluster, plans: List[_StoreyPlan]):
        self.plans = plans
        self.width, self.depth = cluster.width, cluster.depth
        self.name = cluster.name
        self.wall_stack = None
        self.units = None


def _openable(o: ContainerOpening) -> float:
    f = getattr(o, "openable", None)
    return OPENABLE_FRACTION_EST if f is None else f


__all__ = [
    "GLAZING_MIN",
    "OPENABLE_FRACTION_EST",
    "OPENABLE_MIN",
    "ContainerCluster",
    "RoomFrame",
]
