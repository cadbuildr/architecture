"""ContainerCluster: build, room frames, checks, drawings; thermal envelope."""

import pytest

from cadbuildr.architecture.container_cluster import ContainerCluster
from cadbuildr.architecture.containers import ContainerError, ContainerOpening as O
from cadbuildr.architecture.thermal import Buildup, Layer, container_envelope

OFFICE = {(0, 0): [O.door(900), O.window(3600, width=1800, sill=900),
                   O.window(4100, wall="north", width=1200, height=900, sill=1050)]}  # fmt: skip


def office(**kw):
    args = dict(openings=OFFICE, rooms={(0, 0): "Office"}, ceiling=False,
                insulation=100.0, envelope=container_envelope(), code="UK", roof=False)  # fmt: skip
    args.update(kw)
    return ContainerCluster("1CC", **args)


def failed(findings):
    return [f for f in findings if f.ok is False]


def test_single_box_office_passes_its_checks():
    c = office()
    assert failed(c.check()) == []
    r = c.room()
    assert r.height == pytest.approx(2350.0)  # no ceiling lining: full ISO height
    assert r.area_m2 == pytest.approx(4 * r.xi * r.yi / 1e6)
    assert r.xi == pytest.approx(6058 / 2 - 22 - 112.5)


def test_ceiling_lining_fails_uk_height_and_thin_insulation_fails_u():
    c = office(ceiling=True, insulation=51.0, envelope=container_envelope(wall_insulation=51))
    bad = {f.item.split(": ")[-1] for f in failed(c.check())}
    assert "ceiling height" in bad
    assert "wall U-value (W/m2K)" in bad


def test_two_by_two_cluster_and_furnish_callable():
    seen = []

    def items(xi, yi):
        seen.append((xi, yi))
        return []

    c = ContainerCluster("1CC", boxes=2, levels=2, furnishings={(1, 1): items},
                         roof=False, plinth=None)  # fmt: skip
    assert len(c.plans) == 4 and len(seen) == 1
    assert c.room(1, 1).origin[2] > c.room(1, 0).origin[2] + 2000
    with pytest.raises(ContainerError):
        c.room(2, 0)


def test_wall_start_faces_the_room():
    c = office()
    g = c.wall_start(0, 0, "N", -1000.0)
    r = c.room()
    assert g["x_axis"] == (-1.0, 0.0, 0.0)
    assert g["at"][1] == pytest.approx(r.origin[1] + r.yi)


def test_drawings():
    c = office()
    svg = c.floor_plan_svg(0)
    assert svg.startswith("<svg") and "Office" in svg
    ps = c.permit_set("UK")
    assert [s.id for s in ps.sheets] == ["P01", "E01", "S01"]
    assert all(s.svg().startswith("<svg") for s in ps.sheets)
    south = [o for o in c.openings if o.wall == "south"]
    assert len(south) == 2


def test_u_value_iso_6946():
    b = Buildup("wall", (Layer("PIR board", 100.0), Layer("gypsum board", 12.5)))
    assert b.u_value() == pytest.approx(1 / (0.17 + 0.1 / 0.022 + 0.0125 / 0.25))
