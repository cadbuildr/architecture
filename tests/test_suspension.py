"""Suspension bridge module: closed-form checks and buildable drawings."""

import math

import numpy as np
import pytest

from cadbuildr.architecture.kit import Piece
from cadbuildr.architecture.suspension import (
    BoxChord,
    CableSpan,
    ParallelWireCable,
    TowerSaddle,
    built_up,
    cable_band,
    cable_profile,
    hexagon_strands,
    prism_mesh,
    suspender,
    suspender_length,
    suspender_paths,
    truss_runs,
    tube_mesh,
)

FT = 304.8
GG = cable_profile(4200 * FT, 470 * FT, 746 * FT, [(1138 * FT, 210.5 * FT)] * 2)


def closed(v, f):
    """Every edge is shared by two faces that run it in opposite ways."""
    e = np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]])
    a, b = {tuple(q) for q in e.tolist()}, {tuple(q[::-1]) for q in e.tolist()}
    return len(a) == len(e) and a == b


def volume(v, f):
    a, b, c = v[f[:, 0]], v[f[:, 1]], v[f[:, 2]]
    return float(np.einsum("ij,ij->i", a, np.cross(b, c)).sum() / 6)


def test_span_length_matches_a_fine_polyline():
    s = CableSpan(0, 10_000, 100_000, 60_000, 4_000)
    p = s.points(4000)
    assert s.length() == pytest.approx(np.linalg.norm(np.diff(p, axis=0), axis=1).sum(), rel=1e-6)
    assert s.length(0, 40_000) + s.length(40_000, 100_000) == pytest.approx(s.length())
    assert s.z(50_000) == pytest.approx(35_000 - 4_000)
    assert s.slope(20_000) == pytest.approx((s.z(20_001) - s.z(19_999)) / 2, rel=1e-6)
    assert CableSpan(0, 0, 3000, 4000, 0).length() == pytest.approx(5000)


def test_profile_has_one_horizontal_tension():
    h = [s.horizontal_tension(300.0) for s in (GG.left, GG.main, GG.right)]
    assert h[0] == pytest.approx(h[1]) == pytest.approx(h[2])
    assert GG.z(0) == pytest.approx(276 * FT)
    assert GG.z(2100 * FT) == pytest.approx(746 * FT)
    a, b = GG.tower_slopes(1)
    assert a == pytest.approx(4 * 470 / 4200) and b > 0
    assert GG.tower_slopes(-1) == pytest.approx((a, b))
    with pytest.raises(ValueError):
        GG.z(1e9)
    with pytest.raises(ValueError):
        cable_profile(0, 1, 1, [(1, 1)] * 2)


def test_strands_and_wires():
    assert [len(hexagon_strands(n)) for n in (1, 2, 5)] == [1, 7, 61]
    p = np.array(hexagon_strands(5))
    d = np.linalg.norm(p[:, None] - p[None], axis=2) + 9 * np.eye(61)
    assert d.min() == pytest.approx(1.0)
    c = ParallelWireCable(27572, 4.8768, 61, 916.0, 3.76)
    assert set(c.strand_wires()) == {452} and 0.15 < c.void_ratio < 0.25
    w = c.wire_centres()
    assert len(w) == 27572 and np.hypot(*w.T).max() <= c.d / 2 + c.wire_d
    q = w[:400]
    assert (np.linalg.norm(q[:, None] - q[None], axis=2) + 99 * np.eye(400)).min() > c.wire_d
    one = math.pi * (c.d + 3.76)
    assert c.wrapping_length(3.76 * 100) == pytest.approx(100 * one)
    assert ParallelWireCable(100, 5, 1).void_ratio == pytest.approx(0.20)


def test_meshes_are_closed_and_outward():
    v, f, vol = prism_mesh([[(0, 0), (10, 0), (10, 20), (0, 20)]], [((0, 0, 0), (100, 0, 0)), ((0, 50, 0), (30, 50, 40))])
    assert closed(v, f) and volume(v, f) == pytest.approx(vol) == pytest.approx(200 * 150)
    v, f = tube_mesh(GG.main.points(30), 460, 24)
    assert closed(v, f) and volume(v, f) > 0
    with pytest.raises(ValueError):
        prism_mesh([[(0, 0), (1, 0), (1, 1)]], [((0, 0, 0), (0, 0, 0))])


def test_suspender_length_is_that_of_the_path():
    a = suspender_length(50_000, 10_000, 500, 300)
    p = suspender_paths(0, 50_000, 10_000, 500, 300, 2, 200)
    assert len(p) == 2
    assert np.linalg.norm(np.diff(p[0], axis=0), axis=1).sum() == pytest.approx(a, rel=1e-3)
    with pytest.raises(ValueError):
        suspender_paths(0, 100, 0, 500, 300)
    t = suspender(0, 50_000, 10_000, 500, 300, 68, 2, 200)
    assert t.totals()["SOCKET-68"]["quantity"] == 4


def test_saddle_turns_the_cable():
    a, b = GG.tower_slopes(1)
    s = TowerSaddle(924, a, b, 6579, 3048, 3223, 34, 203.2, 2950, 210, 3)
    p = s.arc(n=400)
    assert p[-1][0] - p[0][0] == pytest.approx(s.length)
    d = np.diff(p, axis=0)
    assert -d[-1][1] / d[-1][0] == pytest.approx(a, rel=0.01)
    assert d[0][1] / d[0][0] == pytest.approx(b, rel=0.01)
    # both end tangents pass through one point over the crown
    zi = s.intersection_rise
    x_main = p[-1][0] - (zi - p[-1][1]) / a
    x_side = p[0][0] + (zi - p[0][1]) / b
    assert x_main == pytest.approx(x_side, abs=1.0)
    t = s.tree(2000)
    lo, hi = t.bounds()
    assert hi[2] <= 3223 + 1 and lo[2] == pytest.approx(-203.2, abs=5)
    assert t.totals()["SADDLE-ROLLER"]["quantity"] == 34
    with pytest.raises(ValueError):
        TowerSaddle(924, a, b, 6579, 3048, 3223, 60, 203.2, 2950).tree(2000)


def test_band_and_chord():
    t = cable_band(913, 1254, 10, 54, 750, 0.5, 2, 68)
    n = t.totals()
    assert n["BAND-BOLT-54"]["quantity"] == 10 and n["BAND-NUT-54"]["quantity"] == 20
    with pytest.raises(ValueError):
        cable_band(913, 1254, 9, 54, 750, ropes=0)
    c = BoxChord(914.4, 28.6, 700, (203.2, 203.2, 22.2), (762, 15.9))
    assert len(c.outlines()) == 7
    assert c.area == pytest.approx(2 * 914.4 * 28.6 + 4 * 22.2 * (2 * 203.2 - 22.2) + 762 * 15.9)
    p = built_up(Piece("c", "structural steel", "#c0362c"), c.outlines(), [((0, 0, 0), (1000, 0, 0))])
    assert p.volume == pytest.approx(c.area * 1000)


def test_truss_runs():
    r = truss_runs([0, 10, 20, 30, 40], lambda x: 100 + x, 25)
    assert [len(r[k]) for k in ("top", "bottom", "vertical", "diagonal")] == [4, 4, 5, 4]
    assert r["diagonal"][0] == ((0, 0.0, 75), (10, 0.0, 110))
    assert r["diagonal"][1] == ((10, 0.0, 110), (20, 0.0, 95))


def test_drawings_build():
    c = ParallelWireCable(300, 5.0, 7, wrap_wire_d=3.0)
    t = c.section(100)
    assert t.totals()["Cable wire"]["quantity"] > 60
    t.assembly().to_dag()
    c.draw(GG.main.points(8))
    cable_band(913, 1254, 10, 54, 750, 0.5, 2, 68).assembly().to_dag()


def test_band_nuts_sit_outside_the_lugs(monkeypatch):
    seen, draw = {}, Piece.mesh

    def mesh(self, v, f, flat=False):
        seen[self.label] = np.asarray(v)
        return draw(self, v, f, flat)

    monkeypatch.setattr(Piece, "mesh", mesh)
    cable_band(930, 900, 12, 54, 900, 0.4, 2, 68, 280)
    nut = abs(seen["Cable band nut"][:, 1])
    assert nut.min() == pytest.approx(450 - 1.1 * 54)
    assert nut.max() < 450


def test_flat_mesh_is_the_same_solid_with_sharp_edges():
    from cadbuildr.architecture.suspension import _flat_mesh

    ell = [(0, 0), (100, 0), (100, 10), (10, 10), (10, 80), (0, 80)]
    outlines = [[(0, 0), (40, 0), (40, 20), (0, 20)], ell]
    runs = [((0, 0, 0), (500, 0, 0)), ((0, 300, 0), (0, 300, 700)), ((10, 20, 30), (400, 500, 600))]
    v, f, vol = prism_mesh(outlines, runs)
    w, h = _flat_mesh(outlines, v, f, 3)
    a, b = np.sort(v[f].reshape(-1, 9), axis=0), np.sort(w[h].reshape(-1, 9), axis=0)
    assert np.allclose(a, b)
    six = np.einsum("ij,ij->i", w[h][:, 0], np.cross(w[h][:, 1], w[h][:, 2])).sum()
    assert six / 6 == pytest.approx(vol)
    # each corner belongs to faces of one plane
    n = np.cross(w[h][:, 1] - w[h][:, 0], w[h][:, 2] - w[h][:, 0])
    n /= np.linalg.norm(n, axis=1)[:, None]
    first = {}
    for t, m in zip(h, n):
        for c in t:
            assert np.allclose(first.setdefault(c, m), m)
