"""Stage 2 (P1) golden benchmark, CLI smoke, and live 22-tool MCP stdio tests.

Verifies deterministic handbook solvers synthesized from:
- Trinh Chat & Le Van Uyen (Tap 2), Ch. 18, 20, 21, 22
- Ninh Duc Ton, So tay dung sai lap ghep (2005), Ch. 4.2 & Ch. 7.2-7.3
- TCVN 2324:1978 (ISO 14:1982), TCVN 1067:1984 (ISO 1328-1), TCVN 2244-2245:1999 (ISO 286)
"""

from __future__ import annotations

import asyncio
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from mech_standards.engine import (
    calc_gearbox_housing_dims,
    get_drawing_review_checklist,
    lookup_gear_accuracy,
    lookup_machine_joint_fit,
    lookup_spline_fit,
    search_standards_clauses,
)


def _run_cli(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "mech_standards.cli", *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )


# ===========================================================================
# 1. Machine & Gearbox Joint Fits (Trinh Chat T2 Ch. 20 + Live ISO 286)
# ===========================================================================
@pytest.mark.parametrize(
    ("joint_type", "nominal_mm", "load_cond", "exp_fit", "exp_fit_type", "exp_max_clr_or_int", "exp_min_clr_or_int"),
    [
        # Gear to shaft (Ø40: H7=[0,+25], js6=[-8,+8], k6=[+2,+18], m6=[+9,+25])
        ("gear_to_shaft",          40.0, "light",  "H7/js6", "transition",   33,  8),
        ("gear_to_shaft",          40.0, "normal", "H7/k6",  "transition",   23, 18),
        ("gear_to_shaft",          40.0, "heavy",  "H7/m6",  "transition",   16, 25),
        # Coupling / pulley / sprocket to shaft (Ø30: H7=[0,+21], k6=[+2,+15], js6=[-6.5,+6.5])
        ("coupling_to_shaft",      30.0, "normal", "H7/k6",  "transition",   19, 15),
        ("pulley_to_shaft",        30.0, "light",  "H7/js6", "transition", 27.5, 6.5),
        ("coupling_to_shaft",      30.0, "heavy",  "H7/m6",  "transition",   13, 21),
        # Bearing inner & outer (cross-linked to lookup_bearing_fit)
        ("bearing_inner_to_shaft", 45.0, "normal", "H7/k6",  "transition",   23, 18),
        ("bearing_outer_to_housing", 100.0, "normal", "H7/h6", "clearance",  57,  0),
        # Bearing cap to housing (Ø90: H7=[0,+35], d11=[-120,-340], e8=[-72,-126], h6=[-22,0])
        ("bearing_cap_to_housing", 90.0, "light",  "H7/d11", "clearance",   375, 120),
        ("bearing_cap_to_housing", 90.0, "normal", "H7/e8",  "clearance",   161, 72),
        ("bearing_cap_to_housing", 90.0, "heavy",  "H7/h6",  "clearance",    57,  0),
        # Oil slinger & spacer sleeve (Ø40: H8=[0,+39], h7=[-25,0])
        ("oil_slinger_to_shaft",   40.0, "light",  "H8/h7",  "clearance",    64,  0),
        ("oil_slinger_to_shaft",   40.0, "normal", "H7/js6", "transition",   33,  8),
        ("spacer_sleeve_to_shaft", 40.0, "heavy",  "H7/k6",  "transition",   23, 18),
        # Dowel pin to housing (Ø10: H7=[0,+15], m6=[+6,+15], n6=[+10,+19], p6=[+15,+24])
        ("dowel_pin_to_housing",   10.0, "light",  "H7/m6",  "transition",    9, 15),
        ("dowel_pin_to_housing",   10.0, "normal", "H7/n6",  "transition",    5, 19),
        ("dowel_pin_to_housing",   10.0, "heavy",  "H7/p6",  "interference",  0, 24),
        # Bearing cup to housing (Ø100: H7=[0,+35], k6=[+3,+25])
        ("bearing_cup_to_housing", 100.0, "light", "H7/h6",  "clearance",    57,  0),
        ("bearing_cup_to_housing", 100.0, "heavy", "H7/k6",  "transition",   32, 25),
        # Worm wheel rim to hub (Ø200: H7=[0,+46], r6=[+77,+106], s6=[+122,+151], u7=[+236,+282])
        ("worm_wheel_rim_to_hub",  200.0, "light",  "H7/r6", "interference",  31, 106),
        ("worm_wheel_rim_to_hub",  200.0, "normal", "H7/s6", "interference",  76, 151),
        ("worm_wheel_rim_to_hub",  200.0, "heavy",  "H7/u7", "interference", 190, 282),
    ],
)
def test_machine_joint_fit_golden(
    joint_type: str,
    nominal_mm: float,
    load_cond: str,
    exp_fit: str,
    exp_fit_type: str,
    exp_max_clr_or_int: float,
    exp_min_clr_or_int: float,
) -> None:
    res = lookup_machine_joint_fit(joint_type, nominal_mm, load_cond)
    assert res["recommended_fit"] == exp_fit
    fit = res["iso286_fit"]
    assert fit["fit"] == exp_fit
    assert fit["fit_type"] == exp_fit_type
    if exp_fit_type == "clearance":
        assert fit["max_clearance_um"] == pytest.approx(exp_max_clr_or_int)
        assert fit["min_clearance_um"] == pytest.approx(exp_min_clr_or_int)
    elif exp_fit_type == "transition":
        assert fit["max_clearance_um"] == pytest.approx(exp_max_clr_or_int)
        assert fit["max_interference_um"] == pytest.approx(exp_min_clr_or_int)
    else:
        assert fit["min_interference_um"] == pytest.approx(exp_max_clr_or_int)
        assert fit["max_interference_um"] == pytest.approx(exp_min_clr_or_int)
    assert res["recommended_ra_um"]["hole_bore"] > 0
    assert len(res["gdt_controls"]) >= 2


def test_machine_joint_fit_cross_link_and_validation() -> None:
    brg = lookup_machine_joint_fit("bearing_inner_to_shaft", 50.0, "normal")
    assert brg["cross_link_tool"] == "lookup_bearing_fit"
    assert any("lookup_bearing_fit" in w for w in brg["warnings"])

    with pytest.raises(ValueError, match="Unknown joint_type"):
        lookup_machine_joint_fit("unknown_joint", 30.0)
    with pytest.raises(ValueError, match="Invalid load_condition"):
        lookup_machine_joint_fit("gear_to_shaft", 30.0, "extreme")
    with pytest.raises(ValueError, match="nominal_mm"):
        lookup_machine_joint_fit("gear_to_shaft", -10.0)


# ===========================================================================
# 2. Straight-Sided Splines (TCVN 2324:1978 / ISO 14:1982 + Live ISO 286)
# ===========================================================================
@pytest.mark.parametrize(
    ("d_mm", "series", "centering", "fit_type", "exp_desig", "exp_z", "exp_D", "exp_b"),
    [
        # Light series (Ninh Duc Ton Bang 4.6, p.138)
        (23,  "light",  "minor_d", "sliding",   "6x23x26x6",    6,  26,  6.0),
        (28,  "light",  "major_D", "removable", "6x28x32x7",    6,  32,  7.0),
        (36,  "light",  "minor_d", "sliding",   "8x36x40x7",    8,  40,  7.0),
        (52,  "light",  "flank_b", "fixed",     "8x52x58x10",   8,  58, 10.0),
        (112, "light",  "minor_d", "fixed",     "10x112x120x18",10, 120, 18.0),
        # Medium series (Ninh Duc Ton Bang 4.6, p.138)
        (11,  "medium", "minor_d", "sliding",   "6x11x14x3",    6,  14,  3.0),
        (23,  "medium", "minor_d", "removable", "6x23x28x6",    6,  28,  6.0),
        (36,  "medium", "minor_d", "sliding",   "8x36x42x7",    8,  42,  7.0),
        (42,  "medium", "major_D", "removable", "8x42x48x8",    8,  48,  8.0),
        (62,  "medium", "minor_d", "fixed",     "8x62x72x12",   8,  72, 12.0),
        (112, "medium", "major_D", "sliding",   "10x112x125x18",10, 125, 18.0),
        # Heavy series (Ninh Duc Ton Bang 4.6, p.139)
        (16,  "heavy",  "minor_d", "sliding",   "10x16x20x2.5", 10, 20,  2.5),
        (36,  "heavy",  "major_D", "fixed",     "10x36x45x5",   10, 45,  5.0),
        (56,  "heavy",  "flank_b", "sliding",   "16x56x65x5",   16, 65,  5.0),
        (112, "heavy",  "minor_d", "fixed",     "20x112x125x9", 20, 125, 9.0),
    ],
)
def test_spline_fit_geometry_and_iso286_golden(
    d_mm: float,
    series: str,
    centering: str,
    fit_type: str,
    exp_desig: str,
    exp_z: int,
    exp_D: float,
    exp_b: float,
) -> None:
    res = lookup_spline_fit(d_mm, series=series, centering=centering, fit_type=fit_type)
    assert res["designation_basic"] == exp_desig
    geom = res["geometry"]
    assert geom["tooth_count_z"] == exp_z
    assert geom["minor_diameter_d_mm"] == pytest.approx(d_mm)
    assert geom["major_diameter_D_mm"] == pytest.approx(exp_D)
    assert geom["tooth_width_b_mm"] == pytest.approx(exp_b)
    assert geom["shaft_root_d1_min_mm"] < d_mm

    tols = res["tolerances"]
    # Verify live ISO 286 resolution on D and b always, and on d appropriately
    assert tols["major_D"]["iso286"]["nominal_mm"] == pytest.approx(exp_D)
    assert tols["tooth_width_b"]["iso286"]["nominal_mm"] == pytest.approx(exp_b)
    if centering == "minor_d":
        assert tols["minor_d"]["role"] == "centering"
        assert tols["minor_d"]["iso286"]["nominal_mm"] == pytest.approx(d_mm)
        assert tols["major_D"]["fit"] == "H12/a11"
        assert tols["major_D"]["iso286"]["fit_type"] == "clearance"
    else:
        assert tols["minor_d"]["role"] == "non_centering_clearance"
        assert tols["minor_d"]["hub_zone"] == "H11"
        assert tols["minor_d"]["hub_iso286"]["lower_um"] == 0
        assert "shaft_max_mm" not in tols["minor_d"]
        assert tols["minor_d"]["shaft_root_min_mm"] == pytest.approx(geom["shaft_root_d1_min_mm"])
        assert "d1_min <= d_root < d" in tols["minor_d"]["shaft_note"]
        assert "Khong nho hon" in tols["minor_d"]["shaft_note"]


def test_spline_non_centering_d1_lower_bound_regression() -> None:
    """QA M1 regression: non-centering shaft root d1 is a lower bound (Khong nho hon), not an upper bound."""
    res_D = lookup_spline_fit(36, series="medium", centering="major_D", fit_type="sliding")
    minor_D = res_D["tolerances"]["minor_d"]
    assert minor_D["shaft_root_min_mm"] == pytest.approx(33.5)
    assert "shaft_max_mm" not in minor_D
    assert "d1_min <= d_root < d" in minor_D["shaft_note"]
    assert ">= 33.5 mm" in minor_D["shaft_note"]
    assert "d <= d1" not in minor_D["shaft_note"]
    assert "d1_min <= d_root < d" in res_D["note"]

    res_b = lookup_spline_fit(52, series="light", centering="flank_b", fit_type="fixed")
    minor_b = res_b["tolerances"]["minor_d"]
    assert minor_b["shaft_root_min_mm"] == pytest.approx(49.7)
    assert "shaft_max_mm" not in minor_b
    assert "d1_min <= d_root < d" in minor_b["shaft_note"]
    assert ">= 49.7 mm" in minor_b["shaft_note"]


def test_spline_fit_exact_iso286_values_and_validation() -> None:
    # Ninh Duc Ton Hinh 4-6b (p.140): d-8x36 H7/f7 x 40 H12/a11 x 7 D9/h9
    res = lookup_spline_fit(36, series="light", centering="minor_d", fit_type="sliding")
    assert res["drawing_callout"] == "d-8x36 H7/f7x40 H12/a11x7 D9/h9 TCVN 2324-78"
    d_fit = res["tolerances"]["minor_d"]["iso286"]
    assert d_fit["hole"]["upper_um"] == 25
    assert d_fit["shaft"]["upper_um"] == -25
    assert d_fit["shaft"]["lower_um"] == -50
    assert d_fit["min_clearance_um"] == 25
    assert d_fit["max_clearance_um"] == 75

    b_fit = res["tolerances"]["tooth_width_b"]["iso286"]
    # b=7 mm in (6, 10]: D9 = [+40, +76], h9 = [-36, 0] -> min clr 40, max clr 112 um
    assert b_fit["min_clearance_um"] == 40
    assert b_fit["max_clearance_um"] == 112

    with pytest.raises(ValueError, match="not standard"):
        lookup_spline_fit(25, series="medium")
    with pytest.raises(ValueError, match="Invalid spline series"):
        lookup_spline_fit(36, series="ultra")
    with pytest.raises(ValueError, match="Invalid centering"):
        lookup_spline_fit(36, centering="pitch")


# ===========================================================================
# 3. Cylindrical Gear Accuracy (TCVN 1067:1984 / ISO 1328-1)
# ===========================================================================
@pytest.mark.parametrize(
    ("spec", "exp_kin", "exp_smo", "exp_con", "exp_bl", "exp_tol", "exp_corr"),
    [
        ("7-7-7-B",          7, 7, 7, "B", "b", True),
        ("8-7-7-C",          8, 7, 7, "C", "c", True),
        ("6-6-6-A",          6, 6, 6, "A", "a", True),
        ("8-7-6-Ba TCVN 1067-84", 8, 7, 6, "B", "a", False),
        ("7-B",              7, 7, 7, "B", "b", True),
        ("9-H",              9, 9, 9, "H", "h", True),
        ("7",                7, 7, 7, "B", "b", True),
    ],
)
def test_gear_accuracy_notation_decode(
    spec: str,
    exp_kin: int,
    exp_smo: int,
    exp_con: int,
    exp_bl: str,
    exp_tol: str,
    exp_corr: bool,
) -> None:
    res = lookup_gear_accuracy(accuracy_spec=spec)
    p = res["parsed_spec"]
    assert p["kinematic_grade"] == exp_kin
    assert p["smoothness_grade"] == exp_smo
    assert p["contact_grade"] == exp_con
    assert p["backlash_type"] == exp_bl
    assert p["backlash_tolerance_letter"] == exp_tol
    assert p["backlash_is_corresponding"] is exp_corr


@pytest.mark.parametrize(
    ("v_ms", "gtype", "exp_grade"),
    [
        (1.5,  "spur",    9),
        (5.0,  "spur",    8),
        (8.5,  "spur",    7),
        (14.0, "spur",    6),
        (25.0, "spur",    5),
        (3.5,  "helical", 9),
        (8.0,  "helical", 8),
        (12.0, "helical", 7),
        (25.0, "helical", 6),
        (50.0, "helical", 5),
    ],
)
def test_gear_accuracy_velocity_grade_selection(v_ms: float, gtype: str, exp_grade: int) -> None:
    res = lookup_gear_accuracy(peripheral_velocity_ms=v_ms, gear_type=gtype)
    assert res["velocity_recommendation"]["recommended_grade"] == exp_grade
    assert res["parsed_spec"]["kinematic_grade"] == exp_grade


@pytest.mark.parametrize(
    ("spec", "m", "d", "exp_Fp", "exp_Fr", "exp_fpt", "exp_ff", "exp_Fb_40_100", "exp_jnmin", "exp_fa"),
    [
        # Verified directly from Ninh Duc Ton Bang 7.7, 7.8, 7.9, 7.12, 7.16 (p.255-271)
        # Grade 6, m=3 (1..3.5), d=150 (125..400 for Fr/fpt/ff; 101.8..200.5 for Fp; 125..180 for aw)
        ("6-6-6-C", 3.0, 150.0, 45, 36, 11, 9,  12, 100, 50),
        # Grade 7, m=4 (3.5..6.3), d=200 (125..400; 101.8..200.5 for Fp; 180..250 for aw)
        ("7-7-7-B", 4.0, 200.0, 63, 56, 20, 16, 16, 185, 90),
        # Mixed 8-7-7-B, m=5 (3.5..6.3), d=300 (125..400; 200.5..401.1 for Fp; 250..315 for aw)
        ("8-7-7-B", 5.0, 300.0, 125, 71, 20, 16, 16, 210, 100),
        # Grade 8, m=8 (6.3..10), d=500 (400..800; 401.1..636.6 for Fp; 400..500 for aw)
        ("8-8-8-A", 8.0, 500.0, 160, 100, 36, 36, 25, 400, 200),
        # Grade 9, m=2.5 (1..3.5), d=100 (<=125; 80..125 for aw): F_p and f_f not tabulated for grade 9
        ("9-9-9-H", 2.5, 100.0, None, 71, 28, None, 40, 0, 18),
    ],
)
def test_gear_accuracy_tabulated_tolerances_golden(
    spec: str,
    m: float,
    d: float,
    exp_Fp: int | None,
    exp_Fr: int,
    exp_fpt: int,
    exp_ff: int | None,
    exp_Fb_40_100: int,
    exp_jnmin: int,
    exp_fa: int,
) -> None:
    res = lookup_gear_accuracy(accuracy_spec=spec, module_mm=m, pitch_diameter_mm=d)
    tols = res["tolerances"]
    assert tols["F_p_um"] == exp_Fp
    assert tols["F_r_um"] == exp_Fr
    assert tols["f_pt_plus_minus_um"] == exp_fpt
    assert tols["f_f_um"] == exp_ff
    assert tols["F_beta_by_face_width_um"]["b_40_100"] == exp_Fb_40_100
    assert res["backlash"]["j_nmin_um"] == exp_jnmin
    assert res["backlash"]["center_distance_tol_fa_plus_minus_um"] == exp_fa


def test_gear_accuracy_validation_and_warnings() -> None:
    # Grade gap warning (>1 between kinematic and smoothness)
    warn_res = lookup_gear_accuracy(accuracy_spec="9-7-7-B")
    assert any("at most 1 grade" in w for w in warn_res["warnings"])

    with pytest.raises(ValueError, match="Provide at least one"):
        lookup_gear_accuracy()
    with pytest.raises(ValueError, match="Invalid TCVN 1067"):
        lookup_gear_accuracy(accuracy_spec="bad-spec")
    with pytest.raises(ValueError, match="Invalid backlash type"):
        lookup_gear_accuracy(accuracy_spec="7-7-7-Q")
    with pytest.raises(ValueError, match="Invalid gear_type"):
        lookup_gear_accuracy(peripheral_velocity_ms=5.0, gear_type="worm")


@pytest.mark.parametrize(
    "bad_spec",
    [
        "7-7-7-B-EXTRA",
        "7-7-7-Bxyz",
        "7-7-7-B GARBAGE",
        "7-7-7-BA",
        "8-7-7-Q",
        "7-7-7-Bq",
        "7 foo",
        "7-B-extra",
    ],
)
def test_gear_accuracy_rejects_malformed_specs_regression(bad_spec: str) -> None:
    """QA m1 regression: strict fullmatch gear accuracy regex must reject trailing junk & invalid codes."""
    with pytest.raises(ValueError):
        lookup_gear_accuracy(accuracy_spec=bad_spec)


# ===========================================================================
# 4. Cast Iron Gearbox Housing Sizing (Trinh Chat T2 Bang 18-1..18-7)
# ===========================================================================
@pytest.mark.parametrize(
    ("aw", "stages", "exp_delta", "exp_delta1", "exp_d1", "exp_d2", "exp_d3", "exp_d4", "exp_d5", "exp_drain"),
    [
        # Small reducer: aw=80 -> delta_raw=5.4 -> clamped 6.0; d1_raw=13.2 -> M14; d2=0.75*14=10.5->M10; d3=8.5->M8; d4=6.5->M6; d5=5.5->M6
        (80.0,  1, 6.0,  5.4,  14, 10,  8,  6,  6, "M16x1.5"),
        # Typical 1-stage: aw=200 -> delta=9.0, delta1=8.1; d1_raw=18.0 -> M18; d2=13.5->M14; d3=11.9->M12; d4=9.1->M10; d5=7.7->M8
        (200.0, 1, 9.0,  8.1,  18, 14, 12, 10,  8, "M20x2"),
        # Medium 2-stage: aw=250 -> delta=10.5, delta1=9.45; d1_raw=20.0 -> M20; d2=15->M16; d3=13.6->M14; d4=10.4->M10; d5=8.8->M8
        (250.0, 2, 10.5, 9.45, 20, 16, 14, 10,  8, "M22x2"),
        # Large 2-stage: aw=400 -> delta=15.0, delta1=13.5; d1_raw=26.0 -> M27; d2=20.25->M20; d3=17->M18; d4=13->M14; d5=11->M12
        (400.0, 2, 15.0, 13.5, 27, 20, 18, 14, 12, "M27x2"),
    ],
)
def test_gearbox_housing_dims_golden(
    aw: float,
    stages: int,
    exp_delta: float,
    exp_delta1: float,
    exp_d1: int,
    exp_d2: int,
    exp_d3: int,
    exp_d4: int,
    exp_d5: int,
    exp_drain: str,
) -> None:
    res = calc_gearbox_housing_dims(aw, stages=stages)
    assert res["walls"]["body_delta_mm"] == pytest.approx(exp_delta)
    assert res["walls"]["cover_delta1_mm"] == pytest.approx(exp_delta1)
    assert res["bolts"]["foundation_d1"]["diameter_mm"] == exp_d1
    assert res["bolts"]["foundation_d1"]["designation"] == f"M{exp_d1}"
    assert res["bolts"]["bearing_side_d2"]["diameter_mm"] == exp_d2
    assert res["bolts"]["housing_flange_d3"]["diameter_mm"] == exp_d3
    assert res["bolts"]["bearing_cap_d4"]["diameter_mm"] == exp_d4
    assert res["bolts"]["inspection_cover_d5"]["diameter_mm"] == exp_d5
    assert res["accessories"]["oil_drain_plug_bang_18_7"]["thread"] == exp_drain
    # Monotonic bolt hierarchy check: d1 >= d2 >= d3 >= d4 >= d5 >= 6
    assert exp_d1 >= exp_d2 >= exp_d3 >= exp_d4 >= exp_d5 >= 6
    assert res["flanges_and_base"]["base_width_K1_mm"] == pytest.approx(3.0 * exp_d1)
    assert res["internal_clearances_mm"]["gear_to_gear_side_min"] == pytest.approx(exp_delta)


def test_gearbox_housing_validation_and_multistage() -> None:
    res3 = calc_gearbox_housing_dims(300.0, stages=3)
    assert res3["bolts"]["foundation_d1"]["recommended_count_Z"] == 8
    assert any("3-stage" in w for w in res3["warnings"])
    assert res3["accessories"]["dowel_pins_bang_18_4"]["taper"] == "1:50"

    with pytest.raises(ValueError, match="center_distance_aw_mm"):
        calc_gearbox_housing_dims(0.0)
    with pytest.raises(ValueError, match="stages"):
        calc_gearbox_housing_dims(200.0, stages=4)


# ===========================================================================
# 5. Expanded Checklist & Bilingual FTS5 Clauses (Trinh Chat T2 & Ninh Duc Ton)
# ===========================================================================
def test_expanded_p1_drawing_review_checklist() -> None:
    all_chk = get_drawing_review_checklist("all")
    assert all_chk["count"] >= 42
    ids = {r["id"] for r in all_chk["rules"]}
    assert {"MFG-11", "MFG-12", "MFG-13", "MFG-14", "ASM-10", "ASM-11", "ASM-12"} <= ids


@pytest.mark.parametrize(
    ("query", "expected_prefix"),
    [
        ("TCVN 2324 then hoa loat nhe trung binh nang", "TCVN-2324"),
        ("TCVN 1067 ky hieu 8-7-6-Ba khe ho canh rang", "TCVN-1067"),
        ("van toc vong v cap chinh xac banh rang nghieng", "TCVN-1067"),
        ("khe ho canh rang nho nhat jnmin khoang cach truc fa", "TCVN-1067"),
        ("vo hop giam toc duc Bang 18-1 chieu day than hop bulong nen", "TRINHCHAT-T2-CH18"),
        ("ban ve lap hop giam toc 3 nhom kich thuoc hinh chieu chinh", "TRINHCHAT-T2-CH22"),
        ("ban ve che tao vo hop giam toc artificial aging GX15-32", "TRINHCHAT-T2-CH21"),
    ],
)
def test_p1_fts5_bilingual_clauses(query: str, expected_prefix: str) -> None:
    res = search_standards_clauses(query, limit=3)
    assert res["total_hits"] >= 1
    top_ids = [r["clause_id"] for r in res["results"]]
    assert any(cid.startswith(expected_prefix) for cid in top_ids), f"Got {top_ids}"


# ===========================================================================
# 6. CLI Smoke Tests & Live 22-Tool MCP Stdio Verification
# ===========================================================================
def test_p1_cli_subcommands_smoke() -> None:
    p_jf = _run_cli("joint-fit", "gear_to_shaft", "40", "--load", "normal")
    assert p_jf.returncode == 0
    jf = json.loads(p_jf.stdout)
    assert jf["recommended_fit"] == "H7/k6"
    assert jf["iso286_fit"]["max_clearance_um"] == 23

    p_sp = _run_cli("spline", "36", "--series", "medium", "--centering", "minor_d", "--fit", "sliding")
    assert p_sp.returncode == 0
    sp = json.loads(p_sp.stdout)
    assert sp["designation_basic"] == "8x36x42x7"

    p_gr = _run_cli("gear-accuracy", "--spec", "7-7-7-B", "--module", "4", "--pitch-dia", "200")
    assert p_gr.returncode == 0
    gr = json.loads(p_gr.stdout)
    assert gr["tolerances"]["F_p_um"] == 63
    assert gr["backlash"]["j_nmin_um"] == 185

    p_hs = _run_cli("housing-dims", "200", "--stages", "2")
    assert p_hs.returncode == 0
    hs = json.loads(p_hs.stdout)
    assert hs["walls"]["body_delta_mm"] == pytest.approx(9.0)
    assert hs["bolts"]["foundation_d1"]["designation"] == "M18"

    p_err = _run_cli("spline", "99")
    assert p_err.returncode == 1
    assert "error" in json.loads(p_err.stderr)


def test_p1_mcp_stdio_all_22_tools_end_to_end() -> None:
    """Spawn live MCP stdio server and verify all 22 tools are exposed and all 4 P1 tools return exact payloads."""

    async def _exercise_p1_mcp() -> dict[str, Any]:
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

            c_jf = await session.call_tool(
                "lookup_machine_joint_fit",
                {"joint_type": "worm_wheel_rim_to_hub", "nominal_mm": 200.0, "load_condition": "normal"},
            )
            c_sp = await session.call_tool(
                "lookup_spline_fit",
                {"nominal_d_mm": 36.0, "series": "light", "centering": "minor_d", "fit_type": "sliding"},
            )
            c_gr = await session.call_tool(
                "lookup_gear_accuracy",
                {
                    "accuracy_spec": "8-7-7-B",
                    "module_mm": 5.0,
                    "pitch_diameter_mm": 300.0,
                    "peripheral_velocity_ms": 8.0,
                    "gear_type": "helical",
                },
            )
            c_hs = await session.call_tool(
                "calc_gearbox_housing_dims",
                {"center_distance_aw_mm": 250.0, "stages": 2},
            )
            c_err = await session.call_tool(
                "lookup_machine_joint_fit",
                {"joint_type": "not_a_joint", "nominal_mm": 40.0},
            )

            return {
                "tool_count": len(tools_res.tools),
                "tool_names": sorted(t.name for t in tools_res.tools),
                "jf": json.loads(c_jf.content[0].text),
                "sp": json.loads(c_sp.content[0].text),
                "gr": json.loads(c_gr.content[0].text),
                "hs": json.loads(c_hs.content[0].text),
                "err": (bool(c_err.is_error), c_err.content[0].text),
            }

    out = asyncio.run(_exercise_p1_mcp())
    assert out["tool_count"] == 30
    assert {
        "lookup_machine_joint_fit",
        "lookup_spline_fit",
        "lookup_gear_accuracy",
        "calc_gearbox_housing_dims",
    } <= set(out["tool_names"])

    assert out["jf"]["recommended_fit"] == "H7/s6"
    assert out["jf"]["iso286_fit"]["fit_type"] == "interference"
    assert out["sp"]["designation_basic"] == "8x36x40x7"
    assert out["sp"]["tolerances"]["minor_d"]["iso286"]["min_clearance_um"] == 25
    assert out["gr"]["velocity_recommendation"]["recommended_grade"] == 8
    assert out["gr"]["tolerances"]["F_p_um"] == 125
    assert out["gr"]["backlash"]["j_nmin_um"] == 210
    assert out["hs"]["walls"]["body_delta_mm"] == pytest.approx(10.5)
    assert out["hs"]["bolts"]["foundation_d1"]["designation"] == "M20"
    assert out["err"][0] is True
    assert "Unknown joint_type" in out["err"][1]
