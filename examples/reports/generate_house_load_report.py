"""PDF report of a timber house frame under self weight and side wind: a desktop script, not a workspace design.

Needs OpenSees and matplotlib. From a clone of this repository:

    uv run --extra analysis --with "matplotlib<3.11" python examples/reports/generate_house_load_report.py

The PDF is written to `out/` next to this file.
"""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np

from cadbuildr.analysis import (
    AnalysisModel,
    BeamElement,
    LoadCase,
    NodalLoad,
    Node,
    SupportCondition,
    solve_static,
)
from cadbuildr.analysis.core import MaterialModel, SectionModel


def _build_stable_house_frame() -> AnalysisModel:
    model = AnalysisModel()
    L = 7.2
    W = 5.4
    H = 2.7
    R = 1.8
    nx = 7

    model.add_material(
        MaterialModel(
            name="wood", young_modulus=11e9, density=500.0, poisson_ratio=0.28
        )
    )
    model.add_section(
        SectionModel(name="stud", area=0.00338, iy=1.5e-6, iz=3.0e-6, j=8e-7)
    )
    model.add_section(
        SectionModel(name="plate", area=0.0043, iy=2.1e-6, iz=4.0e-6, j=1.1e-6)
    )

    # Perimeter base and top nodes.
    xs = np.linspace(0.0, L, nx)
    for i, x in enumerate(xs):
        for y_name, y in [("s", 0.0), ("n", W)]:
            model.add_node(Node(id=f"b_{y_name}_{i}", x=float(x), y=y, z=0.0))
            model.add_node(Node(id=f"t_{y_name}_{i}", x=float(x), y=y, z=H))
            model.add_node(Node(id=f"r_{y_name}_{i}", x=float(x), y=W / 2.0, z=H + R))
    for j, y in enumerate(np.linspace(0.0, W, 5)):
        for x_name, x in [("w", 0.0), ("e", L)]:
            model.add_node(Node(id=f"b_{x_name}_{j}", x=x, y=float(y), z=0.0))
            model.add_node(Node(id=f"t_{x_name}_{j}", x=x, y=float(y), z=H))

    # Columns and studs (south/north walls).
    eidx = 0
    for i in range(nx):
        for y_name in ["s", "n"]:
            model.beam_elements.append(
                BeamElement(
                    id=f"e{eidx}",
                    start_node_id=f"b_{y_name}_{i}",
                    end_node_id=f"t_{y_name}_{i}",
                    material="wood",
                    section="stud",
                )
            )
            eidx += 1

    # Top and sill plates along long walls.
    for i in range(nx - 1):
        for y_name in ["s", "n"]:
            model.beam_elements.append(
                BeamElement(
                    id=f"e{eidx}",
                    start_node_id=f"b_{y_name}_{i}",
                    end_node_id=f"b_{y_name}_{i+1}",
                    material="wood",
                    section="plate",
                )
            )
            eidx += 1
            model.beam_elements.append(
                BeamElement(
                    id=f"e{eidx}",
                    start_node_id=f"t_{y_name}_{i}",
                    end_node_id=f"t_{y_name}_{i+1}",
                    material="wood",
                    section="plate",
                )
            )
            eidx += 1

    # Roof rafters and ridge ties.
    for i in range(nx):
        model.beam_elements.append(
            BeamElement(
                id=f"e{eidx}",
                start_node_id=f"t_s_{i}",
                end_node_id=f"r_s_{i}",
                material="wood",
                section="plate",
            )
        )
        eidx += 1
        model.beam_elements.append(
            BeamElement(
                id=f"e{eidx}",
                start_node_id=f"t_n_{i}",
                end_node_id=f"r_n_{i}",
                material="wood",
                section="plate",
            )
        )
        eidx += 1
        if i < nx - 1:
            model.beam_elements.append(
                BeamElement(
                    id=f"e{eidx}",
                    start_node_id=f"r_s_{i}",
                    end_node_id=f"r_s_{i+1}",
                    material="wood",
                    section="plate",
                )
            )
            eidx += 1
            model.beam_elements.append(
                BeamElement(
                    id=f"e{eidx}",
                    start_node_id=f"r_n_{i}",
                    end_node_id=f"r_n_{i+1}",
                    material="wood",
                    section="plate",
                )
            )
            eidx += 1

    # Add a few diagonal braces to avoid sway mechanisms.
    model.beam_elements.append(
        BeamElement(
            id=f"e{eidx}",
            start_node_id="b_s_0",
            end_node_id="t_s_2",
            material="wood",
            section="stud",
        )
    )
    eidx += 1
    model.beam_elements.append(
        BeamElement(
            id=f"e{eidx}",
            start_node_id="b_n_0",
            end_node_id="t_n_2",
            material="wood",
            section="stud",
        )
    )
    eidx += 1
    model.beam_elements.append(
        BeamElement(
            id=f"e{eidx}",
            start_node_id=f"b_s_{nx-1}",
            end_node_id=f"t_s_{nx-3}",
            material="wood",
            section="stud",
        )
    )
    eidx += 1
    model.beam_elements.append(
        BeamElement(
            id=f"e{eidx}",
            start_node_id=f"b_n_{nx-1}",
            end_node_id=f"t_n_{nx-3}",
            material="wood",
            section="stud",
        )
    )
    eidx += 1

    # Supports at all base nodes.
    for node in model.nodes.values():
        if abs(node.z) < 1e-9:
            model.supports.append(SupportCondition(node_id=node.id))
    return model


def _apply_self_weight(model: AnalysisModel, case_name: str) -> None:
    g = 9.81
    acc: dict[str, float] = {nid: 0.0 for nid in model.nodes}
    for beam in model.beam_elements:
        n1 = model.nodes[beam.start_node_id]
        n2 = model.nodes[beam.end_node_id]
        mat = model.materials[beam.material]
        sec = model.sections[beam.section]
        L = math.sqrt((n2.x - n1.x) ** 2 + (n2.y - n1.y) ** 2 + (n2.z - n1.z) ** 2)
        w = mat.density * sec.area * g * L
        acc[beam.start_node_id] -= 0.5 * w
        acc[beam.end_node_id] -= 0.5 * w
    model.add_load_case(
        LoadCase(
            name=case_name,
            nodal_loads=[
                NodalLoad(node_id=nid, fz=fz)
                for nid, fz in acc.items()
                if abs(fz) > 0.0
            ],
        )
    )


def _add_side_wind(
    model: AnalysisModel, case_name: str, base_case: str, fx_each: float
) -> None:
    y_max = max(n.y for n in model.nodes.values())
    combined: dict[str, tuple[float, float, float]] = {}
    for load in model.load_cases[base_case].nodal_loads:
        combined[load.node_id] = (load.fx, load.fy, load.fz)
    framed = {n for b in model.beam_elements for n in (b.start_node_id, b.end_node_id)}
    for node in model.nodes.values():
        if node.id in framed and abs(node.y - y_max) < 1e-9 and node.z > 0.0:
            fx, fy, fz = combined.get(node.id, (0.0, 0.0, 0.0))
            combined[node.id] = (fx + fx_each, fy, fz)
    model.add_load_case(
        LoadCase(
            name=case_name,
            nodal_loads=[
                NodalLoad(node_id=nid, fx=v[0], fy=v[1], fz=v[2])
                for nid, v in combined.items()
            ],
        )
    )


def _plot_frame(model, result, *, scale: float, title: str):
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
    pts = np.array([p for seg in undeformed for p in seg], dtype=float)
    mins = pts.min(axis=0)
    maxs = pts.max(axis=0)
    span = np.maximum(maxs - mins, 1e-9).max()
    ctr = 0.5 * (mins + maxs)
    ax.set_xlim(ctr[0] - span / 2.0, ctr[0] + span / 2.0)
    ax.set_ylim(ctr[1] - span / 2.0, ctr[1] + span / 2.0)
    ax.set_zlim(ctr[2] - span / 2.0, ctr[2] + span / 2.0)
    ax.set_xlabel("X")
    ax.set_ylabel("Y")
    ax.set_zlabel("Z")
    ax.set_title(title)
    ax.view_init(elev=20, azim=-38)
    sm = cm.ScalarMappable(norm=norm, cmap=cmap)
    sm.set_array([])
    fig.colorbar(sm, ax=ax, fraction=0.03, pad=0.04, label="|u|")
    return fig


def _add_text(fig, lines: list[str]) -> None:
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
            "alpha": 0.85,
            "edgecolor": "0.8",
        },
    )


def generate_report() -> Path:
    import matplotlib.pyplot as plt
    from matplotlib.backends.backend_pdf import PdfPages

    out_dir = Path(__file__).resolve().parent / "out"
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / "house_load_report.pdf"

    model = _build_stable_house_frame()
    _apply_self_weight(model, "self_weight")
    _add_side_wind(model, "self_weight_plus_wind", "self_weight", fx_each=180.0)

    with PdfPages(out) as pdf:
        for case, title in [
            ("self_weight", "House deformation: self-weight only"),
            ("self_weight_plus_wind", "House deformation: self-weight + one-side wind"),
        ]:
            res = solve_static(model, case)
            fig = _plot_frame(model, res, scale=220.0, title=title)
            mags = {
                nid: math.sqrt(u[0] ** 2 + u[1] ** 2 + u[2] ** 2)
                for nid, u in res.displacements_by_node.items()
            }
            z0 = [nid for nid, n in model.nodes.items() if abs(n.z) < 1e-9]
            base_max = max((mags.get(nid, 0.0) for nid in z0), default=0.0)
            ux_max = max(
                (abs(v[0]) for v in res.displacements_by_node.values()), default=0.0
            )
            uz_max = max(
                (abs(v[2]) for v in res.displacements_by_node.values()), default=0.0
            )
            _add_text(
                fig,
                [
                    f"Case: {case}",
                    f"- Base near fixed: {'OK' if base_max < 1e-8 else 'CHECK'} (max base |u|={base_max:.3e})",
                    f"- Max |ux|={ux_max:.3e}, Max |uz|={uz_max:.3e}",
                    f"- Global max |u|={max(mags.values()) if mags else 0.0:.3e}",
                ],
            )
            pdf.savefig(fig)
            plt.close(fig)
    return out


if __name__ == "__main__":
    path = generate_report()
    print(f"Report generated: {path}")
