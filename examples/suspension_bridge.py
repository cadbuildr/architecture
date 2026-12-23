"""Cables, saddles and stiffening trusses of a 600 m suspension span, sized
from the span, the sag and the tower height."""

import numpy as np
from cadbuildr.foundation import show

from cadbuildr.architecture.kit import Piece, Tree
from cadbuildr.architecture.suspension import (
    BoxChord,
    ParallelWireCable,
    TowerSaddle,
    built_up,
    cable_profile,
    suspender_paths,
    truss_runs,
    tubes,
)

SPAN, SIDE, TOP, DECK, Y = 600_000, 200_000, 95_000, 30_000, 9_000
profile = cable_profile(SPAN, 60_000, TOP, [(SIDE, DECK + 2_000)] * 2)
cable = ParallelWireCable(wires=5_000, wire_d=5.0, strands=37)
panels = np.arange(-SPAN / 2, SPAN / 2 + 1, 10_000)

t = Tree("Suspension span")
top, bottom = BoxChord(600, 16, 450, (150, 150, 16), (600, 14), True), BoxChord(600, 16, 450, (150, 150, 16), (600, 14), False)
a, b = profile.tower_slopes()
saddle = TowerSaddle(cable.outside_d, a, b, 4_000, 1_800, 1_600)
for y in (-Y, Y):
    for name, span in (("left", profile.left), ("main", profile.main), ("right", profile.right)):
        p = span.points(40)
        t.add(cable.draw(np.c_[p[:, 0], np.full(len(p), y), p[:, 1]], f"Main cable, {name} span"))
    ropes = [r for x in panels[1:-1] for r in suspender_paths(x, profile.z(x), DECK, cable.outside_d, cable.outside_d, 1, y=y)]
    t.add(tubes(Piece("Suspender", "structural steel", "#c0362c", qty=len(ropes)), ropes, 40, 6))
    runs = truss_runs(list(panels), lambda x: DECK, 7_500, y)
    t.add(built_up(Piece("Top chord", "structural steel", "#c0362c", qty=len(runs["top"])), top.light(), runs["top"]))
    t.add(built_up(Piece("Bottom chord", "structural steel", "#c0362c", qty=len(runs["bottom"])), bottom.light(), runs["bottom"]))
    t.add(built_up(Piece("Web member", "structural steel", "#c0362c", qty=len(runs["diagonal"])), [[(-150, -150), (150, -150), (150, 150), (-150, 150)]], runs["diagonal"] + runs["vertical"], (0, 1, 0)))
    for sx in (-1, 1):
        t.add(saddle.tree(1_500), (sx * SPAN / 2, y, TOP - 1_500 - saddle.intersection_rise), x=(sx, 0, 0))
print(f"cable {profile.length / 1000:.1f} m, {cable.d:.0f} mm, {cable.mass_per_m:.0f} kg/m, void ratio {cable.void_ratio:.2f}")
show(t.assembly())
