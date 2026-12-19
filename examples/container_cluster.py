"""Two 20 ft boxes side by side, joined by a passage, insulated for the UK
limiting U-values with the roof insulated outside (full internal height),
checked and drawn.

    python examples/container_cluster.py
"""

from cadbuildr.foundation import show
from cadbuildr.architecture import ContainerCluster
from cadbuildr.architecture.containers import ContainerOpening as O
from cadbuildr.architecture.thermal import container_envelope

cluster = ContainerCluster(
    "1CC",
    boxes=2,
    openings={
        (0, 0): [O.door(900), O.window(3800, width=1800), O.passage(3029, wall="north")],
        (1, 0): [O.passage(3029, wall="south"), O.window(3000, wall="north", width=1500)],
    },
    rooms={(0, 0): "Studio", (1, 0): "Office"},
    ceiling=False,
    insulation=100.0,
    envelope=container_envelope(),
    code="UK",
    name="two_box_studio",
)
for f in cluster.check():
    print(f)
print(cluster.permit_set().index())
show(cluster)
