"""Riveted members: piece lists, rivet positions, geometry and catalogue."""

import math
from collections import Counter

import pytest

from cadbuildr.architecture import riveted as rv
from cadbuildr.foundation import Assembly, Part
from cadbuildr.foundation.dag_utils import show_dag
from cadbuildr.foundation.library import get_manifest

MEMBERS = {
    "lattice": rv.lattice_girder(3000.0),
    "crossed": rv.lattice_girder(3000.0, crossed=True),
    "angle laced": rv.lattice_girder(3000.0, 600, 800, bar=45, bar_t=5, rivet=14, end_clear=300, bar_angles=True),
    "box": rv.box_column(1500.0),
    "laced box": rv.box_column(1500.0, plies=2, plated=("+x", "+y"), laced=("-x", "-y")),
    "girder": rv.plate_girder(1500.0, covers=2),
}


def test_manifest():
    m = get_manifest("cadbuildr.architecture.riveted")
    assert m["library"]["id"] == "architecture.riveted"
    assert {i["cls"] for i in m["items"]} == {
        "StructuralRivet", "AngleBar", "FlatBar", "LatticeGirder",
        "BoxColumn", "PlateGirder", "GussetPlate",
    }  # fmt: skip


@pytest.mark.parametrize("name", MEMBERS)
def test_every_rivet_joins_at_least_two_pieces_over_its_whole_grip(name):
    m = MEMBERS[name]
    assert m.rivet_count > 0
    for g in m.rivets:
        for q in g.points:
            hit = set()
            for j in range(40):
                t = g.grip * (j + 0.5) / 40
                p = tuple(q[k] + t * g.axis[k] for k in range(3))
                inside = [i for i, pc in enumerate(m.pieces) if pc.contains(p)]
                assert len(inside) == 1, f"{name}: rivet at {q}, {t:.1f} mm deep"
                hit.update(inside)
            assert len(hit) >= 2


@pytest.mark.parametrize("name", MEMBERS)
def test_rivets_clear_each_other(name):
    m = MEMBERS[name]
    for g in m.rivets:
        low = 2.2 * rv.rivet_size(g.diameter).hole
        pts = g.points
        for i in range(len(pts)):
            for j in range(i):
                assert math.dist(pts[i], pts[j]) >= low


def _dot(a, b):
    return sum(i * j for i, j in zip(a, b))


def _corners(p):
    y = (p.z[1] * p.x[2] - p.z[2] * p.x[1], p.z[2] * p.x[0] - p.z[0] * p.x[2], p.z[0] * p.x[1] - p.z[1] * p.x[0])
    return [tuple(p.origin[k] + a * p.x[k] + b * y[k] for k in range(3)) for a, b in p.profile], y


@pytest.mark.parametrize("name", ["lattice", "crossed", "laced box"])
def test_lacing_bars_do_not_overlap(name):
    bars = [p for p in MEMBERS[name].pieces if p.size.startswith("FL")]
    assert bars
    for i, a in enumerate(bars):
        ca, ya = _corners(a)
        for b in bars[:i]:
            if a.z != b.z:
                continue
            cb, yb = _corners(b)
            apart = False
            for ax in (a.x, ya, b.x, yb, a.z):  # separating axes
                pa = [_dot(ax, c) for c in ca]
                pb = [_dot(ax, c) for c in cb]
                if ax == a.z:  # different layers
                    apart |= abs(pa[0] - pb[0]) >= a.length
                else:
                    apart |= min(pa) >= max(pb) or min(pb) >= max(pa)
            assert apart, f"{name}: bars {a.origin} and {b.origin} overlap"


@pytest.mark.parametrize("name", MEMBERS)
def test_one_part_holds_the_whole_piece_list(name):
    m = MEMBERS[name]
    p = rv.member_part(m)
    assert len(p.operations) == len(m.pieces)
    assert show_dag(p)
    assert p.mass_kg == pytest.approx(m.mass_kg())


def test_detail_has_a_solid_for_each_piece_and_rivet():
    m = rv.lattice_girder(800.0)
    asm = rv.detail_assembly(m)
    assert len(asm.components) == len(m.pieces) + m.rivet_count
    assert show_dag(asm)


def test_masses():
    angle = rv.AngleBar(leg=100, thickness=12, length=1000)
    assert angle.mass_kg == pytest.approx((100 * 12 + 88 * 12) * 1e-6 * 7700)
    assert rv.FlatBar(100, 10, 1000).mass_kg == pytest.approx(7.7)


def test_tally_counts_repeats():
    m = MEMBERS["lattice"]
    t = rv.Tally()
    t.add(m, 3)
    assert t.piece_count == 3 * len(m.pieces)
    assert t.rivet_count == 3 * m.rivet_count == t.rivets_by_diameter()[16.0]
    assert t.mass_kg == pytest.approx(3 * m.mass_kg())


def test_place_makes_independent_copies():
    asm = Assembly()
    rivet = rv.StructuralRivet("16", 20)
    for i in range(3):
        rv.place(asm, rivet, (100.0 * i, 0, 0))
    assert [c.frame.position[0] for c in asm.components] == [0, 100, 200]
    assert len({id(c.frame) for c in asm.components}) == 3


def test_place_between_centres_the_member():
    asm = Assembly()
    rv.place_between(asm, rv.LatticeGirder(length=1000), (0, 0, 0), (0, 1200, 0))
    assert asm.components[0].frame.position == pytest.approx([0, 100, 0])


def test_patterns():
    assert rv.line(1000, 120, 40)[0] == 40 and rv.line(1000, 120, 40)[-1] == 960
    assert len(rv.grid(4, 3, 80, 90, 20)) == 12
    with pytest.raises(ValueError, match="pitch"):
        rv.grid(4, 2, 30, 90, 20)


def test_bad_inputs():
    with pytest.raises(KeyError, match="DIN 124"):
        rv.StructuralRivet("21", 20)
    with pytest.raises(ValueError, match="edge"):
        rv.gusset([(0, 0), (200, 0), (200, 200), (0, 200)], 12, [(10, 100)])
    with pytest.raises(ValueError, match="overlap"):
        rv.lattice_girder(1000, width=100)
    with pytest.raises(ValueError, match="faces"):
        rv.lattice_girder(1000, faces=("top",))


@pytest.mark.parametrize("cls", ["StructuralRivet", "AngleBar", "FlatBar", "LatticeGirder",
                                 "BoxColumn", "PlateGirder", "GussetPlate"])  # fmt: skip
def test_defaults_build(cls):
    p = getattr(rv, cls)()
    assert isinstance(p, Part) and show_dag(p)


def test_angle_between_keeps_heel_and_legs():
    p = rv.angle_between((0, 0, 0), (0, 1000, 0), (1, 0, 0), 80, 10)
    assert p.length == pytest.approx(1000) and p.area == pytest.approx(1500)
    assert p.contains((70, 500, -5)) and p.contains((5, 500, -70))
    assert not p.contains((40, 500, -40))


def test_end_clear_keeps_lacing_off_the_ends():
    m = MEMBERS["angle laced"]
    z = [q[2] for g in m.rivets for q in g.points]
    assert min(z) >= 300 and max(z) <= 2700


def test_light_drawing_follows_the_lacing():
    m = rv.lattice_girder(3000.0, 600, 800, end_clear=300)
    assert len(m.light) == 8 < len(m.pieces)
    bands = [p for p in m.light if p.size.startswith("PL")]
    bars = [p for p in m.pieces if p.size.startswith("FL")]
    for bar in bars:  # the middle of every bar lies in a band
        (x0, _), (x1, _) = bar.profile[0], bar.profile[1]
        mid = tuple(bar.origin[k] + (x0 + x1) / 2 * bar.x[k] + bar.length / 2 * bar.z[k] for k in range(3))
        assert any(b.contains(mid) for b in bands)
    light = rv.member_part(m, light=True)
    assert len(light.operations) == 1
    assert light.mass_kg == pytest.approx(m.mass_kg()) and light.rivet_count == m.rivet_count
    assert show_dag(light)


@pytest.mark.parametrize(
    "outline",
    [
        [(0, 0), (80, 0), (80, 10), (10, 10), (10, 80), (0, 80)],
        [(0, 0), (0, 40), (90, 40), (90, 0)],  # clockwise
        [(math.cos(a / 5) * r, math.sin(a / 5) * r) for r, t in ((500, 1), (450, -1)) for a in range(8)[::t]],
    ],
)
def test_light_mesh_is_closed_and_keeps_the_volume(outline):
    piece = rv.members.Piece(
        "x", tuple((float(x), float(y)) for x, y in outline), 700.0, 700.0, (5.0, 6.0, 7.0), (0.0, 0.6, 0.8), (1.0, 0.0, 0.0)
    )
    v, f = rv.parts.light_mesh([piece])
    edges = Counter()
    volume = 0.0
    for a, b, c in f:
        p, q, r = ([round(x, 4) for x in v[i]] for i in (a, b, c))
        volume += sum(p[i] * (q[i - 2] * r[i - 1] - q[i - 1] * r[i - 2]) for i in range(3)) / 6
        for s, e in ((p, q), (q, r), (r, p)):
            edges[tuple(s), tuple(e)] += 1
    assert all(n == 1 and edges[e, s] == 1 for (s, e), n in edges.items())
    assert volume == pytest.approx(piece.area * piece.length, rel=1e-5)
