import pytest

from cadbuildr.analysis.backends import solve_static
from cadbuildr.architecture.timber import (
    FloorDiaphragm,
    ShearWall,
    SheathingPanel,
    StickFramedHouse,
)


@pytest.mark.opensees
def test_wood_domain_to_analysis_to_backend_flow() -> None:
    wall = ShearWall(id="sw1", width=3.6, height=2.7, base_node_id="base_1")
    diaphragm = FloorDiaphragm(
        id="fd1",
        panel=SheathingPanel(id="fd1_panel", node_ids=("d1", "d2", "d3", "d4")),
    )
    house = StickFramedHouse(shear_walls=[wall], diaphragms=[diaphragm])

    model = house.to_analysis_model(level="detailed")
    result = solve_static(model, "wind_x")

    assert len(model.beam_elements) >= 2
    assert ("base_1" in result.displacements_by_node) or (
        len(result.displacements_by_node) > 0
    )
