import pytest

from cadbuildr.analysis import displacement_magnitudes
from cadbuildr.architecture.steel import BridgeGeometry, SimpleHBeamBridge


@pytest.mark.opensees
def test_simple_h_beam_bridge_static_flow() -> None:
    bridge = SimpleHBeamBridge(BridgeGeometry(span_m=12.0, width_m=4.0, panels=6))
    model, result = bridge.run_static()

    assert len(model.nodes) == 14
    assert len(model.beam_elements) == 19
    assert "deck_live" in model.load_cases

    mags = displacement_magnitudes(result)
    assert len(mags) > 0
    assert max(mags.values()) > 0.0
