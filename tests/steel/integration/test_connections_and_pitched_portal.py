"""Bolt groups / fillet welds (EN 1993-1-8) and the pitched portal frame."""

import math

import pytest

from cadbuildr.analysis import (
    check_equilibrium,
    collect_foundation_part_instances,
    solve_static,
)
from cadbuildr.architecture.steel import (
    BoltGroup,
    PitchedPortalFrame,
    WeldLine,
    bolt_group_check,
    fillet_weld_check,
)


def test_bolt_group_concentric_shear_resistance() -> None:
    g = BoltGroup(bolt="M20", bolt_class="8.8", rows=3, cols=1, pitch=70, e1=50, e2=50)
    c = bolt_group_check(g, 3 * 50e3, plate_t=20)  # 50 kN per bolt
    fv_rd = 0.6 * 800 * 245 / 1.25  # 94.08 kN
    assert c.utilization == pytest.approx(50e3 / fv_rd, rel=1e-6)
    assert c.ok and "Screening only" in c.to_text()


def test_bolt_group_eccentric_moment_elastic_method() -> None:
    g = BoltGroup(rows=2, cols=2, pitch=100, gauge=100, e1=50, e2=50)
    # pure moment: every corner bolt at r = 70.7 mm takes M·r/Σr² = M/(4r)
    m = 10e6
    forces = g.bolt_forces(0.0, m)
    r = math.hypot(50, 50)
    assert forces == pytest.approx([m / (4 * r)] * 4)
    with pytest.raises(ValueError, match="1.2 d0"):
        BoltGroup(e1=20)
    with pytest.raises(KeyError):
        BoltGroup(bolt_class="12.9")


def test_bearing_governs_on_a_thin_plate() -> None:
    g = BoltGroup(rows=2, cols=1, pitch=70, e1=40, e2=40)
    thin = bolt_group_check(g, 100e3, plate_t=4)
    thick = bolt_group_check(g, 100e3, plate_t=20)
    assert thin.utilization > thick.utilization


def test_fillet_weld_simplified_method() -> None:
    lines = [WeldLine((-50, -100), (-50, 100)), WeldLine((50, -100), (50, 100))]
    c = fillet_weld_check(lines, throat=4, v=200e3, grade="S355")
    fw_rd = 4 * 490 / (math.sqrt(3) * 0.9 * 1.25)
    assert c.utilization == pytest.approx((200e3 / 400) / fw_rd, rel=1e-6)
    with_m = fillet_weld_check(lines, throat=4, v=200e3, moment=5e6)
    assert with_m.utilization > c.utilization
    with pytest.raises(ValueError):
        fillet_weld_check(lines, throat=0)


@pytest.mark.opensees
def test_pitched_portal_geometry_and_analysis() -> None:
    pf = PitchedPortalFrame(span=12000, height=5000, pitch=10)
    poses = {i.name: i.translation for i in collect_foundation_part_instances(pf)}
    assert {"col_left", "col_right", "rafter_left", "rafter_right"} <= set(poses)
    ideal = pf.analysis_model()
    m = ideal.model
    apex_z = (5000 + 6000 * math.tan(math.radians(10))) / 1000
    assert any(
        abs(n.x - 6.0) < 1e-6 and abs(n.z - apex_z) < 1e-6 for n in m.nodes.values()
    )
    r = solve_static(m, "ULS-1")
    check_equilibrium(m, r)
    rz = sorted(v[2] for v in r.reactions_by_node.values())
    assert rz[0] == pytest.approx(rz[1], rel=1e-6)  # symmetric
    rep = pf.report()
    assert {c.member for c in rep.checks} == {
        "col_left",
        "col_right",
        "rafter_left",
        "rafter_right",
    }
    assert "Pitched portal frame" in rep.to_text()
