"""NDS size factors / Table 4D selection, and EN creep in span_check."""

import pytest

from cadbuildr.architecture.timber import DimensionalLumber, GlulamBeam, span_check, stud_check
from cadbuildr.architecture.timber.standards.grades import (
    PSI,
    UnsupportedGradeError,
    member_design_values,
    nds_size_factors,
)


def test_nds_table_4a_size_factors() -> None:
    assert nds_size_factors(1.5, 3.5) == (1.5, 1.15)  # 2x4
    assert nds_size_factors(1.5, 9.25) == (1.1, 1.0)  # 2x10
    assert nds_size_factors(1.5, 13.25) == (0.9, 0.9)  # 2x14: unconservative if ignored
    assert nds_size_factors(3.5, 7.25) == (1.3, 1.05)  # 4x8
    g = member_design_values("SPF No.2", 38.1, 13.25 * 25.4)
    assert g["fb"] == pytest.approx(875 * PSI * 0.9)


def test_posts_and_timbers_use_table_4d_or_refuse() -> None:
    g = member_design_values("DF-L No.2", 5.5 * 25.4, 5.5 * 25.4)
    assert g["fc"] == pytest.approx(700 * PSI) and g["standard"].endswith("4D")
    with pytest.raises(UnsupportedGradeError):
        stud_check(
            DimensionalLumber(size="6x6", length=2400, grade="SPF No.2"), 10e3, 0.0
        )


@pytest.mark.opensees
def test_span_check_uses_cf_for_2x14() -> None:
    c = span_check(DimensionalLumber(size="2x14", length=5000), spacing=406)
    assert c.fb == pytest.approx(875 * PSI * 0.9)


@pytest.mark.opensees
def test_en_total_deflection_includes_creep() -> None:
    beam = GlulamBeam(width=140, depth=400, length=6000)
    sc1 = span_check(beam, spacing=2500, dead_kpa=1.0, live_kpa=2.0)
    sc2 = span_check(beam, spacing=2500, dead_kpa=1.0, live_kpa=2.0, service_class=2)
    assert sc2.deflection_total > sc1.deflection_total > sc1.deflection_live
    with pytest.raises(ValueError):
        span_check(beam, service_class=4)
