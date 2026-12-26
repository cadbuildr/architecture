"""Deformed shape of a simple H-beam bridge: a desktop script, not a workspace design.

Needs OpenSees and matplotlib. From a clone of this repository:

    uv run --extra analysis --with "matplotlib<3.11" python examples/steel/run_simple_bridge_workflow.py
"""

from pathlib import Path

from cadbuildr.analysis import displacement_magnitudes, plot_deformation_overlay_2d
from cadbuildr.architecture.steel import BridgeGeometry, SimpleHBeamBridge


def main() -> None:
    bridge = SimpleHBeamBridge(BridgeGeometry(span_m=18.0, width_m=6.0, panels=9))
    model, result = bridge.run_static()

    magnitudes = displacement_magnitudes(result)
    max_node = max(magnitudes, key=magnitudes.get)
    max_disp = magnitudes[max_node]

    fig, _ = plot_deformation_overlay_2d(
        model,
        result,
        plane="xz",
        scale=120.0,
        title="Simple H-beam bridge (undeformed vs deformed, scaled)",
    )
    out_path = Path(__file__).resolve().parent / "out" / "simple_h_beam_bridge_overlay.png"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=170, bbox_inches="tight")

    print("=== Simple bridge workflow ===")
    print(f"Nodes: {len(model.nodes)}")
    print(f"Beam elements: {len(model.beam_elements)}")
    print(f"Supports: {len(model.supports)}")
    print(f"Load cases: {list(model.load_cases.keys())}")
    print(f"Max displacement node: {max_node}")
    print(f"Max displacement magnitude: {max_disp:.6e}")
    print(f"Plot saved: {out_path}")


if __name__ == "__main__":
    main()
