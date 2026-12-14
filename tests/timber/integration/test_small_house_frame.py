import pytest

from cadbuildr.analysis import check_equilibrium

from ..designs.small_house_frame_design import HouseGeometry, SmallHouseFrameDesign


@pytest.mark.opensees
def test_small_house_frame_runs_static() -> None:
    house = SmallHouseFrameDesign(
        id="house_test",
        geometry=HouseGeometry(
            length=6.0,
            width=4.5,
            story_height_1=2.6,
            story_height_2=2.3,
            wall_stud_count_long=6,
            wall_stud_count_short=4,
            floor_joist_count=7,
        ),
    )
    model, result = house.run_static(level="standard")
    assert len(model.beam_elements) > 40
    assert "house_lateral_wind" in model.load_cases
    check_equilibrium(model, result)
    mags = {
        node_id: (disp[0] ** 2 + disp[1] ** 2 + disp[2] ** 2) ** 0.5
        for node_id, disp in result.displacements_by_node.items()
    }
    assert len(mags) > 0
    assert max(mags.values()) > 0.0
