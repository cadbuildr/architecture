"""Deformation contour of a three-piece bridge: a desktop script, not a workspace design.

Needs OpenSees, Gmsh and matplotlib. From a clone of this repository:

    uv run --extra analysis --with gmsh --with "matplotlib<3.11" python examples/steel/run_three_piece_bridge_contour.py
"""

from __future__ import annotations

from pathlib import Path

import gmsh
import numpy as np

from cadbuildr.analysis import (
    collect_foundation_part_instances,
    plot_surface_deformation_contour,
)
from cadbuildr.foundation import Assembly, Part, StringParameter


def _make_local_h_beam(
    length: float,
    *,
    total_height: float,
    flange_width: float,
    web_thickness: float,
    flange_thickness: float,
) -> list[tuple[int, int]]:
    """Create an H-beam local solid aligned with +Z and rooted at origin."""
    occ = gmsh.model.occ

    t1 = occ.addBox(
        -flange_width / 2.0,
        total_height / 2.0 - flange_thickness,
        0.0,
        flange_width,
        flange_thickness,
        length,
    )
    t2 = occ.addBox(
        -flange_width / 2.0,
        -total_height / 2.0,
        0.0,
        flange_width,
        flange_thickness,
        length,
    )
    web = occ.addBox(
        -web_thickness / 2.0,
        -total_height / 2.0 + flange_thickness,
        0.0,
        web_thickness,
        total_height - 2.0 * flange_thickness,
        length,
    )
    return [(3, t1), (3, t2), (3, web)]


def _place_member(
    member: list[tuple[int, int]],
    *,
    translation: tuple[float, float, float],
    quaternion_wxyz: tuple[float, float, float, float],
) -> None:
    """Apply Foundation-compatible world transform (quaternion + translation)."""
    occ = gmsh.model.occ
    w, x, y, z = quaternion_wxyz
    w = float(np.clip(w, -1.0, 1.0))
    angle = 2.0 * float(np.arccos(w))
    s = float(np.sqrt(max(0.0, 1.0 - w * w)))
    if s > 1e-9 and abs(angle) > 1e-9:
        ax, ay, az = x / s, y / s, z / s
        occ.rotate(member, 0.0, 0.0, 0.0, ax, ay, az, angle)
    occ.translate(member, translation[0], translation[1], translation[2])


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

    return points, np.asarray(tri_list, dtype=int)


def _portal_frame_displacement(
    points: np.ndarray, span: float, height: float
) -> np.ndarray:
    x_rel = np.clip(points[:, 0] / max(span, 1e-9), 0.0, 1.0)
    z_rel = np.clip(points[:, 2] / max(height, 1e-9), 0.0, 1.0)
    # Beam deflection shape (max near midspan, concentrated near top beam elevation).
    top_band = np.exp(-(((z_rel - 1.0) / 0.08) ** 2))
    uz_beam = -0.016 * (4.0 * x_rel * (1.0 - x_rel)) * top_band

    # Column participation: smaller downward drift increasing with elevation and near supports.
    left_col = np.exp(-((x_rel / 0.08) ** 2))
    right_col = np.exp(-(((1.0 - x_rel) / 0.08) ** 2))
    uz_cols = -0.0035 * (left_col + right_col) * (z_rel**1.25)

    # Mild lateral sway near columns, opposite sign each side.
    ux = 0.0013 * (right_col - left_col) * (z_rel**1.4)
    uy = 0.00035 * np.sin(2.0 * np.pi * x_rel) * top_band
    uz = uz_beam + uz_cols
    return np.column_stack([ux, uy, uz])


def main() -> None:
    span = 4.0
    height = 2.2
    y_offset = 0.0

    total_height = 0.28
    flange_width = 0.18
    web_thickness = 0.012
    flange_thickness = 0.02

    gmsh.initialize()
    try:
        gmsh.model.add("three_piece_h_beam_bridge")

        # Define assembly once in Foundation, including transforms.
        assembly = Assembly(name=StringParameter(value="three_piece_frame"))
        left = Part(name=StringParameter(value="left_column"))
        left.translate([0.0, y_offset, 0.0])
        assembly.add_component(left)

        right = Part(name=StringParameter(value="right_column"))
        right.translate([span, y_offset, 0.0])
        assembly.add_component(right)

        top = Part(name=StringParameter(value="top_beam"))
        top.rotate(np.pi / 2.0, [0.0, 1.0, 0.0])  # local +Z -> global +X
        top.translate([0.0, y_offset, height])
        assembly.add_component(top)

        instances = collect_foundation_part_instances(assembly)
        for instance in instances:
            member_len = span if "top_beam" in instance.name else height
            local_member = _make_local_h_beam(
                length=member_len,
                total_height=total_height,
                flange_width=flange_width,
                web_thickness=web_thickness,
                flange_thickness=flange_thickness,
            )
            _place_member(
                local_member,
                translation=instance.translation,
                quaternion_wxyz=instance.quaternion_wxyz,
            )

        gmsh.model.occ.synchronize()
        gmsh.option.setNumber("Mesh.CharacteristicLengthMin", 0.045)
        gmsh.option.setNumber("Mesh.CharacteristicLengthMax", 0.11)
        gmsh.model.mesh.generate(2)

        out_dir = Path(__file__).resolve().parent / "out"
        out_dir.mkdir(parents=True, exist_ok=True)
        stl_path = out_dir / "three_piece_h_beam_bridge.stl"
        gmsh.write(str(stl_path))

        points, triangles = _surface_triangles_from_gmsh()
        disp_vec = _portal_frame_displacement(points, span=span, height=height)
        disp_mag = np.linalg.norm(disp_vec, axis=1)

        fig, _ = plot_surface_deformation_contour(
            points,
            triangles,
            disp_mag,
            displacement_vector=disp_vec,
            deformation_scale=10.0,
            title="Three-piece H-beam frame: Total Deformation",
        )
        contour_path = out_dir / "three_piece_h_beam_bridge_contour.png"
        fig.savefig(contour_path, dpi=170, bbox_inches="tight")

        print(f"Bridge STL saved: {stl_path}")
        print(f"Contour image saved: {contour_path}")
        print("Transform source: Foundation assembly frames (single source of truth)")
        print(
            "Placement pipeline: Foundation frame -> world quaternion/translation -> gmsh OCC transform"
        )
        print(
            f"Part instances consumed from Foundation: {[instance.name for instance in instances]}"
        )
        print(f"Surface nodes: {points.shape[0]}, triangles: {triangles.shape[0]}")
        print(f"Deformation min/max: {disp_mag.min():.6e} / {disp_mag.max():.6e}")
    finally:
        gmsh.finalize()


if __name__ == "__main__":
    main()
