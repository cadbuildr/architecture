import pytest

from cadbuildr.analysis.backends import solve_static
from cadbuildr.analysis.core.geometry import Node
from cadbuildr.architecture.steel import (
    SteelBeam,
    SteelColumn,
    SteelFrame,
    WeldedMomentConnection,
)


@pytest.mark.opensees
def test_metal_domain_to_analysis_to_backend_flow() -> None:
    left_column = SteelColumn(
        id="col_left",
        start_node=Node(id="n1", x=0.0, y=0.0, z=0.0),
        end_node=Node(id="n2", x=0.0, y=0.0, z=3.0),
    )
    right_column = SteelColumn(
        id="col_right",
        start_node=Node(id="n3", x=5.0, y=0.0, z=0.0),
        end_node=Node(id="n4", x=5.0, y=0.0, z=3.0),
    )
    beam = SteelBeam(
        id="beam_top",
        start_node=Node(id="n2", x=0.0, y=0.0, z=3.0),
        end_node=Node(id="n4", x=5.0, y=0.0, z=3.0),
    )
    conn = WeldedMomentConnection(id="conn_top", node_a="n2", node_b="n4")
    frame = SteelFrame(
        columns=[left_column, right_column], beams=[beam], connections=[conn]
    )

    model = frame.to_analysis_model(level="standard")
    result = solve_static(model, "gravity")

    assert len(model.beam_elements) >= 3
    assert "n4" in result.displacements_by_node
