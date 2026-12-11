"""3D STEP/IGES B-Rep reader and deterministic mechanical feature extractor using OpenCASCADE (OCP)."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

from OCP.Bnd import Bnd_Box
from OCP.BRepAdaptor import BRepAdaptor_Surface
from OCP.BRepBndLib import BRepBndLib
from OCP.BRepClass3d import BRepClass3d_SolidClassifier
from OCP.BRepGProp import BRepGProp
from OCP.BRepLProp import BRepLProp_SLProps
from OCP.GeomAbs import GeomAbs_Cone, GeomAbs_Cylinder, GeomAbs_Plane
from OCP.gp import gp_Pnt, gp_Vec
from OCP.GProp import GProp_GProps
from OCP.IFSelect import IFSelect_RetDone
from OCP.IGESControl import IGESControl_Reader
from OCP.Message import Message
from OCP.STEPControl import STEPControl_Reader
from OCP.TopAbs import TopAbs_FACE, TopAbs_OUT, TopAbs_REVERSED, TopAbs_SOLID
from OCP.TopExp import TopExp_Explorer
from OCP.TopoDS import TopoDS, TopoDS_Face, TopoDS_Shape

from mech_standards.engine import calc_taper

# Deterministic material density table (g/cm^3)
MATERIAL_DENSITIES_G_CM3: dict[str, tuple[str, float]] = {
    "C45": ("C45", 7.85),
    "S45C": ("S45C", 7.85),
    "CT3": ("CT3", 7.85),
    "SS400": ("SS400", 7.85),
    "SUS304": ("SUS304", 7.93),
    "AL6061": ("Al6061", 2.70),
    "GX15-32": ("GX15-32", 7.20),
    "CUZN37": ("CuZn37", 8.44),
}

_SUPPORTED_EXTENSIONS = {".step", ".stp", ".iges", ".igs"}


def _to_face(shape: TopoDS_Shape) -> TopoDS_Face:
    """Compatible TopoDS face downcast across OCP 7.8+ and OCP 8.0+."""
    fn = getattr(TopoDS, "Face_s", TopoDS.Face)
    return fn(shape)


def _silence_occt_messenger() -> None:
    """Silence OpenCASCADE default stdout printers so MCP stdio JSON-RPC streams remain uncorrupted."""
    try:
        messenger = Message.DefaultMessenger_s()
        printers = messenger.Printers()
        while printers.Length() > 0:
            messenger.RemovePrinters(printers.Value(1).DynamicType())
            printers = messenger.Printers()
    except (AttributeError, RuntimeError):  # pragma: no cover - defensive fallback across OCP versions
        return


def _resolve_material_density(material: str) -> tuple[str, float, list[str]]:
    """Resolve material density in g/cm^3 from the deterministic engineering table."""
    raw = (material or "C45").strip()
    norm = raw.upper().replace(" ", "")
    if norm in MATERIAL_DENSITIES_G_CM3:
        canonical, density = MATERIAL_DENSITIES_G_CM3[norm]
        return canonical, density, []
    # Check if a known material token appears inside a descriptive string like "Thép C45"
    for key, (canonical, density) in MATERIAL_DENSITIES_G_CM3.items():
        if key in norm:
            return raw, density, []
    return (
        raw,
        7.85,
        [
            (
                f"Material '{raw}' is not in the built-in density table "
                "(C45/S45C, CT3/SS400, SUS304, Al6061, GX15-32, CuZn37); "
                "defaulted density to 7.85 g/cm3 (carbon steel)."
            )
        ],
    )


def _canonical_unit_vec(x: float, y: float, z: float) -> tuple[float, float, float]:
    """Return a unit 3D vector with deterministic canonical sign."""
    mag = math.sqrt(x * x + y * y + z * z)
    if mag < 1e-12:
        return (0.0, 0.0, 1.0)
    ux, uy, uz = x / mag, y / mag, z / mag
    for comp in (ux, uy, uz):
        if abs(comp) > 1e-6:
            if comp < 0:
                ux, uy, uz = -ux, -uy, -uz
            break
    return (ux, uy, uz)


def _dot(a: tuple[float, float, float], b: tuple[float, float, float]) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _sub(a: tuple[float, float, float], b: tuple[float, float, float]) -> tuple[float, float, float]:
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _point_line_distance(
    pt: tuple[float, float, float],
    line_pt: tuple[float, float, float],
    line_dir: tuple[float, float, float],
) -> float:
    v = _sub(pt, line_pt)
    proj = _dot(v, line_dir)
    rx = v[0] - proj * line_dir[0]
    ry = v[1] - proj * line_dir[1]
    rz = v[2] - proj * line_dir[2]
    return math.sqrt(rx * rx + ry * ry + rz * rz)


def _perp_origin(
    pt: tuple[float, float, float],
    unit_dir: tuple[float, float, float],
) -> tuple[float, float, float]:
    """Closest point on the line `(pt, unit_dir)` to the global origin."""
    proj = _dot(pt, unit_dir)
    return (
        pt[0] - proj * unit_dir[0],
        pt[1] - proj * unit_dir[1],
        pt[2] - proj * unit_dir[2],
    )


def _merge_angular_intervals(intervals: list[tuple[float, float]]) -> float:
    """Compute total merged angular span (radians, capped at 2*pi) from angular intervals."""
    if not intervals:
        return 0.0
    two_pi = 2.0 * math.pi
    normalized: list[tuple[float, float]] = []
    for a, b in intervals:
        lo, hi = (a, b) if a <= b else (b, a)
        span = hi - lo
        if span >= two_pi - 1e-4:
            return two_pi
        lo_mod = lo % two_pi
        hi_mod = lo_mod + span
        if hi_mod <= two_pi:
            normalized.append((lo_mod, hi_mod))
        else:
            normalized.append((lo_mod, two_pi))
            normalized.append((0.0, hi_mod - two_pi))
    normalized.sort()
    merged: list[tuple[float, float]] = [normalized[0]]
    for lo, hi in normalized[1:]:
        prev_lo, prev_hi = merged[-1]
        if lo <= prev_hi + 1e-3:
            merged[-1] = (prev_lo, max(prev_hi, hi))
        else:
            merged.append((lo, hi))
    total = sum(hi - lo for lo, hi in merged)
    return min(two_pi, total)


def get_shape_bbox(shape: TopoDS_Shape) -> dict[str, float]:
    """Compute exact tight bounding box of a TopoDS_Shape."""
    bb = Bnd_Box()
    BRepBndLib.AddOptimal_s(shape, bb, True, False)
    if bb.IsVoid():
        raise ValueError("CAD shape has an empty bounding box.")
    pmin = bb.CornerMin()
    pmax = bb.CornerMax()
    x_min, y_min, z_min = float(pmin.X()), float(pmin.Y()), float(pmin.Z())
    x_max, y_max, z_max = float(pmax.X()), float(pmax.Y()), float(pmax.Z())
    return {
        "x_min": round(x_min, 4),
        "x_max": round(x_max, 4),
        "y_min": round(y_min, 4),
        "y_max": round(y_max, 4),
        "z_min": round(z_min, 4),
        "z_max": round(z_max, 4),
        "length_mm": round(x_max - x_min, 4),
        "width_mm": round(y_max - y_min, 4),
        "height_mm": round(z_max - z_min, 4),
    }


def load_cad_shape(file_path: str) -> TopoDS_Shape:
    """Load a 3D B-Rep shape from `.step`, `.stp`, `.iges`, or `.igs` file."""
    path = Path(file_path)
    if not path.exists() or not path.is_file():
        raise ValueError(f"CAD file not found: {file_path}")

    ext = path.suffix.lower()
    if ext not in _SUPPORTED_EXTENSIONS:
        raise ValueError(
            f"Unsupported CAD format '{ext}'. Supported extensions: {sorted(_SUPPORTED_EXTENSIONS)}"
        )

    _silence_occt_messenger()

    if ext in {".step", ".stp"}:
        reader: Any = STEPControl_Reader()
    else:
        reader = IGESControl_Reader()

    status = reader.ReadFile(str(path))
    if status != IFSelect_RetDone:
        raise ValueError(f"Failed to read CAD file '{file_path}' (OCCT status={status}).")

    reader.TransferRoots()
    shape = reader.OneShape()
    if shape.IsNull():
        raise ValueError(f"CAD file '{file_path}' produced an empty/null shape.")

    face_exp = TopExp_Explorer(shape, TopAbs_FACE)
    if not face_exp.More():
        raise ValueError(f"CAD file '{file_path}' contains no B-Rep faces/solids.")

    return shape


def _is_through_hole_approx(
    shape: TopoDS_Shape,
    origin_perp: tuple[float, float, float],
    axis_dir: tuple[float, float, float],
    radius: float,
    t_min: float,
    t_max: float,
    bbox: dict[str, float],
) -> bool:
    """Determine if a hole is approximately through by sampling 4 radial points (0.85*R) outside both ends."""
    eps = 0.5
    # Build deterministic orthonormal basis (bx, by) perpendicular to axis_dir
    ref = (1.0, 0.0, 0.0) if abs(axis_dir[0]) < 0.9 else (0.0, 1.0, 0.0)
    bx_raw = (
        ref[1] * axis_dir[2] - ref[2] * axis_dir[1],
        ref[2] * axis_dir[0] - ref[0] * axis_dir[2],
        ref[0] * axis_dir[1] - ref[1] * axis_dir[0],
    )
    bx_mag = math.sqrt(_dot(bx_raw, bx_raw))
    bx = (bx_raw[0] / bx_mag, bx_raw[1] / bx_mag, bx_raw[2] / bx_mag)
    by = (
        axis_dir[1] * bx[2] - axis_dir[2] * bx[1],
        axis_dir[2] * bx[0] - axis_dir[0] * bx[2],
        axis_dir[0] * bx[1] - axis_dir[1] * bx[0],
    )

    r_off = 0.85 * radius
    radial_offsets = (
        (r_off * bx[0], r_off * bx[1], r_off * bx[2]),
        (-r_off * bx[0], -r_off * bx[1], -r_off * bx[2]),
        (r_off * by[0], r_off * by[1], r_off * by[2]),
        (-r_off * by[0], -r_off * by[1], -r_off * by[2]),
    )

    def _end_open(t_val: float, clf: BRepClass3d_SolidClassifier) -> bool:
        cx = origin_perp[0] + t_val * axis_dir[0]
        cy = origin_perp[1] + t_val * axis_dir[1]
        cz = origin_perp[2] + t_val * axis_dir[2]
        out_count = 0
        for dx, dy, dz in radial_offsets:
            clf.Perform(gp_Pnt(cx + dx, cy + dy, cz + dz), 1e-4)
            if clf.State() == TopAbs_OUT:
                out_count += 1
        # Require all 4 radial points at 0.85*R to be outside solid so coaxial counterbores report False
        return out_count == 4

    try:
        clf = BRepClass3d_SolidClassifier(shape)
        return _end_open(t_min - eps, clf) and _end_open(t_max + eps, clf)
    except (RuntimeError, ValueError):  # pragma: no cover - fallback to bbox boundary check
        diag = math.sqrt(
            bbox["length_mm"] ** 2 + bbox["width_mm"] ** 2 + bbox["height_mm"] ** 2
        )
        return (t_max - t_min) >= 0.05 * diag


def inspect_step_model(step_path: str, material: str = "C45") -> dict[str, Any]:
    """Inspect a 3D STEP/IGES CAD model and return exact mass properties and mechanical features."""
    shape = load_cad_shape(step_path)
    return inspect_shape(shape, source_path=str(Path(step_path)), material=material)


def inspect_shape(
    shape: TopoDS_Shape,
    source_path: str = "",
    material: str = "C45",
) -> dict[str, Any]:
    """Inspect an already-loaded OCCT TopoDS_Shape."""
    bbox = get_shape_bbox(shape)

    vol_props = GProp_GProps()
    BRepGProp.VolumeProperties_s(shape, vol_props)
    volume_mm3 = abs(float(vol_props.Mass()))

    surf_props = GProp_GProps()
    BRepGProp.SurfaceProperties_s(shape, surf_props)
    surface_area_mm2 = abs(float(surf_props.Mass()))

    mat_name, density_g_cm3, warnings = _resolve_material_density(material)
    # 1 mm^3 = 1e-3 cm^3; mass_g = volume_mm3 * 1e-3 * density; mass_kg = mass_g * 1e-3
    mass_kg = volume_mm3 * density_g_cm3 * 1e-6

    solid_count = 0
    s_exp = TopExp_Explorer(shape, TopAbs_SOLID)
    while s_exp.More():
        solid_count += 1
        s_exp.Next()

    # Collect raw cylindrical, conical, and planar face records
    raw_cyls: list[dict[str, Any]] = []
    raw_cones: list[dict[str, Any]] = []
    raw_planes: list[dict[str, Any]] = []
    face_count = 0

    f_exp = TopExp_Explorer(shape, TopAbs_FACE)
    while f_exp.More():
        face = _to_face(f_exp.Current())
        face_count += 1
        surf = BRepAdaptor_Surface(face, True)
        stype = surf.GetType()

        if stype == GeomAbs_Cylinder:
            cyl = surf.Cylinder()
            radius = float(cyl.Radius())
            ax = cyl.Axis()
            loc_p = ax.Location()
            dir_d = ax.Direction()
            loc = (float(loc_p.X()), float(loc_p.Y()), float(loc_p.Z()))
            raw_dir = (float(dir_d.X()), float(dir_d.Y()), float(dir_d.Z()))
            canon_dir = _canonical_unit_vec(*raw_dir)
            sign = 1.0 if _dot(raw_dir, canon_dir) >= 0 else -1.0

            u1, u2 = float(surf.FirstUParameter()), float(surf.LastUParameter())
            v1, v2 = float(surf.FirstVParameter()), float(surf.LastVParameter())
            u_mid = 0.5 * (u1 + u2)
            v_mid = 0.5 * (v1 + v2)

            # Determine inward (hole/concave) vs outward (shaft/convex) normal
            props = BRepLProp_SLProps(surf, u_mid, v_mid, 1, 1e-6)
            if props.IsNormalDefined():
                n = props.Normal()
                if face.Orientation() == TopAbs_REVERSED:
                    n.Reverse()
                p_mid = props.Value()
                pv = gp_Vec(loc_p, p_mid)
                axial_proj = pv.Dot(gp_Vec(dir_d))
                rad_vec = gp_Vec(
                    pv.X() - axial_proj * dir_d.X(),
                    pv.Y() - axial_proj * dir_d.Y(),
                    pv.Z() - axial_proj * dir_d.Z(),
                )
                is_internal = rad_vec.Dot(gp_Vec(n)) < 0.0
            else:  # pragma: no cover
                is_internal = face.Orientation() == TopAbs_REVERSED

            # Compute axial projection along canon_dir
            t_loc = _dot(loc, canon_dir)
            t1 = t_loc + sign * v1
            t2 = t_loc + sign * v2
            t_min, t_max = (t1, t2) if t1 <= t2 else (t2, t1)

            # Map local U angle into a consistent reference frame around canon_dir
            p_u1 = surf.Value(u1, v_mid)
            p_u2 = surf.Value(u2, v_mid)
            p_um = surf.Value(u_mid, v_mid)
            # Pick deterministic reference basis perpendicular to canon_dir
            ref = (1.0, 0.0, 0.0) if abs(canon_dir[0]) < 0.9 else (0.0, 1.0, 0.0)
            bx = (
                ref[1] * canon_dir[2] - ref[2] * canon_dir[1],
                ref[2] * canon_dir[0] - ref[0] * canon_dir[2],
                ref[0] * canon_dir[1] - ref[1] * canon_dir[0],
            )
            bx_mag = math.sqrt(_dot(bx, bx))
            bx = (bx[0] / bx_mag, bx[1] / bx_mag, bx[2] / bx_mag)
            by = (
                canon_dir[1] * bx[2] - canon_dir[2] * bx[1],
                canon_dir[2] * bx[0] - canon_dir[0] * bx[2],
                canon_dir[0] * bx[1] - canon_dir[1] * bx[0],
            )

            def _angle_of(
                pt: gp_Pnt,
                origin: tuple[float, float, float] = loc,
                axis_x: tuple[float, float, float] = bx,
                axis_y: tuple[float, float, float] = by,
            ) -> float:
                dv = _sub((float(pt.X()), float(pt.Y()), float(pt.Z())), origin)
                return math.atan2(_dot(dv, axis_y), _dot(dv, axis_x)) % (2.0 * math.pi)

            raw_span = abs(u2 - u1)
            if raw_span >= 2.0 * math.pi - 1e-4:
                ang_interval = (0.0, 2.0 * math.pi)
            else:
                a1 = _angle_of(p_u1)
                am = _angle_of(p_um)
                a2 = _angle_of(p_u2)
                ccw_span = (a2 - a1) % (2.0 * math.pi)
                ccw_mid = (am - a1) % (2.0 * math.pi)
                if ccw_mid <= ccw_span + 1e-3:
                    ang_interval = (a1, a1 + ccw_span)
                else:
                    cw_span = (a1 - a2) % (2.0 * math.pi)
                    ang_interval = (a2, a2 + cw_span)

            raw_cyls.append(
                {
                    "radius": radius,
                    "is_internal": is_internal,
                    "axis": canon_dir,
                    "origin_perp": _perp_origin(loc, canon_dir),
                    "t_min": t_min,
                    "t_max": t_max,
                    "ang_interval": ang_interval,
                }
            )

        elif stype == GeomAbs_Cone:
            cone = surf.Cone()
            ax = cone.Axis()
            loc_p = ax.Location()
            dir_d = ax.Direction()
            loc = (float(loc_p.X()), float(loc_p.Y()), float(loc_p.Z()))
            raw_dir = (float(dir_d.X()), float(dir_d.Y()), float(dir_d.Z()))
            canon_dir = _canonical_unit_vec(*raw_dir)

            u1, u2 = float(surf.FirstUParameter()), float(surf.LastUParameter())
            v1, v2 = float(surf.FirstVParameter()), float(surf.LastVParameter())
            u_mid = 0.5 * (u1 + u2)
            v_mid = 0.5 * (v1 + v2)

            p1 = surf.Value(u_mid, v1)
            p2 = surf.Value(u_mid, v2)
            pt1 = (float(p1.X()), float(p1.Y()), float(p1.Z()))
            pt2 = (float(p2.X()), float(p2.Y()), float(p2.Z()))
            r1 = _point_line_distance(pt1, loc, canon_dir)
            r2 = _point_line_distance(pt2, loc, canon_dir)
            t1 = _dot(pt1, canon_dir)
            t2 = _dot(pt2, canon_dir)
            t_min, t_max = (t1, t2) if t1 <= t2 else (t2, t1)

            props = BRepLProp_SLProps(surf, u_mid, v_mid, 1, 1e-6)
            is_internal = False
            if props.IsNormalDefined():
                n = props.Normal()
                if face.Orientation() == TopAbs_REVERSED:
                    n.Reverse()
                p_mid = props.Value()
                pv = gp_Vec(loc_p, p_mid)
                axial_proj = pv.Dot(gp_Vec(dir_d))
                rad_vec = gp_Vec(
                    pv.X() - axial_proj * dir_d.X(),
                    pv.Y() - axial_proj * dir_d.Y(),
                    pv.Z() - axial_proj * dir_d.Z(),
                )
                is_internal = rad_vec.Dot(gp_Vec(n)) < 0.0

            raw_cones.append(
                {
                    "is_internal": is_internal,
                    "axis": canon_dir,
                    "origin_perp": _perp_origin(loc, canon_dir),
                    "t_min": t_min,
                    "t_max": t_max,
                    "r_max": max(r1, r2),
                    "r_min": min(r1, r2),
                    "half_angle_deg": abs(math.degrees(float(cone.SemiAngle()))),
                }
            )

        elif stype == GeomAbs_Plane:
            pln = surf.Plane()
            ax_dir = pln.Axis().Direction()
            nx, ny, nz = float(ax_dir.X()), float(ax_dir.Y()), float(ax_dir.Z())
            if face.Orientation() == TopAbs_REVERSED:
                nx, ny, nz = -nx, -ny, -nz
            mag = math.sqrt(nx * nx + ny * ny + nz * nz)
            if mag > 1e-12:
                nx, ny, nz = nx / mag, ny / mag, nz / mag

            fgp = GProp_GProps()
            BRepGProp.SurfaceProperties_s(face, fgp)
            area = abs(float(fgp.Mass()))
            com = fgp.CentreOfMass()
            center = (float(com.X()), float(com.Y()), float(com.Z()))
            offset = _dot((nx, ny, nz), center)
            raw_planes.append(
                {
                    "area_mm2": area,
                    "normal": (nx, ny, nz),
                    "center_mm": center,
                    "offset": offset,
                }
            )

        f_exp.Next()

    # Merge coaxial split cylindrical faces (e.g. two 180-deg half-cylinders from SolidWorks STEP)
    cyl_groups: list[dict[str, Any]] = []
    for rec in raw_cyls:
        matched = None
        for grp in cyl_groups:
            if grp["is_internal"] != rec["is_internal"]:
                continue
            if abs(grp["radius"] - rec["radius"]) > 1e-2:
                continue
            if abs(_dot(grp["axis"], rec["axis"])) < 0.999:
                continue
            dist = _point_line_distance(rec["origin_perp"], grp["origin_perp"], grp["axis"])
            if dist > 1e-2:
                continue
            # Check overlapping or touching axial ranges
            if rec["t_min"] <= grp["t_max"] + 1e-2 and rec["t_max"] >= grp["t_min"] - 1e-2:
                matched = grp
                break
        if matched is None:
            cyl_groups.append(
                {
                    "radius": rec["radius"],
                    "is_internal": rec["is_internal"],
                    "axis": rec["axis"],
                    "origin_perp": rec["origin_perp"],
                    "t_min": rec["t_min"],
                    "t_max": rec["t_max"],
                    "ang_intervals": [rec["ang_interval"]],
                }
            )
        else:
            matched["t_min"] = min(matched["t_min"], rec["t_min"])
            matched["t_max"] = max(matched["t_max"], rec["t_max"])
            matched["ang_intervals"].append(rec["ang_interval"])

    holes: list[dict[str, Any]] = []
    cylinders: list[dict[str, Any]] = []
    fillets: list[dict[str, Any]] = []

    for grp in cyl_groups:
        span_rad = _merge_angular_intervals(grp["ang_intervals"])
        span_deg = round(math.degrees(span_rad), 2)
        t_mid = 0.5 * (grp["t_min"] + grp["t_max"])
        length_mm = round(max(0.0, grp["t_max"] - grp["t_min"]), 4)
        origin_p = grp["origin_perp"]
        axis = grp["axis"]
        center = (
            round(origin_p[0] + t_mid * axis[0], 4),
            round(origin_p[1] + t_mid * axis[1], 4),
            round(origin_p[2] + t_mid * axis[2], 4),
        )
        axis_rounded = [round(axis[0], 4), round(axis[1], 4), round(axis[2], 4)]

        if span_deg < 179.0:
            fillets.append(
                {
                    "radius_mm": round(grp["radius"], 4),
                    "length_mm": length_mm,
                    "angular_span_deg": span_deg,
                    "is_concave": grp["is_internal"],
                    "axis": axis_rounded,
                    "center_mm": list(center),
                }
            )
        else:
            is_full = span_deg >= 359.0
            feat: dict[str, Any] = {
                "diameter_mm": round(2.0 * grp["radius"], 4),
                "radius_mm": round(grp["radius"], 4),
                "length_mm": length_mm,
                "angular_span_deg": span_deg,
                "is_full_circle": is_full,
                "axis": axis_rounded,
                "center_mm": list(center),
            }
            if grp["is_internal"]:
                feat["is_through_approx"] = _is_through_hole_approx(
                    shape, origin_p, axis, grp["radius"], grp["t_min"], grp["t_max"], bbox
                )
                holes.append(feat)
            else:
                cylinders.append(feat)

    # Sort deterministically
    holes.sort(key=lambda h: (-h["diameter_mm"], h["center_mm"]))
    cylinders.sort(key=lambda c: (-c["diameter_mm"], c["center_mm"]))
    fillets.sort(key=lambda fl: (-fl["radius_mm"], fl["center_mm"]))

    # Merge coaxial cones
    cone_groups: list[dict[str, Any]] = []
    for rec in raw_cones:
        matched = None
        for grp in cone_groups:
            if grp["is_internal"] != rec["is_internal"]:
                continue
            if abs(_dot(grp["axis"], rec["axis"])) < 0.999:
                continue
            if abs(grp["half_angle_deg"] - rec["half_angle_deg"]) > 0.2:
                continue
            dist = _point_line_distance(rec["origin_perp"], grp["origin_perp"], grp["axis"])
            if dist > 1e-2:
                continue
            if rec["t_min"] <= grp["t_max"] + 1e-2 and rec["t_max"] >= grp["t_min"] - 1e-2:
                matched = grp
                break
        if matched is None:
            cone_groups.append(dict(rec))
        else:
            matched["t_min"] = min(matched["t_min"], rec["t_min"])
            matched["t_max"] = max(matched["t_max"], rec["t_max"])
            matched["r_max"] = max(matched["r_max"], rec["r_max"])
            matched["r_min"] = min(matched["r_min"], rec["r_min"])

    cones: list[dict[str, Any]] = []
    for grp in cone_groups:
        length_mm = round(max(0.0, grp["t_max"] - grp["t_min"]), 4)
        large_d = round(2.0 * grp["r_max"], 4)
        small_d = round(2.0 * grp["r_min"], 4)
        if length_mm <= 1e-3 or large_d <= small_d + 1e-4:
            continue
        taper_info = calc_taper(
            large_diameter_mm=large_d,
            small_diameter_mm=small_d,
            length_mm=length_mm,
        )
        t_mid = 0.5 * (grp["t_min"] + grp["t_max"])
        op = grp["origin_perp"]
        ax = grp["axis"]
        cones.append(
            {
                "large_diameter_mm": large_d,
                "small_diameter_mm": small_d,
                "length_mm": length_mm,
                "half_angle_deg": taper_info["half_angle_deg"],
                "included_angle_deg": taper_info["included_angle_deg"],
                "taper_ratio": taper_info["taper_ratio"],
                "taper_ratio_1_to_k": taper_info["taper_ratio_1_to_k"],
                "is_internal": grp["is_internal"],
                "axis": [round(ax[0], 4), round(ax[1], 4), round(ax[2], 4)],
                "center_mm": [
                    round(op[0] + t_mid * ax[0], 4),
                    round(op[1] + t_mid * ax[1], 4),
                    round(op[2] + t_mid * ax[2], 4),
                ],
            }
        )
    cones.sort(key=lambda c: (-c["large_diameter_mm"], -c["length_mm"]))

    # Merge coplanar faces with matching outward normal for datum candidates
    plane_groups: list[dict[str, Any]] = []
    for rec in raw_planes:
        matched = None
        for grp in plane_groups:
            if _dot(grp["normal"], rec["normal"]) > 0.999 and abs(grp["offset"] - rec["offset"]) < 1e-2:
                matched = grp
                break
        if matched is None:
            plane_groups.append(
                {
                    "area_mm2": rec["area_mm2"],
                    "normal": rec["normal"],
                    "weighted_center": (
                        rec["center_mm"][0] * rec["area_mm2"],
                        rec["center_mm"][1] * rec["area_mm2"],
                        rec["center_mm"][2] * rec["area_mm2"],
                    ),
                    "offset": rec["offset"],
                }
            )
        else:
            matched["area_mm2"] += rec["area_mm2"]
            wc = matched["weighted_center"]
            matched["weighted_center"] = (
                wc[0] + rec["center_mm"][0] * rec["area_mm2"],
                wc[1] + rec["center_mm"][1] * rec["area_mm2"],
                wc[2] + rec["center_mm"][2] * rec["area_mm2"],
            )

    plane_groups.sort(key=lambda p: -p["area_mm2"])

    datum_a_normal: tuple[float, float, float] | None = None
    datum_b_normal: tuple[float, float, float] | None = None
    datum_c_assigned = False
    datum_candidates: list[dict[str, Any]] = []

    for grp in plane_groups[:8]:
        n = grp["normal"]
        area = grp["area_mm2"]
        wc = grp["weighted_center"]
        c_pt = (wc[0] / area, wc[1] / area, wc[2] / area) if area > 1e-9 else (0.0, 0.0, 0.0)
        suggested: str | None = None
        if datum_a_normal is None:
            suggested = "A"
            datum_a_normal = n
        elif datum_b_normal is None and abs(_dot(datum_a_normal, n)) < 0.05:
            suggested = "B"
            datum_b_normal = n
        elif (
            not datum_c_assigned
            and datum_b_normal is not None
            and abs(_dot(datum_a_normal, n)) < 0.05
            and abs(_dot(datum_b_normal, n)) < 0.05
        ):
            suggested = "C"
            datum_c_assigned = True

        datum_candidates.append(
            {
                "suggested_datum": suggested,
                "area_mm2": round(area, 2),
                "normal": [round(n[0], 4), round(n[1], 4), round(n[2], 4)],
                "center_mm": [round(c_pt[0], 4), round(c_pt[1], 4), round(c_pt[2], 4)],
                "plane_offset_mm": round(grp["offset"], 4),
            }
        )

    return {
        "source_path": source_path,
        "material": mat_name,
        "density_g_cm3": density_g_cm3,
        "solid_count": solid_count,
        "face_count": face_count,
        "bounding_box": bbox,
        "volume_mm3": round(volume_mm3, 3),
        "surface_area_mm2": round(surface_area_mm2, 3),
        "mass_kg": round(mass_kg, 4),
        "holes": holes,
        "cylinders": cylinders,
        "fillets": fillets,
        "cones": cones,
        "datum_candidates": datum_candidates,
        "warnings": warnings,
    }
