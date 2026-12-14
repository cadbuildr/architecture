"""Deck assembly, stud checks (EC5 / NDS) and shear in span_check."""

import math

import pytest

from cadbuildr.analysis import collect_foundation_part_instances
from cadbuildr.foundation.library.evaluate import evaluate
from cadbuildr.architecture.timber import (
    Deck,
    DimensionalLumber,
    StudWall,
    span_check,
    stud_check,
    timber_grade,
)


def test_stud_check_ec5_matches_hand_calculation() -> None:
    stud = DimensionalLumber(size="45x145mm", length=2600, grade="C24")
    c = stud_check(stud, axial=10e3, moment=500.0)
    g = timber_grade("C24")
    a, i_y = 45 * 145, 45 * 145**3 / 12
    lam = 2600 / math.sqrt(i_y / a)
    lam_rel = lam / math.pi * math.sqrt(21 / 7400)
    k = 0.5 * (1 + 0.2 * (lam_rel - 0.3) + lam_rel**2)
    kc = 1 / (k + math.sqrt(k * k - lam_rel**2))
    expected = (10e3 / a) / (kc * g["fc"]) + (500e3 / (i_y / 72.5)) / g["fb"]
    assert c.buckling_factor == pytest.approx(kc, rel=1e-9)
    assert c.utilization == pytest.approx(expected, rel=1e-9)
    assert c.method == "EC5 6.3.2"


def test_stud_check_nds_column_stability() -> None:
    post = DimensionalLumber(size="4x4", length=2400, grade="DF-L No.2")
    short = stud_check(post, 10e3, 0.0, effective_length=300)
    tall = stud_check(post, 10e3, 0.0)
    assert short.buckling_factor > 0.95 > tall.buckling_factor
    assert tall.utilization > short.utilization
    # Euler-type failure is reported, not hidden
    assert not stud_check(post, 400e3, 0.0).ok


@pytest.mark.opensees
def test_span_check_reports_shear() -> None:
    c = span_check(DimensionalLumber(size="2x10", length=3658), spacing=406)
    w = c.w_design
    assert c.shear_stress == pytest.approx(
        1.5 * (w * 3.658 / 2) / (38.1 * 234.95), rel=1e-6
    )
    assert 0 < c.shear_utilization < 1
    # a short heavily loaded beam fails on shear before bending
    stubby = span_check(
        DimensionalLumber(size="2x12", length=600), spacing=3000, live_kpa=60
    )
    assert stubby.shear_utilization > stubby.bending_utilization


@pytest.mark.opensees
def test_stud_wall_report_uses_asd_for_nds_and_uls_for_en() -> None:
    nds = StudWall().report()
    assert all(combo.startswith("ASD") for combo, _ in nds.checks.values())
    assert nds.ok and len(nds.checks) == len(StudWall().studs)
    en = StudWall(
        stud="45x145mm", spacing=600, grade="C24", length=3600, height=2600
    ).report(wind_kpa=1.0)
    assert all(combo.startswith("ULS") for combo, _ in en.checks.values())
    tall = StudWall(height=4200).report(wind_kpa=1.5)
    assert not tall.ok
    assert "Governing" in tall.to_text()


@pytest.mark.opensees
def test_deck_geometry_and_report() -> None:
    deck = Deck(length=3658, projection=3048, height=900, joist="2x8", spacing=406)
    poses = {i.name: i.translation for i in collect_foundation_part_instances(deck)}
    assert poses["joist_1"] == pytest.approx((406.0, 0.0, 900 - 184.15 / 2))
    assert poses["beam"][1] == pytest.approx(3048 - 115 / 2)
    assert poses["post_0"][2] == pytest.approx(0.0)
    assert len(deck.posts) == 3 and len(deck.boards) > 15
    rep = deck.report()
    assert rep.ok and "Deck overall: OK" in rep.to_text()
    assert rep.joist.span_mm == pytest.approx(3048 - 115 / 2)
    long = Deck(projection=5000, joist="2x6", decking=False).report()
    assert not long.joist.ok


def test_deck_errors_and_eval() -> None:
    with pytest.raises(ValueError, match="no post"):
        Deck(height=400)
    result = evaluate(
        {
            "item": "architecture.timber:Deck",
            "inputs": {"length": 2400, "decking": False},
        }
    )
    assert result["ok"], result
