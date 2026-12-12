"""Comprehensive tests for the 3D STEP-to-2D TCVN/ISO/ASME CAD pipeline (`mech-standards[cad]`)."""

from __future__ import annotations

import asyncio
import json
import math
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

import ezdxf
import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from OCP.BRepAdaptor import BRepAdaptor_Curve
from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut, BRepAlgoAPI_Fuse
from OCP.BRepFilletAPI import BRepFilletAPI_MakeFillet
from OCP.BRepPrimAPI import (
    BRepPrimAPI_MakeBox,
    BRepPrimAPI_MakeCone,
    BRepPrimAPI_MakeCylinder,
)
from OCP.GeomAbs import GeomAbs_Line
from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt
from OCP.IFSelect import IFSelect_RetDone
from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer
from OCP.TopAbs import TopAbs_EDGE
from OCP.TopExp import TopExp_Explorer
from OCP.TopoDS import TopoDS, TopoDS_Shape

from mech_standards.cad import (
    CAD_INSTALL_HINT,
    ensure_cad_dependencies,
    export_step_drawing,
    inspect_step_model,
)
from mech_standards.cad.layout import (
    SHEET_TEMPLATES,
    STANDARD_SCALES,
    DrawingSheet,
    Rect2D,
    build_drawing_sheet,
)
from mech_standards.cad.projector import project_four_views
from mech_standards.cad.step_reader import (
    _silence_occt_messenger,
    inspect_shape,
    load_cad_shape,
)


def _to_edge(shape: TopoDS_Shape) -> Any:
    fn = getattr(TopoDS, "Edge_s", TopoDS.Edge)
    return fn(shape)


def _write_step(shape: TopoDS_Shape, path: Path) -> Path:
    _silence_occt_messenger()
    writer = STEPControl_Writer()
    writer.Transfer(shape, STEPControl_AsIs)
    status = writer.Write(str(path))
    assert status == IFSelect_RetDone
    return path


def _build_l_bracket_step(path: Path) -> Path:
    """Build L-Bracket: 100x60x80 mm, wall 12 mm, inner fillet R8, horizontal bore Ø20, 2xØ11 base holes."""
    # Base plate: X=0..100, Y=0..60, Z=0..12
    base = BRepPrimAPI_MakeBox(gp_Pnt(0.0, 0.0, 0.0), 100.0, 60.0, 12.0).Shape()
    # Vertical wall: X=0..12, Y=0..60, Z=0..80
    wall = BRepPrimAPI_MakeBox(gp_Pnt(0.0, 0.0, 0.0), 12.0, 60.0, 80.0).Shape()
    fused = BRepAlgoAPI_Fuse(base, wall).Shape()

    # Apply R8 inner corner fillet along line x=12, z=12, y in [0, 60]
    fillet = BRepFilletAPI_MakeFillet(fused)
    exp = TopExp_Explorer(fused, TopAbs_EDGE)
    while exp.More():
        edge = _to_edge(exp.Current())
        curve = BRepAdaptor_Curve(edge)
        if curve.GetType() == GeomAbs_Line:
            p1 = curve.Value(curve.FirstParameter())
            p2 = curve.Value(curve.LastParameter())
            if (
                abs(p1.X() - 12.0) < 1e-3
                and abs(p2.X() - 12.0) < 1e-3
                and abs(p1.Z() - 12.0) < 1e-3
                and abs(p2.Z() - 12.0) < 1e-3
            ):
                fillet.Add(8.0, edge)
        exp.Next()
    bracket = fillet.Shape()

    # Horizontal bore Ø20 through vertical wall at y=30, z=50
    bore = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(-5.0, 30.0, 50.0), gp_Dir(1.0, 0.0, 0.0)), 10.0, 30.0).Shape()
    bracket = BRepAlgoAPI_Cut(bracket, bore).Shape()

    # 2xØ11 mounting holes through base plate at x=65, y=18 and y=42
    for hy in (18.0, 42.0):
        hole = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(65.0, hy, -5.0), gp_Dir(0.0, 0.0, 1.0)), 5.5, 25.0).Shape()
        bracket = BRepAlgoAPI_Cut(bracket, hole).Shape()

    return _write_step(bracket, path)


def _build_stepped_shaft_step(path: Path) -> Path:
    """Build Stepped Shaft along X: Ø40 (L=30) -> 1:10 taper Ø40..Ø30 (L=100) -> Ø30 (L=30) -> Ø20 (L=30)."""
    s1 = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(0.0, 0.0, 0.0), gp_Dir(1.0, 0.0, 0.0)), 20.0, 30.0).Shape()
    # 1:10 taper: D=40 (R=20), d=30 (R=15), L=100 => C = (40-30)/100 = 0.1 = 1:10
    cone = BRepPrimAPI_MakeCone(gp_Ax2(gp_Pnt(30.0, 0.0, 0.0), gp_Dir(1.0, 0.0, 0.0)), 20.0, 15.0, 100.0).Shape()
    s2 = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(130.0, 0.0, 0.0), gp_Dir(1.0, 0.0, 0.0)), 15.0, 30.0).Shape()
    s3 = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(160.0, 0.0, 0.0), gp_Dir(1.0, 0.0, 0.0)), 10.0, 30.0).Shape()

    shaft = BRepAlgoAPI_Fuse(s1, cone).Shape()
    shaft = BRepAlgoAPI_Fuse(shaft, s2).Shape()
    shaft = BRepAlgoAPI_Fuse(shaft, s3).Shape()
    return _write_step(shaft, path)


def _build_flanged_plate_step(path: Path) -> Path:
    """Build Flanged Bearing Plate: Ø100 flange (t=20), central bore Ø40, 4xØ10 bolt circle (PCD 70)."""
    flange = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(0.0, 0.0, 0.0), gp_Dir(0.0, 0.0, 1.0)), 50.0, 20.0).Shape()
    bore = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(0.0, 0.0, -5.0), gp_Dir(0.0, 0.0, 1.0)), 20.0, 30.0).Shape()
    part = BRepAlgoAPI_Cut(flange, bore).Shape()

    pcd_r = 35.0
    for angle_deg in (45.0, 135.0, 225.0, 315.0):
        rad = math.radians(angle_deg)
        hx = pcd_r * math.cos(rad)
        hy = pcd_r * math.sin(rad)
        bolt = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(hx, hy, -5.0), gp_Dir(0.0, 0.0, 1.0)), 5.0, 30.0).Shape()
        part = BRepAlgoAPI_Cut(part, bolt).Shape()

    return _write_step(part, path)


@pytest.fixture(scope="module")
def cad_fixtures(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Path]:
    base = tmp_path_factory.mktemp("step_fixtures")
    return {
        "l_bracket": _build_l_bracket_step(base / "l_bracket.step"),
        "stepped_shaft": _build_stepped_shaft_step(base / "stepped_shaft.step"),
        "flanged_plate": _build_flanged_plate_step(base / "flanged_plate.step"),
    }


def _assert_zero_overlap_layout(export_res: dict[str, Any]) -> None:
    """Verify all 4 views + reserved title/notes blocks stay inside the sheet border with zero collisions."""
    sheet_w = export_res["sheet_dimensions_mm"]["width_mm"]
    sheet_h = export_res["sheet_dimensions_mm"]["height_mm"]
    border = Rect2D(20.0, 10.0, sheet_w - 10.0, sheet_h - 10.0)

    view_rects = {
        k: Rect2D(**v["sheet_box_mm"]) for k, v in export_res["view_stats"].items()
    }
    res_rects = {
        k: Rect2D(**v) for k, v in export_res["reserved_boxes_mm"].items()
    }

    for vname, vr in view_rects.items():
        assert vr.inside(border), f"View '{vname}' {vr} exceeds sheet border {border}"

    # No two orthographic views overlap each other
    ortho_names = ["front", "top", "side"]
    for i, a in enumerate(ortho_names):
        for b in ortho_names[i + 1 :]:
            assert not view_rects[a].overlaps(view_rects[b]), f"Views {a} and {b} overlap!"

    # No orthographic view overlaps Title Block, Technical Notes, Isometric box, or Roughness box
    for vname in ortho_names:
        for rname, rr in res_rects.items():
            assert not view_rects[vname].overlaps(rr), f"View '{vname}' overlaps reserved '{rname}'!"


def _extract_pdf_mediabox(pdf_path: Path) -> tuple[float, float]:
    raw = pdf_path.read_bytes()
    assert raw.startswith(b"%PDF-"), "PDF must start with %PDF- header"
    match = re.search(rb"/MediaBox\s*\[\s*0(?:\.0+)?\s+0(?:\.0+)?\s+([0-9.]+)\s+([0-9.]+)\s*\]", raw)
    assert match is not None, "PDF MediaBox not found"
    return float(match.group(1)), float(match.group(2))


# ---------------------------------------------------------------------------
# 1. Feature Extraction Tests (all 3 STEP fixtures)
# ---------------------------------------------------------------------------
def test_inspect_l_bracket_features(cad_fixtures: dict[str, Path]) -> None:
    res = inspect_step_model(str(cad_fixtures["l_bracket"]), material="C45")
    bbox = res["bounding_box"]
    assert bbox["length_mm"] == pytest.approx(100.0, abs=0.05)
    assert bbox["width_mm"] == pytest.approx(60.0, abs=0.05)
    assert bbox["height_mm"] == pytest.approx(80.0, abs=0.05)
    assert res["density_g_cm3"] == 7.85
    assert res["volume_mm3"] > 100_000.0
    assert res["mass_kg"] == pytest.approx(res["volume_mm3"] * 7.85e-6, rel=1e-3)

    # Holes: 1x Ø20 bore + 2x Ø11 mounting holes
    hole_diams = sorted(round(h["diameter_mm"], 1) for h in res["holes"])
    assert hole_diams == [11.0, 11.0, 20.0]
    assert all(h["is_full_circle"] for h in res["holes"])
    assert all(h["is_through_approx"] for h in res["holes"])

    # Fillet: R8 inner fillet
    fillet_radii = [round(fl["radius_mm"], 1) for fl in res["fillets"]]
    assert 8.0 in fillet_radii

    # Datum candidates A and B suggested on orthogonal planar faces
    suggested = {d["suggested_datum"] for d in res["datum_candidates"] if d["suggested_datum"]}
    assert "A" in suggested and "B" in suggested


def test_inspect_stepped_shaft_taper_and_cylinders(cad_fixtures: dict[str, Path]) -> None:
    res = inspect_step_model(str(cad_fixtures["stepped_shaft"]), material="Al6061")
    bbox = res["bounding_box"]
    assert bbox["length_mm"] == pytest.approx(190.0, abs=0.05)
    assert bbox["width_mm"] == pytest.approx(40.0, abs=0.05)
    assert bbox["height_mm"] == pytest.approx(40.0, abs=0.05)
    assert res["density_g_cm3"] == 2.70

    # External cylinders: Ø40, Ø30, Ø20 (zero internal holes)
    assert res["holes"] == []
    cyl_diams = sorted(round(c["diameter_mm"], 1) for c in res["cylinders"])
    assert cyl_diams == [20.0, 30.0, 40.0]

    # Exact 1:10 taper cone verified via engine.calc_taper
    assert len(res["cones"]) == 1
    cone = res["cones"][0]
    assert cone["large_diameter_mm"] == pytest.approx(40.0, abs=0.05)
    assert cone["small_diameter_mm"] == pytest.approx(30.0, abs=0.05)
    assert cone["length_mm"] == pytest.approx(100.0, abs=0.05)
    assert cone["taper_ratio_1_to_k"] == "1:10"
    assert cone["half_angle_deg"] == pytest.approx(2.862405, abs=0.01)


def test_inspect_flanged_plate_features(cad_fixtures: dict[str, Path]) -> None:
    res = inspect_step_model(str(cad_fixtures["flanged_plate"]), material="SUS304")
    bbox = res["bounding_box"]
    assert bbox["length_mm"] == pytest.approx(100.0, abs=0.05)
    assert bbox["width_mm"] == pytest.approx(100.0, abs=0.05)
    assert bbox["height_mm"] == pytest.approx(20.0, abs=0.05)
    assert res["density_g_cm3"] == 7.93

    # Central bore Ø40 + 4x Ø10 bolt holes
    hole_diams = sorted(round(h["diameter_mm"], 1) for h in res["holes"])
    assert hole_diams == [10.0, 10.0, 10.0, 10.0, 40.0]
    # Outer cylinder Ø100
    cyl_diams = [round(c["diameter_mm"], 1) for c in res["cylinders"]]
    assert cyl_diams == [100.0]


# ---------------------------------------------------------------------------
# 2. Full Multi-Format Export Tests (DXF, SVG, PDF, ISO & ASME, A3 & A4)
# ---------------------------------------------------------------------------
def test_export_l_bracket_tcvn_iso_a3_all_formats(cad_fixtures: dict[str, Path], tmp_path: Path) -> None:
    out_dir = tmp_path / "out_l_bracket"
    res = export_step_drawing(
        step_path=str(cad_fixtures["l_bracket"]),
        output_dir=str(out_dir),
        title="GIA DO CHU L",
        drawing_no="BV-LBR-01",
        material="C45",
        sheet_size="A3",
        scale="auto",
        system="ISO",
        general_tol_class="m",
        general_geo_class="K",
        default_ra_um=6.3,
        feature_tolerances=[{"diameter_mm": 20.0, "zone": "H7"}],
        gdt_callouts=[
            {"characteristic": "flatness", "tolerance_mm": 0.05, "applied_to": "surface"},
            {
                "characteristic": "perpendicularity",
                "tolerance_mm": 0.03,
                "datums": ["A"],
                "diameter_zone": True,
                "material_modifier": "M",
            },
        ],
        formats=["dxf", "svg", "pdf"],
    )

    assert res["status"] == "ok"
    assert res["system"] == "ISO"
    assert res["sheet_size"] == "A3"
    assert res["scale"] in {lbl for lbl, _ in STANDARD_SCALES}

    # All 3 orthographic views have visible + hidden + centerline entities; isometric has visible entities
    for vname in ("front", "top", "side"):
        st = res["view_stats"][vname]
        assert st["visible_count"] > 0, f"{vname} missing visible edges"
        assert st["hidden_count"] > 0, f"{vname} missing hidden edges"
        assert st["centerline_count"] > 0, f"{vname} missing centerlines"
    assert res["view_stats"]["iso"]["visible_count"] > 0

    _assert_zero_overlap_layout(res)

    # 1. Verify DXF via ezdxf.readfile + doc.audit() == 0 errors + all 7 layers present
    dxf_path = Path(res["files"]["dxf"]["path"])
    assert dxf_path.exists()
    doc = ezdxf.readfile(str(dxf_path))
    auditor = doc.audit()
    assert len(auditor.errors) == 0, f"DXF audit errors: {auditor.errors}"
    layer_names = {lyr.dxf.name for lyr in doc.layers}
    assert {"OUTLINE", "HIDDEN", "CENTER", "DIM", "GDT", "TITLEBLOCK", "TEXT"}.issubset(layer_names)
    assert len(doc.modelspace()) > 40

    # 2. Verify standalone SVG parses cleanly with ElementTree and contains standards annotations
    svg_path = Path(res["files"]["svg"]["path"])
    assert svg_path.exists()
    svg_text = svg_path.read_text(encoding="utf-8")
    root = ET.fromstring(svg_text)
    assert root.tag.endswith("svg")
    assert root.attrib["viewBox"] == "0 0 420.00 297.00"
    assert "2×Ø11" in svg_text
    assert "Ø20 H7 (+0.021 / 0)" in svg_text
    assert "R8" in svg_text
    assert "ISO 22081:2021" in svg_text
    assert "ISO 21920-1:2021" in svg_text

    # 3. Verify vector PDF header & exact A3 MediaBox (420x297 mm = 1190.55x841.89 pt)
    pdf_path = Path(res["files"]["pdf"]["path"])
    assert pdf_path.exists()
    w_pt, h_pt = _extract_pdf_mediabox(pdf_path)
    assert w_pt == pytest.approx(420.0 * 72.0 / 25.4, abs=1.0)
    assert h_pt == pytest.approx(297.0 * 72.0 / 25.4, abs=1.0)


def test_export_stepped_shaft_and_flanged_plate_a4_and_asme(
    cad_fixtures: dict[str, Path], tmp_path: Path
) -> None:
    # Stepped shaft on A3 (ISO) with taper 1:10
    res_shaft = export_step_drawing(
        step_path=str(cad_fixtures["stepped_shaft"]),
        output_dir=str(tmp_path / "shaft"),
        title="TRUC BAC CON 1:10",
        drawing_no="BV-SHF-01",
        material="C45",
        sheet_size="A3",
        scale="auto",
        system="ISO",
        feature_tolerances=[{"diameter_mm": 30.0, "zone": "k6"}],
        formats=["dxf", "svg", "pdf"],
    )
    assert res_shaft["scale"] in {lbl for lbl, _ in STANDARD_SCALES}
    _assert_zero_overlap_layout(res_shaft)
    svg_shaft = Path(res_shaft["files"]["svg"]["path"]).read_text(encoding="utf-8")
    assert "1:10" in svg_shaft
    assert "Ø30 k6 (+0.015 / +0.002)" in svg_shaft

    # Flanged plate on A4 (ASME Third-Angle) with grouped 4xØ10 bolt holes + Ø40 H7 bore
    res_plate = export_step_drawing(
        step_path=str(cad_fixtures["flanged_plate"]),
        output_dir=str(tmp_path / "plate"),
        title="FLANGED BEARING PLATE",
        drawing_no="DWG-FLG-01",
        material="SUS304",
        sheet_size="A4",
        scale="auto",
        system="ASME",
        feature_tolerances=[{"diameter_mm": 40.0, "zone": "H7"}],
        gdt_callouts=[
            {
                "characteristic": "position",
                "tolerance_mm": 0.1,
                "datums": ["A", "B"],
                "diameter_zone": True,
                "material_modifier": "M",
            }
        ],
        formats=["dxf", "svg", "pdf"],
    )
    assert res_plate["system"] == "ASME"
    assert res_plate["sheet_size"] == "A4"
    _assert_zero_overlap_layout(res_plate)

    # Verify A4 PDF MediaBox (297x210 mm = 841.89x595.28 pt)
    w_pt, h_pt = _extract_pdf_mediabox(Path(res_plate["files"]["pdf"]["path"]))
    assert w_pt == pytest.approx(297.0 * 72.0 / 25.4, abs=1.0)
    assert h_pt == pytest.approx(210.0 * 72.0 / 25.4, abs=1.0)

    # Verify grouped 4×Ø10 callout & ASME projection label in SVG
    svg_plate = Path(res_plate["files"]["svg"]["path"]).read_text(encoding="utf-8")
    assert "4×Ø10" in svg_plate
    assert "Ø40 H7 (+0.025 / 0)" in svg_plate
    assert "THIRD-ANGLE" in svg_plate


# ---------------------------------------------------------------------------
# 3. Deterministic Validation & Missing Dependency Guard Tests
# ---------------------------------------------------------------------------
def test_export_rejects_invalid_asme_concentricity_gdt(
    cad_fixtures: dict[str, Path], tmp_path: Path
) -> None:
    with pytest.raises(ValueError, match="REMOVED in ASME Y14.5-2018"):
        export_step_drawing(
            step_path=str(cad_fixtures["flanged_plate"]),
            output_dir=str(tmp_path / "invalid_gdt"),
            system="ASME",
            gdt_callouts=[
                {
                    "characteristic": "concentricity",
                    "tolerance_mm": 0.05,
                    "datums": ["A"],
                    "diameter_zone": True,
                }
            ],
        )


def test_missing_cad_dependency_gives_clear_install_hint(monkeypatch: pytest.MonkeyPatch) -> None:
    def _fake_import(name: str) -> Any:
        if name == "OCP.STEPControl":
            raise ImportError("No module named 'OCP'")
        raise ImportError(name)

    monkeypatch.setattr("mech_standards.cad.import_module", _fake_import)
    with pytest.raises(ValueError, match=re.escape(CAD_INSTALL_HINT)):
        ensure_cad_dependencies()


# ---------------------------------------------------------------------------
# 4. Live CLI & Live MCP Stdio JSON-RPC End-to-End Tests
# ---------------------------------------------------------------------------
def test_cli_cad_subcommands_end_to_end(cad_fixtures: dict[str, Path], tmp_path: Path) -> None:
    step_file = str(cad_fixtures["l_bracket"])
    p_insp = subprocess.run(
        [sys.executable, "-m", "mech_standards.cli", "inspect-step", step_file, "--material", "C45"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert p_insp.returncode == 0, p_insp.stderr
    insp_data = json.loads(p_insp.stdout)
    assert insp_data["bounding_box"]["length_mm"] == pytest.approx(100.0, abs=0.05)
    assert len(insp_data["holes"]) == 3

    out_dir = tmp_path / "cli_out"
    p_exp = subprocess.run(
        [
            sys.executable,
            "-m",
            "mech_standards.cli",
            "export-drawing",
            step_file,
            "--out",
            str(out_dir),
            "--title",
            "CLI L-BRACKET",
            "--drawing-no",
            "CLI-LBR-01",
            "--sheet",
            "A3",
            "--scale",
            "auto",
            "--system",
            "ISO",
            "--tol-class",
            "m",
            "--geo-class",
            "K",
            "--ra",
            "6.3",
            "--feature-tol",
            "20=H7",
            "--formats",
            "dxf,svg,pdf",
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert p_exp.returncode == 0, p_exp.stderr
    exp_data = json.loads(p_exp.stdout)
    assert exp_data["status"] == "ok"
    assert Path(exp_data["files"]["dxf"]["path"]).exists()
    assert Path(exp_data["files"]["svg"]["path"]).exists()
    assert Path(exp_data["files"]["pdf"]["path"]).exists()


def test_mcp_stdio_cad_tools_end_to_end(cad_fixtures: dict[str, Path], tmp_path: Path) -> None:
    step_file = str(cad_fixtures["flanged_plate"])
    out_dir = str(tmp_path / "mcp_out")

    async def _exercise_mcp_cad() -> dict[str, Any]:
        params = StdioServerParameters(
            command=sys.executable,
            args=["-m", "mech_standards.mcp_server"],
            cwd=str(Path(__file__).resolve().parents[1]),
        )
        async with (
            stdio_client(params) as (read_stream, write_stream),
            ClientSession(read_stream, write_stream) as session,
        ):
            await session.initialize()
            tools_res = await session.list_tools()

            insp_call = await session.call_tool(
                "inspect_step_model",
                {"step_path": step_file, "material": "SUS304"},
            )
            exp_call = await session.call_tool(
                "export_step_drawing",
                {
                    "step_path": step_file,
                    "output_dir": out_dir,
                    "title": "MCP FLANGED PLATE",
                    "drawing_no": "MCP-FLG-01",
                    "material": "SUS304",
                    "sheet_size": "A3",
                    "scale": "auto",
                    "system": "ISO",
                    "feature_tolerances": [{"diameter_mm": 40, "zone": "H7"}],
                    "formats": ["dxf", "svg", "pdf"],
                },
            )
            bad_gdt_call = await session.call_tool(
                "export_step_drawing",
                {
                    "step_path": step_file,
                    "output_dir": out_dir,
                    "system": "ASME",
                    "gdt_callouts": [
                        {
                            "characteristic": "concentricity",
                            "tolerance_mm": 0.05,
                            "datums": ["A"],
                            "diameter_zone": True,
                        }
                    ],
                },
            )
            return {
                "tool_count": len(tools_res.tools),
                "tool_names": sorted(t.name for t in tools_res.tools),
                "insp_err": bool(insp_call.is_error),
                "insp": json.loads(insp_call.content[0].text),
                "exp_err": bool(exp_call.is_error),
                "exp": json.loads(exp_call.content[0].text),
                "bad_gdt_err": bool(bad_gdt_call.is_error),
                "bad_gdt_msg": bad_gdt_call.content[0].text,
            }

    out = asyncio.run(_exercise_mcp_cad())
    assert out["tool_count"] == 27
    assert "inspect_step_model" in out["tool_names"]
    assert "export_step_drawing" in out["tool_names"]
    assert out["insp_err"] is False
    assert len(out["insp"]["holes"]) == 5
    assert out["exp_err"] is False
    assert out["exp"]["status"] == "ok"
    assert Path(out["exp"]["files"]["dxf"]["path"]).exists()
    assert Path(out["exp"]["files"]["svg"]["path"]).exists()
    assert Path(out["exp"]["files"]["pdf"]["path"]).exists()
    assert out["bad_gdt_err"] is True
    assert "REMOVED in ASME Y14.5-2018" in out["bad_gdt_msg"]


# ---------------------------------------------------------------------------
# 5. QA Gate Regression Tests — Strict Entity-Level Geometric Audit
# ---------------------------------------------------------------------------
def _segment_intersects_open_rect(
    x1: float, y1: float, x2: float, y2: float, rect: Rect2D, eps: float = 0.05
) -> bool:
    """Return True if segment (x1,y1)-(x2,y2) enters the strict interior of rect (shrunk by eps)."""
    r = Rect2D(rect.x_min + eps, rect.y_min + eps, rect.x_max - eps, rect.y_max - eps)
    if r.x_min >= r.x_max or r.y_min >= r.y_max:
        return False
    dx = x2 - x1
    dy = y2 - y1
    t0, t1 = 0.0, 1.0
    for p, q in (
        (-dx, x1 - r.x_min),
        (dx, r.x_max - x1),
        (-dy, y1 - r.y_min),
        (dy, r.y_max - y1),
    ):
        if abs(p) < 1e-12:
            if q < 0:
                return False
        else:
            u = q / p
            if p < 0:
                t0 = max(t0, u)
            else:
                t1 = min(t1, u)
            if t0 > t1:
                return False
    return t0 < t1 - 1e-9 or (
        r.x_min <= x1 <= r.x_max and r.y_min <= y1 <= r.y_max
    )


def _text_approx_rect(txt: Any) -> Rect2D:
    """Conservative bounding rectangle for a SheetText entity."""
    w = max(txt.height_mm * 0.6, len(txt.text) * txt.height_mm * 0.55)
    h = txt.height_mm
    if abs(txt.rotation_deg - 90.0) < 1e-3:
        # 90-deg CCW rotation: local +X -> paper +Y, local +Y -> paper -X
        if txt.align == "center":
            y0, y1 = txt.y - 0.5 * w, txt.y + 0.5 * w
        elif txt.align == "right":
            y0, y1 = txt.y - w, txt.y
        else:
            y0, y1 = txt.y, txt.y + w
        if txt.valign == "middle":
            x0, x1 = txt.x - 0.5 * h, txt.x + 0.5 * h
        elif txt.valign == "top":
            x0, x1 = txt.x, txt.x + h
        else:
            x0, x1 = txt.x - h, txt.x
        return Rect2D(x0, y0, x1, y1)

    if txt.align == "center":
        x0, x1 = txt.x - 0.5 * w, txt.x + 0.5 * w
    elif txt.align == "right":
        x0, x1 = txt.x - w, txt.x
    else:
        x0, x1 = txt.x, txt.x + w
    if txt.valign == "middle":
        y0, y1 = txt.y - 0.5 * h, txt.y + 0.5 * h
    elif txt.valign == "top":
        y0, y1 = txt.y - h, txt.y
    else:
        y0, y1 = txt.y, txt.y + h
    return Rect2D(x0, y0, x1, y1)


def _assert_strict_entity_geometry(sheet: DrawingSheet) -> None:
    """Entity-level geometric audit verifying zero border overflow, datum strikes, GDT crossing, or shelf intrusions."""
    tmpl = SHEET_TEMPLATES[sheet.sheet_size]
    border = Rect2D(
        tmpl["margin_left_mm"],
        tmpl["margin_bottom_mm"],
        tmpl["width_mm"] - tmpl["margin_right_mm"],
        tmpl["height_mm"] - tmpl["margin_top_mm"],
    )
    tol = 1e-3

    # 1. Every SheetLine stays strictly inside the inner drawing border
    for ln in sheet.lines:
        assert border.x_min - tol <= ln.x1 <= border.x_max + tol, f"Line x1 out of border: {ln}"
        assert border.x_min - tol <= ln.x2 <= border.x_max + tol, f"Line x2 out of border: {ln}"
        assert border.y_min - tol <= ln.y1 <= border.y_max + tol, f"Line y1 out of border: {ln}"
        assert border.y_min - tol <= ln.y2 <= border.y_max + tol, f"Line y2 out of border: {ln}"

    # 2. Every SheetText bounding box stays inside the inner drawing border
    for txt in sheet.texts:
        tb = _text_approx_rect(txt)
        assert tb.x_min >= border.x_min - 0.5 and tb.x_max <= border.x_max + 0.5, (
            f"Text X out of border: {txt} -> {tb} vs {border}"
        )
        assert tb.y_min >= border.y_min - 0.5 and tb.y_max <= border.y_max + 0.5, (
            f"Text Y out of border: {txt} -> {tb} vs {border}"
        )

    # 3. Every GD&T frame box stays inside border, and NO GDT stem line crosses through any GDT frame interior
    for frame in sheet.gdt_frame_boxes:
        assert frame.inside(border), f"GD&T frame {frame} exceeds border {border}"

    for ln in sheet.lines:
        if ln.layer != "GDT":
            continue
        # A GDT line that starts strictly outside a frame must NEVER enter its interior
        for frame in sheet.gdt_frame_boxes:
            p1_outside = not (
                frame.x_min - 0.05 <= ln.x1 <= frame.x_max + 0.05
                and frame.y_min - 0.05 <= ln.y1 <= frame.y_max + 0.05
            )
            p2_outside = not (
                frame.x_min - 0.05 <= ln.x2 <= frame.x_max + 0.05
                and frame.y_min - 0.05 <= ln.y2 <= frame.y_max + 0.05
            )
            if p1_outside or p2_outside:
                assert not _segment_intersects_open_rect(ln.x1, ln.y1, ln.x2, ln.y2, frame), (
                    f"GDT line {ln} cuts through GD&T frame {frame}!"
                )

    # 4. ZERO DIM lines intersect the interior of any Datum box
    for ln in sheet.lines:
        if ln.layer != "DIM":
            continue
        for dbox in sheet.datum_boxes:
            assert not _segment_intersects_open_rect(ln.x1, ln.y1, ln.x2, ln.y2, dbox), (
                f"DIM line {ln} cuts through Datum box {dbox}!"
            )

    # 5. ZERO leader shelves overlap any view_box, reserved_box, datum_box, or gdt_frame_box
    forbidden = (
        list(sheet.view_boxes.values())
        + list(sheet.reserved_boxes.values())
        + list(sheet.datum_boxes)
        + list(sheet.gdt_frame_boxes)
    )
    for sbox in sheet.leader_shelf_boxes:
        assert sbox.inside(border), f"Leader shelf {sbox} exceeds border {border}"
        for fbox in forbidden:
            assert not sbox.overlaps(fbox), f"Leader shelf {sbox} overlaps {fbox}!"


def _build_stepped_mounting_block_step(path: Path) -> Path:
    """Build unseen stepped mounting block: 120x70x50, through Ø24 along Z, blind Ø12, Ø30 boss, 1:5 cone."""
    # Main block: X=0..120, Y=0..70, Z=0..40 -> front view is X(120) x Y(70) with Z(50 total with boss)
    blk = BRepPrimAPI_MakeBox(gp_Pnt(0.0, 0.0, 0.0), 120.0, 70.0, 35.0).Shape()
    # External Ø30 boss on top (Z=35..50) at (35, 35)
    boss = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(35.0, 35.0, 35.0), gp_Dir(0.0, 0.0, 1.0)), 15.0, 15.0).Shape()
    part = BRepAlgoAPI_Fuse(blk, boss).Shape()
    # External 1:5 tapered stub on right face (X=120..140 -> total X=120 if embedded? Keep total bbox 120x70x50!)
    # Place 1:5 cone inside the 120x70x50 envelope: X=90..120 (L=30), D=26 -> d=20 => C=(26-20)/30 = 0.2 = 1:5
    # Trim block to X=0..90, fuse cone X=90..120 so exact bbox is 120 x 70 x 50!
    blk_main = BRepPrimAPI_MakeBox(gp_Pnt(0.0, 0.0, 0.0), 90.0, 70.0, 35.0).Shape()
    part = BRepAlgoAPI_Fuse(blk_main, boss).Shape()
    cone = BRepPrimAPI_MakeCone(gp_Ax2(gp_Pnt(90.0, 35.0, 18.0), gp_Dir(1.0, 0.0, 0.0)), 13.0, 10.0, 30.0).Shape()
    part = BRepAlgoAPI_Fuse(part, cone).Shape()
    # Through bore Ø24 along Z (appears as true circle in Front view!) at (35, 35)
    bore24 = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(35.0, 35.0, -5.0), gp_Dir(0.0, 0.0, 1.0)), 12.0, 60.0).Shape()
    part = BRepAlgoAPI_Cut(part, bore24).Shape()
    # Blind hole Ø12 along Z (depth 20 from top face Z=35 down to Z=15) at (70, 35)
    blind12 = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(70.0, 35.0, 15.0), gp_Dir(0.0, 0.0, 1.0)), 6.0, 25.0).Shape()
    part = BRepAlgoAPI_Cut(part, blind12).Shape()
    return _write_step(part, path)


def _build_coaxial_counterbore_step(path: Path) -> Path:
    """Build plate (80x80x20) with coaxial Ø20 blind counterbore (depth 10) + Ø12 through bore (depth 20)."""
    plate = BRepPrimAPI_MakeBox(gp_Pnt(0.0, 0.0, 0.0), 80.0, 80.0, 20.0).Shape()
    through12 = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(40.0, 40.0, -5.0), gp_Dir(0.0, 0.0, 1.0)), 6.0, 30.0).Shape()
    cbore20 = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(40.0, 40.0, 10.0), gp_Dir(0.0, 0.0, 1.0)), 10.0, 15.0).Shape()
    part = BRepAlgoAPI_Cut(plate, through12).Shape()
    part = BRepAlgoAPI_Cut(part, cbore20).Shape()
    return _write_step(part, path)


def test_qa_regression_coaxial_counterbore_through_detection(tmp_path: Path) -> None:
    step_path = _build_coaxial_counterbore_step(tmp_path / "counterbore.step")
    res = inspect_step_model(str(step_path), material="C45")
    holes_by_d = {round(h["diameter_mm"], 1): h for h in res["holes"]}
    assert 20.0 in holes_by_d and 12.0 in holes_by_d
    assert holes_by_d[20.0]["is_through_approx"] is False, "Blind counterbore Ø20 must report is_through_approx=False"
    assert holes_by_d[12.0]["is_through_approx"] is True, "Coaxial through bore Ø12 must report is_through_approx=True"


@pytest.mark.parametrize(
    ("sheet_size", "system"),
    [
        ("A3", "ISO"),
        ("A4", "ASME"),
    ],
)
def test_qa_regression_stepped_block_3_gdt_frames_strict_audit(
    tmp_path: Path, sheet_size: str, system: str
) -> None:
    """Verify unseen 120x70x50 stepped mounting block + 3 stacked GD&T frames passes strict entity-level audit."""
    step_path = _build_stepped_mounting_block_step(tmp_path / f"stepped_block_{sheet_size}_{system}.step")
    shape = load_cad_shape(str(step_path))
    insp = inspect_shape(shape, source_path=str(step_path), material="C45")

    bbox = insp["bounding_box"]
    assert bbox["length_mm"] == pytest.approx(120.0, abs=0.05)
    assert bbox["width_mm"] == pytest.approx(70.0, abs=0.05)
    assert bbox["height_mm"] == pytest.approx(50.0, abs=0.05)
    assert any(c["taper_ratio_1_to_k"] == "1:5" for c in insp["cones"])

    holes_by_d = {round(h["diameter_mm"], 1): h for h in insp["holes"]}
    assert holes_by_d[24.0]["is_through_approx"] is True
    assert holes_by_d[12.0]["is_through_approx"] is False

    gdt_3_frames = [
        {"characteristic": "flatness", "tolerance_mm": 0.05, "applied_to": "surface"},
        {
            "characteristic": "perpendicularity",
            "tolerance_mm": 0.03,
            "datums": ["A"],
            "diameter_zone": True,
            "material_modifier": "M",
        },
        {
            "characteristic": "position",
            "tolerance_mm": 0.08,
            "datums": ["A", "B"],
            "diameter_zone": True,
            "material_modifier": "M",
        },
    ]

    views = project_four_views(shape, insp, system=system)
    sheet = build_drawing_sheet(
        views=views,
        inspection=insp,
        title="STEPPED MOUNTING BLOCK",
        drawing_no=f"QA-BLK-{sheet_size}-{system}",
        material="C45",
        sheet_size=sheet_size,
        scale="auto",
        system=system,
        feature_tolerances=[{"diameter_mm": 24.0, "zone": "H7"}],
        gdt_callouts=gdt_3_frames,
    )

    assert len(sheet.gdt_frame_boxes) == 3
    assert len(sheet.datum_boxes) == 2
    assert len(sheet.leader_shelf_boxes) >= 3
    _assert_strict_entity_geometry(sheet)

    # Also verify full end-to-end export passes DXF audit + SVG + PDF cleanly
    exp_res = export_step_drawing(
        step_path=str(step_path),
        output_dir=str(tmp_path / f"out_{sheet_size}_{system}"),
        title="STEPPED MOUNTING BLOCK",
        drawing_no=f"QA-BLK-{sheet_size}-{system}",
        material="C45",
        sheet_size=sheet_size,
        scale="auto",
        system=system,
        feature_tolerances=[{"diameter_mm": 24.0, "zone": "H7"}],
        gdt_callouts=gdt_3_frames,
        formats=["dxf", "svg", "pdf"],
    )
    _assert_zero_overlap_layout(exp_res)
    doc = ezdxf.readfile(exp_res["files"]["dxf"]["path"])
    assert len(doc.audit().errors) == 0


def test_qa_regression_all_original_fixtures_strict_audit(cad_fixtures: dict[str, Path]) -> None:
    """Confirm all 3 original STEP fixtures also pass the strict entity-level geometric audit."""
    configs = [
        ("l_bracket", "A3", "ISO", [{"diameter_mm": 20.0, "zone": "H7"}]),
        ("stepped_shaft", "A3", "ISO", [{"diameter_mm": 30.0, "zone": "k6"}]),
        ("flanged_plate", "A4", "ASME", [{"diameter_mm": 40.0, "zone": "H7"}]),
    ]
    for key, sheet_size, system, tols in configs:
        shape = load_cad_shape(str(cad_fixtures[key]))
        insp = inspect_shape(shape, source_path=str(cad_fixtures[key]), material="C45")
        views = project_four_views(shape, insp, system=system)
        sheet = build_drawing_sheet(
            views=views,
            inspection=insp,
            title=key.upper(),
            drawing_no=f"AUD-{key}",
            sheet_size=sheet_size,
            scale="auto",
            system=system,
            feature_tolerances=tols,
            gdt_callouts=[
                {"characteristic": "flatness", "tolerance_mm": 0.05, "applied_to": "surface"},
                {
                    "characteristic": "perpendicularity",
                    "tolerance_mm": 0.04,
                    "datums": ["A"],
                    "diameter_zone": True,
                    "material_modifier": "M",
                },
                {
                    "characteristic": "position",
                    "tolerance_mm": 0.08,
                    "datums": ["A", "B"],
                    "diameter_zone": True,
                    "material_modifier": "M",
                },
                {"characteristic": "circularity", "tolerance_mm": 0.02, "applied_to": "surface"},
            ],
        )
        _assert_strict_entity_geometry(sheet)
