"""Deformation contour of one H-beam: a desktop script, not a workspace design.

Needs OpenSees, Gmsh and matplotlib. From a clone of this repository:

    uv run --extra analysis --with gmsh --with "matplotlib<3.11" python examples/steel/run_h_beam_contour_plot.py
"""

from __future__ import annotations

from pathlib import Path

import gmsh
import numpy as np

from cadbuildr.analysis import (
    AnalysisModel,
    BeamElement,
    LoadCase,
    NodalLoad,
    Node,
    SupportCondition,
    plot_surface_deformation_contour,
    solve_static,
)
from cadbuildr.analysis.core import MaterialModel, SectionModel
from cadbuildr.architecture.steel import HBeamDimensions


def _surface_triangles_from_gmsh() -> tuple[np.ndarray, np.ndarray]:
    node_tags, coords, _ = gmsh.model.mesh.getNodes()
    points = np.asarray(coords, dtype=float).reshape(-1, 3)
    tag_to_idx = {int(tag): i for i, tag in enumerate(node_tags.tolist())}

    tri_list: list[list[int]] = []
    element_types, _, element_node_tags = gmsh.model.mesh.getElements(dim=2)
    for etype, nodes_flat in zip(element_types, element_node_tags):
        props = gmsh.model.mesh.getElementProperties(etype)
        num_nodes = int(props[3])
        flat = np.asarray(nodes_flat, dtype=np.int64)
        if num_nodes <= 0:
            continue
        elems = flat.reshape(-1, num_nodes)
        if num_nodes >= 3 and (etype == 2 or num_nodes in {3, 6, 10}):
            for e in elems:
                tri_list.append(
                    [
                        tag_to_idx[int(e[0])],
                        tag_to_idx[int(e[1])],
                        tag_to_idx[int(e[2])],
                    ]
                )
        elif num_nodes >= 4 and (etype == 3 or num_nodes in {4, 8, 9}):
            for e in elems:
                a = tag_to_idx[int(e[0])]
                b = tag_to_idx[int(e[1])]
                c = tag_to_idx[int(e[2])]
                d = tag_to_idx[int(e[3])]
                tri_list.append([a, b, c])
                tri_list.append([a, c, d])

    triangles = np.asarray(tri_list, dtype=int)
    return points, triangles


def _build_analysis_model(length: float) -> tuple[AnalysisModel, list[float]]:
    model = AnalysisModel()
    n_segments = 28
    x_nodes = np.linspace(0.0, length, n_segments + 1).tolist()

    for i, x in enumerate(x_nodes):
        model.add_node(Node(id=f"n{i}", x=float(x), y=0.0, z=0.0))

    model.add_material(MaterialModel(name="steel", young_modulus=200e9, density=7850.0))
    model.add_section(
        SectionModel(
            name="h_beam_equivalent", area=0.006, iy=2.2e-5, iz=8.0e-6, j=4.0e-6
        )
    )

    for i in range(n_segments):
        model.beam_elements.append(
            BeamElement(
                id=f"e{i}",
                start_node_id=f"n{i}",
                end_node_id=f"n{i+1}",
                material="steel",
                section="h_beam_equivalent",
            )
        )

    model.supports.append(SupportCondition(node_id="n0"))
    model.add_load_case(
        LoadCase(
            name="tip_load",
            nodal_loads=[NodalLoad(node_id=f"n{n_segments}", fz=-1000.0)],
        )
    )
    return model, x_nodes


def _solver_displacement_field(
    points: np.ndarray, x_nodes: list[float], nodal_u: np.ndarray
) -> np.ndarray:
    disp = np.zeros((points.shape[0], 3), dtype=float)
    for i, p in enumerate(points):
        x = float(np.clip(p[0], x_nodes[0], x_nodes[-1]))
        j = int(np.searchsorted(x_nodes, x, side="right"))
        j = max(1, min(j, len(x_nodes) - 1))
        x0, x1 = x_nodes[j - 1], x_nodes[j]
        t = 0.0 if abs(x1 - x0) < 1e-12 else (x - x0) / (x1 - x0)
        disp[i] = (1.0 - t) * nodal_u[j - 1] + t * nodal_u[j]
    return disp


def main() -> None:
    dims = HBeamDimensions(
        length=1.5,
        total_height=0.3,
        flange_width=0.2,
        web_thickness=0.012,
        flange_thickness=0.02,
    )
    model, x_nodes = _build_analysis_model(dims.length)
    result = solve_static(model, "tip_load")
    nodal_u = np.array(
        [result.displacements_by_node[f"n{i}"] for i in range(len(x_nodes))],
        dtype=float,
    )

    gmsh.initialize()
    try:
        gmsh.model.add("h_beam_contour")
        occ = gmsh.model.occ

        occ.addBox(
            0.0,
            -dims.flange_width / 2.0,
            dims.total_height / 2.0 - dims.flange_thickness,
            dims.length,
            dims.flange_width,
            dims.flange_thickness,
        )
        occ.addBox(
            0.0,
            -dims.flange_width / 2.0,
            -dims.total_height / 2.0,
            dims.length,
            dims.flange_width,
            dims.flange_thickness,
        )
        occ.addBox(
            0.0,
            -dims.web_thickness / 2.0,
            -dims.total_height / 2.0 + dims.flange_thickness,
            dims.length,
            dims.web_thickness,
            dims.total_height - 2.0 * dims.flange_thickness,
        )
        occ.synchronize()

        gmsh.option.setNumber("Mesh.CharacteristicLengthMin", 0.035)
        gmsh.option.setNumber("Mesh.CharacteristicLengthMax", 0.08)
        gmsh.model.mesh.generate(2)

        points, triangles = _surface_triangles_from_gmsh()
        disp_vec = _solver_displacement_field(points, x_nodes, nodal_u)
        disp_mag = np.linalg.norm(disp_vec, axis=1)

        fig, _ = plot_surface_deformation_contour(
            points,
            triangles,
            disp_mag,
            displacement_vector=disp_vec,
            deformation_scale=120.0,
            title="H-beam Total Deformation (OpenSees static, scaled)",
        )
        out_path = Path(__file__).resolve().parent / "out" / "h_beam_deformation_contour.png"
        out_path.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(out_path, dpi=170, bbox_inches="tight")
        print(f"Contour plot saved: {out_path}")
        print(f"Surface nodes: {points.shape[0]}, triangles: {triangles.shape[0]}")
        print(f"Deformation min/max: {disp_mag.min():.6e} / {disp_mag.max():.6e}")
        tip_uz = result.displacements_by_node[f"n{len(x_nodes)-1}"][2]
        print(f"Tip displacement uz: {tip_uz:.6e} m")
    finally:
        gmsh.finalize()


if __name__ == "__main__":
    main()
