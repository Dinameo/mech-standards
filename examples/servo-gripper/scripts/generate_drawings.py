"""
Standards-Compliant Vector PDF Engineering Drawing Generator
Uses OpenCascade HLR (HLRBRep_Algo) for exact 3D-to-2D visible/hidden line projection
and ReportLab for crisp ISO A3 vector PDFs with Vietnamese/English Unicode typography.

Generates all 7 sheets in `<example-root>/drawings/`:
  BV-01_Assembly.pdf
  BV-02_Base_Plate.pdf
  BV-03_Top_Retainer_Plate.pdf
  BV-04_Drive_Gear.pdf
  BV-05_Driven_Gear.pdf
  BV-06_Parallel_Link.pdf
  BV-07_Gripper_Jaw.pdf
"""

import math
import sys
from contextlib import suppress
from pathlib import Path

from OCP.BRepAdaptor import BRepAdaptor_Curve
from OCP.BRepLib import BRepLib
from OCP.GCPnts import GCPnts_QuasiUniformDeflection
from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt
from OCP.HLRAlgo import HLRAlgo_Projector
from OCP.HLRBRep import HLRBRep_Algo, HLRBRep_HLRToShape
from OCP.TopAbs import TopAbs_EDGE
from OCP.TopExp import TopExp_Explorer
from OCP.TopoDS import TopoDS
from reportlab.lib import colors
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

sys.path.insert(0, str(Path(__file__).parent))
from build_gripper import (
    P_GEAR_L,
    P_GEAR_R,
    P_LINK_L,
    P_LINK_R,
    PARAMS,
    build_assembly,
    jaw_opening,
)

# Register Windows Arial fonts for full Vietnamese + engineering symbol (Ø, ±, °) support
FONT_REG = "ArialUni"
FONT_BOLD = "ArialUniBold"
pdfmetrics.registerFont(TTFont(FONT_REG, r"C:\Windows\Fonts\arial.ttf"))
pdfmetrics.registerFont(TTFont(FONT_BOLD, r"C:\Windows\Fonts\arialbd.ttf"))

# A3 Landscape dimensions in mm
SHEET_W = 420.0
SHEET_H = 297.0


# ==============================================================================
# OPENCASCADE HLR 2D PROJECTION ENGINE
# ==============================================================================
def project_shape_hlr(shape, view_dir: tuple[float, float, float], x_dir: tuple[float, float, float]):
    """
    Project a build123d shape using OpenCascade HLRBRep_Algo.
    Returns (visible_polylines, hidden_polylines, (xmin, xmax, ymin, ymax)) in projected 2D mm.
    """
    ax2 = gp_Ax2(gp_Pnt(0, 0, 0), gp_Dir(*view_dir), gp_Dir(*x_dir))
    projector = HLRAlgo_Projector(ax2)

    hlr = HLRBRep_Algo()
    hlr.Add(shape.wrapped)
    hlr.Projector(projector)
    hlr.Update()
    hlr.Hide()

    hlr_shapes = HLRBRep_HLRToShape(hlr)

    def extract_polylines(compound) -> list[list[tuple[float, float]]]:
        polys = []
        if compound is None or compound.IsNull():
            return polys
        try:
            BRepLib.BuildCurves3d_s(compound)
        except AttributeError:
            BRepLib.BuildCurves3d(compound)
        exp = TopExp_Explorer(compound, TopAbs_EDGE)
        while exp.More():
            edge = TopoDS.Edge(exp.Current())
            with suppress(RuntimeError, ValueError):
                curve = BRepAdaptor_Curve(edge)
                # Discretize curve smoothly
                defl = GCPnts_QuasiUniformDeflection(curve, 0.05)
                if defl.IsDone() and defl.NbPoints() >= 2:
                    pts = []
                    for i in range(1, defl.NbPoints() + 1):
                        p = defl.Value(i)
                        pts.append((p.X(), p.Y()))
                    polys.append(pts)
            exp.Next()
        return polys

    vis = extract_polylines(hlr_shapes.VCompound()) + extract_polylines(hlr_shapes.OutLineVCompound())
    hid = extract_polylines(hlr_shapes.HCompound()) + extract_polylines(hlr_shapes.OutLineHCompound())

    all_pts = [pt for poly in (vis + hid) for pt in poly]
    if not all_pts:
        return vis, hid, (0.0, 1.0, 0.0, 1.0)
    xs = [p[0] for p in all_pts]
    ys = [p[1] for p in all_pts]
    return vis, hid, (min(xs), max(xs), min(ys), max(ys))


# Standard projection directions (Third Angle: Top above Front, Right beside Front)
# Top view: looking from +Z toward -Z -> projected (u, v) = (X, Y)
VIEW_TOP = ((0, 0, 1), (1, 0, 0))
# Front view: looking from -Y toward +Y -> projected (u, v) = (X, Z)
VIEW_FRONT = ((0, -1, 0), (1, 0, 0))
# Right view: looking from +X toward -X -> projected (u, v) = (Y, Z)
VIEW_RIGHT = ((1, 0, 0), (0, 1, 0))
# Isometric view: looking from (+1, -1, +0.9)
VIEW_ISO = ((1.0, -1.15, 0.95), (1.15, 1.0, 0.0))


# ==============================================================================
# SHEET & DRAWING HELPERS
# ==============================================================================
class DrawingSheet:
    def __init__(
        self,
        out_path: Path,
        drawing_no: str,
        title_vi: str,
        title_en: str,
        material: str,
        scale_str: str,
        sheet_num: int,
        total_sheets: int = 7,
        qty_str: str = "1",
        notes: list[str] | None = None,
    ):
        self.out_path = out_path
        self.out_path.parent.mkdir(parents=True, exist_ok=True)
        self.c = canvas.Canvas(str(out_path), pagesize=(SHEET_W * mm, SHEET_H * mm))
        self.c.setTitle(f"{drawing_no} - {title_en}")
        self.drawing_no = drawing_no
        self.title_vi = title_vi
        self.title_en = title_en
        self.material = material
        self.scale_str = scale_str
        self.sheet_num = sheet_num
        self.total_sheets = total_sheets
        self.qty_str = qty_str
        self.notes = notes or []
        self._draw_frame_and_titleblock()

    def _draw_frame_and_titleblock(self):
        c = self.c
        # Outer thin border & inner heavy frame (20 mm left binding margin, 10 mm others)
        x0, y0, x1, y1 = 20.0, 10.0, SHEET_W - 10.0, SHEET_H - 10.0
        c.setStrokeColor(colors.black)
        c.setLineWidth(0.7 * mm)
        c.rect(x0 * mm, y0 * mm, (x1 - x0) * mm, (y1 - y0) * mm)

        # Zone ticks (light)
        c.setLineWidth(0.25 * mm)
        c.setFont(FONT_REG, 7)
        cols = 8
        cw = (x1 - x0) / cols
        for i in range(cols):
            cx = x0 + (i + 0.5) * cw
            c.drawCentredString(cx * mm, (y1 + 2.2) * mm, str(i + 1))
            c.drawCentredString(cx * mm, (y0 - 4.5) * mm, str(i + 1))
            if i > 0:
                tx = x0 + i * cw
                c.line(tx * mm, y1 * mm, tx * mm, (y1 + 4) * mm)
                c.line(tx * mm, y0 * mm, tx * mm, (y0 - 4) * mm)

        rows = 6
        rh = (y1 - y0) / rows
        for j in range(rows):
            cy = y0 + (j + 0.5) * rh
            lbl = chr(ord("F") - j)
            c.drawCentredString((x0 - 5.0) * mm, (cy - 1.0) * mm, lbl)
            c.drawCentredString((x1 + 4.5) * mm, (cy - 1.0) * mm, lbl)
            if j > 0:
                ty = y0 + j * rh
                c.line(x0 * mm, ty * mm, (x0 - 4) * mm, ty * mm)
                c.line(x1 * mm, ty * mm, (x1 + 4) * mm, ty * mm)

        # Title Block (bottom-right: 175 x 44 mm)
        tb_w, tb_h = 175.0, 44.0
        tb_x = x1 - tb_w
        tb_y = y0

        c.setLineWidth(0.6 * mm)
        c.rect(tb_x * mm, tb_y * mm, tb_w * mm, tb_h * mm)

        # Horizontal dividers in title block
        c.setLineWidth(0.3 * mm)
        c.line(tb_x * mm, (tb_y + 14) * mm, x1 * mm, (tb_y + 14) * mm)
        c.line(tb_x * mm, (tb_y + 28) * mm, x1 * mm, (tb_y + 28) * mm)

        # Vertical dividers
        c.line((tb_x + 115) * mm, tb_y * mm, (tb_x + 115) * mm, (tb_y + tb_h) * mm)
        c.line((tb_x + 55) * mm, tb_y * mm, (tb_x + 55) * mm, (tb_y + 14) * mm)
        c.line((tb_x + 145) * mm, tb_y * mm, (tb_x + 145) * mm, (tb_y + 28) * mm)

        # Title block text
        c.setFillColor(colors.HexColor("#475569"))
        c.setFont(FONT_REG, 6.5)
        c.drawString((tb_x + 2.5) * mm, (tb_y + 40.5) * mm, "TÊN BẢN VẼ / TITLE")
        c.drawString((tb_x + 117.5) * mm, (tb_y + 40.5) * mm, "SỐ HIỆU / DWG NO.")
        c.drawString((tb_x + 2.5) * mm, (tb_y + 24.5) * mm, "VẬT LIỆU / MATERIAL")
        c.drawString((tb_x + 117.5) * mm, (tb_y + 24.5) * mm, "TỶ LỆ / SCALE")
        c.drawString((tb_x + 147.5) * mm, (tb_y + 24.5) * mm, "SỐ LƯỢNG / QTY")
        c.drawString((tb_x + 2.5) * mm, (tb_y + 10.5) * mm, "DUNG SAI CHUNG / GEN. TOL.")
        c.drawString((tb_x + 57.5) * mm, (tb_y + 10.5) * mm, "GÓC CHIẾU / PROJECTION")
        c.drawString((tb_x + 117.5) * mm, (tb_y + 10.5) * mm, "ĐƠN VỊ / UNITS")
        c.drawString((tb_x + 147.5) * mm, (tb_y + 10.5) * mm, "TỜ / SHEET")

        c.setFillColor(colors.black)
        c.setFont(FONT_BOLD, 10.5)
        c.drawString((tb_x + 2.5) * mm, (tb_y + 34.8) * mm, self.title_vi)
        c.setFont(FONT_REG, 8.2)
        c.drawString((tb_x + 2.5) * mm, (tb_y + 30.2) * mm, self.title_en)

        c.setFont(FONT_BOLD, 12.0)
        c.drawString((tb_x + 117.5) * mm, (tb_y + 32.0) * mm, self.drawing_no)

        c.setFont(FONT_BOLD, 9.0)
        c.drawString((tb_x + 2.5) * mm, (tb_y + 17.5) * mm, self.material)
        c.drawString((tb_x + 117.5) * mm, (tb_y + 17.5) * mm, self.scale_str)
        c.drawString((tb_x + 147.5) * mm, (tb_y + 17.5) * mm, self.qty_str)

        c.setFont(FONT_BOLD, 8.5)
        c.drawString((tb_x + 2.5) * mm, (tb_y + 3.5) * mm, "ISO 2768-mK (FDM ±0.2)")
        c.drawString((tb_x + 117.5) * mm, (tb_y + 3.5) * mm, "mm")
        c.drawString((tb_x + 147.5) * mm, (tb_y + 3.5) * mm, f"{self.sheet_num} / {self.total_sheets}")

        # Draw Third-Angle Projection symbol in (tb_x + 60..110, tb_y + 2..9)
        self._draw_third_angle_symbol(tb_x + 84.0, tb_y + 5.5)

        # Draw Notes block on bottom-left (above frame y0)
        if self.notes:
            ny = y0 + 4.0 + len(self.notes) * 4.6 + 5.0
            c.setFont(FONT_BOLD, 8.0)
            c.setFillColor(colors.black)
            c.drawString((x0 + 4.0) * mm, ny * mm, "GHI CHÚ KỸ THUẬT / NOTES:")
            c.setFont(FONT_REG, 7.5)
            for idx, line in enumerate(self.notes):
                c.drawString((x0 + 4.0) * mm, (ny - 4.8 - idx * 4.5) * mm, f"{idx + 1}. {line}")

    def _draw_third_angle_symbol(self, cx: float, cy: float):
        c = self.c
        c.saveState()
        c.setStrokeColor(colors.black)
        c.setLineWidth(0.25 * mm)
        # Concentric circles on left
        c.circle((cx - 8) * mm, cy * mm, 3.0 * mm, stroke=1, fill=0)
        c.circle((cx - 8) * mm, cy * mm, 1.5 * mm, stroke=1, fill=0)
        # Frustum on right (narrow end facing circles = Third Angle)
        p = c.beginPath()
        p.moveTo((cx - 1) * mm, (cy - 1.5) * mm)
        p.lineTo((cx + 7) * mm, (cy - 3.0) * mm)
        p.lineTo((cx + 7) * mm, (cy + 3.0) * mm)
        p.lineTo((cx - 1) * mm, (cy + 1.5) * mm)
        p.close()
        c.drawPath(p, stroke=1, fill=0)
        # Centerline
        c.setDash([3, 1.5, 0.8, 1.5], 0)
        c.setLineWidth(0.15 * mm)
        c.line((cx - 13) * mm, cy * mm, (cx + 9) * mm, cy * mm)
        c.line((cx - 8) * mm, (cy - 4.2) * mm, (cx - 8) * mm, (cy + 4.2) * mm)
        c.restoreState()

    def draw_view(
        self,
        shape,
        view_spec,
        center_mm: tuple[float, float],
        scale: float,
        label: str,
        show_hidden: bool = True,
    ):
        """
        Project shape and draw at sheet coordinates center_mm with given scale.
        Returns a mapping helper `to_sheet(u, v) -> (sx, sy)` and projected bounds `(umin, umax, vmin, vmax)`.
        """
        vis, hid, (umin, umax, vmin, vmax) = project_shape_hlr(shape, view_spec[0], view_spec[1])
        uc = 0.5 * (umin + umax)
        vc = 0.5 * (vmin + vmax)
        cx, cy = center_mm

        def to_sheet(u: float, v: float) -> tuple[float, float]:
            return (cx + (u - uc) * scale, cy + (v - vc) * scale)

        c = self.c
        # Hidden lines first (thin dashed gray)
        if show_hidden and hid:
            c.saveState()
            c.setStrokeColor(colors.HexColor("#64748b"))
            c.setLineWidth(0.16 * mm)
            c.setDash(2.2, 1.4)
            for poly in hid:
                if len(poly) < 2:
                    continue
                p = c.beginPath()
                x0, y0 = to_sheet(*poly[0])
                p.moveTo(x0 * mm, y0 * mm)
                for pt in poly[1:]:
                    x, y = to_sheet(*pt)
                    p.lineTo(x * mm, y * mm)
                c.drawPath(p, stroke=1, fill=0)
            c.restoreState()

        # Visible lines (crisp dark solid)
        c.saveState()
        c.setStrokeColor(colors.black)
        c.setLineWidth(0.32 * mm)
        c.setLineCap(1)
        c.setLineJoin(1)
        for poly in vis:
            if len(poly) < 2:
                continue
            p = c.beginPath()
            x0, y0 = to_sheet(*poly[0])
            p.moveTo(x0 * mm, y0 * mm)
            for pt in poly[1:]:
                x, y = to_sheet(*pt)
                p.lineTo(x * mm, y * mm)
            c.drawPath(p, stroke=1, fill=0)
        c.restoreState()

        # View label below view
        bottom_y = cy - 0.5 * (vmax - vmin) * scale
        c.saveState()
        c.setFillColor(colors.HexColor("#1e293b"))
        c.setFont(FONT_BOLD, 8.0)
        c.drawCentredString(cx * mm, (bottom_y - 12.5) * mm, label)
        c.restoreState()

        return to_sheet, (umin, umax, vmin, vmax)

    def _arrow(self, x: float, y: float, dx: float, dy: float):
        """Draw filled arrowhead with tip at (x, y) pointing along (dx, dy)."""
        L = 2.6
        W = 0.85
        norm = math.hypot(dx, dy)
        if norm == 0:
            return
        ux, uy = dx / norm, dy / norm
        px, py = -uy, ux
        p = self.c.beginPath()
        p.moveTo(x * mm, y * mm)
        p.lineTo((x - ux * L + px * W) * mm, (y - uy * L + py * W) * mm)
        p.lineTo((x - ux * L - px * W) * mm, (y - uy * L - py * W) * mm)
        p.close()
        self.c.drawPath(p, stroke=0, fill=1)

    def h_dim(self, p1: tuple[float, float], p2: tuple[float, float], y_dim: float, text: str):
        """Horizontal dimension in sheet mm between p1=(x1,y1) and p2=(x2,y2) at y=y_dim."""
        c = self.c
        x1, y1 = p1
        x2, y2 = p2
        if x1 > x2:
            x1, y1, x2, y2 = x2, y2, x1, y1
        c.saveState()
        c.setStrokeColor(colors.HexColor("#0f172a"))
        c.setFillColor(colors.HexColor("#0f172a"))
        c.setLineWidth(0.18 * mm)
        # Extension lines
        for x, y in ((x1, y1), (x2, y2)):
            sgn = 1.0 if y_dim >= y else -1.0
            c.line(x * mm, (y + sgn * 1.2) * mm, x * mm, (y_dim + sgn * 2.0) * mm)
        # Dimension line
        c.line(x1 * mm, y_dim * mm, x2 * mm, y_dim * mm)
        self._arrow(x1, y_dim, -1, 0)
        self._arrow(x2, y_dim, 1, 0)
        # Text
        c.setFont(FONT_REG, 7.8)
        c.drawCentredString(0.5 * (x1 + x2) * mm, (y_dim + 1.4) * mm, text)
        c.restoreState()

    def v_dim(self, p1: tuple[float, float], p2: tuple[float, float], x_dim: float, text: str):
        """Vertical dimension in sheet mm between p1=(x1,y1) and p2=(x2,y2) at x=x_dim."""
        c = self.c
        x1, y1 = p1
        x2, y2 = p2
        if y1 > y2:
            x1, y1, x2, y2 = x2, y2, x1, y1
        c.saveState()
        c.setStrokeColor(colors.HexColor("#0f172a"))
        c.setFillColor(colors.HexColor("#0f172a"))
        c.setLineWidth(0.18 * mm)
        for x, y in ((x1, y1), (x2, y2)):
            sgn = 1.0 if x_dim >= x else -1.0
            c.line((x + sgn * 1.2) * mm, y * mm, (x_dim + sgn * 2.0) * mm, y * mm)
        c.line(x_dim * mm, y1 * mm, x_dim * mm, y2 * mm)
        self._arrow(x_dim, y1, 0, -1)
        self._arrow(x_dim, y2, 0, 1)
        c.saveState()
        c.translate((x_dim - 1.5) * mm, 0.5 * (y1 + y2) * mm)
        c.rotate(90)
        c.setFont(FONT_REG, 7.8)
        c.drawCentredString(0, 0, text)
        c.restoreState()
        c.restoreState()

    def leader(self, target: tuple[float, float], elbow: tuple[float, float], text: str, align: str = "left"):
        """Leader callout with arrow at target, landing line from elbow."""
        c = self.c
        tx, ty = target
        ex, ey = elbow
        c.saveState()
        c.setStrokeColor(colors.HexColor("#0f172a"))
        c.setFillColor(colors.HexColor("#0f172a"))
        c.setLineWidth(0.18 * mm)
        c.line(tx * mm, ty * mm, ex * mm, ey * mm)
        self._arrow(tx, ty, tx - ex, ty - ey)
        shelf = 14.0 if align == "left" else -14.0
        c.line(ex * mm, ey * mm, (ex + shelf) * mm, ey * mm)
        c.setFont(FONT_REG, 7.5)
        if align == "left":
            c.drawString((ex + 1.5) * mm, (ey + 1.2) * mm, text)
        else:
            c.drawRightString((ex - 1.5) * mm, (ey + 1.2) * mm, text)
        c.restoreState()

    def balloon(self, target: tuple[float, float], pos: tuple[float, float], num: int):
        """Assembly balloon with numbered circle and leader arrow."""
        c = self.c
        tx, ty = target
        bx, by = pos
        r = 3.6
        dx, dy = bx - tx, by - ty
        dist = math.hypot(dx, dy)
        sx = bx - (dx / dist) * r if dist > 0 else bx
        sy = by - (dy / dist) * r if dist > 0 else by
        c.saveState()
        c.setStrokeColor(colors.HexColor("#0f172a"))
        c.setFillColor(colors.white)
        c.setLineWidth(0.25 * mm)
        c.line(tx * mm, ty * mm, sx * mm, sy * mm)
        c.circle(bx * mm, by * mm, r * mm, stroke=1, fill=1)
        c.setFillColor(colors.HexColor("#0f172a"))
        self._arrow(tx, ty, tx - bx, ty - by)
        c.setFont(FONT_BOLD, 7.5)
        c.drawCentredString(bx * mm, (by - 1.0) * mm, str(num))
        c.restoreState()

    def center_mark(self, pt: tuple[float, float], size: float = 3.0):
        c = self.c
        x, y = pt
        c.saveState()
        c.setStrokeColor(colors.HexColor("#dc2626"))
        c.setLineWidth(0.14 * mm)
        c.line((x - size) * mm, y * mm, (x + size) * mm, y * mm)
        c.line(x * mm, (y - size) * mm, x * mm, (y + size) * mm)
        c.restoreState()

    def draw_table(
        self,
        x_left: float,
        y_bottom: float,
        col_widths: list[float],
        headers: list[str],
        rows: list[list[str]],
        title: str = "",
        row_h: float = 5.8,
    ):
        c = self.c
        total_w = sum(col_widths)
        n_rows = len(rows)
        header_h = 6.5
        title_h = 6.5 if title else 0.0
        total_h = n_rows * row_h + header_h + title_h

        c.saveState()
        c.setStrokeColor(colors.black)
        c.setLineWidth(0.45 * mm)
        c.rect(x_left * mm, y_bottom * mm, total_w * mm, total_h * mm)

        # Title row
        y_cur = y_bottom + total_h
        if title:
            c.setFillColor(colors.HexColor("#1e293b"))
            c.rect(x_left * mm, (y_cur - title_h) * mm, total_w * mm, title_h * mm, stroke=1, fill=1)
            c.setFillColor(colors.white)
            c.setFont(FONT_BOLD, 8.0)
            c.drawCentredString((x_left + total_w / 2.0) * mm, (y_cur - title_h + 2.0) * mm, title)
            y_cur -= title_h

        # Header row
        c.setFillColor(colors.HexColor("#e2e8f0"))
        c.rect(x_left * mm, (y_cur - header_h) * mm, total_w * mm, header_h * mm, stroke=1, fill=1)
        c.setFillColor(colors.black)
        c.setFont(FONT_BOLD, 7.2)
        cx = x_left
        for w, h in zip(col_widths, headers):
            c.drawCentredString((cx + w / 2.0) * mm, (y_cur - header_h + 2.0) * mm, h)
            cx += w
        y_cur -= header_h

        # Data rows
        c.setFont(FONT_REG, 7.0)
        c.setLineWidth(0.22 * mm)
        for r_idx, row in enumerate(rows):
            ry = y_cur - (r_idx + 1) * row_h
            c.line(x_left * mm, ry * mm, (x_left + total_w) * mm, ry * mm)
            cx = x_left
            for c_idx, (w, val) in enumerate(zip(col_widths, row)):
                if c_idx == 1:  # left-align description/name
                    c.drawString((cx + 1.8) * mm, (ry + 1.8) * mm, val)
                else:
                    c.drawCentredString((cx + w / 2.0) * mm, (ry + 1.8) * mm, val)
                cx += w

        # Vertical column lines
        cx = x_left
        for w in col_widths[:-1]:
            cx += w
            c.line(cx * mm, y_bottom * mm, cx * mm, (y_bottom + total_h - title_h) * mm)
        c.restoreState()

    def save(self):
        self.c.showPage()
        self.c.save()
        print(f"Generated {self.out_path}")


# ==============================================================================
# BUILD ALL 7 ENGINEERING DRAWINGS
# ==============================================================================
def generate_all_drawings(out_dir: Path):
    assy, _parts, local_parts = build_assembly(PARAMS["theta_neutral_deg"], include_servo=True)

    # --------------------------------------------------------------------------
    # SHEET 1: BV-01 ASSEMBLY DRAWING + BOM
    # --------------------------------------------------------------------------
    s1 = DrawingSheet(
        out_dir / "BV-01_Assembly.pdf",
        drawing_no="BV-01",
        title_vi="CỤM KẸP GẮP SONG SONG DÙNG SERVO MG996R",
        title_en="MG996R 2-JAW PARALLEL SERVO GRIPPER — ASSEMBLY",
        material="PLA+ / PETG + COTS",
        scale_str="1:1",
        sheet_num=1,
        qty_str="1 BỘ",
        notes=[
            "HÀNH TRÌNH KẸP SONG SONG: ĐÓNG KÍN 0.1 mm – MỞ TỐI ĐA 64.5 mm (GÓC QUAY SERVO Δθ = 57°).",
            "LẮP ĐỘNG CƠ SERVO MG996R TỪ MẶT DƯỚI THÂN ĐẾ, CỐ ĐỊNH BẰNG 4 VÍT M3x12 + ĐAI ỐC.",
            "CÁC KHỚP XOAY M3 SIẾT VỪA TỚI BẰNG ĐAI ỐC CHỐNG TỰ THÁO (NYLOCK) ĐỂ QUAY TRƠN, KHÔNG KẸT.",
            "KHÔNG CẦN BẢN VẼ CHẾ TẠO CHO ĐỘNG CƠ SERVO MG996R VÀ BULÔNG TIÊU CHUẨN (MUA SẴN).",
        ],
    )
    sc1 = 0.85
    # Top View (upper-left)
    t_map, t_bb = s1.draw_view(assy, VIEW_TOP, (105.0, 212.0), sc1, "HÌNH CHIẾU BẰNG (TOP — TRẠNG THÁI TRUNG GIAN)")
    # Front View (lower-left)
    f_map, f_bb = s1.draw_view(assy, VIEW_FRONT, (105.0, 92.0), sc1, "HÌNH CHIẾU ĐỨNG (FRONT)")
    # Isometric View (upper-right)
    s1.draw_view(assy, VIEW_ISO, (308.0, 212.0), 0.90, "HÌNH CHIẾU TRỤC ĐO (ISOMETRIC)", show_hidden=False)

    # Key Assembly Dimensions on Top View
    s1.h_dim(t_map(t_bb[0], t_bb[3]), t_map(t_bb[1], t_bb[3]), t_map(0, t_bb[3])[1] + 9.0, "125.6 (TỔNG RỘNG TRUNG GIAN)")
    s1.v_dim(t_map(t_bb[0], t_bb[2]), t_map(t_bb[0], t_bb[3]), t_map(t_bb[0], 0)[0] - 10.0, "125.4 (TỔNG DÀI)")
    # Jaw opening at neutral pose
    op_half = jaw_opening(PARAMS["theta_neutral_deg"]) / 2.0
    s1.h_dim(t_map(-op_half, 68.0), t_map(op_half, 68.0), t_map(0, t_bb[3])[1] + 2.5, "36.6 (MỞ 0.1–64.5)")
    # Gear center distance
    s1.h_dim(t_map(P_GEAR_L[0], 0.0), t_map(P_GEAR_R[0], 0.0), t_map(0, t_bb[2])[1] - 5.0, "27.4 (CD)")
    # Overall height on Front View
    s1.v_dim(f_map(f_bb[1], f_bb[2]), f_map(f_bb[1], f_bb[3]), f_map(f_bb[1], 0)[0] + 10.0, "50.3 (CAO TỔNG)")

    # Balloons on Top View
    s1.balloon(t_map(26.0, -34.0), (175.0, 174.0), 1)    # Base Plate
    s1.balloon(t_map(0.0, -10.0), (175.0, 192.0), 2)     # Top Retainer Plate
    s1.balloon(t_map(-20.0, 14.0), (48.0, 248.0), 3)     # Drive Gear
    s1.balloon(t_map(22.0, 14.0), (175.0, 212.0), 4)     # Driven Gear
    s1.balloon(t_map(44.0, 12.0), (175.0, 228.0), 5)     # Parallel Link
    s1.balloon(t_map(24.0, 56.0), (175.0, 250.0), 6)     # Gripper Jaw
    s1.balloon(f_map(-14.0, -20.0), (42.0, 74.0), 7)     # MG996R Servo

    # BOM Table above Title Block
    s1.draw_table(
        x_left=235.0,
        y_bottom=58.0,
        col_widths=[12.0, 66.0, 26.0, 16.0, 55.0],
        headers=["STT", "TÊN CHI TIẾT / PART NAME", "BẢN VẼ", "SL", "VẬT LIỆU / GHI CHÚ"],
        rows=[
            ["1", "Thân đế gắn servo (Base Plate)", "BV-02", "1", "PLA+ / PETG (In 3D)"],
            ["2", "Tấm nắp giữ trục (Top Retainer)", "BV-03", "1", "PLA+ / PETG (In 3D)"],
            ["3", "Bánh răng chủ động (Drive Gear)", "BV-04", "1", "PLA+ / PETG (In 3D)"],
            ["4", "Bánh răng bị động (Driven Gear)", "BV-05", "1", "PLA+ / PETG (In 3D)"],
            ["5", "Thanh truyền song song (Parallel Link)", "BV-06", "2", "PLA+ / PETG (In 3D)"],
            ["6", "Má kẹp đối xứng (Gripper Jaw L/R)", "BV-07", "2", "PLA+ / PETG (1L + 1R)"],
            ["7", "Động cơ Servo MG996R + Horn tròn", "COTS", "1", "Mua sẵn (Standard 40x20)"],
            ["8", "Vít M3x20 + Đai ốc Nylock (khớp quay)", "COTS", "9", "Inox 304 (5 thân + 4 ngàm)"],
            ["9", "Vít M3x12 (gắn servo) + M2x8 (horn)", "COTS", "8", "4x M3 + 4x M2 (Inox 304)"],
        ],
        title="BẢNG KÊ CHI TIẾT / BILL OF MATERIALS (BOM)",
        row_h=5.6,
    )
    s1.save()

    # --------------------------------------------------------------------------
    # SHEET 2: BV-02 BASE PLATE
    # --------------------------------------------------------------------------
    base = local_parts["Base_Plate"]
    s2 = DrawingSheet(
        out_dir / "BV-02_Base_Plate.pdf",
        drawing_no="BV-02",
        title_vi="THÂN ĐẾ GẮN SERVO",
        title_en="BASE PLATE / MG996R SERVO MOUNT",
        material="PLA+ / PETG (INFILL >= 40%)",
        scale_str="1.5:1",
        sheet_num=2,
        qty_str="1",
        notes=[
            "HƯỚNG IN 3D: ĐẶT MẶT DƯỚI TẤM CHÍNH (HOẶC MẶT VAI SERVO) NẰM PHẲNG, DÙNG SUPPORT NHẸ Ở VAI DƯỚI.",
            "CÁC LỖ Ø3.4 DÙNG CHO VÍT M3 (KHE HỞ LẮP TRƠN IN 3D); 2 LỖ Ø4.4 DÙNG BẮT MẶT BÍCH ROBOT M4.",
            "HỐC LẮP SERVO 41.4 x 20.4 ĐÃ CỘNG DUNG SAI LẮP RÁP +0.7 mm CHO MG996R.",
        ],
    )
    sc2 = 1.5
    t2, b2 = s2.draw_view(base, VIEW_TOP, (142.0, 198.0), sc2, "HÌNH CHIẾU BẰNG (TOP)")
    f2, bf2 = s2.draw_view(base, VIEW_FRONT, (142.0, 88.0), sc2, "HÌNH CHIẾU ĐỨNG (FRONT)")
    _r2, _br2 = s2.draw_view(base, VIEW_RIGHT, (295.0, 88.0), sc2, "HÌNH CHIẾU CẠNH (RIGHT)")
    s2.draw_view(base, VIEW_ISO, (325.0, 200.0), 1.35, "HÌNH CHIẾU TRỤC ĐO (ISO)", show_hidden=False)

    # Center marks on key holes
    sc_x = P_GEAR_L[0]
    sc_y = PARAMS["servo_shaft_from_front"] - PARAMS["servo_cutout_l"] / 2.0
    for pt in (P_GEAR_R, P_LINK_L, P_LINK_R, PARAMS["pillar_1"], PARAMS["pillar_2"], (-15.0, -43.0), (15.0, -43.0)):
        s2.center_mark(t2(*pt), 2.5)

    # Dimensions on Top View
    s2.h_dim(t2(b2[0], b2[3]), t2(b2[1], b2[3]), t2(0, b2[3])[1] + 10.0, "81.4")
    s2.v_dim(t2(b2[0], b2[2]), t2(b2[0], b2[3]), t2(b2[0], 0)[0] - 12.0, "67.65")
    s2.h_dim(t2(P_LINK_L[0], P_LINK_L[1]), t2(P_LINK_R[0], P_LINK_R[1]), t2(0, b2[3])[1] + 2.5, "65.4 (TÂM KHỚP NGOÀI)")
    s2.h_dim(t2(-15.0, -43.0), t2(15.0, -43.0), t2(0, b2[2])[1] - 6.0, "30.0 (2x Ø4.4 THRU)")
    s2.leader(t2(sc_x - 10.2, sc_y + 10.0), (62.0, 234.0), "HỐC SERVO 41.4 x 20.4", align="right")
    s2.leader(t2(P_GEAR_R[0], P_GEAR_R[1]), (220.0, 234.0), "5x Ø3.4 THRU (M3)", align="left")
    s2.leader(t2(sc_x - 5.0, sc_y + 24.75), (62.0, 252.0), "4x Ø3.4 (49.5 x 10.0)", align="right")

    # Dimensions on Front View
    s2.v_dim(f2(bf2[1], bf2[2]), f2(bf2[1], bf2[3]), f2(bf2[1], 0)[0] + 10.0, "16.3")
    s2.v_dim(f2(bf2[0], 0.0), f2(bf2[0], 5.0), f2(bf2[0], 0)[0] - 8.0, "5.0")
    s2.v_dim(f2(bf2[0], -4.5), f2(bf2[0], 0.0), f2(bf2[0], 0)[0] - 16.0, "4.5")
    s2.save()

    # --------------------------------------------------------------------------
    # SHEET 3: BV-03 TOP RETAINER PLATE
    # --------------------------------------------------------------------------
    top_p = local_parts["Top_Retainer_Plate"]
    s3 = DrawingSheet(
        out_dir / "BV-03_Top_Retainer_Plate.pdf",
        drawing_no="BV-03",
        title_vi="TẤM NẮP GIỮ TRỤC TRÊN",
        title_en="TOP RETAINER PLATE",
        material="PLA+ / PETG (INFILL >= 40%)",
        scale_str="1.8:1",
        sheet_num=3,
        qty_str="1",
        notes=[
            "HƯỚNG IN 3D: LẬT NGỬA MẶT PHẲNG TRÊN XUỐNG BÀN IN (KHÔNG CẦN SUPPORT).",
            "3 VÒNG ĐỆM TỲ DƯỚI CAO 0.4 mm (Ø8.4) ĐỒNG TÂM VỚI CÁC LỖ TRỤC QUAY M3.",
            "LỖ Ø8.0 DÙNG ĐỂ ĐƯA TÔ-VÍT SIẾT VÍT CỐ ĐỊNH TAY ĐÒN SERVO MG996R.",
        ],
    )
    sc3 = 1.8
    t3, b3 = s3.draw_view(top_p, VIEW_TOP, (140.0, 198.0), sc3, "HÌNH CHIẾU BẰNG (TOP)")
    f3, bf3 = s3.draw_view(top_p, VIEW_FRONT, (140.0, 92.0), sc3, "HÌNH CHIẾU ĐỨNG (FRONT)")
    _r3, _br3 = s3.draw_view(top_p, VIEW_RIGHT, (295.0, 92.0), sc3, "HÌNH CHIẾU CẠNH (RIGHT)")
    s3.draw_view(top_p, VIEW_ISO, (325.0, 200.0), 1.6, "HÌNH CHIẾU TRỤC ĐO (ISO)", show_hidden=False)

    for pt in (P_GEAR_L, P_GEAR_R, P_LINK_L, P_LINK_R, PARAMS["pillar_1"], PARAMS["pillar_2"]):
        s3.center_mark(t3(*pt), 2.5)

    s3.h_dim(t3(b3[0], b3[3]), t3(b3[1], b3[3]), t3(0, b3[3])[1] + 10.0, "79.4")
    s3.v_dim(t3(b3[0], b3[2]), t3(b3[0], b3[3]), t3(b3[0], 0)[0] - 11.0, "44.0")
    s3.h_dim(t3(P_GEAR_L[0], 0.0), t3(P_GEAR_R[0], 0.0), t3(0, b3[3])[1] + 2.5, "27.4")
    s3.leader(t3(P_GEAR_L[0], P_GEAR_L[1]), (68.0, 258.0), "Ø8.0 THRU (LỖ VÍT SERVO)", align="left")
    s3.leader(t3(P_GEAR_R[0], P_GEAR_R[1]), (220.0, 236.0), "5x Ø3.4 THRU (M3)", align="left")
    s3.leader(t3(-7.0, -17.0), (220.0, 172.0), "RÃNH GIẢM KHỐI LƯỢNG 20 x 9", align="left")
    s3.v_dim(f3(bf3[1], bf3[2]), f3(bf3[1], bf3[3]), f3(bf3[1], 0)[0] + 10.0, "4.4 (TẤM 4.0 + GỜ 0.4)")
    s3.save()

    # --------------------------------------------------------------------------
    # SHEET 4: BV-04 DRIVE GEAR & CRANK
    # --------------------------------------------------------------------------
    dg = local_parts["Drive_Gear"]
    s4 = DrawingSheet(
        out_dir / "BV-04_Drive_Gear.pdf",
        drawing_no="BV-04",
        title_vi="BÁNH RĂNG CHỦ ĐỘNG + TAY QUAY",
        title_en="DRIVE GEAR & INTEGRAL CRANK ARM",
        material="PLA+ / PETG (INFILL >= 60%, 4 WALLS)",
        scale_str="2:1",
        sheet_num=4,
        qty_str="1",
        notes=[
            "HƯỚNG IN 3D: ĐẶT MẶT TRÊN XUỐNG BÀN IN ĐỂ HỐC SERVO HORN HƯỚNG LÊN TRÊN (KHÔNG CẦN SUPPORT).",
            "HỐC TRÒN Ø20.4 SÂU 2.2 mm LẮP TAY ĐÒN TRÒN TIÊU CHUẨN MG996R; 4x Ø2.2 BẮT VÍT M2.",
            "BIÊN DẠNG RĂNG THÂN KHAI ĐÃ TÍCH HỢP KHE HỞ CẠNH RĂNG CHO MÁY IN FDM ĐẦU PHUN 0.4 mm.",
        ],
    )
    sc4 = 2.0
    t4, b4 = s4.draw_view(dg, VIEW_TOP, (92.0, 192.0), sc4, "HÌNH CHIẾU BẰNG (TOP)")
    f4, bf4 = s4.draw_view(dg, VIEW_FRONT, (92.0, 78.0), sc4, "HÌNH CHIẾU ĐỨNG (FRONT)")
    _r4, _br4 = s4.draw_view(dg, VIEW_RIGHT, (195.0, 78.0), 1.5, "HÌNH CHIẾU CẠNH (RIGHT, 1.5:1)")
    s4.draw_view(dg, VIEW_ISO, (320.0, 210.0), 1.8, "HÌNH CHIẾU TRỤC ĐO (ISO)", show_hidden=False)

    s4.center_mark(t4(0.0, 0.0), 3.5)
    s4.center_mark(t4(0.0, 42.0), 2.5)
    s4.h_dim(t4(b4[0], b4[3]), t4(b4[1], b4[3]), t4(0, b4[3])[1] + 8.0, "Ø30.0 (ĐỈNH RĂNG)")
    s4.v_dim(t4(b4[0], 0.0), t4(b4[0], 42.0), t4(b4[0], 0)[0] - 10.0, "42.0 ±0.1")
    s4.v_dim(t4(b4[0], b4[2]), t4(b4[0], b4[3]), t4(b4[0], 0)[0] - 22.0, "62.35")
    s4.leader(t4(0.0, 42.0), (140.0, 250.0), "Ø3.4 THRU (R5.5, RỘNG TAY 9.0)", align="left")
    s4.leader(t4(0.0, 26.5), (140.0, 218.0), "RÃNH 14.0 x 3.6 THRU", align="left")
    s4.leader(t4(5.0, 5.0), (140.0, 186.0), "4x Ø2.2 ON PCD Ø14.0", align="left")
    s4.leader(t4(0.0, 0.0), (140.0, 162.0), "Ø6.2 THRU / HỐC Ø20.4 x 2.2", align="left")
    s4.v_dim(f4(bf4[1], bf4[2]), f4(bf4[1], bf4[3]), f4(bf4[1], 0)[0] + 10.0, "6.0")

    s4.draw_table(
        x_left=255.0,
        y_bottom=62.0,
        col_widths=[95.0, 60.0],
        headers=["THÔNG SỐ BÁNH RĂNG / GEAR SPEC", "GIÁ TRỊ"],
        rows=[
            ["Mô-đun (Module m)", "1.5 mm"],
            ["Số răng (Number of Teeth Z)", "18"],
            ["Góc ăn khớp (Pressure Angle α)", "20°"],
            ["Đường kính vòng chia (Pitch Dia d)", "Ø27.0 mm"],
            ["Đường kính đỉnh răng (Tip Dia da)", "Ø30.0 mm"],
            ["Đường kính chân răng (Root Dia df)", "Ø23.25 mm"],
            ["Khoảng cách trục lắp (Center Dist a)", "27.4 mm (FDM)"],
        ],
        title="BẢNG THÔNG SỐ BÁNH RĂNG THÂN KHAI",
        row_h=5.8,
    )
    s4.save()

    # --------------------------------------------------------------------------
    # SHEET 5: BV-05 DRIVEN GEAR & CRANK
    # --------------------------------------------------------------------------
    dv = local_parts["Driven_Gear"]
    s5 = DrawingSheet(
        out_dir / "BV-05_Driven_Gear.pdf",
        drawing_no="BV-05",
        title_vi="BÁNH RĂNG BỊ ĐỘNG + TAY QUAY",
        title_en="DRIVEN GEAR & INTEGRAL CRANK ARM",
        material="PLA+ / PETG (INFILL >= 60%, 4 WALLS)",
        scale_str="2:1",
        sheet_num=5,
        qty_str="1",
        notes=[
            "HƯỚNG IN 3D: ĐẶT NẰM PHẲNG TRÊN BÀN IN (KHÔNG CẦN SUPPORT).",
            "RĂNG LỆCH PHA +10° (1/2 BƯỚC RĂNG) SO VỚI BÁNH RĂNG CHỦ ĐỘNG ĐỂ ĂN KHỚP ĐỐI XỨNG.",
            "CẢ 2 LỖ TRỤC QUAY Ø3.4 THRU LẮP TRƠN VỚI VÍT M3.",
        ],
    )
    sc5 = 2.0
    t5, b5 = s5.draw_view(dv, VIEW_TOP, (92.0, 192.0), sc5, "HÌNH CHIẾU BẰNG (TOP)")
    f5, bf5 = s5.draw_view(dv, VIEW_FRONT, (92.0, 78.0), sc5, "HÌNH CHIẾU ĐỨNG (FRONT)")
    _r5, _br5 = s5.draw_view(dv, VIEW_RIGHT, (195.0, 78.0), 1.5, "HÌNH CHIẾU CẠNH (RIGHT, 1.5:1)")
    s5.draw_view(dv, VIEW_ISO, (320.0, 210.0), 1.8, "HÌNH CHIẾU TRỤC ĐO (ISO)", show_hidden=False)

    s5.center_mark(t5(0.0, 0.0), 3.5)
    s5.center_mark(t5(0.0, 42.0), 2.5)
    s5.h_dim(t5(b5[0], b5[3]), t5(b5[1], b5[3]), t5(0, b5[3])[1] + 8.0, "Ø30.0 (ĐỈNH RĂNG)")
    s5.v_dim(t5(b5[0], 0.0), t5(b5[0], 42.0), t5(b5[0], 0)[0] - 10.0, "42.0 ±0.1")
    s5.v_dim(t5(b5[0], b5[2]), t5(b5[0], b5[3]), t5(b5[0], 0)[0] - 22.0, "62.5")
    s5.leader(t5(0.0, 42.0), (140.0, 248.0), "2x Ø3.4 THRU (M3, RỘNG TAY 9.0)", align="left")
    s5.leader(t5(0.0, 26.5), (140.0, 212.0), "RÃNH 14.0 x 3.6 THRU", align="left")
    s5.v_dim(f5(bf5[1], bf5[2]), f5(bf5[1], bf5[3]), f5(bf5[1], 0)[0] + 10.0, "6.0")

    s5.draw_table(
        x_left=255.0,
        y_bottom=62.0,
        col_widths=[95.0, 60.0],
        headers=["THÔNG SỐ BÁNH RĂNG / GEAR SPEC", "GIÁ TRỊ"],
        rows=[
            ["Mô-đun (Module m)", "1.5 mm"],
            ["Số răng (Number of Teeth Z)", "18"],
            ["Góc ăn khớp (Pressure Angle α)", "20°"],
            ["Đường kính vòng chia (Pitch Dia d)", "Ø27.0 mm"],
            ["Đường kính đỉnh răng (Tip Dia da)", "Ø30.0 mm"],
            ["Góc lệch pha ăn khớp (Phase)", "+10.0° (1/2 bước)"],
            ["Khoảng cách trục lắp (Center Dist a)", "27.4 mm (FDM)"],
        ],
        title="BẢNG THÔNG SỐ BÁNH RĂNG THÂN KHAI",
        row_h=5.8,
    )
    s5.save()

    # --------------------------------------------------------------------------
    # SHEET 6: BV-06 PARALLEL LINK (QTY: 2)
    # --------------------------------------------------------------------------
    lnk = local_parts["Parallel_Link"]
    s6 = DrawingSheet(
        out_dir / "BV-06_Parallel_Link.pdf",
        drawing_no="BV-06",
        title_vi="THANH TRUYỀN SONG SONG",
        title_en="PARALLEL LINKAGE ARM",
        material="PLA+ / PETG (INFILL >= 50%, 4 WALLS)",
        scale_str="2.5:1",
        sheet_num=6,
        qty_str="2",
        notes=[
            "CHẾ TẠO 2 CHI TIẾT GIỐNG NHAU (CHO BÊN TRÁI VÀ BÊN PHẢI).",
            "KHOẢNG CÁCH TÂM 2 LỖ 42.0 ±0.1 PHẢI ĐỒNG NHẤT VỚI TAY QUAY BÁNH RĂNG ĐỂ GIỮ MÁ KẸP SONG SONG.",
            "HƯỚNG IN 3D: NẰM PHẲNG TRÊN BÀN IN (KHÔNG CẦN SUPPORT).",
        ],
    )
    sc6 = 2.5
    t6, b6 = s6.draw_view(lnk, VIEW_TOP, (105.0, 192.0), sc6, "HÌNH CHIẾU BẰNG (TOP)")
    f6, bf6 = s6.draw_view(lnk, VIEW_FRONT, (105.0, 82.0), sc6, "HÌNH CHIẾU ĐỨNG (FRONT)")
    _r6, _br6 = s6.draw_view(lnk, VIEW_RIGHT, (235.0, 82.0), sc6, "HÌNH CHIẾU CẠNH (RIGHT)")
    s6.draw_view(lnk, VIEW_ISO, (320.0, 195.0), 2.3, "HÌNH CHIẾU TRỤC ĐO (ISO)", show_hidden=False)

    s6.center_mark(t6(0.0, 0.0), 3.0)
    s6.center_mark(t6(0.0, 42.0), 3.0)
    s6.v_dim(t6(b6[0], 0.0), t6(b6[0], 42.0), t6(b6[0], 0)[0] - 10.0, "42.0 ±0.1")
    s6.v_dim(t6(b6[0], b6[2]), t6(b6[0], b6[3]), t6(b6[0], 0)[0] - 22.0, "53.0")
    s6.h_dim(t6(-5.5, 42.0), t6(5.5, 42.0), t6(0, b6[3])[1] + 7.0, "11.0 (R5.5)")
    s6.h_dim(t6(-4.5, 21.0), t6(4.5, 21.0), t6(0, b6[2])[1] - 7.0, "9.0")
    s6.leader(t6(0.0, 42.0), (140.0, 246.0), "2x Ø3.4 THRU (M3)", align="left")
    s6.leader(t6(0.0, 21.0), (140.0, 196.0), "RÃNH 22.0 x 3.6 THRU", align="left")
    s6.v_dim(f6(bf6[1], bf6[2]), f6(bf6[1], bf6[3]), f6(bf6[1], 0)[0] + 10.0, "6.0")
    s6.save()

    # --------------------------------------------------------------------------
    # SHEET 7: BV-07 GRIPPER JAW (MIRROR PAIR L/R)
    # --------------------------------------------------------------------------
    jaw_r = local_parts["Gripper_Jaw_R"]
    s7 = DrawingSheet(
        out_dir / "BV-07_Gripper_Jaw.pdf",
        drawing_no="BV-07",
        title_vi="MÁ KẸP SONG SONG (TRÁI / PHẢI)",
        title_en="GRIPPER JAW — MIRROR PAIR (1L + 1R)",
        material="PLA+ / PETG (INFILL >= 50%, 4 WALLS)",
        scale_str="2:1",
        sheet_num=7,
        qty_str="2 (1L+1R)",
        notes=[
            "HÌNH VẼ THỂ HIỆN MÁ KẸP PHẢI (R); MÁ KẸP TRÁI (L) LẤY ĐỐI XỨNG GƯƠNG QUA MẶT PHẲNG YZ (CÓ SẴN FILE STL RIÊNG).",
            "HƯỚNG IN 3D: LẬT ÚP MẶT TRÊN (Z=16.8) XUỐNG BÀN IN ĐỂ KHÔNG CẦN SUPPORT Ở TAI BẮT KHỚP.",
            "MẶT KẸP CÓ 5 RÃNH CHỮ V CHỐNG TRƯỢT (BƯỚC 5.5 mm, SÂU 1.4 mm), KẸP TỐT VẬT PHẲNG VÀ TRÒN.",
        ],
    )
    sc7 = 2.0
    t7, b7 = s7.draw_view(jaw_r, VIEW_TOP, (128.0, 198.0), sc7, "HÌNH CHIẾU BẰNG (TOP — MÁ PHẢI)")
    f7, bf7 = s7.draw_view(jaw_r, VIEW_FRONT, (128.0, 92.0), sc7, "HÌNH CHIẾU ĐỨNG (FRONT)")
    _r7, _br7 = s7.draw_view(jaw_r, VIEW_RIGHT, (270.0, 92.0), sc7, "HÌNH CHIẾU CẠNH (RIGHT)")
    s7.draw_view(jaw_r, VIEW_ISO, (322.0, 200.0), 1.8, "HÌNH CHIẾU TRỤC ĐO (ISO)", show_hidden=False)

    s7.center_mark(t7(0.0, 0.0), 2.8)
    s7.center_mark(t7(19.0, -11.0), 2.8)
    s7.h_dim(t7(b7[0], b7[3]), t7(b7[1], b7[3]), t7(0, b7[3])[1] + 9.0, "44.5")
    s7.v_dim(t7(b7[0], b7[2]), t7(b7[0], b7[3]), t7(b7[0], 0)[0] - 12.0, "59.0")
    s7.h_dim(t7(0.0, 0.0), t7(19.0, -11.0), t7(0, b7[2])[1] - 7.0, "19.0 ±0.1")
    s7.v_dim(t7(19.0, -11.0), t7(19.0, 0.0), t7(b7[1], 0)[0] + 9.0, "11.0 ±0.1")
    s7.v_dim(t7(-19.5, 10.0), t7(-19.5, 42.0), t7(b7[0], 0)[0] - 24.0, "32.0 (NGÀM)")
    s7.leader(t7(19.0, -11.0), (204.0, 158.0), "2x Ø3.4 THRU (M3)", align="left")
    s7.leader(t7(-19.5, 26.0), (146.0, 232.0), "5x RÃNH V (BƯỚC 5.5, SÂU 1.4)", align="left")
    s7.v_dim(f7(bf7[1], bf7[2]), f7(bf7[1], bf7[3]), f7(bf7[1], 0)[0] + 10.0, "16.8")
    s7.v_dim(f7(bf7[1], 11.8), f7(bf7[1], 16.8), f7(bf7[1], 0)[0] + 22.0, "5.0")
    s7.save()


if __name__ == "__main__":
    out_dir = Path(__file__).resolve().parent.parent / "drawings"
    generate_all_drawings(out_dir)
