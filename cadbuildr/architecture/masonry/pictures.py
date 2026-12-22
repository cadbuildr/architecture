"""Mesh a :class:`~.tree.Group` once a drawing and picture it off screen.

Needs ``cadbuildr-castiron`` (the kernel) and ``vtk``: the ``pictures`` extra.
"""

from __future__ import annotations

import re
from collections import defaultdict
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

from .tree import Group, Item

_MESH: Dict[str, Tuple[np.ndarray, np.ndarray, List[str]]] = {}


def mesh(it: Item) -> Tuple[np.ndarray, np.ndarray, List[str]]:
    """Vertices, triangles and kernel errors of one drawing."""
    from castiron import build

    if it.pn not in _MESH:
        b = build(it.build())
        V, F, n = [], [], 0
        for inst in b.instances:
            m = b.mesh(inst["mesh"])
            v = np.frombuffer(m["positions"], "<f4").reshape(-1, 3).astype(float)
            f = np.frombuffer(m["indices"], "<u4").reshape(-1, 3).astype(int)
            V.append(v)
            F.append(f + n)
            n += len(v)
        errs = [str(e) for e in b.errors] + [str(u) for u in b.unsupported if u != "Interface"]
        if not n:
            errs.append("empty")
        _MESH[it.pn] = (np.vstack(V) if n else np.zeros((0, 3)), np.vstack(F) if n else np.zeros((0, 3), int), errs)
    return _MESH[it.pn]


def volume(it: Item) -> float:
    """Volume of one drawing in m3, from its mesh."""
    v, f, _ = mesh(it)
    a, b, c = (v[f[:, i]] for i in range(3))
    return float(abs(np.einsum("ij,ij->i", a, np.cross(b, c)).sum()) / 6 * 1e-9)


def errors(g: Group) -> List[str]:
    """Kernel errors of every drawing in the tree."""
    seen, out = set(), []
    for _, it, _ in g.walk():
        if it.pn not in seen:
            seen.add(it.pn)
            out += [f"{it.pn} {it.name}: {e}" for e in mesh(it)[2]]
    return out


def bounds(g: Group) -> Tuple[np.ndarray, np.ndarray]:
    """Lower and upper corner of the drawn parts."""
    lo, hi = np.full(3, np.inf), np.full(3, -np.inf)
    for _, it, m in g.walk():
        v, _, _ = mesh(it)
        if len(v):
            w = v @ m[:3, :3].T + m[:3, 3]
            lo, hi = np.minimum(lo, w.min(0)), np.maximum(hi, w.max(0))
    return lo, hi


def _shaded(pn: str, v: np.ndarray, f: np.ndarray, cache: dict):
    """Points, normals and triangles split at edges sharper than 35 deg, and
    the edge lines."""
    if pn in cache:
        return cache[pn]
    import vtk
    from vtk.util.numpy_support import numpy_to_vtk, numpy_to_vtkIdTypeArray, vtk_to_numpy

    pd = vtk.vtkPolyData()
    pts = vtk.vtkPoints()
    pts.SetData(numpy_to_vtk(v.astype(np.float32), deep=1))
    pd.SetPoints(pts)
    ca = vtk.vtkCellArray()
    ca.SetCells(len(f), numpy_to_vtkIdTypeArray(np.hstack([np.full((len(f), 1), 3), f]).astype(np.int64).ravel(), deep=1))
    pd.SetPolys(ca)
    cl = vtk.vtkCleanPolyData()
    cl.SetInputData(pd)
    nm = vtk.vtkPolyDataNormals()
    nm.SetInputConnection(cl.GetOutputPort())
    nm.SetFeatureAngle(35)
    nm.ConsistencyOff()
    nm.Update()
    o = nm.GetOutput()
    fe = vtk.vtkFeatureEdges()
    fe.SetInputConnection(cl.GetOutputPort())
    fe.SetFeatureAngle(35)
    fe.NonManifoldEdgesOff()
    fe.BoundaryEdgesOff()
    fe.ColoringOff()
    fe.Update()
    e = fe.GetOutput()
    lines = np.zeros((0, 2), int)
    ep = np.zeros((0, 3))
    if e.GetNumberOfLines():
        lines = vtk_to_numpy(e.GetLines().GetData()).reshape(-1, 3)[:, 1:]
        ep = vtk_to_numpy(e.GetPoints().GetData())
    tri = vtk_to_numpy(o.GetPolys().GetData()).reshape(-1, 4)[:, 1:]
    cache[pn] = (vtk_to_numpy(o.GetPoints().GetData()).astype(float), vtk_to_numpy(o.GetPointData().GetNormals()).astype(float), tri.copy(), ep.astype(float), lines.copy())
    return cache[pn]


_SHADED: dict = {}


def picture(g: Group, path: str, look: Sequence[float] = (-1, -1, .6), *, up: Sequence[float] = (0, 0, 1),
            zoom: float = 1.0, size: Tuple[int, int] = (1600, 1100), hide: str = "", only: str = "",
            cut: Optional[Sequence[Sequence[float]]] = None, focus: Optional[Sequence[Sequence[float]]] = None,
            edges: bool = True, parallel: bool = False, background: str = "#e9edf1", ground: bool = False,
            eye: Optional[Sequence[float]] = None, aim: Optional[Sequence[float]] = None, angle: float = 40.0) -> str:  # fmt: skip
    """Write a PNG.

    Args:
        look: direction from the model to the camera.
        hide, only: regular expressions on ``path/part name``.
        cut: planes ``(point, normal)``; the side the normal points to stays.
        focus: ``(low corner, high corner)`` to frame instead of the model.
        parallel: orthographic (elevations, plans).
        ground: draw a ground disc on the lowest level.
        eye, aim, angle: a viewer standing at ``eye`` looking at ``aim``, with
            that vertical field of view; replaces ``look`` and the framing.
    """
    import vtk
    from vtk.util.numpy_support import numpy_to_vtk, numpy_to_vtkIdTypeArray

    groups = defaultdict(lambda: ([], [], [], [], []))
    lo, hi = np.full(3, np.inf), np.full(3, -np.inf)
    for p, it, m in g.walk():
        name = "/".join(p) + "/" + it.name
        if (hide and re.search(hide, name)) or (only and not re.search(only, name)):
            continue
        v, f, _ = mesh(it)
        if not len(f):
            continue
        P, N, T, E, L = _shaded(it.pn, v, f, _SHADED)
        r = m[:3, :3]
        w = P @ r.T + m[:3, 3]
        a = groups[(it.color, it.alpha)]
        n, q = sum(map(len, a[0])), sum(map(len, a[3]))
        a[0].append(w), a[1].append(N @ r.T), a[2].append((T if np.linalg.det(r) > 0 else T[:, ::-1]) + n)
        a[3].append(E @ r.T + m[:3, 3]), a[4].append(L + q)
        lo, hi = np.minimum(lo, w.min(0)), np.maximum(hi, w.max(0))
    if not groups:
        raise ValueError("picture: nothing to draw")
    if focus is not None:
        lo, hi = np.asarray(focus[0], float), np.asarray(focus[1], float)
    ren = vtk.vtkRenderer()
    planes = []
    for o, n in cut or ():
        pl = vtk.vtkPlane()
        pl.SetOrigin(*map(float, o))
        pl.SetNormal(*map(float, n))
        planes.append(pl)

    def rgb(c):
        return [int(c[i:i + 2], 16) / 255 for i in (1, 3, 5)]

    def cells(a):
        ca = vtk.vtkCellArray()
        w = a.shape[1]
        ca.SetCells(len(a), numpy_to_vtkIdTypeArray(np.hstack([np.full((len(a), 1), w), a]).astype(np.int64).ravel(), deep=1))
        return ca

    def actor(pts, normals, cellarr, lines=False):
        pd, vp = vtk.vtkPolyData(), vtk.vtkPoints()
        vp.SetData(numpy_to_vtk(pts.astype(np.float32), deep=1))
        pd.SetPoints(vp)
        pd.SetLines(cellarr) if lines else pd.SetPolys(cellarr)
        if normals is not None:
            nv = numpy_to_vtk(normals.astype(np.float32), deep=1)
            pd.GetPointData().SetNormals(nv)
        mp = vtk.vtkPolyDataMapper()
        mp.SetInputData(pd)
        mp.ScalarVisibilityOff()
        for pl in planes:
            mp.AddClippingPlane(pl)
        ac = vtk.vtkActor()
        ac.SetMapper(mp)
        ren.AddActor(ac)
        return ac

    for (color, alpha), (P, N, T, E, L) in groups.items():
        ac = actor(np.vstack(P), np.vstack(N), cells(np.vstack(T)))
        pr = ac.GetProperty()
        pr.SetColor(*rgb(color))
        pr.SetOpacity(alpha)
        pr.SetAmbient(.34), pr.SetDiffuse(.72), pr.SetSpecular(.05)
        el = np.vstack(L)
        if edges and len(el) and alpha >= 1:
            ln = actor(np.vstack(E), None, cells(el), lines=True).GetProperty()
            ln.SetColor(*[.45 * c for c in rgb(color)])
            ln.SetLineWidth(1.0), ln.SetOpacity(.35), ln.LightingOff()
    c, d = (lo + hi) / 2, np.linalg.norm(hi - lo)
    if ground:
        disc = vtk.vtkRegularPolygonSource()
        disc.SetNumberOfSides(90), disc.SetRadius(d * 1.2), disc.SetCenter(c[0], c[1], lo[2] - d * .001)
        mp = vtk.vtkPolyDataMapper()
        mp.SetInputConnection(disc.GetOutputPort())
        ac = vtk.vtkActor()
        ac.SetMapper(mp)
        ac.GetProperty().SetColor(.80, .82, .80)
        ren.AddActor(ac)
    ren.SetBackground(*rgb(background))
    if eye is not None:
        c = np.asarray(aim if aim is not None else c, float)
        look = np.asarray(eye, float) - c
    u = np.asarray(look, float) / np.linalg.norm(look)
    cam = ren.GetActiveCamera()
    cam.SetFocalPoint(*c)
    cam.SetPosition(*(c + u * d * 2.2))
    cam.SetViewUp(*up)
    cam.SetParallelProjection(parallel)
    # frame the drawn points (the box corners of a focus or a cut)
    f = -u
    s = np.cross(f, up)
    s /= np.linalg.norm(s)
    t = np.cross(s, f)
    corners = np.vstack([p[:: max(1, len(p) // 4000)] for a in groups.values() for p in a[0]]) - c if focus is None and not cut else np.array([[(lo, hi)[i][0], (lo, hi)[j][1], (lo, hi)[k][2]] for i in (0, 1) for j in (0, 1) for k in (0, 1)]) - c
    aspect = size[0] / size[1]
    if eye is not None:
        cam.SetPosition(*map(float, eye)), cam.SetViewAngle(angle)
    elif parallel:
        v = ((corners @ s).max() + (corners @ s).min()) / 2 * s + ((corners @ t).max() + (corners @ t).min()) / 2 * t
        corners, c = corners - v, c + v
        cam.SetFocalPoint(*c), cam.SetPosition(*(c + u * d * 2.2))
        cam.SetParallelScale(max(abs(corners @ t).max(), abs(corners @ s).max() / aspect) * 1.06 * zoom)
    else:
        h = np.tan(np.radians(15))
        for _ in range(4):  # centre what is seen, then step back to fit it
            dist = max((abs(corners @ t) / h + corners @ u).max(), (abs(corners @ s) / h / aspect + corners @ u).max())
            v = 0.0
            for q in (s, t):
                e = (corners @ q) / (dist - corners @ u)
                v = v + (e.max() + e.min()) / 2 * dist * q
            corners, c = corners - v, c + v
        cam.SetFocalPoint(*c)
        dist = max((abs(corners @ t) / h + corners @ u).max(), (abs(corners @ s) / h / aspect + corners @ u).max()) * 1.05 * zoom
        cam.SetViewAngle(30)
        cam.SetPosition(*(c + u * dist))
    key, fill = vtk.vtkLight(), vtk.vtkLight()
    for li, vec, i in ((key, u * 1.0 - s * .9 + t * 1.1, .95), (fill, u + s * 1.3 + t * .1, .35)):
        li.SetPosition(*(c + vec * d * 3)), li.SetFocalPoint(*c), li.SetIntensity(i)
        ren.AddLight(li)
    win = vtk.vtkRenderWindow()
    win.SetOffScreenRendering(1)
    win.SetSize(*size)
    win.SetMultiSamples(8)
    win.AddRenderer(ren)
    ren.ResetCameraClippingRange()
    win.Render()
    grab = vtk.vtkWindowToImageFilter()
    grab.SetInput(win)
    grab.ReadFrontBufferOff()
    wr = vtk.vtkPNGWriter()
    wr.SetFileName(path)
    wr.SetInputConnection(grab.GetOutputPort())
    wr.Write()
    return path
