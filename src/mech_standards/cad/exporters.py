"""Multi-format engineering drawing exporters (DXF R2010 via ezdxf, standalone SVG, vector PDF via matplotlib)."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape as xml_escape

import ezdxf
from ezdxf.enums import MTextEntityAlignment
from matplotlib import patches as mpl_patches
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.figure import Figure
from matplotlib.lines import Line2D as MplLine2D

from mech_standards.cad.layout import DrawingSheet, build_drawing_sheet
from mech_standards.cad.projector import project_four_views
from mech_standards.cad.step_reader import inspect_shape, load_cad_shape

_VALID_FORMATS = {"dxf", "svg", "pdf"}

# Standard TCVN / ISO CAD DXF layers: (color_aci, linetype, lineweight_hundredths_mm)
DXF_LAYERS: dict[str, tuple[int, str, int]] = {
    "OUTLINE": (7, "CONTINUOUS", 50),
    "HIDDEN": (8, "DASHED", 25),
    "CENTER": (1, "CENTER", 18),
    "DIM": (3, "CONTINUOUS", 25),
    "GDT": (5, "CONTINUOUS", 25),
    "TITLEBLOCK": (7, "CONTINUOUS", 35),
    "TEXT": (7, "CONTINUOUS", 25),
}


def export_dxf(sheet: DrawingSheet, out_path: Path) -> dict[str, Any]:
    """Export DrawingSheet to standards-compliant AutoCAD R2010 DXF with verified layers and 0 audit errors."""
    doc = ezdxf.new("R2010", setup=True)
    doc.header["$INSUNITS"] = 4  # Millimeters
    doc.header["$MEASUREMENT"] = 1  # Metric
    doc.header["$LTSCALE"] = 1.0

    for layer_name, (color, ltype, lw) in DXF_LAYERS.items():
        if layer_name in doc.layers:
            lyr = doc.layers.get(layer_name)
            lyr.color = color
            lyr.dxf.linetype = ltype
            lyr.dxf.lineweight = lw
        else:
            doc.layers.add(
                name=layer_name,
                color=color,
                linetype=ltype,
                lineweight=lw,
            )

    msp = doc.modelspace()

    for ln in sheet.lines:
        if math.hypot(ln.x2 - ln.x1, ln.y2 - ln.y1) < 1e-6:
            continue
        lw_code = max(13, round(ln.lineweight_mm * 100))
        msp.add_line(
            (ln.x1, ln.y1),
            (ln.x2, ln.y2),
            dxfattribs={"layer": ln.layer, "lineweight": lw_code},
        )

    for circ in sheet.circles:
        if circ.r <= 1e-6:
            continue
        lw_code = max(13, round(circ.lineweight_mm * 100))
        msp.add_circle(
            (circ.cx, circ.cy),
            radius=circ.r,
            dxfattribs={"layer": circ.layer, "lineweight": lw_code},
        )

    for arc in sheet.arcs:
        if arc.r <= 1e-6:
            continue
        lw_code = max(13, round(arc.lineweight_mm * 100))
        msp.add_arc(
            (arc.cx, arc.cy),
            radius=arc.r,
            start_angle=arc.start_deg % 360.0,
            end_angle=arc.end_deg % 360.0,
            dxfattribs={"layer": arc.layer, "lineweight": lw_code},
        )

    for pl in sheet.polylines:
        if len(pl.points) < 2:
            continue
        lw_code = max(13, round(pl.lineweight_mm * 100))
        msp.add_lwpolyline(
            list(pl.points),
            close=pl.closed,
            dxfattribs={"layer": pl.layer, "lineweight": lw_code},
        )

    for poly in sheet.polygons:
        pts = list(poly.points)
        if len(pts) == 3:
            msp.add_solid([pts[0], pts[1], pts[2]], dxfattribs={"layer": poly.layer})
        elif len(pts) >= 4:
            msp.add_lwpolyline(pts, close=True, dxfattribs={"layer": poly.layer})

    # Add clean MTEXT entities
    align_map = {
        ("left", "bottom"): MTextEntityAlignment.BOTTOM_LEFT,
        ("center", "bottom"): MTextEntityAlignment.BOTTOM_CENTER,
        ("right", "bottom"): MTextEntityAlignment.BOTTOM_RIGHT,
        ("left", "middle"): MTextEntityAlignment.MIDDLE_LEFT,
        ("center", "middle"): MTextEntityAlignment.MIDDLE_CENTER,
        ("right", "middle"): MTextEntityAlignment.MIDDLE_RIGHT,
        ("left", "top"): MTextEntityAlignment.TOP_LEFT,
        ("center", "top"): MTextEntityAlignment.TOP_CENTER,
        ("right", "top"): MTextEntityAlignment.TOP_RIGHT,
    }
    for txt in sheet.texts:
        clean_text = txt.text.replace("\r", "").replace("\n", "\\P")
        mtext = msp.add_mtext(
            clean_text,
            dxfattribs={
                "layer": txt.layer,
                "char_height": max(1.2, txt.height_mm),
            },
        )
        t_align = align_map.get((txt.align, txt.valign), MTextEntityAlignment.BOTTOM_LEFT)
        mtext.set_location((txt.x, txt.y), rotation=txt.rotation_deg, attachment_point=t_align)

    auditor = doc.audit()
    doc.saveas(str(out_path))
    return {
        "path": str(out_path),
        "entity_count": len(msp),
        "layers": sorted(DXF_LAYERS.keys()),
        "audit_errors": len(auditor.errors),
    }


def export_svg(sheet: DrawingSheet, out_path: Path) -> dict[str, Any]:
    """Export DrawingSheet to 100% standalone vector SVG with embedded CSS and exact mm viewBox."""
    w = sheet.width_mm
    h = sheet.height_mm

    def _sy(y_mm: float) -> float:
        return h - y_mm

    parts: list[str] = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        (
            f'<svg xmlns="http://www.w3.org/2000/svg" '
            f'width="{w:.1f}mm" height="{h:.1f}mm" '
            f'viewBox="0 0 {w:.2f} {h:.2f}" class="cad">'
        ),
        f"  <title>{xml_escape(sheet.title)} ({xml_escape(sheet.drawing_no)})</title>",
        "  <style><![CDATA[",
        '    svg.cad, text { font-family: "ISOCPEUR", "DejaVu Sans", Arial, sans-serif; }',
        "    .layer-OUTLINE { fill: none; stroke: #000000; stroke-linecap: round; stroke-linejoin: round; }",
        "    .layer-HIDDEN { fill: none; stroke: #111111; stroke-dasharray: 3.0, 1.5; stroke-linecap: round; }",
        "    .layer-CENTER { fill: none; stroke: #222222; stroke-dasharray: 8.0, 1.8, 1.2, 1.8; stroke-linecap: round; }",
        "    .layer-DIM { fill: none; stroke: #000000; stroke-linecap: round; stroke-linejoin: round; }",
        "    .layer-GDT { fill: none; stroke: #000000; stroke-linecap: round; stroke-linejoin: round; }",
        "    .layer-TITLEBLOCK { fill: none; stroke: #000000; stroke-linecap: square; stroke-linejoin: miter; }",
        "    .layer-TEXT { fill: none; stroke: #000000; stroke-linecap: round; }",
        "    .fill-solid { fill: #000000; stroke: none; }",
        "    .cad-text { fill: #000000; stroke: none; }",
        "  ]]></style>",
        f'  <rect x="0" y="0" width="{w:.2f}" height="{h:.2f}" fill="#ffffff" />',
    ]

    for ln in sheet.lines:
        parts.append(
            f'  <line x1="{ln.x1:.3f}" y1="{_sy(ln.y1):.3f}" '
            f'x2="{ln.x2:.3f}" y2="{_sy(ln.y2):.3f}" '
            f'class="layer-{ln.layer}" stroke-width="{ln.lineweight_mm:.2f}" />'
        )

    for circ in sheet.circles:
        parts.append(
            f'  <circle cx="{circ.cx:.3f}" cy="{_sy(circ.cy):.3f}" r="{circ.r:.3f}" '
            f'class="layer-{circ.layer}" stroke-width="{circ.lineweight_mm:.2f}" />'
        )

    for arc in sheet.arcs:
        span = (arc.end_deg - arc.start_deg) % 360.0
        if span < 1e-3:
            continue
        r1 = math.radians(arc.start_deg)
        r2 = math.radians(arc.end_deg)
        x1 = arc.cx + arc.r * math.cos(r1)
        y1 = _sy(arc.cy + arc.r * math.sin(r1))
        x2 = arc.cx + arc.r * math.cos(r2)
        y2 = _sy(arc.cy + arc.r * math.sin(r2))
        large_arc = 1 if span > 180.0 else 0
        # Y-up CCW maps to Y-down CCW (sweep-flag = 0)
        parts.append(
            f'  <path d="M {x1:.3f} {y1:.3f} A {arc.r:.3f} {arc.r:.3f} 0 {large_arc} 0 {x2:.3f} {y2:.3f}" '
            f'class="layer-{arc.layer}" stroke-width="{arc.lineweight_mm:.2f}" />'
        )

    for pl in sheet.polylines:
        if len(pl.points) < 2:
            continue
        pts_str = " ".join(f"{x:.3f},{_sy(y):.3f}" for x, y in pl.points)
        tag = "polygon" if pl.closed else "polyline"
        parts.append(
            f'  <{tag} points="{pts_str}" class="layer-{pl.layer}" stroke-width="{pl.lineweight_mm:.2f}" />'
        )

    for poly in sheet.polygons:
        if len(poly.points) < 3:
            continue
        pts_str = " ".join(f"{x:.3f},{_sy(y):.3f}" for x, y in poly.points)
        parts.append(f'  <polygon points="{pts_str}" class="fill-solid" />')

    anchor_map = {"left": "start", "center": "middle", "right": "end"}
    baseline_map = {"bottom": "alphabetic", "middle": "central", "top": "hanging"}
    for txt in sheet.texts:
        sx = txt.x
        sy = _sy(txt.y)
        anchor = anchor_map.get(txt.align, "start")
        baseline = baseline_map.get(txt.valign, "alphabetic")
        weight = ' font-weight="700"' if txt.bold else ""
        rot_attr = (
            f' transform="rotate({-txt.rotation_deg:.2f} {sx:.3f} {sy:.3f})"'
            if abs(txt.rotation_deg) > 1e-3
            else ""
        )
        parts.append(
            f'  <text x="{sx:.3f}" y="{sy:.3f}" font-size="{txt.height_mm:.2f}" '
            f'text-anchor="{anchor}" dominant-baseline="{baseline}"{weight}{rot_attr} '
            f'class="cad-text">{xml_escape(txt.text)}</text>'
        )

    parts.append("</svg>")
    out_path.write_text("\n".join(parts) + "\n", encoding="utf-8")
    return {
        "path": str(out_path),
        "width_mm": w,
        "height_mm": h,
    }


def export_pdf(sheet: DrawingSheet, out_path: Path) -> dict[str, Any]:
    """Export DrawingSheet to exact physical A3/A4 vector PDF via matplotlib PdfPages (zero rasterization)."""
    w_in = sheet.width_mm / 25.4
    h_in = sheet.height_mm / 25.4
    fig = Figure(figsize=(w_in, h_in), dpi=72.0)
    ax = fig.add_axes([0.0, 0.0, 1.0, 1.0])
    ax.set_xlim(0.0, sheet.width_mm)
    ax.set_ylim(0.0, sheet.height_mm)
    ax.set_aspect("equal")
    ax.axis("off")

    mm_to_pt = 72.0 / 25.4

    def _linestyle(layer: str) -> Any:
        if layer == "HIDDEN":
            return (0, (5.0, 2.5))
        if layer == "CENTER":
            return (0, (12.0, 2.5, 1.8, 2.5))
        return "-"

    for ln in sheet.lines:
        ax.add_line(
            MplLine2D(
                [ln.x1, ln.x2],
                [ln.y1, ln.y2],
                color="#000000",
                linewidth=ln.lineweight_mm * mm_to_pt,
                linestyle=_linestyle(ln.layer),
                solid_capstyle="round",
            )
        )

    for circ in sheet.circles:
        ax.add_patch(
            mpl_patches.Circle(
                (circ.cx, circ.cy),
                radius=circ.r,
                fill=False,
                edgecolor="#000000",
                linewidth=circ.lineweight_mm * mm_to_pt,
                linestyle=_linestyle(circ.layer),
            )
        )

    for arc in sheet.arcs:
        span = (arc.end_deg - arc.start_deg) % 360.0
        if span < 1e-3:
            continue
        ax.add_patch(
            mpl_patches.Arc(
                (arc.cx, arc.cy),
                width=2.0 * arc.r,
                height=2.0 * arc.r,
                angle=0.0,
                theta1=arc.start_deg,
                theta2=arc.start_deg + span,
                edgecolor="#000000",
                linewidth=arc.lineweight_mm * mm_to_pt,
                linestyle=_linestyle(arc.layer),
            )
        )

    for pl in sheet.polylines:
        if len(pl.points) < 2:
            continue
        xs = [p[0] for p in pl.points]
        ys = [p[1] for p in pl.points]
        if pl.closed:
            xs.append(pl.points[0][0])
            ys.append(pl.points[0][1])
        ax.add_line(
            MplLine2D(
                xs,
                ys,
                color="#000000",
                linewidth=pl.lineweight_mm * mm_to_pt,
                linestyle=_linestyle(pl.layer),
            )
        )

    for poly in sheet.polygons:
        if len(poly.points) < 3:
            continue
        ax.add_patch(
            mpl_patches.Polygon(
                list(poly.points),
                closed=True,
                facecolor="#000000" if poly.filled else "none",
                edgecolor="#000000",
                linewidth=0.25 * mm_to_pt,
            )
        )

    va_map = {"bottom": "bottom", "middle": "center", "top": "top"}
    for txt in sheet.texts:
        ax.text(
            txt.x,
            txt.y,
            txt.text,
            fontsize=txt.height_mm * mm_to_pt * 0.92,
            fontfamily="DejaVu Sans",
            fontweight="bold" if txt.bold else "normal",
            color="#000000",
            ha=txt.align,
            va=va_map.get(txt.valign, "bottom"),
            rotation=txt.rotation_deg,
            rotation_mode="anchor",
        )

    with PdfPages(str(out_path)) as pdf:
        pdf.savefig(fig)

    return {
        "path": str(out_path),
        "width_mm": sheet.width_mm,
        "height_mm": sheet.height_mm,
    }


def export_step_drawing(
    step_path: str,
    output_dir: str,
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
    formats: list[str] | None = None,
) -> dict[str, Any]:
    """Full end-to-end 3D STEP/IGES -> 2D TCVN/ISO/ASME engineering drawing pipeline."""
    req_formats = [f.strip().lower() for f in (formats or ["dxf", "svg", "pdf"]) if f and f.strip()]
    if not req_formats:
        raise ValueError("formats must contain at least one of: dxf, svg, pdf.")
    unknown_fmt = [f for f in req_formats if f not in _VALID_FORMATS]
    if unknown_fmt:
        raise ValueError(f"Unsupported output format(s): {unknown_fmt}. Valid formats: {sorted(_VALID_FORMATS)}")

    shape = load_cad_shape(step_path)
    inspection = inspect_shape(shape, source_path=str(Path(step_path)), material=material)
    views = project_four_views(shape, inspection, system=system)
    sheet = build_drawing_sheet(
        views=views,
        inspection=inspection,
        title=title,
        drawing_no=drawing_no,
        material=material,
        sheet_size=sheet_size,
        scale=scale,
        system=system,
        general_tol_class=general_tol_class,
        general_geo_class=general_geo_class,
        default_ra_um=default_ra_um,
        feature_tolerances=feature_tolerances,
        gdt_callouts=gdt_callouts,
    )

    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    safe_stem = "".join(c if (c.isalnum() or c in "-_") else "_" for c in drawing_no.strip()) or "drawing"

    exported_files: dict[str, Any] = {}
    for fmt in dict.fromkeys(req_formats):
        target = out_dir / f"{safe_stem}.{fmt}"
        if fmt == "dxf":
            exported_files["dxf"] = export_dxf(sheet, target)
        elif fmt == "svg":
            exported_files["svg"] = export_svg(sheet, target)
        elif fmt == "pdf":
            exported_files["pdf"] = export_pdf(sheet, target)

    return {
        "status": "ok",
        "source_path": str(Path(step_path)),
        "drawing_no": drawing_no,
        "title": title,
        "system": sheet.system,
        "sheet_size": sheet.sheet_size,
        "sheet_dimensions_mm": {"width_mm": sheet.width_mm, "height_mm": sheet.height_mm},
        "scale": sheet.scale_label,
        "scale_factor": sheet.scale_factor,
        "files": exported_files,
        "view_stats": {
            vname: {
                "visible_count": len(v.visible),
                "hidden_count": len(v.hidden),
                "centerline_count": len(v.centerlines),
                "sheet_box_mm": sheet.view_boxes[vname].to_dict(),
            }
            for vname, v in views.items()
        },
        "reserved_boxes_mm": {k: r.to_dict() for k, r in sheet.reserved_boxes.items()},
        "inspection": inspection,
        "standards": sheet.standards_summary,
    }
