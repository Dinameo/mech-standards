"""Stage 4 (P3 — Final Stage) golden benchmark & integration tests.

Verifies Neil Sclater Mechanisms and Mechanical Devices Sourcebook (5th Ed.) curation:
1. Structured mechanism catalog integrity (>= 32 mechanisms across 7 families, EN/VI) & strict filter validation
2. Four-bar linkage Grashof classification (all 6 regimes), extreme transmission angles & loop-closure residuals
3. External Geneva wheel kinematics (exact peak velocity & acceleration verified vs dense numerical sweep)
4. Inline & offset slider-crank kinematics (exact velocity & acceleration verified vs central finite differences)
5. Trapezoidal / Acme / Square power screw torque, self-locking & efficiency (verified vs Shigley Ex. 8-1)
6. Expanded bilingual FTS5 corpus (86 clauses)
7. CLI smoke tests & live 30-tool MCP stdio end-to-end verification
"""

from __future__ import annotations

import asyncio
import json
import math
import subprocess
import sys
from importlib import resources
from pathlib import Path
from typing import Any

import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from mech_standards import (
    calc_four_bar_linkage,
    calc_mechanism_kinematics,
    lookup_mechanism,
    search_standards_clauses,
)

REPO_ROOT = Path(__file__).resolve().parents[1]


def _run_cli(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "mech_standards.cli", "--format", "compact", *args],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )


# ===========================================================================
# 1. Mechanism Catalog Integrity, Lookup & Strict Filter Validation
# ===========================================================================
def test_mechanism_catalog_schema_and_completeness() -> None:
    raw = (
        resources.files("mech_standards.data")
        .joinpath("mechanisms_catalog.json")
        .read_text(encoding="utf-8")
    )
    data = json.loads(raw)
    mechs = data["mechanisms"]
    assert len(mechs) >= 32
    assert len(mechs) == 39

    ids = [m["id"] for m in mechs]
    assert len(ids) == len(set(ids)), "Duplicate mechanism IDs detected."

    expected_categories = {
        "linkages",
        "intermittent_motion",
        "cams_and_followers",
        "gears_and_drives",
        "couplings_clutches_brakes",
        "screws_and_linear",
        "springs_and_flexures",
    }
    actual_categories = {m["category"] for m in mechs}
    assert actual_categories == expected_categories

    required_fields = {
        "id",
        "name_en",
        "name_vi",
        "category",
        "input_motion",
        "output_motion",
        "motion_conversion",
        "summary_en",
        "summary_vi",
        "governing_relations",
        "pros",
        "cons",
        "design_cautions",
        "typical_applications",
        "source_ref",
    }
    for m in mechs:
        assert required_fields <= set(m.keys())
        assert m["name_en"].strip()
        assert m["name_vi"].strip()
        assert m["summary_en"].strip()
        assert m["summary_vi"].strip()
        assert len(m["motion_conversion"]) >= 1
        assert len(m["governing_relations"]) >= 1
        assert len(m["pros"]) >= 1
        assert len(m["cons"]) >= 1
        assert len(m["design_cautions"]) >= 1
        assert len(m["typical_applications"]) >= 1
        assert "Neil Sclater" in m["source_ref"]


@pytest.mark.parametrize(
    ("mech_id", "exp_category", "exp_tag"),
    [
        ("crank_rocker", "linkages", "rotary_to_oscillating"),
        ("double_crank_drag_link", "linkages", "rotary_to_rotary"),
        ("scotch_yoke", "linkages", "rotary_to_linear"),
        ("peaucellier_lipkin_straight_line", "linkages", "rotary_to_straight_line"),
        ("toggle_clamp_linkage", "linkages", "force_amplification"),
        ("external_geneva_wheel", "intermittent_motion", "rotary_to_intermittent_rotary"),
        ("ratchet_and_pawl", "intermittent_motion", "one_way_locking"),
        ("disk_cam_roller_follower", "cams_and_followers", "rotary_to_linear"),
        ("planetary_epicyclic_gear_train", "gears_and_drives", "speed_reduction"),
        ("harmonic_strain_wave_drive", "gears_and_drives", "precision_positioning"),
        ("oldham_coupling", "couplings_clutches_brakes", "shaft_coupling"),
        ("double_cardan_cv_joint", "couplings_clutches_brakes", "shaft_coupling"),
        ("trapezoidal_acme_power_screw", "screws_and_linear", "one_way_locking"),
        ("recirculating_ball_screw", "screws_and_linear", "rotary_to_linear"),
        ("parallel_guiding_flexure", "springs_and_flexures", "precision_positioning"),
        ("belleville_disc_spring_stack", "springs_and_flexures", "energy_storage_and_guiding"),
    ],
)
def test_lookup_mechanism_exact_id(mech_id: str, exp_category: str, exp_tag: str) -> None:
    res = lookup_mechanism(mechanism_id=mech_id)
    assert res["mode"] == "exact_id"
    assert res["total_matched"] == 1
    assert res["catalog_total"] == 39
    assert res["mechanism"]["id"] == mech_id
    assert res["mechanism"]["category"] == exp_category
    assert exp_tag in res["mechanism"]["motion_conversion"]
    assert "Neil Sclater" in res["source"]


@pytest.mark.parametrize(
    ("category", "min_expected"),
    [
        ("linkages", 12),
        ("intermittent_motion", 5),
        ("cams_and_followers", 4),
        ("gears_and_drives", 6),
        ("couplings_clutches_brakes", 5),
        ("screws_and_linear", 4),
        ("springs_and_flexures", 3),
    ],
)
def test_lookup_mechanism_by_category(category: str, min_expected: int) -> None:
    res = lookup_mechanism(category=category, limit=50)
    assert res["mode"] == "filter"
    assert res["total_matched"] >= min_expected
    assert all(m["category"] == category for m in res["mechanisms"])


def test_lookup_mechanism_motion_filters_and_browse() -> None:
    res_all = lookup_mechanism(limit=50)
    assert res_all["mode"] == "browse"
    assert res_all["total_matched"] == 39
    assert len(res_all["mechanisms"]) == 39

    res_intermittent = lookup_mechanism(
        input_motion="continuous_rotary",
        output_motion="intermittent_rotary",
        motion_conversion="rotary_to_intermittent_rotary",
        limit=10,
    )
    ids = {m["id"] for m in res_intermittent["mechanisms"]}
    assert {"external_geneva_wheel", "internal_geneva_wheel", "star_wheel_intermittent_gear"} <= ids

    res_lock = lookup_mechanism(motion_conversion="one_way_locking", limit=20)
    lock_ids = {m["id"] for m in res_lock["mechanisms"]}
    assert {"ratchet_and_pawl", "overrunning_sprag_clutch", "trapezoidal_acme_power_screw"} <= lock_ids


@pytest.mark.parametrize(
    ("query", "expected_top_ids"),
    [
        ("external geneva wheel", {"external_geneva_wheel"}),
        ("cơ cấu Man ngoài", {"external_geneva_wheel"}),
        ("co cau man ngoai", {"external_geneva_wheel"}),
        ("khớp các-đăng kép đồng tốc", {"double_cardan_cv_joint"}),
        ("khop cac dang kep dong toc", {"double_cardan_cv_joint"}),
        ("vít me bi tuần hoàn", {"recirculating_ball_screw"}),
        ("vit me thang tu ham", {"trapezoidal_acme_power_screw"}),
        ("Peaucellier straight line", {"peaucellier_lipkin_straight_line"}),
        ("Belleville disc spring", {"belleville_disc_spring_stack"}),
        ("bánh răng hành tinh", {"planetary_epicyclic_gear_train"}),
        ("khớp nối Oldham", {"oldham_coupling"}),
    ],
)
def test_lookup_mechanism_bilingual_diacritic_insensitive_search(
    query: str,
    expected_top_ids: set[str],
) -> None:
    res = lookup_mechanism(query=query, limit=3)
    assert res["mode"] == "search"
    assert res["total_matched"] >= 1
    top_ids = {m["id"] for m in res["mechanisms"][:2]}
    assert expected_top_ids & top_ids, f"Query '{query}' returned {top_ids}"


def test_lookup_mechanism_strict_validation_errors() -> None:
    with pytest.raises(ValueError, match="Unknown mechanism_id"):
        lookup_mechanism(mechanism_id="nonexistent_flux_capacitor")

    with pytest.raises(ValueError, match="Unknown category"):
        lookup_mechanism(category="magic_mechanisms")

    with pytest.raises(ValueError, match="Unknown input_motion"):
        lookup_mechanism(input_motion="teleportation")

    with pytest.raises(ValueError, match="Unknown output_motion"):
        lookup_mechanism(output_motion="antigravity")

    with pytest.raises(ValueError, match="Unknown motion_conversion"):
        lookup_mechanism(motion_conversion="rotary_to_warp")

    with pytest.raises(ValueError, match="searchable word"):
        lookup_mechanism(query="   ")

    with pytest.raises(ValueError, match="limit must be"):
        lookup_mechanism(limit=0)

    with pytest.raises(ValueError, match="belongs to category"):
        lookup_mechanism(mechanism_id="crank_rocker", category="intermittent_motion")


# ===========================================================================
# 2. Four-Bar Linkage Grashof Classification & Exact Loop-Closure Kinematics
# ===========================================================================
@pytest.mark.parametrize(
    ("l1", "l2", "l3", "l4", "exp_regime", "exp_class", "exp_can_rotate"),
    [
        # Grashof crank-rocker: s=30 (L2), l=100 (L1), p=70, q=80 -> 130 < 150
        (100.0, 30.0, 80.0, 70.0, "grashof", "crank_rocker", True),
        # Grashof double-crank / drag-link: s=40 (L1), l=110 (L4), p=90, q=100 -> 150 < 190
        (40.0, 90.0, 100.0, 110.0, "grashof", "double_crank_drag_link", True),
        # Grashof double-rocker: s=30 (L3), l=100 (L1), p=70, q=80 -> 130 < 150
        (100.0, 70.0, 30.0, 80.0, "grashof", "double_rocker_grashof", False),
        # Grashof rocker-crank: s=30 (L4), l=100 (L1), p=70, q=80 -> 130 < 150
        (100.0, 70.0, 80.0, 30.0, "grashof", "rocker_crank", False),
        # Change-point: 40 + 100 == 60 + 80
        (100.0, 40.0, 80.0, 60.0, "change_point", "change_point", True),
        # Non-Grashof triple-rocker: 50 + 120 = 170 > 70 + 80 = 150 (closure: 120 < 200 ok)
        (120.0, 50.0, 70.0, 80.0, "non_grashof", "non_grashof_triple_rocker", False),
    ],
)
def test_four_bar_grashof_classification_all_regimes(
    l1: float,
    l2: float,
    l3: float,
    l4: float,
    exp_regime: str,
    exp_class: str,
    exp_can_rotate: bool,
) -> None:
    res = calc_four_bar_linkage(l1, l2, l3, l4)
    g = res["grashof"]
    assert g["regime"] == exp_regime
    assert g["mechanism_class"] == exp_class
    assert g["input_can_rotate_360"] is exp_can_rotate
    if exp_regime == "change_point":
        assert any("Change-point" in w for w in res["warnings"])


def test_four_bar_transmission_angles_good_and_poor() -> None:
    # Good crank-rocker: L1=100, L2=30, L3=80, L4=70
    # At theta2=0: d=70 -> cos(mu) = (6400+4900-4900)/(2*80*70) = 6400/11200 = 4/7 -> 55.1501 deg
    # At theta2=180: d=130 -> cos(mu) = (6400+4900-16900)/11200 = -5600/11200 = -0.5 -> 120.0 deg
    good = calc_four_bar_linkage(100.0, 30.0, 80.0, 70.0)
    ta = good["extreme_transmission_angles"]
    assert ta is not None
    assert ta["mu_min_deg"] == pytest.approx(math.degrees(math.acos(4.0 / 7.0)), abs=1e-4)
    assert ta["mu_max_deg"] == pytest.approx(120.0, abs=1e-4)
    assert ta["passes_40_to_140_deg_rule"] is True
    assert good["warnings"] == []

    # Poor crank-rocker: L1=100, L2=45, L3=75, L4=75
    # At theta2=0: d=55 -> cos(mu) = (5625+5625-3025)/11250 = 0.7311 -> 43.02 deg
    # At theta2=180: d=145 -> cos(mu) = (11250-21025)/11250 = -0.8689 -> 150.33 deg (> 140!)
    poor = calc_four_bar_linkage(100.0, 45.0, 75.0, 75.0)
    ta_poor = poor["extreme_transmission_angles"]
    assert ta_poor["mu_max_deg"] > 140.0
    assert ta_poor["passes_40_to_140_deg_rule"] is False
    assert any("Poor force transmission" in w for w in poor["warnings"])


@pytest.mark.parametrize("angle_deg", [0.0, 35.0, 90.0, 145.0, 180.0, 250.0, 315.0])
@pytest.mark.parametrize("mode", ["open", "crossed"])
def test_four_bar_loop_closure_residual_and_geometry(angle_deg: float, mode: str) -> None:
    l1, l2, l3, l4 = 100.0, 30.0, 80.0, 70.0
    res = calc_four_bar_linkage(l1, l2, l3, l4, crank_angle_deg=angle_deg, assembly_mode=mode)
    pos = res["position_analysis"]
    assert pos is not None
    assert pos["assembly_mode"] == mode
    assert pos["loop_closure_residual_mm"] < 1e-9

    # Independent link-length verification from joint coordinates A and B
    ax, ay = pos["joint_a_mm"]["x"], pos["joint_a_mm"]["y"]
    bx, by = pos["joint_b_mm"]["x"], pos["joint_b_mm"]["y"]
    assert math.hypot(ax, ay) == pytest.approx(l2, abs=1e-5)
    assert math.hypot(bx - ax, by - ay) == pytest.approx(l3, abs=1e-5)
    assert math.hypot(bx - l1, by) == pytest.approx(l4, abs=1e-5)

    # Instantaneous transmission angle lies within exact extreme bounds
    ta = res["extreme_transmission_angles"]
    assert ta["mu_min_deg"] - 1e-5 <= pos["transmission_angle_mu_deg"] <= ta["mu_max_deg"] + 1e-5


def test_four_bar_open_vs_crossed_mirror_symmetry() -> None:
    r_open = calc_four_bar_linkage(100.0, 30.0, 80.0, 70.0, crank_angle_deg=60.0, assembly_mode="open")
    r_cross = calc_four_bar_linkage(100.0, 30.0, 80.0, 70.0, crank_angle_deg=60.0, assembly_mode="crossed")
    po = r_open["position_analysis"]
    pc = r_cross["position_analysis"]
    assert po["diagonal_bd_mm"] == pytest.approx(pc["diagonal_bd_mm"], abs=1e-6)
    assert po["transmission_angle_mu_deg"] == pytest.approx(pc["transmission_angle_mu_deg"], abs=1e-6)
    assert po["joint_b_mm"]["y"] > 0.0
    assert pc["joint_b_mm"]["y"] < 0.0
    assert po["coupler_angle_theta3_deg"] != pytest.approx(pc["coupler_angle_theta3_deg"], abs=1.0)


def test_four_bar_validation_and_reachability_errors() -> None:
    # Non-positive link
    with pytest.raises(ValueError, match="must be > 0"):
        calc_four_bar_linkage(100.0, -10.0, 80.0, 70.0)

    # Closure violation (equal and greater)
    with pytest.raises(ValueError, match="closure inequality"):
        calc_four_bar_linkage(200.0, 50.0, 70.0, 80.0)
    with pytest.raises(ValueError, match="closure inequality"):
        calc_four_bar_linkage(250.0, 50.0, 70.0, 80.0)

    # Invalid assembly_mode
    with pytest.raises(ValueError, match="Invalid assembly_mode"):
        calc_four_bar_linkage(100.0, 30.0, 80.0, 70.0, crank_angle_deg=30.0, assembly_mode="inverted")

    # Unreachable crank angle for non-Grashof triple rocker (L1=120, L2=50, L3=70, L4=80):
    # At theta2=180 deg, BD = 170 > L3 + L4 = 150!
    with pytest.raises(ValueError, match="outside reachable triangle bounds"):
        calc_four_bar_linkage(120.0, 50.0, 70.0, 80.0, crank_angle_deg=180.0)

    # Singular fold at theta2=0 when L1==L2 (BD = 0)
    with pytest.raises(ValueError, match="Singular fold"):
        calc_four_bar_linkage(60.0, 60.0, 80.0, 80.0, crank_angle_deg=0.0)


# ===========================================================================
# 3. External Geneva Wheel Kinematics (Exact vs Dense Numerical Sweep)
# ===========================================================================
@pytest.mark.parametrize(
    ("n_slots", "exp_m", "exp_omega_ratio", "exp_dwell_deg", "exp_motion_deg"),
    [
        # Neil Sclater 5th Ed. Ch. 7 Table II (p. 200) exact analytical values
        (3, 1.0 / math.sin(math.pi / 3), math.sin(math.pi / 3) / (1 - math.sin(math.pi / 3)), 300.0, 60.0),
        (4, math.sqrt(2.0), 1.0 + math.sqrt(2.0), 270.0, 90.0),
        (5, 1.0 / math.sin(math.pi / 5), math.sin(math.pi / 5) / (1 - math.sin(math.pi / 5)), 252.0, 108.0),
        (6, 2.0, 1.0, 240.0, 120.0),
        (8, 1.0 / math.sin(math.pi / 8), math.sin(math.pi / 8) / (1 - math.sin(math.pi / 8)), 225.0, 135.0),
        (12, 1.0 / math.sin(math.pi / 12), math.sin(math.pi / 12) / (1 - math.sin(math.pi / 12)), 210.0, 150.0),
        (18, 1.0 / math.sin(math.pi / 18), math.sin(math.pi / 18) / (1 - math.sin(math.pi / 18)), 200.0, 160.0),
    ],
)
def test_geneva_external_exact_and_dense_sweep_verification(
    n_slots: int,
    exp_m: float,
    exp_omega_ratio: float,
    exp_dwell_deg: float,
    exp_motion_deg: float,
) -> None:
    r_mm = 50.0
    rpm = 120.0
    res = calc_mechanism_kinematics(
        "geneva_external",
        n_slots=n_slots,
        crank_radius_mm=r_mm,
        crank_rpm=rpm,
    )
    g = res["geometry"]
    t = res["timing"]
    k = res["kinematics"]

    assert g["ratio_m"] == pytest.approx(exp_m, abs=1e-5)
    assert g["center_distance_mm"] == pytest.approx(r_mm * exp_m, abs=1e-4)
    assert g["wheel_radius_mm"] == pytest.approx(math.sqrt(g["center_distance_mm"] ** 2 - r_mm ** 2), abs=1e-4)
    assert t["crank_dwell_angle_deg"] == pytest.approx(exp_dwell_deg, abs=1e-5)
    assert t["crank_indexing_angle_deg"] == pytest.approx(exp_motion_deg, abs=1e-5)
    assert t["indexing_ratio"] + t["dwell_ratio"] == pytest.approx(1.0, abs=1e-6)
    assert k["max_wheel_omega_ratio"] == pytest.approx(exp_omega_ratio, abs=1e-5)

    omega1 = 2.0 * math.pi * rpm / 60.0
    assert k["crank_omega_rad_s"] == pytest.approx(omega1, abs=1e-5)
    assert k["entry_exit_alpha_rad_s2"] == pytest.approx((omega1 ** 2) * math.tan(math.pi / n_slots), abs=1e-4)

    # Dense 10,000-point sweep across [0, alpha0] to independently verify exact analytical peak acceleration!
    alpha0 = math.pi / 2.0 - math.pi / n_slots
    m = exp_m
    steps = 10000
    best_alpha_ratio = -1.0
    best_theta_deg = 0.0
    for i in range(steps + 1):
        th = alpha0 * i / steps
        val = (m * (m * m - 1.0) * math.sin(th)) / ((1.0 + m * m - 2.0 * m * math.cos(th)) ** 2)
        if val > best_alpha_ratio:
            best_alpha_ratio = val
            best_theta_deg = math.degrees(th)

    assert k["max_wheel_alpha_ratio"] == pytest.approx(best_alpha_ratio, rel=1e-5)
    assert k["peak_alpha_crank_angle_deg"] == pytest.approx(best_theta_deg, abs=0.05)
    assert k["max_wheel_alpha_rad_s2"] == pytest.approx((omega1 ** 2) * best_alpha_ratio, rel=1e-5)

    if n_slots == 3:
        assert any("HIGH SHOCK" in w for w in res["warnings"])
    else:
        assert not any("HIGH SHOCK" in w for w in res["warnings"])


def test_geneva_external_warnings_and_validation_errors() -> None:
    large = calc_mechanism_kinematics("geneva_external", n_slots=20, crank_radius_mm=40.0, crank_rpm=60.0)
    assert any("Large slot count" in w for w in large["warnings"])

    with pytest.raises(ValueError, match="n_slots must be >= 3"):
        calc_mechanism_kinematics("geneva_external", n_slots=2, crank_radius_mm=40.0, crank_rpm=60.0)
    with pytest.raises(ValueError, match="requires n_slots"):
        calc_mechanism_kinematics("geneva_external", n_slots=4, crank_radius_mm=40.0)
    with pytest.raises(ValueError, match="crank_rpm must be > 0"):
        calc_mechanism_kinematics("geneva_external", n_slots=4, crank_radius_mm=40.0, crank_rpm=-10.0)


# ===========================================================================
# 4. Inline & Offset Slider-Crank Kinematics (Verified vs Finite Differences)
# ===========================================================================
def test_slider_crank_inline_exact_tdc_bdc_and_stroke() -> None:
    r, l_rod, rpm = 50.0, 200.0, 1500.0
    omega = 2.0 * math.pi * rpm / 60.0
    lam = r / l_rod

    tdc = calc_mechanism_kinematics(
        "slider_crank", crank_radius_mm=r, rod_length_mm=l_rod, crank_angle_deg=0.0, crank_rpm=rpm
    )
    assert tdc["geometry"]["is_offset"] is False
    assert tdc["geometry"]["stroke_mm"] == pytest.approx(2.0 * r, abs=1e-6)
    assert tdc["geometry"]["time_ratio_q"] == pytest.approx(1.0, abs=1e-6)
    assert tdc["position"]["slider_displacement_x_mm"] == pytest.approx(r + l_rod, abs=1e-6)
    assert tdc["kinematics"]["slider_velocity_m_s"] == pytest.approx(0.0, abs=1e-6)
    assert tdc["kinematics"]["slider_acceleration_m_s2"] == pytest.approx(
        -(r / 1000.0) * (omega ** 2) * (1.0 + lam), rel=1e-5
    )

    bdc = calc_mechanism_kinematics(
        "slider_crank", crank_radius_mm=r, rod_length_mm=l_rod, crank_angle_deg=180.0, crank_rpm=rpm
    )
    assert bdc["position"]["slider_displacement_x_mm"] == pytest.approx(l_rod - r, abs=1e-6)
    assert bdc["kinematics"]["slider_velocity_m_s"] == pytest.approx(0.0, abs=1e-6)
    assert bdc["kinematics"]["slider_acceleration_m_s2"] == pytest.approx(
        +(r / 1000.0) * (omega ** 2) * (1.0 - lam), rel=1e-5
    )


@pytest.mark.parametrize(
    ("r", "l_rod", "offset", "angle_deg", "rpm"),
    [
        (50.0, 200.0, 0.0, 37.0, 1200.0),
        (50.0, 200.0, 0.0, 125.0, 1200.0),
        (40.0, 160.0, 25.0, 45.0, 900.0),
        (40.0, 160.0, 25.0, 210.0, 900.0),
        (40.0, 160.0, -25.0, 130.0, 900.0),
        (30.0, 90.0, 15.0, 75.0, 600.0),
    ],
)
def test_slider_crank_velocity_acceleration_vs_finite_differences(
    r: float,
    l_rod: float,
    offset: float,
    angle_deg: float,
    rpm: float,
) -> None:
    res = calc_mechanism_kinematics(
        "slider_crank",
        crank_radius_mm=r,
        rod_length_mm=l_rod,
        crank_angle_deg=angle_deg,
        offset_mm=offset,
        crank_rpm=rpm,
    )
    omega = 2.0 * math.pi * rpm / 60.0
    dt = 1e-4  # seconds (avoids 1e-9 m rounding amplification in 2nd-order FD)
    dtheta_deg = math.degrees(omega * dt)

    res_m = calc_mechanism_kinematics(
        "slider_crank",
        crank_radius_mm=r,
        rod_length_mm=l_rod,
        crank_angle_deg=angle_deg - dtheta_deg,
        offset_mm=offset,
        crank_rpm=rpm,
    )
    res_p = calc_mechanism_kinematics(
        "slider_crank",
        crank_radius_mm=r,
        rod_length_mm=l_rod,
        crank_angle_deg=angle_deg + dtheta_deg,
        offset_mm=offset,
        crank_rpm=rpm,
    )

    x_m = res_m["position"]["slider_displacement_x_mm"] / 1000.0
    x_p = res_p["position"]["slider_displacement_x_mm"] / 1000.0
    v_m = res_m["kinematics"]["slider_velocity_m_s"]
    v_p = res_p["kinematics"]["slider_velocity_m_s"]

    v_fd = (x_p - x_m) / (2.0 * dt)
    a_fd_from_v = (v_p - v_m) / (2.0 * dt)

    # Also cross-check against full-precision float64 second difference of x(theta)
    def _x_exact_m(ang_deg: float) -> float:
        th = math.radians(ang_deg)
        sb = (r * math.sin(th) - offset) / l_rod
        return (r * math.cos(th) + l_rod * math.sqrt(1.0 - sb * sb)) / 1000.0

    a_fd_from_x = (
        _x_exact_m(angle_deg + dtheta_deg)
        - 2.0 * _x_exact_m(angle_deg)
        + _x_exact_m(angle_deg - dtheta_deg)
    ) / (dt * dt)

    assert res["kinematics"]["slider_velocity_m_s"] == pytest.approx(v_fd, rel=1e-4, abs=1e-4)
    assert res["kinematics"]["slider_acceleration_m_s2"] == pytest.approx(a_fd_from_v, rel=1e-4, abs=1e-2)
    assert res["kinematics"]["slider_acceleration_m_s2"] == pytest.approx(a_fd_from_x, rel=1e-4, abs=1e-2)


def test_slider_crank_offset_dead_centers_quick_return_and_errors() -> None:
    r, l_rod, e = 40.0, 140.0, 30.0
    res = calc_mechanism_kinematics(
        "slider_crank", crank_radius_mm=r, rod_length_mm=l_rod, offset_mm=e, crank_rpm=600.0
    )
    g = res["geometry"]
    assert g["is_offset"] is True
    assert g["stroke_mm"] > 2.0 * r
    assert g["time_ratio_q"] > 1.0

    # Verify velocity is identically zero at both exact dead-center angles!
    ext = calc_mechanism_kinematics(
        "slider_crank",
        crank_radius_mm=r,
        rod_length_mm=l_rod,
        offset_mm=e,
        crank_angle_deg=g["extended_dead_center_angle_deg"],
        crank_rpm=600.0,
    )
    ret = calc_mechanism_kinematics(
        "slider_crank",
        crank_radius_mm=r,
        rod_length_mm=l_rod,
        offset_mm=e,
        crank_angle_deg=g["retracted_dead_center_angle_deg"],
        crank_rpm=600.0,
    )
    assert ext["position"]["slider_displacement_x_mm"] == pytest.approx(g["extended_dead_center_x_mm"], abs=1e-5)
    assert ext["kinematics"]["slider_velocity_m_s"] == pytest.approx(0.0, abs=1e-5)
    assert ret["position"]["slider_displacement_x_mm"] == pytest.approx(g["retracted_dead_center_x_mm"], abs=1e-5)
    assert ret["kinematics"]["slider_velocity_m_s"] == pytest.approx(0.0, abs=1e-5)

    # High lambda warning
    high_lam = calc_mechanism_kinematics("slider_crank", crank_radius_mm=50.0, rod_length_mm=140.0)
    assert any("High connecting-rod ratio" in w for w in high_lam["warnings"])

    # Rotatability violation
    with pytest.raises(ValueError, match="rotatability violated"):
        calc_mechanism_kinematics("slider_crank", crank_radius_mm=50.0, rod_length_mm=70.0, offset_mm=20.0)
    with pytest.raises(ValueError, match="rotatability violated"):
        calc_mechanism_kinematics("slider_crank", crank_radius_mm=50.0, rod_length_mm=50.0)


# ===========================================================================
# 5. Power Screw Kinematics, Self-Locking & Efficiency (Shigley Ex. 8-1)
# ===========================================================================
def test_power_screw_shigley_example_8_1_exact_benchmark() -> None:
    """Reproduce Shigley Ch. 8 Example 8-1 (Square thread power screw, dm=29.5 mm, p=5 mm, F=6.4 kN, mu=mu_c=0.08, dc=40 mm)."""
    res = calc_mechanism_kinematics(
        "power_screw",
        pitch_diameter_mm=29.5,
        pitch_mm=5.0,
        axial_load_n=6400.0,
        friction_coeff=0.08,
        starts=1,
        thread_angle_deg=0.0,
        collar_friction_coeff=0.08,
        collar_diameter_mm=40.0,
    )
    assert res["geometry"]["thread_profile_hint"] == "square_thread"
    assert res["geometry"]["lead_mm"] == pytest.approx(5.0)
    assert res["torques_nm"]["raising_thread_nm"] == pytest.approx(12.70, abs=0.05)
    assert res["torques_nm"]["collar_nm"] == pytest.approx(10.24, abs=0.01)
    assert res["torques_nm"]["total_raising_nm"] == pytest.approx(22.94, abs=0.05)
    assert res["torques_nm"]["lowering_thread_nm"] == pytest.approx(2.45, abs=0.05)
    assert res["torques_nm"]["total_lowering_nm"] == pytest.approx(12.69, abs=0.05)
    assert res["self_locking"]["is_self_locking"] is True
    assert res["efficiency"]["overall_efficiency"] == pytest.approx(0.222, abs=0.002)
    assert res["efficiency"]["thread_efficiency"] > res["efficiency"]["overall_efficiency"]


@pytest.mark.parametrize(
    ("dm", "p", "starts", "theta_n", "mu", "exp_self_lock", "exp_profile"),
    [
        # ISO Tr 24x5 single start, steel-on-bronze mu=0.12 -> self-locking
        (21.5, 5.0, 1, 30.0, 0.12, True, "iso_trapezoidal_30deg"),
        # Acme 29 deg single start, mu=0.15 -> self-locking
        (25.0, 5.0, 1, 29.0, 0.15, True, "acme_29deg"),
        # High-lead 4-start trapezoidal screw, mu=0.10 -> lambda > phi' -> NOT self-locking!
        (20.0, 5.0, 4, 30.0, 0.10, False, "iso_trapezoidal_30deg"),
        # Ball-like ultra-low friction mu=0.005 -> NOT self-locking, high efficiency > 85%
        (25.0, 5.0, 1, 0.0, 0.005, False, "square_thread"),
    ],
)
def test_power_screw_trapezoidal_acme_self_locking_regimes(
    dm: float,
    p: float,
    starts: int,
    theta_n: float,
    mu: float,
    exp_self_lock: bool,
    exp_profile: str,
) -> None:
    res = calc_mechanism_kinematics(
        "power_screw",
        pitch_diameter_mm=dm,
        pitch_mm=p,
        axial_load_n=10000.0,
        friction_coeff=mu,
        starts=starts,
        thread_angle_deg=theta_n,
    )
    assert res["geometry"]["thread_profile_hint"] == exp_profile
    assert res["self_locking"]["is_self_locking"] is exp_self_lock
    if exp_self_lock:
        assert res["torques_nm"]["lowering_thread_nm"] > 0.0
        assert res["efficiency"]["thread_efficiency"] < 0.50
    else:
        assert res["torques_nm"]["lowering_thread_nm"] <= 0.0
        assert any("NOT SELF-LOCKING" in w for w in res["warnings"])


def test_power_screw_and_dispatcher_validation_errors() -> None:
    with pytest.raises(ValueError, match="Unknown mechanism_type"):
        calc_mechanism_kinematics("warp_drive")

    with pytest.raises(ValueError, match="collar_diameter_mm"):
        calc_mechanism_kinematics(
            "power_screw",
            pitch_diameter_mm=24.0,
            pitch_mm=5.0,
            axial_load_n=5000.0,
            friction_coeff=0.12,
            collar_friction_coeff=0.10,
        )

    with pytest.raises(ValueError, match="thread_angle_deg"):
        calc_mechanism_kinematics(
            "power_screw",
            pitch_diameter_mm=24.0,
            pitch_mm=5.0,
            axial_load_n=5000.0,
            friction_coeff=0.12,
            thread_angle_deg=90.0,
        )

    with pytest.raises(ValueError, match="starts must be >= 1"):
        calc_mechanism_kinematics(
            "power_screw",
            pitch_diameter_mm=24.0,
            pitch_mm=5.0,
            axial_load_n=5000.0,
            friction_coeff=0.12,
            starts=0,
        )

    # Jammed screw: pi*dm*cos(alpha) <= mu*L
    with pytest.raises(ValueError, match="diverges / jams"):
        calc_mechanism_kinematics(
            "power_screw",
            pitch_diameter_mm=10.0,
            pitch_mm=20.0,
            starts=2,
            axial_load_n=1000.0,
            friction_coeff=1.0,
            thread_angle_deg=30.0,
        )


# ===========================================================================
# 6. Expanded Bilingual FTS5 Corpus (86 Clauses)
# ===========================================================================
def test_fts5_corpus_count_and_p3_clauses_present() -> None:
    raw = (
        resources.files("mech_standards.data")
        .joinpath("clauses_corpus.json")
        .read_text(encoding="utf-8")
    )
    clauses = json.loads(raw)["clauses"]
    assert 85 <= len(clauses) <= 87
    assert len(clauses) == 86
    sclater_clauses = [c for c in clauses if c["clause_id"].startswith("SCLATER-")]
    assert len(sclater_clauses) == 14


@pytest.mark.parametrize(
    ("query", "expected_clause_id"),
    [
        ("Grashof four-bar linkage crank-rocker", "SCLATER-CH5-GRASHOF-FOUR-BAR"),
        ("goc truyen luc toi thieu 40 do bon khau", "SCLATER-CH5-TRANSMISSION-ANGLE"),
        ("external Geneva wheel indexing dwell peak acceleration", "SCLATER-CH7-GENEVA-EXTERNAL-INTERNAL"),
        ("co cau Man ngoai gia toc cuc dai", "SCLATER-CH7-GENEVA-EXTERNAL-INTERNAL"),
        ("Scotch yoke slider-crank pure harmonic", "SCLATER-CH5-SLIDER-CRANK-SCOTCH-YOKE"),
        ("Whitworth quick-return time ratio Q", "SCLATER-CH5-QUICK-RETURN-TIME-RATIO"),
        ("Double Cardan constant velocity phasing Oldham", "SCLATER-CH12-CARDAN-UNIVERSAL-PHASING"),
        ("truc vit me thang tu ham self-locking ball screw", "SCLATER-CH11-POWER-SCREW-SELF-LOCKING"),
        ("Willis planetary gear train assembly", "SCLATER-CH6-PLANETARY-WILLIS-EQUATION"),
        ("cam pressure angle 30 deg cycloidal motion", "SCLATER-CH7-CAM-PRESSURE-ANGLE-CYCLOIDAL"),
        ("toggle linkage over-center self-locking force amplification", "SCLATER-CH5-TOGGLE-FORCE-AMPLIFICATION"),
    ],
)
def test_p3_fts5_bilingual_clauses_retrieval(query: str, expected_clause_id: str) -> None:
    res = search_standards_clauses(query, domain="mechanisms", limit=3)
    assert res["total_hits"] >= 1
    top_ids = [r["clause_id"] for r in res["results"]]
    assert expected_clause_id in top_ids, f"Query '{query}' got {top_ids}"


# ===========================================================================
# 7. CLI Smoke Tests & Live 30-Tool MCP Stdio Verification
# ===========================================================================
def test_p3_cli_subcommands_smoke() -> None:
    p_mech = _run_cli("mechanism", "--id", "external_geneva_wheel")
    assert p_mech.returncode == 0
    mech = json.loads(p_mech.stdout)
    assert mech["mechanism"]["category"] == "intermittent_motion"

    p_q = _run_cli("mechanism", "--query", "khop cac dang kep", "--limit", "3")
    assert p_q.returncode == 0
    mq = json.loads(p_q.stdout)
    assert mq["mechanisms"][0]["id"] == "double_cardan_cv_joint"

    p_fb = _run_cli(
        "four-bar", "--ground", "100", "--input", "30", "--coupler", "80", "--output", "70", "--angle", "90"
    )
    assert p_fb.returncode == 0
    fb = json.loads(p_fb.stdout)
    assert fb["grashof"]["mechanism_class"] == "crank_rocker"
    assert fb["position_analysis"]["loop_closure_residual_mm"] < 1e-9

    p_gen = _run_cli("mech-kinematics", "geneva_external", "--n-slots", "6", "--crank-radius", "50", "--rpm", "120")
    assert p_gen.returncode == 0
    gen = json.loads(p_gen.stdout)
    assert gen["geometry"]["center_distance_mm"] == pytest.approx(100.0)

    p_sc = _run_cli(
        "mech-kinematics", "slider_crank", "--crank-radius", "50", "--rod-length", "200", "--angle", "90", "--rpm", "1200"
    )
    assert p_sc.returncode == 0
    sc = json.loads(p_sc.stdout)
    assert sc["geometry"]["stroke_mm"] == pytest.approx(100.0)

    p_ps = _run_cli(
        "mech-kinematics",
        "power_screw",
        "--pitch-dia", "29.5",
        "--pitch", "5",
        "--load", "6400",
        "--mu", "0.08",
        "--thread-angle", "0",
        "--collar-mu", "0.08",
        "--collar-dia", "40",
    )
    assert p_ps.returncode == 0
    ps = json.loads(p_ps.stdout)
    assert ps["self_locking"]["is_self_locking"] is True
    assert ps["torques_nm"]["total_raising_nm"] == pytest.approx(22.94, abs=0.05)

    # Error handling returns exit code 1 with structured JSON error
    p_err = _run_cli("mechanism", "--category", "invalid_family")
    assert p_err.returncode == 1
    assert "error" in json.loads(p_err.stderr)


def test_p3_mcp_stdio_all_30_tools_end_to_end() -> None:
    """Spawn live MCP stdio server and verify all 30 tools, resources, prompt, and P3 tool payloads."""

    async def _exercise_p3_mcp() -> dict[str, Any]:
        params = StdioServerParameters(
            command=sys.executable,
            args=["-m", "mech_standards.mcp_server"],
            cwd=str(REPO_ROOT),
        )
        async with (
            stdio_client(params) as (read_stream, write_stream),
            ClientSession(read_stream, write_stream) as session,
        ):
            await session.initialize()
            tools_res = await session.list_tools()
            resources_res = await session.list_resources()
            prompts_res = await session.list_prompts()

            c_mech = await session.call_tool(
                "lookup_mechanism",
                {"query": "cơ cấu Man ngoài", "category": "intermittent_motion", "limit": 3},
            )
            c_fb = await session.call_tool(
                "calc_four_bar_linkage",
                {
                    "ground_mm": 100.0,
                    "input_link_mm": 30.0,
                    "coupler_mm": 80.0,
                    "output_link_mm": 70.0,
                    "crank_angle_deg": 60.0,
                    "assembly_mode": "open",
                },
            )
            c_gen = await session.call_tool(
                "calc_mechanism_kinematics",
                {
                    "mechanism_type": "geneva_external",
                    "n_slots": 4,
                    "crank_radius_mm": 50.0,
                    "crank_rpm": 60.0,
                },
            )
            c_sc = await session.call_tool(
                "calc_mechanism_kinematics",
                {
                    "mechanism_type": "slider_crank",
                    "crank_radius_mm": 40.0,
                    "rod_length_mm": 160.0,
                    "offset_mm": 20.0,
                    "crank_angle_deg": 45.0,
                    "crank_rpm": 1000.0,
                },
            )
            c_ps = await session.call_tool(
                "calc_mechanism_kinematics",
                {
                    "mechanism_type": "power_screw",
                    "pitch_diameter_mm": 24.0,
                    "pitch_mm": 5.0,
                    "axial_load_n": 8000.0,
                    "friction_coeff": 0.12,
                    "starts": 1,
                    "thread_angle_deg": 30.0,
                },
            )
            c_err_cat = await session.call_tool(
                "lookup_mechanism",
                {"category": "bogus_category"},
            )
            c_err_mtype = await session.call_tool(
                "calc_mechanism_kinematics",
                {"mechanism_type": "unknown_mechanism"},
            )

            return {
                "tool_count": len(tools_res.tools),
                "tool_names": sorted(t.name for t in tools_res.tools),
                "resource_count": len(resources_res.resources),
                "prompt_count": len(prompts_res.prompts),
                "mech": json.loads(c_mech.content[0].text),
                "fb": json.loads(c_fb.content[0].text),
                "gen": json.loads(c_gen.content[0].text),
                "sc": json.loads(c_sc.content[0].text),
                "ps": json.loads(c_ps.content[0].text),
                "err_cat": (bool(c_err_cat.is_error), c_err_cat.content[0].text),
                "err_mtype": (bool(c_err_mtype.is_error), c_err_mtype.content[0].text),
            }

    out = asyncio.run(_exercise_p3_mcp())
    assert out["tool_count"] == 30
    assert out["resource_count"] == 2
    assert out["prompt_count"] == 1
    assert {
        "lookup_mechanism",
        "calc_four_bar_linkage",
        "calc_mechanism_kinematics",
    } <= set(out["tool_names"])

    assert out["mech"]["mechanisms"][0]["id"] == "external_geneva_wheel"
    assert out["fb"]["grashof"]["mechanism_class"] == "crank_rocker"
    assert out["fb"]["position_analysis"]["loop_closure_residual_mm"] < 1e-9
    assert out["gen"]["timing"]["dwell_ratio"] == pytest.approx(0.75)
    assert out["sc"]["geometry"]["time_ratio_q"] > 1.0
    assert out["ps"]["self_locking"]["is_self_locking"] is True
    assert out["err_cat"][0] is True
    assert "Unknown category" in out["err_cat"][1]
    assert out["err_mtype"][0] is True
    assert "Unknown mechanism_type" in out["err_mtype"][1]
