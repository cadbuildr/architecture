"""Masonry: profiles, coursing, the scene tree and the drawn parts."""

import csv
import math

import pytest

from cadbuildr.architecture.elements import ArchitectureError
from cadbuildr.architecture.masonry import (
    ARCH_KINDS,
    ArchRing,
    Bond,
    Column,
    CompoundPier,
    Dome,
    DoubleTwistColumn,
    Figure,
    Flyer,
    Group,
    HyperboloidShell,
    NicheWall,
    RoseRing,
    Stones,
    StoneWall,
    arch,
    ashlar_panel,
    chhatri,
    count_revolved,
    cusped,
    cycle,
    dome_meridian,
    hyperboloid_rulings,
    item,
    rib_vault,
    rose_window,
    tracery_window,
    wall_blocks,
)

RISE = dict(round=None, segmental=700, pointed=2600, four=1900, ogee=2600, parabolic=4000, catenary=4000)


@pytest.mark.parametrize("kind", ARCH_KINDS)
def test_profile_springs_on_the_line_and_meets_its_crown(kind):
    a = arch(kind, 3000, RISE[kind])
    p = a.points()
    assert p[0] == pytest.approx((-1500, 0), abs=1e-6)
    assert p[len(p) // 2] == pytest.approx((0, a.rise), abs=1e-3)
    assert a.y_at(0) == pytest.approx(a.rise, abs=1e-3)
    assert all(x0 < x1 + 1e-9 for (x0, _), (x1, _) in zip(p, p[1:]))


@pytest.mark.parametrize("kind", ["round", "pointed", "four", "segmental", "parabolic", "catenary"])
def test_offset_stays_at_its_distance(kind):
    a, o = arch(kind, 3000, RISE[kind]), None
    o = a.offset(300)
    for q in o.points(8)[3:-3]:
        if abs(q[0]) < 600:  # past a pointed crown there is no foot of the normal
            continue
        near = min(math.dist(q, r) for r in a.points(200))
        assert near == pytest.approx(300, abs=6)


def test_four_centred_and_ogee_arcs_are_tangent():
    for kind, sign in (("four", 1), ("ogee", -1)):
        a, b = arch(kind, 3000, RISE[kind]).arcs
        assert a.at(1) == pytest.approx(b.at(0), abs=1e-6)
        assert math.dist((a.cx, a.cy), (b.cx, b.cy)) == pytest.approx(abs(b.r - sign * a.r), rel=1e-6)


def test_bad_arches_say_why():
    with pytest.raises(ArchitectureError, match="segmental"):
        arch("pointed", 3000, 1000)
    with pytest.raises(ArchitectureError, match="rise"):
        arch("four", 3000)
    with pytest.raises(ArchitectureError, match="kind"):
        arch("horseshoe", 3000)


def test_voussoirs_have_a_keystone_only_where_the_arch_has_one():
    assert arch("round", 3000).voussoir_count(400) % 2 == 1
    assert arch("pointed", 3000).voussoir_count(400) % 2 == 0
    vs = arch("round", 3000).voussoirs(300, 400)
    assert len(vs) == arch("round", 3000).voussoir_count(400)


def test_blocks_fill_the_wall_without_overlap():
    b = Bond(300, 600, 300, 0)
    wall = [(0, 0), (6000, 0), (6000, 3000), (0, 3000)]
    blocks = wall_blocks(wall, b)
    assert sum(q.size[0] * q.size[1] for q in blocks) == pytest.approx(6000 * 3000)
    assert {q.course for q in blocks} == set(range(10))
    # neighbouring courses break joint
    ends = [{q.x1 for q in blocks if q.course == c and q.x1 < 6000} for c in (0, 1)]
    assert not ends[0] & ends[1]
    hole = [(1500, 600), (2700, 600), (2700, 2400), (1500, 2400)]
    cut = wall_blocks(wall, b, [hole])
    assert sum(q.size[0] * q.size[1] for q in cut) == pytest.approx(6000 * 3000 - 1200 * 1800)


def test_drum_count_and_volume():
    b = Bond(300, 600, 300)
    s = count_revolved([(3000, 0), (3000, 3000)], 600, b)
    assert s.count == 10 * round(2 * math.pi * 3000 / 600) * 2
    assert s.volume == pytest.approx(math.pi * (3**2 - 2.4**2) * 3)
    assert (s + s).count == (2 * s).count


def test_flyer_keeps_a_strut_under_its_coping():
    Flyer(reach=6000, head=7000, foot=2500, crown=900, bow=0.1)
    with pytest.raises(ArchitectureError, match="coping"):
        Flyer(reach=6000, head=7000, foot=2500, crown=900, bow=0.2)


def test_onion_swells_and_closes():
    m = dome_meridian("onion", 8000, 17000, 1.1)
    assert m[0] == pytest.approx((8000, 0))
    assert m[-1] == (0.0, 17000)
    assert max(r for r, _ in m) == pytest.approx(8800, rel=1e-3)
    with pytest.raises(ArchitectureError):
        dome_meridian("onion", 8000, 9000, 1.1)


def test_rulings_lie_on_the_hyperboloid():
    for (x0, y0, z0), (x1, y1, z1) in hyperboloid_rulings(600, 1600, 1800, 12):
        for t in (0.1, 0.5, 0.8):
            x, y, z = x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, z0 + (z1 - z0) * t
            c = 1800 / math.sqrt((1600 / 600) ** 2 - 1)
            assert math.hypot(x, y) == pytest.approx(600 * math.sqrt(1 + (z / c) ** 2))


def test_cusped_outline():
    p, b = cusped(arch("four", 3000, 1900), 9, 1000)
    assert len(p) == len(b) == 12
    with pytest.raises(ArchitectureError):
        cusped(arch("four", 3000, 1900), 4)


# -- tree ------------------------------------------------------------------------


def bay():
    g = Group("Bay")
    c = item(Column, "Shaft", radius=100, height=2000, base=150, capital=200)
    for x in (0, 1000, 2000):
        g.add(c, at=(x, 0, 0))
    g.count("Paving slab", 12, stones=Stones(12, 0.5), basis="rule")
    return g


def test_equal_parts_share_a_number_and_colour_splits_them():
    a, b = item(Column, radius=100), item(Column, radius=100)
    assert a.pn == b.pn != item(Column, radius=100, color="#112233").pn
    with pytest.raises(ArchitectureError, match="pn="):
        item(lambda: None)


def test_bom_multiplies_through_repeats(tmp_path):
    g = Group("Nave")
    for i in range(4):
        g.add(bay(), at=(0, 3000 * i, 0))
    rows = g.write_bom(str(tmp_path / "bom.csv"))
    shaft = next(r for r in rows if r["description"] == "Shaft")
    slab = next(r for r in rows if r["description"] == "Paving slab")
    assert (shaft["quantity"], shaft["total_quantity"]) == (3, 12)
    assert (slab["drawn"], slab["stones"]) == ("counted", 48)
    assert rows[0]["stones"] == g.stones.count == shaft["stones"] + 48
    assert len(list(csv.DictReader(open(tmp_path / "bom.csv")))) == len(rows)


def test_mirrored_place():
    g = Group("g")
    c = item(Column, radius=100)
    g.add_mirrored(c, at=(10, 20, 30), rot=30, plane="y", own="x")
    _, _, m = next(g.walk())
    assert list(m[:3, 3]) == [10, -20, 30]
    import numpy as np

    assert np.linalg.det(m[:3, :3]) == pytest.approx(1)


def test_assembly_keeps_every_place():
    g = Group("Nave")
    for i in range(3):
        g.add(bay(), at=(0, 3000 * i, 0))
    a = g.assembly()
    assert len(a.components) == 3
    assert a.to_dag()


@pytest.mark.parametrize("alpha", [1.0, 0.7])
def test_paint_is_solid_unless_told_otherwise(alpha):
    p = item(Column, "Post", radius=100, height=1000, alpha=alpha).build()
    assert p._material.options.transparency == pytest.approx(1 - alpha)


def test_niche_wall_counts_its_facing_and_keeps_the_core_apart():
    flat = NicheWall(6000, 6000, 3000, niches=())
    deep = NicheWall(6000, 6000, 3000, niches=((0, 0, 2400, 2500, "four", 1200, 1500),))
    assert deep.stones.count > flat.stones.count
    assert deep.core < flat.core


def test_chhatri_too_low_says_what_it_needs():
    with pytest.raises(ArchitectureError, match="at least"):
        chhatri("c", 6000, 0, total=6000)


# -- kernel ------------------------------------------------------------------------

def _iwan():
    g = Group("w")
    g.add(item(NicheWall, "Iwan", width=8000, height=9000, thickness=3000, niches=((0, 0, 4000, 4500, "four", 1900, 2000),), holes=((0, 0, 1500, 2000, "four", 750),)))
    return g


SCENES = {
    "vault4": lambda: rib_vault("v", 5500, 12000, 6500, wall_rise=6000),
    "vault6": lambda: rib_vault("v", 11000, 12000, 7500, wall_rise=6500, parts=6),
    "rose": lambda: rose_window("r", 9000, [RoseRing(12, 700, 2300), RoseRing(24, 2300, 4100)], cycle("#aa2233", "#224488"), eye=1100),
    "window": lambda: tracery_window("w", 3200, 5000, cycle("#aa2233", "#224488"), lights=2),
    "chhatri": lambda: chhatri("c", 6000, 4000),
    "iwan": _iwan,
    "ashlar": lambda: ashlar_panel("a", 3000, 3000, holes=((0, 600, 1000, 900, "pointed", 870),), ring=250),
}


@pytest.fixture(scope="module")
def pictures():
    pytest.importorskip("castiron")
    from cadbuildr.architecture.masonry import pictures

    return pictures


@pytest.mark.parametrize("name", SCENES)
def test_scenes_mesh_without_kernel_errors(pictures, name):
    assert pictures.errors(SCENES[name]()) == []


@pytest.mark.parametrize("it", [
    *[item(ArchRing, arch_kind=k, span=3000, rise=RISE[k] or 1500, depth=300, width=400) for k in ARCH_KINDS],
    item(StoneWall, width=6000, height=5000, thickness=800, gable=1500, holes=((0, 900, 1500, 1500, "pointed", 1300),)),
    item(Flyer), item(HyperboloidShell), item(Dome),
], ids=lambda i: f"{i.name}-{i.pn[-7:]}")  # fmt: skip
def test_counted_volume_matches_the_drawing(pictures, it):
    assert pictures.mesh(it)[2] == []
    assert it.stones.volume == pytest.approx(pictures.volume(it), rel=0.12)


@pytest.mark.parametrize("it", [
    item(CompoundPier, core=450, shafts=((520, 0, 110), (0, 520, 110)), height=5000),
    item(DoubleTwistColumn, lobes=8, radius=700, height=5000, twist=22.5),
    item(Figure, height=2000, attribute="keys", headwear="halo", wings=True),
    item(Figure, height=2000, seated=True, headwear="crown"),
], ids=lambda i: i.pn)  # fmt: skip
def test_parts_mesh(pictures, it):
    assert pictures.mesh(it)[2] == []


def test_vault_webs_land_on_the_crown_and_the_springers(pictures):
    g = rib_vault("v", 5500, 12000, 6500, wall_rise=6000, web=200)
    lo, hi = pictures.bounds(g)
    assert hi[2] == pytest.approx(6700, abs=60)
    assert lo[2] == pytest.approx(0, abs=1)


@pytest.mark.parametrize("kind,rise", [("four", 1300), ("pointed", 1900), ("round", None)])
def test_ashlar_panel_closes_over_the_arch(pictures, kind, rise):
    bond = Bond(300, 600, 250, 2)
    g = ashlar_panel("p", 6000, 5500, bond, holes=((0, 0, 3000, 1800, kind, rise),), ring=400)
    drawn = sum(pictures.volume(it) for _, it, _ in g.walk()) * 1e9 / bond.bed
    p = arch(kind, 3000, rise).points(60)
    opening = 3000 * 1800 + sum((x1 - x0) * (z0 + z1) / 2 for (x0, z0), (x1, z1) in zip(p, p[1:]))
    assert drawn == pytest.approx(6000 * 5500 - opening, rel=0.025)
    assert pictures.errors(g) == []


def test_chhatri_total_sets_the_overall_height(pictures):
    lo, hi = pictures.bounds(chhatri("c", 4000, 0, total=7000, crown=dict(color="#ffffff")))
    assert hi[2] - lo[2] == pytest.approx(7000, abs=20)


def test_timber_roof_reaches_its_ridge(pictures):
    pytest.importorskip("cadbuildr.analysis")
    from cadbuildr.architecture.masonry.charpente import FrameShape, timber_roof

    g = timber_roof("Roof", 6000, FrameShape(14000, 10000, collars=(3000, 6000)), spacing=900)
    lo, hi = pictures.bounds(g)
    assert hi[2] == pytest.approx(10000, abs=150)
    assert hi[0] - lo[0] == pytest.approx(6000, abs=300)
    names = {r["description"] for r in g.bom()}
    assert {"Principal frame", "Common frame", "Tie beam", "King post"} <= names
