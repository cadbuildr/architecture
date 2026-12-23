"""A riveted lattice girder and a box column, piece by piece with every rivet."""

from cadbuildr.architecture.riveted import box_column, detail_assembly, lattice_girder
from cadbuildr.foundation import Assembly, show

joint = Assembly()
joint.add_component(
    detail_assembly(box_column(1200, plated=("+x", "+y"), laced=("-x", "-y")), "column")
)
joint.add_component(detail_assembly(lattice_girder(1500), "girder"), at=(1100, 0, 0))
show(joint)
