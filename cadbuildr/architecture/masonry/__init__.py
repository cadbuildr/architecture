"""Historic and monumental masonry: arches, coursed stone, piers, rib vaults,
flying buttresses, domes and chhatris, ruled surfaces, tracery and stained
glass, bay-framed timber roofs and simple figures.

Shapes come from sizes; sizes, colours and statue lists of a real building
belong to its project. Build a scene with ``Group`` and ``item``:

>>> from cadbuildr.architecture.masonry import Group, item, Column
>>> nave = Group("Nave")
>>> pier = item(Column, "Pier", radius=650, height=8000)
>>> for i in range(8):
...     _ = nave.add(pier, at=(i * 5500, 0, 0))
>>> nave.size()
(8, 1)

``nave.assembly()`` is the foundation assembly, ``nave.bom()`` the indented
bill of materials with derived stone counts, ``pictures.picture(nave, path)``
an off-screen picture. ``charpente`` (timber roofs) needs
``cadbuildr-analysis`` and is imported on its own.
"""

from . import _kit as draw
from .arches import ARCH_KINDS, ArchProfile, arch, cusped
from .ashlar import (
    Block,
    Bond,
    Stones,
    count_area,
    count_prism,
    count_revolved,
    count_wall,
    wall_blocks,
)
from .buttress import ButtressPier, Flyer
from .domes import (
    Chhajja,
    Dome,
    Finial,
    PolygonSlab,
    Ring,
    chhatri,
    dome_meridian,
    drum,
)
from .piers import Column, CompoundPier, Pinnacle
from .sculpture import Figure, Gargoyle
from .surfaces import (
    DoubleTwistColumn,
    HelicoidRamp,
    Hypar,
    HyperboloidShell,
    ParaboloidTower,
    Rod,
    hyperboloid_rulings,
)
from .tracery import (
    GlassPane,
    RoseRing,
    TraceryPlate,
    cycle,
    rose_window,
    tracery_window,
)
from .tree import LIMESTONE, Counted, Group, Item, item, pose
from .vaults import Boss, RibArc, Severy, rib_vault
from .walls import (
    ArchRing,
    AshlarBlock,
    CuspedPanel,
    NicheWall,
    StoneWall,
    Voussoir,
    ashlar_panel,
)

__all__ = [n for n in dir() if not n.startswith("_")]
