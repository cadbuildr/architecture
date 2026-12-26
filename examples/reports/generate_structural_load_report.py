"""PDF report of an H-beam and a small house frame under load: a desktop script, not a workspace design.

Needs OpenSees, Gmsh and matplotlib. From a clone of this repository:

    uv run --extra analysis --with gmsh --with "matplotlib<3.11" python examples/reports/generate_structural_load_report.py

The PDF is written to `out/` next to this file.
"""

from __future__ import annotations

import importlib.util
import math
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from cadbuildr.analysis import (
    AnalysisModel,
    BeamElement,
    LoadCase,
    NodalLoad,
    Node,
    SupportCondition,
    connect,
    solve_static,
)
from cadbuildr.analysis.core import MaterialModel, SectionModel
from cadbuildr.analysis.idealization.compiler import compile_components
from cadbuildr.analysis.idealization.context import IdealizationContext
from cadbuildr.analysis.visualization.contour import plot_surface_deformation_contour

_ROOT = Path(__file__).resolve().parents[2]
_HOUSE_DESIGN_PATH = _ROOT / "tests/timber/designs/small_house_frame_design.py"
_HOUSE_SPEC = importlib.util.spec_from_file_location(
    "small_house_frame_design", _HOUSE_DESIGN_PATH
)
if _HOUSE_SPEC is None or _HOUSE_SPEC.loader is None:
    raise RuntimeError(f"Unable to load house design module at {_HOUSE_DESIGN_PATH}")
_HOUSE_MODULE = importlib.util.module_from_spec(_HOUSE_SPEC)
sys.modules[_HOUSE_SPEC.name] = _HOUSE_MODULE
_HOUSE_SPEC.loader.exec_module(_HOUSE_MODULE)
HouseGeometry = _HOUSE_MODULE.HouseGeometry
SmallHouseFrameDesign = _HOUSE_MODULE.SmallHouseFrameDesign


@dataclass(frozen=True)
class HBeamDims:
    length: float = 1.5
    total_height: float = 0.3
    flange_width: float = 0.2
    web_thickness: float = 0.012
    flange_thickness: float = 0.02


def _build_hbeam_model(
    load_n: float, dims: HBeamDims
) -> tuple[AnalysisModel, list[float]]:
    model = AnalysisModel()
    n_segments = 28
    x_nodes = np.linspace(0.0, dims.length, n_segments + 1).tolist()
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
            nodal_loads=[NodalLoad(node_id=f"n{n_segments}", fz=-load_n)],
        )
    )
    return model, x_nodes


def _hbeam_mesh(dims: HBeamDims) -> tuple[np.ndarray, np.ndarray]:
    import gmsh

    gmsh.initialize()
    try:
        gmsh.model.add("h_beam_report")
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
    finally:
        gmsh.finalize()


def _interpolate_disp(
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


def _new_house_model() -> AnalysisModel:
    house = SmallHouseFrameDesign(id="house_report", geometry=HouseGeometry())
    model = compile_components(
        house.components(), context=IdealizationContext(level="standard")
    )
    connect(model)  # join the members where they meet
    for node in model.nodes.values():
        if abs(node.z) < 1e-9:
            model.supports.append(SupportCondition(node_id=node.id))
    return model


def _apply_self_weight(model: AnalysisModel, case_name: str) -> None:
    acc: dict[str, float] = {nid: 0.0 for nid in model.nodes}
    g = 9.81
    for beam in model.beam_elements:
        n1 = model.nodes[beam.start_node_id]
        n2 = model.nodes[beam.end_node_id]
        sec = model.sections[beam.section]
        mat = model.materials[beam.material]
        length = math.sqrt((n2.x - n1.x) ** 2 + (n2.y - n1.y) ** 2 + (n2.z - n1.z) ** 2)
        total_weight = mat.density * sec.area * g * length
        acc[beam.start_node_id] -= 0.5 * total_weight
        acc[beam.end_node_id] -= 0.5 * total_weight
    loads = [NodalLoad(node_id=nid, fz=fz) for nid, fz in acc.items() if abs(fz) > 0.0]
    model.add_load_case(LoadCase(name=case_name, nodal_loads=loads))


def _add_wind_one_side(
    model: AnalysisModel, case_name: str, base_case: str, fx_each: float
) -> None:
    y_max = max(node.y for node in model.nodes.values())
    combined: dict[str, tuple[float, float, float]] = {}
    for load in model.load_cases[base_case].nodal_loads:
        combined[load.node_id] = (load.fx, load.fy, load.fz)
    for node in model.nodes.values():
        if abs(node.y - y_max) < 1e-9 and node.z > 0.0:
            fx, fy, fz = combined.get(node.id, (0.0, 0.0, 0.0))
            combined[node.id] = (fx + fx_each, fy, fz)
    loads = [
        NodalLoad(node_id=nid, fx=v[0], fy=v[1], fz=v[2]) for nid, v in combined.items()
    ]
    model.add_load_case(LoadCase(name=case_name, nodal_loads=loads))


def _plot_frame_3d(model: AnalysisModel, result, *, scale: float, title: str):
    import matplotlib.pyplot as plt
    from matplotlib import cm
    from matplotlib.colors import Normalize
    from mpl_toolkits.mplot3d.art3d import Line3DCollection

    mags = {
        nid: math.sqrt(u[0] ** 2 + u[1] ** 2 + u[2] ** 2)
        for nid, u in result.displacements_by_node.items()
    }
    max_mag = max(mags.values()) if mags else 1.0
    norm = Normalize(vmin=0.0, vmax=max_mag if max_mag > 0.0 else 1.0)
    cmap = plt.get_cmap("turbo")

    undeformed = []
    deformed = []
    colors = []
    for beam in model.beam_elements:
        n1 = model.nodes[beam.start_node_id]
        n2 = model.nodes[beam.end_node_id]
        u1 = result.displacements_by_node.get(beam.start_node_id, (0.0, 0.0, 0.0))
        u2 = result.displacements_by_node.get(beam.end_node_id, (0.0, 0.0, 0.0))
        undeformed.append([(n1.x, n1.y, n1.z), (n2.x, n2.y, n2.z)])
        deformed.append(
            [
                (n1.x + scale * u1[0], n1.y + scale * u1[1], n1.z + scale * u1[2]),
                (n2.x + scale * u2[0], n2.y + scale * u2[1], n2.z + scale * u2[2]),
            ]
        )
        mean_mag = 0.5 * (
            mags.get(beam.start_node_id, 0.0) + mags.get(beam.end_node_id, 0.0)
        )
        colors.append(cmap(norm(mean_mag)))

    fig = plt.figure(figsize=(11, 6))
    ax = fig.add_subplot(111, projection="3d")
    ax.add_collection3d(Line3DCollection(undeformed, colors="0.75", linewidths=1.2))
    ax.add_collection3d(Line3DCollection(deformed, colors=colors, linewidths=2.0))
    all_pts = np.array([p for seg in undeformed for p in seg], dtype=float)
    mins = all_pts.min(axis=0)
    maxs = all_pts.max(axis=0)
    spans = np.maximum(maxs - mins, 1e-9)
    mspan = spans.max()
    center = 0.5 * (mins + maxs)
    ax.set_xlim(center[0] - mspan / 2.0, center[0] + mspan / 2.0)
    ax.set_ylim(center[1] - mspan / 2.0, center[1] + mspan / 2.0)
    ax.set_zlim(center[2] - mspan / 2.0, center[2] + mspan / 2.0)
    ax.set_xlabel("X")
    ax.set_ylabel("Y")
    ax.set_zlabel("Z")
    ax.set_title(title)
    ax.view_init(elev=20, azim=-38)
    sm = cm.ScalarMappable(norm=norm, cmap=cmap)
    sm.set_array([])
    fig.colorbar(sm, ax=ax, fraction=0.03, pad=0.04, label="|u|")
    return fig


def _add_text_block(fig, lines: list[str]) -> None:
    fig.text(
        0.02,
        0.02,
        "\n".join(lines),
        ha="left",
        va="bottom",
        fontsize=9,
        family="monospace",
        bbox={
            "boxstyle": "round,pad=0.4",
            "facecolor": "white",
            "alpha": 0.8,
            "edgecolor": "0.8",
        },
    )


def generate_report() -> Path:
    import matplotlib.pyplot as plt
    from matplotlib.backends.backend_pdf import PdfPages

    out_dir = Path(__file__).resolve().parent / "out"
    out_dir.mkdir(parents=True, exist_ok=True)
    pdf_path = out_dir / "structural_load_report.pdf"

    dims = HBeamDims()
    points, triangles = _hbeam_mesh(dims)

    with PdfPages(pdf_path) as pdf:
        prev_tip_abs = -1.0
        for load in [1000.0, 2000.0, 3000.0, 4000.0, 5000.0]:
            model, x_nodes = _build_hbeam_model(load, dims)
            result = solve_static(model, "tip_load")
            nodal_u = np.array(
                [result.displacements_by_node[f"n{i}"] for i in range(len(x_nodes))],
                dtype=float,
            )
            disp_vec = _interpolate_disp(points, x_nodes, nodal_u)
            disp_mag = np.linalg.norm(disp_vec, axis=1)
            tip_uz = result.displacements_by_node[f"n{len(x_nodes)-1}"][2]
            root_mag = np.linalg.norm(result.displacements_by_node["n0"])
            monotonic_ok = abs(tip_uz) > prev_tip_abs + 1e-12
            prev_tip_abs = abs(tip_uz)

            fig, _ = plot_surface_deformation_contour(
                points,
                triangles,
                disp_mag,
                displacement_vector=disp_vec,
                deformation_scale=120.0,
                title=f"H-beam load step: {int(load)} N tip load",
            )
            _add_text_block(
                fig,
                [
                    "Assumptions checked:",
                    f"- Fixed root should stay near zero: {'OK' if root_mag < 1e-12 else 'CHECK'} (|u_root|={root_mag:.3e})",
                    f"- Max deflection at free end: {'OK' if abs(tip_uz) >= disp_mag.max() - 1e-12 else 'CHECK'}",
                    f"- Deflection increases with load: {'OK' if monotonic_ok else 'CHECK'}",
                    "",
                    f"Observed tip uz = {tip_uz:.6e} m",
                    "Boundary/loads: fixed at x=0, downward tip force only, no self-weight.",
                ],
            )
            pdf.savefig(fig)
            plt.close(fig)

        house_model = _new_house_model()
        house_model.load_cases.clear()
        _apply_self_weight(house_model, "self_weight")
        _add_wind_one_side(
            house_model, "self_weight_plus_wind", base_case="self_weight", fx_each=180.0
        )

        for case_name, title in [
            ("self_weight", "House frame: self-weight only"),
            ("self_weight_plus_wind", "House frame: self-weight + one-side wind"),
        ]:
            result = solve_static(house_model, case_name)
            fig = _plot_frame_3d(house_model, result, scale=220.0, title=title)

            mags = {
                nid: math.sqrt(u[0] ** 2 + u[1] ** 2 + u[2] ** 2)
                for nid, u in result.displacements_by_node.items()
            }
            z0 = [nid for nid, n in house_model.nodes.items() if abs(n.z) < 1e-9]
            base_max = max((mags.get(nid, 0.0) for nid in z0), default=0.0)
            all_max = max(mags.values()) if mags else 0.0
            ux_max = max(
                (abs(u[0]) for u in result.displacements_by_node.values()), default=0.0
            )
            uz_max = max(
                (abs(u[2]) for u in result.displacements_by_node.values()), default=0.0
            )
            y_max = max(n.y for n in house_model.nodes.values())
            y_min = min(n.y for n in house_model.nodes.values())
            pos_side = [
                nid
                for nid, n in house_model.nodes.items()
                if abs(n.y - y_max) < 1e-9 and n.z > 0.0
            ]
            neg_side = [
                nid
                for nid, n in house_model.nodes.items()
                if abs(n.y - y_min) < 1e-9 and n.z > 0.0
            ]
            mean_pos_ux = (
                np.mean(
                    [
                        result.displacements_by_node.get(nid, (0.0, 0.0, 0.0))[0]
                        for nid in pos_side
                    ]
                )
                if pos_side
                else 0.0
            )
            mean_neg_ux = (
                np.mean(
                    [
                        result.displacements_by_node.get(nid, (0.0, 0.0, 0.0))[0]
                        for nid in neg_side
                    ]
                )
                if neg_side
                else 0.0
            )

            if case_name == "self_weight":
                checks = [
                    f"- Base nodes near zero: {'OK' if base_max < 1e-12 else 'CHECK'} (max |u_base|={base_max:.3e})",
                    f"- Vertical response dominates: {'OK' if uz_max >= ux_max else 'CHECK'} (|uz|max={uz_max:.3e}, |ux|max={ux_max:.3e})",
                    f"- Non-zero sag present: {'OK' if uz_max > 0.0 else 'CHECK'}",
                ]
                load_desc = (
                    "Loads: distributed nodal self-weight from beam density*area*g."
                )
            else:
                checks = [
                    f"- Base nodes near zero: {'OK' if base_max < 1e-12 else 'CHECK'} (max |u_base|={base_max:.3e})",
                    f"- Lateral response increases: {'OK' if ux_max > 0.0 else 'CHECK'} (|ux|max={ux_max:.3e})",
                    f"- Wind side drifts more: {'OK' if abs(mean_pos_ux) >= abs(mean_neg_ux) else 'CHECK'}",
                ]
                load_desc = "Loads: self-weight + constant +Fx on one side wall nodes."

            _add_text_block(
                fig,
                [
                    "Assumptions checked:",
                    *checks,
                    "",
                    f"Global max |u| = {all_max:.6e} m",
                    load_desc,
                ],
            )
            pdf.savefig(fig)
            plt.close(fig)

    return pdf_path


if __name__ == "__main__":
    path = generate_report()
    print(f"Report generated: {path}")
