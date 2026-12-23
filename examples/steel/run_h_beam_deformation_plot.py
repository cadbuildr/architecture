"""Deformed shape of one H-beam: a desktop script, not a workspace design.

Needs OpenSees and matplotlib. From a clone of this repository:

    uv run --extra analysis --with "matplotlib<3.11" python examples/steel/run_h_beam_deformation_plot.py
"""

from pathlib import Path

from cadbuildr.analysis import (
    AnalysisModel,
    BeamElement,
    LoadCase,
    NodalLoad,
    Node,
    SupportCondition,
    displacement_magnitudes,
    plot_deformation_overlay_2d,
    solve_static,
)
from cadbuildr.analysis.core import MaterialModel, SectionModel


def main() -> None:
    model = AnalysisModel()
    model.add_node(Node(id="n1", x=0.0, y=0.0, z=0.0))
    model.add_node(Node(id="n2", x=1.5, y=0.0, z=0.0))
    model.add_material(MaterialModel(name="steel", young_modulus=200e9, density=7850.0))
    model.add_section(
        SectionModel(
            name="h_beam_equivalent",
            area=0.006,
            iy=2.2e-5,
            iz=8.0e-6,
            j=4.0e-6,
        )
    )
    model.beam_elements.append(
        BeamElement(
            id="e1",
            start_node_id="n1",
            end_node_id="n2",
            material="steel",
            section="h_beam_equivalent",
        )
    )
    model.supports.append(SupportCondition(node_id="n1"))
    model.add_load_case(
        LoadCase(name="tip_load", nodal_loads=[NodalLoad(node_id="n2", fz=-1000.0)])
    )

    result = solve_static(model, "tip_load")
    magnitudes = displacement_magnitudes(result)

    fig, _ = plot_deformation_overlay_2d(
        model,
        result,
        plane="xz",
        scale=200.0,
        title="Simple H-beam: undeformed vs deformed (scaled x200)",
    )
    out_path = Path(__file__).resolve().parent / "out" / "h_beam_deformation_overlay.png"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=160, bbox_inches="tight")

    print("=== H-beam deformation run ===")
    print(f"Nodes: {len(model.nodes)}")
    print(f"Beam elements: {len(model.beam_elements)}")
    for node_id, disp in result.displacements_by_node.items():
        ux, uy, uz = disp
        print(
            f"{node_id}: ux={ux:.6e}, uy={uy:.6e}, uz={uz:.6e}, |u|={magnitudes[node_id]:.6e}"
        )
    print(f"Plot saved: {out_path}")


if __name__ == "__main__":
    main()
