"""Traction elevators: guide rails and brackets, car (sling, platform, cab,
doors), counterweight, hoist / compensating / governor ropes, gearless
machine, landing entrances, pit buffers, the complete ``Elevator`` and a
``Bank`` of cars round a lobby.

Frame of one elevator (mm, Z up): the origin is the centre of the car
platform in plan, z = 0 the lowest landing; +Y points at the lobby, so the
doors are at +Y and the counterweight runs behind the car at -Y. Guide rails
stand at -X and +X.

``ElevatorSpec`` holds the sizes; ``check()`` screens rope safety factor,
sheave ratio, balance and clearances. ``ESTIMATED`` names every proportion of
this module that has no published source. Equal components are built once
and shared between elevators: place them, do not change them.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from functools import lru_cache
from typing import Dict, List, Sequence, Tuple

from .kit import Piece, Tree, angle_outline, i_outline, rect

G = 9.80665

#: T rails by designation: b1 foot width, h height, k blade, n blade depth,
#: c web, g foot thickness, kg/m (ISO 7465:1983 Tables 1-2 [S220]).
RAILS: Dict[str, Tuple[float, float, float, float, float, float, float]] = {
    "T89/B": (89.0, 61.0, 15.88, 33.4, 9.5, 7.9, 12.3),
    "T127-1/B": (127.0, 88.0, 15.88, 44.5, 9.5, 7.9, 17.8),
    "T127-2/B": (127.0, 88.0, 15.88, 50.8, 9.5, 12.7, 22.7),
}
#: Traction ropes, 8x19 Seale with fibre core, 1370/1770: diameter ->
#: (kg/m, minimum breaking load kN) [S221].
ROPES: Dict[float, Tuple[float, float]] = {13.0: (0.575, 74.7), 16.0: (0.870, 113.9)}
RAIL_LENGTH = 5000.0  # ISO 7465:2007 recommended length [S220]
BRACKET_MAX = 4877.0  # 16 ft, California Title 8 s.3030 [S223]
SHEAVE_RATIO_MIN = 40.0  # ASME A17.1 2.24.2.2 [S222]
ROPES_MIN = 3  # ASME A17.1 2.20.4 [S222]
#: Rope safety factor and oil-buffer stroke (mm) by rope speed (m/s), for
#: passenger service: ASME A17.1 Tables 2.20.3 / 2.22.4.1 [S222][S223].
ROPE_SAFETY = ((0.5, 7.95), (1.0, 8.6), (1.5, 9.2), (2.0, 9.75), (2.5, 10.25), (3.0, 10.7), (3.5, 11.0), (5.0, 11.55), (7.0, 11.9))
OIL_STROKE = ((1.0, 65.0), (1.5, 155.0), (2.0, 270.0), (2.5, 432.0), (3.0, 629.0), (3.5, 845.0), (5.0, 1740.0))


PIT_MIN = 1200.0  # least depth that takes the buffers drawn by ``pit``


def by_speed(table: Sequence[Tuple[float, float]], v: float) -> float:
    """Row of a code table for speed ``v``: linear between rows, held at the
    ends."""
    if v <= table[0][0]:
        return table[0][1]
    for (a, p), (b, q) in zip(table, table[1:]):
        if v <= b:
            return p + (q - p) * (v - a) / (b - a)
    return table[-1][1]


ESTIMATED = {
    "counterweight depth": 250.0,
    "sling section": "C 200 x 75 x 8.5",
    "cab panel": 40.0,
    "door panel": 32.0,
    "counterweight filler height": 120.0,
    "machine body width over sheave diameter": 1.6,
    "machine castings, share of solid": 0.35,
    "empty car mass": 2400.0,
    "bracket pitch": 3000.0,
}

STEEL, DARK, BRASS, GREY, ROPE = "#7c8790", "#4a4f54", "#b5924c", "#a9b1b6", "#2f3336"


@dataclass(frozen=True)
class ElevatorSpec:
    """Sizes of one elevator. The defaults are a 3500 lb passenger car:
    inside 2032 x 1651 x 2235, hoistway 2591 x 2108, door 1067 x 2134
    [S224], with 40 mm cab panels.

    Args:
        duty: rated load, kg.
        speed: rated speed, m/s.
        platform: car platform width x depth.
        cab_height: inside clear height.
        door: clear width x height, centre-opening two-leaf.
        hoistway: clear hoistway width x depth.
        ropes / rope_d: hoist ropes, number and diameter (``ROPES``).
        sheave_d: traction sheave diameter.
        car_rail / cwt_rail: ``RAILS`` designation.
        bracket_pitch: rail bracket spacing.
        car_mass: empty car with sling, kg.
        balance: share of the duty the counterweight carries beyond the car.
        decks: cabs stacked in one sling (2 = double-deck).
        deck_pitch: floor to floor of the decks.
    """

    duty: float = 1588.0
    speed: float = 5.0
    platform: Tuple[float, float] = (2112.0, 1731.0)
    cab_height: float = 2235.0
    door: Tuple[float, float] = (1067.0, 2134.0)
    hoistway: Tuple[float, float] = (2591.0, 2108.0)
    ropes: int = 6
    rope_d: float = 16.0
    sheave_d: float = 760.0
    car_rail: str = "T127-1/B"
    cwt_rail: str = "T89/B"
    bracket_pitch: float = 3000.0
    car_mass: float = 2400.0
    balance: float = 0.45
    decks: int = 1
    deck_pitch: float = 3000.0

    @property
    def cwt_mass(self) -> float:
        return self.car_mass + self.balance * self.duty

    @property
    def sling_height(self) -> float:
        """Plank to crosshead."""
        return (self.decks - 1) * self.deck_pitch + self.cab_height + 700.0

    def rope_safety(self, travel: float) -> float:
        """Breaking load over the static load with the car at the bottom."""
        kgm, mbl = ROPES[self.rope_d]
        load = (self.car_mass + self.duty) * G / 1e3 + self.ropes * kgm * travel / 1e3 * G / 1e3
        return self.ropes * mbl / load

    def trip_time(self, travel: float, accel: float = 1.0) -> float:
        """Seconds for one run from rest to rest at ``accel`` m/s2."""
        s = travel / 1e3
        ramp = self.speed**2 / accel
        return 2 * math.sqrt(s / accel) if s < ramp else s / self.speed + self.speed / accel

    def check(self, travel: float) -> List[dict]:
        w, d = self.hoistway
        rows = [
            ("sheave over rope diameter", self.sheave_d / self.rope_d, ">=", SHEAVE_RATIO_MIN),
            ("rope safety factor, car at the bottom", self.rope_safety(travel), ">=", by_speed(ROPE_SAFETY, self.speed)),
            ("hoist ropes", self.ropes, ">=", ROPES_MIN),
            ("rail bracket pitch", self.bracket_pitch, "<=", BRACKET_MAX),
            ("side clearance, platform to hoistway", (w - self.platform[0]) / 2, ">=", RAILS[self.car_rail][1] + 25.0),
            ("depth for car, counterweight and running clearance", d - self.platform[1], ">=", ESTIMATED["counterweight depth"] + 100.0),
            ("balance share", self.balance, "<=", 0.5),
        ]
        return [dict(rule=r, value=round(v, 2), op=o, limit=n, ok=(v >= n if o == ">=" else v <= n)) for r, v, o, n in rows]


def rail_outline(kind: str) -> List[Tuple[float, float]]:
    """T rail: foot on y = 0, blade along +Y."""
    b1, h, k, n, c, g, _ = RAILS[kind]
    return [(-b1 / 2, 0), (b1 / 2, 0), (b1 / 2, g), (c / 2, g), (c / 2, h - n), (k / 2, h - n), (k / 2, h), (-k / 2, h), (-k / 2, h - n), (-c / 2, h - n), (-c / 2, g), (-b1 / 2, g)]


@lru_cache(maxsize=256)
def rail_run(kind: str, z0: float, z1: float, name: str) -> Tree:
    """One rail line: rails butted on fishplates, brackets counted. Local +Y
    is the blade direction."""
    t = Tree(name, f"RAIL-LINE-{kind}")
    L = z1 - z0
    n = max(1, math.ceil(L / RAIL_LENGTH - 1e-6))
    r = Piece(f"rail {kind}", "structural steel", GREY, pn=f"RAIL-{kind}", qty=n, mass=RAILS[kind][6] * L / 1e3, note=f"{n} lengths of up to {RAIL_LENGTH:.0f} mm", standard="ISO 7465")
    r.prism(rail_outline(kind), L, (0, 0, z0))
    t.add(r)
    t.count(f"FISHPLATE-{kind}", f"Fishplate for {kind}", n - 1, "one per rail joint", material="structural steel")
    bolt = "M12" if kind == "T89/B" else "M16"
    t.count(f"BOLT-FISHPLATE-{bolt}", f"Fishplate bolt {bolt}, nut and washer", 8 * (n - 1), "4 per rail end (A17.1 2.23.7)", material="structural steel")
    return t


@lru_cache(maxsize=256)
def rail_brackets(kind: str, z0: float, z1: float, pitch: float, reach: float) -> Tree:
    """Angle brackets from the hoistway wall (local y = -reach) to the rail
    foot at y = 0."""
    t = Tree("rail brackets", f"BRACKETS-{kind}-{reach:.0f}")
    n = max(2, int((z1 - z0) // pitch) + 1)
    b1 = RAILS[kind][0]
    zs = [z0 + (i + 0.5) * (z1 - z0) / n for i in range(n)]
    x0, xm = -b1 / 2 - 40, 0.0
    p = Piece("rail bracket", "structural steel", STEEL, pn=f"BRACKET-{kind}-{reach:.0f}", qty=n, note="angle bracket on the hoistway steel")
    p.members(angle_outline(75, 75, 8, x0, 0, 1, -1), [((xm, 0, z), (xm, -reach, z)) for z in zs])
    t.add(p)
    p = Piece("rail bracket shoe", "structural steel", STEEL, pn=f"BRACKET-SHOE-{kind}", qty=n, note="plate under the rail foot")
    p.stacks([(rect(0, -5, b1 + 80, 9), z - 80, z + 10) for z in zs])
    t.add(p)
    t.count("CLIP-RAIL", "Forged rail clip", 2 * n, "2 per bracket", material="structural steel")
    t.count("BOLT-RAIL-CLIP", "Rail clip bolt M16", 2 * n, "1 per clip", material="structural steel")
    t.count("BOLT-BRACKET", "Bracket bolt M20 to the hoistway steel", 2 * n, "2 per bracket", material="structural steel")
    return t


@lru_cache(maxsize=256)
def car(s: ElevatorSpec) -> Tree:
    """Car: sling, platform, cab and doors. z = 0 at the lower cab floor."""
    t = Tree("car", "CAR")
    w, d = s.platform
    H = s.sling_height
    sl = Tree("sling", "SLING")
    c = [(0, 0), (75, 0), (75, 8.5), (8.5, 8.5), (8.5, 191.5), (75, 191.5), (75, 200), (0, 200)]
    xs = w / 2 + 12
    p = Piece("sling stile", "structural steel", DARK, qty=4, note="C channel pair each side")
    for sx in (-1, 1):
        for sy in (-1, 1):
            p.prism([(sx * (xs + v), sy * (40 + u)) for u, v in c], H, (0, 0, -300))
    sl.add(p)
    p = Piece("crosshead and safety plank", "structural steel", DARK, qty=4, note="C channel pair at the top and bottom")
    for z in (-300 - 200, -300 + H):
        for sy in (-1, 1):
            p.prism([(sy * (40 + u), v) for u, v in c], 2 * xs + 400, (-xs - 200, 0, z), (1, 0, 0), (0, 1, 0))
    sl.add(p)
    p = Piece("roller guide", "structural steel", STEEL, qty=4, note="three-roller guide shoe at each corner of the sling")
    for z in (-300 - 200 - 90, -300 + H + 200):
        for sx in (-1, 1):
            for sy in (-1, 1):
                p.rods([(sx * (xs + 130), sy * 62)], 45, 40, (0, 0, z + 25))
            p.box((sx * (xs + 100) - 60, -110, z), (sx * (xs + 100) + 60, 110, z + 20))
    sl.add(p)
    p = Piece("safety gear", "structural steel", "#a33a2c", qty=2, note="wedge safeties under the plank, set by the governor")
    for sx in (-1, 1):
        p.box((sx * (xs + 20) - 70, -90, -300 - 200 - 200), (sx * (xs + 20) + 70, 90, -300 - 200 - 92))
    sl.add(p)
    sl.count("BOLT-SLING", "Sling bolt M20, nut and washer", 32, "8 per corner", material="structural steel")
    t.add(sl)
    for k in range(s.decks):
        t.add(_cab(s), (0, 0, k * s.deck_pitch))
    # the parts are drawn as solid envelopes: share out the specified mass
    share = s.car_mass / t.mass
    for q in {id(p): p for _, p, _ in t.walk()}.values():
        q._mass = q.mass * share
    return t


def _cab(s: ElevatorSpec) -> Tree:
    t = Tree("cab", "CAB")
    w, d = s.platform
    h, wall = s.cab_height, ESTIMATED["cab panel"]
    dw, dh = s.door
    p = Piece("platform", "structural steel", STEEL, note="framed platform with finished floor")
    p.box((-w / 2, -d / 2, -120), (w / 2, d / 2, 0))
    t.add(p)
    # the front return walls leave the clear door width
    p = Piece("cab shell", "timber", "#8a5a34", note="wood-panelled walls; the inlay pattern is not drawn")
    out = [(-w / 2, -d / 2), (w / 2, -d / 2), (w / 2, d / 2), (dw / 2, d / 2), (dw / 2, d / 2 - wall), (w / 2 - wall, d / 2 - wall), (w / 2 - wall, -d / 2 + wall), (-w / 2 + wall, -d / 2 + wall), (-w / 2 + wall, d / 2 - wall), (-dw / 2, d / 2 - wall), (-dw / 2, d / 2), (-w / 2, d / 2)]
    p.prism(out, h, (0, 0, 0))
    p.box((-dw / 2, d / 2 - wall, dh), (dw / 2, d / 2, h))
    t.add(p)
    p = Piece("cab roof", "structural steel", STEEL, note="canopy with exhaust fan and escape hatch")
    p.box((-w / 2, -d / 2, h), (w / 2, d / 2, h + 40))
    p.box((-250, -250, h + 40), (250, 250, h + 90))
    p.rods([(w / 2 - 350, -d / 2 + 350)], 150, 140, (0, 0, h + 40))
    t.add(p)
    t.add(_doors(s, "car door leaf", d / 2 + 8))
    p = Piece("car door operator", "structural steel", DARK, note="motor, belt and hanger track over the opening")
    p.box((-dw, d / 2 + 2, dh + 40), (dw, d / 2 + 60, dh + 240))
    p.box((-160, d / 2 - 180, h + 40), (160, d / 2 + 60, h + 260))
    t.add(p)
    p = Piece("car operating panel", "bronze", BRASS, note="call buttons and emergency telephone")
    p.box((dw / 2 + 60, d / 2 - wall - 12, 900), (dw / 2 + 260, d / 2 - wall, 1500))
    t.add(p)
    return t


def _doors(s: ElevatorSpec, name: str, y: float) -> Piece:
    dw, dh = s.door
    p = Piece(name, "structural steel", BRASS, qty=2, mass=dw * (dh + 25) * 45e-6, note="centre-opening leaves, 45 kg/m2 of panel")
    for sx in (-1, 1):
        x0, x1 = sorted((sx * 1.5, sx * (dw / 2 + 25)))
        p.box((x0, y, 8), (x1, y + ESTIMATED["door panel"], dh + 25))
    return p


@lru_cache(maxsize=256)
def counterweight(s: ElevatorSpec, width: float) -> Tree:
    """Frame filled with cast-iron weights to ``cwt_mass``; z = 0 its foot."""
    t = Tree("counterweight", "COUNTERWEIGHT")
    depth, fh = ESTIMATED["counterweight depth"], ESTIMATED["counterweight filler height"]
    fw, fd = width - 160, depth - 50
    each = fw * fd * fh * 7200e-9
    frame = 260.0
    n = math.ceil((s.cwt_mass - frame) / each)
    H = 250 + n * fh + 350
    p = Piece("counterweight frame", "structural steel", DARK, mass=frame, note="two channel uprights with cross members")
    for sx in (-1, 1):
        x0, x1 = sorted((sx * (fw / 2 + 5), sx * width / 2))
        p.box((x0, -depth / 2, 0), (x1, depth / 2, H))
    for z in (0, H - 200):
        p.box((-fw / 2 - 5, -depth / 2, z), (fw / 2 + 5, depth / 2, z + 200))
    t.add(p)
    p = Piece("filler weight", "cast iron", "#5a5f63", qty=n, note="number from car mass + balance share of the duty")
    p.prisms([rect(0, 0, fw, fd - 0.0)], n * fh, (0, 0, 205))
    t.add(p)
    t.top = H
    return t


@lru_cache(maxsize=256)
def machine(s: ElevatorSpec, spread: float) -> Tree:
    """Gearless machine: sheave centre on the origin, axis along X; the car
    drop is at y = +sheave radius and the deflector takes the counterweight
    drop to y = -(spread - radius). Stands on two I bearing beams."""
    t = Tree("gearless machine", "MACHINE")
    r = s.sheave_d / 2
    gw = s.ropes * (s.rope_d + 8) + 60
    p = Piece("traction sheave", "cast iron", "#8d9498", note="grooved for the hoist ropes; grooves not drawn")
    p.rods([(0, 0)], r, gw, (-gw / 2, 0, 0), (1, 0, 0))
    p.rods([(0, 0)], r + 25, 14, (-gw / 2 - 14, 0, 0), (1, 0, 0))
    p.rods([(0, 0)], r + 25, 14, (gw / 2, 0, 0), (1, 0, 0))
    t.add(p)
    body = ESTIMATED["machine body width over sheave diameter"] * s.sheave_d
    p = Piece("motor", "cast iron", "#355b52", note="direct-drive motor on the sheave shaft")
    p.rods([(0, 0)], r + 90, body, (gw / 2 + 60, 0, 0), (1, 0, 0))
    p.box((gw / 2 + 60, -r - 60, -r - 150), (gw / 2 + 60 + body, r + 60, -r * 0.6))
    t.add(p)
    p = Piece("brake", "cast iron", "#a33a2c", note="drum brake, spring applied")
    p.rods([(0, 0)], r + 30, 160, (-gw / 2 - 200, 0, 0), (1, 0, 0))
    for sy in (-1, 1):
        y0, y1 = sorted((sy * (r + 32), sy * (r + 110)))
        p.box((-gw / 2 - 190, y0, -r - 150), (-gw / 2 - 50, y1, r))
    t.add(p)
    p = Piece("outboard bearing pedestal", "cast iron", "#355b52")
    p.box((-gw / 2 - 420, -170, -r - 150), (-gw / 2 - 230, 170, 150))
    t.add(p)
    dr = max(r * 0.8, 20 * s.rope_d)
    dy = -(spread - r) + dr
    if spread > 2 * r + 60:
        p = Piece("deflector sheave", "cast iron", "#8d9498", note="leads the counterweight fall to its hitch")
        p.rods([(0, 0)], dr, gw, (-gw / 2, dy, -r - dr - 260), (1, 0, 0))
        t.add(p)
    p = Piece("machine bearing beam", "structural steel", "#7a4632", qty=2)
    L = spread + 1600
    for x in (-gw / 2 - 330, gw / 2 + 60 + body / 2):
        p.prism(i_outline(380, 180, 12, 19, x * -1.0, 0), L, (0, -L + r + 700, -r - 150 - 190), (0, 1, 0), (-1, 0, 0))
    t.add(p)
    t.count("BOLT-MACHINE", "Machine hold-down bolt M24", 8, "8 per machine", material="structural steel")
    t.count("CONTROLLER", "Controller and selector panel", 1, "1 per car")
    t.beam_top = -r - 150
    for k, _ in t.kids:
        if k.material_name == "cast iron":
            k._mass = k.volume * 7200e-9 * ESTIMATED["machine castings, share of solid"]
    return t


@lru_cache(maxsize=256)
def entrance(s: ElevatorSpec, at: Tuple[float, ...] = (0.0,)) -> Tree:
    """Landing entrances at the heights ``at``: frame, sill, doors and hall
    button of each. y = 0 is the hoistway face, +Y the lobby."""
    t = Tree("landing entrances", "ENTRANCES")
    dw, dh = s.door
    n = len(at)
    box = lambda x0, x1, y0, y1: [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]  # noqa: E731
    frame = [(box(dw / 2, dw / 2 + 90, 45, 200), 0, dh), (box(-dw / 2 - 90, -dw / 2, 45, 200), 0, dh), (box(-dw / 2 - 90, dw / 2 + 90, 45, 200), dh + 0.5, dh + 90), (box(-dw / 2 - 90, dw / 2 + 90, 0, 200), -40, -0.5)]
    t.add(Piece("entrance frame and sill", "bronze", BRASS, qty=n).stacks([(o, z + a, z + b) for z in at for o, a, b in frame]))
    leaf = [box(1, dw / 2, 5, 40), box(-dw / 2, -1, 5, 40)]
    t.add(Piece("landing door leaf", "structural steel", BRASS, qty=2 * n, mass=2 * n * 45.0 * dw / 2 * dh * 1e-6, note="hollow metal, 45 kg/m2").stacks([(o, z + 5, z + dh - 2) for z in at for o in leaf]))
    button = [(box(dw / 2 + 180, dw / 2 + 260, 200, 212), 1000, 1220), (box(-120, 120, 201, 230), dh + 140, dh + 240)]
    t.add(Piece("hall button and lantern", "bronze", BRASS, qty=2 * n).stacks([(o, z + a, z + b) for z in at for o, a, b in button]))
    t.count("INTERLOCK", "Door interlock and hanger set", n, "1 per entrance")
    return t


@lru_cache(maxsize=256)
def pit(s: ElevatorSpec, cwt_y: float, depth: float) -> Tree:
    """Buffers and compensating sheave in the pit; z = 0 the lowest landing."""
    t = Tree("pit equipment", "PIT")
    oil = s.speed > 1.0
    stroke = by_speed(OIL_STROKE, s.speed) if oil else 100.0
    if depth < PIT_MIN:
        raise ValueError(f"pit_depth {depth:.0f} leaves no room for a buffer; give at least {PIT_MIN:.0f}")
    h = min(depth - 900, 2 * stroke + 250)
    p = Piece("oil buffer" if oil else "spring buffer", "structural steel", "#c9a227", qty=3, note="two under the car, one under the counterweight")
    for x, y in ((-450, 0), (450, 0), (0, cwt_y)):
        p.rods([(x, y)], 95, h * 0.55, (0, 0, -depth))
        p.rods([(x, y)], 60, h * 0.45, (0, 0, -depth + h * 0.55))
    t.add(p)
    p = Piece("governor tension sheave", "cast iron", "#8d9498")
    p.rods([(0, 0)], 150, 40, (s.platform[0] / 2 + 60, -s.platform[1] / 2 - 120, -depth + 450), (1, 0, 0))
    t.add(p)
    return t


class Elevator(Tree):
    """One elevator over ``stops`` (landing heights, lowest first).

    Args:
        spec: sizes.
        stops: landing heights in mm from the lowest landing.
        car_at: index of the stop the car stands at.
        pit_depth / overhead: below the lowest and above the highest landing.
        entrances: draw the landing doors.
        skipped: heights passed with no landing (express zone); only listed.
    """

    def __init__(self, spec: ElevatorSpec, stops: Sequence[float], car_at: int = 0, pit_depth: float = 3000.0, overhead: float = 6500.0, entrances: bool = True, name: str = "elevator"):
        super().__init__(name, f"ELEVATOR-{name}".upper().replace(" ", "-"))
        if len(stops) < 2 or list(stops) != sorted(stops):
            raise ValueError("stops must be two or more heights in rising order")
        s = self.spec = spec
        self.stops = [float(z) for z in stops]
        self.travel = self.stops[-1] - self.stops[0]
        z0, z1 = self.stops[0] - pit_depth, self.stops[-1] + overhead
        w, d = s.platform
        hw, hd = s.hoistway
        car_z = self.stops[car_at]
        cd = ESTIMATED["counterweight depth"]
        cy = self.cwt_y = -d / 2 - 60 - cd / 2
        crh, cwh = RAILS[s.car_rail][1], RAILS[s.cwt_rail][1]
        self.machine_z = z1 + spec.sheave_d / 2 + 600
        cw_w = min(w - 200, 1500.0)

        rails = Tree("guide rails", "RAILS")
        foot = w / 2 + 12 + 8.5 + 75 + 60 + crh
        foot = min(foot, hw / 2 - 20)
        for sx in (-1, 1):
            rails.add(rail_run(s.car_rail, z0, z1, "car rail line"), (sx * foot, 0, 0), (0, 0, 1), (0, sx, 0))
            rails.add(rail_brackets(s.car_rail, z0, z1, s.bracket_pitch, max(20.0, hw / 2 - foot)), (sx * foot, 0, 0), (0, 0, 1), (0, sx, 0))
            fx = cw_w / 2 + 25 + cwh
            rails.add(rail_run(s.cwt_rail, z0, z1, "counterweight rail line"), (sx * fx, cy, 0), (0, 0, 1), (0, sx, 0))
        self.add(rails)

        self.add(car(s), (0, 0, car_z))
        c = counterweight(s, cw_w)
        self.cwt_z = self.stops[0] + (self.stops[-1] - car_z)
        self.add(c, (0, cy, self.cwt_z))
        spread = -cy
        r = s.sheave_d / 2
        self.add(machine(s, spread), (0, -r, self.machine_z))
        self.add(self._ropes(car_z, c.top, cy, z0, r, spread))
        self.add(pit(s, cy, pit_depth))
        if entrances:
            self.add(entrance(s, tuple(self.stops)), (0, d / 2 + 45, 0))

    def _ropes(self, car_z: float, cwt_top: float, cy: float, z0: float, r: float, spread: float) -> Tree:
        s = self.spec
        t = Tree("ropes", "ROPES")
        kgm = ROPES[s.rope_d][0]
        top = self.machine_z
        xs = [(i - (s.ropes - 1) / 2) * (s.rope_d + 8) for i in range(s.ropes)]
        hitch = car_z - 300 + s.sling_height + 200
        cwt_hitch = self.cwt_z + cwt_top
        dr = max(r * 0.8, 20 * s.rope_d)
        straight = spread <= 2 * r + 60
        low = top if straight else top - r - dr - 260
        fall_a, fall_b = top - hitch, low - cwt_hitch
        L = fall_a + fall_b + math.pi * r
        p = Piece("hoist rope", "structural steel", ROPE, pn=f"ROPE-8x19-{s.rope_d:.0f}", qty=s.ropes, mass=s.ropes * kgm * L / 1e3, note=f"{L / 1e3:.1f} m each between hitches", standard="EN 12385-5")
        p.rods([(x, 0) for x in xs], s.rope_d / 2, fall_a, (0, 0, hitch))
        p.rods([(x, cy) for x in xs], s.rope_d / 2, fall_b, (0, 0, cwt_hitch))
        t.add(p)
        t.count("SHACKLE", "Wedge socket and spring hitch", 2 * s.ropes, "one at each end of each hoist rope")
        t.count("ROPE-M", f"Hoist rope {s.rope_d:.0f} mm, total length", s.ropes * L / 1e3, "ropes x length", unit="m")
        # compensating ropes balance the hoist rope mass on high rises
        if self.travel > 30000:
            n = max(2, s.ropes // 2)
            m0, m1 = z0 + 700, car_z - 500
            c1 = self.cwt_z
            p = Piece("compensating rope", "structural steel", ROPE, pn=f"ROPE-COMP-{s.rope_d:.0f}", qty=n, mass=n * kgm * (m1 + c1 - 2 * m0) / 1e3, note="hung from car to counterweight round the pit sheave")
            p.rods([(x * 1.6 + 200, 0) for x in xs[:n]], s.rope_d / 2, m1 - m0, (0, 0, m0))
            p.rods([(x * 1.6 + 200, cy) for x in xs[:n]], s.rope_d / 2, c1 - m0, (0, 0, m0))
            t.add(p)
        gx, gy = s.platform[0] / 2 + 80, -s.platform[1] / 2 - 120
        p = Piece("governor rope", "structural steel", ROPE, pn="ROPE-GOV-10", qty=1, mass=0.35 * 2 * (top - z0) / 1e3, note="endless loop over the governor and tension sheaves")
        p.rods([(gx, gy - 150), (gx, gy + 150)], 5, top - z0 - 450, (0, 0, z0 + 450))
        t.add(p)
        p = Piece("overspeed governor", "cast iron", "#a33a2c", note="trips the switch, then the safety gear")
        p.rods([(0, 0)], 150, 60, (gx - 30, gy, top), (1, 0, 0))
        t.add(p)
        t.count("TRAVEL-CABLE-M", "Travelling cable", self.travel / 2e3 + 10, "half the travel plus 10 m", unit="m")
        return t

    def check(self) -> List[dict]:
        return self.spec.check(self.travel)


@dataclass(frozen=True)
class BankLayout:
    """Cars of one group in one or two facing rows across a lobby.

    ``positions()`` gives (x, y, facing) of each car centre, the lobby centred
    on the origin and running along X; ``facing`` is +1 when the doors look
    to +Y.
    """

    cars: int
    spec: ElevatorSpec
    lobby: float = 3000.0
    rows: int = 2
    divider: float = 150.0

    @property
    def pitch(self) -> float:
        return self.spec.hoistway[0] + self.divider

    @property
    def per_row(self) -> int:
        return math.ceil(self.cars / self.rows)

    @property
    def size(self) -> Tuple[float, float]:
        """Plan of the hoistways and lobby (x, y)."""
        return self.per_row * self.pitch + self.divider, self.rows * self.spec.hoistway[1] + (self.lobby if self.rows == 2 else 0.0)

    def positions(self) -> List[Tuple[float, float, int]]:
        front = self.spec.platform[1] / 2 + 45 + 200
        out = []
        for i in range(self.cars):
            row, k = i // self.per_row, i % self.per_row
            x = (k - (self.per_row - 1) / 2) * self.pitch
            if self.rows == 1:
                out.append((x, -front, 1))
            else:
                y = self.lobby / 2 + front
                out.append((x, -y, 1) if row == 0 else (x, y, -1))
        return out


class Bank(Tree):
    """``layout.cars`` elevators over the same stops, cars standing at
    different landings so the group reads as running."""

    def __init__(self, layout: BankLayout, stops: Sequence[float], name: str = "bank", entrances: bool = True, **kw):
        super().__init__(name, f"BANK-{name}".upper().replace(" ", "-"))
        self.layout, self.stops = layout, list(stops)
        for i, (x, y, face) in enumerate(layout.positions()):
            at = (i * 7 + 3) % len(self.stops)
            e = Elevator(layout.spec, stops, car_at=at, entrances=entrances, name=f"{name} car {i + 1}", **kw)
            self.elevator = e
            self.add(e, (x, y, 0), (0, 0, 1), (face, 0, 0))
