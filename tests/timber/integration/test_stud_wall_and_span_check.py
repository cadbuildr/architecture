"""StudWall (CAD -> analysis from the DAG) and the span check.

Benchmarks: an interior stud under out-of-plane wind behaves as a simply
supported member (5wL⁴/384EI); the span check's closed form agrees with an
analysis beam model.
"""

import pytest

from cadbuildr.analysis import (
    check_equilibrium,
    collect_foundation_part_instances,
    elements_of,
    floating_nodes,
    solve_static,
)
from cadbuildr.architecture.timber import (
    DimensionalLumber,
    GlulamBeam,
    StudWall,
    span_check,
)
from cadbuildr.architecture.timber.assemblies.stud_wall import stud_positions


def test_stud_layout_and_placement() -> None:
    xs = stud_positions(3658, 406, 38.1)
    assert xs[0] == pytest.approx(19.05) and xs[-1] == pytest.approx(3638.95)
    assert xs[1:-1] == pytest.approx([406 * k for k in range(1, 9)])
    wall = StudWall(length=3658, height=2438, stud="2x4", spacing=406, sheathing=True)
    poses = {i.name: i.translation for i in collect_foundation_part_instances(wall)}
    assert poses["stud_1"] == pytest.approx((406.0, 0.0, 38.1))
    assert poses["top_plate"][2] == pytest.approx(2438 - 19.05)
    sheets = [n for n in poses if n.startswith("sheet_")]
    assert len(sheets) == 3  # 1220 + 1220 + 1218 trimmed
    assert sum(s.width for s in wall.sheets) == pytest.approx(3658)


@pytest.mark.opensees
def test_wall_idealizes_connected_and_balances() -> None:
    wall = StudWall()
    ideal = wall.analysis_model()
    m = ideal.model
    assert floating_nodes(m) == []
    # plates are split at every stud (end studs sit 19 mm in from the plate ends)
    assert len(elements_of(m, "sill")) == len(wall.studs) + 1
    for combo in ("ULS-Q", "ULS-W"):
        r = solve_static(m, combo)
        check_equilibrium(m, r)


@pytest.mark.opensees
def test_interior_stud_spans_plate_to_plate_out_of_plane() -> None:
    wall = StudWall(length=3658, height=2438, stud="2x4", spacing=406)
    wind_kpa = 0.8
    # element loads are exact: 2 segments only add a midspan node
    ideal = wall.analysis_model(wind_kpa=wind_kpa, segments=2)
    m = ideal.model
    r = solve_static(m, "W")
    stud = "stud_4"
    mid = f"{stud}__n1"
    assert mid in m.nodes
    s = wall.studs[4]
    sec = s.section_properties()
    span = (wall.height - s.thickness) / 1000.0  # plate centre to plate centre
    w = wind_kpa * wall.spacing  # N/m
    ei = m.materials[s.grade].young_modulus * sec.iy * 1e-12
    expected = 5 * w * span**4 / (384 * ei)
    assert r.displacements_by_node[mid][1] == pytest.approx(expected, rel=0.005)


@pytest.mark.opensees
def test_span_check_deck_joist_and_glulam() -> None:
    joist = DimensionalLumber(size="2x10", length=3658)
    ok = span_check(joist, spacing=406, dead_kpa=0.5, live_kpa=1.9)
    assert ok.ok and "D + L" in ok.combination
    assert ok.fe_deflection_live == pytest.approx(ok.deflection_live, rel=0.01)
    assert "Screening only" in ok.to_text()
    too_long = span_check(DimensionalLumber(size="2x6", length=4800), spacing=610)
    assert not too_long.ok
    glulam = span_check(GlulamBeam(), spacing=2500, dead_kpa=1.0, live_kpa=2.0)
    assert glulam.combination == "1.35 G + 1.5 Q"
    with pytest.raises(ValueError):
        span_check(joist, spacing=0)
