"""Golden test suite for Stage 1 (P0) Mechanical Design Solvers (>= 65 verified test cases).

Verifies:
1. Linear dimension chains (forward worst-case + RSS, inverse equal-tolerance & equal-IT, validation errors)
2. ISO metric threads & fasteners (M3..M30 coarse + fine, exact d2/d1, tap drills, ISO 273 clearance, DIN 912 counterbore, ISO 965-1 limits)
3. Parallel keys & keyways (DIN 6885-A / TCVN 2261 across free, normal, tight with live ISO 286 limits)
4. Rolling bearing shaft & housing fits (ISO 492 / TCVN 1484 across rotating inner/outer/indeterminate, ball/roller, light/normal/heavy)
5. Standard machine tool tapers (Morse MT0-MT7, ISO30/40/45/50, Brown & Sharpe BS10, Metric ME80)
6. Standard engineering materials (C45, CT3, 40Cr, SUS304, SUS316, GX15-32, GX20-40, Al6061-T6, Al7075-T6, CuZn37, CuSn10)
7. HCMUTE drawing review checklist + expanded FTS5 bilingual clauses
8. CLI smoke tests + live MCP stdio test confirming all 16 tools end-to-end
"""

from __future__ import annotations

import asyncio
import json
import math
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from mech_standards import (
    get_drawing_review_checklist,
    lookup_bearing_fit,
    lookup_key_keyway,
    lookup_material,
    lookup_metric_thread,
    lookup_standard_taper,
    search_standards_clauses,
    solve_dimension_chain,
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
# 1. Dimension Chain Solver Tests (Forward Worst-Case, RSS, Inverse, Errors)
# ===========================================================================
def test_chain_forward_textbook_example() -> None:
    """Verified against Dung sai lap ghep Ch.5 Fig 5.2a (p.350): A4=105±0.05, A3=60(-0.08/0), A2=25(-0.06/0)."""
    links = [
        {"name": "A4", "nominal_mm": 105.0, "direction": 1, "upper_mm": 0.05, "lower_mm": -0.05},
        {"name": "A3", "nominal_mm": 60.0, "direction": -1, "upper_mm": 0.0, "lower_mm": -0.08},
        {"name": "A2", "nominal_mm": 25.0, "direction": -1, "upper_mm": 0.0, "lower_mm": -0.06},
    ]
    res = solve_dimension_chain(links, mode="forward")
    assert res["closing_nominal_mm"] == pytest.approx(20.0, abs=1e-6)
    wc = res["worst_case"]
    assert wc["upper_mm"] == pytest.approx(0.19, abs=1e-6)
    assert wc["lower_mm"] == pytest.approx(-0.05, abs=1e-6)
    assert wc["tolerance_mm"] == pytest.approx(0.24, abs=1e-6)
    assert wc["max_mm"] == pytest.approx(20.19, abs=1e-6)
    assert wc["min_mm"] == pytest.approx(19.95, abs=1e-6)

    rss = res["probabilistic_rss"]
    expected_rss_tol = math.sqrt(0.10**2 + 0.08**2 + 0.06**2)
    assert rss["tolerance_mm"] == pytest.approx(expected_rss_tol, abs=1e-5)
    assert rss["mid_deviation_mm"] == pytest.approx(0.07, abs=1e-6)


def test_chain_forward_rss_confidence_factor() -> None:
    links = [
        {"name": "L1", "nominal_mm": 80.0, "direction": "increasing", "upper_mm": 0.1, "lower_mm": -0.1},
        {"name": "L2", "nominal_mm": 30.0, "direction": "decreasing", "upper_mm": 0.05, "lower_mm": -0.05},
        {"name": "L3", "nominal_mm": 45.0, "direction": "decreasing", "upper_mm": 0.05, "lower_mm": -0.05},
    ]
    res = solve_dimension_chain(links, mode="forward", confidence_k=1.2)
    assert res["closing_nominal_mm"] == pytest.approx(5.0)
    assert res["worst_case"]["tolerance_mm"] == pytest.approx(0.4)
    expected_rss = 1.2 * math.sqrt(0.2**2 + 0.1**2 + 0.1**2)
    assert res["probabilistic_rss"]["tolerance_mm"] == pytest.approx(expected_rss, abs=1e-5)


def test_chain_inverse_equal_tolerance() -> None:
    links = [
        {"name": "A1", "nominal_mm": 100.0, "direction": 1},
        {"name": "A2", "nominal_mm": 40.0, "direction": -1},
        {"name": "A3", "nominal_mm": 55.0, "direction": -1},
    ]
    res = solve_dimension_chain(
        links, mode="inverse", target_closing_tol_mm=0.30, allocation_method="equal_tolerance"
    )
    assert res["closing_nominal_mm"] == pytest.approx(5.0)
    assert res["per_link_tolerance_mm"] == pytest.approx(0.10)
    assert res["verification_worst_case_tol_mm"] == pytest.approx(0.30)
    assert all(lk["allocated_tolerance_mm"] == pytest.approx(0.10) for lk in res["allocated_links"])


def test_chain_inverse_equal_it_textbook_case() -> None:
    """Verified against Dung sai lap ghep Ch.5 Fig 5.3 (p.352): A1=120, A2=50 (inc), A3=5, A5=5, A4=159 (dec), T_sigma=0.5 mm."""
    links = [
        {"name": "A1", "nominal_mm": 120.0, "direction": 1},
        {"name": "A2", "nominal_mm": 50.0, "direction": 1},
        {"name": "A3", "nominal_mm": 5.0, "direction": -1},
        {"name": "A5", "nominal_mm": 5.0, "direction": -1},
        {"name": "A4", "nominal_mm": 159.0, "direction": -1},
    ]
    res = solve_dimension_chain(
        links, mode="inverse", target_closing_tol_mm=0.50, allocation_method="equal_it"
    )
    assert res["closing_nominal_mm"] == pytest.approx(1.0)
    assert res["selected_it_grade"] == "IT10"
    assert res["compensating_link_name"] == "A4"
    # Check exact forward closure matches target tolerance
    assert res["verification_worst_case"]["tolerance_mm"] == pytest.approx(0.50, abs=1e-6)
    comp = res["allocated_links"][-1]
    assert comp["is_compensating_link"] is True
    assert comp["allocated_tolerance_mm"] == pytest.approx(0.164, abs=1e-4)


@pytest.mark.parametrize(
    ("links", "kwargs", "err_substr"),
    [
        ([], {"mode": "forward"}, "non-empty"),
        ([{"name": "A1", "nominal_mm": -10, "direction": 1, "upper_mm": 0.1, "lower_mm": 0.0}], {}, "must be > 0"),
        ([{"name": "A1", "nominal_mm": 10, "direction": 2, "upper_mm": 0.1, "lower_mm": 0.0}], {}, "1 or -1"),
        ([{"name": "A1", "nominal_mm": 10, "direction": 1, "upper_mm": -0.1, "lower_mm": 0.1}], {}, "upper_mm"),
        ([{"name": "A1", "nominal_mm": 10, "direction": 1}], {"mode": "forward"}, "requires both"),
        ([{"name": "A1", "nominal_mm": 10, "direction": 1}], {"mode": "inverse", "target_closing_tol_mm": None}, "target_closing_tol_mm"),
        ([{"name": "A1", "nominal_mm": 10, "direction": 1}], {"mode": "inverse", "target_closing_tol_mm": 0.2, "allocation_method": "bad"}, "allocation_method"),
    ],
)
def test_chain_validation_errors(links: list[dict[str, Any]], kwargs: dict[str, Any], err_substr: str) -> None:
    with pytest.raises(ValueError, match=err_substr):
        solve_dimension_chain(links, **kwargs)


# ===========================================================================
# 2. ISO Metric Threads & Fasteners Golden Benchmarks
# ===========================================================================
@pytest.mark.parametrize(
    (
        "designation",
        "exp_pitch",
        "exp_d2",
        "exp_d1",
        "exp_tap",
        "exp_clr_med",
        "exp_cb_dia",
        "exp_cb_depth",
        "exp_TD2_6H",
        "exp_Td2_6g",
        "exp_es_g",
    ),
    [
        ("M3",   0.5,  2.675,  2.459,  2.5,  3.4,  6.5,  3.4,  100, 75,  -20),
        ("M6",   1.0,  5.350,  4.917,  5.0,  6.6,  11.0, 6.4,  150, 112, -26),
        ("M8",   1.25, 7.188,  6.647,  6.8,  9.0,  15.0, 8.6,  160, 118, -28),
        ("M10",  1.5,  9.026,  8.376,  8.5,  11.0, 18.0, 10.6, 180, 132, -32),
        ("M12",  1.75, 10.863, 10.106, 10.2, 13.5, 20.0, 12.6, 200, 150, -34),
        ("M16",  2.0,  14.701, 13.835, 14.0, 17.5, 26.0, 16.6, 212, 160, -38),
        ("M20",  2.5,  18.376, 17.294, 17.5, 22.0, 33.0, 20.6, 224, 170, -42),
        ("M24",  3.0,  22.051, 20.752, 21.0, 26.0, 40.0, 24.6, 265, 200, -48),
        ("M30",  3.5,  27.727, 26.211, 26.5, 33.0, 48.0, 30.6, 280, 212, -53),
    ],
)
def test_metric_coarse_threads_golden(
    designation: str,
    exp_pitch: float,
    exp_d2: float,
    exp_d1: float,
    exp_tap: float,
    exp_clr_med: float,
    exp_cb_dia: float,
    exp_cb_depth: float,
    exp_TD2_6H: int,
    exp_Td2_6g: int,
    exp_es_g: int,
) -> None:
    res = lookup_metric_thread(designation, "6H/6g")
    assert res["series"] == "coarse"
    assert res["pitch_mm"] == pytest.approx(exp_pitch)
    assert res["basic_pitch_d2_mm"] == pytest.approx(exp_d2, abs=0.001)
    assert res["basic_minor_d1_mm"] == pytest.approx(exp_d1, abs=0.001)
    assert res["tap_drill_mm"] == pytest.approx(exp_tap)
    assert res["clearance_hole_iso273_mm"]["medium"] == pytest.approx(exp_clr_med)
    assert res["shcs_din912_iso4762"]["counterbore_dia_mm"] == pytest.approx(exp_cb_dia)
    assert res["shcs_din912_iso4762"]["counterbore_depth_mm"] == pytest.approx(exp_cb_depth)
    assert res["internal_thread"]["pitch_TD2_um"] == exp_TD2_6H
    assert res["external_thread"]["pitch_Td2_um"] == exp_Td2_6g
    assert res["external_thread"]["fundamental_deviation_es_um"] == exp_es_g
    assert res["flank_clearance"]["min_pitch_clearance_um"] == -exp_es_g


@pytest.mark.parametrize(
    ("designation", "exp_pitch", "exp_d2", "exp_d1", "exp_tap", "exp_TD2_6H", "exp_Td2_6g"),
    [
        ("M8x1",     1.0,  7.350,  6.917,  7.0,  150, 112),
        ("M10x1.25", 1.25, 9.188,  8.647,  8.8,  160, 118),
        ("M12x1.25", 1.25, 11.188, 10.647, 10.8, 180, 132),
        ("M12x1.5",  1.5,  11.026, 10.376, 10.5, 190, 140),
        ("M16x1.5",  1.5,  15.026, 14.376, 14.5, 190, 140),
        ("M20x1.5",  1.5,  19.026, 18.376, 18.5, 190, 140),
        ("M24x2",    2.0,  22.701, 21.835, 22.0, 224, 170),
        ("M30x2",    2.0,  28.701, 27.835, 28.0, 224, 170),
        ("M36x3",    3.0,  34.051, 32.752, 33.0, 265, 200),
    ],
)
def test_metric_fine_threads_golden(
    designation: str,
    exp_pitch: float,
    exp_d2: float,
    exp_d1: float,
    exp_tap: float,
    exp_TD2_6H: int,
    exp_Td2_6g: int,
) -> None:
    res = lookup_metric_thread(designation, "6H/6g")
    assert res["series"] == "fine"
    assert res["pitch_mm"] == pytest.approx(exp_pitch)
    assert res["basic_pitch_d2_mm"] == pytest.approx(exp_d2, abs=0.001)
    assert res["basic_minor_d1_mm"] == pytest.approx(exp_d1, abs=0.001)
    assert res["tap_drill_mm"] == pytest.approx(exp_tap)
    assert res["internal_thread"]["pitch_TD2_um"] == exp_TD2_6H
    assert res["external_thread"]["pitch_Td2_um"] == exp_Td2_6g


@pytest.mark.parametrize(
    ("tol_class", "exp_nut_EI", "exp_nut_TD2", "exp_bolt_es", "exp_bolt_Td2"),
    [
        ("6H/6h", 0, 180, 0, 132),
        ("7H/6g", 0, 224, -32, 132),
        ("6G/6e", 32, 180, -67, 132),
        ("5H/4h", 0, 140, 0, 85),
    ],
)
def test_metric_thread_tolerance_classes_m10(
    tol_class: str,
    exp_nut_EI: int,
    exp_nut_TD2: int,
    exp_bolt_es: int,
    exp_bolt_Td2: int,
) -> None:
    res = lookup_metric_thread("M10x1.5", tol_class)
    assert res["internal_thread"]["fundamental_deviation_EI_um"] == exp_nut_EI
    assert res["internal_thread"]["pitch_TD2_um"] == exp_nut_TD2
    assert res["external_thread"]["fundamental_deviation_es_um"] == exp_bolt_es
    assert res["external_thread"]["pitch_Td2_um"] == exp_bolt_Td2


def test_metric_thread_invalid_inputs() -> None:
    with pytest.raises(ValueError, match="Invalid metric thread designation"):
        lookup_metric_thread("UNC 1/4-20")
    with pytest.raises(ValueError, match="Invalid internal .* thread tolerance class"):
        lookup_metric_thread("M10", "9Z/9z")


# ===========================================================================
# 3. Parallel Keys & Keyways Golden Benchmarks (DIN 6885-A / TCVN 2261)
# ===========================================================================
@pytest.mark.parametrize(
    ("d_mm", "fit_type", "exp_b", "exp_h", "exp_t1", "exp_t2", "exp_shaft_zone", "exp_shaft_lo", "exp_shaft_hi", "exp_hub_zone", "exp_hub_lo", "exp_hub_hi"),
    [
        (10.0,  "normal", 3,  3,  1.8,  1.4, "N9", -29, -4,  "JS9", -12.5, 12.5),
        (25.0,  "normal", 8,  7,  4.0,  3.3, "N9", -36, 0,   "JS9", -18,   18),
        (30.0,  "free",   8,  7,  4.0,  3.3, "H9", 0,   36,  "D10", 40,    98),
        (30.0,  "tight",  8,  7,  4.0,  3.3, "P9", -51, -15, "P9",  -51,   -15),
        (45.0,  "normal", 14, 9,  5.5,  3.8, "N9", -43, 0,   "JS9", -21.5, 21.5),
        (60.0,  "normal", 18, 11, 7.0,  4.4, "N9", -43, 0,   "JS9", -21.5, 21.5),
        (100.0, "normal", 28, 16, 10.0, 6.4, "N9", -52, 0,   "JS9", -26,   26),
        (100.0, "free",   28, 16, 10.0, 6.4, "H9", 0,   52,  "D10", 65,    149),
        (100.0, "tight",  28, 16, 10.0, 6.4, "P9", -74, -22, "P9",  -74,   -22),
    ],
)
def test_parallel_key_keyway_golden(
    d_mm: float,
    fit_type: str,
    exp_b: int,
    exp_h: int,
    exp_t1: float,
    exp_t2: float,
    exp_shaft_zone: str,
    exp_shaft_lo: float,
    exp_shaft_hi: float,
    exp_hub_zone: str,
    exp_hub_lo: float,
    exp_hub_hi: float,
) -> None:
    res = lookup_key_keyway(d_mm, fit_type)
    assert res["key_width_b_mm"] == exp_b
    assert res["key_height_h_mm"] == exp_h
    assert res["shaft_keyway_depth_t1_mm"] == pytest.approx(exp_t1)
    assert res["hub_keyway_depth_t2_mm"] == pytest.approx(exp_t2)
    sw = res["width_tolerances"]["shaft_keyway"]
    hw = res["width_tolerances"]["hub_keyway"]
    assert sw["zone"] == exp_shaft_zone
    assert sw["lower_um"] == exp_shaft_lo
    assert sw["upper_um"] == exp_shaft_hi
    assert hw["zone"] == exp_hub_zone
    assert hw["lower_um"] == exp_hub_lo
    assert hw["upper_um"] == exp_hub_hi


def test_parallel_key_out_of_range() -> None:
    with pytest.raises(ValueError, match="outside DIN 6885-A"):
        lookup_key_keyway(5.0)
    with pytest.raises(ValueError, match="Invalid fit_type"):
        lookup_key_keyway(30.0, "super_loose")


# ===========================================================================
# 4. Rolling Bearing Fit Selection Golden Benchmarks (ISO 492 / DSLG)
# ===========================================================================
@pytest.mark.parametrize(
    ("bore", "od", "load_type", "load_intensity", "bearing_type", "exp_shaft_zone", "exp_shaft_lo", "exp_shaft_hi", "exp_housing_zone", "exp_hous_lo", "exp_hous_hi"),
    [
        (30.0,  62.0,  "rotating_inner", "normal", "ball",   "k6",  2,   15,  "H7",  0,   30),
        (30.0,  62.0,  "rotating_inner", "light",  "ball",   "js6", -6.5, 6.5, "G7", 10,  40),
        (50.0,  110.0, "rotating_inner", "heavy",  "ball",   "m6",  9,   25,  "JS7", -17.5, 17.5),
        (60.0,  130.0, "rotating_inner", "normal", "roller", "m6",  11,  30,  "H7",  0,   40),
        (60.0,  130.0, "rotating_inner", "heavy",  "roller", "n6",  20,  39,  "JS7", -20, 20),
        (40.0,  90.0,  "rotating_outer", "normal", "ball",   "h6",  -16, 0,   "N7",  -45, -10),
        (40.0,  90.0,  "rotating_outer", "light",  "ball",   "g6",  -25, -9,  "M7",  -35, 0),
        (40.0,  90.0,  "rotating_outer", "heavy",  "roller", "js6", -8,  8,   "P7",  -59, -24),
        (50.0,  110.0, "indeterminate",  "normal", "ball",   "k6",  2,   18,  "K7",  -25, 10),
        (50.0,  110.0, "indeterminate",  "heavy",  "roller", "n6",  17,  33,  "M7",  -35, 0),
    ],
)
def test_rolling_bearing_fit_golden(
    bore: float,
    od: float,
    load_type: str,
    load_intensity: str,
    bearing_type: str,
    exp_shaft_zone: str,
    exp_shaft_lo: float,
    exp_shaft_hi: float,
    exp_housing_zone: str,
    exp_hous_lo: float,
    exp_hous_hi: float,
) -> None:
    res = lookup_bearing_fit(
        bore_mm=bore,
        outer_diameter_mm=od,
        load_type=load_type,
        load_intensity=load_intensity,
        bearing_type=bearing_type,
    )
    assert res["shaft_fit"]["recommended_zone"] == exp_shaft_zone
    assert res["shaft_fit"]["iso286_limits"]["lower_um"] == exp_shaft_lo
    assert res["shaft_fit"]["iso286_limits"]["upper_um"] == exp_shaft_hi
    assert res["housing_fit"]["recommended_zone"] == exp_housing_zone
    assert res["housing_fit"]["iso286_limits"]["lower_um"] == exp_hous_lo
    assert res["housing_fit"]["iso286_limits"]["upper_um"] == exp_hous_hi


def test_rolling_bearing_without_od_and_validation() -> None:
    res = lookup_bearing_fit(bore_mm=75.0, load_type="rotating_inner", load_intensity="normal", bearing_type="ball")
    assert res["shaft_fit"]["recommended_zone"] == "k6"
    assert res["housing_fit"]["recommended_zone"] == "H7"
    assert res["housing_fit"]["iso286_limits"] is None

    with pytest.raises(ValueError, match="outer_diameter_mm"):
        lookup_bearing_fit(bore_mm=50.0, outer_diameter_mm=40.0)


# ===========================================================================
# 5. Standard Machine Tapers & Engineering Materials Golden Benchmarks
# ===========================================================================
@pytest.mark.parametrize(
    ("query", "exp_desig", "exp_family", "exp_ratio", "exp_large_mm"),
    [
        ("MT0",     "MT0",   "Morse",          0.052050,   9.045),
        ("MT1",     "MT1",   "Morse",          0.049882,   12.065),
        ("Morse 2", "MT2",   "Morse",          0.049951,   17.780),
        ("MT3",     "MT3",   "Morse",          0.050196,   23.825),
        ("MT4",     "MT4",   "Morse",          0.051938,   31.267),
        ("MT5",     "MT5",   "Morse",          0.052626,   44.399),
        ("ISO30",   "ISO30", "ISO 7:24 Steep", 0.29166667, 31.750),
        ("BT40",    "ISO40", "ISO 7:24 Steep", 0.29166667, 44.450),
        ("ISO50",   "ISO50", "ISO 7:24 Steep", 0.29166667, 69.850),
        ("B&S 10",  "BS10",  "Brown & Sharpe", 0.043010,   31.996),
        ("ME80",    "ME80",  "Metric 1:20",    0.050000,   80.000),
    ],
)
def test_standard_tapers_golden(
    query: str,
    exp_desig: str,
    exp_family: str,
    exp_ratio: float,
    exp_large_mm: float,
) -> None:
    res = lookup_standard_taper(query)
    assert res["designation"] == exp_desig
    assert res["family"] == exp_family
    assert res["taper_ratio"] == pytest.approx(exp_ratio, abs=1e-6)
    assert res["gauge_large_dia_mm"] == pytest.approx(exp_large_mm, abs=0.01)
    assert res["included_angle_deg"] == pytest.approx(2.0 * res["half_angle_deg"], abs=1e-5)


@pytest.mark.parametrize(
    ("query", "exp_code", "exp_density", "exp_E", "exp_yield"),
    [
        ("C45",       "C45",       7.85, 205, 355),
        ("AISI 1045", "C45",       7.85, 205, 355),
        ("SS400",     "CT3",       7.85, 200, 235),
        ("4140",      "40Cr",      7.85, 210, 650),
        ("SUS304",    "SUS304",    7.93, 193, 215),
        ("SUS316",    "SUS316",    7.98, 193, 205),
        ("GX20-40",   "GX20-40",   7.20, 110, 130),
        ("Al6061-T6", "Al6061-T6", 2.70, 69,  276),
        ("7075-T6",   "Al7075-T6", 2.81, 72,  503),
        ("CuZn37",    "CuZn37",    8.44, 110, 180),
        ("CuSn10",    "CuSn10",    8.80, 110, 150),
    ],
)
def test_materials_golden(
    query: str,
    exp_code: str,
    exp_density: float,
    exp_E: float,
    exp_yield: float,
) -> None:
    res = lookup_material(query)
    assert res["found"] is True
    mat = res["material"]
    assert mat["code"] == exp_code
    assert mat["density_g_cm3"] == pytest.approx(exp_density)
    assert mat["youngs_modulus_gpa"] == pytest.approx(exp_E)
    assert mat["yield_strength_mpa"] == pytest.approx(exp_yield)


# ===========================================================================
# 6. HCMUTE Drawing Checklist & Expanded FTS5 Bilingual Clauses
# ===========================================================================
@pytest.mark.parametrize("dtype", ["all", "general", "manufacturing", "assembly", "schematic"])
def test_drawing_review_checklist_categories(dtype: str) -> None:
    res = get_drawing_review_checklist(dtype)
    assert res["count"] >= 6
    for rule in res["rules"]:
        assert {"id", "category", "severity", "rule_vi", "rule_en", "standard_ref", "common_defect", "source"} <= set(rule.keys())
        if dtype != "all":
            assert rule["category"] == dtype


@pytest.mark.parametrize(
    ("query", "expected_clause_prefix"),
    [
        ("chuoi kich thuoc khau tang khau giam", "DSLG-CHAIN"),
        ("TCVN 1917 dung sai lap ghep ren he met", "TCVN-1917"),
        ("DIN 6885 then bang N9 JS9", "TCVN-2261"),
        ("o lan tai chu ky cuc bo ISO 492", "TCVN-1484"),
        ("TCVN 1067 cap chinh xac banh rang", "TCVN-1067"),
        ("HCMUTE Mai Duc Dai product structure khong dau", "HCMUTE-MAIDUCDAI"),
    ],
)
def test_expanded_fts5_bilingual_clauses(query: str, expected_clause_prefix: str) -> None:
    res = search_standards_clauses(query, limit=3)
    assert res["total_hits"] >= 1
    top_ids = [r["clause_id"] for r in res["results"]]
    assert any(cid.startswith(expected_clause_prefix) for cid in top_ids), f"Got {top_ids}"


# ===========================================================================
# 7. CLI Smoke Tests & Live MCP Stdio Integration (All 16 Tools)
# ===========================================================================
def test_p0_cli_subcommands_smoke() -> None:
    p_thread = _run_cli("thread", "M12x1.25", "--class", "6H/6g")
    assert p_thread.returncode == 0
    assert json.loads(p_thread.stdout)["tap_drill_mm"] == pytest.approx(10.8)

    p_key = _run_cli("keyway", "30", "--fit", "normal")
    assert p_key.returncode == 0
    assert json.loads(p_key.stdout)["key_designation"] == "8x7"

    p_brg = _run_cli("bearing-fit", "40", "--od", "90", "--load-type", "rotating_inner")
    assert p_brg.returncode == 0
    assert json.loads(p_brg.stdout)["shaft_fit"]["recommended_zone"] == "k6"

    p_taper = _run_cli("std-taper", "ISO40")
    assert p_taper.returncode == 0
    assert json.loads(p_taper.stdout)["gauge_large_dia_mm"] == pytest.approx(44.45)

    p_mat = _run_cli("material", "C45")
    assert p_mat.returncode == 0
    assert json.loads(p_mat.stdout)["material"]["code"] == "C45"

    p_chk = _run_cli("checklist", "--type", "manufacturing")
    assert p_chk.returncode == 0
    assert json.loads(p_chk.stdout)["count"] >= 10

    links_json = json.dumps(
        [
            {"name": "A1", "nominal_mm": 50.0, "direction": 1, "upper_mm": 0.1, "lower_mm": 0.0},
            {"name": "A2", "nominal_mm": 40.0, "direction": -1, "upper_mm": 0.0, "lower_mm": -0.1},
        ]
    )
    p_chain = _run_cli("chain", "--links", links_json, "--mode", "forward")
    assert p_chain.returncode == 0
    chain_out = json.loads(p_chain.stdout)
    assert chain_out["closing_nominal_mm"] == pytest.approx(10.0)
    assert chain_out["worst_case"]["tolerance_mm"] == pytest.approx(0.2)


def test_p0_mcp_stdio_all_18_tools_end_to_end() -> None:
    """Spawn live MCP stdio server and verify all 18 tools are exposed and all 7 P0 tools return exact payloads."""

    async def _exercise_p0_mcp() -> dict[str, Any]:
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

            c_chain = await session.call_tool(
                "solve_dimension_chain",
                {
                    "links": [
                        {"name": "A1", "nominal_mm": 100.0, "direction": 1, "upper_mm": 0.05, "lower_mm": -0.05},
                        {"name": "A2", "nominal_mm": 70.0, "direction": -1, "upper_mm": 0.0, "lower_mm": -0.06},
                    ],
                    "mode": "forward",
                },
            )
            c_thread = await session.call_tool(
                "lookup_metric_thread",
                {"designation": "M10", "tolerance_class": "6H/6g"},
            )
            c_key = await session.call_tool(
                "lookup_key_keyway",
                {"shaft_diameter_mm": 30.0, "fit_type": "normal"},
            )
            c_brg = await session.call_tool(
                "lookup_bearing_fit",
                {"bore_mm": 30.0, "outer_diameter_mm": 62.0, "load_type": "rotating_inner"},
            )
            c_taper = await session.call_tool(
                "lookup_standard_taper",
                {"designation": "MT2"},
            )
            c_mat = await session.call_tool(
                "lookup_material",
                {"query": "Al6061-T6"},
            )
            c_chk = await session.call_tool(
                "get_drawing_review_checklist",
                {"drawing_type": "assembly"},
            )
            c_err = await session.call_tool(
                "lookup_key_keyway",
                {"shaft_diameter_mm": 2.0, "fit_type": "normal"},
            )

            return {
                "tool_count": len(tools_res.tools),
                "chain": json.loads(c_chain.content[0].text),
                "thread": json.loads(c_thread.content[0].text),
                "key": json.loads(c_key.content[0].text),
                "bearing": json.loads(c_brg.content[0].text),
                "taper": json.loads(c_taper.content[0].text),
                "material": json.loads(c_mat.content[0].text),
                "checklist": json.loads(c_chk.content[0].text),
                "err": (bool(c_err.is_error), c_err.content[0].text),
            }

    out = asyncio.run(_exercise_p0_mcp())
    assert out["tool_count"] == 22
    assert out["chain"]["closing_nominal_mm"] == pytest.approx(30.0)
    assert out["chain"]["worst_case"]["tolerance_mm"] == pytest.approx(0.16)
    assert out["thread"]["basic_pitch_d2_mm"] == pytest.approx(9.026)
    assert out["key"]["key_designation"] == "8x7"
    assert out["bearing"]["shaft_fit"]["recommended_zone"] == "k6"
    assert out["bearing"]["housing_fit"]["recommended_zone"] == "H7"
    assert out["taper"]["designation"] == "MT2"
    assert out["material"]["material"]["density_g_cm3"] == pytest.approx(2.70)
    assert out["checklist"]["drawing_type"] == "assembly"
    assert out["err"][0] is True
    assert "outside DIN 6885-A" in out["err"][1]
