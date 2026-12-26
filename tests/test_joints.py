"""Fastened joints: stacks, holes, counts and drawings."""

import math

import numpy as np
import pytest

from cadbuildr.architecture.joints import Joint, pierced, rect, staggered


def area(p, f):
    a, b, c = p[f[:, 0]], p[f[:, 1]], p[f[:, 2]]
    s = ((b - a)[:, 0] * (c - a)[:, 1] - (b - a)[:, 1] * (c - a)[:, 0]) / 2
    assert (s > -1e-6).all()
    return s.sum()


def ring(x, y, r, n=8):
    k = 2 * math.pi * np.arange(n) / n
    return np.c_[x + r * np.cos(k), y + r * np.sin(k)]


def test_pierced_area_and_holes():
    ell = [(0, 0), (900, 0), (900, 300), (300, 300), (300, 900), (0, 900)]
    holes = [ring(x, y, 12) for x in range(60, 260, 60) for y in range(60, 860, 60)] + [ring(x, 150, 12) for x in range(330, 860, 70)]
    p, f = pierced(ell, holes)
    one = 8 * 12 * 12 * math.sin(math.pi / 4) / 2
    assert area(p, f) == pytest.approx(900 * 900 - 600 * 600 - len(holes) * one)
    assert len(f) == len(p) + 2 * len(holes) - 2
    mid = p[f].mean(1)
    for h in holes:
        assert np.linalg.norm(mid - h.mean(0), axis=1).min() > 5


def test_a_hole_outside_is_refused():
    with pytest.raises(ValueError):
        pierced(rect(0, 0, 100, 100), [ring(300, 0, 5)])


def lap():
    j = Joint("Lap")
    j.plate("Plate A", rect(0, 0, 300, 200), 16, (0, 0, 0))
    j.plate("Plate B", rect(100, 0, 300, 200), 12, (0, 0, 16))
    return j


def test_grip_count_and_mass():
    j = lap().fasten("Rivet", [(50, 50, 16), (50, -50, 16)], (0, 0, 1), 25.4)
    assert j.count() == {"Rivet": 2}
    assert j.grips() == {("rivet", 25.4, 28.0): 2}
    assert j.check() == []
    t = j.tree()
    a = next(k for k, _ in t.kids if k.label == "Plate A")
    assert a.volume == pytest.approx((300 * 200 - 2 * math.pi / 4 * 27**2) * 16)
    assert t.assembly().to_dag()


def test_one_line_through_two_walls_takes_the_near_one():
    j = lap()
    j.plate("Far plate A", rect(0, 0, 300, 200), 10, (0, 0, 500))
    j.plate("Far plate B", rect(0, 0, 300, 200), 10, (0, 0, 510))
    j.fasten("Rivet", [(0, 0, 10)], (0, 0, -1), 22)
    j.fasten("Rivet", [(0, 0, 510)], (0, 0, 1), 22)
    assert set(j.grips()) == {("rivet", 22.0, 28.0), ("rivet", 22.0, 20.0)}


def test_faults_are_named():
    with pytest.raises(ValueError, match="holds 1 plies"):
        lap().fasten("Rivet", [(-100, 0, 8)], (0, 0, 1), 22).solve()
    clash = lap().plate("Plate C", rect(0, 0, 300, 200), 12, (0, 0, 20))
    with pytest.raises(ValueError, match="overlaps"):
        clash.fasten("Rivet", [(50, 0, 16)], (0, 0, 1), 22).solve()
    near = lap().fasten("Rivet", [(140, 0, 16), (110, 0, 16)], (0, 0, 1), 22)
    assert any("edge" in m for m in near.check()) and any("spacing" in m for m in near.check())


def test_angle_and_section_plies():
    j = Joint("Seat")
    j.plate("Wall", rect(0, 0, 200, 400), 20, (0, 0, 0), (0, 1, 0), (1, 0, 0))
    j.angle("Angle", (20, -100, 0), (20, 100, 0), (1, 0, 0), (0, 0, 1), (100, 80, 10))
    j.section("Tee", (0, 0, 10), (0, 0, 10.001 + 90), (0, 1, 0), (1, 0, 0), [(-60, 30, 60, 42)])
    j.fasten("Bolt", [(20, 0, 50)], (1, 0, 0), 20, "bolt")
    assert j.grips() == {("bolt", 20.0, 42.0): 1}
    t = j.tree()
    a = next(k for k, _ in t.kids if k.label == "Angle")
    assert a.volume == pytest.approx((100 * 10 + 70 * 10) * 200 - math.pi / 4 * 21.6**2 * 10)
    assert np.allclose(a.lo, (20, -100, 0)) and np.allclose(a.hi, (120, 100, 80))


def test_pulled_part_loses_its_fasteners():
    j = lap().fasten("Rivet", [(50, 50, 16)], (0, 0, 1), 25.4)
    t = j.tree(pull={"Plate B": (0, 0, 200)})
    assert "Rivet" not in {k.label for k, _ in t.kids}
    assert t.bounds()[1][2] == pytest.approx(228)


def test_staggered():
    assert staggered([0, 10], 0, 100, 50) == [(0, 0), (50, 0), (100, 0), (25, 10), (75, 10)]


def test_bore_cuts_without_a_fastener():
    j = lap().bore("Plate A", [(-50, 0, 0)], (0, 0, 1), 60).fasten("Rivet", [(50, 50, 16)], (0, 0, 1), 25.4)
    a, b = (k for k, _ in j.tree().kids if k.label.startswith("Plate"))
    assert a.volume == pytest.approx((300 * 200 - math.pi / 4 * (27**2 + 60**2)) * 16)
    assert b.volume == pytest.approx((300 * 200 - math.pi / 4 * 27**2) * 12)
    assert j.count() == {"Rivet": 1} and j.check() == []


def test_bore_over_an_edge_leaves_a_notch():
    j = Joint("Notch").plate("Plate", rect(0, 0, 300, 200), 10, (0, 0, 0)).bore("Plate", [(0, 100, 0)], (0, 0, 1), 60)
    (p, _), = j.tree().kids
    half = 60 * 60 / 8 * math.pi
    assert p.volume == pytest.approx((300 * 200 - half) * 10, rel=1e-3)
    assert p.volume > (300 * 200 - half) * 10


def test_dense_aligned_grid():
    holes = [ring(x, y, 13.5) for x in range(40, 1400, 45) for y in range(40, 460, 45)]
    p, f = pierced(rect(700, 250, 1500, 500), holes)
    one = 8 * 13.5**2 * math.sin(math.pi / 4) / 2
    assert area(p, f) == pytest.approx(1500 * 500 - len(holes) * one)
