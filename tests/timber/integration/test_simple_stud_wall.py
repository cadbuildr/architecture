import pytest

from cadbuildr.analysis import check_equilibrium, displacement_magnitudes, elements_of
from cadbuildr.architecture.timber import BasicWoodElement, SimpleStudWall


def test_basic_wood_element_exists_for_reuse() -> None:
    assert BasicWoodElement is not None


@pytest.mark.opensees
def test_simple_stud_wall_static_flow() -> None:
    wall = SimpleStudWall(id="wall_test", width=3.0, height=2.5, stud_count=5)
    model, result = wall.run_static(level="standard")

    # 5 studs + sill and top plate, each split at the 3 interior studs (connect()).
    assert len(model.beam_elements) == 13
    assert len(elements_of(model, "wall_test_sill")) == 4
    check_equilibrium(model, result)
    assert "wall_lateral" in model.load_cases
    mags = displacement_magnitudes(result)
    assert len(mags) > 0
    assert max(mags.values()) > 0.0
