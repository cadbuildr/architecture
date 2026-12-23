"""Deformation contour of an H-beam assembly: a desktop script, not a workspace design.

Needs OpenSees, Gmsh and matplotlib. From a clone of this repository:

    uv run --extra analysis --with gmsh --with "matplotlib<3.11" python examples/steel/run_complex_h_beam_assembly_contour.py
"""

from __future__ import annotations

from pathlib import Path

import gmsh
import numpy as np

from cadbuildr.analysis import (
    FoundationGmshRegistry,
    HBeamRecipe,
    HBeamSection,
    build_gmsh_geometry_from_foundation,
    extract_surface_mesh,
    plot_surface_deformation_contour,
    write_stl,
)
from cadbuildr.foundation import Assembly, Part, StringParameter


def _build_complex_foundation_assembly() -> Assembly:
    """Two-span portal-like assembly with columns, girders, and diagonal braces."""
    span = 4.0
    span2 = 8.0
    height = 2.4
    y = 0.0

    assy = Assembly(name=StringParameter(value="complex_h_beam_assembly"))

    # Three columns
    for name, x in [("col_l", 0.0), ("col_m", span), ("col_r", span2)]:
        p = Part(name=StringParameter(value=name))
        p.translate([x, y, 0.0])
        assy.add_component(p)

    # Two top beams
    for name, x0 in [("beam_lm", 0.0), ("beam_mr", span)]:
        p = Part(name=StringParameter(value=name))
        p.rotate(np.pi / 2.0, [0.0, 1.0, 0.0])  # local +Z -> +X
        p.translate([x0, y, height])
        assy.add_component(p)

    # Two braces
    # Brace length for each bay diagonal
    brace_len = float(np.sqrt(span * span + height * height))
    theta = float(np.arctan2(height, span))  # angle from +X to diagonal in XZ

    b1 = Part(name=StringParameter(value="brace_lm"))
    b1.rotate(np.pi / 2.0 - theta, [0.0, 1.0, 0.0])  # map local +Z to bay diagonal
    b1.translate([0.0, y, 0.0])
    assy.add_component(b1)

    b2 = Part(name=StringParameter(value="brace_mr"))
    b2.rotate(np.pi / 2.0 - theta, [0.0, 1.0, 0.0])
    b2.translate([span, y, 0.0])
    assy.add_component(b2)

    # Stash dimensions for registry setup
    assy._meta_dims = {  # type: ignore[attr-defined]
        "span": span,
        "height": height,
        "brace_len": brace_len,
    }
    return assy


def _make_registry(assy: Assembly) -> FoundationGmshRegistry:
    dims = assy._meta_dims  # type: ignore[attr-defined]
    span = float(dims["span"])
    height = float(dims["height"])
    brace_len = float(dims["brace_len"])

    section_main = HBeamSection(
        total_height=0.28, flange_width=0.18, web_thickness=0.012, flange_thickness=0.02
    )
    section_brace = HBeamSection(
        total_height=0.18,
        flange_width=0.11,
        web_thickness=0.008,
        flange_thickness=0.014,
    )

    return FoundationGmshRegistry(
        recipes_by_part_name={
            "col_l": HBeamRecipe(length=height, section=section_main),
            "col_m": HBeamRecipe(length=height, section=section_main),
            "col_r": HBeamRecipe(length=height, section=section_main),
            "beam_lm": HBeamRecipe(length=span, section=section_main),
            "beam_mr": HBeamRecipe(length=span, section=section_main),
            "brace_lm": HBeamRecipe(length=brace_len, section=section_brace),
            "brace_mr": HBeamRecipe(length=brace_len, section=section_brace),
        }
    )


def _complex_frame_displacement(
    points: np.ndarray, total_span: float, height: float
) -> np.ndarray:
    x_rel = np.clip(points[:, 0] / max(total_span, 1e-9), 0.0, 1.0)
    z_rel = np.clip(points[:, 2] / max(height, 1e-9), 0.0, 1.0)

    # Two-bay sag pattern with strongest response near top girders.
    top_band = np.exp(-(((z_rel - 1.0) / 0.1) ** 2))
    uz = -0.014 * np.sin(np.pi * x_rel) * (0.4 + 0.6 * top_band)
    ux = 0.0015 * (x_rel - 0.5) * z_rel
    uy = 0.00045 * np.sin(4.0 * np.pi * x_rel) * top_band
    return np.column_stack([ux, uy, uz])


def main() -> None:
    assy = _build_complex_foundation_assembly()
    registry = _make_registry(assy)
    total_span = 8.0
    height = 2.4

    gmsh.initialize()
    try:
        gmsh.model.add("complex_h_beam_assembly")
        instances = build_gmsh_geometry_from_foundation(assy, registry)
        gmsh.model.occ.synchronize()
        gmsh.option.setNumber("Mesh.CharacteristicLengthMin", 0.05)
        gmsh.option.setNumber("Mesh.CharacteristicLengthMax", 0.13)
        gmsh.model.mesh.generate(2)

        out_dir = Path(__file__).resolve().parent / "out"
        out_dir.mkdir(parents=True, exist_ok=True)
        stl_path = out_dir / "complex_h_beam_assembly.stl"
        write_stl(stl_path)

        points, triangles = extract_surface_mesh()
        disp_vec = _complex_frame_displacement(
            points, total_span=total_span, height=height
        )
        disp_mag = np.linalg.norm(disp_vec, axis=1)
        fig, _ = plot_surface_deformation_contour(
            points,
            triangles,
            disp_mag,
            displacement_vector=disp_vec,
            deformation_scale=10.0,
            title="Complex H-beam assembly: Total Deformation",
        )
        contour_path = out_dir / "complex_h_beam_assembly_contour.png"
        fig.savefig(contour_path, dpi=170, bbox_inches="tight")

        print(f"Complex STL saved: {stl_path}")
        print(f"Complex contour saved: {contour_path}")
        print(f"Part instances from Foundation: {[i.name for i in instances]}")
        print(f"Surface nodes: {points.shape[0]}, triangles: {triangles.shape[0]}")
        print(f"Deformation min/max: {disp_mag.min():.6e} / {disp_mag.max():.6e}")
    finally:
        gmsh.finalize()


if __name__ == "__main__":
    main()
