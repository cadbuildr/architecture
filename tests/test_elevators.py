"""Elevators and the counted assembly tree they are built on."""

import math

import numpy as np
import pytest

from cadbuildr.architecture import elevators as ev
from cadbuildr.architecture.kit import Piece, Tree, angle_outline, i_outline, polygon_area, pose, rect, triangulate


def _drawn(tree):
    return {k: r["quantity"] for k, r in tree.totals().items()}


def test_defaults_pass_every_check():
    rows = ev.ElevatorSpec().check(200_000)
    assert len(rows) == 7 and all(r["ok"] for r in rows), rows


@pytest.mark.parametrize("change, rule", [(dict(sheave_d=500.0), "sheave"), (dict(ropes=2), "rope"), (dict(bracket_pitch=5000.0), "bracket"), (dict(hoistway=(2200.0, 2108.0)), "side clearance")])
def test_a_bad_size_fails_its_check(change, rule):
    bad = [r["rule"] for r in ev.ElevatorSpec(**change).check(50_000) if not r["ok"]]
    assert any(rule in r for r in bad), bad


def test_rope_safety_is_strength_over_load():
    s = ev.ElevatorSpec()
    kgm, mbl = ev.ROPES[s.rope_d]
    load = (s.car_mass + s.duty + s.ropes * kgm * 100) * ev.G / 1e3
    assert s.rope_safety(100_000) == pytest.approx(s.ropes * mbl / load)


def test_code_table_is_linear_between_rows_and_held_at_the_ends():
    assert ev.by_speed(ev.ROPE_SAFETY, 0.1) == 7.95
    assert ev.by_speed(ev.ROPE_SAFETY, 1.25) == pytest.approx(8.9)
    assert ev.by_speed(ev.ROPE_SAFETY, 20) == 11.9


def test_elevator_geometry_and_counts():
    stops = [0, 4000, 8000, 12000]
    s = ev.ElevatorSpec()
    e = ev.Elevator(s, stops, car_at=2)
    q = _drawn(e)
    assert e.travel == 12000
    assert q["entrance frame and sill"] == len(stops)
    assert q["ROPE-8x19-16"] == s.ropes
    assert q["SHACKLE"] == 2 * s.ropes
    lo, hi = e.bounds()
    assert lo[2] <= -3000 and hi[2] >= 12000 + 6500
    # car and counterweight balance about the middle of the travel
    assert e.cwt_z == 12000 - 8000


def test_car_weighs_what_the_spec_says():
    s = ev.ElevatorSpec(car_mass=2100.0)
    assert ev.car(s).mass == pytest.approx(2100.0)


def test_counterweight_reaches_its_mass():
    s = ev.ElevatorSpec()
    m = ev.counterweight(s, 1500.0).mass
    assert s.cwt_mass <= m * 1.02 and m < s.cwt_mass * 1.15


def test_double_deck_has_two_cabs():
    c = ev.car(ev.ElevatorSpec(decks=2, deck_pitch=3500.0))
    assert _drawn(c)["cab shell"] == 2


def test_stops_must_rise():
    with pytest.raises(ValueError):
        ev.Elevator(ev.ElevatorSpec(), [0, 3000, 2000])


def test_pit_without_room_for_a_buffer_is_refused():
    with pytest.raises(ValueError, match="pit_depth"):
        ev.Elevator(ev.ElevatorSpec(), [0, 3000], pit_depth=900)


def test_every_piece_has_a_body():
    for _, p, _ in ev.Elevator(ev.ElevatorSpec(), [0, 3000, 6000]).walk():
        assert (p.hi - p.lo).min() > 1 and p.mass > 0, p.label


def test_bank_keeps_hoistways_apart():
    lay = ev.BankLayout(8, ev.ElevatorSpec())
    p = lay.positions()
    assert len(p) == 8
    for i, a in enumerate(p):
        for b in p[:i]:
            assert abs(a[0] - b[0]) >= lay.pitch - 1e-6 or abs(a[1] - b[1]) >= lay.spec.hoistway[1]
    b = ev.Bank(lay, [0, 3500, 7000], entrances=False)
    assert _drawn(b)["cab shell"] == 8


# ---------------------------------------------------------------- kit


def test_pose_is_a_rotation():
    m = pose((1, 2, 3), (1, 1, 0), (0, 0, 1))
    assert np.allclose(m[:3, :3] @ m[:3, :3].T, np.eye(3)) and np.linalg.det(m[:3, :3]) == pytest.approx(1)


def test_triangles_cover_a_concave_outline():
    for o in (angle_outline(100, 80, 10), i_outline(300, 150, 7, 11)):
        tri = triangulate(o)
        assert len(tri) == len(o) - 2
        assert sum(polygon_area([o[i] for i in t]) for t in tri) == pytest.approx(polygon_area(o))


def test_members_are_one_closed_mesh_with_the_right_volume():
    runs = [((0, 0, 0), (1000, 0, 0)), ((0, 0, 0), (0, 700, 700))]
    p = Piece("brace", "structural steel", "#808080").members(angle_outline(60, 60, 6), runs)
    assert p.volume == pytest.approx(polygon_area(angle_outline(60, 60, 6)) * (1000 + math.hypot(700, 700)))


def test_a_piece_placed_twice_shows_twice():
    t = Tree("pair")
    b = Piece("block", "granite", "#808080").box((0, 0, 0), (10, 10, 10))
    t.add(b)
    t.add(b, (100, 0, 0))
    t.count("BOLT", "bolt", 4, "2 per block")
    assert t.placed() == 2 and _drawn(t) == {"block": 2, "BOLT": 4}
    assert t.bounds()[1][0] == 110
    assert len(t.assembly().components) == 2


def test_unknown_material_is_refused():
    with pytest.raises(ValueError):
        Piece("x", "unobtainium", "#000000")


def test_posts_and_stacks_measure_their_prisms():
    a, b = rect(0, 0, 10, 20), rect(100, 0, 10, 10)
    assert Piece("p", "brick", "#808080").posts([a, b], 0, 5).volume == pytest.approx(1500)
    q = Piece("q", "brick", "#808080").stacks([(a, 0, 5), (b, 10, 20)])
    assert q.volume == pytest.approx(2000) and q.hi[2] == 20


def test_loft_volume():
    p = Piece("bar", "copper", "#808080").loft([[(x, y, z) for x, y in rect(0, 0, 10, 10)] for z in (0, 50)])
    assert p.volume == pytest.approx(5000)
