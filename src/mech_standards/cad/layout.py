"""TCVN / ISO GPS & ASME Y14.5-2018 2D engineering drawing layout and deterministic annotation engine."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from mech_standards.cad.projector import (
    Arc2D,
    Circle2D,
    Line2D,
    Polyline2D,
    Primitive2D,
    ProjectedView,
)
from mech_standards.engine import (
    lookup_general_tolerance,
    lookup_surface_texture,
    lookup_tolerance_zone,
    verify_gdt_frame,
)

# TCVN 7285:2003 (ISO 5457) sheet templates in mm
SHEET_TEMPLATES: dict[str, dict[str, float]] = {
    "A3": {
        "width_mm": 420.0,
        "height_mm": 297.0,
        "margin_left_mm": 20.0,
        "margin_top_mm": 10.0,
        "margin_right_mm": 10.0,
        "margin_bottom_mm": 10.0,
    },
    "A4": {
        "width_mm": 297.0,
        "height_mm": 210.0,
        "margin_left_mm": 20.0,
        "margin_top_mm": 10.0,
        "margin_right_mm": 10.0,
        "margin_bottom_mm": 10.0,
    },
}

# TCVN 7286:2003 (ISO 5455) standard engineering drawing scales (largest to smallest)
STANDARD_SCALES: tuple[tuple[str, float], ...] = (
    ("10:1", 10.0),
    ("5:1", 5.0),
    ("2:1", 2.0),
    ("1:1", 1.0),
    ("1:2", 0.5),
    ("1:5", 0.2),
    ("1:10", 0.1),
    ("1:20", 0.05),
    ("1:50", 0.02),
    ("1:100", 0.01),
)


@dataclass(frozen=True)
class Rect2D:
    x_min: float
    y_min: float
    x_max: float
    y_max: float

    @property
    def width(self) -> float:
        return self.x_max - self.x_min

    @property
    def height(self) -> float:
        return self.y_max - self.y_min

    def overlaps(self, other: Rect2D, clearance: float = 0.0) -> bool:
        return not (
            self.x_max + clearance <= other.x_min
            or other.x_max + clearance <= self.x_min
            or self.y_max + clearance <= other.y_min
            or other.y_max + clearance <= self.y_min
        )

    def inside(self, container: Rect2D) -> bool:
        return (
            self.x_min >= container.x_min - 1e-6
            and self.x_max <= container.x_max + 1e-6
            and self.y_min >= container.y_min - 1e-6
            and self.y_max <= container.y_max + 1e-6
        )

    def to_dict(self) -> dict[str, float]:
        return {
            "x_min": round(self.x_min, 2),
            "y_min": round(self.y_min, 2),
            "x_max": round(self.x_max, 2),
            "y_max": round(self.y_max, 2),
        }


@dataclass(frozen=True)
class SheetLine:
    x1: float
    y1: float
    x2: float
    y2: float
    layer: str
    lineweight_mm: float = 0.25


@dataclass(frozen=True)
class SheetCircle:
    cx: float
    cy: float
    r: float
    layer: str
    lineweight_mm: float = 0.50


@dataclass(frozen=True)
class SheetArc:
    cx: float
    cy: float
    r: float
    start_deg: float
    end_deg: float
    layer: str
    lineweight_mm: float = 0.50


@dataclass(frozen=True)
class SheetPolyline:
    points: tuple[tuple[float, float], ...]
    layer: str
    lineweight_mm: float = 0.50
    closed: bool = False


@dataclass(frozen=True)
class SheetPolygon:
    points: tuple[tuple[float, float], ...]
    layer: str
    filled: bool = True


@dataclass(frozen=True)
class SheetText:
    x: float
    y: float
    text: str
    height_mm: float
    layer: str = "TEXT"
    align: str = "left"  # left | center | right
    valign: str = "bottom"  # bottom | middle | top
    rotation_deg: float = 0.0
    bold: bool = False


@dataclass
class DrawingSheet:
    """Complete vector engineering drawing sheet in physical millimeters (origin bottom-left)."""

    sheet_size: str
    width_mm: float
    height_mm: float
    system: str
    scale_label: str
    scale_factor: float
    title: str
    drawing_no: str
    material: str
    lines: list[SheetLine] = field(default_factory=list)
    circles: list[SheetCircle] = field(default_factory=list)
    arcs: list[SheetArc] = field(default_factory=list)
    polylines: list[SheetPolyline] = field(default_factory=list)
    polygons: list[SheetPolygon] = field(default_factory=list)
    texts: list[SheetText] = field(default_factory=list)
    view_boxes: dict[str, Rect2D] = field(default_factory=dict)
    reserved_boxes: dict[str, Rect2D] = field(default_factory=dict)
    gdt_frame_boxes: list[Rect2D] = field(default_factory=list)
    datum_boxes: list[Rect2D] = field(default_factory=list)
    leader_shelf_boxes: list[Rect2D] = field(default_factory=list)
    standards_summary: dict[str, Any] = field(default_factory=dict)
    technical_notes: list[str] = field(default_factory=list)


def _fmt_num(val: float, decimals: int = 2) -> str:
    """Format engineering dimension cleanly without trailing zeros."""
    r = round(val, decimals)
    if abs(r - round(r)) < 1e-4:
        return str(round(r))
    return f"{r:.{decimals}f}".rstrip("0").rstrip(".")


def _fmt_tol_mm(val_mm: float) -> str:
    if abs(val_mm) < 1e-6:
        return "0"
    sign = "+" if val_mm > 0 else "-"
    return f"{sign}{abs(val_mm):.3f}".rstrip("0").rstrip(".")


def parse_scale(scale: str) -> tuple[str, float]:
    """Parse an explicit drawing scale such as '1:1', '1:2', '2:1'."""
    s = scale.strip()
    for label, factor in STANDARD_SCALES:
        if s == label:
            return label, factor
    if ":" in s:
        parts = s.split(":", 1)
        try:
            num = float(parts[0])
            den = float(parts[1])
        except ValueError as exc:
            raise ValueError(f"Invalid scale '{scale}'. Use 'auto' or 'N:M' (e.g. '1:1', '1:2', '2:1').") from exc
        if num <= 0 or den <= 0:
            raise ValueError(f"Scale ratio values must be > 0, got '{scale}'.")
        return f"{_fmt_num(num)}:{_fmt_num(den)}", num / den
    raise ValueError(f"Invalid scale '{scale}'. Use 'auto' or a TCVN 7286 standard scale like '1:1', '1:2', '2:1'.")


def _normalize_feature_tolerances(
    feature_tolerances: list[dict[str, Any]] | dict[str, str] | None,
) -> list[dict[str, Any]]:
    """Resolve optional feature tolerances deterministically via `engine.lookup_tolerance_zone`."""
    if not feature_tolerances:
        return []
    pairs: list[tuple[float, str]] = []
    if isinstance(feature_tolerances, dict):
        for k, v in feature_tolerances.items():
            try:
                diam = float(k)
            except (TypeError, ValueError) as exc:
                raise ValueError(f"Invalid diameter key '{k}' in feature_tolerances.") from exc
            pairs.append((diam, str(v).strip()))
    elif isinstance(feature_tolerances, list):
        for item in feature_tolerances:
            if not isinstance(item, dict) or "diameter_mm" not in item or "zone" not in item:
                raise ValueError(
                    "Each entry in feature_tolerances must be a dict with 'diameter_mm' and 'zone' keys."
                )
            pairs.append((float(item["diameter_mm"]), str(item["zone"]).strip()))
    else:
        raise TypeError("feature_tolerances must be a list of {'diameter_mm', 'zone'} dicts or a dict.")

    resolved: list[dict[str, Any]] = []
    for diam, zone in pairs:
        tz = lookup_tolerance_zone(nominal_mm=diam, zone=zone)
        up_s = _fmt_tol_mm(tz["upper_mm"])
        lo_s = _fmt_tol_mm(tz["lower_mm"])
        resolved.append(
            {
                "diameter_mm": diam,
                "zone": tz["zone"],
                "feature_type": tz["feature_type"],
                "upper_mm": tz["upper_mm"],
                "lower_mm": tz["lower_mm"],
                "upper_um": tz["upper_um"],
                "lower_um": tz["lower_um"],
                "display_suffix": f"{tz['zone']} ({up_s} / {lo_s})",
                "raw": tz,
            }
        )
    return resolved


def _validate_gdt_callouts(
    gdt_callouts: list[dict[str, Any]] | None,
    system: str,
) -> list[dict[str, Any]]:
    """Deterministically validate all GD&T callouts via `engine.verify_gdt_frame`; reject invalid frames."""
    if not gdt_callouts:
        return []
    verified: list[dict[str, Any]] = []
    for idx, item in enumerate(gdt_callouts):
        if not isinstance(item, dict):
            raise TypeError(f"GD&T callout at index {idx} must be a dict.")
        if "characteristic" not in item or "tolerance_mm" not in item:
            raise ValueError(
                f"GD&T callout at index {idx} requires 'characteristic' and 'tolerance_mm' keys."
            )
        res = verify_gdt_frame(
            characteristic=str(item["characteristic"]),
            tolerance_mm=float(item["tolerance_mm"]),
            system=system,
            datums=item.get("datums"),
            diameter_zone=bool(item.get("diameter_zone", False)),
            material_modifier=item.get("material_modifier"),
            applied_to=str(item.get("applied_to", "feature_of_size")),
            extra_modifiers=item.get("extra_modifiers"),
        )
        if not res["valid"]:
            err_msg = "; ".join(res["errors"])
            raise ValueError(
                f"Invalid GD&T callout #{idx + 1} ('{item['characteristic']}' under {system}): {err_msg}"
            )
        verified.append(
            {
                "verified": res,
                "target": item.get("target"),
            }
        )
    return verified


def _add_rect_outline(
    sheet: DrawingSheet,
    rect: Rect2D,
    layer: str,
    lw: float,
) -> None:
    sheet.lines.extend(
        [
            SheetLine(rect.x_min, rect.y_min, rect.x_max, rect.y_min, layer, lw),
            SheetLine(rect.x_max, rect.y_min, rect.x_max, rect.y_max, layer, lw),
            SheetLine(rect.x_max, rect.y_max, rect.x_min, rect.y_max, layer, lw),
            SheetLine(rect.x_min, rect.y_max, rect.x_min, rect.y_min, layer, lw),
        ]
    )


def _add_arrowhead(
    sheet: DrawingSheet,
    tip_x: float,
    tip_y: float,
    dir_x: float,
    dir_y: float,
    length: float = 3.0,
    half_width: float = 0.75,
    layer: str = "DIM",
) -> None:
    """Add a TCVN 7583-1:2006 filled 30-degree arrowhead pointing along (dir_x, dir_y) with tip at (tip_x, tip_y)."""
    mag = math.hypot(dir_x, dir_y)
    if mag < 1e-9:
        return
    ux, uy = dir_x / mag, dir_y / mag
    px, py = -uy, ux
    bx = tip_x - length * ux
    by = tip_y - length * uy
    p1 = (tip_x, tip_y)
    p2 = (bx + half_width * px, by + half_width * py)
    p3 = (bx - half_width * px, by - half_width * py)
    sheet.polygons.append(SheetPolygon((p1, p2, p3), layer=layer, filled=True))


def _add_linear_dimension(
    sheet: DrawingSheet,
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    offset: float,
    label: str,
    orientation: str,
) -> Rect2D:
    """Render a clean TCVN 7583-1:2006 linear dimension and return its bounding Rect2D."""
    ext_gap = 1.5
    ext_over = 2.0
    layer = "DIM"
    text_h = 3.2
    if orientation == "horizontal":
        # offset > 0 places dim ABOVE, offset < 0 places dim BELOW
        sgn = 1.0 if offset >= 0 else -1.0
        dy = y1 + offset
        sheet.lines.append(SheetLine(x1, y1 + sgn * ext_gap, x1, dy + sgn * ext_over, layer, 0.25))
        sheet.lines.append(SheetLine(x2, y2 + sgn * ext_gap, x2, dy + sgn * ext_over, layer, 0.25))
        sheet.lines.append(SheetLine(x1, dy, x2, dy, layer, 0.25))
        xa, xb = (x1, x2) if x1 <= x2 else (x2, x1)
        _add_arrowhead(sheet, xa, dy, -1.0, 0.0, layer=layer)
        _add_arrowhead(sheet, xb, dy, 1.0, 0.0, layer=layer)
        if offset >= 0:
            ty = dy + 1.0
            valign = "bottom"
            y_lo, y_hi = min(y1 + ext_gap, dy - 1.0), ty + text_h
        else:
            ty = dy - 1.0
            valign = "top"
            y_lo, y_hi = ty - text_h, max(y1 - ext_gap, dy + 1.0)
        sheet.texts.append(
            SheetText(
                x=0.5 * (xa + xb),
                y=ty,
                text=label,
                height_mm=text_h,
                layer="TEXT",
                align="center",
                valign=valign,
            )
        )
        return Rect2D(xa, y_lo, xb, y_hi)
    else:
        # vertical: offset < 0 places dim LEFT, offset > 0 places dim RIGHT
        sgn = 1.0 if offset >= 0 else -1.0
        dx = x1 + offset
        sheet.lines.append(SheetLine(x1 + sgn * ext_gap, y1, dx + sgn * ext_over, y1, layer, 0.25))
        sheet.lines.append(SheetLine(x2 + sgn * ext_gap, y2, dx + sgn * ext_over, y2, layer, 0.25))
        sheet.lines.append(SheetLine(dx, y1, dx, y2, layer, 0.25))
        ya, yb = (y1, y2) if y1 <= y2 else (y2, y1)
        _add_arrowhead(sheet, dx, ya, 0.0, -1.0, layer=layer)
        _add_arrowhead(sheet, dx, yb, 0.0, 1.0, layer=layer)
        tx = dx - 1.4
        sheet.texts.append(
            SheetText(
                x=tx,
                y=0.5 * (ya + yb),
                text=label,
                height_mm=text_h,
                layer="TEXT",
                align="center",
                valign="bottom",
                rotation_deg=90.0,
            )
        )
        x_lo = min(tx - text_h, dx + sgn * ext_over)
        x_hi = max(x1 + sgn * ext_gap, dx + 1.0)
        return Rect2D(x_lo, ya, x_hi, yb)


def _leader_shelf_rect(elbow_x: float, elbow_y: float, text: str, shelf_dir: float) -> tuple[float, Rect2D]:
    """Compute exact end_x and bounding rectangle of a leader horizontal shelf + text."""
    text_h = 2.6
    text_width = max(12.0, len(text) * 1.95 + 3.0)
    end_x = elbow_x + shelf_dir * text_width
    rect = Rect2D(
        min(elbow_x, end_x) - 0.5,
        elbow_y - 0.8,
        max(elbow_x, end_x) + 0.5,
        elbow_y + 0.9 + text_h + 0.6,
    )
    return end_x, rect


def _add_leader_callout(
    sheet: DrawingSheet,
    target_x: float,
    target_y: float,
    elbow_x: float,
    elbow_y: float,
    text: str,
    shelf_dir: float = 1.0,
    layer: str = "DIM",
) -> Rect2D:
    """Draw a leader line with filled arrowhead at target, oblique arm to elbow, and horizontal landing shelf."""
    end_x, shelf_rect = _leader_shelf_rect(elbow_x, elbow_y, text, shelf_dir)
    sheet.lines.append(SheetLine(target_x, target_y, elbow_x, elbow_y, layer, 0.25))
    sheet.lines.append(SheetLine(elbow_x, elbow_y, end_x, elbow_y, layer, 0.25))
    _add_arrowhead(
        sheet,
        target_x,
        target_y,
        target_x - elbow_x,
        target_y - elbow_y,
        length=2.8,
        half_width=0.7,
        layer=layer,
    )
    sheet.texts.append(
        SheetText(
            x=min(elbow_x, end_x) + 1.0,
            y=elbow_y + 0.9,
            text=text,
            height_mm=2.6,
            layer="TEXT",
            align="left",
            valign="bottom",
        )
    )
    sheet.leader_shelf_boxes.append(shelf_rect)
    return shelf_rect


def _draw_gdt_symbol_vector(
    sheet: DrawingSheet,
    characteristic: str,
    cx: float,
    cy: float,
    size: float,
) -> None:
    """Draw pure vector GD&T characteristic symbol centered at (cx, cy) so DXF/SVG/PDF need zero special fonts."""
    r = size * 0.36
    layer = "GDT"
    lw = 0.25
    if characteristic == "flatness":
        dx, dy = r * 1.1, r * 0.65
        skew = r * 0.45
        pts = (
            (cx - dx - skew * 0.5, cy - dy),
            (cx + dx - skew * 0.5, cy - dy),
            (cx + dx + skew * 0.5, cy + dy),
            (cx - dx + skew * 0.5, cy + dy),
        )
        sheet.polylines.append(SheetPolyline(pts, layer=layer, lineweight_mm=lw, closed=True))
    elif characteristic == "straightness":
        sheet.lines.append(SheetLine(cx - r * 1.2, cy, cx + r * 1.2, cy, layer, lw))
    elif characteristic == "circularity":
        sheet.circles.append(SheetCircle(cx, cy, r, layer, lw))
    elif characteristic == "cylindricity":
        sheet.circles.append(SheetCircle(cx, cy, r * 0.72, layer, lw))
        sheet.lines.append(SheetLine(cx - r * 1.15, cy - r * 0.85, cx - r * 0.45, cy + r * 0.85, layer, lw))
        sheet.lines.append(SheetLine(cx + r * 0.45, cy - r * 0.85, cx + r * 1.15, cy + r * 0.85, layer, lw))
    elif characteristic == "perpendicularity":
        sheet.lines.append(SheetLine(cx - r, cy - r * 0.85, cx + r, cy - r * 0.85, layer, lw))
        sheet.lines.append(SheetLine(cx, cy - r * 0.85, cx, cy + r * 0.95, layer, lw))
    elif characteristic == "parallelism":
        sheet.lines.append(SheetLine(cx - r * 0.8, cy - r * 0.85, cx - r * 0.1, cy + r * 0.85, layer, lw))
        sheet.lines.append(SheetLine(cx + r * 0.1, cy - r * 0.85, cx + r * 0.8, cy + r * 0.85, layer, lw))
    elif characteristic == "angularity":
        sheet.lines.append(SheetLine(cx - r, cy - r * 0.7, cx + r, cy - r * 0.7, layer, lw))
        sheet.lines.append(SheetLine(cx - r, cy - r * 0.7, cx + r * 0.85, cy + r * 0.85, layer, lw))
    elif characteristic == "position":
        sheet.circles.append(SheetCircle(cx, cy, r * 0.72, layer, lw))
        sheet.lines.append(SheetLine(cx - r * 1.15, cy, cx + r * 1.15, cy, layer, lw))
        sheet.lines.append(SheetLine(cx, cy - r * 1.15, cx, cy + r * 1.15, layer, lw))
    elif characteristic == "concentricity":
        sheet.circles.append(SheetCircle(cx, cy, r, layer, lw))
        sheet.circles.append(SheetCircle(cx, cy, r * 0.5, layer, lw))
    elif characteristic == "symmetry":
        sheet.lines.append(SheetLine(cx - r * 1.1, cy, cx + r * 1.1, cy, layer, lw))
        sheet.lines.append(SheetLine(cx - r * 0.75, cy + r * 0.65, cx + r * 0.75, cy + r * 0.65, layer, lw))
        sheet.lines.append(SheetLine(cx - r * 0.75, cy - r * 0.65, cx + r * 0.75, cy - r * 0.65, layer, lw))
    elif characteristic == "circular_runout":
        sheet.lines.append(SheetLine(cx - r * 0.8, cy - r * 0.8, cx + r * 0.8, cy + r * 0.8, layer, lw))
        _add_arrowhead(sheet, cx + r * 0.8, cy + r * 0.8, 1.0, 1.0, length=1.6, half_width=0.45, layer=layer)
    elif characteristic == "total_runout":
        sheet.lines.append(SheetLine(cx - r * 1.05, cy - r * 0.8, cx + r * 0.95, cy - r * 0.8, layer, lw))
        sheet.lines.append(SheetLine(cx - r * 0.75, cy - r * 0.8, cx + r * 0.15, cy + r * 0.8, layer, lw))
        sheet.lines.append(SheetLine(cx + r * 0.05, cy - r * 0.8, cx + r * 0.95, cy + r * 0.8, layer, lw))
        _add_arrowhead(sheet, cx + r * 0.15, cy + r * 0.8, 0.9, 1.6, length=1.4, half_width=0.4, layer=layer)
        _add_arrowhead(sheet, cx + r * 0.95, cy + r * 0.8, 0.9, 1.6, length=1.4, half_width=0.4, layer=layer)
    elif characteristic == "profile_of_a_line":
        sheet.arcs.append(SheetArc(cx, cy - r * 0.35, r * 0.95, 0.0, 180.0, layer, lw))
    elif characteristic == "profile_of_a_surface":
        sheet.arcs.append(SheetArc(cx, cy - r * 0.4, r * 0.95, 0.0, 180.0, layer, lw))
        sheet.lines.append(SheetLine(cx - r * 0.95, cy - r * 0.4, cx + r * 0.95, cy - r * 0.4, layer, lw))
    else:
        sheet.texts.append(
            SheetText(cx, cy, characteristic[:2].upper(), 2.6, layer="GDT", align="center", valign="middle")
        )


_GDT_BOX_H = 6.5


def _measure_gdt_frame_width(gdt_result: dict[str, Any]) -> float:
    """Compute exact width (mm) of a rendered GD&T feature control frame."""
    sym_w = _GDT_BOX_H
    tol_prefix = "Ø" if gdt_result["diameter_zone"] else ""
    tol_str = f"{tol_prefix}{_fmt_num(gdt_result['tolerance_mm'], 3)}"
    mods = list(gdt_result.get("material_modifiers", [])) + list(gdt_result.get("extra_modifiers", []))
    mod_count = len(mods)
    tol_w = max(12.0, len(tol_str) * 2.1 + 3.0 + mod_count * 4.2)
    datum_w = 6.0 * len(gdt_result.get("datums", []))
    return sym_w + tol_w + datum_w


def _draw_gdt_frame(
    sheet: DrawingSheet,
    x: float,
    y: float,
    gdt_result: dict[str, Any],
) -> Rect2D:
    """Draw a vector GD&T feature control frame anchored at bottom-left (x, y) and return its bounding rect."""
    box_h = _GDT_BOX_H
    sym_w = _GDT_BOX_H
    tol_prefix = "Ø" if gdt_result["diameter_zone"] else ""
    tol_str = f"{tol_prefix}{_fmt_num(gdt_result['tolerance_mm'], 3)}"
    mods = list(gdt_result.get("material_modifiers", [])) + list(gdt_result.get("extra_modifiers", []))
    mod_count = len(mods)
    tol_w = max(12.0, len(tol_str) * 2.1 + 3.0 + mod_count * 4.2)

    cur_x = x
    # Compartment 1: Geometric characteristic symbol
    _add_rect_outline(sheet, Rect2D(cur_x, y, cur_x + sym_w, y + box_h), "GDT", 0.25)
    _draw_gdt_symbol_vector(sheet, gdt_result["characteristic"], cur_x + sym_w * 0.5, y + box_h * 0.5, box_h)
    cur_x += sym_w

    # Compartment 2: Tolerance value + optional vector circled modifiers (M, L, R, E, I...)
    _add_rect_outline(sheet, Rect2D(cur_x, y, cur_x + tol_w, y + box_h), "GDT", 0.25)
    text_x = cur_x + 1.5
    sheet.texts.append(
        SheetText(text_x, y + box_h * 0.5, tol_str, 2.7, layer="GDT", align="left", valign="middle")
    )
    mod_x = cur_x + tol_w - mod_count * 4.0 + 1.8
    for m_tok in mods:
        sheet.circles.append(SheetCircle(mod_x, y + box_h * 0.5, 1.65, "GDT", 0.22))
        sheet.texts.append(
            SheetText(mod_x, y + box_h * 0.5, m_tok, 2.0, layer="GDT", align="center", valign="middle")
        )
        mod_x += 4.0
    cur_x += tol_w

    # Datum compartments
    datum_w = 6.0
    for d_letter in gdt_result.get("datums", []):
        _add_rect_outline(sheet, Rect2D(cur_x, y, cur_x + datum_w, y + box_h), "GDT", 0.25)
        sheet.texts.append(
            SheetText(
                cur_x + datum_w * 0.5,
                y + box_h * 0.5,
                d_letter,
                2.8,
                layer="GDT",
                align="center",
                valign="middle",
                bold=True,
            )
        )
        cur_x += datum_w

    rect = Rect2D(x, y, cur_x, y + box_h)
    sheet.gdt_frame_boxes.append(rect)
    return rect


def _draw_datum_triangle(
    sheet: DrawingSheet,
    x: float,
    y: float,
    letter: str,
    side: str = "bottom",
) -> Rect2D:
    """Draw a TCVN 5906 / ISO 5459 filled datum triangle + stem + boxed datum letter and return its box Rect2D."""
    tri_h = 2.2
    tri_half_w = 1.8
    stem_len = 2.8
    box_s = 5.0
    layer = "GDT"
    if side == "bottom":
        pts = ((x, y), (x - tri_half_w, y - tri_h), (x + tri_half_w, y - tri_h))
        sheet.polygons.append(SheetPolygon(pts, layer=layer, filled=True))
        sheet.lines.append(SheetLine(x, y - tri_h, x, y - tri_h - stem_len, layer, 0.25))
        bx0, by0 = x - box_s * 0.5, y - tri_h - stem_len - box_s
    else:
        # left edge
        pts = ((x, y), (x - tri_h, y - tri_half_w), (x - tri_h, y + tri_half_w))
        sheet.polygons.append(SheetPolygon(pts, layer=layer, filled=True))
        sheet.lines.append(SheetLine(x - tri_h, y, x - tri_h - stem_len, y, layer, 0.25))
        bx0, by0 = x - tri_h - stem_len - box_s, y - box_s * 0.5

    box_rect = Rect2D(bx0, by0, bx0 + box_s, by0 + box_s)
    _add_rect_outline(sheet, box_rect, layer, 0.25)
    sheet.texts.append(
        SheetText(
            bx0 + box_s * 0.5,
            by0 + box_s * 0.5,
            letter,
            2.8,
            layer=layer,
            align="center",
            valign="middle",
            bold=True,
        )
    )
    sheet.datum_boxes.append(box_rect)
    return box_rect


def _draw_roughness_symbol(
    sheet: DrawingSheet,
    x: float,
    y: float,
    ra_um: float,
) -> None:
    """Draw general surface texture symbol in top-right corner per TCVN 5707:2007 / ISO 21920-1:2021."""
    layer = "TEXT"
    lw = 0.25
    # Closed machining-required check mark + horizontal bar
    sheet.lines.append(SheetLine(x, y + 4.0, x + 2.5, y, layer, lw))
    sheet.lines.append(SheetLine(x + 2.5, y, x + 7.5, y + 8.5, layer, lw))
    sheet.lines.append(SheetLine(x, y + 4.0, x + 4.8, y + 4.0, layer, lw))
    sheet.lines.append(SheetLine(x + 7.5, y + 8.5, x + 22.0, y + 8.5, layer, lw))
    sheet.texts.append(
        SheetText(x + 8.2, y + 4.8, f"Ra {_fmt_num(ra_um, 2)}", 2.8, layer="TEXT", align="left", valign="bottom")
    )
    # Parenthesized secondary symbol "( √ )"
    sheet.texts.append(SheetText(x + 24.5, y + 3.0, "(", 3.4, layer="TEXT", align="left", valign="bottom"))
    sheet.lines.append(SheetLine(x + 27.5, y + 4.0, x + 29.2, y + 1.0, layer, lw))
    sheet.lines.append(SheetLine(x + 29.2, y + 1.0, x + 32.5, y + 6.8, layer, lw))
    sheet.lines.append(SheetLine(x + 27.5, y + 4.0, x + 30.8, y + 4.0, layer, lw))
    sheet.texts.append(SheetText(x + 33.5, y + 3.0, ")", 3.4, layer="TEXT", align="left", valign="bottom"))


def _draw_projection_symbol(
    sheet: DrawingSheet,
    cx: float,
    cy: float,
    system: str,
) -> None:
    """Draw exact vector First-Angle (ISO Method E) or Third-Angle (ASME Method A) projection symbol."""
    layer = "TITLEBLOCK"
    lw = 0.25
    r_outer = 3.6
    r_inner = 1.8
    cone_len = 8.5

    if system == "ISO":
        # First-Angle: Truncated cone on LEFT, concentric circles on RIGHT
        cone_x0 = cx - 12.5
        cone_x1 = cone_x0 + cone_len
        circ_x = cx + 7.5
        # Cone small end on left, large end on right (looking from left)
        pts = (
            (cone_x0, cy - r_inner),
            (cone_x1, cy - r_outer),
            (cone_x1, cy + r_outer),
            (cone_x0, cy + r_inner),
        )
    else:
        # Third-Angle: Concentric circles on LEFT, truncated cone on RIGHT
        circ_x = cx - 8.5
        cone_x0 = cx + 2.0
        cone_x1 = cone_x0 + cone_len
        pts = (
            (cone_x0, cy - r_inner),
            (cone_x1, cy - r_outer),
            (cone_x1, cy + r_outer),
            (cone_x0, cy + r_inner),
        )

    sheet.polylines.append(SheetPolyline(pts, layer=layer, lineweight_mm=lw, closed=True))
    sheet.circles.append(SheetCircle(circ_x, cy, r_outer, layer, lw))
    sheet.circles.append(SheetCircle(circ_x, cy, r_inner, layer, lw))
    # Horizontal & vertical centerlines
    sheet.lines.append(SheetLine(cx - 14.5, cy, cx + 13.5, cy, "CENTER", 0.18))
    sheet.lines.append(SheetLine(circ_x, cy - r_outer - 1.5, circ_x, cy + r_outer + 1.5, "CENTER", 0.18))


def _draw_border_and_titleblock(
    sheet: DrawingSheet,
    border: Rect2D,
    tb_rect: Rect2D,
    mass_kg: float,
    general_tol_label: str,
) -> None:
    """Render TCVN 7285:2003 border, 4 centering marks, and TCVN 3821:2008 185x55 mm title block."""
    # Outer drawing border (0.50 mm)
    _add_rect_outline(sheet, border, "TITLEBLOCK", 0.50)

    # 4 Centering Marks (5 mm inward per ISO 5457 / TCVN 7285:2003)
    mid_x = 0.5 * (border.x_min + border.x_max)
    mid_y = 0.5 * (border.y_min + border.y_max)
    sheet.lines.extend(
        [
            SheetLine(mid_x, border.y_max, mid_x, border.y_max - 5.0, "TITLEBLOCK", 0.50),
            SheetLine(mid_x, border.y_min, mid_x, border.y_min + 5.0, "TITLEBLOCK", 0.50),
            SheetLine(border.x_min, mid_y, border.x_min + 5.0, mid_y, "TITLEBLOCK", 0.50),
            SheetLine(border.x_max, mid_y, border.x_max - 5.0, mid_y, "TITLEBLOCK", 0.50),
        ]
    )

    # TCVN 3821:2008 Title Block (185 x 55 mm at bottom-right)
    x0, y0 = tb_rect.x_min, tb_rect.y_min
    w, h = tb_rect.width, tb_rect.height  # 185 x 55
    _add_rect_outline(sheet, tb_rect, "TITLEBLOCK", 0.50)

    # Internal dividers
    # Vertical main split at x0 + 85
    split_x = x0 + 85.0
    sheet.lines.append(SheetLine(split_x, y0, split_x, y0 + h, "TITLEBLOCK", 0.50))
    # Horizontal splits at y0 + 18, y0 + 37 (and y0 + 9 on left)
    sheet.lines.append(SheetLine(x0, y0 + 18.0, x0 + w, y0 + 18.0, "TITLEBLOCK", 0.25))
    sheet.lines.append(SheetLine(x0, y0 + 37.0, x0 + w, y0 + 37.0, "TITLEBLOCK", 0.25))
    sheet.lines.append(SheetLine(x0, y0 + 9.0, split_x, y0 + 9.0, "TITLEBLOCK", 0.25))

    # Left bottom columns (Drawn / Date / Mass)
    sheet.lines.append(SheetLine(x0 + 32.0, y0, x0 + 32.0, y0 + 18.0, "TITLEBLOCK", 0.25))
    sheet.lines.append(SheetLine(x0 + 60.0, y0, x0 + 60.0, y0 + 18.0, "TITLEBLOCK", 0.25))

    # Right middle columns (Material | Scale | Sheet)
    sheet.lines.append(SheetLine(split_x + 42.0, y0 + 18.0, split_x + 42.0, y0 + 37.0, "TITLEBLOCK", 0.25))
    sheet.lines.append(SheetLine(split_x + 72.0, y0 + 18.0, split_x + 72.0, y0 + 37.0, "TITLEBLOCK", 0.25))

    # Right bottom columns (Drawing No. | Projection symbol)
    sheet.lines.append(SheetLine(split_x + 58.0, y0, split_x + 58.0, y0 + 18.0, "TITLEBLOCK", 0.25))

    # Left block text
    is_iso = sheet.system == "ISO"
    sys_label = "TCVN / ISO GPS" if is_iso else "ASME Y14.5-2018"
    today_str = date.today().strftime("%Y-%m-%d")

    sheet.texts.extend(
        [
            SheetText(x0 + 2.5, y0 + 51.0, "STANDARD SYSTEM:" if not is_iso else "HE TIEU CHUAN:", 2.0, "TEXT"),
            SheetText(x0 + 2.5, y0 + 41.0, f"mech-standards ({sys_label})", 3.0, "TEXT", bold=True),
            SheetText(x0 + 2.5, y0 + 32.5, "GENERAL TOLERANCE:" if not is_iso else "DUNG SAI CHUNG:", 2.0, "TEXT"),
            SheetText(x0 + 2.5, y0 + 22.5, general_tol_label, 2.8, "TEXT", bold=True),
            SheetText(x0 + 2.5, y0 + 12.0, "UNIT" if not is_iso else "DON VI", 2.0, "TEXT"),
            SheetText(x0 + 34.5, y0 + 12.0, "DATE" if not is_iso else "NGAY", 2.0, "TEXT"),
            SheetText(x0 + 62.5, y0 + 12.0, "MASS" if not is_iso else "KHOI LUONG", 2.0, "TEXT"),
            SheetText(x0 + 2.5, y0 + 2.5, "mm", 2.6, "TEXT", bold=True),
            SheetText(x0 + 34.5, y0 + 2.5, today_str, 2.3, "TEXT"),
            SheetText(x0 + 62.5, y0 + 2.5, f"{mass_kg:.3f} kg", 2.4, "TEXT"),
        ]
    )

    # Right block text
    sheet.texts.extend(
        [
            SheetText(split_x + 2.5, y0 + 51.0, "PART NAME:" if not is_iso else "TEN CHI TIET:", 2.0, "TEXT"),
            SheetText(
                split_x + 50.0,
                y0 + 41.0,
                sheet.title[:30],
                4.2,
                "TEXT",
                align="center",
                bold=True,
            ),
            SheetText(split_x + 2.5, y0 + 32.5, "MATERIAL:" if not is_iso else "VAT LIEU:", 2.0, "TEXT"),
            SheetText(split_x + 2.5, y0 + 22.5, sheet.material[:16], 3.0, "TEXT", bold=True),
            SheetText(split_x + 44.5, y0 + 32.5, "SCALE:" if not is_iso else "TY LE:", 2.0, "TEXT"),
            SheetText(split_x + 57.0, y0 + 22.5, sheet.scale_label, 3.2, "TEXT", align="center", bold=True),
            SheetText(split_x + 74.5, y0 + 32.5, "SHEET:" if not is_iso else "KHO / TO:", 2.0, "TEXT"),
            SheetText(split_x + 86.0, y0 + 22.5, f"{sheet.sheet_size} 1/1", 2.9, "TEXT", align="center", bold=True),
            SheetText(split_x + 2.5, y0 + 13.0, "DRAWING NO:" if not is_iso else "KY HIEU BAN VE:", 2.0, "TEXT"),
            SheetText(split_x + 2.5, y0 + 4.0, sheet.drawing_no[:22], 3.1, "TEXT", bold=True),
            SheetText(
                split_x + 79.0,
                y0 + 14.5,
                "FIRST-ANGLE (E)" if is_iso else "THIRD-ANGLE (A)",
                1.7,
                "TEXT",
                align="center",
            ),
        ]
    )

    # Vector Projection Symbol in bottom-right cell of Title Block
    _draw_projection_symbol(sheet, split_x + 79.0, y0 + 7.0, sheet.system)


def _clip_line_to_rect(
    x1: float, y1: float, x2: float, y2: float, rect: Rect2D
) -> tuple[float, float, float, float] | None:
    """Liang-Barsky line segment clipping against an axis-aligned rectangle."""
    dx = x2 - x1
    dy = y2 - y1
    t0, t1 = 0.0, 1.0
    for p, q in (
        (-dx, x1 - rect.x_min),
        (dx, rect.x_max - x1),
        (-dy, y1 - rect.y_min),
        (dy, rect.y_max - y1),
    ):
        if abs(p) < 1e-12:
            if q < 0:
                return None
        else:
            r = q / p
            if p < 0:
                if r > t1:
                    return None
                t0 = max(t0, r)
            else:
                if r < t0:
                    return None
                t1 = min(t1, r)
    if t0 > t1:
        return None
    return (x1 + t0 * dx, y1 + t0 * dy, x1 + t1 * dx, y1 + t1 * dy)


def _place_primitives_in_view(
    sheet: DrawingSheet,
    view: ProjectedView,
    ox: float,
    oy: float,
    scale: float,
    include_hidden: bool = True,
    include_centerlines: bool = True,
    clip_rect: Rect2D | None = None,
) -> None:
    """Transform projected primitives from model-mm into sheet-mm and append to sheet."""

    def _emit(prims: list[Primitive2D], layer: str, lw: float, do_clip: bool = False) -> None:
        for p in prims:
            if isinstance(p, Line2D):
                sx1 = ox + (p.x1 - view.x_min) * scale
                sy1 = oy + (p.y1 - view.y_min) * scale
                sx2 = ox + (p.x2 - view.x_min) * scale
                sy2 = oy + (p.y2 - view.y_min) * scale
                if do_clip and clip_rect is not None:
                    clipped = _clip_line_to_rect(sx1, sy1, sx2, sy2, clip_rect)
                    if clipped is None:
                        continue
                    sx1, sy1, sx2, sy2 = clipped
                sheet.lines.append(
                    SheetLine(sx1, sy1, sx2, sy2, layer=layer, lineweight_mm=lw)
                )
            elif isinstance(p, Circle2D):
                sheet.circles.append(
                    SheetCircle(
                        ox + (p.cx - view.x_min) * scale,
                        oy + (p.cy - view.y_min) * scale,
                        p.r * scale,
                        layer=layer,
                        lineweight_mm=lw,
                    )
                )
            elif isinstance(p, Arc2D):
                sheet.arcs.append(
                    SheetArc(
                        ox + (p.cx - view.x_min) * scale,
                        oy + (p.cy - view.y_min) * scale,
                        p.r * scale,
                        p.start_deg,
                        p.end_deg,
                        layer=layer,
                        lineweight_mm=lw,
                    )
                )
            elif isinstance(p, Polyline2D):
                pts = tuple(
                    (ox + (x - view.x_min) * scale, oy + (y - view.y_min) * scale) for x, y in p.points
                )
                sheet.polylines.append(SheetPolyline(pts, layer=layer, lineweight_mm=lw, closed=False))

    if include_centerlines:
        _emit(list(view.centerlines), layer="CENTER", lw=0.18, do_clip=True)
    if include_hidden:
        _emit(view.hidden, layer="HIDDEN", lw=0.25)
    _emit(view.visible, layer="OUTLINE", lw=0.50)


def _compute_ortho_placement(
    front: ProjectedView,
    top: ProjectedView,
    side: ProjectedView,
    scale: float,
    system: str,
    border: Rect2D,
    reserved: dict[str, Rect2D],
    gdt_headroom: float = 12.0,
    gdt_max_width: float = 0.0,
) -> dict[str, Rect2D] | None:
    """Attempt collision-free aligned placement of (front, top, side) at candidate `scale`."""
    fw, fh = front.width * scale, front.height * scale
    tw, th = top.width * scale, top.height * scale
    sw, sh = side.width * scale, side.height * scale

    dim_left = 22.0
    dim_top = 18.0
    dim_bottom = 21.0
    dim_right = 20.0
    gap_x = 26.0
    gap_y = 24.0
    side_top_pad = max(12.0, gdt_headroom)

    # Candidate x origin for Front & Top (strictly aligned horizontally)
    fx0 = border.x_min + dim_left
    sx0 = fx0 + fw + gap_x

    if system == "ISO":
        # First-Angle (Method E): Front TOP-LEFT, Side RIGHT of Front, Top BELOW Front
        fy1_max = border.y_max - max(dim_top, side_top_pad)
        fy0_min = border.y_min + dim_bottom + th + gap_y
        if fy0_min + fh > fy1_max:
            return None
        candidate_fy0s = [
            fy1_max - fh,
            0.5 * ((fy1_max - fh) + fy0_min),
            fy0_min,
        ]
        for fy0 in candidate_fy0s:
            front_box = Rect2D(fx0, fy0, fx0 + fw, fy0 + fh)
            side_box = Rect2D(sx0, fy0, sx0 + sw, fy0 + sh)
            ty1 = fy0 - gap_y
            top_box = Rect2D(fx0, ty1 - th, fx0 + tw, ty1)

            side_right_x = max(side_box.x_max + dim_right, side_box.x_min + gdt_max_width + 2.0)
            padded = {
                "front": Rect2D(
                    front_box.x_min - dim_left,
                    front_box.y_min - 11.0,
                    front_box.x_max + 8.0,
                    front_box.y_max + dim_top,
                ),
                "top": Rect2D(
                    top_box.x_min - dim_left,
                    top_box.y_min - dim_bottom,
                    top_box.x_max + 10.0,
                    top_box.y_max + 8.0,
                ),
                "side": Rect2D(
                    side_box.x_min - 8.0,
                    side_box.y_min - 8.0,
                    side_right_x,
                    side_box.y_max + side_top_pad,
                ),
            }
            if not all(r.inside(border) for r in padded.values()):
                continue
            collision = False
            for r_view in padded.values():
                for r_res in reserved.values():
                    if r_view.overlaps(r_res, clearance=2.0):
                        collision = True
                        break
                if collision:
                    break
            if not collision:
                return {"front": front_box, "top": top_box, "side": side_box}
        return None
    else:
        # ASME Third-Angle (Method A): Top ABOVE Front, Right Side RIGHT of Front
        ty1_max = border.y_max - dim_top
        fy0_min = border.y_min + dim_bottom
        total_h = fh + gap_y + th
        if fy0_min + total_h > ty1_max:
            return None
        candidate_fy0s = [
            ty1_max - total_h,
            0.5 * ((ty1_max - total_h) + fy0_min),
            fy0_min,
        ]
        for fy0 in candidate_fy0s:
            front_box = Rect2D(fx0, fy0, fx0 + fw, fy0 + fh)
            side_box = Rect2D(sx0, fy0, sx0 + sw, fy0 + sh)
            ty0 = fy0 + fh + gap_y
            top_box = Rect2D(fx0, ty0, fx0 + tw, ty0 + th)

            side_right_x = max(side_box.x_max + dim_right, side_box.x_min + gdt_max_width + 2.0)
            padded = {
                "front": Rect2D(
                    front_box.x_min - dim_left,
                    front_box.y_min - dim_bottom,
                    front_box.x_max + 8.0,
                    front_box.y_max + 8.0,
                ),
                "top": Rect2D(
                    top_box.x_min - dim_left,
                    top_box.y_min - 8.0,
                    top_box.x_max + 10.0,
                    top_box.y_max + dim_top,
                ),
                "side": Rect2D(
                    side_box.x_min - 8.0,
                    side_box.y_min - dim_bottom,
                    side_right_x,
                    side_box.y_max + side_top_pad,
                ),
            }
            if not all(r.inside(border) for r in padded.values()):
                continue
            collision = False
            for r_view in padded.values():
                for r_res in reserved.values():
                    if r_view.overlaps(r_res, clearance=2.0):
                        collision = True
                        break
                if collision:
                    break
            if not collision:
                return {"front": front_box, "top": top_box, "side": side_box}
        return None


def _dot3(a: list[float] | tuple[float, float, float], b: tuple[float, float, float]) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _point_in_rect(x: float, y: float, rect: Rect2D, margin: float = 0.0) -> bool:
    return (
        rect.x_min - margin <= x <= rect.x_max + margin
        and rect.y_min - margin <= y <= rect.y_max + margin
    )


def _place_collision_free_leader(
    sheet: DrawingSheet,
    vname: str,
    vbox: Rect2D,
    anchor_fn: Any,
    text: str,
    border: Rect2D,
    obstacles: list[Rect2D],
    view_boxes: dict[str, Rect2D],
    reserved_boxes: dict[str, Rect2D],
) -> Rect2D:
    """Find a guaranteed inside-border, obstacle-free elbow + horizontal shelf for a leader callout."""
    inner_border = Rect2D(border.x_min + 1.0, border.y_min + 1.0, border.x_max - 1.0, border.y_max - 1.0)
    other_views = [r for k, r in view_boxes.items() if k != vname]
    all_forbidden_elbows = other_views + list(reserved_boxes.values())

    # View-aware angle priority: for Front view, avoid right corridor toward Side view first
    if vname == "front":
        angles = (65.0, 115.0, 135.0, 50.0, 295.0, 245.0, 225.0, 310.0, 155.0, 205.0, 20.0, 340.0)
    elif vname == "side":
        angles = (25.0, 335.0, 310.0, 50.0, 290.0, 250.0, 10.0, 350.0, 70.0, 115.0, 225.0, 145.0)
    else:
        angles = (25.0, 335.0, 295.0, 245.0, 65.0, 115.0, 155.0, 205.0, 315.0, 45.0, 225.0, 135.0)

    def _is_valid(ex: float, ey: float, sdir: float) -> tuple[bool, Rect2D]:
        _, srect = _leader_shelf_rect(ex, ey, text, sdir)
        if not srect.inside(inner_border):
            return False, srect
        if any(_point_in_rect(ex, ey, fr, margin=0.5) for fr in all_forbidden_elbows):
            return False, srect
        if any(srect.overlaps(obs, clearance=0.8) for obs in obstacles):
            return False, srect
        return True, srect

    # Pass 1: radial angles outside vbox across progressive standoff tiers
    for tier in range(6):
        standoff = 4.5 + tier * 5.5
        for ang_deg in angles:
            tx, ty = anchor_fn(ang_deg)
            rad = math.radians(ang_deg)
            dx, dy = math.cos(rad), math.sin(rad)

            # Project ray from (tx, ty) strictly outside vbox by `standoff`
            t_exit = 0.0
            if dx > 1e-3:
                t_exit = max(t_exit, (vbox.x_max - tx) / dx)
            elif dx < -1e-3:
                t_exit = max(t_exit, (vbox.x_min - tx) / dx)
            if dy > 1e-3:
                t_exit = max(t_exit, (vbox.y_max - ty) / dy)
            elif dy < -1e-3:
                t_exit = max(t_exit, (vbox.y_min - ty) / dy)

            # Use shorter distance to clear whichever boundary (X or Y) is crossed first
            t_candidates: list[float] = []
            if dx > 0.25:
                t_candidates.append(max(0.0, (vbox.x_max - tx) / dx) + standoff)
            elif dx < -0.25:
                t_candidates.append(max(0.0, (vbox.x_min - tx) / dx) + standoff)
            if dy > 0.25:
                t_candidates.append(max(0.0, (vbox.y_max - ty) / dy) + standoff)
            elif dy < -0.25:
                t_candidates.append(max(0.0, (vbox.y_min - ty) / dy) + standoff)
            t_dist = min(t_candidates) if t_candidates else (t_exit + standoff)

            ex = tx + t_dist * dx
            ey = ty + t_dist * dy

            preferred_dirs = (1.0, -1.0) if dx >= 0 else (-1.0, 1.0)
            for sdir in preferred_dirs:
                ok, _ = _is_valid(ex, ey, sdir)
                if ok:
                    placed = _add_leader_callout(sheet, tx, ty, ex, ey, text, shelf_dir=sdir)
                    obstacles.append(placed)
                    return placed

    # Pass 2: structured grid scan in open canvas strictly inside border (nearest to target)
    tx0, ty0 = anchor_fn(65.0)
    best: tuple[float, float, float, float, float, float] | None = None
    y_cursor = inner_border.y_max - 5.0
    while y_cursor >= inner_border.y_min + 2.0:
        x_cursor = inner_border.x_min + 2.0
        while x_cursor <= inner_border.x_max - 14.0:
            for sdir in (1.0, -1.0):
                ok, _ = _is_valid(x_cursor, y_cursor, sdir)
                if ok:
                    ang_to = math.degrees(math.atan2(y_cursor - ty0, x_cursor - tx0)) % 360.0
                    tx_c, ty_c = anchor_fn(ang_to)
                    dist = math.hypot(x_cursor - tx_c, y_cursor - ty_c)
                    if best is None or dist < best[0]:
                        best = (dist, tx_c, ty_c, x_cursor, y_cursor, sdir)
            x_cursor += 8.0
        y_cursor -= 5.5

    if best is not None:
        _, tx_b, ty_b, ex_b, ey_b, sdir_b = best
        placed = _add_leader_callout(sheet, tx_b, ty_b, ex_b, ey_b, text, shelf_dir=sdir_b)
        obstacles.append(placed)
        return placed

    # Absolute last-resort clamped inside border
    tx_f, ty_f = anchor_fn(90.0)
    ex_f = min(max(tx_f, inner_border.x_min + 2.0), inner_border.x_max - 20.0)
    ey_f = min(vbox.y_max + 5.0, inner_border.y_max - 5.0)
    placed = _add_leader_callout(sheet, tx_f, ty_f, ex_f, ey_f, text, shelf_dir=1.0)
    obstacles.append(placed)
    return placed


def _annotate_circular_and_profile_features(
    sheet: DrawingSheet,
    views: dict[str, ProjectedView],
    view_boxes: dict[str, Rect2D],
    scale: float,
    inspection: dict[str, Any],
    resolved_tols: list[dict[str, Any]],
    border: Rect2D,
    obstacles: list[Rect2D],
    reserved_boxes: dict[str, Rect2D],
) -> list[dict[str, Any]]:
    """Place collision-free grouped diameter, fillet radius, and taper callouts in appropriate views."""
    callouts_log: list[dict[str, Any]] = []

    def _match_tol(diam: float) -> dict[str, Any] | None:
        for t in resolved_tols:
            if abs(t["diameter_mm"] - diam) <= 0.15:
                return t
        return None

    # 1. Group circular features (holes + full external cylinders) per view where they appear as true circles
    for feat_kind in ("holes", "cylinders"):
        feats = inspection.get(feat_kind, [])
        by_view_and_diam: dict[tuple[str, float], list[dict[str, Any]]] = {}
        for f in feats:
            ax = f["axis"]
            chosen_view: str | None = None
            for vname in ("front", "top", "side"):
                if abs(_dot3(ax, views[vname].n)) > 0.99:
                    chosen_view = vname
                    break
            if chosen_view is None:
                continue
            d_key = round(float(f["diameter_mm"]), 2)
            by_view_and_diam.setdefault((chosen_view, d_key), []).append(f)

        # Emit one grouped callout per (view, diameter)
        for (vname, d_mm), grp in sorted(by_view_and_diam.items(), key=lambda kv: (kv[0][0], -kv[0][1])):
            view = views[vname]
            vbox = view_boxes[vname]
            rep = grp[0]
            cx_m, cy_m = view.project_point(tuple(rep["center_mm"]))
            cx = vbox.x_min + (cx_m - view.x_min) * scale
            cy = vbox.y_min + (cy_m - view.y_min) * scale
            r_sh = float(rep["radius_mm"]) * scale

            count = len(grp)
            prefix = f"{count}×" if count > 1 else ""
            tol_match = _match_tol(d_mm)
            if tol_match is not None:
                text = f"{prefix}Ø{_fmt_num(d_mm)} {tol_match['display_suffix']}"
            else:
                text = f"{prefix}Ø{_fmt_num(d_mm)}"

            def _circle_anchor(
                ang_deg: float, c_x: float = cx, c_y: float = cy, rad_sh: float = r_sh
            ) -> tuple[float, float]:
                a = math.radians(ang_deg)
                return (c_x + rad_sh * math.cos(a), c_y + rad_sh * math.sin(a))

            _place_collision_free_leader(
                sheet=sheet,
                vname=vname,
                vbox=vbox,
                anchor_fn=_circle_anchor,
                text=text,
                border=border,
                obstacles=obstacles,
                view_boxes=view_boxes,
                reserved_boxes=reserved_boxes,
            )
            callouts_log.append(
                {"view": vname, "kind": feat_kind, "count": count, "diameter_mm": d_mm, "label": text}
            )

    # 2. Annotate fillets (radius R...) in the view where their axis aligns with view normal
    fillets_by_view: dict[tuple[str, float], list[dict[str, Any]]] = {}
    for fl in inspection.get("fillets", []):
        ax = fl["axis"]
        for vname in ("front", "top", "side"):
            if abs(_dot3(ax, views[vname].n)) > 0.99:
                r_key = round(float(fl["radius_mm"]), 2)
                fillets_by_view.setdefault((vname, r_key), []).append(fl)
                break
    for (vname, r_mm), grp in sorted(fillets_by_view.items()):
        view = views[vname]
        vbox = view_boxes[vname]
        rep = grp[0]
        cx_m, cy_m = view.project_point(tuple(rep["center_mm"]))
        cx = vbox.x_min + (cx_m - view.x_min) * scale
        cy = vbox.y_min + (cy_m - view.y_min) * scale
        r_sh = float(rep["radius_mm"]) * scale
        tx = cx - r_sh * 0.707 if rep.get("is_concave") else cx + r_sh * 0.707
        ty = cy - r_sh * 0.707 if rep.get("is_concave") else cy + r_sh * 0.707
        prefix = f"{len(grp)}×" if len(grp) > 1 else ""
        label = f"{prefix}R{_fmt_num(r_mm)}"

        def _fixed_anchor(_ang: float, p_x: float = tx, p_y: float = ty) -> tuple[float, float]:
            return (p_x, p_y)

        _place_collision_free_leader(
            sheet=sheet,
            vname=vname,
            vbox=vbox,
            anchor_fn=_fixed_anchor,
            text=label,
            border=border,
            obstacles=obstacles,
            view_boxes=view_boxes,
            reserved_boxes=reserved_boxes,
        )
        callouts_log.append({"view": vname, "kind": "fillet", "count": len(grp), "radius_mm": r_mm, "label": label})

    # 3. Annotate cones / tapers in the profile view (Front preferred)
    for cone in inspection.get("cones", []):
        ax = cone["axis"]
        chosen_view = None
        for vname in ("front", "top", "side"):
            if abs(_dot3(ax, views[vname].n)) < 0.05:
                chosen_view = vname
                break
        if chosen_view is None:
            continue
        view = views[chosen_view]
        vbox = view_boxes[chosen_view]
        cx_m, cy_m = view.project_point(tuple(cone["center_mm"]))
        cx = vbox.x_min + (cx_m - view.x_min) * scale
        cy = vbox.y_min + (cy_m - view.y_min) * scale
        r_avg = 0.25 * (float(cone["large_diameter_mm"]) + float(cone["small_diameter_mm"])) * scale
        tx, ty = cx, cy + r_avg
        label = f"▷ {cone['taper_ratio_1_to_k']}"

        def _cone_anchor(_ang: float, p_x: float = tx, p_y: float = ty) -> tuple[float, float]:
            return (p_x, p_y)

        _place_collision_free_leader(
            sheet=sheet,
            vname=chosen_view,
            vbox=vbox,
            anchor_fn=_cone_anchor,
            text=label,
            border=border,
            obstacles=obstacles,
            view_boxes=view_boxes,
            reserved_boxes=reserved_boxes,
        )
        callouts_log.append(
            {
                "view": chosen_view,
                "kind": "cone",
                "taper_ratio_1_to_k": cone["taper_ratio_1_to_k"],
                "label": label,
            }
        )

    return callouts_log


def build_drawing_sheet(
    views: dict[str, ProjectedView],
    inspection: dict[str, Any],
    title: str = "CHI TIET CO KHI",
    drawing_no: str = "BV-01",
    material: str = "C45",
    sheet_size: str = "A3",
    scale: str = "auto",
    system: str = "ISO",
    general_tol_class: str = "m",
    general_geo_class: str = "K",
    default_ra_um: float = 6.3,
    feature_tolerances: list[dict[str, Any]] | dict[str, str] | None = None,
    gdt_callouts: list[dict[str, Any]] | None = None,
) -> DrawingSheet:
    """Build a complete, standards-verified, zero-overlap 2D engineering drawing sheet."""
    sheet_key = sheet_size.strip().upper()
    if sheet_key not in SHEET_TEMPLATES:
        raise ValueError(f"Unsupported sheet_size '{sheet_size}'. Use 'A3' or 'A4'.")

    sys_norm = system.strip().upper()
    if sys_norm in ("TCVN", "TCVN/ISO", "ISO"):
        sys_norm = "ISO"
    elif sys_norm != "ASME":
        raise ValueError(f"Unsupported system '{system}'. Use 'ISO' or 'ASME'.")

    # 1. Deterministically validate all standards inputs BEFORE laying out geometry
    resolved_tols = _normalize_feature_tolerances(feature_tolerances)
    verified_gdt = _validate_gdt_callouts(gdt_callouts, sys_norm)

    bbox = inspection["bounding_box"]
    max_dim = max(bbox["length_mm"], bbox["width_mm"], bbox["height_mm"], 1.0)
    min_dim = max(min(bbox["length_mm"], bbox["width_mm"], bbox["height_mm"]), 0.6)

    gen_lin_max = lookup_general_tolerance(max_dim, general_tol_class, "linear")
    gen_lin_min = lookup_general_tolerance(min_dim, general_tol_class, "linear")
    gen_geo_flat = lookup_general_tolerance(max_dim, general_geo_class, "flatness")
    gen_geo_perp = lookup_general_tolerance(max_dim, general_geo_class, "perpendicularity")
    surf_info = lookup_surface_texture(ra_um=default_ra_um)

    # 2. Compute exact sheet & reserved block rectangles (TCVN 7285:2003 & TCVN 3821:2008)
    tmpl = SHEET_TEMPLATES[sheet_key]
    w_mm, h_mm = tmpl["width_mm"], tmpl["height_mm"]
    border = Rect2D(
        tmpl["margin_left_mm"],
        tmpl["margin_bottom_mm"],
        w_mm - tmpl["margin_right_mm"],
        h_mm - tmpl["margin_top_mm"],
    )

    tb_w, tb_h = 185.0, 55.0
    tb_rect = Rect2D(border.x_max - tb_w, border.y_min, border.x_max, border.y_min + tb_h)

    if sheet_key == "A3":
        notes_rect = Rect2D(tb_rect.x_min, tb_rect.y_max + 4.0, border.x_max - 2.0, tb_rect.y_max + 66.0)
        iso_rect = Rect2D(border.x_max - 110.0, notes_rect.y_max + 6.0, border.x_max - 4.0, border.y_max - 22.0)
        rough_rect = Rect2D(border.x_max - 46.0, border.y_max - 18.0, border.x_max - 4.0, border.y_max - 2.0)
    else:
        # A4 (297 x 210): compact layout above 185x55 title block
        notes_rect = Rect2D(tb_rect.x_min + 60.0, tb_rect.y_max + 3.0, border.x_max - 2.0, tb_rect.y_max + 42.0)
        iso_rect = Rect2D(border.x_max - 68.0, notes_rect.y_max + 4.0, border.x_max - 4.0, border.y_max - 18.0)
        rough_rect = Rect2D(border.x_max - 44.0, border.y_max - 15.0, border.x_max - 4.0, border.y_max - 2.0)

    reserved = {
        "title_block": tb_rect,
        "notes": notes_rect,
        "iso": iso_rect,
        "roughness": rough_rect,
    }

    # 3. Automatic TCVN 7286:2003 scale selection or explicit scale placement (reserving exact GD&T headroom)
    front, top, side, iso = views["front"], views["top"], views["side"], views["iso"]
    gdt_headroom = (4.0 + len(verified_gdt) * _GDT_BOX_H + 2.5) if verified_gdt else 12.0
    gdt_max_w = max((_measure_gdt_frame_width(g["verified"]) for g in verified_gdt), default=0.0)
    placed_boxes: dict[str, Rect2D] | None = None
    chosen_label = ""
    chosen_scale = 1.0

    if scale.strip().lower() == "auto":
        for sc_label, sc_val in STANDARD_SCALES:
            boxes = _compute_ortho_placement(
                front,
                top,
                side,
                sc_val,
                sys_norm,
                border,
                reserved,
                gdt_headroom=gdt_headroom,
                gdt_max_width=gdt_max_w,
            )
            if boxes is not None:
                placed_boxes = boxes
                chosen_label = sc_label
                chosen_scale = sc_val
                break
        if placed_boxes is None:
            chosen_label, chosen_scale = STANDARD_SCALES[-1]
            placed_boxes = _compute_ortho_placement(
                front,
                top,
                side,
                chosen_scale,
                sys_norm,
                border,
                reserved,
                gdt_headroom=gdt_headroom,
                gdt_max_width=gdt_max_w,
            )
            if placed_boxes is None:
                max_w = max(front.width + side.width, 1.0)
                max_h = max(front.height + top.height, 1.0)
                chosen_scale = min((border.width * 0.45) / max_w, (border.height * 0.55) / max_h)
                chosen_label = f"1:{math.ceil(1.0 / max(chosen_scale, 1e-6))}"
                placed_boxes = _compute_ortho_placement(
                    front,
                    top,
                    side,
                    chosen_scale,
                    sys_norm,
                    border,
                    reserved,
                    gdt_headroom=gdt_headroom,
                    gdt_max_width=gdt_max_w,
                )
    else:
        chosen_label, chosen_scale = parse_scale(scale)
        placed_boxes = _compute_ortho_placement(
            front,
            top,
            side,
            chosen_scale,
            sys_norm,
            border,
            reserved,
            gdt_headroom=gdt_headroom,
            gdt_max_width=gdt_max_w,
        )
        if placed_boxes is None:
            raise ValueError(
                f"Requested scale '{chosen_label}' does not fit without overlap on {sheet_key}. "
                "Use scale='auto' or a smaller TCVN 7286 scale."
            )

    assert placed_boxes is not None

    sheet = DrawingSheet(
        sheet_size=sheet_key,
        width_mm=w_mm,
        height_mm=h_mm,
        system=sys_norm,
        scale_label=chosen_label,
        scale_factor=chosen_scale,
        title=title,
        drawing_no=drawing_no,
        material=inspection["material"],
        view_boxes=dict(placed_boxes),
        reserved_boxes=dict(reserved),
    )

    # 4. Border, centering marks, general roughness symbol, and TCVN 3821:2008 Title Block
    gen_tol_code = (
        f"TCVN 2263-{gen_lin_max['tolerance_class']}{gen_geo_flat['tolerance_class']} "
        f"(ISO 2768-{gen_lin_max['tolerance_class']}{gen_geo_flat['tolerance_class']})"
        if sys_norm == "ISO"
        else f"ISO 2768-{gen_lin_max['tolerance_class']}{gen_geo_flat['tolerance_class']}"
    )
    _draw_border_and_titleblock(sheet, border, tb_rect, inspection["mass_kg"], gen_tol_code)
    _draw_roughness_symbol(sheet, rough_rect.x_min + 2.0, rough_rect.y_min + 3.0, default_ra_um)

    # 5. Render Front, Top, Side orthographic views
    clip_inner = Rect2D(border.x_min + 1.0, border.y_min + 1.0, border.x_max - 1.0, border.y_max - 1.0)
    obstacles: list[Rect2D] = list(reserved.values())
    for vname in ("front", "top", "side"):
        v = views[vname]
        box = placed_boxes[vname]
        _place_primitives_in_view(sheet, v, box.x_min, box.y_min, chosen_scale, True, True, clip_rect=clip_inner)
        obstacles.append(box)
        if vname == "front" or (vname == "top" and sys_norm == "ASME"):
            label_y = box.y_max + 2.2
        else:
            label_y = box.y_min - 5.2
        lbl_x = 0.5 * (box.x_min + box.x_max)
        lbl_half_w = max(8.0, len(v.label) * 1.0)
        sheet.texts.append(
            SheetText(
                x=lbl_x,
                y=label_y,
                text=v.label,
                height_mm=2.4,
                layer="TEXT",
                align="center",
                valign="bottom",
                bold=True,
            )
        )
        obstacles.append(Rect2D(lbl_x - lbl_half_w, label_y - 0.5, lbl_x + lbl_half_w, label_y + 3.0))

    # 6. Render Isometric Reference View inside iso_rect
    iso_pad = 6.0
    avail_w = max(iso_rect.width - 2.0 * iso_pad, 10.0)
    avail_h = max(iso_rect.height - 2.0 * iso_pad - 6.0, 10.0)
    iso_scale = min(avail_w / max(iso.width, 1.0), avail_h / max(iso.height, 1.0))
    iso_w_s = iso.width * iso_scale
    iso_h_s = iso.height * iso_scale
    iso_x0 = iso_rect.x_min + 0.5 * (iso_rect.width - iso_w_s)
    iso_y0 = iso_rect.y_min + 0.5 * (iso_rect.height - 6.0 - iso_h_s)
    _place_primitives_in_view(sheet, iso, iso_x0, iso_y0, iso_scale, include_hidden=False, include_centerlines=False)
    sheet.view_boxes["iso"] = Rect2D(iso_x0, iso_y0, iso_x0 + iso_w_s, iso_y0 + iso_h_s)
    sheet.texts.append(
        SheetText(
            x=0.5 * (iso_rect.x_min + iso_rect.x_max),
            y=iso_rect.y_max - 4.0,
            text=iso.label,
            height_mm=2.3,
            layer="TEXT",
            align="center",
            valign="bottom",
            bold=True,
        )
    )

    # 7. Deterministic Overall Bounding Dimensions (L, W, H — clear of Datum A & B boxes)
    fbox = placed_boxes["front"]
    tbox = placed_boxes["top"]
    # Overall Height H on left of Front view (offset -14.5 clears Datum B box which ends at -10.0)
    obstacles.append(
        _add_linear_dimension(
            sheet,
            fbox.x_min,
            fbox.y_min,
            fbox.x_min,
            fbox.y_max,
            offset=-14.5,
            label=_fmt_num(front.height),
            orientation="vertical",
        )
    )
    # Overall Length L on top of Front (ISO: +9.0) or bottom of Front (ASME: -14.5 clears Datum A at -10.0)
    obstacles.append(
        _add_linear_dimension(
            sheet,
            fbox.x_min,
            fbox.y_max if sys_norm == "ISO" else fbox.y_min,
            fbox.x_max,
            fbox.y_max if sys_norm == "ISO" else fbox.y_min,
            offset=9.0 if sys_norm == "ISO" else -14.5,
            label=_fmt_num(front.width),
            orientation="horizontal",
        )
    )
    # Overall Depth W on left of Top view
    obstacles.append(
        _add_linear_dimension(
            sheet,
            tbox.x_min,
            tbox.y_min,
            tbox.x_min,
            tbox.y_max,
            offset=-10.5,
            label=_fmt_num(top.height),
            orientation="vertical",
        )
    )

    # 8. Datum triangles (strictly clear of dim lines) & stacked GD&T frames (composite stack, single stem)
    referenced_datums: set[str] = set()
    for item in verified_gdt:
        referenced_datums.update(item["verified"].get("datums", []))
    suggested_datums = [
        d["suggested_datum"] for d in inspection.get("datum_candidates", []) if d.get("suggested_datum") in ("A", "B")
    ]
    if "A" in referenced_datums or "A" in suggested_datums:
        # Clamp Datum A x strictly between Front left/right extension lines
        da_x = min(max(fbox.x_min + fbox.width * 0.30, fbox.x_min + 4.0), fbox.x_max - 4.0)
        obstacles.append(_draw_datum_triangle(sheet, da_x, fbox.y_min, "A", side="bottom"))
    if "B" in referenced_datums or "B" in suggested_datums:
        # Clamp Datum B y strictly between Front bottom/top extension lines
        db_y = min(max(fbox.y_min + fbox.height * 0.50, fbox.y_min + 3.5), fbox.y_max - 3.5)
        obstacles.append(_draw_datum_triangle(sheet, fbox.x_min, db_y, "B", side="left"))

    # Stack verified GD&T frames edge-to-edge above Side view with ONE single stem to bottom frame only
    sbox = placed_boxes["side"]
    if verified_gdt:
        gdt_x = sbox.x_min
        base_y = sbox.y_max + 4.0
        # Single stem connecting Side view top edge to bottom of the lowest GD&T frame only
        sheet.lines.append(SheetLine(gdt_x + 3.0, sbox.y_max, gdt_x + 3.0, base_y, "GDT", 0.25))
        cur_y = base_y
        for item in verified_gdt:
            frame_rect = _draw_gdt_frame(sheet, gdt_x, cur_y, item["verified"])
            obstacles.append(frame_rect)
            cur_y = frame_rect.y_max

    # 9. Circular features (grouped holes & cylinders), fillets, and tapers (100% collision-aware)
    feature_callouts = _annotate_circular_and_profile_features(
        sheet,
        views,
        sheet.view_boxes,
        chosen_scale,
        inspection,
        resolved_tols,
        border,
        obstacles,
        reserved,
    )

    # 10. Deterministic Technical Notes Block
    cutoff = surf_info.get("cutoff_and_evaluation_mm") or {}
    lr_str = f"lr={cutoff['lr_mm']}mm, ln={cutoff['ln_mm']}mm" if cutoff else ""
    if sys_norm == "ISO":
        notes = [
            "YEU CAU KY THUAT / TECHNICAL NOTES:",
            "1. System: TCVN / ISO GPS — Independency (ISO 8015:2011); First-Angle Method E (TCVN 7582-2 / ISO 5456-2).",
            (
                f"2. General linear tol: TCVN 2263-1:2007 class {gen_lin_max['tolerance_class']} "
                f"(ISO 2768-{gen_lin_max['tolerance_class']}): max {gen_lin_max['tolerance_display']}, "
                f"min {gen_lin_min['tolerance_display']}."
            ),
            (
                f"3. General geo tol: TCVN 2263-2:2007 class {gen_geo_flat['tolerance_class']} "
                f"(flatness {gen_geo_flat['tolerance_display']}, perp {gen_geo_perp['tolerance_display']}). "
                "NOTE: ISO 2768-2 withdrawn; use ISO 22081:2021 for new ISO GPS drawings."
            ),
            (
                f"4. Surface texture (TCVN 5707:2007 / ISO 21920-1:2021 max-rule): default Ra {_fmt_num(default_ra_um, 2)} "
                f"({surf_info['nearest_n_grade']}, {lr_str})."
            ),
            (
                f"5. Material: {inspection['material']} ({inspection['density_g_cm3']} g/cm3); "
                f"Mass: {inspection['mass_kg']:.3f} kg; Deburr all sharp edges 0.5x45 deg."
            ),
        ]
    else:
        notes = [
            "TECHNICAL NOTES (ASME Y14.5-2018):",
            "1. Governing Standard: ASME Y14.5-2018 (R2024) — Rule #1 Envelope; Third-Angle Projection.",
            (
                f"2. General linear tol: ISO 2768-{gen_lin_max['tolerance_class']}: "
                f"max {gen_lin_max['tolerance_display']}, min {gen_lin_min['tolerance_display']}."
            ),
            (
                f"3. General geo tol reference: ISO 2768-2 class {gen_geo_flat['tolerance_class']} "
                f"(ISO 22081:2021 replaces ISO 2768-2 for ISO GPS)."
            ),
            (
                f"4. Surface texture (ISO 21920-1:2021 max-rule): default Ra {_fmt_num(default_ra_um, 2)} "
                f"({surf_info['nearest_n_grade']}, {lr_str})."
            ),
            (
                f"5. Material: {inspection['material']} ({inspection['density_g_cm3']} g/cm3); "
                f"Mass: {inspection['mass_kg']:.3f} kg; Break all sharp edges 0.5x45 deg."
            ),
        ]

    # Render notes wrapped cleanly inside notes_rect
    note_font = 2.15 if sheet_key == "A3" else 1.7
    line_step = 3.8 if sheet_key == "A3" else 2.85
    max_chars = 82 if sheet_key == "A3" else 68
    wrapped_lines: list[tuple[str, bool]] = []
    for idx_n, raw_line in enumerate(notes):
        is_hdr = idx_n == 0
        if len(raw_line) <= max_chars:
            wrapped_lines.append((raw_line, is_hdr))
        else:
            words = raw_line.split()
            cur = ""
            for w in words:
                cand = f"{cur} {w}".strip()
                if len(cand) <= max_chars:
                    cur = cand
                else:
                    if cur:
                        wrapped_lines.append((cur, is_hdr))
                    cur = "   " + w
            if cur:
                wrapped_lines.append((cur, is_hdr))

    ny = notes_rect.y_max - 3.5
    for txt_line, is_hdr in wrapped_lines:
        if ny < notes_rect.y_min + 1.0:
            break
        sheet.texts.append(
            SheetText(
                x=notes_rect.x_min + 2.0,
                y=ny,
                text=txt_line,
                height_mm=note_font + (0.35 if is_hdr else 0.0),
                layer="TEXT",
                align="left",
                valign="bottom",
                bold=is_hdr,
            )
        )
        ny -= line_step

    sheet.technical_notes = notes
    sheet.standards_summary = {
        "system": sys_norm,
        "projection": "First-Angle (Method E, TCVN 7582-2 / ISO 5456-2)" if sys_norm == "ISO" else "Third-Angle (Method A, ASME Y14.5)",
        "sheet_standard": "TCVN 7285:2003 / ISO 5457",
        "scale_standard": "TCVN 7286:2003 / ISO 5455",
        "title_block_standard": "TCVN 3821:2008 / ISO 7200:2004",
        "general_linear": gen_lin_max,
        "general_geometrical": gen_geo_flat,
        "surface_texture": surf_info,
        "feature_tolerances": resolved_tols,
        "verified_gdt_frames": [g["verified"] for g in verified_gdt],
        "feature_callouts": feature_callouts,
    }
    return sheet
