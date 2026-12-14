"""Portal frame: geometry from anchors, analysis from the same DAG."""

import pytest

from cadbuildr.analysis import (
    check_equilibrium,
    collect_foundation_part_instances,
    elements_of,
    solve_static,
)
from cadbuildr.architecture.steel import PortalFrame


def test_parts_placed_without_transforms() -> None:
    pf = PortalFrame(span=6000, height=4000, column="HEA 200", rafter="IPE 300")
    poses = {i.name: i.translation for i in collect_foundation_part_instances(pf)}
    assert set(poses) == {"col_left", "col_right", "rafter", "base_left", "base_right"}
    assert poses["col_right"] == pytest.approx((6000.0, 0.0, 0.0))
    assert poses["rafter"] == pytest.approx((95.0, 0.0, 4000.0))  # HEA 200 h = 190
    assert poses["base_right"] == pytest.approx((6000.0, 0.0, 0.0))


def test_idealization_connects_system_lines() -> None:
    ideal = PortalFrame().analysis_model(segments=4)
    m = ideal.model
    assert sorted(ideal.members) == ["col_left", "col_right", "rafter"]
    assert ideal.kinds["rafter"] == "beam"
    # 2 bases + 2 eaves + 3 rafter interior nodes; all merged by connect()
    assert len(m.nodes) == 7
    assert len(elements_of(m, "rafter")) == 4
    tops = sorted((n.x, n.z) for n in m.nodes.values() if n.z > 0 and n.x in (0.0, 6.0))
    assert [c for t in tops for c in t] == pytest.approx([0.0, 4.0, 6.0, 4.0])


@pytest.mark.opensees
def test_gravity_is_symmetric_and_balanced() -> None:
    m = PortalFrame().analysis_model().model
    r = solve_static(m, "ULS-1")
    check_equilibrium(m, r)
    rz = sorted(v[2] for v in r.reactions_by_node.values())
    assert rz[0] == pytest.approx(rz[1], rel=1e-6)


@pytest.mark.opensees
def test_pinned_bases_sway_more_than_fixed() -> None:
    def sway(base):
        m = PortalFrame(base=base).analysis_model().model
        r = solve_static(m, "W")
        check_equilibrium(m, r)
        return max(abs(d[0]) for d in r.displacements_by_node.values())

    assert sway("pinned") > 2 * sway("fixed")


@pytest.mark.opensees
def test_report_is_a_screening_report() -> None:
    rep = PortalFrame().report()
    text = rep.to_text()
    assert "Screening only" in text
    assert {c.member for c in rep.checks} == {"col_left", "col_right", "rafter"}
    assert rep.ok
    small = PortalFrame(span=12000, rafter="IPE 200", column="HEA 100").report(
        imposed_kn_m=15.0
    )
    assert not small.ok
