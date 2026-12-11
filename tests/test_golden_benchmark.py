"""Golden benchmark test suite (>= 80 verified deterministic test cases)."""

from __future__ import annotations

import math

import pytest

from mech_standards import (
    calc_bonus_tolerance,
    calc_taper,
    lookup_fit,
    lookup_general_tolerance,
    lookup_surface_texture,
    lookup_tolerance_zone,
    resolve_standard,
    search_standards_clauses,
    verify_gdt_frame,
)
from mech_standards.iso286 import lookup_it_tolerance


# ===========================================================================
# 1. ISO 286 / TCVN 2244-2245 Golden Benchmarks (Zones, Boundaries, Delta, Fits)
# ===========================================================================
@pytest.mark.parametrize(
    ("nominal_mm", "zone", "expected_lower_um", "expected_upper_um"),
    [
        # Core benchmark suite at D=30 mm (step (18, 30], substep (24, 30])
        (30, "H7", 0, 21),
        (30, "g6", -20, -7),
        (30, "f7", -41, -20),
        (30, "k6", 2, 15),
        (30, "m6", 8, 21),
        (30, "p6", 22, 35),
        (30, "s6", 35, 48),
        # Core benchmark suite at D=50 mm (step (30, 50], substep (40, 50])
        (50, "H7", 0, 25),
        (50, "g6", -25, -9),
        (50, "h6", -16, 0),
        (50, "k6", 2, 18),
        (50, "n6", 17, 33),
        (50, "p6", 26, 42),
        # Delta rule hole benchmarks at D=25 mm (IT7=21, IT6=13, Delta=8)
        (25, "K7", -15, 6),
        (25, "M7", -21, 0),
        (25, "N7", -28, -7),
        (25, "P7", -35, -14),
        # ISO 286-1 Table 4 footnote b exception: M6 in (250, 315] has ES = -9 um
        (280, "M6", -41, -9),
        # <= 3 mm special rule: Delta = 0 for all grades
        (2.0, "K7", -10, 0),
        (2.0, "N7", -14, -4),
        (2.0, "P7", -16, -6),
        (3.0, "H7", 0, 10),
        # Boundary values across ALL standard steps (3, 6, 10, 18, 30, 50, 80, 120, 180, 250, 315, 400, 500)
        (6.0, "H7", 0, 12),
        (10.0, "H7", 0, 15),
        (18.0, "H7", 0, 18),
        (30.0, "H7", 0, 21),
        (30.1, "H7", 0, 25),  # strictly (30, 50], NOT (18, 30]
        (50.0, "H7", 0, 25),
        (80.0, "H7", 0, 30),
        (120.0, "H7", 0, 35),
        (180.0, "H7", 0, 40),
        (250.0, "H7", 0, 46),
        (315.0, "H7", 0, 52),
        (400.0, "H7", 0, 57),
        (500.0, "H7", 0, 63),
        # > 500..3150 mm range
        (600.0, "H7", 0, 70),
        (1000.0, "g6", -82, -26),
        (2000.0, "H8", 0, 230),
        (3150.0, "h7", -210, 0),
        # Symmetrical JS / js (including half-micrometer odd IT grades)
        (30.0, "JS7", -10.5, 10.5),
        (50.0, "js7", -12.5, 12.5),
        (50.0, "js6", -8, 8),
        # J / j asymmetric zones
        (30.0, "j6", -4, 9),
        (50.0, "j6", -5, 11),
        (30.0, "J7", -9, 12),
        (50.0, "J6", -6, 10),
        # Fine horology zones <= 10 mm
        (5.0, "cd7", -58, -46),
        (8.0, "ef6", -27, -18),
        (2.5, "fg6", -10, -4),
        # K > IT8 and N > IT8 rules (ES = 0 for 3 < D <= 500)
        (40.0, "K9", -62, 0),
        (40.0, "N9", -62, 0),
        (2.0, "N9", -29, -4),
        # Shaft k outside IT4..IT7 defaults to ei=0
        (30.0, "k8", 0, 33),
        # Sub-step sensitive interference zones
        (20.0, "u6", 41, 54),
        (25.0, "u6", 48, 61),
    ],
)
def test_iso286_tolerance_zones_golden(
    nominal_mm: float,
    zone: str,
    expected_lower_um: float,
    expected_upper_um: float,
) -> None:
    res = lookup_tolerance_zone(nominal_mm, zone)
    assert res["lower_um"] == expected_lower_um
    assert res["upper_um"] == expected_upper_um
    assert res["max_size_mm"] == round(nominal_mm + expected_upper_um / 1000.0, 6)
    assert res["min_size_mm"] == round(nominal_mm + expected_lower_um / 1000.0, 6)


@pytest.mark.parametrize(
    ("nominal_mm", "fit_str", "expected_type", "expected_basis", "min_clr", "max_clr", "max_int"),
    [
        (30.0, "H7/g6", "clearance", "hole_basis", 7, 41, 0),
        (30.0, "H7/f7", "clearance", "hole_basis", 20, 62, 0),
        (50.0, "H7/h6", "clearance", "both_basic", 0, 41, 0),
        (30.0, "H7/k6", "transition", "hole_basis", -15, 19, 15),
        (30.0, "H7/m6", "transition", "hole_basis", -21, 13, 21),
        (50.0, "H7/n6", "transition", "hole_basis", -33, 8, 33),
        (30.0, "H7/p6", "interference", "hole_basis", -35, -1, 35),
        (30.0, "H7/s6", "interference", "hole_basis", -48, -14, 48),
        (25.0, "K7/h6", "transition", "shaft_basis", -15, 19, 15),
        (25.0, "P7/h6", "interference", "shaft_basis", -35, -1, 35),
        (25.0, "G7/h6", "clearance", "shaft_basis", 7, 41, 0),
    ],
)
def test_iso286_fits_golden(
    nominal_mm: float,
    fit_str: str,
    expected_type: str,
    expected_basis: str,
    min_clr: float,
    max_clr: float,
    max_int: float,
) -> None:
    res = lookup_fit(nominal_mm, fit_str)
    assert res["fit_type"] == expected_type
    assert res["fit_basis"] == expected_basis
    assert res["min_clearance_um"] == min_clr
    assert res["max_clearance_um"] == max_clr
    assert res["max_interference_um"] == max_int


def test_iso286_separate_hole_shaft_args() -> None:
    res = lookup_fit(50.0, "H7", "p6")
    assert res["fit"] == "H7/p6"
    assert res["fit_type"] == "interference"
    assert res["min_interference_um"] == 1
    assert res["max_interference_um"] == 42


@pytest.mark.parametrize(
    ("nominal_mm", "zone"),
    [
        (0.0, "H7"),
        (-10.0, "H7"),
        (3150.1, "H7"),
        (30.0, "Js7"),
        (30.0, "H19"),
        (30.0, "Q7"),
        (15.0, "cd7"),  # cd only <= 10 mm
        (600.0, "H01"),  # IT01 undefined > 500 mm
        (600.0, "a11"),  # a undefined > 500 mm
        (10.0, "t6"),  # t undefined <= 24 mm
        (10.0, "j8"),  # j8 only <= 3 mm
    ],
)
def test_iso286_invalid_inputs(nominal_mm: float, zone: str) -> None:
    with pytest.raises(ValueError):
        lookup_tolerance_zone(nominal_mm, zone)


def test_iso286_swapped_fit_rejected() -> None:
    with pytest.raises(ValueError, match="HOLE"):
        lookup_fit(30.0, "g6/H7")


def test_iso286_it_table_spot_checks() -> None:
    assert lookup_it_tolerance(3.0, "IT01") == 0.3
    assert lookup_it_tolerance(500.0, "IT18") == 9700
    assert lookup_it_tolerance(3150.0, "IT18") == 33000


# ===========================================================================
# 2. TCVN 2263-1 & 2263-2 (ISO 2768-1 & ISO 2768-2) Golden Benchmarks
# ===========================================================================
@pytest.mark.parametrize(
    ("nominal_mm", "cls", "category", "expected"),
    [
        (0.5, "f", "linear", 0.05),
        (3.0, "c", "linear", 0.2),
        (3.1, "c", "linear", 0.3),
        (6.0, "v", "linear", 0.5),
        (30.0, "m", "linear", 0.2),
        (85.0, "m", "linear", 0.3),
        (120.0, "c", "linear", 0.8),
        (400.0, "m", "linear", 0.5),
        (1000.0, "f", "linear", 0.3),
        (2000.0, "c", "linear", 3.0),
        (4000.0, "v", "linear", 8.0),
        (2.0, "m", "chamfer_radius", 0.2),
        (5.0, "c", "chamfer_radius", 1.0),
        (15.0, "f", "chamfer_radius", 1.0),
        (25.0, "v", "chamfer_radius", 2.0),
    ],
)
def test_iso2768_part1_linear_and_chamfer(
    nominal_mm: float,
    cls: str,
    category: str,
    expected: float,
) -> None:
    res = lookup_general_tolerance(nominal_mm, cls, category)
    assert res["part"] == 1
    assert res["tolerance_mm"] == expected
    assert res["warnings"] == []


@pytest.mark.parametrize(
    ("nominal_mm", "cls", "expected_label", "expected_arcmin"),
    [
        (8.0, "m", "±1°", 60),
        (8.0, "v", "±3°", 180),
        (30.0, "f", "±0° 30'", 30),
        (100.0, "c", "±0° 30'", 30),
        (250.0, "m", "±0° 10'", 10),
        (600.0, "v", "±0° 20'", 20),
    ],
)
def test_iso2768_part1_angular(
    nominal_mm: float,
    cls: str,
    expected_label: str,
    expected_arcmin: int,
) -> None:
    res = lookup_general_tolerance(nominal_mm, cls, "angular")
    assert res["tolerance"] == expected_label
    assert res["arcmin"] == expected_arcmin


@pytest.mark.parametrize(
    ("nominal_mm", "cls", "category", "expected_mm"),
    [
        (10.0, "H", "straightness_flatness", 0.02),
        (80.0, "K", "flatness", 0.2),
        (250.0, "L", "straightness", 0.8),
        (100.0, "H", "perpendicularity", 0.2),
        (200.0, "K", "perpendicularity", 0.6),
        (500.0, "L", "perpendicularity", 1.5),
        (100.0, "H", "symmetry", 0.5),
        (250.0, "K", "symmetry", 1.0),
        (500.0, "H", "circular_runout", 0.1),
        (500.0, "K", "circular_runout", 0.2),
        (500.0, "L", "circular_runout", 0.5),
    ],
)
def test_iso2768_part2_and_withdrawal_warning(
    nominal_mm: float,
    cls: str,
    category: str,
    expected_mm: float,
) -> None:
    res = lookup_general_tolerance(nominal_mm, cls, category)
    assert res["part"] == 2
    assert res["tolerance_mm"] == expected_mm
    assert any("ISO 22081:2021" in w for w in res["warnings"])


def test_iso2768_invalid_ranges() -> None:
    with pytest.raises(ValueError):
        lookup_general_tolerance(0.4, "m", "linear")
    with pytest.raises(ValueError):
        lookup_general_tolerance(2.0, "v", "linear")
    with pytest.raises(ValueError):
        lookup_general_tolerance(2500.0, "f", "linear")


# ===========================================================================
# 3. Standards Registry Validity & Trap Detection Benchmarks
# ===========================================================================
@pytest.mark.parametrize(
    ("query", "expected_code", "expected_status", "warning_substr"),
    [
        ("TCVN 2-74", "TCVN 2:1974", "superseded", "TCVN 7285:2003"),
        ("TCVN 7285:2003", "TCVN 7285:2003", "active", "ISO 5457:2017"),
        ("TCVN 3743", "TCVN 3743:1983", "non_mechanical_trap", "TCVN 3746:1983"),
        ("TCVN 3746:1983", "TCVN 3746:1983", "legacy_active", "ISO 2553:2019"),
        ("TCVN 7582-1", "TCVN 7582-1:2006", "active", "NOT Parts list"),
        ("TCVN 3824:2008", "TCVN 3824:2008", "active", "TCVN 7573"),
        ("TCVN 7584:2006", "TCVN 7584:2006", "active", "ISO 3040"),
        ("TCVN 7573", "TCVN 7573:2006", "non_mechanical_trap", "TCVN 3824:2008"),
        ("TCVN 2244-1", "TCVN 2244-1", "not_adopted", "do NOT exist in VSQI"),
        ("TCVN 2244-2", "TCVN 2244-1", "not_adopted", "TCVN 2245:1999"),
        ("TCVN 2511:1995", "TCVN 2511:1995", "superseded", "TCVN 2511:2007"),
        ("TCVN 5705:1993", "TCVN 5705:1993", "superseded", "TCVN 7583-1:2006"),
        ("ISO 2768-2", "TCVN 2263-2:2007", "active", "ISO 22081:2021"),
        ("TCVN 8-20:2002", "TCVN 8-20:2002", "active", "ISO 128-2:2022"),
        ("TCVN 8-44:2003", "TCVN 8-44:2003", "active", "ISO 128-3:2022"),
        ("TCVN 5707:2007", "TCVN 5707:2007", "active", "ISO 21920-1:2021"),
        ("TCVN 5906:2007", "TCVN 5906:2007", "active", "ISO 1101:2017"),
        ("ASME Y14.5-2018", "ASME Y14.5-2018 (R2024)", "not_adopted", "REMOVED concentricity and symmetry"),
        ("BS 8888:2025", "BS 8888:2025", "not_adopted", "ISO TPD"),
    ],
)
def test_standards_registry_and_traps(
    query: str,
    expected_code: str,
    expected_status: str,
    warning_substr: str,
) -> None:
    res = resolve_standard(query)
    assert res["found"] is True
    std = res["standard"]
    assert std["code"] == expected_code
    assert std["status_vn"] == expected_status
    assert any(warning_substr in w for w in std["warnings"])


# ===========================================================================
# 4. GD&T Verifier (ISO GPS vs ASME Y14.5-2018) Benchmarks
# ===========================================================================
def test_gdt_asme_rejects_concentricity_and_symmetry() -> None:
    r_conc = verify_gdt_frame("concentricity", 0.05, system="ASME", datums=["A"], diameter_zone=True)
    assert r_conc["valid"] is False
    assert any("REMOVED in ASME Y14.5-2018" in e for e in r_conc["errors"])

    r_sym = verify_gdt_frame("symmetry", 0.05, system="ASME", datums=["A"])
    assert r_sym["valid"] is False
    assert any("REMOVED in ASME Y14.5-2018" in e for e in r_sym["errors"])


def test_gdt_iso_accepts_concentricity_and_symmetry() -> None:
    r_conc = verify_gdt_frame("concentricity", 0.05, system="ISO", datums=["A"], diameter_zone=True)
    assert r_conc["valid"] is True
    assert "Independency Principle" in r_conc["default_principle"]

    r_sym = verify_gdt_frame("symmetry", 0.05, system="TCVN/ISO", datums=["A"])
    assert r_sym["valid"] is True


def test_gdt_datum_policy_enforcement() -> None:
    # Form MUST NOT have datums
    assert verify_gdt_frame("flatness", 0.02, system="ISO", datums=["A"])["valid"] is False
    assert verify_gdt_frame("flatness", 0.02, system="ISO")["valid"] is True
    # Orientation / Location / Runout MUST have datums
    assert verify_gdt_frame("perpendicularity", 0.05, system="ISO")["valid"] is False
    assert verify_gdt_frame("position", 0.1, system="ASME", diameter_zone=True)["valid"] is False
    assert verify_gdt_frame("circular_runout", 0.03, system="ISO")["valid"] is False
    assert verify_gdt_frame("total_runout", 0.05, system="ASME", datums=["A"])["valid"] is True
    # Profile datums are optional
    assert verify_gdt_frame("profile_of_a_surface", 0.2, system="ISO")["valid"] is True
    assert verify_gdt_frame("profile_of_a_surface", 0.2, system="ASME", datums=["A", "B", "C"])["valid"] is True


def test_gdt_diameter_zone_and_modifier_rules() -> None:
    # Diameter zone invalid on flatness, runout, surface straightness
    assert verify_gdt_frame("flatness", 0.05, diameter_zone=True)["valid"] is False
    assert verify_gdt_frame("circular_runout", 0.05, datums=["A"], diameter_zone=True)["valid"] is False
    assert verify_gdt_frame("straightness", 0.05, diameter_zone=True, applied_to="surface")["valid"] is False
    assert verify_gdt_frame("straightness", 0.05, diameter_zone=True, applied_to="feature_of_size")["valid"] is True
    # RPR (R) valid in ISO with M, invalid alone or in ASME
    assert verify_gdt_frame("position", 0.1, system="ISO", datums=["A", "B"], diameter_zone=True, material_modifier="M+R")["valid"] is True
    assert verify_gdt_frame("position", 0.1, system="ISO", datums=["A", "B"], diameter_zone=True, material_modifier="R")["valid"] is False
    assert verify_gdt_frame("position", 0.1, system="ASME", datums=["A", "B"], diameter_zone=True, material_modifier="M+R")["valid"] is False
    # System principle override mismatch (E in ASME, I in ISO)
    assert verify_gdt_frame("position", 0.1, system="ASME", datums=["A"], diameter_zone=True, extra_modifiers=["E"])["valid"] is False
    assert verify_gdt_frame("position", 0.1, system="ISO", datums=["A"], diameter_zone=True, extra_modifiers=["I"])["valid"] is False
    # Zero tolerance requires M or L
    assert verify_gdt_frame("position", 0.0, system="ISO", datums=["A"], diameter_zone=True)["valid"] is False
    assert verify_gdt_frame("position", 0.0, system="ISO", datums=["A"], diameter_zone=True, material_modifier="M")["valid"] is True


# ===========================================================================
# 5. Bonus Tolerance (MMR/LMR & MMC/LMC), Taper, Surface Texture Benchmarks
# ===========================================================================
def test_bonus_tolerance_hole_and_shaft() -> None:
    # Hole Ø20.000..20.021 at actual 20.015, geo=0.05 at MMR (M)
    h_mmr = calc_bonus_tolerance("hole", 20.0, 20.021, 20.015, 0.05, modifier="M", system="ISO")
    assert h_mmr["in_size_spec"] is True
    assert h_mmr["mms_mm"] == 20.0
    assert h_mmr["bonus_tolerance_mm"] == 0.015
    assert h_mmr["total_allowable_geometric_tolerance_mm"] == 0.065
    assert h_mmr["virtual_condition_mm"] == 19.95

    # Shaft Ø19.980..19.993 at actual 19.985, geo=0.04 at MMC (M)
    s_mmc = calc_bonus_tolerance("shaft", 19.980, 19.993, 19.985, 0.04, modifier="MMC", system="ASME")
    assert s_mmc["mms_mm"] == 19.993
    assert s_mmc["bonus_tolerance_mm"] == 0.008
    assert s_mmc["total_allowable_geometric_tolerance_mm"] == 0.048
    assert s_mmc["virtual_condition_mm"] == 20.033

    # Hole at LMR (L)
    h_lmr = calc_bonus_tolerance("hole", 20.0, 20.021, 20.015, 0.05, modifier="LMR", system="ISO")
    assert h_lmr["bonus_tolerance_mm"] == 0.006
    assert h_lmr["virtual_condition_mm"] == 20.071

    # Out-of-spec size flags warning and None total tolerance
    oos = calc_bonus_tolerance("hole", 20.0, 20.021, 20.030, 0.05, modifier="M", system="ISO")
    assert oos["in_size_spec"] is False
    assert oos["total_allowable_geometric_tolerance_mm"] is None
    assert any("SIZE OUT OF SPEC" in w for w in oos["warnings"])


def test_taper_calculator_golden() -> None:
    t1 = calc_taper(large_diameter_mm=40.0, small_diameter_mm=30.0, length_mm=100.0)
    assert t1["taper_ratio"] == pytest.approx(0.1)
    assert t1["taper_ratio_1_to_k"] == "1:10"
    assert t1["slope"] == pytest.approx(0.05)
    assert t1["slope_1_to_k"] == "1:20"
    assert t1["included_angle_deg"] == pytest.approx(2.0 * math.degrees(math.atan(0.05)), abs=1e-5)

    # Solve small diameter from ratio 1:20
    t2 = calc_taper(large_diameter_mm=50.0, length_mm=100.0, taper_ratio="1:20")
    assert t2["small_diameter_mm"] == pytest.approx(45.0)
    assert t2["taper_ratio_1_to_k"] == "1:20"

    # Solve from included angle 60 deg -> C = 2*tan(30) = 2/sqrt(3)
    t3 = calc_taper(included_angle_deg=60.0)
    assert t3["taper_ratio"] == pytest.approx(2.0 / math.sqrt(3.0), abs=1e-6)


def test_surface_texture_golden() -> None:
    s_ra = lookup_surface_texture(ra_um=1.6)
    assert s_ra["nearest_preferred_ra_um"] == 1.6
    assert s_ra["nearest_n_grade"] == "N7"
    assert s_ra["cutoff_and_evaluation_mm"] == {"lr_mm": 0.8, "ln_mm": 4.0}
    assert "turning" in s_ra["capable_processes"]
    assert any("ISO 21920" in w for w in s_ra["warnings"])

    s_leg = lookup_surface_texture(legacy_tcvn_class=7)
    assert s_leg["legacy_tcvn_2511_1995"]["ra_max_um"] == 1.25
    assert any("SUPERSEDED" in w for w in s_leg["warnings"])

    s_app = lookup_surface_texture(application="rolling_bearing_seat", process="grinding")
    assert s_app["application_recommendation"]["recommended_ra_um"] == [0.4, 0.8]
    assert s_app["process"]["ra_typical_min_um"] == 0.2


# ===========================================================================
# 6. Hybrid FTS5 BM25 Clause Search Benchmarks
# ===========================================================================
def test_fts5_search_exact_code_boost_and_system_filter() -> None:
    # Exact code boost brings ISO 2768-2 withdrawal clause to #1
    res_2768 = search_standards_clauses("ISO 2768-2 withdrawal ISO 22081", system="TCVN/ISO", limit=3)
    assert res_2768["total_hits"] >= 1
    assert res_2768["results"][0]["clause_id"] == "TCVN-2263-2-2007-ISO-22081"
    assert res_2768["results"][0]["code_boost"] > 0

    # System filter isolates ASME clauses only
    res_asme = search_standards_clauses("concentricity symmetry removed", system="ASME", limit=5)
    assert res_asme["total_hits"] >= 1
    assert all(r["system"] == "ASME" for r in res_asme["results"])
    assert res_asme["results"][0]["clause_id"] == "ASME-Y14-5-2018-REMOVED"

    # Vietnamese diacritic-insensitive search matches TCVN surface texture / welding trap
    res_vi = search_standards_clauses("ky hieu moi han TCVN 3746", system="ISO", limit=3)
    assert res_vi["total_hits"] >= 1
    assert res_vi["results"][0]["clause_id"] == "TCVN-3746-1983-ISO-2553"


# ===========================================================================
# 7. QA Gate Regression Tests (FTS5 weights, VN folding, ISO 2768-2 runout)
# ===========================================================================
def test_qa_regression_fts5_column_weights_and_schema() -> None:
    """Verify clauses_fts has 5 columns and bm25() applies weight 3.0 to title vs 1.0 to content."""
    from mech_standards.db import get_connection

    conn = get_connection(":memory:")
    try:
        cols = [row["name"] for row in conn.execute("PRAGMA table_info(clauses_fts)").fetchall()]
        assert cols == ["clause_id", "standard_code", "iso_code", "title", "content"]
        # Sanity-check explicit 5-weight bm25() call succeeds on the 5-column virtual table
        score_row = conn.execute(
            "SELECT bm25(clauses_fts, 0.0, 2.0, 2.0, 3.0, 1.0) AS s FROM clauses_fts WHERE clauses_fts MATCH '\"taper\"' LIMIT 1"
        ).fetchone()
        assert score_row is not None
        assert float(score_row["s"]) < 0.0
    finally:
        conn.close()


def test_qa_regression_vietnamese_folding_and_general_tolerance_ranking() -> None:
    """Verify đ/Đ -> d/D folding and #1 ranking for 'dung sai chung không ghi' (accented & unaccented)."""
    from mech_standards.db import fold_vietnamese

    assert fold_vietnamese("Độ côn không ghi") == "Do con khong ghi"
    assert fold_vietnamese("độ đồng tâm") == "do dong tam"

    res_acc = search_standards_clauses("dung sai chung không ghi", limit=3)
    res_plain = search_standards_clauses("dung sai chung khong ghi", limit=3)
    assert res_acc["results"][0]["clause_id"] in {"TCVN-2263-1-2007-4", "TCVN-2263-2-2007-ISO-22081"}
    assert res_plain["results"][0]["clause_id"] == res_acc["results"][0]["clause_id"]
    assert res_plain["results"][0]["score"] == res_acc["results"][0]["score"]
    top2_ids = {r["clause_id"] for r in res_acc["results"][:2]}
    assert top2_ids == {"TCVN-2263-1-2007-4", "TCVN-2263-2-2007-ISO-22081"}

    # Verify đ/Đ folding produces identical #1 rank & score for "độ côn" vs "do con"
    cone_acc = search_standards_clauses("độ côn", limit=2)
    cone_plain = search_standards_clauses("do con", limit=2)
    assert cone_acc["results"][0]["clause_id"] == "ISO-3040-2016-5"
    assert cone_plain["results"][0]["clause_id"] == "ISO-3040-2016-5"
    assert cone_acc["results"][0]["score"] == cone_plain["results"][0]["score"]


@pytest.mark.parametrize(
    ("nominal_mm", "cls", "expected_mm"),
    [
        (3500.0, "H", 0.1),
        (5000.0, "K", 0.2),
        (12000.0, "L", 0.5),
    ],
)
def test_qa_regression_iso2768_2_circular_runout_size_independent(
    nominal_mm: float,
    cls: str,
    expected_mm: float,
) -> None:
    """ISO 2768-2 Table 4 circular run-out is independent of nominal size (> 0 mm, no 3000 mm cap)."""
    res = lookup_general_tolerance(nominal_mm, cls, "circular_runout")
    assert res["tolerance_mm"] == expected_mm
    assert res["range_mm"] == "(0.0, ∞)"
    assert any("ISO 22081:2021" in w for w in res["warnings"])


def test_qa_regression_iso2768_2_circular_runout_rejects_non_positive() -> None:
    with pytest.raises(ValueError, match="> 0"):
        lookup_general_tolerance(0.0, "K", "circular_runout")
    with pytest.raises(ValueError, match="> 0"):
        lookup_general_tolerance(-10.0, "H", "circular_runout")
