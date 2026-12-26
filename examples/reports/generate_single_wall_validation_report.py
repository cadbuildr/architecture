"""PDF report of one stud wall under growing loads: a desktop script, not a workspace design.

Needs OpenSees, Gmsh and matplotlib. From a clone of this repository:

    uv run --extra analysis --with gmsh --with "matplotlib<3.11" python examples/reports/generate_single_wall_validation_report.py

The PDF is written to `out/` next to this file.
"""

from __future__ import annotations

import base64
import math
import time
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.backends.backend_pdf import PdfPages

from cadbuildr.analysis import (
    BoxRecipe,
    FoundationGmshRegistry,
    LoadCase,
    NodalLoad,
    build_gmsh_geometry_from_foundation,
    extract_surface_mesh,
    plot_surface_deformation_contour,
    solve_static,
)
from cadbuildr.foundation import (
    Assembly,
    Extrusion,
    Part,
    Sketch,
    StringParameter,
    get_screenshot,
    show,
    wait_for_feedback,
)
from cadbuildr.architecture.timber import SimpleStudWall
from cadbuildr.architecture.timber.components.members import WoodBeam
from cadbuildr.architecture.timber.standards import get_lumber_dimension


def _vec_sub(
    a: tuple[float, float, float], b: tuple[float, float, float]
) -> tuple[float, float, float]:
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _vec_norm(v: tuple[float, float, float]) -> float:
    return math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])


def _vec_dot(a: tuple[float, float, float], b: tuple[float, float, float]) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _vec_cross(
    a: tuple[float, float, float], b: tuple[float, float, float]
) -> tuple[float, float, float]:
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def _wall_foundation_assembly(wall: SimpleStudWall) -> Assembly:
    assy = Assembly(name=StringParameter(value=f"{wall.id}_viewer_wall"))
    z_axis = (0.0, 0.0, 1.0)

    for comp in wall.components():
        if not isinstance(comp, WoodBeam):
            continue

        start = (comp.start_node.x, comp.start_node.y, comp.start_node.z)
        end = (comp.end_node.x, comp.end_node.y, comp.end_node.z)
        direction = _vec_sub(end, start)
        length = _vec_norm(direction)
        if length <= 1e-9:
            continue

        part = Part(name=StringParameter(value=comp.id))
        part.paint("plywood", transparency=0.0)
        dim = get_lumber_dimension(comp.section)
        width = dim.thickness_m
        depth = dim.depth_m
        sketch = Sketch(part.xy())
        p = sketch.pencil
        p.move_to(-width / 2.0, -depth / 2.0)
        p.line_to(width / 2.0, -depth / 2.0)
        p.line_to(width / 2.0, depth / 2.0)
        p.line_to(-width / 2.0, depth / 2.0)
        part.add_operation(Extrusion(p.close(), start=-length / 2.0, end=length / 2.0))

        unit_dir = (direction[0] / length, direction[1] / length, direction[2] / length)
        axis = _vec_cross(z_axis, unit_dir)
        axis_n = _vec_norm(axis)
        dot = max(-1.0, min(1.0, _vec_dot(z_axis, unit_dir)))
        if axis_n > 1e-9:
            part.rotate(
                math.acos(dot), [axis[0] / axis_n, axis[1] / axis_n, axis[2] / axis_n]
            )
        elif dot < 0.0:
            part.rotate(math.pi, [1.0, 0.0, 0.0])

        center = (
            (start[0] + end[0]) * 0.5,
            (start[1] + end[1]) * 0.5,
            (start[2] + end[2]) * 0.5,
        )
        part.translate([center[0], center[1], center[2]])
        assy.add_component(part)
    return assy


def _save_viewer_screenshot(assy: Assembly, out_png: Path) -> tuple[bool, str]:
    request_id = show(assy)
    if not request_id:
        return False, "viewer submit failed (broker unavailable or build rejected)"
    wait_for_feedback(request_id, timeout=30.0, interval=0.5)
    data_url = None
    for _ in range(10):
        data_url = get_screenshot(request_id)
        if data_url:
            break
        time.sleep(1.0)
    if not data_url:
        try:
            import requests

            resp = requests.post(
                "http://localhost:5050/screenshot/request", json={}, timeout=15.0
            )
            if resp.status_code == 200:
                data_url = resp.json().get("data_url")
        except Exception:
            data_url = None
    if not data_url:
        return False, "viewer screenshot unavailable"
    if data_url.startswith("data:image"):
        _, b64 = data_url.split(",", 1)
    else:
        b64 = data_url
    out_png.write_bytes(base64.b64decode(b64))
    return True, f"request_id={request_id}"


def _wall_registry(wall: SimpleStudWall) -> FoundationGmshRegistry:
    recipes: dict[str, BoxRecipe] = {}
    for comp in wall.components():
        if not isinstance(comp, WoodBeam):
            continue
        dim = get_lumber_dimension(comp.section)
        length = _vec_norm(
            (
                comp.end_node.x - comp.start_node.x,
                comp.end_node.y - comp.start_node.y,
                comp.end_node.z - comp.start_node.z,
            )
        )
        recipes[comp.id] = BoxRecipe(
            size_x=dim.thickness_m, size_y=dim.depth_m, size_z=length
        )
    return FoundationGmshRegistry(recipes_by_part_name=recipes)


def _mesh_wall_surface(
    assy: Assembly, registry: FoundationGmshRegistry
) -> tuple[np.ndarray, np.ndarray]:
    import gmsh

    gmsh.initialize()
    try:
        gmsh.model.add("single_wall_contour_3d")
        build_gmsh_geometry_from_foundation(assy, registry)
        gmsh.model.occ.synchronize()
        gmsh.option.setNumber("Mesh.CharacteristicLengthMin", 0.04)
        gmsh.option.setNumber("Mesh.CharacteristicLengthMax", 0.10)
        gmsh.model.mesh.generate(2)
        points, triangles = extract_surface_mesh()
        return points, triangles
    finally:
        gmsh.finalize()


def _interpolate_wall_displacement(
    points: np.ndarray, model: object, result: object
) -> np.ndarray:
    node_ids = list(model.nodes.keys())
    node_pos = np.array(
        [
            [model.nodes[nid].x, model.nodes[nid].y, model.nodes[nid].z]
            for nid in node_ids
        ],
        dtype=float,
    )
    node_u = np.array(
        [result.displacements_by_node[nid] for nid in node_ids], dtype=float
    )

    disp = np.zeros((points.shape[0], 3), dtype=float)
    for i, p in enumerate(points):
        d2 = np.sum((node_pos - p) ** 2, axis=1)
        j_min = int(np.argmin(d2))
        if d2[j_min] < 1e-18:
            disp[i] = node_u[j_min]
            continue
        k = min(6, len(node_ids))
        idx = np.argpartition(d2, k - 1)[:k]
        w = 1.0 / np.maximum(d2[idx], 1e-18)
        w /= np.sum(w)
        disp[i] = np.sum(node_u[idx] * w[:, None], axis=0)
    return disp


def generate_report() -> Path:
    out_dir = Path(__file__).resolve().parent / "out"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_pdf = out_dir / "single_wall_validation_report.pdf"
    viewer_png = out_dir / "single_wall_viewer_screenshot.png"

    wall = SimpleStudWall(id="single_wall", width=3.0, height=2.5, stud_count=5)
    assy = _wall_foundation_assembly(wall)
    screenshot_ok, screenshot_info = _save_viewer_screenshot(assy, viewer_png)
    registry = _wall_registry(wall)
    points, triangles = _mesh_wall_surface(assy, registry)

    model = wall.to_analysis_model(level="standard")
    model.load_cases.clear()
    model.load_combinations.clear()

    top_corner_node = f"{wall.id}_top_r"
    top_middle_node = f"{wall.id}_stud_{wall.stud_count // 2}_t"

    cases = [
        ("corner_push", top_corner_node, [0.5, 1.0, 2.5, 5.0, 10.0]),
        ("middle_push", top_middle_node, [0.5, 1.0, 2.0, 4.0, 8.0]),
    ]

    results: dict[str, dict[float, object]] = {}
    for scenario_name, node_id, load_levels in cases:
        scenario_results: dict[float, object] = {}
        for fx in load_levels:
            case_name = f"{scenario_name}_{str(fx).replace('.', 'p')}N"
            model.add_load_case(
                LoadCase(
                    name=case_name, nodal_loads=[NodalLoad(node_id=node_id, fx=fx)]
                )
            )
            scenario_results[fx] = solve_static(model, case_name)
        results[scenario_name] = scenario_results

    with PdfPages(out_pdf) as pdf:
        fig0 = plt.figure(figsize=(11, 6))
        ax0 = fig0.add_subplot(111)
        if screenshot_ok and viewer_png.exists():
            img = plt.imread(viewer_png)
            ax0.imshow(img)
            ax0.set_title(
                "Viewer screenshot (foundation geometry sent to CADbuildr viewer)"
            )
            ax0.axis("off")
            fig0.text(
                0.02,
                0.02,
                f"Viewer capture OK: {screenshot_info}",
                fontsize=9,
                family="monospace",
            )
        else:
            ax0.axis("off")
            ax0.set_title("Viewer screenshot unavailable")
            fig0.text(
                0.02,
                0.5,
                f"Could not capture viewer screenshot: {screenshot_info}",
                fontsize=11,
                family="monospace",
            )
        pdf.savefig(fig0)
        plt.close(fig0)

        for scenario_name, node_id, load_levels in cases:
            loaded_ux_values: list[float] = []
            prev_tip = -1.0
            for fx in load_levels:
                result = results[scenario_name][fx]
                disp_vec = _interpolate_wall_displacement(points, model, result)
                disp_mag = np.linalg.norm(disp_vec, axis=1)
                max_u = float(np.max(disp_mag)) if disp_mag.size else 0.0
                target_visual_shift = 0.05 * wall.width
                deformation_scale = (
                    18.0
                    if max_u <= 1e-12
                    else max(4.0, min(40.0, target_visual_shift / max_u))
                )

                fig, ax = plot_surface_deformation_contour(
                    points,
                    triangles,
                    disp_mag,
                    displacement_vector=disp_vec,
                    deformation_scale=deformation_scale,
                    title=f"Single wall 3D contour: {scenario_name} ({fx:.1f} N at {node_id})",
                )
                # Keep axis ranges stable for this thin wall so plots are easier to interpret.
                ax.set_xlim(-0.15, wall.width + 0.15)
                ax.set_ylim(-0.55, 0.55)
                ax.set_zlim(-0.1, wall.height + 0.25)
                ax.view_init(elev=18, azim=-60)

                tip_u = result.displacements_by_node[node_id]
                loaded_ux_values.append(float(tip_u[0]))
                monotonic = abs(tip_u[0]) > prev_tip + 1e-12
                prev_tip = abs(tip_u[0])
                fig.text(
                    0.02,
                    0.02,
                    "\n".join(
                        [
                            f"Scenario: {scenario_name}",
                            f"- Load node: {node_id}",
                            f"- Applied load Fx: {fx:.1f} N",
                            f"- Loaded-node ux/uy/uz: ({tip_u[0]:.3e}, {tip_u[1]:.3e}, {tip_u[2]:.3e}) m",
                            f"- Max |u| on mesh: {max_u:.3e} m",
                            f"- Growth vs previous load: {'OK' if monotonic else 'CHECK'}",
                            f"- Deformation scale: {deformation_scale:.1f}x",
                        ]
                    ),
                    fontsize=9,
                    family="monospace",
                    bbox={
                        "boxstyle": "round,pad=0.35",
                        "facecolor": "white",
                        "alpha": 0.85,
                        "edgecolor": "0.8",
                    },
                )
                pdf.savefig(fig)
                plt.close(fig)

            fig_curve, ax_curve = plt.subplots(figsize=(11, 5.2))
            ax_curve.plot(load_levels, loaded_ux_values, marker="o", linewidth=2.2)
            ax_curve.set_xlabel("Applied Fx at loaded node (N)")
            ax_curve.set_ylabel("Loaded-node ux (m)")
            ax_curve.set_title(f"{scenario_name}: load sweep response")
            ax_curve.grid(True, alpha=0.3)
            fig_curve.text(
                0.02,
                0.02,
                "This should be near-linear for the current linear-elastic wall idealization.",
                fontsize=9,
                family="monospace",
                bbox={
                    "boxstyle": "round,pad=0.35",
                    "facecolor": "white",
                    "alpha": 0.85,
                    "edgecolor": "0.8",
                },
            )
            pdf.savefig(fig_curve)
            plt.close(fig_curve)

    return out_pdf


if __name__ == "__main__":
    report_path = generate_report()
    print(f"Report generated: {report_path}")
