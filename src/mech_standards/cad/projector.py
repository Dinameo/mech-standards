"""Exact OpenCASCADE Hidden-Line Removal (HLRBRep_Algo) 2D orthographic & isometric projector."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

from OCP.BRepAdaptor import BRepAdaptor_Curve
from OCP.BRepLib import BRepLib
from OCP.GCPnts import GCPnts_QuasiUniformDeflection
from OCP.GeomAbs import GeomAbs_Circle, GeomAbs_Line
from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt
from OCP.HLRAlgo import HLRAlgo_Projector
from OCP.HLRBRep import HLRBRep_Algo, HLRBRep_HLRToShape
from OCP.TopAbs import TopAbs_EDGE
from OCP.TopExp import TopExp_Explorer
from OCP.TopoDS import TopoDS, TopoDS_Edge, TopoDS_Shape

Vec3 = tuple[float, float, float]


@dataclass(frozen=True)
class Line2D:
    x1: float
    y1: float
    x2: float
    y2: float


@dataclass(frozen=True)
class Circle2D:
    cx: float
    cy: float
    r: float


@dataclass(frozen=True)
class Arc2D:
    cx: float
    cy: float
    r: float
    start_deg: float  # Counter-clockwise start angle in [0, 360)
    end_deg: float  # Counter-clockwise end angle in [0, 360)


@dataclass(frozen=True)
class Polyline2D:
    points: tuple[tuple[float, float], ...]


Primitive2D = Line2D | Circle2D | Arc2D | Polyline2D


@dataclass
class ProjectedView:
    name: str
    label: str
    visible: list[Primitive2D] = field(default_factory=list)
    hidden: list[Primitive2D] = field(default_factory=list)
    centerlines: list[Line2D] = field(default_factory=list)
    x_min: float = 0.0
    y_min: float = 0.0
    x_max: float = 0.0
    y_max: float = 0.0
    camera_origin: Vec3 = (0.0, 0.0, 0.0)
    vx: Vec3 = (1.0, 0.0, 0.0)
    vy: Vec3 = (0.0, 1.0, 0.0)
    n: Vec3 = (0.0, 0.0, 1.0)

    @property
    def width(self) -> float:
        return max(0.0, self.x_max - self.x_min)

    @property
    def height(self) -> float:
        return max(0.0, self.y_max - self.y_min)

    def project_point(self, pt3d: Vec3) -> tuple[float, float]:
        dx = pt3d[0] - self.camera_origin[0]
        dy = pt3d[1] - self.camera_origin[1]
        dz = pt3d[2] - self.camera_origin[2]
        return (
            dx * self.vx[0] + dy * self.vx[1] + dz * self.vx[2],
            dx * self.vy[0] + dy * self.vy[1] + dz * self.vy[2],
        )


def _to_edge(shape: TopoDS_Shape) -> TopoDS_Edge:
    fn = getattr(TopoDS, "Edge_s", TopoDS.Edge)
    return fn(shape)


def _dot(a: Vec3, b: Vec3) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(a: Vec3, b: Vec3) -> Vec3:
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def _norm(v: Vec3) -> Vec3:
    m = math.sqrt(_dot(v, v))
    if m < 1e-12:
        return (0.0, 0.0, 1.0)
    return (v[0] / m, v[1] / m, v[2] / m)


def _choose_principal_axes(bbox: dict[str, float]) -> tuple[Vec3, Vec3, Vec3]:
    """Select right-handed principal triad (u_right, u_up, u_front) so longest dim runs along X, second along Y."""
    axes = [
        (bbox["length_mm"], (1.0, 0.0, 0.0), 0),
        (bbox["width_mm"], (0.0, 1.0, 0.0), 1),
        (bbox["height_mm"], (0.0, 0.0, 1.0), 2),
    ]
    # Sort descending by extent; deterministic tie-break by axis index (X, Y, Z)
    axes.sort(key=lambda item: (-round(item[0], 3), item[2]))
    u_right = axes[0][1]
    u_up = axes[1][1]
    u_front = _norm(_cross(u_right, u_up))
    return u_right, u_up, u_front


def _prim_key(prim: Primitive2D) -> tuple[Any, ...]:
    """Deterministic geometric deduplication key (tolerance ~0.01 mm)."""
    if isinstance(prim, Line2D):
        p1 = (round(prim.x1, 2), round(prim.y1, 2))
        p2 = (round(prim.x2, 2), round(prim.y2, 2))
        return ("L", p1, p2) if p1 <= p2 else ("L", p2, p1)
    if isinstance(prim, Circle2D):
        return ("C", round(prim.cx, 2), round(prim.cy, 2), round(prim.r, 2))
    if isinstance(prim, Arc2D):
        return (
            "A",
            round(prim.cx, 2),
            round(prim.cy, 2),
            round(prim.r, 2),
            round(prim.start_deg % 360.0, 1),
            round(prim.end_deg % 360.0, 1),
        )
    pts = tuple((round(x, 2), round(y, 2)) for x, y in prim.points)
    rev = tuple(reversed(pts))
    return ("P", min(pts, rev))


def _is_line_covered_by_visible(hid: Line2D, vis_lines: list[Line2D], tol: float = 0.05) -> bool:
    """Return True if a hidden segment is collinear with and contained inside a visible segment."""
    hx1, hy1, hx2, hy2 = hid.x1, hid.y1, hid.x2, hid.y2
    for v in vis_lines:
        vx = v.x2 - v.x1
        vy = v.y2 - v.y1
        vlen = math.hypot(vx, vy)
        if vlen < 1e-6:
            continue
        ux, uy = vx / vlen, vy / vlen
        # Perpendicular distances of hid endpoints to visible line
        d1 = abs((hx1 - v.x1) * (-uy) + (hy1 - v.y1) * ux)
        d2 = abs((hx2 - v.x1) * (-uy) + (hy2 - v.y1) * ux)
        if d1 > tol or d2 > tol:
            continue
        # Parametric projections along visible line
        t1 = (hx1 - v.x1) * ux + (hy1 - v.y1) * uy
        t2 = (hx2 - v.x1) * ux + (hy2 - v.y1) * uy
        if min(t1, t2) >= -tol and max(t1, t2) <= vlen + tol:
            return True
    return False


def _extract_primitives_from_compound(
    compound: TopoDS_Shape,
    deflection: float,
) -> list[Primitive2D]:
    """Convert an HLR compound shape into deduplicated 2D primitives."""
    if compound.IsNull():
        return []
    prims: list[Primitive2D] = []
    seen: set[tuple[Any, ...]] = set()
    e_exp = TopExp_Explorer(compound, TopAbs_EDGE)
    while e_exp.More():
        edge = _to_edge(e_exp.Current())
        BRepLib.BuildCurve3d_s(edge)
        curve = BRepAdaptor_Curve(edge)
        u1 = float(curve.FirstParameter())
        u2 = float(curve.LastParameter())
        if abs(u2 - u1) < 1e-7:
            e_exp.Next()
            continue

        ctype = curve.GetType()
        prim: Primitive2D | None = None

        if ctype == GeomAbs_Line:
            p1 = curve.Value(u1)
            p2 = curve.Value(u2)
            x1, y1 = float(p1.X()), float(p1.Y())
            x2, y2 = float(p2.X()), float(p2.Y())
            if math.hypot(x2 - x1, y2 - y1) > 1e-3:
                prim = Line2D(x1, y1, x2, y2)

        elif ctype == GeomAbs_Circle:
            circ = curve.Circle()
            r = float(circ.Radius())
            if r > 1e-3:
                cx = float(circ.Location().X())
                cy = float(circ.Location().Y())
                span = abs(u2 - u1)
                if span >= 2.0 * math.pi - 1e-3:
                    prim = Circle2D(cx, cy, r)
                else:
                    p_s = curve.Value(u1)
                    p_m = curve.Value(0.5 * (u1 + u2))
                    p_e = curve.Value(u2)
                    a_s = math.degrees(math.atan2(float(p_s.Y()) - cy, float(p_s.X()) - cx)) % 360.0
                    a_m = math.degrees(math.atan2(float(p_m.Y()) - cy, float(p_m.X()) - cx)) % 360.0
                    a_e = math.degrees(math.atan2(float(p_e.Y()) - cy, float(p_e.X()) - cx)) % 360.0
                    ccw_span = (a_e - a_s) % 360.0
                    ccw_mid = (a_m - a_s) % 360.0
                    if ccw_mid <= ccw_span + 1e-2:
                        prim = Arc2D(cx, cy, r, a_s, a_e)
                    else:
                        prim = Arc2D(cx, cy, r, a_e, a_s)

        else:
            # Discretize BSpline, Ellipse, Bezier, etc. into a clean Polyline2D
            pts: list[tuple[float, float]] = []
            try:
                disc = GCPnts_QuasiUniformDeflection(curve, deflection)
                if disc.IsDone() and disc.NbPoints() >= 2:
                    for idx in range(1, disc.NbPoints() + 1):
                        pt = curve.Value(disc.Parameter(idx))
                        pts.append((float(pt.X()), float(pt.Y())))
            except (RuntimeError, ValueError):
                pts = []

            if len(pts) < 2:
                n_samples = 24
                pts = [
                    (
                        float(curve.Value(u1 + (u2 - u1) * i / n_samples).X()),
                        float(curve.Value(u1 + (u2 - u1) * i / n_samples).Y()),
                    )
                    for i in range(n_samples + 1)
                ]

            if len(pts) == 2:
                if math.hypot(pts[1][0] - pts[0][0], pts[1][1] - pts[0][1]) > 1e-3:
                    prim = Line2D(pts[0][0], pts[0][1], pts[1][0], pts[1][1])
            elif len(pts) > 2:
                prim = Polyline2D(tuple(pts))

        if prim is not None:
            key = _prim_key(prim)
            if key not in seen:
                seen.add(key)
                prims.append(prim)

        e_exp.Next()
    return prims


def _compute_bounds(prims: list[Primitive2D]) -> tuple[float, float, float, float]:
    xs: list[float] = []
    ys: list[float] = []
    for p in prims:
        if isinstance(p, Line2D):
            xs.extend((p.x1, p.x2))
            ys.extend((p.y1, p.y2))
        elif isinstance(p, Circle2D):
            xs.extend((p.cx - p.r, p.cx + p.r))
            ys.extend((p.cy - p.r, p.cy + p.r))
        elif isinstance(p, Arc2D):
            # Sample arc endpoints + cardinal angles inside arc sweep
            span = (p.end_deg - p.start_deg) % 360.0
            for a_deg in (p.start_deg, p.end_deg, 0.0, 90.0, 180.0, 270.0):
                delta = (a_deg - p.start_deg) % 360.0
                if delta <= span + 1e-3 or a_deg in (p.start_deg, p.end_deg):
                    rad = math.radians(a_deg)
                    xs.append(p.cx + p.r * math.cos(rad))
                    ys.append(p.cy + p.r * math.sin(rad))
        elif isinstance(p, Polyline2D):
            for x, y in p.points:
                xs.append(x)
                ys.append(y)
    if not xs or not ys:
        return (0.0, 0.0, 0.0, 0.0)
    return (min(xs), min(ys), max(xs), max(ys))


def _deduplicate_and_merge_centerlines(lines: list[Line2D]) -> list[Line2D]:
    """Merge collinear overlapping centerlines (e.g. concentric stepped shaft & bore axes)."""
    merged: list[Line2D] = []
    for seg in lines:
        dx = seg.x2 - seg.x1
        dy = seg.y2 - seg.y1
        length = math.hypot(dx, dy)
        if length < 1e-3:
            continue
        ux, uy = dx / length, dy / length
        # Canonicalize 2D direction
        if ux < -1e-6 or (abs(ux) <= 1e-6 and uy < 0):
            ux, uy = -ux, -uy

        did_merge = False
        for idx, existing in enumerate(merged):
            edx = existing.x2 - existing.x1
            edy = existing.y2 - existing.y1
            elen = math.hypot(edx, edy)
            eux, euy = edx / elen, edy / elen
            if eux < -1e-6 or (abs(eux) <= 1e-6 and euy < 0):
                eux, euy = -eux, -euy
            # Parallel check
            if abs(ux * eux + uy * euy) < 0.999:
                continue
            # Collinear check (perpendicular distance)
            perp = abs((seg.x1 - existing.x1) * (-euy) + (seg.y1 - existing.y1) * eux)
            if perp > 0.1:
                continue
            # Project all 4 endpoints onto existing axis line
            ts = [
                0.0,
                elen,
                (seg.x1 - existing.x1) * eux + (seg.y1 - existing.y1) * euy,
                (seg.x2 - existing.x1) * eux + (seg.y2 - existing.y1) * euy,
            ]
            e_lo, e_hi = min(ts[0], ts[1]), max(ts[0], ts[1])
            s_lo, s_hi = min(ts[2], ts[3]), max(ts[2], ts[3])
            if s_lo <= e_hi + 3.0 and s_hi >= e_lo - 3.0:
                lo, hi = min(e_lo, s_lo), max(e_hi, s_hi)
                merged[idx] = Line2D(
                    existing.x1 + lo * eux,
                    existing.y1 + lo * euy,
                    existing.x1 + hi * eux,
                    existing.y1 + hi * euy,
                )
                did_merge = True
                break
        if not did_merge:
            merged.append(seg)
    return merged


def _generate_view_centerlines(
    view: ProjectedView,
    features: dict[str, Any],
) -> list[Line2D]:
    """Generate TCVN 8-24:2002 centerlines for holes, external cylinders, and cones in an orthographic view."""
    raw_lines: list[Line2D] = []
    axial_features: list[tuple[Vec3, Vec3, float, float]] = []

    for h in features.get("holes", []):
        c = tuple(h["center_mm"])
        ax = tuple(h["axis"])
        axial_features.append((c, ax, float(h["radius_mm"]), float(h["length_mm"])))

    for cyl in features.get("cylinders", []):
        c = tuple(cyl["center_mm"])
        ax = tuple(cyl["axis"])
        axial_features.append((c, ax, float(cyl["radius_mm"]), float(cyl["length_mm"])))

    for cone in features.get("cones", []):
        c = tuple(cone["center_mm"])
        ax = tuple(cone["axis"])
        axial_features.append((c, ax, 0.5 * float(cone["large_diameter_mm"]), float(cone["length_mm"])))

    for center3d, axis3d, radius, length in axial_features:
        ax_n = abs(_dot(axis3d, view.n))
        if ax_n > 0.99:
            # Feature appears as a true circle -> crosshair centerlines
            cx, cy = view.project_point(center3d)
            ov = max(2.5, min(8.0, 0.2 * radius))
            ext = radius + ov
            raw_lines.append(Line2D(cx - ext, cy, cx + ext, cy))
            raw_lines.append(Line2D(cx, cy - ext, cx, cy + ext))
        elif ax_n < 0.05 and length > 0.5:
            # Feature axis lies parallel to projection plane -> axial centerline
            half_l = 0.5 * length
            p1 = (
                center3d[0] - half_l * axis3d[0],
                center3d[1] - half_l * axis3d[1],
                center3d[2] - half_l * axis3d[2],
            )
            p2 = (
                center3d[0] + half_l * axis3d[0],
                center3d[1] + half_l * axis3d[1],
                center3d[2] + half_l * axis3d[2],
            )
            x1, y1 = view.project_point(p1)
            x2, y2 = view.project_point(p2)
            dx, dy = x2 - x1, y2 - y1
            dlen = math.hypot(dx, dy)
            if dlen > 0.5:
                ov = max(3.0, min(8.0, 0.15 * dlen))
                ux, uy = dx / dlen, dy / dlen
                raw_lines.append(Line2D(x1 - ov * ux, y1 - ov * uy, x2 + ov * ux, y2 + ov * uy))

    return _deduplicate_and_merge_centerlines(raw_lines)


def _run_hlr_view(
    shape: TopoDS_Shape,
    name: str,
    label: str,
    origin: Vec3,
    n: Vec3,
    vx: Vec3,
    deflection: float,
    include_hidden: bool = True,
) -> ProjectedView:
    """Execute OpenCASCADE HLRBRep_Algo for a single camera view."""
    n_unit = _norm(n)
    vx_unit = _norm(vx)
    vy_unit = _norm(_cross(n_unit, vx_unit))

    ax2 = gp_Ax2(gp_Pnt(*origin), gp_Dir(*n_unit), gp_Dir(*vx_unit))
    hlr = HLRBRep_Algo()
    hlr.Add(shape)
    hlr.Projector(HLRAlgo_Projector(ax2))
    hlr.Update()
    hlr.Hide()

    hlr_shapes = HLRBRep_HLRToShape(hlr)

    visible: list[Primitive2D] = []
    vis_keys: set[tuple[Any, ...]] = set()
    for comp in (
        hlr_shapes.VCompound(),
        hlr_shapes.OutLineVCompound(),
        hlr_shapes.Rg1LineVCompound(),
    ):
        for p in _extract_primitives_from_compound(comp, deflection):
            k = _prim_key(p)
            if k not in vis_keys:
                vis_keys.add(k)
                visible.append(p)

    hidden: list[Primitive2D] = []
    if include_hidden:
        vis_lines = [p for p in visible if isinstance(p, Line2D)]
        hid_keys: set[tuple[Any, ...]] = set()
        for comp in (hlr_shapes.HCompound(), hlr_shapes.OutLineHCompound()):
            for p in _extract_primitives_from_compound(comp, deflection):
                k = _prim_key(p)
                if k in vis_keys or k in hid_keys:
                    continue
                if isinstance(p, Line2D) and _is_line_covered_by_visible(p, vis_lines):
                    continue
                hid_keys.add(k)
                hidden.append(p)

    x_min, y_min, x_max, y_max = _compute_bounds(visible + hidden)
    return ProjectedView(
        name=name,
        label=label,
        visible=visible,
        hidden=hidden,
        centerlines=[],
        x_min=x_min,
        y_min=y_min,
        x_max=x_max,
        y_max=y_max,
        camera_origin=origin,
        vx=vx_unit,
        vy=vy_unit,
        n=n_unit,
    )


def project_four_views(
    shape: TopoDS_Shape,
    inspection: dict[str, Any],
    system: str = "ISO",
) -> dict[str, ProjectedView]:
    """Project 3D shape into exact Front, Top, Side (Left for ISO / Right for ASME), and Isometric views."""
    sys_norm = system.strip().upper()
    if sys_norm in ("TCVN", "TCVN/ISO", "ISO"):
        sys_norm = "ISO"
    elif sys_norm != "ASME":
        raise ValueError(f"Unsupported projection system '{system}'. Use 'ISO' or 'ASME'.")

    bbox = inspection["bounding_box"]
    origin: Vec3 = (
        0.5 * (bbox["x_min"] + bbox["x_max"]),
        0.5 * (bbox["y_min"] + bbox["y_max"]),
        0.5 * (bbox["z_min"] + bbox["z_max"]),
    )
    diag = math.sqrt(bbox["length_mm"] ** 2 + bbox["width_mm"] ** 2 + bbox["height_mm"] ** 2)
    deflection = max(0.05, diag * 0.0015)

    u_right, u_up, u_front = _choose_principal_axes(bbox)

    # 1. Front View (shared for ISO & ASME): N = u_front, Vx = u_right => Vy = u_up
    front_label = "HINH CHIEU DUNG" if sys_norm == "ISO" else "FRONT VIEW"
    front = _run_hlr_view(
        shape, "front", front_label, origin, n=u_front, vx=u_right, deflection=deflection, include_hidden=True
    )

    # 2. Top View: N = u_up, Vx = u_right => Vy = -u_front (aligned strictly along Front X)
    top_label = "HINH CHIEU BANG" if sys_norm == "ISO" else "TOP VIEW"
    top = _run_hlr_view(
        shape, "top", top_label, origin, n=u_up, vx=u_right, deflection=deflection, include_hidden=True
    )

    # 3. Side View (placed RIGHT of Front, aligned strictly along Front Y):
    #    ISO First-Angle (Method E): Left View  -> N = -u_right, Vx = +u_front => Vy = u_up
    #    ASME Third-Angle (Method A): Right View -> N = +u_right, Vx = -u_front => Vy = u_up
    if sys_norm == "ISO":
        side_n = (-u_right[0], -u_right[1], -u_right[2])
        side_vx = u_front
        side_label = "HINH CHIEU CANH"
    else:
        side_n = u_right
        side_vx = (-u_front[0], -u_front[1], -u_front[2])
        side_label = "RIGHT SIDE VIEW"

    side = _run_hlr_view(
        shape, "side", side_label, origin, n=side_n, vx=side_vx, deflection=deflection, include_hidden=True
    )

    # 4. Isometric View (visible edges only)
    iso_n = _norm(
        (
            u_front[0] + u_right[0] + u_up[0],
            u_front[1] + u_right[1] + u_up[1],
            u_front[2] + u_right[2] + u_up[2],
        )
    )
    # Orthogonalize u_up against iso_n so part stands upright
    up_dot = _dot(u_up, iso_n)
    iso_vy = _norm(
        (
            u_up[0] - up_dot * iso_n[0],
            u_up[1] - up_dot * iso_n[1],
            u_up[2] - up_dot * iso_n[2],
        )
    )
    iso_vx = _norm(_cross(iso_vy, iso_n))
    iso_label = "HINH CHIEU TRUC DO (THAM KHAO)" if sys_norm == "ISO" else "ISOMETRIC (REF)"
    iso = _run_hlr_view(
        shape, "iso", iso_label, origin, n=iso_n, vx=iso_vx, deflection=deflection, include_hidden=False
    )

    # Add exact TCVN 8-24:2002 centerlines to all 3 orthographic views
    for v in (front, top, side):
        v.centerlines = _generate_view_centerlines(v, inspection)

    return {
        "front": front,
        "top": top,
        "side": side,
        "iso": iso,
    }
