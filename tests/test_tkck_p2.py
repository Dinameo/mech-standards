"""Stage 3 (P2) golden benchmark, CLI smoke, and live 27-tool MCP stdio tests.

Verifies deterministic core mechanical design & machine element solvers synthesized from:
- Budynas & Nisbett, Shigley's Mechanical Engineering Design (Ch. 6, 7, 8, 11, 13, 17)
- Trinh Chat & Le Van Uyen, Tinh toan thiet ke he dan dong co khi (Tap 1), Ch. 2, 4, 6, 10, 11
- ISO 898-1:2013, ISO 281:2007, ISO 54:1996 (TCVN 7584 / TCVN 2257), ISO 4184 (TCVN 2332)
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

from mech_standards.engine import (
    calc_bearing_life,
    calc_bolted_joint,
    calc_gear_geometry_forces,
    calc_shaft_design,
    calc_vbelt_drive,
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
# 1. Shaft Design Solver (Trinh Chat T1 Ch. 10 + Shigley Ch. 6-7)
# ===========================================================================
@pytest.mark.parametrize(
    ("torque_nm", "power_kw", "rpm", "moment_nm", "tau_mpa", "sigma_mpa", "exp_dsb", "exp_std_d"),
    [
        # Input shaft: T=100 N*m = 100000 N*mm, [tau]=20 -> d_sb=(100000/4)^(1/3)=29.24 -> 30 mm
        (100.0, None,  None,   None, 20.0, None, 29.2402, 30.0),
        # Output shaft: T=600 N*m, [tau]=25 -> d_sb=(600000/5)^(1/3)=49.324 -> 50 mm
        (600.0, None,  None,   None, 25.0, None, 49.3242, 50.0),
        # Via P=7.5 kW @ 1450 rpm -> T=49.393 N*m, [tau]=15 -> d_sb=(49393/3)^(1/3)=25.44 -> 28 mm
        (None,  7.5,  1450.0,  None, 15.0, None, 25.4398, 28.0),
        # Via P=15 kW @ 300 rpm -> T=477.465 N*m, [tau]=30 -> d_sb=(477465/6)^(1/3)=43.01 -> 45 mm
        (None, 15.0,   300.0,  None, 30.0, None, 43.0124, 45.0),
        # With bending moment M=300 N*m, T=200 N*m, [sigma]=50 -> M_td=sqrt(300^2+0.75*200^2)=346.41 N*m -> d_mtd=41.07 -> 42 mm
        (200.0, None,  None,  300.0, 20.0, 50.0, 36.8403, 42.0),
        # Large shaft > 200 mm rounds to 10 mm increment: T=40000 N*m, [tau]=20 -> d_sb=215.44 -> 220 mm
        (40000.0, None, None,  None, 20.0, None, 215.4435, 220.0),
    ],
)
def test_shaft_preliminary_sizing_golden(
    torque_nm: float | None,
    power_kw: float | None,
    rpm: float | None,
    moment_nm: float | None,
    tau_mpa: float,
    sigma_mpa: float | None,
    exp_dsb: float,
    exp_std_d: float,
) -> None:
    res = calc_shaft_design(
        torque_nm=torque_nm,
        power_kw=power_kw,
        speed_rpm=rpm,
        bending_moment_nm=moment_nm,
        allowable_tau_mpa=tau_mpa,
        allowable_sigma_mpa=sigma_mpa,
    )
    assert res["mode"] == "preliminary_only"
    p = res["preliminary_trinh_chat"]
    assert p["d_sb_mm"] == pytest.approx(exp_dsb, abs=0.01)
    assert res["recommended_standard_diameter_mm"] == pytest.approx(exp_std_d)
    if moment_nm is not None and torque_nm is not None:
        exp_mtd = math.sqrt(moment_nm ** 2 + 0.75 * (torque_nm ** 2))
        assert p["m_td_nm"] == pytest.approx(exp_mtd, abs=0.02)


@pytest.mark.parametrize(
    ("finish", "sut", "exp_ka"),
    [
        # Shigley Example 6-3: Sut=520 MPa machined=0.860, as_forged=0.540
        ("machined",   520.0, 0.8602),
        ("cold_drawn", 520.0, 0.8602),
        ("as_forged",  520.0, 0.5404),
        ("ground",     520.0, 0.9284),
        ("hot_rolled", 520.0, 0.6473),
    ],
)
def test_shaft_marin_surface_factor_ka_golden(finish: str, sut: float, exp_ka: float) -> None:
    res = calc_shaft_design(
        ma_nm=100.0,
        tm_nm=80.0,
        sut_mpa=sut,
        sy_mpa=350.0,
        surface_finish=finish,
        diameter_mm=30.0,
    )
    mf = res["fatigue_shigley"]["marin_factors"]
    assert mf["ka"] == pytest.approx(exp_ka, abs=0.001)


@pytest.mark.parametrize(
    ("d_mm", "rel_pct", "temp_c", "exp_kb", "exp_ke", "exp_kd"),
    [
        # Shigley Example 6-4(a): d=32 mm rotating -> kb=0.858
        (32.0,  99.0,   20.0, 0.8576, 0.814, 1.000),
        # Large shaft branch (51 < d <= 254 mm): d=80 mm -> 1.51 * 80^-0.157 = 0.759
        (80.0,  90.0,   20.0, 0.7590, 0.897, 1.000),
        (25.0,  50.0,  200.0, 0.8805, 1.000, 1.020),
        (40.0,  95.0,  400.0, 0.8374, 0.868, 0.900),
        (50.0,  99.9,  500.0, 0.8176, 0.753, 0.768),
    ],
)
def test_shaft_marin_kb_ke_kd_golden(
    d_mm: float,
    rel_pct: float,
    temp_c: float,
    exp_kb: float,
    exp_ke: float,
    exp_kd: float,
) -> None:
    res = calc_shaft_design(
        ma_nm=120.0,
        tm_nm=100.0,
        sut_mpa=700.0,
        sy_mpa=500.0,
        reliability_pct=rel_pct,
        temperature_c=temp_c,
        diameter_mm=d_mm,
    )
    mf = res["fatigue_shigley"]["marin_factors"]
    assert mf["kb"] == pytest.approx(exp_kb, abs=0.001)
    assert mf["ke"] == pytest.approx(exp_ke, abs=0.001)
    assert mf["kd"] == pytest.approx(exp_kd, abs=0.001)


def test_shaft_shigley_example_7_1_exact_metric_benchmark() -> None:
    """Reproduce Shigley Ch. 7 Example 7-1 (p.362-363) converted to exact SI units."""
    # d = 1.100 in = 27.94 mm, Ma = 1260 lbf*in = 142.3609 N*m, Tm = 1100 lbf*in = 124.2833 N*m
    # Sut = 105 kpsi = 723.9495 MPa, Sy = 82 kpsi = 565.3701 MPa, Kf=1.58, Kfs=1.37, R=99%, machined
    res = calc_shaft_design(
        ma_nm=1260.0 * 0.112984829,
        tm_nm=1100.0 * 0.112984829,
        sut_mpa=105.0 * 6.894757,
        sy_mpa=82.0 * 6.894757,
        surface_finish="machined",
        reliability_pct=99.0,
        kf=1.58,
        kfs=1.37,
        diameter_mm=1.100 * 25.4,
    )
    fat = res["fatigue_shigley"]
    sf = fat["safety_factors"]
    # Textbook answers: DE-Goodman=1.63, DE-Gerber=1.87, DE-ASME-Elliptic=1.88, DE-Soderberg=1.56, ny=4.50
    assert fat["marin_factors"]["kb"] == pytest.approx(0.870, abs=0.002)
    assert sf["de_goodman"] == pytest.approx(1.63, abs=0.02)
    assert sf["de_gerber"] == pytest.approx(1.87, abs=0.02)
    assert sf["de_asme_elliptic"] == pytest.approx(1.88, abs=0.02)
    assert sf["de_soderberg"] == pytest.approx(1.56, abs=0.02)
    assert sf["langer_yield"] == pytest.approx(4.50, abs=0.03)


def test_shaft_iterative_min_diameter_convergence_and_sut_cap() -> None:
    """Verify iterative d_min accounts for kb(d) dependency and high-strength Sut > 1400 MPa caps Se' at 700 MPa."""
    res = calc_shaft_design(
        ma_nm=350.0,
        tm_nm=450.0,
        sut_mpa=1600.0,
        sy_mpa=1300.0,
        surface_finish="ground",
        reliability_pct=99.0,
        kf=1.6,
        kfs=1.3,
        target_safety_factor=2.2,
        criterion="goodman",
    )
    fat = res["fatigue_shigley"]
    assert fat["material"]["se_prime_mpa"] == pytest.approx(700.0)
    d_min = fat["minimum_diameter_mm"]["de_goodman"]
    # Re-evaluate at exact d_min -> DE-Goodman safety factor must hit 2.2000!
    check = calc_shaft_design(
        ma_nm=350.0,
        tm_nm=450.0,
        sut_mpa=1600.0,
        sy_mpa=1300.0,
        surface_finish="ground",
        reliability_pct=99.0,
        kf=1.6,
        kfs=1.3,
        diameter_mm=d_min,
        target_safety_factor=2.2,
    )
    assert check["fatigue_shigley"]["safety_factors"]["de_goodman"] == pytest.approx(2.2, abs=1e-3)
    assert fat["passes_target_safety_factor"] is True
    assert fat["minimum_diameter_mm"]["recommended_standard_mm"] >= d_min


@pytest.mark.parametrize("criterion", ["asme_elliptic", "soderberg", "gerber"])
def test_shaft_iterative_sizing_all_criteria_converge(criterion: str) -> None:
    """Verify exact kb(d) convergence for DE-ASME-Elliptic, DE-Soderberg, and DE-Gerber criteria."""
    res = calc_shaft_design(
        ma_nm=220.0,
        tm_nm=300.0,
        sut_mpa=750.0,
        sy_mpa=550.0,
        surface_finish="machined",
        reliability_pct=95.0,
        kf=1.4,
        kfs=1.2,
        target_safety_factor=1.8,
        criterion=criterion,
    )
    d_min = res["fatigue_shigley"]["minimum_diameter_mm"]["selected_criterion"]
    check = calc_shaft_design(
        ma_nm=220.0,
        tm_nm=300.0,
        sut_mpa=750.0,
        sy_mpa=550.0,
        surface_finish="machined",
        reliability_pct=95.0,
        kf=1.4,
        kfs=1.2,
        diameter_mm=d_min,
        target_safety_factor=1.8,
        criterion=criterion,
    )
    sf_key = f"de_{criterion}"
    assert check["fatigue_shigley"]["safety_factors"][sf_key] == pytest.approx(1.8, abs=1e-3)


@pytest.mark.parametrize("ma_nm", [640.0, 670.0, 682.0, 684.0, 686.0, 700.0, 730.0])
def test_shaft_kb_discontinuity_at_51mm_regression(ma_nm: float) -> None:
    """QA regression (m2): iterative d_min across d=50..52 mm never oscillates and always satisfies n >= target."""
    res = calc_shaft_design(
        ma_nm=ma_nm,
        tm_nm=800.0,
        sut_mpa=700.0,
        sy_mpa=500.0,
        surface_finish="machined",
        reliability_pct=99.0,
        kf=1.5,
        kfs=1.3,
        target_safety_factor=2.0,
        criterion="goodman",
    )
    d_min = res["fatigue_shigley"]["minimum_diameter_mm"]["de_goodman"]
    assert 49.5 <= d_min <= 53.0
    check = calc_shaft_design(
        ma_nm=ma_nm,
        tm_nm=800.0,
        sut_mpa=700.0,
        sy_mpa=500.0,
        surface_finish="machined",
        reliability_pct=99.0,
        kf=1.5,
        kfs=1.3,
        diameter_mm=d_min,
        target_safety_factor=2.0,
        criterion="goodman",
    )
    assert check["fatigue_shigley"]["safety_factors"]["de_goodman"] >= 2.0


def test_shaft_design_validation_and_warnings() -> None:
    # Failing diameter triggers fatigue & yield warnings
    fail_res = calc_shaft_design(
        ma_nm=500.0,
        tm_nm=400.0,
        sut_mpa=600.0,
        sy_mpa=350.0,
        diameter_mm=20.0,
        target_safety_factor=2.0,
    )
    assert any("FATIGUE FAILURE RISK" in w for w in fail_res["warnings"])
    assert any("FIRST-CYCLE YIELDING RISK" in w for w in fail_res["warnings"])

    with pytest.raises(ValueError, match="Provide BOTH power_kw and speed_rpm"):
        calc_shaft_design(power_kw=10.0)
    with pytest.raises(ValueError, match="Provide BOTH sut_mpa and sy_mpa"):
        calc_shaft_design(torque_nm=100.0, sut_mpa=600.0)
    with pytest.raises(ValueError, match="cannot exceed sut_mpa"):
        calc_shaft_design(torque_nm=100.0, sut_mpa=500.0, sy_mpa=600.0)
    with pytest.raises(ValueError, match="Unknown surface_finish"):
        calc_shaft_design(torque_nm=100.0, sut_mpa=600.0, sy_mpa=400.0, surface_finish="mirror")
    with pytest.raises(ValueError, match="exceeds Shigley Table 6-4"):
        calc_shaft_design(torque_nm=100.0, sut_mpa=600.0, sy_mpa=400.0, temperature_c=650.0)


# ===========================================================================
# 2. ISO 898-1 / Shigley Ch. 8 Bolted Joint Solver
# ===========================================================================
@pytest.mark.parametrize(
    ("size", "pclass", "jtype", "k", "exp_at", "exp_sp", "exp_sy", "exp_sut", "exp_fp_kn", "exp_fi_kn", "exp_t_nm"),
    [
        ("M5",  "4.6",  "reusable",  0.20,  14.2, 225.0,  240.0,  400.0,   3.1950,   2.3962,   2.396),
        ("M6",  "4.8",  "reusable",  0.20,  20.1, 310.0,  340.0,  420.0,   6.2310,   4.6733,   5.608),
        ("M7",  "8.8",  "reusable",  0.20,  28.9, 580.0,  640.0,  800.0,  16.7620,  12.5715,  17.600),
        ("M8",  "5.8",  "reusable",  0.20,  36.6, 380.0,  420.0,  520.0,  13.9080,  10.4310,  16.690),
        ("M10", "8.8",  "reusable",  0.20,  58.0, 580.0,  640.0,  800.0,  33.6400,  25.2300,  50.460),
        ("M12", "8.8",  "reusable",  0.20,  84.3, 580.0,  640.0,  800.0,  48.8940,  36.6705,  88.009),
        ("M12", "8.8",  "permanent", 0.20,  84.3, 580.0,  640.0,  800.0,  48.8940,  44.0046, 105.611),
        ("M14", "9.8",  "reusable",  0.18, 115.0, 650.0,  720.0,  900.0,  74.7500,  56.0625, 141.278),
        ("M16", "10.9", "reusable",  0.20, 157.0, 830.0,  940.0, 1040.0, 130.3100,  97.7325, 312.744),
        ("M18", "8.8",  "reusable",  0.20, 192.0, 600.0,  660.0,  830.0, 115.2000,  86.4000, 311.040),
        ("M20", "8.8",  "reusable",  0.20, 245.0, 600.0,  660.0,  830.0, 147.0000, 110.2500, 441.000),
        ("M22", "10.9", "reusable",  0.20, 303.0, 830.0,  940.0, 1040.0, 251.4900, 188.6175, 829.917),
        ("M24", "10.9", "permanent", 0.20, 353.0, 830.0,  940.0, 1040.0, 292.9900, 263.6910, 1265.717),
        ("M27", "8.8",  "reusable",  0.20, 459.0, 600.0,  660.0,  830.0, 275.4000, 206.5500, 1115.370),
        ("M30", "12.9", "reusable",  0.20, 561.0, 970.0, 1100.0, 1220.0, 544.1700, 408.1275, 2448.765),
        ("M33", "10.9", "reusable",  0.18, 694.0, 830.0,  940.0, 1040.0, 576.0200, 432.0150, 2566.169),
        ("M36", "12.9", "reusable",  0.30, 817.0, 970.0, 1100.0, 1220.0, 792.4900, 594.3675, 6419.169),
    ],
)
def test_bolted_joint_preload_and_torque_golden(
    size: str,
    pclass: str,
    jtype: str,
    k: float,
    exp_at: float,
    exp_sp: float,
    exp_sy: float,
    exp_sut: float,
    exp_fp_kn: float,
    exp_fi_kn: float,
    exp_t_nm: float,
) -> None:
    res = calc_bolted_joint(thread_size=size, property_class=pclass, joint_type=jtype, torque_coeff_k=k)
    assert res["tensile_stress_area_at_mm2"] == pytest.approx(exp_at)
    assert res["strengths_mpa"]["proof_sp"] == pytest.approx(exp_sp)
    assert res["strengths_mpa"]["yield_sy"] == pytest.approx(exp_sy)
    assert res["strengths_mpa"]["tensile_sut"] == pytest.approx(exp_sut)
    assert res["preload"]["proof_load_fp_kn"] == pytest.approx(exp_fp_kn, abs=0.01)
    assert res["preload"]["preload_fi_kn"] == pytest.approx(exp_fi_kn, abs=0.01)
    assert res["preload"]["tightening_torque_nm"] == pytest.approx(exp_t_nm, abs=0.02)


def test_bolted_joint_service_load_safe_and_stiffness_kb_km() -> None:
    """Verify Fb, Fm, np, nL, n0 computed from kb & km stiffnesses."""
    res = calc_bolted_joint(
        thread_size="M12",
        property_class="8.8",
        joint_type="reusable",
        external_load_kn=20.0,
        kb_kn_mm=300.0,
        km_kn_mm=900.0,
    )
    sa = res["service_load_analysis"]
    assert sa is not None
    assert sa["stiffness_constant_c"] == pytest.approx(0.25)
    # Fp = 48.894 kN, Fi = 36.6705 kN, P = 20 kN, C = 0.25
    # Fb = 36.6705 + 5.0 = 41.6705 kN, Fm = 36.6705 - 15.0 = 21.6705 kN
    assert sa["bolt_load_fb_kn"] == pytest.approx(41.6705, abs=0.01)
    assert sa["member_clamping_load_fm_kn"] == pytest.approx(21.6705, abs=0.01)
    assert sa["proof_factor_np"] == pytest.approx(48.894 / 41.6705, abs=0.002)
    assert sa["load_factor_nL"] == pytest.approx((48.894 - 36.6705) / 5.0, abs=0.002)
    assert sa["separation_factor_n0"] == pytest.approx(36.6705 / 15.0, abs=0.002)
    assert sa["passes_proof_and_separation"] is True
    assert res["warnings"] == []


def test_bolted_joint_separation_and_proof_failure_warnings() -> None:
    # Separation: M12 8.8 reusable (Fi=36.67 kN), C=0.2, P=60 kN -> (1-C)P = 48 kN > Fi => n0 < 1
    sep = calc_bolted_joint("M12", "8.8", "reusable", external_load_kn=60.0, stiffness_c=0.20)
    assert sep["service_load_analysis"]["separation_factor_n0"] < 1.0
    assert sep["service_load_analysis"]["joint_remains_clamped"] is False
    assert any("JOINT SEPARATION" in w for w in sep["warnings"])

    # Proof exceeded: M10 4.6 reusable (Fp=13.05, Fi=9.7875), C=0.40, P=12 kN -> Fb=14.5875 > Fp => np < 1
    over = calc_bolted_joint("M10", "4.6", "reusable", external_load_kn=12.0, stiffness_c=0.40)
    assert over["service_load_analysis"]["proof_factor_np"] < 1.0
    assert any("PROOF STRENGTH EXCEEDED" in w for w in over["warnings"])

    # Size-range warning: M24 with class 9.8 (M1.6-M16)
    rng_warn = calc_bolted_joint("M24", "9.8")
    assert any("outside ISO 898-1 standard range" in w for w in rng_warn["warnings"])


def test_bolted_joint_input_validation() -> None:
    # QA regression (M3): explicit coarse pitch M12x1.75 matches M12 identically
    coarse_plain = calc_bolted_joint("M12", "8.8", "reusable")
    coarse_explicit = calc_bolted_joint("M12x1.75", "8.8", "reusable")
    assert coarse_explicit == coarse_plain

    # Fine pitch & malformed designations must raise ValueError (never silently substitute coarse At)
    with pytest.raises(ValueError, match="Non-coarse / fine pitch"):
        calc_bolted_joint("M12x1.25", "8.8")
    with pytest.raises(ValueError, match="Non-coarse / fine pitch"):
        calc_bolted_joint("M16X1.5", "10.9")
    with pytest.raises(ValueError, match="Invalid thread_size"):
        calc_bolted_joint("M12foo", "8.8")
    with pytest.raises(ValueError, match="Invalid thread_size"):
        calc_bolted_joint("M12x", "8.8")

    with pytest.raises(ValueError, match="outside the ISO 898-1 coarse range"):
        calc_bolted_joint("M4")
    with pytest.raises(ValueError, match="Unsupported ISO 898-1 property class"):
        calc_bolted_joint("M12", "99.9")
    with pytest.raises(ValueError, match="Invalid joint_type"):
        calc_bolted_joint("M12", "8.8", "welded")
    with pytest.raises(ValueError, match="also provide stiffness_c"):
        calc_bolted_joint("M12", "8.8", external_load_kn=10.0)
    with pytest.raises(ValueError, match="strictly in"):
        calc_bolted_joint("M12", "8.8", external_load_kn=10.0, stiffness_c=1.0)
    with pytest.raises(ValueError, match="Provide BOTH kb_kn_mm and km_kn_mm"):
        calc_bolted_joint("M12", "8.8", external_load_kn=10.0, kb_kn_mm=200.0)


# ===========================================================================
# 3. Rolling Bearing Rating Life & Capacity Solver (ISO 281 / Shigley Ch. 11)
# ===========================================================================
def test_bearing_shigley_example_11_1_exact_benchmark() -> None:
    """Reproduce Shigley Ch. 11 Example 11-1 (p.567): 400 lbf, 1725 rpm, 5000 h, ball, 90% -> C10 = 14.3 kN."""
    fr_kn = 400.0 * 4.448221615 / 1000.0  # 1.779289 kN
    res = calc_bearing_life(
        bearing_type="ball",
        radial_load_kn=fr_kn,
        speed_rpm=1725.0,
        reliability_pct=90.0,
        target_life_hours=5000.0,
    )
    assert res["required_capacity"]["required_dynamic_rating_c_kn"] == pytest.approx(14.28, abs=0.05)


@pytest.mark.parametrize(
    ("btype", "fr", "fa", "rpm", "X", "Y", "V", "kt", "kd", "rel", "c_kn", "exp_q", "exp_a1", "exp_l10h"),
    [
        # Pure radial ball bearing, 90%
        ("ball",   5.0, 0.0, 1000.0, 1.0,  0.0, 1.0, 1.0, 1.0, 90.0, 50.0, 5.00, 1.00, 16666.67),
        # Ball bearing with reliability 95% (a1=0.64)
        ("ball",   5.0, 0.0, 1000.0, 1.0,  0.0, 1.0, 1.0, 1.0, 95.0, 50.0, 5.00, 0.64, 16666.67),
        # Ball bearing 96% (a1=0.55)
        ("ball",   5.0, 0.0, 1000.0, 1.0,  0.0, 1.0, 1.0, 1.0, 96.0, 50.0, 5.00, 0.55, 16666.67),
        # Ball bearing 97% (a1=0.47)
        ("ball",   5.0, 0.0, 1000.0, 1.0,  0.0, 1.0, 1.0, 1.0, 97.0, 50.0, 5.00, 0.47, 16666.67),
        # Ball bearing 98% (a1=0.37)
        ("ball",   5.0, 0.0, 1000.0, 1.0,  0.0, 1.0, 1.0, 1.0, 98.0, 50.0, 5.00, 0.37, 16666.67),
        # Ball bearing 99% (a1=0.25)
        ("ball",   5.0, 0.0, 1000.0, 1.0,  0.0, 1.0, 1.0, 1.0, 99.0, 50.0, 5.00, 0.25, 16666.67),
        # Combined load + outer ring rotating (V=1.2) + kt=1.12 + kd=1.4 (Trinh Chat T1 Ch. 11)
        ("ball",   4.0, 2.0,  720.0, 0.56, 1.45, 1.2, 1.12, 1.4, 90.0, 60.0, (0.56 * 1.2 * 4.0 + 1.45 * 2.0) * 1.12 * 1.4, 1.00, None),
        # Roller bearing (p = 10/3): C=100, Q=10 -> L10 = 10^(10/3) = 2154.43 Mrev
        ("roller", 10.0, 0.0, 500.0, 1.0,  0.0, 1.0, 1.0, 1.0, 90.0, 100.0, 10.0, 1.00, 2154.4347 * 1e6 / 30000.0),
        # Roller bearing with 99% reliability
        ("roller", 8.0, 3.0,  600.0, 0.4,  1.6, 1.0, 1.05, 1.5, 99.0, 120.0, (0.4 * 8.0 + 1.6 * 3.0) * 1.05 * 1.5, 0.25, None),
    ],
)
def test_bearing_life_forward_golden(
    btype: str,
    fr: float,
    fa: float,
    rpm: float,
    X: float,
    Y: float,
    V: float,
    kt: float,
    kd: float,
    rel: float,
    c_kn: float,
    exp_q: float,
    exp_a1: float,
    exp_l10h: float | None,
) -> None:
    res = calc_bearing_life(
        bearing_type=btype,
        radial_load_kn=fr,
        axial_load_kn=fa,
        speed_rpm=rpm,
        X=X,
        Y=Y,
        V=V,
        kt=kt,
        kd=kd,
        reliability_pct=rel,
        dynamic_rating_c_kn=c_kn,
    )
    assert res["loads"]["equivalent_dynamic_load_q_kn"] == pytest.approx(exp_q, abs=0.01)
    assert res["reliability"]["iso281_factor_a1"] == pytest.approx(exp_a1, abs=1e-4)
    rl = res["rating_life"]
    if exp_l10h is not None:
        assert rl["L10h_hours"] == pytest.approx(exp_l10h, rel=1e-3)
    assert rl["Lnah_hours"] == pytest.approx(rl["L10h_hours"] * exp_a1, rel=1e-3)


@pytest.mark.parametrize(
    ("btype", "q_fr", "rpm", "rel", "target_h", "exp_c_req"),
    [
        ("ball",   5.0, 1000.0, 90.0, 16666.6667, 50.00),
        ("ball",   5.0, 1000.0, 95.0, 10666.6667, 50.00),
        ("ball",   5.0, 1000.0, 99.0,  4166.6667, 50.00),
        ("roller", 10.0, 500.0, 98.0, 20000.0,    10.0 * ((60.0 * 500.0 * 20000.0 / 1e6) / 0.37) ** 0.3),
    ],
)
def test_bearing_inverse_required_capacity_golden(
    btype: str,
    q_fr: float,
    rpm: float,
    rel: float,
    target_h: float,
    exp_c_req: float,
) -> None:
    res = calc_bearing_life(
        bearing_type=btype,
        radial_load_kn=q_fr,
        speed_rpm=rpm,
        reliability_pct=rel,
        target_life_hours=target_h,
    )
    assert res["required_capacity"]["required_dynamic_rating_c_kn"] == pytest.approx(exp_c_req, abs=0.05)


@pytest.mark.parametrize(
    ("rel_pct", "exp_a1"),
    [
        (90.0,  1.00),
        (95.0,  0.64),
        (96.0,  0.55),
        (97.0,  0.47),
        (98.0,  0.37),
        (99.0,  0.25),
        (99.2,  0.22),
        (99.4,  0.19),
        (99.6,  0.16),
        (99.8,  0.12),
        (99.9,  0.093),
        (99.92, 0.087),
        (99.94, 0.080),
        (99.95, 0.077),
    ],
)
def test_bearing_iso281_table1_exact_a1_regression(rel_pct: float, exp_a1: float) -> None:
    """QA regression (M1): exact ISO 281:2007 Table 1 a1 values across 90..99.95%."""
    res = calc_bearing_life(
        bearing_type="ball",
        radial_load_kn=5.0,
        speed_rpm=1000.0,
        reliability_pct=rel_pct,
        dynamic_rating_c_kn=50.0,
    )
    assert res["reliability"]["iso281_factor_a1"] == pytest.approx(exp_a1, abs=1e-4)
    assert res["warnings"] == []


@pytest.mark.parametrize("rel_pct", [99.8, 99.9])
def test_bearing_high_reliability_inverse_roundtrip_regression(rel_pct: float) -> None:
    """QA regression (M1): inverse C_req -> forward Lnah round-trip at 99.8% and 99.9%."""
    inv = calc_bearing_life(
        bearing_type="ball",
        radial_load_kn=6.0,
        speed_rpm=960.0,
        reliability_pct=rel_pct,
        target_life_hours=15000.0,
    )
    c_req = inv["required_capacity"]["required_dynamic_rating_c_kn"]
    fwd = calc_bearing_life(
        bearing_type="ball",
        radial_load_kn=6.0,
        speed_rpm=960.0,
        reliability_pct=rel_pct,
        dynamic_rating_c_kn=c_req,
    )
    assert fwd["rating_life"]["Lnah_hours"] == pytest.approx(15000.0, rel=1e-3)


def test_bearing_life_dual_pass_fail_and_validation() -> None:
    # Passes target life
    ok = calc_bearing_life(
        bearing_type="ball",
        radial_load_kn=4.0,
        speed_rpm=960.0,
        reliability_pct=95.0,
        dynamic_rating_c_kn=45.0,
        target_life_hours=12000.0,
    )
    assert ok["verification"]["passes_target_life"] is True
    assert ok["verification"]["capacity_margin_ratio"] > 1.0

    # Under-rated bearing triggers warning
    bad = calc_bearing_life(
        bearing_type="ball",
        radial_load_kn=8.0,
        speed_rpm=1450.0,
        reliability_pct=99.0,
        dynamic_rating_c_kn=25.0,
        target_life_hours=20000.0,
    )
    assert bad["verification"]["passes_target_life"] is False
    assert any("BEARING UNDER-RATED" in w for w in bad["warnings"])

    # Low speed warning (< 10 rpm) + continuous ISO 281 formula at intermediate reliability (92.5% & 99.5%)
    low = calc_bearing_life(
        bearing_type="roller",
        radial_load_kn=15.0,
        speed_rpm=5.0,
        reliability_pct=92.5,
        dynamic_rating_c_kn=90.0,
    )
    assert any("Low speed" in w for w in low["warnings"])
    assert any("ISO 281:2007 continuous formula" in w for w in low["warnings"])
    assert low["reliability"]["iso281_factor_a1"] == pytest.approx(0.8272, abs=0.001)

    r995 = calc_bearing_life(
        bearing_type="ball",
        radial_load_kn=5.0,
        speed_rpm=1000.0,
        reliability_pct=99.5,
        dynamic_rating_c_kn=50.0,
    )
    assert r995["reliability"]["iso281_factor_a1"] == pytest.approx(0.1746, abs=0.001)

    with pytest.raises(ValueError, match="Invalid bearing_type"):
        calc_bearing_life(bearing_type="magnetic", radial_load_kn=5.0, dynamic_rating_c_kn=30.0)
    with pytest.raises(ValueError, match="Provide dynamic_rating_c_kn"):
        calc_bearing_life(bearing_type="ball", radial_load_kn=5.0)
    with pytest.raises(ValueError, match="ISO 281:2007 Table 1"):
        calc_bearing_life(bearing_type="ball", radial_load_kn=5.0, dynamic_rating_c_kn=30.0, reliability_pct=80.0)


# ===========================================================================
# 4. Cylindrical Gear Geometry & Mesh Forces (ISO 54 / TCVN 2257 / Shigley Ch. 13)
# ===========================================================================
@pytest.mark.parametrize(
    ("mn", "z1", "z2", "beta", "bw", "t1", "rpm1", "exp_mod_status", "exp_aw", "exp_grade"),
    [
        # Standard spur gear: mn=3 (Series 1), z1=20, z2=60 -> aw=120 mm, d1=60 mm, v=4.555 m/s (<=6 -> grade 8)
        (3.0,  20, 60,  0.0, 40.0, 120.0, 1450.0, "series_1_preferred", 120.0,   8),
        # High-speed spur gear: mn=4, z1=25, z2=75 -> d1=100 mm, v=15.708 m/s (>15 -> grade 5)
        (4.0,  25, 75,  0.0, 60.0, 250.0, 3000.0, "series_1_preferred", 200.0,   5),
        # Series 2 module: mn=3.5, z1=24, z2=72 -> aw=168 mm
        (3.5,  24, 72,  0.0, 50.0, 180.0,  960.0, "series_2_secondary", 168.0,   8),
        # Helical gear: mn=2.5, z1=24, z2=84, beta=15 deg -> mt=2.58819, aw=139.762 mm
        (2.5,  24, 84, 15.0, 45.0, 150.0, 1450.0, "series_1_preferred", 139.7623, 8),
        # Helical gear fast: mn=5, z1=22, z2=66, beta=12 deg -> d1=112.458 mm, v=11.78 m/s (<=12.5 -> grade 7)
        (5.0,  22, 66, 12.0, 80.0, 600.0, 2000.0, "series_1_preferred", 224.9154, 7),
        # Non-standard module: mn=3.2, d1=64 mm, n1=720 rpm -> v=2.41 m/s (<=6 -> grade 8)
        (3.2,  20, 40,  0.0, 35.0,  90.0,  720.0, "non_standard",        96.0,    8),
        # Slow spur gear: mn=2.0, z1=20, z2=60 -> d1=40 mm, n1=600 rpm -> v=1.257 m/s (<=2 -> grade 9)
        (2.0,  20, 60,  0.0, 30.0,  50.0,  600.0, "series_1_preferred",  80.0,    9),
        # Very fast helical gear: mn=4, z1=25, z2=75, beta=15 deg -> d1=103.53 mm, n1=3200 rpm -> v=17.35 m/s (<=25 -> grade 6)
        (4.0,  25, 75, 15.0, 65.0, 280.0, 3200.0, "series_1_preferred", 207.0552, 6),
    ],
)
def test_gear_geometry_forces_golden(
    mn: float,
    z1: int,
    z2: int,
    beta: float,
    bw: float,
    t1: float,
    rpm1: float,
    exp_mod_status: str,
    exp_aw: float,
    exp_grade: int,
) -> None:
    res = calc_gear_geometry_forces(
        module_n_mm=mn,
        z1=z1,
        z2=z2,
        helix_angle_deg=beta,
        face_width_mm=bw,
        torque1_nm=t1,
        speed1_rpm=rpm1,
    )
    assert res["module_iso54_status"] == exp_mod_status
    g = res["geometry_mm"]
    assert g["working_center_distance_aw"] == pytest.approx(exp_aw, abs=0.01)
    assert res["actual_ratio_u"] == pytest.approx(z2 / z1)
    assert res["contact_ratios"]["epsilon_alpha"] > 1.2
    if beta == 0.0:
        assert res["mesh_forces"]["axial_fa_n"] == pytest.approx(0.0)
        assert res["contact_ratios"]["epsilon_beta"] == pytest.approx(0.0)
    else:
        assert res["mesh_forces"]["axial_fa_n"] > 0.0
        assert res["contact_ratios"]["epsilon_beta"] > 0.0
    assert res["tcvn1067_accuracy_recommendation"]["recommended_grade"] == exp_grade


def test_gear_shigley_example_13_9_helical_forces_benchmark() -> None:
    """Reproduce Shigley Ch. 13 Example 13-9 (p.705) helical gear mesh forces converted to SI."""
    # Pn = 12 teeth/in -> mn = 25.4 / 12 = 2.116667 mm, z1=18, z2=36, beta=30 deg, alpha_n=20 deg
    # Power = 1 hp = 0.74569987 kW, n1 = 1800 rpm
    res = calc_gear_geometry_forces(
        module_n_mm=25.4 / 12.0,
        z1=18,
        z2=36,
        helix_angle_deg=30.0,
        pressure_angle_deg=20.0,
        power_kw=0.74569987,
        speed1_rpm=1800.0,
    )
    assert res["angles_deg"]["transverse_pressure_alpha_t"] == pytest.approx(22.796, abs=0.01)
    assert res["geometry_mm"]["d1"] == pytest.approx(1.73205 * 25.4, abs=0.05)
    f = res["mesh_forces"]
    # Textbook: Wt=40.4 lbf (179.7 N), Wr=17.0 lbf (75.6 N), Wa=23.3 lbf (103.6 N), W=49.6 lbf (220.6 N)
    assert f["tangential_ft_n"] == pytest.approx(40.4 * 4.44822, abs=1.0)
    assert f["radial_fr_n"] == pytest.approx(17.0 * 4.44822, abs=1.0)
    assert f["axial_fa_n"] == pytest.approx(23.3 * 4.44822, abs=1.0)
    assert f["normal_fn_n"] == pytest.approx(49.6 * 4.44822, abs=1.5)


def test_gear_profile_shift_trinh_chat_worked_example_and_warnings() -> None:
    """Reproduce Trinh Chat T1 p.102 worked example: z1=27, z2=84, m=2.5, x1=0.5, x2=0.5 -> aw=141.11 mm."""
    shifted = calc_gear_geometry_forces(module_n_mm=2.5, z1=27, z2=84, x1=0.5, x2=0.5)
    assert shifted["geometry_mm"]["reference_center_distance_a"] == pytest.approx(138.75)
    assert shifted["geometry_mm"]["working_center_distance_aw"] == pytest.approx(141.11, abs=0.03)
    assert shifted["profile_shift"]["tip_shortening_delta_y"] == pytest.approx(0.056, abs=0.005)

    # QA regression (m1): shifted helical pair uses operating dw1 & working helix angle beta_w for mesh forces
    sh_hel = calc_gear_geometry_forces(
        module_n_mm=3.0,
        z1=20,
        z2=60,
        helix_angle_deg=15.0,
        x1=0.3,
        x2=0.2,
        torque1_nm=200.0,
    )
    g = sh_hel["geometry_mm"]
    a_ref = g["reference_center_distance_a"]
    aw = g["working_center_distance_aw"]
    assert aw > a_ref
    assert g["dw1"] == pytest.approx(g["d1"] * (aw / a_ref), abs=1e-3)
    exp_beta_w_rad = math.atan((aw / a_ref) * math.tan(math.radians(15.0)))
    assert sh_hel["angles_deg"]["working_helix_beta_w"] == pytest.approx(math.degrees(exp_beta_w_rad), abs=1e-3)
    assert sh_hel["angles_deg"]["working_helix_beta_w"] > 15.0
    exp_ft = 2.0 * 200.0 * 1000.0 / g["dw1"]
    exp_fr = exp_ft * math.tan(math.radians(sh_hel["angles_deg"]["working_pressure_alpha_tw"]))
    exp_fa = exp_ft * math.tan(exp_beta_w_rad)
    assert sh_hel["mesh_forces"]["tangential_ft_n"] == pytest.approx(exp_ft, abs=0.1)
    assert sh_hel["mesh_forces"]["radial_fr_n"] == pytest.approx(exp_fr, abs=0.1)
    assert sh_hel["mesh_forces"]["axial_fa_n"] == pytest.approx(exp_fa, abs=0.1)

    # Undercut warning for unshifted z1=14 spur gear
    undercut = calc_gear_geometry_forces(module_n_mm=2.0, z1=14, z2=42)
    assert any("undercut" in w for w in undercut["warnings"])

    # Helical with narrow face width -> epsilon_beta < 1 warning
    narrow = calc_gear_geometry_forces(module_n_mm=4.0, z1=20, z2=60, helix_angle_deg=10.0, face_width_mm=25.0)
    assert any("epsilon_beta" in w for w in narrow["warnings"])

    with pytest.raises(ValueError, match="module_n_mm"):
        calc_gear_geometry_forces(module_n_mm=-2.0, z1=20, z2=40)
    with pytest.raises(ValueError, match="must be >= 6"):
        calc_gear_geometry_forces(module_n_mm=2.0, z1=4, z2=40)
    with pytest.raises(ValueError, match="helix_angle_deg"):
        calc_gear_geometry_forces(module_n_mm=2.0, z1=20, z2=40, helix_angle_deg=50.0)
    with pytest.raises(ValueError, match="Provide speed1_rpm"):
        calc_gear_geometry_forces(module_n_mm=2.0, z1=20, z2=40, power_kw=5.0)


# ===========================================================================
# 5. Classical V-Belt Drive Solver (Trinh Chat T1 Ch. 4 / ISO 4184)
# ===========================================================================
@pytest.mark.parametrize(
    ("profile", "exp_iso", "exp_gost", "d1", "ratio", "rpm1", "power_kw", "exp_bp", "exp_d2"),
    [
        ("Z", "Z", "O",  80.0, 2.5, 1450.0,  1.5,  8.5,  200.0),
        ("O", "Z", "O",  90.0, 3.0, 1450.0,  1.8,  8.5,  280.0),
        ("A", "A", "A", 125.0, 3.0, 1450.0,  4.0, 11.0,  355.0),
        ("B", "B", "Б", 180.0, 2.8, 1450.0,  7.5, 14.0,  500.0),
        ("C", "C", "В", 250.0, 2.5,  960.0, 15.0, 19.0,  630.0),
        ("D", "D", "Г", 355.0, 2.2,  720.0, 40.0, 27.0,  800.0),
        ("E", "E", "Д", 560.0, 2.0,  600.0, 90.0, 32.0, 1120.0),
    ],
)
def test_vbelt_drive_all_classical_profiles_golden(
    profile: str,
    exp_iso: str,
    exp_gost: str,
    d1: float,
    ratio: float,
    rpm1: float,
    power_kw: float,
    exp_bp: float,
    exp_d2: float,
) -> None:
    res = calc_vbelt_drive(
        profile=profile,
        d1_mm=d1,
        ratio=ratio,
        speed1_rpm=rpm1,
        power_kw=power_kw,
    )
    assert res["profile"]["iso_code"] == exp_iso
    assert res["profile"]["gost_code"] == exp_gost
    assert res["profile"]["b_p_mm"] == pytest.approx(exp_bp)
    assert res["pulleys"]["d2_standard_mm"] == pytest.approx(exp_d2)

    kg = res["kinematics_and_geometry"]
    # Round-trip exact quadratic check: Eq. 4.4 evaluated at a_exact recovers L_std
    a_ex = kg["exact_center_distance_mm"]
    l_std = kg["standard_pitch_length_mm"]
    d2 = res["pulleys"]["d2_standard_mm"]
    l_recheck = 2.0 * a_ex + 0.5 * math.pi * (d1 + d2) + ((d2 - d1) ** 2) / (4.0 * a_ex)
    assert l_recheck == pytest.approx(l_std, abs=0.5)

    assert res["checks"]["d1_meets_minimum"] is True
    assert res["checks"]["velocity_within_max"] is True
    assert res["checks"]["wrap_angle_meets_120_deg"] is True
    assert kg["circumferential_force_ft_n"] == pytest.approx(1000.0 * power_kw / kg["belt_velocity_ms"], rel=1e-3)


def test_vbelt_drive_warnings_and_validation() -> None:
    # QA regression (M2): downward length snapping must never produce pulley collision (a_exact <= 0.5*(d1+d2))
    no_collide = calc_vbelt_drive("A", d1_mm=125.0, d2_mm=400.0, speed1_rpm=1450.0, target_center_distance_mm=263.0)
    assert no_collide["kinematics_and_geometry"]["standard_pitch_length_mm"] == pytest.approx(1500.0)
    assert no_collide["kinematics_and_geometry"]["exact_center_distance_mm"] > 0.5 * (125.0 + 400.0)

    # Exact pulley-touching target_center_distance_mm == 0.5*(d1+d2) must raise ValueError
    with pytest.raises(ValueError, match="prevent pulley collision"):
        calc_vbelt_drive("A", d1_mm=125.0, d2_mm=400.0, target_center_distance_mm=262.5)

    # d1 below d1_min (A profile requires d1_min=90 mm)
    small_d1 = calc_vbelt_drive("A", d1_mm=71.0, ratio=2.5, speed1_rpm=1450.0)
    assert small_d1["checks"]["d1_meets_minimum"] is False
    assert any("BELT FATIGUE RISK" in w for w in small_d1["warnings"])

    # Excessive belt velocity > 30 m/s
    fast = calc_vbelt_drive("B", d1_mm=250.0, ratio=2.0, speed1_rpm=2800.0)
    assert fast["checks"]["velocity_within_max"] is False
    assert any("EXCESSIVE BELT VELOCITY" in w for w in fast["warnings"])

    # Wrap angle < 120 deg (large ratio with tight center distance)
    tight = calc_vbelt_drive("A", d1_mm=100.0, d2_mm=560.0, speed1_rpm=1450.0, target_center_distance_mm=400.0)
    assert tight["checks"]["wrap_angle_meets_120_deg"] is False
    assert any("WRAP ANGLE TOO SMALL" in w for w in tight["warnings"])

    # High flex frequency i > 10 Hz
    high_flex = calc_vbelt_drive("Z", d1_mm=125.0, d2_mm=140.0, speed1_rpm=2900.0, target_center_distance_mm=200.0)
    assert high_flex["checks"]["flex_frequency_within_10_hz"] is False
    assert any("flex frequency" in w for w in high_flex["warnings"])

    with pytest.raises(ValueError, match="Unknown V-belt profile"):
        calc_vbelt_drive("SPA", d1_mm=125.0, ratio=2.5)
    with pytest.raises(ValueError, match="Provide either ratio"):
        calc_vbelt_drive("A", d1_mm=125.0)
    with pytest.raises(ValueError, match="prevent pulley collision"):
        calc_vbelt_drive("A", d1_mm=125.0, d2_mm=355.0, target_center_distance_mm=200.0)


# ===========================================================================
# 6. Expanded Bilingual FTS5 Clause Search (Stage 3 / P2 Clauses)
# ===========================================================================
@pytest.mark.parametrize(
    ("query", "expected_clause_id"),
    [
        ("Marin endurance limit ka kb kc kd ke", "SHIGLEY-CH6-MARIN-FACTORS"),
        ("DE-Goodman DE-ASME-Elliptic rotating shaft", "SHIGLEY-CH7-SHAFT-DE-GOODMAN"),
        ("ISO 898-1 bolt property classes 8.8 10.9 12.9", "ISO-898-1-BOLT-PROPERTY-CLASSES"),
        ("mômen xiết tách mối ghép bu lông preload", "SHIGLEY-CH8-BOLT-PRELOAD-TORQUE"),
        ("ISO 281 reliability factor a1 L10h", "ISO-281-BEARING-LIFE-RELIABILITY"),
        ("tải trọng động quy ước ổ lăn Trịnh Chất", "TRINHCHAT-T1-CH11-BEARING-EQUIV-LOAD"),
        ("góc ôm 120 độ đai thang ISO 4184", "TRINHCHAT-T1-CH4-VBELT-GEOMETRY"),
        ("môđun tiêu chuẩn Dãy 1 bánh răng ISO 54", "TCVN-2257-ISO-54-GEAR-MODULES"),
        ("hiệu suất bộ truyền bánh răng trụ ổ lăn Bảng 2.3", "TRINHCHAT-T1-CH2-DRIVE-EFFICIENCY"),
        ("tỷ số truyền hộp giảm tốc 1 cấp 2 cấp Bảng 2.4", "TRINHCHAT-T1-CH2-TRANSMISSION-RATIOS"),
        ("tính sơ bộ đường kính trục mômen tương đương Mtd", "TRINHCHAT-T1-CH10-SHAFT-PRELIMINARY-SIZING"),
        ("kiểm nghiệm trục về độ bền mỏi hệ số an toàn", "TRINHCHAT-T1-CH10-SHAFT-FATIGUE-CHECK"),
    ],
)
def test_p2_bilingual_fts5_clause_search(query: str, expected_clause_id: str) -> None:
    res = search_standards_clauses(query=query, limit=5)
    top_ids = [r["clause_id"] for r in res["results"]]
    assert expected_clause_id in top_ids, f"Expected {expected_clause_id} in {top_ids} for query '{query}'"


# ===========================================================================
# 7. CLI Smoke & Live 27-Tool MCP Stdio End-to-End Verification
# ===========================================================================
def test_p2_cli_smoke_subcommands() -> None:
    p_sh = _run_cli(
        "shaft-design", "--torque", "120", "--moment", "180",
        "--sut", "650", "--sy", "450", "--finish", "machined", "--sf", "2.0",
    )
    assert p_sh.returncode == 0
    sh = json.loads(p_sh.stdout)
    assert sh["mode"] == "fatigue_and_preliminary"
    assert sh["recommended_standard_diameter_mm"] >= 30.0

    p_bt = _run_cli("bolted-joint", "M12", "--class", "8.8", "--load", "15", "--stiffness-c", "0.25")
    assert p_bt.returncode == 0
    bt = json.loads(p_bt.stdout)
    assert bt["tensile_stress_area_at_mm2"] == pytest.approx(84.3)
    assert bt["service_load_analysis"]["passes_proof_and_separation"] is True

    p_br = _run_cli("bearing-life", "--type", "ball", "--fr", "5", "--rpm", "1000", "--C", "50", "--reliability", "95")
    assert p_br.returncode == 0
    br = json.loads(p_br.stdout)
    assert br["reliability"]["iso281_factor_a1"] == pytest.approx(0.64)

    p_gr = _run_cli("gear-design", "--module", "3", "--z1", "20", "--z2", "60", "--torque1", "100", "--rpm1", "1450")
    assert p_gr.returncode == 0
    gr = json.loads(p_gr.stdout)
    assert gr["geometry_mm"]["working_center_distance_aw"] == pytest.approx(120.0)
    assert gr["tcvn1067_accuracy_recommendation"]["recommended_grade"] == 8

    p_vb = _run_cli("vbelt-drive", "A", "125", "--ratio", "3.0", "--rpm1", "1450", "--power", "4.0")
    assert p_vb.returncode == 0
    vb = json.loads(p_vb.stdout)
    assert vb["pulleys"]["d2_standard_mm"] == pytest.approx(355.0)
    assert vb["checks"]["wrap_angle_meets_120_deg"] is True

    p_err = _run_cli("bolted-joint", "M99")
    assert p_err.returncode == 1
    assert "error" in json.loads(p_err.stderr)


def test_p2_mcp_stdio_all_27_tools_end_to_end() -> None:
    """Spawn live MCP stdio server and verify all 27 tools are exposed and all 5 P2 tools return exact payloads."""

    async def _exercise_p2_mcp() -> dict[str, Any]:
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

            c_sh = await session.call_tool(
                "calc_shaft_design",
                {
                    "ma_nm": 150.0,
                    "tm_nm": 120.0,
                    "sut_mpa": 700.0,
                    "sy_mpa": 500.0,
                    "surface_finish": "machined",
                    "reliability_pct": 99.0,
                    "kf": 1.5,
                    "kfs": 1.3,
                    "target_safety_factor": 2.0,
                },
            )
            c_bt = await session.call_tool(
                "calc_bolted_joint",
                {
                    "thread_size": "M16",
                    "property_class": "10.9",
                    "joint_type": "reusable",
                    "external_load_kn": 30.0,
                    "stiffness_c": 0.25,
                },
            )
            c_br = await session.call_tool(
                "calc_bearing_life",
                {
                    "bearing_type": "roller",
                    "radial_load_kn": 10.0,
                    "speed_rpm": 500.0,
                    "reliability_pct": 99.0,
                    "dynamic_rating_c_kn": 100.0,
                    "target_life_hours": 15000.0,
                },
            )
            c_gr = await session.call_tool(
                "calc_gear_geometry_forces",
                {
                    "module_n_mm": 4.0,
                    "z1": 22,
                    "z2": 66,
                    "helix_angle_deg": 12.0,
                    "face_width_mm": 70.0,
                    "torque1_nm": 300.0,
                    "speed1_rpm": 1450.0,
                },
            )
            c_vb = await session.call_tool(
                "calc_vbelt_drive",
                {
                    "profile": "B",
                    "d1_mm": 180.0,
                    "ratio": 2.5,
                    "speed1_rpm": 1450.0,
                    "power_kw": 7.5,
                },
            )
            c_err = await session.call_tool(
                "calc_vbelt_drive",
                {"profile": "INVALID", "d1_mm": 125.0, "ratio": 2.0},
            )
            c_fine_err = await session.call_tool(
                "calc_bolted_joint",
                {"thread_size": "M12x1.25", "property_class": "8.8"},
            )

            return {
                "tool_count": len(tools_res.tools),
                "tool_names": sorted(t.name for t in tools_res.tools),
                "sh": json.loads(c_sh.content[0].text),
                "bt": json.loads(c_bt.content[0].text),
                "br": json.loads(c_br.content[0].text),
                "gr": json.loads(c_gr.content[0].text),
                "vb": json.loads(c_vb.content[0].text),
                "err": (bool(c_err.is_error), c_err.content[0].text),
                "fine_err": (bool(c_fine_err.is_error), c_fine_err.content[0].text),
            }

    out = asyncio.run(_exercise_p2_mcp())
    assert out["tool_count"] == 27
    assert {
        "calc_shaft_design",
        "calc_bolted_joint",
        "calc_bearing_life",
        "calc_gear_geometry_forces",
        "calc_vbelt_drive",
    } <= set(out["tool_names"])

    assert out["sh"]["fatigue_shigley"]["passes_target_safety_factor"] is True
    assert out["bt"]["preload"]["proof_load_fp_kn"] == pytest.approx(130.31, abs=0.05)
    assert out["bt"]["service_load_analysis"]["passes_proof_and_separation"] is True
    assert out["br"]["reliability"]["iso281_factor_a1"] == pytest.approx(0.25)
    assert out["br"]["verification"]["passes_target_life"] is True
    assert out["gr"]["gear_type"] == "helical"
    assert out["gr"]["contact_ratios"]["epsilon_beta"] > 1.0
    assert out["vb"]["checks"]["wrap_angle_meets_120_deg"] is True
    assert out["err"][0] is True
    assert "Unknown V-belt profile" in out["err"][1]
    assert out["fine_err"][0] is True
    assert "Non-coarse / fine pitch" in out["fine_err"][1]
