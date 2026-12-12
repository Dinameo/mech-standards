"""Deterministic Stage 3 (P2) core mechanical design & machine elements solvers.

Synthesized and cross-verified from:
- Budynas & Nisbett, Shigley's Mechanical Engineering Design (Ch. 6, 7, 8, 11, 13, 17)
- Trinh Chat & Le Van Uyen, Tinh toan thiet ke he dan dong co khi (Tap 1), NXB Giao duc
- ISO 898-1:2013, ISO 281:2007, ISO 54:1996 (TCVN 7584 / TCVN 2257), ISO 4184 (TCVN 2332), TCVN 1067:1984

Covers:
1. calc_shaft_design         — Preliminary shaft sizing (Trinh Chat T1 Ch. 10) & Marin / DE-Goodman / DE-ASME-Elliptic fatigue + Langer yield (Shigley Ch. 6-7)
2. calc_bolted_joint         — ISO 898-1 metric bolt preload, tightening torque, joint stiffness & proof/load/separation safety factors (Shigley Ch. 8)
3. calc_bearing_life         — Rolling bearing rating life L10/L10h/Lna/Lnah and required dynamic capacity C_req (ISO 281 / Shigley Ch. 11 / Trinh Chat T1 Ch. 11)
4. calc_gear_geometry_forces — Cylindrical spur/helical gear geometry, ISO 54 module check, contact ratios, mesh forces & TCVN 1067 grade recommendation
5. calc_vbelt_drive          — Classical V-belt geometry, standard pulley/length snapping, exact center distance & wrap angle validation (Trinh Chat T1 Ch. 4 / ISO 4184)
"""

from __future__ import annotations

import json
import math
import re
from functools import lru_cache
from importlib import resources
from statistics import NormalDist
from typing import Any

from mech_standards.p1_solvers import lookup_gear_accuracy as _lookup_gear_accuracy

_POWER_TORQUE_CONST = 30000.0 / math.pi  # 9549.29658551372 N*m * rpm / kW


@lru_cache(maxsize=8)
def _load_p2_json(filename: str) -> dict[str, Any]:
    text = (
        resources.files("mech_standards.data")
        .joinpath(filename)
        .read_text(encoding="utf-8")
    )
    return json.loads(text)


def _norm_token(val: str) -> str:
    return re.sub(r"[\s\-/]+", "_", val.strip().lower())


def _round_up_standard_shaft_d(d_mm: float, standard_series: list[float]) -> float:
    """Round up to the next standard mechanical shaft diameter (mm)."""
    for std_d in standard_series:
        if std_d >= d_mm - 1e-9:
            return float(std_d)
    # Above 200 mm, round up to next 10 mm increment
    return float(math.ceil(d_mm / 10.0) * 10)


def _interp_linear(x: float, xs: list[float], ys: list[float]) -> float:
    """Deterministic piecewise linear interpolation clamped at table endpoints."""
    if x <= xs[0]:
        return ys[0]
    if x >= xs[-1]:
        return ys[-1]
    for i in range(len(xs) - 1):
        if xs[i] <= x <= xs[i + 1]:
            t = (x - xs[i]) / (xs[i + 1] - xs[i])
            return ys[i] + t * (ys[i + 1] - ys[i])
    return ys[-1]


# ---------------------------------------------------------------------------
# 1. Shaft Design Solver (Trinh Chat T1 Ch. 10 + Shigley Ch. 6-7)
# ---------------------------------------------------------------------------
_SURFACE_FINISH_ALIASES: dict[str, str] = {
    "ground": "ground",
    "mai": "ground",
    "mài": "ground",
    "machined": "machined",
    "turned": "machined",
    "cut": "machined",
    "tien": "machined",
    "tiện": "machined",
    "cold_drawn": "cold_drawn",
    "colddrawn": "cold_drawn",
    "keo_nguoi": "cold_drawn",
    "hot_rolled": "hot_rolled",
    "hotrolled": "hot_rolled",
    "can_nong": "hot_rolled",
    "as_forged": "as_forged",
    "forged": "as_forged",
    "ren": "as_forged",
}

_FATIGUE_CRITERIA: set[str] = {"goodman", "asme_elliptic", "soderberg", "gerber"}


def _marin_kb(diameter_mm: float) -> float:
    """Shigley Eq. (6-20) Marin size factor kb for rotating round shafts (mm)."""
    if diameter_mm < 2.79:
        return 1.0
    if diameter_mm <= 51.0:
        return (diameter_mm / 7.62) ** (-0.107)
    d_eff = min(diameter_mm, 254.0)
    return 1.51 * (d_eff ** (-0.157))


def _marin_kd(temp_c: float, kd_table: list[dict[str, float]]) -> tuple[float, list[str]]:
    """Shigley Table 6-4 temperature factor kd (Celsius)."""
    warnings: list[str] = []
    if temp_c > 600.0:
        raise ValueError(
            f"Operating temperature {temp_c} C exceeds Shigley Table 6-4 steel limit (600 C); creep governs."
        )
    if temp_c < 20.0:
        warnings.append(
            f"Operating temperature {temp_c} C is below 20 C; kd clamped to 1.000 — check brittle fracture transition."
        )
        return 1.0, warnings
    xs = [row["temp_c"] for row in kd_table]
    ys = [row["kd"] for row in kd_table]
    return _interp_linear(temp_c, xs, ys), warnings


def _marin_ke(reliability_pct: float, ke_table: list[dict[str, float]]) -> float:
    """Shigley Table 6-5 / Eq. (6-29) reliability factor ke."""
    if reliability_pct < 50.0 or reliability_pct >= 100.0:
        raise ValueError(
            f"reliability_pct must be in [50.0, 100.0), got {reliability_pct}."
        )
    for row in ke_table:
        if math.isclose(row["reliability_pct"], reliability_pct, rel_tol=0.0, abs_tol=1e-6):
            return float(row["ke"])
    za = NormalDist().inv_cdf(reliability_pct / 100.0)
    ke = 1.0 - 0.08 * za
    if ke <= 0.0:
        raise ValueError(
            f"reliability_pct={reliability_pct}% yields non-positive Marin reliability factor ke={ke:.4f}."
        )
    return ke


def _eval_shaft_fatigue_at_d(
    d_mm: float,
    ma_nmm: float,
    mm_nmm: float,
    ta_nmm: float,
    tm_nmm: float,
    kf: float,
    kfs: float,
    sut_mpa: float,
    sy_mpa: float,
    se_no_kb: float,
) -> dict[str, float]:
    """Evaluate Marin kb, Se, von Mises stresses, and all fatigue/yield safety factors at diameter d_mm."""
    kb = _marin_kb(d_mm)
    se = se_no_kb * kb

    a_term = math.hypot(2.0 * kf * ma_nmm, math.sqrt(3.0) * kfs * ta_nmm)
    b_term = math.hypot(2.0 * kf * mm_nmm, math.sqrt(3.0) * kfs * tm_nmm)
    c_max = math.hypot(
        2.0 * kf * (ma_nmm + mm_nmm),
        math.sqrt(3.0) * kfs * (ta_nmm + tm_nmm),
    )

    prefactor = 16.0 / (math.pi * (d_mm ** 3))
    sigma_a_vm = prefactor * a_term
    sigma_m_vm = prefactor * b_term
    sigma_max_vm = prefactor * c_max

    inv_goodman = (sigma_a_vm / se) + (sigma_m_vm / sut_mpa)
    n_goodman = (1.0 / inv_goodman) if inv_goodman > 0.0 else math.inf

    inv_asme = math.hypot(sigma_a_vm / se, sigma_m_vm / sy_mpa)
    n_asme = (1.0 / inv_asme) if inv_asme > 0.0 else math.inf

    inv_soderberg = (sigma_a_vm / se) + (sigma_m_vm / sy_mpa)
    n_soderberg = (1.0 / inv_soderberg) if inv_soderberg > 0.0 else math.inf

    if sigma_a_vm > 0.0:
        # Shigley Eq. (7-9) DE-Gerber
        ratio_term = (2.0 * sigma_m_vm * se) / (sigma_a_vm * sut_mpa)
        inv_gerber = (0.5 * sigma_a_vm / se) * (1.0 + math.sqrt(1.0 + ratio_term ** 2))
        n_gerber = 1.0 / inv_gerber
    elif sigma_m_vm > 0.0:
        n_gerber = sut_mpa / sigma_m_vm
    else:
        n_gerber = math.inf

    n_yield = (sy_mpa / sigma_max_vm) if sigma_max_vm > 0.0 else math.inf
    n_yield_langer_cons = (
        sy_mpa / (sigma_a_vm + sigma_m_vm) if (sigma_a_vm + sigma_m_vm) > 0.0 else math.inf
    )

    return {
        "kb": kb,
        "se_mpa": se,
        "sigma_a_vm_mpa": sigma_a_vm,
        "sigma_m_vm_mpa": sigma_m_vm,
        "sigma_max_vm_mpa": sigma_max_vm,
        "n_goodman": n_goodman,
        "n_asme_elliptic": n_asme,
        "n_soderberg": n_soderberg,
        "n_gerber": n_gerber,
        "n_yield": n_yield,
        "n_yield_langer_conservative": n_yield_langer_cons,
    }


def _solve_min_diameter_for_criterion(
    target_n: float,
    criterion_key: str,
    ma_nmm: float,
    mm_nmm: float,
    ta_nmm: float,
    tm_nmm: float,
    kf: float,
    kfs: float,
    sut_mpa: float,
    sy_mpa: float,
    se_no_kb: float,
) -> float:
    """Solve exact minimum diameter d_min (mm) satisfying n(d) >= target_n with live kb(d).

    Handles the small Marin kb(d) step discontinuity at d = 51.0 mm by bisecting strictly
    within the appropriate smooth branch ([1, 51] vs (51, hi]) and verifying that the
    4-decimal rounded output satisfies n(d_out) >= target_n without oscillation.
    """

    def _n_at(d: float) -> float:
        return _eval_shaft_fatigue_at_d(
            d, ma_nmm, mm_nmm, ta_nmm, tm_nmm, kf, kfs, sut_mpa, sy_mpa, se_no_kb
        )[criterion_key]

    def _bisect(lo: float, hi: float) -> float:
        for _ in range(64):
            mid = 0.5 * (lo + hi)
            if _n_at(mid) >= target_n:
                hi = mid
            else:
                lo = mid
        return hi

    hi = 500.0
    while _n_at(hi) < target_n:
        hi *= 2.0
        if hi > 1e5:
            raise ValueError("Unable to converge shaft diameter within 100 m; check load units (N*m).")

    if _n_at(51.0) >= target_n:
        d_raw = _bisect(1.0, 51.0)
        d_out = math.ceil(d_raw * 1e4) / 1e4
        # Guard against rounding across 51.0 onto the lower-kb branch
        if d_out > 51.0 and _n_at(d_out) < target_n:
            d_raw = _bisect(51.0 + 1e-9, hi)
            d_out = math.ceil(d_raw * 1e4) / 1e4
    else:
        d_raw = _bisect(51.0 + 1e-9, hi)
        d_out = math.ceil(d_raw * 1e4) / 1e4

    while _n_at(d_out) < target_n:
        d_out = round(d_out + 1e-4, 4)
    return d_out


def calc_shaft_design(
    torque_nm: float | None = None,
    power_kw: float | None = None,
    speed_rpm: float | None = None,
    bending_moment_nm: float | None = None,
    allowable_tau_mpa: float = 20.0,
    allowable_sigma_mpa: float | None = None,
    sut_mpa: float | None = None,
    sy_mpa: float | None = None,
    ma_nm: float | None = None,
    mm_nm: float = 0.0,
    ta_nm: float = 0.0,
    tm_nm: float | None = None,
    surface_finish: str = "machined",
    reliability_pct: float = 99.0,
    temperature_c: float = 20.0,
    kf: float = 1.0,
    kfs: float = 1.0,
    diameter_mm: float | None = None,
    target_safety_factor: float = 2.0,
    criterion: str = "goodman",
) -> dict[str, Any]:
    """Deterministic shaft sizing (Trinh Chat T1 Ch. 10) and Marin fatigue/yield check (Shigley Ch. 6-7)."""
    data = _load_p2_json("fatigue_and_fasteners.json")
    std_shafts: list[float] = [float(x) for x in data["standard_shaft_diameters_mm"]]
    warnings: list[str] = []

    if allowable_tau_mpa <= 0.0:
        raise ValueError(f"allowable_tau_mpa must be > 0, got {allowable_tau_mpa}.")
    if allowable_sigma_mpa is not None and allowable_sigma_mpa <= 0.0:
        raise ValueError(f"allowable_sigma_mpa must be > 0, got {allowable_sigma_mpa}.")

    # Resolve torque from torque_nm or (power_kw, speed_rpm)
    resolved_torque_nm: float | None = None
    if torque_nm is not None:
        if torque_nm < 0.0:
            raise ValueError(f"torque_nm must be >= 0, got {torque_nm}.")
        resolved_torque_nm = float(torque_nm)
    elif power_kw is not None or speed_rpm is not None:
        if power_kw is None or speed_rpm is None:
            raise ValueError("Provide BOTH power_kw and speed_rpm when torque_nm is omitted.")
        if power_kw < 0.0:
            raise ValueError(f"power_kw must be >= 0, got {power_kw}.")
        if speed_rpm <= 0.0:
            raise ValueError(f"speed_rpm must be > 0, got {speed_rpm}.")
        resolved_torque_nm = _POWER_TORQUE_CONST * float(power_kw) / float(speed_rpm)

    if bending_moment_nm is not None and bending_moment_nm < 0.0:
        raise ValueError(f"bending_moment_nm must be >= 0, got {bending_moment_nm}.")

    has_fatigue = (sut_mpa is not None) or (sy_mpa is not None)
    if (sut_mpa is None) != (sy_mpa is None):
        raise ValueError("Provide BOTH sut_mpa and sy_mpa to run Shigley Ch. 6-7 fatigue & yield analysis.")

    if not has_fatigue and resolved_torque_nm is None and bending_moment_nm is None:
        raise ValueError(
            "Provide torque_nm (or power_kw + speed_rpm) for preliminary sizing, "
            "or sut_mpa + sy_mpa + loads for Shigley fatigue/yield analysis."
        )

    # 1. Preliminary Sizing (Trinh Chat T1 Ch. 10)
    prelim_t_nm = (
        resolved_torque_nm
        if resolved_torque_nm is not None
        else (float(tm_nm) if tm_nm is not None else 0.0)
    )
    prelim_m_nm = (
        float(bending_moment_nm)
        if bending_moment_nm is not None
        else (float(ma_nm) if ma_nm is not None else 0.0)
    )
    t_nmm = prelim_t_nm * 1000.0
    m_nmm = prelim_m_nm * 1000.0

    d_sb = (t_nmm / (0.2 * float(allowable_tau_mpa))) ** (1.0 / 3.0) if t_nmm > 0.0 else 0.0
    m_td_nmm = math.sqrt(m_nmm ** 2 + 0.75 * (t_nmm ** 2))
    m_td_nm = m_td_nmm / 1000.0

    d_mtd: float | None = None
    if allowable_sigma_mpa is not None and m_td_nmm > 0.0:
        d_mtd = (m_td_nmm / (0.1 * float(allowable_sigma_mpa))) ** (1.0 / 3.0)

    d_prelim_req = max(d_sb, d_mtd or 0.0)
    d_prelim_std = (
        _round_up_standard_shaft_d(d_prelim_req, std_shafts) if d_prelim_req > 0.0 else None
    )

    if not (15.0 <= allowable_tau_mpa <= 30.0):
        warnings.append(
            f"allowable_tau_mpa={allowable_tau_mpa} MPa is outside Trinh Chat T1 Sec. 10.2.2 typical range [15, 30] MPa "
            "(15-20 MPa input shaft, 25-30 MPa output shaft for CT5/C45/40Cr)."
        )

    preliminary: dict[str, Any] = {
        "torque_nm": round(prelim_t_nm, 4),
        "torque_nmm": round(t_nmm, 2),
        "bending_moment_nm": round(prelim_m_nm, 4),
        "allowable_tau_mpa": float(allowable_tau_mpa),
        "allowable_sigma_mpa": float(allowable_sigma_mpa) if allowable_sigma_mpa is not None else None,
        "d_sb_mm": round(d_sb, 4),
        "m_td_nm": round(m_td_nm, 4),
        "m_td_nmm": round(m_td_nmm, 2),
        "d_mtd_mm": round(d_mtd, 4) if d_mtd is not None else None,
        "standard_diameter_mm": d_prelim_std,
        "formula_notes": "d_sb = cbrt(T_Nmm/(0.2*[tau])), M_td = sqrt(M^2 + 0.75*T^2), d_j = cbrt(M_td/(0.1*[sigma]))",
    }

    # 2. Shigley Ch. 6-7 Fatigue & Yield Analysis
    fatigue_result: dict[str, Any] | None = None
    if has_fatigue:
        assert sut_mpa is not None and sy_mpa is not None
        sut = float(sut_mpa)
        sy = float(sy_mpa)
        if sut <= 0.0 or sy <= 0.0:
            raise ValueError(f"sut_mpa and sy_mpa must be > 0, got Sut={sut}, Sy={sy}.")
        if sy > sut:
            raise ValueError(f"sy_mpa ({sy}) cannot exceed sut_mpa ({sut}).")
        if kf < 1.0 or kfs < 1.0:
            raise ValueError(f"Fatigue stress-concentration factors must be >= 1.0, got Kf={kf}, Kfs={kfs}.")
        if target_safety_factor <= 0.0:
            raise ValueError(f"target_safety_factor must be > 0, got {target_safety_factor}.")
        if diameter_mm is not None and diameter_mm <= 0.0:
            raise ValueError(f"diameter_mm must be > 0, got {diameter_mm}.")

        sf_key = _norm_token(surface_finish)
        if sf_key not in _SURFACE_FINISH_ALIASES:
            raise ValueError(
                f"Unknown surface_finish '{surface_finish}'. "
                "Use 'ground', 'machined', 'cold_drawn', 'hot_rolled', or 'as_forged'."
            )
        sf_norm = _SURFACE_FINISH_ALIASES[sf_key]

        crit_norm = _norm_token(criterion)
        if crit_norm not in _FATIGUE_CRITERIA:
            raise ValueError(
                f"Unknown fatigue criterion '{criterion}'. Use one of: {sorted(_FATIGUE_CRITERIA)}."
            )

        ma_eff = float(ma_nm) if ma_nm is not None else (float(bending_moment_nm) if bending_moment_nm is not None else 0.0)
        mm_eff = float(mm_nm)
        ta_eff = float(ta_nm)
        tm_eff = float(tm_nm) if tm_nm is not None else (resolved_torque_nm if resolved_torque_nm is not None else 0.0)
        if min(ma_eff, mm_eff, ta_eff, tm_eff) < 0.0:
            raise ValueError("Moment and torque components (ma_nm, mm_nm, ta_nm, tm_nm) must be >= 0.")
        if (ma_eff + mm_eff + ta_eff + tm_eff) <= 0.0:
            raise ValueError("Provide at least one non-zero load (ma_nm, mm_nm, ta_nm, tm_nm, torque_nm, or bending_moment_nm).")

        marin = data["marin_fatigue"]
        end_cfg = marin["endurance_limit_steel"]
        se_prime = (
            end_cfg["ratio_below_threshold"] * sut
            if sut <= end_cfg["sut_threshold_mpa"]
            else end_cfg["se_prime_cap_mpa"]
        )
        sf_params = marin["surface_factor_ka"][sf_norm]
        ka_raw = sf_params["a_mpa"] * (sut ** sf_params["b"])
        ka = min(1.0, ka_raw)
        kc = float(marin["loading_factor_kc"]["combined"])
        kd, kd_warns = _marin_kd(float(temperature_c), marin["temperature_factor_kd_c"])
        warnings.extend(kd_warns)
        ke = _marin_ke(float(reliability_pct), marin["reliability_factor_ke"])
        se_no_kb = ka * kc * kd * ke * se_prime

        ma_nmm = ma_eff * 1000.0
        mm_nmm = mm_eff * 1000.0
        ta_nmm = ta_eff * 1000.0
        tm_nmm = tm_eff * 1000.0

        # Solve exact minimum diameters (with kb(d) converged)
        d_min_goodman = _solve_min_diameter_for_criterion(
            float(target_safety_factor), "n_goodman",
            ma_nmm, mm_nmm, ta_nmm, tm_nmm, float(kf), float(kfs), sut, sy, se_no_kb,
        )
        d_min_asme = _solve_min_diameter_for_criterion(
            float(target_safety_factor), "n_asme_elliptic",
            ma_nmm, mm_nmm, ta_nmm, tm_nmm, float(kf), float(kfs), sut, sy, se_no_kb,
        )
        d_min_yield = _solve_min_diameter_for_criterion(
            float(target_safety_factor), "n_yield",
            ma_nmm, mm_nmm, ta_nmm, tm_nmm, float(kf), float(kfs), sut, sy, se_no_kb,
        )
        crit_field_map = {
            "goodman": "n_goodman",
            "asme_elliptic": "n_asme_elliptic",
            "soderberg": "n_soderberg",
            "gerber": "n_gerber",
        }
        d_min_selected = _solve_min_diameter_for_criterion(
            float(target_safety_factor), crit_field_map[crit_norm],
            ma_nmm, mm_nmm, ta_nmm, tm_nmm, float(kf), float(kfs), sut, sy, se_no_kb,
        )
        d_min_governing = max(d_min_selected, d_min_yield)
        d_std_rec = _round_up_standard_shaft_d(d_min_governing, std_shafts)

        eval_d = float(diameter_mm) if diameter_mm is not None else d_std_rec
        if eval_d < 2.79:
            warnings.append(f"Evaluated diameter {eval_d:.2f} mm < 2.79 mm; Marin kb clamped to 1.000.")
        elif eval_d > 254.0:
            warnings.append(f"Evaluated diameter {eval_d:.2f} mm > 254 mm; Marin kb evaluated at 254 mm upper limit.")

        ev = _eval_shaft_fatigue_at_d(
            eval_d, ma_nmm, mm_nmm, ta_nmm, tm_nmm, float(kf), float(kfs), sut, sy, se_no_kb
        )

        if diameter_mm is not None:
            if ev["n_goodman"] < 1.0:
                warnings.append(
                    f"FATIGUE FAILURE RISK (DE-Goodman): n_goodman={ev['n_goodman']:.3f} < 1.0 at d={eval_d:g} mm."
                )
            elif ev["n_goodman"] < target_safety_factor:
                warnings.append(
                    f"DE-Goodman safety factor ({ev['n_goodman']:.3f}) is below target ({target_safety_factor:g}) at d={eval_d:g} mm."
                )
            if ev["n_yield"] < 1.0:
                warnings.append(
                    f"FIRST-CYCLE YIELDING RISK (Langer): n_yield={ev['n_yield']:.3f} < 1.0 at d={eval_d:g} mm."
                )

        fatigue_result = {
            "evaluated_diameter_mm": round(eval_d, 4),
            "evaluation_mode": "check_given_diameter" if diameter_mm is not None else "sized_to_standard_diameter",
            "criterion_selected": crit_norm,
            "target_safety_factor": float(target_safety_factor),
            "material": {"sut_mpa": sut, "sy_mpa": sy, "se_prime_mpa": round(se_prime, 3)},
            "loads_nm": {"Ma": ma_eff, "Mm": mm_eff, "Ta": ta_eff, "Tm": tm_eff, "Kf": float(kf), "Kfs": float(kfs)},
            "marin_factors": {
                "surface_finish": sf_norm,
                "ka": round(ka, 4),
                "kb": round(ev["kb"], 4),
                "kc": round(kc, 4),
                "kd": round(kd, 4),
                "ke": round(ke, 4),
                "reliability_pct": float(reliability_pct),
                "temperature_c": float(temperature_c),
                "se_mpa": round(ev["se_mpa"], 3),
            },
            "stresses_mpa": {
                "sigma_a_vm": round(ev["sigma_a_vm_mpa"], 3),
                "sigma_m_vm": round(ev["sigma_m_vm_mpa"], 3),
                "sigma_max_vm": round(ev["sigma_max_vm_mpa"], 3),
            },
            "safety_factors": {
                "de_goodman": round(ev["n_goodman"], 4) if math.isfinite(ev["n_goodman"]) else None,
                "de_asme_elliptic": round(ev["n_asme_elliptic"], 4) if math.isfinite(ev["n_asme_elliptic"]) else None,
                "de_soderberg": round(ev["n_soderberg"], 4) if math.isfinite(ev["n_soderberg"]) else None,
                "de_gerber": round(ev["n_gerber"], 4) if math.isfinite(ev["n_gerber"]) else None,
                "langer_yield": round(ev["n_yield"], 4) if math.isfinite(ev["n_yield"]) else None,
                "langer_yield_conservative": round(ev["n_yield_langer_conservative"], 4)
                if math.isfinite(ev["n_yield_langer_conservative"])
                else None,
            },
            "minimum_diameter_mm": {
                "de_goodman": round(d_min_goodman, 4),
                "de_asme_elliptic": round(d_min_asme, 4),
                "langer_yield": round(d_min_yield, 4),
                "selected_criterion": round(d_min_selected, 4),
                "governing": round(d_min_governing, 4),
                "recommended_standard_mm": d_std_rec,
            },
            "passes_target_safety_factor": bool(
                ev[crit_field_map[crit_norm]] >= float(target_safety_factor)
                and ev["n_yield"] >= float(target_safety_factor)
            ),
        }

    return {
        "mode": "fatigue_and_preliminary" if has_fatigue else "preliminary_only",
        "preliminary_trinh_chat": preliminary,
        "fatigue_shigley": fatigue_result,
        "recommended_standard_diameter_mm": (
            fatigue_result["minimum_diameter_mm"]["recommended_standard_mm"]
            if fatigue_result is not None
            else d_prelim_std
        ),
        "warnings": warnings,
        "standards": data["metadata"]["standards"],
        "sources": data["metadata"]["sources"],
    }


# ---------------------------------------------------------------------------
# 2. ISO 898-1 / Shigley Ch. 8 Bolted Joint Solver
# ---------------------------------------------------------------------------
_JOINT_TYPE_MAP: dict[str, tuple[str, float]] = {
    "reusable": ("reusable", 0.75),
    "nonpermanent": ("reusable", 0.75),
    "non_permanent": ("reusable", 0.75),
    "removable": ("reusable", 0.75),
    "thao_lap": ("reusable", 0.75),
    "permanent": ("permanent", 0.90),
    "fixed": ("permanent", 0.90),
    "co_dinh": ("permanent", 0.90),
}


_METRIC_BOLT_RE = re.compile(r"^M(\d+(?:\.\d+)?)(?:[xX](\d+(?:\.\d+)?))?$")


def _parse_metric_coarse_bolt_size(thread_size: str, area_tbl: dict[str, Any]) -> str:
    """Strictly parse ISO metric coarse thread size (e.g. 'M12' or 'M12x1.75') and reject fine-pitch mismatches."""
    raw = thread_size.strip()
    m = _METRIC_BOLT_RE.fullmatch(raw.upper())
    if not m:
        raise ValueError(
            f"Invalid thread_size '{thread_size}'. Expected metric coarse designation like 'M8', 'M12', or 'M12x1.75'."
        )
    val = float(m.group(1))
    num_str = str(int(val)) if val.is_integer() else str(val)
    size_key = f"M{num_str}"
    if size_key not in area_tbl:
        raise ValueError(
            f"Thread size '{size_key}' is outside the ISO 898-1 coarse range M5-M36. "
            f"Supported sizes: {list(area_tbl.keys())}"
        )
    pitch_str = m.group(2)
    if pitch_str is not None:
        p_given = float(pitch_str)
        p_coarse = float(area_tbl[size_key]["pitch_mm"])
        if not math.isclose(p_given, p_coarse, rel_tol=0.0, abs_tol=1e-6):
            raise ValueError(
                f"Non-coarse / fine pitch '{raw}' is not supported by calc_bolted_joint: "
                f"ISO 898-1 coarse-pitch series for {size_key} requires pitch {p_coarse:g} mm "
                f"(At={area_tbl[size_key]['At_mm2']} mm^2); coarse tensile stress area is not substituted for fine pitch."
            )
    return size_key


def calc_bolted_joint(
    thread_size: str,
    property_class: str = "8.8",
    joint_type: str = "reusable",
    torque_coeff_k: float = 0.20,
    external_load_kn: float | None = None,
    stiffness_c: float | None = None,
    kb_kn_mm: float | None = None,
    km_kn_mm: float | None = None,
) -> dict[str, Any]:
    """Deterministic ISO 898-1 / Shigley Ch. 8 metric bolted tension joint preload, torque, and safety factor solver."""
    data = _load_p2_json("fatigue_and_fasteners.json")
    warnings: list[str] = []

    area_tbl = data["metric_coarse_tensile_stress_area"]
    size_key = _parse_metric_coarse_bolt_size(thread_size, area_tbl)
    thread_rec = area_tbl[size_key]
    d_mm = float(thread_rec["d_mm"])
    pitch_mm = float(thread_rec["pitch_mm"])
    at_mm2 = float(thread_rec["At_mm2"])

    cls_key = str(property_class).strip()
    cls_tbl = data["iso898_1_bolt_classes"]
    if cls_key not in cls_tbl:
        raise ValueError(
            f"Unsupported ISO 898-1 property class '{property_class}'. "
            f"Valid classes: {list(cls_tbl.keys())}"
        )
    cls_rec = cls_tbl[cls_key]

    # Resolve Sp, Sy, Sut (accounting for ISO 898-1:2013 Class 8.8 d<=16 vs d>16 mm bands)
    strength_band_note: str | None = None
    if "size_bands" in cls_rec:
        band = cls_rec["size_bands"][0] if d_mm <= 16.0 else cls_rec["size_bands"][1]
        sp_mpa = float(band["proof_strength_sp_mpa"])
        sy_mpa = float(band["yield_strength_sy_mpa"])
        sut_mpa = float(band["tensile_strength_sut_mpa"])
        strength_band_note = (
            f"ISO 898-1:2013 Class 8.8 band applied: {band['label']} "
            "(Note: Shigley Table 8-11 tabulates M16-M36 at 600/660/830 MPa)."
        )
    else:
        sp_mpa = float(cls_rec["proof_strength_sp_mpa"])
        sy_mpa = float(cls_rec["yield_strength_sy_mpa"])
        sut_mpa = float(cls_rec["tensile_strength_sut_mpa"])

    if d_mm < float(cls_rec["min_d_mm"]) or d_mm > float(cls_rec["max_d_mm"]):
        warnings.append(
            f"Bolt size {size_key} (d={d_mm:g} mm) is outside ISO 898-1 standard range "
            f"({cls_rec['size_range']}) for property class {cls_key}."
        )

    jt_key = _norm_token(joint_type)
    if jt_key not in _JOINT_TYPE_MAP:
        raise ValueError(
            f"Invalid joint_type '{joint_type}'. Use 'reusable' (0.75*Fp) or 'permanent' (0.90*Fp)."
        )
    jt_norm, preload_ratio = _JOINT_TYPE_MAP[jt_key]

    k_val = float(torque_coeff_k)
    if k_val <= 0.0 or k_val > 1.0:
        raise ValueError(f"torque_coeff_k must be in (0, 1.0], got {k_val}.")

    # Proof load, preload, tightening torque
    fp_kn = at_mm2 * sp_mpa / 1000.0
    fi_kn = preload_ratio * fp_kn
    sigma_i_mpa = fi_kn * 1000.0 / at_mm2
    # T = K * Fi * d  [kN * mm == N * m]
    torque_nm = k_val * fi_kn * d_mm

    # Resolve stiffness constant C if given
    resolved_c: float | None = None
    if kb_kn_mm is not None or km_kn_mm is not None:
        if kb_kn_mm is None or km_kn_mm is None:
            raise ValueError("Provide BOTH kb_kn_mm and km_kn_mm to compute joint constant C = kb/(kb+km).")
        kb = float(kb_kn_mm)
        km = float(km_kn_mm)
        if kb <= 0.0 or km <= 0.0:
            raise ValueError(f"kb_kn_mm and km_kn_mm must be > 0, got kb={kb}, km={km}.")
        resolved_c = kb / (kb + km)
    elif stiffness_c is not None:
        c_val = float(stiffness_c)
        if c_val <= 0.0 or c_val >= 1.0:
            raise ValueError(f"stiffness_c must be strictly in (0, 1), got {c_val}.")
        resolved_c = c_val

    service_analysis: dict[str, Any] | None = None
    if external_load_kn is not None:
        p_kn = float(external_load_kn)
        if p_kn < 0.0:
            raise ValueError(f"external_load_kn must be >= 0, got {p_kn}.")
        if resolved_c is None:
            raise ValueError(
                "When external_load_kn is provided, also provide stiffness_c in (0, 1) "
                "OR both kb_kn_mm and km_kn_mm."
            )
        fb_kn = fi_kn + resolved_c * p_kn
        fm_kn = fi_kn - (1.0 - resolved_c) * p_kn
        sigma_b_mpa = fb_kn * 1000.0 / at_mm2
        n_p = fp_kn / fb_kn
        n_y = (at_mm2 * sy_mpa / 1000.0) / fb_kn
        n_l = ((fp_kn - fi_kn) / (resolved_c * p_kn)) if p_kn > 0.0 else None
        n_0 = (fi_kn / (p_kn * (1.0 - resolved_c))) if p_kn > 0.0 else None

        if n_0 is not None and n_0 < 1.0:
            warnings.append(
                f"JOINT SEPARATION OCCURS: n0={n_0:.3f} < 1.0 (member clamping load Fm={fm_kn:.3f} kN <= 0); "
                "external load exceeds preload clamping capacity — entire external load transfers to the bolt!"
            )
        if n_p < 1.0:
            warnings.append(
                f"PROOF STRENGTH EXCEEDED: np={n_p:.3f} < 1.0 (bolt stress {sigma_b_mpa:.1f} MPa > Sp={sp_mpa:g} MPa)."
            )
        if n_l is not None and n_l < 1.0:
            warnings.append(
                f"OVERLOAD MARGIN EXHAUSTED: nL={n_l:.3f} < 1.0; bolt exceeds proof load under applied P={p_kn:g} kN."
            )

        service_analysis = {
            "external_load_p_kn": round(p_kn, 4),
            "stiffness_constant_c": round(resolved_c, 6),
            "member_load_fraction_1_minus_c": round(1.0 - resolved_c, 6),
            "bolt_load_fb_kn": round(fb_kn, 4),
            "member_clamping_load_fm_kn": round(fm_kn, 4),
            "bolt_stress_sigma_b_mpa": round(sigma_b_mpa, 3),
            "proof_factor_np": round(n_p, 4),
            "yield_factor_ny": round(n_y, 4),
            "load_factor_nL": round(n_l, 4) if n_l is not None else None,
            "separation_factor_n0": round(n_0, 4) if n_0 is not None else None,
            "joint_remains_clamped": bool(n_0 is None or n_0 >= 1.0),
            "passes_proof_and_separation": bool(n_p >= 1.0 and (n_0 is None or n_0 >= 1.0)),
        }

    return {
        "thread_size": size_key,
        "nominal_diameter_d_mm": d_mm,
        "pitch_mm": pitch_mm,
        "tensile_stress_area_at_mm2": at_mm2,
        "property_class": cls_key,
        "material": cls_rec["material"],
        "strengths_mpa": {
            "proof_sp": sp_mpa,
            "yield_sy": sy_mpa,
            "tensile_sut": sut_mpa,
            "band_note": strength_band_note,
        },
        "preload": {
            "joint_type": jt_norm,
            "preload_ratio_of_fp": preload_ratio,
            "proof_load_fp_kn": round(fp_kn, 4),
            "preload_fi_kn": round(fi_kn, 4),
            "preload_stress_sigma_i_mpa": round(sigma_i_mpa, 3),
            "torque_coeff_k": k_val,
            "tightening_torque_nm": round(torque_nm, 3),
        },
        "service_load_analysis": service_analysis,
        "warnings": warnings,
        "standards": ["ISO 898-1:2013", "ISO 261:1998", "TCVN 1916:1995"],
        "source": "Shigley Ch. 8 Tables 8-1, 8-11, 8-15 & Eqs. (8-24..8-32); ISO 898-1:2013",
    }


# ---------------------------------------------------------------------------
# 3. Rolling Bearing Rating Life & Required C Solver (ISO 281 / Shigley Ch. 11)
# ---------------------------------------------------------------------------
_BEARING_TYPE_MAP: dict[str, str] = {
    "ball": "ball",
    "o_bi": "ball",
    "ổ_bi": "ball",
    "deep_groove": "ball",
    "angular_contact": "ball",
    "roller": "roller",
    "o_dua": "roller",
    "ổ_đũa": "roller",
    "cylindrical_roller": "roller",
    "tapered_roller": "roller",
    "spherical_roller": "roller",
    "needle": "roller",
}


def _resolve_iso281_a1(reliability_pct: float, table: list[dict[str, float]]) -> tuple[float, bool]:
    """Resolve ISO 281:2007 Table 1 reliability life factor a1 (exact table match or ISO 281:2007 continuous formula)."""
    if reliability_pct < 90.0 or reliability_pct > 99.95:
        raise ValueError(
            f"reliability_pct must be in [90.0, 99.95]% per ISO 281:2007 Table 1, got {reliability_pct}."
        )
    for row in table:
        if math.isclose(row["reliability_pct"], reliability_pct, rel_tol=0.0, abs_tol=1e-6):
            return float(row["a1"]), True
    # Exact ISO 281:2007 formula: a1 = 0.95 * (ln(100/R) / ln(100/90))^(2/3) + 0.05
    a1_val = 0.95 * ((math.log(100.0 / reliability_pct) / math.log(100.0 / 90.0)) ** (2.0 / 3.0)) + 0.05
    return a1_val, False


def calc_bearing_life(
    bearing_type: str = "ball",
    radial_load_kn: float = 0.0,
    axial_load_kn: float = 0.0,
    speed_rpm: float = 1000.0,
    X: float = 1.0,
    Y: float = 0.0,
    V: float = 1.0,
    kt: float = 1.0,
    kd: float = 1.0,
    reliability_pct: float = 90.0,
    dynamic_rating_c_kn: float | None = None,
    target_life_hours: float | None = None,
) -> dict[str, Any]:
    """Deterministic ISO 281 / Shigley Ch. 11 / Trinh Chat T1 Ch. 11 rolling bearing life & capacity solver."""
    data = _load_p2_json("bearings_and_belts.json")["rolling_bearings"]
    warnings: list[str] = []

    bt_key = _norm_token(bearing_type)
    if bt_key not in _BEARING_TYPE_MAP:
        raise ValueError(f"Invalid bearing_type '{bearing_type}'. Use 'ball' (p=3) or 'roller' (p=10/3).")
    bt = _BEARING_TYPE_MAP[bt_key]
    p_exp = float(data["life_exponents"][bt])

    fr = float(radial_load_kn)
    fa = float(axial_load_kn)
    n_rpm = float(speed_rpm)
    x_fac = float(X)
    y_fac = float(Y)
    v_fac = float(V)
    kt_fac = float(kt)
    kd_fac = float(kd)

    if fr < 0.0 or fa < 0.0:
        raise ValueError(f"radial_load_kn and axial_load_kn must be >= 0, got Fr={fr}, Fa={fa}.")
    if n_rpm <= 0.0:
        raise ValueError(f"speed_rpm must be > 0, got {n_rpm}.")
    if x_fac < 0.0 or y_fac < 0.0:
        raise ValueError(f"Load factors X and Y must be >= 0, got X={x_fac}, Y={y_fac}.")
    if v_fac <= 0.0 or kt_fac <= 0.0 or kd_fac <= 0.0:
        raise ValueError(f"Factors V, kt, kd must be > 0, got V={v_fac}, kt={kt_fac}, kd={kd_fac}.")
    if dynamic_rating_c_kn is None and target_life_hours is None:
        raise ValueError(
            "Provide dynamic_rating_c_kn (to compute life L10/L10h) and/or target_life_hours (to compute required C_req)."
        )
    if dynamic_rating_c_kn is not None and float(dynamic_rating_c_kn) <= 0.0:
        raise ValueError(f"dynamic_rating_c_kn must be > 0, got {dynamic_rating_c_kn}.")
    if target_life_hours is not None and float(target_life_hours) <= 0.0:
        raise ValueError(f"target_life_hours must be > 0, got {target_life_hours}.")

    q_kn = (x_fac * v_fac * fr + y_fac * fa) * kt_fac * kd_fac
    if q_kn <= 0.0:
        raise ValueError(
            f"Equivalent dynamic load Q = (X*V*Fr + Y*Fa)*kt*kd must be > 0, got {q_kn:.6f} kN."
        )

    a1, a1_exact = _resolve_iso281_a1(float(reliability_pct), data["iso281_reliability_a1"])
    if not a1_exact:
        warnings.append(
            f"Reliability {reliability_pct}% computed via ISO 281:2007 continuous formula (a1={a1:.4f})."
        )
    if n_rpm < 10.0:
        warnings.append(
            f"Low speed n={n_rpm:g} rpm (< 10 rpm): per Trinh Chat T1 Sec. 11.3.1, also verify static load rating C0."
        )
    if not (math.isclose(v_fac, 1.0, abs_tol=1e-6) or math.isclose(v_fac, 1.2, abs_tol=1e-6)):
        warnings.append(
            f"Unusual rotation factor V={v_fac:g} (standard values: 1.0 inner ring rotating, 1.2 outer ring rotating)."
        )

    life_res: dict[str, Any] | None = None
    if dynamic_rating_c_kn is not None:
        c_kn = float(dynamic_rating_c_kn)
        l10_mrev = (c_kn / q_kn) ** p_exp
        l10h = (1e6 * l10_mrev) / (60.0 * n_rpm)
        lna_mrev = a1 * l10_mrev
        lnah = a1 * l10h
        life_res = {
            "dynamic_rating_c_kn": round(c_kn, 4),
            "L10_million_revs": round(l10_mrev, 4),
            "L10h_hours": round(l10h, 2),
            "Lna_million_revs": round(lna_mrev, 4),
            "Lnah_hours": round(lnah, 2),
        }

    req_res: dict[str, Any] | None = None
    if target_life_hours is not None:
        lh_tgt = float(target_life_hours)
        l_tgt_mrev = (60.0 * n_rpm * lh_tgt) / 1e6
        l10_req_mrev = l_tgt_mrev / a1
        c_req_kn = q_kn * (l10_req_mrev ** (1.0 / p_exp))
        req_res = {
            "target_life_hours": round(lh_tgt, 2),
            "target_life_million_revs": round(l_tgt_mrev, 4),
            "required_L10_million_revs": round(l10_req_mrev, 4),
            "required_dynamic_rating_c_kn": round(c_req_kn, 4),
        }

    margin_res: dict[str, Any] | None = None
    if life_res is not None and req_res is not None:
        passes = life_res["Lnah_hours"] >= req_res["target_life_hours"]
        life_ratio = life_res["Lnah_hours"] / req_res["target_life_hours"]
        cap_ratio = float(dynamic_rating_c_kn) / req_res["required_dynamic_rating_c_kn"]  # type: ignore[arg-type]
        if not passes:
            warnings.append(
                f"BEARING UNDER-RATED: adjusted life Lnah={life_res['Lnah_hours']:.1f} h < target "
                f"{req_res['target_life_hours']:.1f} h (need C >= {req_res['required_dynamic_rating_c_kn']:.2f} kN)."
            )
        margin_res = {
            "passes_target_life": passes,
            "life_margin_ratio": round(life_ratio, 4),
            "capacity_margin_ratio": round(cap_ratio, 4),
        }

    return {
        "bearing_type": bt,
        "life_exponent_p": round(p_exp, 6),
        "speed_rpm": n_rpm,
        "loads": {
            "radial_fr_kn": fr,
            "axial_fa_kn": fa,
            "X": x_fac,
            "Y": y_fac,
            "V": v_fac,
            "kt": kt_fac,
            "kd": kd_fac,
            "equivalent_dynamic_load_q_kn": round(q_kn, 4),
        },
        "reliability": {
            "reliability_pct": float(reliability_pct),
            "iso281_factor_a1": round(a1, 4),
        },
        "rating_life": life_res,
        "required_capacity": req_res,
        "verification": margin_res,
        "warnings": warnings,
        "standards": ["ISO 281:2007", "TCVN 1484:1985"],
        "source": "ISO 281:2007 Table 1; Shigley Ch. 11 Sec. 11-3..11-6; Trinh Chat T1 Ch. 11 Eqs. (11.1..11.3)",
    }


# ---------------------------------------------------------------------------
# 4. Cylindrical Spur & Helical Gear Geometry & Mesh Forces (ISO 54 / TCVN 2257)
# ---------------------------------------------------------------------------
def _involute(rad: float) -> float:
    return math.tan(rad) - rad


def _inv_involute(target_inv: float, guess_rad: float) -> float:
    """Invert inv(alpha) = tan(alpha) - alpha via Newton-Raphson."""
    a = max(guess_rad, 0.05)
    for _ in range(30):
        t = math.tan(a)
        f = t - a - target_inv
        if abs(f) < 1e-13:
            break
        df = t * t
        a -= f / df
        a = min(max(a, 1e-5), math.pi / 2.0 - 1e-4)
    return a


def calc_gear_geometry_forces(
    module_n_mm: float,
    z1: int,
    z2: int,
    helix_angle_deg: float = 0.0,
    pressure_angle_deg: float = 20.0,
    face_width_mm: float | None = None,
    torque1_nm: float | None = None,
    power_kw: float | None = None,
    speed1_rpm: float | None = None,
    x1: float = 0.0,
    x2: float = 0.0,
) -> dict[str, Any]:
    """Deterministic cylindrical spur/helical gear geometry, ISO 54 module check, contact ratios & mesh forces."""
    data = _load_p2_json("gear_modules_and_design.json")
    warnings: list[str] = []

    mn = float(module_n_mm)
    if mn <= 0.0:
        raise ValueError(f"module_n_mm must be > 0, got {mn}.")
    if not isinstance(z1, int) or not isinstance(z2, int) or isinstance(z1, bool) or isinstance(z2, bool):
        raise TypeError(f"Tooth counts z1 and z2 must be integers, got z1={z1}, z2={z2}.")
    if z1 < 6 or z2 < 6:
        raise ValueError(f"Tooth counts z1 and z2 must be >= 6, got z1={z1}, z2={z2}.")

    beta_deg = float(helix_angle_deg)
    if beta_deg < 0.0 or beta_deg >= 45.0:
        raise ValueError(f"helix_angle_deg must be in [0, 45), got {beta_deg}.")
    alpha_n_deg = float(pressure_angle_deg)
    if alpha_n_deg < 10.0 or alpha_n_deg > 30.0:
        raise ValueError(f"pressure_angle_deg must be in [10, 30], got {alpha_n_deg}.")
    if face_width_mm is not None and float(face_width_mm) <= 0.0:
        raise ValueError(f"face_width_mm must be > 0, got {face_width_mm}.")

    # ISO 54 / TCVN 2257 module check
    s1: list[float] = [float(m) for m in data["standard_modules_mm"]["series_1_preferred"]]
    s2: list[float] = [float(m) for m in data["standard_modules_mm"]["series_2_secondary"]]
    if any(math.isclose(mn, m, rel_tol=0.0, abs_tol=1e-6) for m in s1):
        mod_status = "series_1_preferred"
    elif any(math.isclose(mn, m, rel_tol=0.0, abs_tol=1e-6) for m in s2):
        mod_status = "series_2_secondary"
        warnings.append(
            f"Module mn={mn:g} mm is ISO 54 / TCVN 2257 Series 2 (secondary); Series 1 preferred modules are recommended."
        )
    else:
        mod_status = "non_standard"
        nearest_s1 = min(s1, key=lambda m: abs(m - mn))
        warnings.append(
            f"NON-STANDARD MODULE: mn={mn:g} mm is not in ISO 54 / TCVN 2257 Series 1 or 2 "
            f"(nearest Series 1 module: {nearest_s1:g} mm)."
        )

    gear_type = "spur" if math.isclose(beta_deg, 0.0, abs_tol=1e-9) else "helical"
    beta = math.radians(beta_deg)
    alpha_n = math.radians(alpha_n_deg)
    cos_b = math.cos(beta)

    mt = mn / cos_b
    alpha_t = math.atan(math.tan(alpha_n) / cos_b)
    alpha_t_deg = math.degrees(alpha_t)

    d1 = mt * z1
    d2 = mt * z2
    a_std = 0.5 * (d1 + d2)
    db1 = d1 * math.cos(alpha_t)
    db2 = d2 * math.cos(alpha_t)

    # Profile shift & working pressure angle alpha_tw
    rack = data["basic_rack_iso53"]
    ha_star = float(rack["addendum_coeff_ha_star"])
    c_star = float(rack["bottom_clearance_coeff_c_star"])
    xt = float(x1) + float(x2)
    zt = z1 + z2

    if abs(xt) < 1e-12:
        alpha_tw = alpha_t
        aw = a_std
        y_shift = 0.0
        delta_y = 0.0
        dw1 = d1
        dw2 = d2
    else:
        inv_atw = _involute(alpha_t) + 2.0 * xt * math.tan(alpha_n) / zt
        if inv_atw <= 0.0:
            raise ValueError(
                f"Negative profile shift sum x1+x2={xt} produces invalid working pressure angle (inv(alpha_tw) <= 0)."
            )
        alpha_tw = _inv_involute(inv_atw, alpha_t)
        aw = a_std * math.cos(alpha_t) / math.cos(alpha_tw)
        y_shift = (aw - a_std) / mn
        delta_y = xt - y_shift
        dw1 = 2.0 * aw * z1 / zt
        dw2 = 2.0 * aw * z2 / zt

    da1 = d1 + 2.0 * (ha_star + float(x1) - delta_y) * mn
    da2 = d2 + 2.0 * (ha_star + float(x2) - delta_y) * mn
    df1 = d1 - 2.0 * (ha_star + c_star - float(x1)) * mn
    df2 = d2 - 2.0 * (ha_star + c_star - float(x2)) * mn

    # Contact ratios (Trinh Chat T1 Eqs. 6.37 & 6.38a)
    if da1 <= db1 or da2 <= db2:
        raise ValueError("Invalid gear geometry: tip diameter da <= base diameter db.")
    eps_alpha = (
        math.sqrt(da1 ** 2 - db1 ** 2)
        + math.sqrt(da2 ** 2 - db2 ** 2)
        - 2.0 * aw * math.sin(alpha_tw)
    ) / (2.0 * math.pi * mt * math.cos(alpha_t))

    eps_beta: float | None = None
    eps_total: float | None = None
    if face_width_mm is not None:
        bw = float(face_width_mm)
        eps_beta = (bw * math.sin(beta)) / (math.pi * mn)
        eps_total = eps_alpha + eps_beta
        if gear_type == "helical" and eps_beta < 1.0:
            warnings.append(
                f"Helical overlap ratio epsilon_beta={eps_beta:.3f} < 1.0; increase face_width_mm or helix_angle_deg for continuous helical overlap."
            )

    if eps_alpha < float(rack["min_contact_ratio_recommended"]):
        warnings.append(
            f"Transverse contact ratio epsilon_alpha={eps_alpha:.3f} < 1.2 recommended minimum (Trinh Chat T1 p.103)."
        )

    # Undercut check
    z_min_no_undercut = (2.0 * ha_star * (cos_b ** 3)) / (math.sin(alpha_t) ** 2)
    if z1 < z_min_no_undercut and float(x1) <= 0.0:
        warnings.append(
            f"Pinion tooth count z1={z1} < z_min={z_min_no_undercut:.1f} (unshifted): risk of root undercut — apply positive shift x1 > 0."
        )
    if gear_type == "helical" and not (8.0 <= beta_deg <= 20.0):
        warnings.append(
            f"Helix angle beta={beta_deg:g} deg is outside single-helical recommended range 8..20 deg (Trinh Chat T1 p.102; 30..40 deg for herringbone)."
        )

    # Torque, forces, velocity & P1 TCVN 1067 accuracy recommendation
    resolved_t1_nm: float | None = None
    if torque1_nm is not None:
        if float(torque1_nm) <= 0.0:
            raise ValueError(f"torque1_nm must be > 0, got {torque1_nm}.")
        resolved_t1_nm = float(torque1_nm)
    elif power_kw is not None or speed1_rpm is not None:
        if power_kw is not None and speed1_rpm is not None:
            if float(power_kw) <= 0.0:
                raise ValueError(f"power_kw must be > 0, got {power_kw}.")
            if float(speed1_rpm) <= 0.0:
                raise ValueError(f"speed1_rpm must be > 0, got {speed1_rpm}.")
            resolved_t1_nm = _POWER_TORQUE_CONST * float(power_kw) / float(speed1_rpm)
        elif power_kw is not None and speed1_rpm is None:
            raise ValueError("Provide speed1_rpm along with power_kw to compute torque and mesh forces.")

    if speed1_rpm is not None and float(speed1_rpm) <= 0.0:
        raise ValueError(f"speed1_rpm must be > 0, got {speed1_rpm}.")

    # Working helix angle beta_w on operating pitch cylinder: tan(beta_w) = (aw/a)*tan(beta)
    beta_w = math.atan((aw / a_std) * math.tan(beta))

    forces_res: dict[str, Any] | None = None
    if resolved_t1_nm is not None:
        ft_n = (2.0 * resolved_t1_nm * 1000.0) / dw1
        fr_n = ft_n * math.tan(alpha_tw)
        fa_n = ft_n * math.tan(beta_w)
        fn_n = math.sqrt(ft_n ** 2 + fr_n ** 2 + fa_n ** 2)
        forces_res = {
            "torque1_nm": round(resolved_t1_nm, 4),
            "tangential_ft_n": round(ft_n, 2),
            "radial_fr_n": round(fr_n, 2),
            "axial_fa_n": round(fa_n, 2),
            "normal_fn_n": round(fn_n, 2),
            "formula_note": "Ft = 2*T1_Nmm/dw1, Fr = Ft*tan(alpha_tw), Fa = Ft*tan(beta_w) [tan(beta_w) = (aw/a)*tan(beta)]",
        }

    vel_ms: float | None = None
    tcvn1067_rec: dict[str, Any] | None = None
    if speed1_rpm is not None:
        vel_ms = (math.pi * dw1 * float(speed1_rpm)) / 60000.0
        p1_acc = _lookup_gear_accuracy(peripheral_velocity_ms=vel_ms, gear_type=gear_type)
        tcvn1067_rec = p1_acc["velocity_recommendation"]

    return {
        "gear_type": gear_type,
        "module_n_mm": mn,
        "module_iso54_status": mod_status,
        "module_t_mm": round(mt, 6),
        "z1": z1,
        "z2": z2,
        "actual_ratio_u": round(z2 / z1, 6),
        "angles_deg": {
            "helix_beta": beta_deg,
            "working_helix_beta_w": round(math.degrees(beta_w), 4),
            "normal_pressure_alpha_n": alpha_n_deg,
            "transverse_pressure_alpha_t": round(alpha_t_deg, 4),
            "working_pressure_alpha_tw": round(math.degrees(alpha_tw), 4),
        },
        "profile_shift": {
            "x1": float(x1),
            "x2": float(x2),
            "x_sum": round(xt, 6),
            "center_distance_coeff_y": round(y_shift, 6),
            "tip_shortening_delta_y": round(delta_y, 6),
        },
        "geometry_mm": {
            "reference_center_distance_a": round(a_std, 4),
            "working_center_distance_aw": round(aw, 4),
            "d1": round(d1, 4),
            "d2": round(d2, 4),
            "dw1": round(dw1, 4),
            "dw2": round(dw2, 4),
            "da1": round(da1, 4),
            "da2": round(da2, 4),
            "df1": round(df1, 4),
            "df2": round(df2, 4),
            "db1": round(db1, 4),
            "db2": round(db2, 4),
            "face_width_mm": float(face_width_mm) if face_width_mm is not None else None,
        },
        "contact_ratios": {
            "epsilon_alpha": round(eps_alpha, 4),
            "epsilon_beta": round(eps_beta, 4) if eps_beta is not None else None,
            "epsilon_total": round(eps_total, 4) if eps_total is not None else None,
            "z_min_no_undercut": round(z_min_no_undercut, 2),
        },
        "mesh_forces": forces_res,
        "pitch_line_velocity_ms": round(vel_ms, 4) if vel_ms is not None else None,
        "tcvn1067_accuracy_recommendation": tcvn1067_rec,
        "warnings": warnings,
        "standards": data["metadata"]["standards"],
        "sources": data["metadata"]["sources"],
    }


# ---------------------------------------------------------------------------
# 5. Classical V-Belt Drive Geometry & Validation (Trinh Chat T1 Ch. 4 / ISO 4184)
# ---------------------------------------------------------------------------
def _resolve_vbelt_profile(profile: str, profiles: dict[str, Any]) -> dict[str, Any]:
    raw = profile.strip().upper()
    for rec in profiles.values():
        if raw in [a.upper() for a in rec["aliases"]]:
            return rec
    raise ValueError(
        f"Unknown V-belt profile '{profile}'. Valid classical profiles: Z (or O), A, B, C, D, E."
    )


def calc_vbelt_drive(
    profile: str,
    d1_mm: float,
    ratio: float | None = None,
    d2_mm: float | None = None,
    speed1_rpm: float = 1450.0,
    power_kw: float | None = None,
    slip_factor: float = 0.015,
    target_center_distance_mm: float | None = None,
) -> dict[str, Any]:
    """Deterministic classical V-belt drive geometry, standard snapping, center distance & wrap angle solver."""
    data = _load_p2_json("bearings_and_belts.json")["vbelt_classical"]
    warnings: list[str] = []

    prof = _resolve_vbelt_profile(profile, data["profiles"])
    d1 = float(d1_mm)
    n1 = float(speed1_rpm)
    eps = float(slip_factor)

    if d1 <= 0.0:
        raise ValueError(f"d1_mm must be > 0, got {d1}.")
    if n1 <= 0.0:
        raise ValueError(f"speed1_rpm must be > 0, got {n1}.")
    if eps < 0.0 or eps >= 0.1:
        raise ValueError(f"slip_factor must be in [0, 0.1), got {eps}.")
    if ratio is None and d2_mm is None:
        raise ValueError("Provide either ratio (e.g. 3.0) or d2_mm.")
    if ratio is not None and float(ratio) <= 0.0:
        raise ValueError(f"ratio must be > 0, got {ratio}.")
    if d2_mm is not None and float(d2_mm) <= 0.0:
        raise ValueError(f"d2_mm must be > 0, got {d2_mm}.")
    if power_kw is not None and float(power_kw) <= 0.0:
        raise ValueError(f"power_kw must be > 0, got {power_kw}.")

    if d1 < float(prof["d1_min_mm"]):
        warnings.append(
            f"BELT FATIGUE RISK: d1={d1:g} mm < d1_min={prof['d1_min_mm']:g} mm for classical profile "
            f"{prof['iso_code']} (GOST {prof['gost_code']}); recommended range is {prof['d1_recommended_mm']} mm."
        )
    elif d1 < float(prof["d1_recommended_mm"][0]):
        warnings.append(
            f"d1={d1:g} mm is below recommended minimum {prof['d1_recommended_mm'][0]:g} mm for profile {prof['iso_code']}."
        )

    std_pulleys: list[float] = [float(x) for x in data["standard_pulley_diameters_mm"]]
    if d2_mm is not None:
        d2 = float(d2_mm)
        d2_theo = d2
        u_target = d2 / (d1 * (1.0 - eps))
        u_actual = u_target
        u_err_pct = 0.0
    else:
        assert ratio is not None
        u_target = float(ratio)
        d2_theo = d1 * u_target * (1.0 - eps)
        d2 = min(std_pulleys, key=lambda x: abs(x - d2_theo))
        u_actual = d2 / (d1 * (1.0 - eps))
        u_err_pct = 100.0 * (u_actual - u_target) / u_target
        if abs(u_err_pct) > 4.0:
            warnings.append(
                f"Actual ratio u={u_actual:.3f} deviates by {u_err_pct:+.2f}% from target {u_target:g} (> 4% Trinh Chat T1 p.60 limit)."
            )

    # Belt velocity v = pi * d1 * n1 / 60000 (m/s)
    v_ms = (math.pi * d1 * n1) / 60000.0
    if v_ms > float(prof["v_max_ms"]):
        warnings.append(
            f"EXCESSIVE BELT VELOCITY: v={v_ms:.2f} m/s exceeds classical V-belt v_max={prof['v_max_ms']:g} m/s; "
            "reduce d1 or switch to narrow V-belt (<= 40 m/s)."
        )
    elif v_ms > float(prof["v_recommended_max_ms"]):
        warnings.append(
            f"High belt velocity v={v_ms:.2f} m/s > recommended 25 m/s for classical V-belts (Trinh Chat T1 p.60)."
        )

    # Center distance bounds (Eq. 4.14)
    h_mm = float(prof["h_mm"])
    a_min_bound = 0.55 * (d1 + d2) + h_mm
    a_max_bound = 2.0 * (d1 + d2)

    if target_center_distance_mm is not None:
        a_sb = float(target_center_distance_mm)
        if a_sb <= 0.5 * (d1 + d2):
            raise ValueError(
                f"target_center_distance_mm ({a_sb} mm) must exceed 0.5*(d1+d2)={0.5*(d1+d2):.2f} mm to prevent pulley collision."
            )
    else:
        t414 = data["preliminary_center_distance_ratio_table_4_14"]
        u_eff_ratio = max(d2 / d1, d1 / d2)
        ratio_a_d2 = _interp_linear(
            u_eff_ratio,
            [row["u"] for row in t414],
            [row["a_over_d2"] for row in t414],
        )
        a_sb = max(ratio_a_d2 * max(d1, d2), a_min_bound)

    # Theoretical length L (Eq. 4.4)
    delta = 0.5 * abs(d2 - d1)
    l_theo = 2.0 * a_sb + 0.5 * math.pi * (d1 + d2) + ((d2 - d1) ** 2) / (4.0 * a_sb)

    # Snap to nearest physically feasible standard pitch length in ISO 4184 series:
    # must have real discriminant (lambda^2 > 8*delta^2) AND no pulley collision (a_exact > 0.5*(d1+d2))
    std_lengths: list[float] = [float(x) for x in data["standard_pitch_lengths_mm"]]
    min_clearance_a = 0.5 * (d1 + d2)
    feasible_lengths: list[float] = []
    for cand_l in std_lengths:
        cand_lam = cand_l - 0.5 * math.pi * (d1 + d2)
        cand_disc = (cand_lam ** 2) - 8.0 * (delta ** 2)
        if cand_lam > 0.0 and cand_disc > 0.0:
            cand_a = 0.25 * (cand_lam + math.sqrt(cand_disc))
            if cand_a > min_clearance_a:
                feasible_lengths.append(cand_l)
    if not feasible_lengths:
        raise ValueError(
            f"No standard ISO 4184 pitch length (<= {std_lengths[-1]:g} mm) provides physical pulley clearance "
            f"a > 0.5*(d1+d2) = {min_clearance_a:.2f} mm for d1={d1:g} mm, d2={d2:g} mm."
        )
    l_std = min(feasible_lengths, key=lambda L: abs(L - l_theo))

    l_lo, l_hi = prof["L_range_mm"]
    if l_std < float(l_lo) or l_std > float(l_hi):
        warnings.append(
            f"Standard length L={l_std:g} mm is outside Trinh Chat T1 Table 4.13 typical range "
            f"[{l_lo:g}, {l_hi:g}] mm for profile {prof['iso_code']}."
        )

    # Exact recalculated center distance (Eq. 4.6)
    lam = l_std - 0.5 * math.pi * (d1 + d2)
    a_exact = 0.25 * (lam + math.sqrt(lam ** 2 - 8.0 * (delta ** 2)))

    if a_exact < a_min_bound:
        warnings.append(
            f"Center distance a={a_exact:.1f} mm < recommended minimum 0.55*(d1+d2)+h = {a_min_bound:.1f} mm."
        )
    elif a_exact > a_max_bound:
        warnings.append(
            f"Center distance a={a_exact:.1f} mm > recommended maximum 2*(d1+d2) = {a_max_bound:.1f} mm."
        )

    # Wrap angle alpha1 on smaller pulley
    sin_arg = abs(d2 - d1) / (2.0 * a_exact)
    if sin_arg >= 1.0:
        raise ValueError("Pulley geometry invalid: |d2 - d1| >= 2*a.")
    alpha1_deg = 180.0 - 2.0 * math.degrees(math.asin(sin_arg))
    alpha1_approx_deg = 180.0 - 57.0 * abs(d2 - d1) / a_exact

    if alpha1_deg < float(data["min_wrap_angle_deg"]):
        warnings.append(
            f"WRAP ANGLE TOO SMALL: alpha1={alpha1_deg:.2f} deg < 120 deg minimum (Trinh Chat T1 Sec. 4.2.2); "
            "increase center distance a or reduce transmission ratio."
        )

    # Belt flexing frequency i = v / L_m (Eq. 4.15)
    flex_freq_hz = v_ms / (l_std / 1000.0)
    if flex_freq_hz > float(data["max_flex_frequency_hz"]):
        warnings.append(
            f"Belt flex frequency i={flex_freq_hz:.2f} s^-1 > i_max=10 s^-1 (Eq. 4.15); increase belt length L or reduce speed."
        )

    ft_n: float | None = None
    if power_kw is not None:
        ft_n = 1000.0 * float(power_kw) / v_ms

    return {
        "profile": {
            "iso_code": prof["iso_code"],
            "gost_code": prof["gost_code"],
            "b_p_mm": prof["b_p_mm"],
            "b_0_mm": prof["b_0_mm"],
            "h_mm": prof["h_mm"],
            "y_0_mm": prof["y_0_mm"],
            "area_mm2": prof["A_mm2"],
            "d1_min_mm": prof["d1_min_mm"],
            "d1_recommended_mm": prof["d1_recommended_mm"],
            "v_max_ms": prof["v_max_ms"],
        },
        "pulleys": {
            "d1_mm": round(d1, 2),
            "d2_theoretical_mm": round(d2_theo, 2),
            "d2_standard_mm": round(d2, 2),
            "speed1_rpm": n1,
            "speed2_rpm": round(n1 / u_actual, 2),
            "slip_factor": eps,
            "target_ratio": round(u_target, 4),
            "actual_ratio": round(u_actual, 4),
            "ratio_error_pct": round(u_err_pct, 3),
        },
        "kinematics_and_geometry": {
            "belt_velocity_ms": round(v_ms, 4),
            "preliminary_center_distance_mm": round(a_sb, 2),
            "theoretical_length_mm": round(l_theo, 2),
            "standard_pitch_length_mm": round(l_std, 1),
            "exact_center_distance_mm": round(a_exact, 2),
            "center_distance_bounds_mm": [round(a_min_bound, 2), round(a_max_bound, 2)],
            "wrap_angle_alpha1_deg": round(alpha1_deg, 2),
            "wrap_angle_approx_deg": round(alpha1_approx_deg, 2),
            "flex_frequency_hz": round(flex_freq_hz, 3),
            "circumferential_force_ft_n": round(ft_n, 2) if ft_n is not None else None,
        },
        "checks": {
            "d1_meets_minimum": d1 >= float(prof["d1_min_mm"]),
            "velocity_within_max": v_ms <= float(prof["v_max_ms"]),
            "wrap_angle_meets_120_deg": alpha1_deg >= float(data["min_wrap_angle_deg"]),
            "flex_frequency_within_10_hz": flex_freq_hz <= float(data["max_flex_frequency_hz"]),
            "center_distance_within_bounds": a_min_bound <= a_exact <= a_max_bound,
        },
        "warnings": warnings,
        "standards": ["ISO 4184:1992", "TCVN 2332:1978", "GOST 1284.1-80"],
        "source": "Trinh Chat T1 Ch. 4 Tables 4.13, 4.14, 4.21 & Eqs. (4.4..4.9, 4.14..4.15); ISO 4184",
    }


__all__ = [
    "calc_bearing_life",
    "calc_bolted_joint",
    "calc_gear_geometry_forces",
    "calc_shaft_design",
    "calc_vbelt_drive",
]
