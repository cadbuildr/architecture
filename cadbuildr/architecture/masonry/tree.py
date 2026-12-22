"""Scene tree of a large building: groups, repeated parts, counted stones.

A :class:`Group` holds parts and further groups, each at a place. The same
tree gives the foundation assembly (:meth:`Group.assembly`), the indented bill
of materials (:meth:`Group.bom`) and the pictures (``pictures``).

Parts are named by what they are: ``item(ArchRing, arch="pointed", span=...)``
is one drawing however often it is placed, so the kernel meshes it once.
Foundation places an object once, so every placement builds a fresh part.
"""

from __future__ import annotations

import csv
import hashlib
import math
from collections import OrderedDict
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Iterator, List, Optional, Sequence, Tuple

import numpy as np
from cadbuildr.foundation import Assembly

from ..elements import ArchitectureError
from .ashlar import Stones

LIMESTONE = "#d9cdb2"


@dataclass(frozen=True)
class Item:
    """One drawing. ``make()`` returns a fresh part; ``args`` are the values
    it is drawn from; ``placeholder`` marks a stand-in for detail that is
    not modelled."""

    pn: str
    name: str
    make: Callable[[], Any] = field(compare=False)
    material: str = "limestone"
    color: str = LIMESTONE
    alpha: float = 1.0
    basis: str = ""
    placeholder: bool = False

    def build(self) -> Any:
        p = self.make()
        p.paint(self.color, transparency=self.alpha) if self.alpha < 1 else p.paint(self.color)
        p.name.value = f"{self.pn}_{self.name}".replace(" ", "_").replace("/", "-")
        return p

    @property
    def stones(self) -> Stones:
        """Stones the part stands for (its ``stones`` attribute)."""
        if self.pn not in _STONES:
            _STONES[self.pn] = getattr(self.make(), "stones", None) or Stones()
        return _STONES[self.pn]


_STONES: Dict[str, Stones] = {}


def item(cls: Callable[..., Any], name: Optional[str] = None, *, material: str = "limestone",
         color: str = LIMESTONE, alpha: float = 1.0, basis: str = "",
         placeholder: bool = False, pn: Optional[str] = None, **args: Any) -> Item:  # fmt: skip
    """An :class:`Item` drawn by ``cls(**args)``. Without ``pn`` the part
    number comes from the class, the values and the finish, so equal parts
    share one number."""
    if pn is None:
        # The callable's own name plus its values identify the drawing. The
        # material and colour belong to it: a red pane is not a blue one.
        key = repr((cls.__module__, cls.__qualname__, sorted(args.items()), material, color, alpha))
        if "<lambda>" in key or " at 0x" in key:
            raise ArchitectureError("item: give pn= when drawing from a lambda or an object without a stable repr")
        pn = f"{cls.__name__}-{hashlib.sha1(key.encode()).hexdigest()[:7]}"
    return Item(pn, name or cls.__name__, lambda: cls(**args), material, color, alpha, basis, placeholder)


@dataclass(frozen=True)
class Counted:
    """A bill-of-materials line that is counted, not drawn."""

    pn: str
    name: str
    quantity: float
    unit: str
    material: str
    basis: str
    stones: Stones = Stones()


def pose(at: Sequence[float] = (0, 0, 0), rot: float = 0.0, z: Optional[Sequence[float]] = None,
         x: Optional[Sequence[float]] = None) -> np.ndarray:  # fmt: skip
    """4x4 place: ``rot`` degrees about +Z, or local +Z along ``z`` and
    local +X toward ``x``; then moved to ``at``."""
    m = np.eye(4)
    if z is not None:
        w = np.asarray(z, float) / np.linalg.norm(z)
        u = np.asarray(x if x is not None else ((1, 0, 0) if abs(w[0]) < 0.9 else (0, 1, 0)), float)
        u = u - (u @ w) * w
        u /= np.linalg.norm(u)
        m[:3, 0], m[:3, 1], m[:3, 2] = u, np.cross(w, u), w
    elif rot:
        c, s = math.cos(math.radians(rot)), math.sin(math.radians(rot))
        m[:2, :2] = [[c, -s], [s, c]]
    m[:3, 3] = at
    return m


def _quat(r: np.ndarray) -> List[float]:
    """Unit quaternion (w, x, y, z) of a rotation matrix."""
    t = np.trace(r)
    if t > 0:
        s = math.sqrt(t + 1) * 2
        q = [s / 4, (r[2, 1] - r[1, 2]) / s, (r[0, 2] - r[2, 0]) / s, (r[1, 0] - r[0, 1]) / s]
    else:
        i = int(np.argmax(np.diag(r)))
        j, k = (i + 1) % 3, (i + 2) % 3
        s = math.sqrt(max(r[i, i] - r[j, j] - r[k, k] + 1, 0)) * 2
        v = [0.0, 0.0, 0.0]
        v[i], v[j], v[k] = s / 4, (r[j, i] + r[i, j]) / s, (r[k, i] + r[i, k]) / s
        q = [(r[k, j] - r[j, k]) / s, *v]
    n = math.sqrt(sum(c * c for c in q))
    return [float(c / n) for c in q]


class Group:
    """A named sub-assembly. ``pn`` identifies repeats in the bill of
    materials; it defaults to the name."""

    def __init__(self, name: str, pn: Optional[str] = None):
        self.name, self.pn = name, pn or name
        self.kids: List[Tuple[Any, np.ndarray]] = []
        self.counted: List[Counted] = []

    # -- building -----------------------------------------------------------
    def add(self, thing: Any, at: Sequence[float] = (0, 0, 0), rot: float = 0.0, *,
            z: Optional[Sequence[float]] = None, x: Optional[Sequence[float]] = None,
            m: Optional[np.ndarray] = None) -> Any:  # fmt: skip
        """Place an :class:`Item` or a :class:`Group`; returns it."""
        if not isinstance(thing, (Item, Group)):
            raise ArchitectureError(f"add: an Item or a Group, got {type(thing).__name__}; wrap a part class with item()")
        self.kids.append((thing, m if m is not None else pose(at, rot, z, x)))
        return thing

    def add_mirrored(self, thing: Any, at: Sequence[float] = (0, 0, 0), rot: float = 0.0, *,
                     plane: str = "y", own: str = "y", **kw: Any) -> Any:  # fmt: skip
        """Place ``thing`` as the mirror image, across the group's ``plane``
        = 0, of ``add(thing, at, rot)``. ``own`` names the local plane the
        thing is itself symmetric about; a thing with no such plane needs its
        own mirrored drawing."""
        s, t = np.eye(4), np.eye(4)
        s["xyz".index(plane), "xyz".index(plane)] = -1
        t["xyz".index(own), "xyz".index(own)] = -1
        return self.add(thing, m=s @ pose(at, rot, **kw) @ t)

    def count(self, name: str, quantity: float, unit: str = "pcs", *, material: str = "limestone",
              basis: str = "", stones: Stones = Stones(), pn: Optional[str] = None) -> None:  # fmt: skip
        """Add a line that is counted and not drawn."""
        self.counted.append(Counted(pn or name, name, quantity, unit, material, basis, stones))

    # -- reading ------------------------------------------------------------
    def walk(self, m: Optional[np.ndarray] = None, path: Tuple[str, ...] = ()) -> Iterator[Tuple[Tuple[str, ...], Item, np.ndarray]]:
        m = np.eye(4) if m is None else m
        path = path + (self.name,)
        for k, t in self.kids:
            if isinstance(k, Group):
                yield from k.walk(m @ t, path)
            else:
                yield path, k, m @ t

    def find(self, name: str) -> "Group":
        """First sub-group with this name, depth first."""
        for k, _ in self.kids:
            if isinstance(k, Group):
                if k.name == name:
                    return k
                try:
                    return k.find(name)
                except KeyError:
                    pass
        raise KeyError(name)

    @property
    def stones(self) -> Stones:
        out = Stones()
        for c in self.counted:
            out = out + c.stones
        for k, _ in self.kids:
            out = out + k.stones
        return out

    def size(self) -> Tuple[int, int]:
        """(placed parts, different drawings)."""
        pns = [i.pn for _, i, _ in self.walk()]
        return len(pns), len(set(pns))

    # -- products -------------------------------------------------------------
    def assembly(self) -> Assembly:
        """The foundation assembly, nested like the tree."""
        a = Assembly()
        a.name.value = self.name.replace(" ", "_").replace("/", "-")
        for k, m in self.kids:
            c = k.assembly() if isinstance(k, Group) else k.build()
            a.add_component(c, tf={"translation": [float(v) for v in m[:3, 3]], "quaternion": _quat(m[:3, :3])})
        return a

    def bom(self) -> List[Dict[str, Any]]:
        """Indented rows. Equal children are one row with a quantity;
        ``stones`` is the number a row stands for, all its parents' repeats
        included."""
        rows: List[Dict[str, Any]] = []

        def line(no, parent, level, kind, pn, name, qty, unit, total, material, stones, drawn, basis):
            rows.append(dict(
                item=no, level=level, parent=parent, kind=kind, part_number=pn, description=name,
                quantity=qty, unit=unit, total_quantity=round(total, 3), material=material,
                stones=stones.count, stone_m3=round(stones.volume, 2), drawn=drawn, basis=basis,
            ))  # fmt: skip

        def visit(g: Group, no: str, parent: str, level: int, qty: int, times: int):
            line(no, parent, level, "assembly", g.pn, g.name, qty, "pcs", times, "", g.stones * times, "yes", "")
            seen: "OrderedDict[tuple, list]" = OrderedDict()
            for k, _ in g.kids:
                seen.setdefault((isinstance(k, Group), k.pn), [k, 0])[1] += 1
            n = 0
            for (is_group, _), (k, q) in seen.items():
                n += 1
                sub = f"{no}.{n}" if no != "0" else str(n)
                if is_group:
                    visit(k, sub, no, level + 1, q, q * times)
                else:
                    line(sub, no, level + 1, "part", k.pn, k.name, q, "pcs", q * times, k.material,
                         k.stones * (q * times), "placeholder" if k.placeholder else "yes", k.basis)  # fmt: skip
            for c in g.counted:
                n += 1
                line(f"{no}.{n}" if no != "0" else str(n), no, level + 1, "counted", c.pn, c.name, c.quantity, c.unit,
                     c.quantity * times, c.material, c.stones * times, "counted", c.basis)  # fmt: skip

        visit(self, "0", "", 0, 1, 1)
        return rows

    def write_bom(self, path: str) -> List[Dict[str, Any]]:
        rows = self.bom()
        with open(path, "w", newline="") as f:
            w = csv.DictWriter(f, list(rows[0]), lineterminator="\n")
            w.writeheader()
            w.writerows(rows)
        return rows
