"""Deterministic Stage 2 (P1) mechanical handbook solvers.

Synthesized and cross-verified from:
- Trinh Chat & Le Van Uyen, Tinh toan thiet ke he dan dong co khi (Tap 2), NXB Giao duc
- Ninh Duc Ton, So tay dung sai lap ghep, NXB Giao duc (2005)
- TCVN 2244-2245:1999 (ISO 286-1/2:2010), TCVN 2324:1978 (ISO 14:1982), TCVN 1067:1984 (ISO 1328-1:2013)

Covers:
1. lookup_machine_joint_fit   — Standard gearbox & machine element joint fits + live ISO 286 limits
2. lookup_spline_fit          — Straight-sided splines (TCVN 2324 / ISO 14) + live ISO 286 limits
3. lookup_gear_accuracy       — Cylindrical gear accuracy grades, notation decode & tolerances (TCVN 1067 / ISO 1328-1)
4. calc_gearbox_housing_dims  — Cast iron gearbox housing structural sizing (Trinh Chat T2 Bang 18-1..18-7)
"""

from __future__ import annotations

import json
import math
import re
from functools import lru_cache
from importlib import resources
from typing import Any

from mech_standards.iso286 import (
    lookup_fit as _iso286_lookup_fit,
)
from mech_standards.iso286 import (
    lookup_tolerance_zone as _iso286_lookup_zone,
)


@lru_cache(maxsize=4)
def _load_p1_json(filename: str) -> dict[str, Any]:
    text = (
        resources.files("mech_standards.data")
        .joinpath(filename)
        .read_text(encoding="utf-8")
    )
    return json.loads(text)


def _norm_token(val: str) -> str:
    return re.sub(r"[\s\-/]+", "_", val.strip().lower())


# ---------------------------------------------------------------------------
# 1. Machine & Gearbox Joint Fit Lookup (Trinh Chat T2 Ch. 20 + Ninh Duc Ton)
# ---------------------------------------------------------------------------
_LOAD_CONDITION_MAP: dict[str, str] = {
    "light": "light",
    "static": "light",
    "low": "light",
    "frequent_disassembly": "light",
    "through_cap": "light",
    "blind_cap": "light",
    "nhe": "light",
    "normal": "normal",
    "medium": "normal",
    "standard": "normal",
    "binh_thuong": "normal",
    "heavy": "heavy",
    "impact": "heavy",
    "shock": "heavy",
    "high": "heavy",
    "precision": "heavy",
    "nang": "heavy",
}


def lookup_machine_joint_fit(
    joint_type: str,
    nominal_mm: float,
    load_condition: str = "normal",
) -> dict[str, Any]:
    """Resolve standard machine/gearbox joint fit recommendations with live ISO 286 um limits."""
    if not joint_type or not joint_type.strip():
        raise ValueError("joint_type must not be empty.")
    nom = float(nominal_mm)
    if nom <= 0.0 or nom > 3150.0:
        raise ValueError(f"nominal_mm must be in (0, 3150] mm, got {nom}.")

    lc_key = _norm_token(load_condition)
    if lc_key not in _LOAD_CONDITION_MAP:
        raise ValueError(
            f"Invalid load_condition '{load_condition}'. Use 'light', 'normal', or 'heavy'."
        )
    lc = _LOAD_CONDITION_MAP[lc_key]

    data = _load_p1_json("reducer_and_machine_fits.json")
    joints: dict[str, Any] = data["machine_joint_fits"]

    jt_key = _norm_token(joint_type)
    matched: dict[str, Any] | None = joints.get(jt_key)
    if matched is None:
        for spec in joints.values():
            if jt_key in {_norm_token(a) for a in spec.get("aliases", [])}:
                matched = spec
                break
    if matched is None:
        valid = ", ".join(sorted(joints.keys()))
        raise ValueError(f"Unknown joint_type '{joint_type}'. Valid joint types: {valid}")

    cond = matched["load_conditions"][lc]
    fit_str = cond["fit"]
    fit_result = _iso286_lookup_fit(nom, fit_str)

    warnings: list[str] = []
    if nom > 500.0:
        warnings.append(
            f"nominal_mm={nom} mm exceeds Trinh Chat T2 Table 20-2/20-3 typical range (<= 500 mm); "
            "ISO 286-1 limits computed up to 3150 mm."
        )
    if matched.get("cross_link_tool"):
        warnings.append(
            "Rolling bearing rings have negative ISO 492 tolerances rather than standard H/h zones — "
            f"also call `{matched['cross_link_tool']}` for exact bearing load-type selection."
        )

    return {
        "joint_type": matched["joint_type"],
        "name_vi": matched["name_vi"],
        "name_en": matched["name_en"],
        "nominal_mm": nom,
        "load_condition": lc,
        "recommended_fit": fit_str,
        "alternative_fits": cond["alternatives"],
        "basis": matched["basis"],
        "iso286_fit": fit_result,
        "recommended_ra_um": matched["recommended_ra_um"],
        "gdt_controls": matched["gdt_controls"],
        "requires_secondary_fastening": matched["requires_secondary_fastening"],
        "secondary_fastening_note": matched["secondary_fastening_note"],
        "cross_link_tool": matched.get("cross_link_tool"),
        "rationale_vi": cond["rationale_vi"],
        "rationale_en": cond["rationale_en"],
        "warnings": warnings,
        "standards": data["metadata"]["standards"],
        "source": cond["source"],
    }


# ---------------------------------------------------------------------------
# 2. Straight-Sided Spline Solver (TCVN 2324:1978 / ISO 14:1982)
# ---------------------------------------------------------------------------
_SPLINE_SERIES_MAP: dict[str, str] = {
    "light": "light",
    "l": "light",
    "nhe": "light",
    "nhẹ": "light",
    "medium": "medium",
    "m": "medium",
    "normal": "medium",
    "trung_binh": "medium",
    "trung_bình": "medium",
    "heavy": "heavy",
    "h": "heavy",
    "nang": "heavy",
    "nặng": "heavy",
}

_SPLINE_CENTERING_MAP: dict[str, str] = {
    "minor_d": "minor_d",
    "d": "minor_d",
    "minor": "minor_d",
    "internal": "minor_d",
    "inner": "minor_d",
    "trong": "minor_d",
    "major_d": "major_D",
    "major": "major_D",
    "external": "major_D",
    "outer": "major_D",
    "ngoai": "major_D",
    "ngoài": "major_D",
    "flank_b": "flank_b",
    "b": "flank_b",
    "flank": "flank_b",
    "mat_ben": "flank_b",
    "mặt_bên": "flank_b",
}

_SPLINE_FIT_TYPE_MAP: dict[str, str] = {
    "sliding": "sliding",
    "free": "sliding",
    "loose": "sliding",
    "clearance": "sliding",
    "di_dong": "sliding",
    "di_động": "sliding",
    "removable": "removable",
    "normal": "removable",
    "medium": "removable",
    "transition": "removable",
    "thao_lap": "removable",
    "fixed": "fixed",
    "tight": "fixed",
    "heavy": "fixed",
    "interference": "fixed",
    "co_dinh": "fixed",
    "cố_định": "fixed",
}


def lookup_spline_fit(
    nominal_d_mm: float,
    series: str = "medium",
    centering: str = "minor_d",
    fit_type: str = "sliding",
) -> dict[str, Any]:
    """Look up TCVN 2324 / ISO 14 straight-sided spline geometry and live ISO 286 limits for d, D, and b."""
    d_req = float(nominal_d_mm)
    if d_req <= 0.0:
        raise ValueError(f"nominal_d_mm must be > 0, got {d_req}.")

    ser_key = _norm_token(series)
    if ser_key not in _SPLINE_SERIES_MAP:
        raise ValueError(
            f"Invalid spline series '{series}'. Use 'light', 'medium', or 'heavy'."
        )
    ser = _SPLINE_SERIES_MAP[ser_key]

    # Preserve exact case for single-letter 'd' vs 'D' before lowercasing
    c_raw = centering.strip()
    if c_raw == "D":
        cent = "major_D"
    elif c_raw == "d":
        cent = "minor_d"
    else:
        c_key = _norm_token(c_raw)
        if c_key not in _SPLINE_CENTERING_MAP:
            raise ValueError(
                f"Invalid centering mode '{centering}'. Use 'minor_d', 'major_D', or 'flank_b'."
            )
        cent = _SPLINE_CENTERING_MAP[c_key]

    ft_key = _norm_token(fit_type)
    if ft_key not in _SPLINE_FIT_TYPE_MAP:
        raise ValueError(
            f"Invalid spline fit_type '{fit_type}'. Use 'sliding', 'removable' ('normal'), or 'fixed' ('tight')."
        )
    ft = _SPLINE_FIT_TYPE_MAP[ft_key]

    data = _load_p1_json("splines_and_gears.json")["straight_sided_splines"]
    ser_obj = data["series"][ser]
    row = next(
        (r for r in ser_obj["rows"] if math.isclose(r["d_mm"], d_req, abs_tol=1e-6)),
        None,
    )
    if row is None:
        avail = [r["d_mm"] for r in ser_obj["rows"]]
        raise ValueError(
            f"Nominal minor diameter d={d_req:g} mm is not standard in TCVN 2324 '{ser}' series. "
            f"Available d_mm values: {avail}"
        )

    cent_obj = data["centering_modes"][cent]
    fit_cfg = cent_obj["fits"][ft]

    z = int(row["z"])
    d_val = float(row["d_mm"])
    D_val = float(row["D_mm"])
    b_val = float(row["b_mm"])

    # Resolve live ISO 286 limits for d, D, and b
    if "d_fit" in fit_cfg:
        d_tol: dict[str, Any] = {
            "role": "centering",
            "fit": fit_cfg["d_fit"],
            "iso286": _iso286_lookup_fit(d_val, fit_cfg["d_fit"]),
        }
        d_callout = f"{d_val:g} {fit_cfg['d_fit']}"
    else:
        hub_zone_d = _iso286_lookup_zone(d_val, fit_cfg["d_hub_zone"])
        d_tol = {
            "role": "non_centering_clearance",
            "hub_zone": fit_cfg["d_hub_zone"],
            "hub_iso286": hub_zone_d,
            "shaft_root_min_mm": row["d1_min_mm"],
            "shaft_note": (
                f"Non-centering shaft root diameter must satisfy d1_min <= d_root < d "
                f"(>= {row['d1_min_mm']} mm per Ninh Duc Ton Bang 4.6 & 4.14 'Khong nho hon', "
                f"with radial clearance below hub bore d = {d_val:g} mm)."
            ),
        }
        d_callout = f"{d_val:g} {fit_cfg['d_hub_zone']}"

    D_fit_res = _iso286_lookup_fit(D_val, fit_cfg["D_fit"])
    D_tol: dict[str, Any] = {
        "role": "centering" if cent == "major_D" else "non_centering_clearance",
        "fit": fit_cfg["D_fit"],
        "iso286": D_fit_res,
    }
    D_callout = f"{D_val:g} {fit_cfg['D_fit']}"

    b_fit_res = _iso286_lookup_fit(b_val, fit_cfg["b_fit"])
    b_tol: dict[str, Any] = {
        "role": "centering" if cent == "flank_b" else "torque_driving_flank",
        "fit": fit_cfg["b_fit"],
        "iso286": b_fit_res,
    }
    b_callout = f"{b_val:g} {fit_cfg['b_fit']}"

    basic_desig = f"{z}x{d_val:g}x{D_val:g}x{b_val:g}"
    drawing_callout = f"{cent_obj['symbol']}-{z}x{d_callout}x{D_callout}x{b_callout} TCVN 2324-78"

    return {
        "designation_basic": basic_desig,
        "drawing_callout": drawing_callout,
        "series": ser,
        "series_name_vi": ser_obj["name_vi"],
        "series_name_en": ser_obj["name_en"],
        "centering": cent,
        "centering_symbol": cent_obj["symbol"],
        "centering_name_vi": cent_obj["name_vi"],
        "centering_name_en": cent_obj["name_en"],
        "centering_description_vi": cent_obj["description_vi"],
        "centering_description_en": cent_obj["description_en"],
        "fit_type": ft,
        "geometry": {
            "tooth_count_z": z,
            "minor_diameter_d_mm": d_val,
            "major_diameter_D_mm": D_val,
            "tooth_width_b_mm": b_val,
            "shaft_root_d1_min_mm": row["d1_min_mm"],
            "undercut_width_a_min_mm": row["a_min_mm"],
            "chamfer_f_mm": row["f_mm"],
            "chamfer_f_tol_plus_mm": row["f_tol_plus_mm"],
            "root_fillet_r_max_mm": row["r_max_mm"],
        },
        "tolerances": {
            "minor_d": d_tol,
            "major_D": D_tol,
            "tooth_width_b": b_tol,
        },
        "alternative_fits": fit_cfg["alternatives"],
        "note": fit_cfg["note"],
        "standards": data["standards"],
        "source": "Ninh Duc Ton, So tay dung sai lap ghep (Bang 4.6-4.14, p.138-143); Trinh Chat T2 (Bang 20-7/20-8, p.127-128)",
    }


# ---------------------------------------------------------------------------
# 3. Cylindrical Gear Accuracy Solver (TCVN 1067:1984 / ISO 1328-1)
# ---------------------------------------------------------------------------
_GEAR_STD_SUFFIX = (
    r"(?:\s+(?i:TCVN\s*1067(?:[-:]\d{2,4})?|GOST\s*1643(?:[-:]\d{2,4})?|ISO\s*1328(?:[-:]\d+)?))"
)
_GEAR_SPEC_3_RE = re.compile(
    rf"^(\d{{1,2}})\s*[-–]\s*(\d{{1,2}})\s*[-–]\s*(\d{{1,2}})\s*[-–]\s*([A-Za-z])([a-z])?{_GEAR_STD_SUFFIX}?$"
)
_GEAR_SPEC_1_RE = re.compile(
    rf"^(\d{{1,2}})(?:\s*[-–]\s*([A-Za-z])([a-z])?)?{_GEAR_STD_SUFFIX}?$"
)

_GEAR_TYPE_MAP: dict[str, str] = {
    "spur": "spur",
    "straight": "spur",
    "thang": "spur",
    "thẳng": "spur",
    "helical": "helical",
    "non_straight": "helical",
    "herringbone": "helical",
    "double_helical": "helical",
    "nghieng": "helical",
    "nghiêng": "helical",
}


def _parse_gear_spec(spec: str, gear_data: dict[str, Any]) -> dict[str, Any]:
    s = spec.strip()
    m3 = _GEAR_SPEC_3_RE.fullmatch(s)
    m1 = _GEAR_SPEC_1_RE.fullmatch(s) if not m3 else None

    if m3:
        g_kin = int(m3.group(1))
        g_smo = int(m3.group(2))
        g_con = int(m3.group(3))
        bl_type = m3.group(4).upper()
        tol_let = m3.group(5).lower() if m3.group(5) else None
    elif m1:
        g_kin = g_smo = g_con = int(m1.group(1))
        bl_type = m1.group(2).upper() if m1.group(2) else "B"
        tol_let = m1.group(3).lower() if m1.group(3) else None
    else:
        raise ValueError(
            f"Invalid TCVN 1067 gear accuracy spec '{spec}'. "
            "Expected formats like '7-7-7-B', '8-7-7-C', '8-7-6-Ba', '7-B', or '7'."
        )

    for label, g in (("kinematic", g_kin), ("smoothness", g_smo), ("contact", g_con)):
        if g < 1 or g > 12:
            raise ValueError(f"Gear {label} accuracy grade must be in 1..12, got {g}.")

    bl_map = gear_data["backlash_types"]
    if bl_type not in bl_map:
        raise ValueError(
            f"Invalid backlash type '{bl_type}' in '{spec}'. Valid types: {list(bl_map.keys())}"
        )

    default_tol = bl_map[bl_type]["default_tol_letter"]
    effective_tol = tol_let or default_tol
    if effective_tol not in gear_data["backlash_tol_letters"]:
        raise ValueError(
            f"Invalid backlash tolerance letter '{effective_tol}' in '{spec}'. "
            f"Valid letters: {gear_data['backlash_tol_letters']}"
        )

    warnings: list[str] = []
    if abs(g_kin - g_smo) > 1:
        warnings.append(
            f"TCVN 1067-84 guideline: smoothness grade ({g_smo}) should differ from kinematic grade ({g_kin}) by at most 1 grade."
        )
    if g_con > g_smo:
        warnings.append(
            f"TCVN 1067-84 guideline: tooth contact grade ({g_con}) is typically equal to or finer than smoothness grade ({g_smo})."
        )

    bl_suffix = f"{bl_type}{effective_tol}" if effective_tol != default_tol else bl_type
    canonical = (
        f"{g_kin}-{bl_suffix}"
        if (g_kin == g_smo == g_con)
        else f"{g_kin}-{g_smo}-{g_con}-{bl_suffix}"
    )

    return {
        "raw_spec": spec,
        "canonical_spec": f"{canonical} TCVN 1067-84",
        "kinematic_grade": g_kin,
        "smoothness_grade": g_smo,
        "contact_grade": g_con,
        "backlash_type": bl_type,
        "backlash_tolerance_letter": effective_tol,
        "backlash_is_corresponding": effective_tol == default_tol,
        "center_distance_class": bl_map[bl_type]["center_dist_class"],
        "backlash_description_vi": bl_map[bl_type]["description_vi"],
        "backlash_description_en": bl_map[bl_type]["description_en"],
        "warnings": warnings,
    }


def _find_step_index(value: float, steps: list[dict[str, Any]]) -> int | None:
    for idx, st in enumerate(steps):
        if "lower_excl" in st:
            lo_ok = value > st["lower_excl"]
        else:
            lo_ok = (value >= st["lower_incl"]) if st.get("lower_inclusive") else (value > st["lower_incl"])
        if lo_ok and value <= st["upper_incl"]:
            return idx
    return None


def lookup_gear_accuracy(
    accuracy_spec: str | None = None,
    module_mm: float | None = None,
    pitch_diameter_mm: float | None = None,
    peripheral_velocity_ms: float | None = None,
    gear_type: str = "spur",
) -> dict[str, Any]:
    """Decode TCVN 1067:1984 / ISO 1328-1 gear accuracy, recommend grade from velocity v, and return tolerances."""
    if accuracy_spec is None and peripheral_velocity_ms is None:
        raise ValueError(
            "Provide at least one of accuracy_spec (e.g. '7-7-7-B', '8-7-7-C') or peripheral_velocity_ms."
        )

    gt_key = _norm_token(gear_type)
    if gt_key not in _GEAR_TYPE_MAP:
        raise ValueError(f"Invalid gear_type '{gear_type}'. Use 'spur' or 'helical'.")
    gt = _GEAR_TYPE_MAP[gt_key]

    if module_mm is not None and float(module_mm) <= 0.0:
        raise ValueError(f"module_mm must be > 0, got {module_mm}.")
    if pitch_diameter_mm is not None and float(pitch_diameter_mm) <= 0.0:
        raise ValueError(f"pitch_diameter_mm must be > 0, got {pitch_diameter_mm}.")
    if peripheral_velocity_ms is not None and float(peripheral_velocity_ms) < 0.0:
        raise ValueError(f"peripheral_velocity_ms must be >= 0, got {peripheral_velocity_ms}.")

    gear_data = _load_p1_json("splines_and_gears.json")["cylindrical_gears_tcvn1067"]
    warnings: list[str] = []

    vel_rec: dict[str, Any] | None = None
    if peripheral_velocity_ms is not None:
        v = float(peripheral_velocity_ms)
        # Rules ordered from coarsest (grade 9) to finest (grade 3) so we pick the most economical grade meeting max v
        col = "spur_max_ms" if gt == "spur" else "helical_max_ms"
        lbl_col = "spur_label" if gt == "spur" else "helical_label"
        chosen = None
        for rule in sorted(gear_data["velocity_grade_rules"], key=lambda r: r["grade"], reverse=True):
            if v <= rule[col]:
                chosen = rule
                break
        if chosen is None:
            chosen = gear_data["velocity_grade_rules"][0]
        vel_rec = {
            "peripheral_velocity_ms": v,
            "gear_type": gt,
            "recommended_grade": chosen["grade"],
            "recommended_spec": f"{chosen['grade']}-{chosen['grade']}-{chosen['grade']}-B",
            "velocity_range": chosen[lbl_col],
            "min_efficiency": chosen["min_efficiency"],
            "flank_roughness_ra_max_um": chosen["ra_max_um"],
            "flank_roughness_rz_max_um": chosen["rz_max_um"],
            "finishing_en": chosen["finishing_en"],
            "finishing_vi": chosen["finishing_vi"],
            "source": "Ninh Duc Ton Bang 7.14 (p.268-269)",
        }

    if accuracy_spec is not None:
        parsed = _parse_gear_spec(accuracy_spec, gear_data)
        warnings.extend(parsed["warnings"])
    else:
        assert vel_rec is not None
        parsed = _parse_gear_spec(vel_rec["recommended_spec"], gear_data)

    g_kin = parsed["kinematic_grade"]
    g_smo = parsed["smoothness_grade"]
    g_con = parsed["contact_grade"]
    bl_type = parsed["backlash_type"]

    tolerances: dict[str, Any] | None = None
    backlash: dict[str, Any] | None = None

    if pitch_diameter_mm is not None:
        d = float(pitch_diameter_mm)
        tolerances = {
            "pitch_diameter_mm": d,
            "module_mm": float(module_mm) if module_mm is not None else None,
            "F_p_um": None,
            "F_r_um": None,
            "f_pt_plus_minus_um": None,
            "f_f_um": None,
            "F_beta_um": None,
            "F_beta_by_face_width_um": None,
            "notes": [],
        }

        # 1. Cumulative pitch tolerance F_p (Bang 7.8)
        fp_tbl = gear_data["F_p_table_um"]
        fp_idx = _find_step_index(d, fp_tbl["diameter_steps_mm"])
        if str(g_kin) in fp_tbl["grades"] and fp_idx is not None:
            tolerances["F_p_um"] = fp_tbl["grades"][str(g_kin)][fp_idx]
        elif g_kin >= 9:
            tolerances["notes"].append(
                f"Grade {g_kin} does not tabulate F_p in TCVN 1067-84 Table 7.8; kinematic accuracy is controlled via F_r and F''_i (Table 7.3 & 7.7)."
            )
        else:
            tolerances["notes"].append(
                f"F_p not tabulated for grade {g_kin} / d={d} mm (Table 7.8 covers grades 3-8, d <= 1019 mm)."
            )

        # 2. Radial runout F_r (Bang 7.7), single pitch f_pt & profile f_f (Bang 7.9)
        if module_mm is not None:
            m_val = float(module_mm)
            m_idx = _find_step_index(m_val, gear_data["module_steps_mm"])
            d_idx = _find_step_index(d, gear_data["pitch_diameter_steps_mm"])
            if m_idx is None or d_idx is None:
                tolerances["notes"].append(
                    f"Module m={m_val} mm or pitch diameter d={d} mm outside tabulated range (1 <= m <= 16 mm, d <= 1600 mm)."
                )
            else:
                m_key = gear_data["module_steps_mm"][m_idx]["key"]
                if str(g_kin) in gear_data["F_r_table_um"]["grades"]:
                    fr_val = gear_data["F_r_table_um"]["grades"][str(g_kin)][m_key][d_idx]
                    tolerances["F_r_um"] = fr_val
                    if fr_val is None:
                        tolerances["notes"].append(
                            f"m={m_val} mm (>10 mm) with d={d} mm (<=125 mm) is not applicable in TCVN 1067-84 Tables 7.7/7.9."
                        )
                if str(g_smo) in gear_data["f_pt_table_um"]["grades"]:
                    tolerances["f_pt_plus_minus_um"] = gear_data["f_pt_table_um"]["grades"][str(g_smo)][m_key][d_idx]
                if str(g_smo) in gear_data["f_f_table_um"]["grades"]:
                    tolerances["f_f_um"] = gear_data["f_f_table_um"]["grades"][str(g_smo)][m_key][d_idx]
                elif g_smo == 9:
                    tolerances["notes"].append(
                        "Grade 9 smoothness is controlled by f_pt and f''_i rather than profile tolerance f_f (Table 7.4 & 7.9)."
                    )
        else:
            tolerances["notes"].append(
                "Pass module_mm (1..16 mm) to also resolve radial runout F_r, single pitch ±f_pt, and profile tolerance f_f."
            )

        # 3. Tooth alignment / helix tolerance F_beta (Bang 7.12)
        fb_tbl = gear_data["F_beta_table_um"]
        if str(g_con) in fb_tbl["grades"]:
            fb_vals = fb_tbl["grades"][str(g_con)]
            # Representative face width b_est ≈ 0.35 * d clamped to (1, 630] mm
            b_est = min(max(0.35 * d, 10.0), 630.0)
            fb_idx = _find_step_index(b_est, fb_tbl["face_width_steps_mm"])
            assert fb_idx is not None
            tolerances["F_beta_um"] = fb_vals[fb_idx]
            tolerances["F_beta_estimated_face_width_mm"] = round(b_est, 1)
            tolerances["F_beta_by_face_width_um"] = {
                "b_le_40": fb_vals[0],
                "b_40_100": fb_vals[1],
                "b_100_160": fb_vals[2],
                "b_160_250": fb_vals[3],
                "b_250_400": fb_vals[4],
                "b_400_630": fb_vals[5],
            }

        # 4. Minimum guaranteed backlash j_nmin & center-distance ±f_a (Bang 7.16)
        jn_tbl = gear_data["j_nmin_table_um"]
        aw_idx = _find_step_index(d, jn_tbl["center_distance_steps_mm"])
        if aw_idx is not None:
            step = jn_tbl["center_distance_steps_mm"][aw_idx]
            backlash = {
                "reference_center_distance_aw_mm": d,
                "aw_step_mm": f"({step['lower_excl']:g}, {step['upper_incl']:g}]",
                "backlash_type": bl_type,
                "center_distance_class": parsed["center_distance_class"],
                "j_nmin_um": jn_tbl["j_nmin_by_type"][bl_type][aw_idx],
                "center_distance_tol_fa_plus_minus_um": jn_tbl["fa_plus_minus_by_type"][bl_type][aw_idx],
                "note": "Evaluated at aw = pitch_diameter_mm (exact for u=1 gear pair; for u!=1 evaluate at actual center distance aw).",
                "source": jn_tbl["source"],
            }

    return {
        "gear_type": gt,
        "parsed_spec": parsed,
        "velocity_recommendation": vel_rec,
        "tolerances": tolerances,
        "backlash": backlash,
        "iso1328_note": (
            "TCVN 1067:1984 (GOST 1643-81) grades 6-9 correspond closely in magnitude to ISO 1328-1:2013 "
            "flank tolerance classes 6-9 (F_p, f_pt, F_alpha/f_f, F_beta), though ISO 1328-1 defines a unified "
            "tolerance class rather than separate 3-number kinematic/smoothness/contact grades."
        ),
        "warnings": warnings,
        "standards": gear_data["standards"],
        "source": "Ninh Duc Ton, So tay dung sai lap ghep (Ch. 7.2-7.3, Bang 7.3..7.16, p.251-271); TCVN 1067:1984 / ISO 1328-1:2013",
    }


# ---------------------------------------------------------------------------
# 4. Cast Iron Gearbox Housing Sizing (Trinh Chat T2 Bang 18-1..18-7)
# ---------------------------------------------------------------------------
def _pick_metric_bolt(
    target_mm: float,
    standard_sizes: list[int],
    *,
    mode: str = "nearest",
    min_size: int = 6,
    max_size: int | None = None,
) -> int:
    candidates = [s for s in standard_sizes if s >= min_size and (max_size is None or s <= max_size)]
    if not candidates:
        return min_size
    if mode == "ceil":
        for s in candidates:
            if s >= target_mm:
                return s
        return candidates[-1]
    return min(candidates, key=lambda s: (abs(s - target_mm), -s))


def calc_gearbox_housing_dims(
    center_distance_aw_mm: float,
    stages: int = 1,
) -> dict[str, Any]:
    """Deterministically calculate cast iron gearbox housing dimensions per Trinh Chat T2 Table 18-1..18-7."""
    aw = float(center_distance_aw_mm)
    if aw <= 0.0 or aw > 2000.0:
        raise ValueError(
            f"center_distance_aw_mm must be in (0, 2000] mm, got {aw}."
        )
    if isinstance(stages, bool) or not isinstance(stages, int) or stages not in (1, 2, 3):
        raise ValueError(f"stages must be an integer 1, 2, or 3, got {stages}.")

    data = _load_p1_json("reducer_and_machine_fits.json")
    cfg = data["gearbox_housing_bang_18_1"]
    std_bolts: list[int] = cfg["standard_iso_metric_bolts_mm"]

    warnings: list[str] = []
    if aw < 60.0 or aw > 630.0:
        warnings.append(
            f"center_distance_aw_mm={aw:g} mm is outside the typical industrial reducer range (60..630 mm); "
            "verify wall stiffness and casting producibility."
        )
    if stages > 1:
        warnings.append(
            f"{stages}-stage reducer: ensure center_distance_aw_mm={aw:g} mm is the LARGEST (low-speed) stage center distance."
        )

    # Wall thicknesses (Bang 18-1)
    delta_raw = 0.03 * aw + 3.0
    delta = round(max(6.0, delta_raw), 2)
    delta_cast = max(6, math.ceil(delta_raw))
    delta1_exact = round(0.9 * delta, 2)
    delta1_cast = max(6, math.ceil(0.9 * delta_cast))

    # Stiffening ribs
    e_min = round(0.8 * delta, 2)
    e_max = round(1.0 * delta, 2)
    e_rec = round(0.9 * delta, 2)
    rib_h_max = round(5.0 * delta, 2)

    # Bolts (rounded to standard ISO metric M6..M36)
    d1_raw = max(12.0, 0.04 * aw + 10.0)
    d1 = _pick_metric_bolt(d1_raw, std_bolts, mode="ceil", min_size=12)

    d2_range = [round(0.7 * d1, 2), round(0.8 * d1, 2)]
    d2 = _pick_metric_bolt(0.75 * d1, std_bolts, mode="nearest", min_size=8, max_size=d1)

    d3_range = [round(0.8 * d2, 2), round(0.9 * d2, 2)]
    d3 = _pick_metric_bolt(0.85 * d2, std_bolts, mode="nearest", min_size=6, max_size=d2)

    d4_range = [round(0.6 * d2, 2), round(0.7 * d2, 2)]
    d4 = _pick_metric_bolt(0.65 * d2, std_bolts, mode="nearest", min_size=6, max_size=d3)

    d5_range = [round(0.5 * d2, 2), round(0.6 * d2, 2)]
    d5 = _pick_metric_bolt(0.55 * d2, std_bolts, mode="nearest", min_size=6, max_size=d4)

    # Flanges & bearing boss
    S3_range = [round(1.4 * d3, 1), round(1.8 * d3, 1)]
    S3_rec = round(1.6 * d3, 1)
    S4_range = [round(0.9 * S3_rec, 1), round(1.0 * S3_rec, 1)]
    S4_rec = round(0.95 * S3_rec, 1)

    E2 = round(1.6 * d2, 1)
    R2 = round(1.3 * d2, 1)
    K2_range = [round(E2 + R2 + 3.0, 1), round(E2 + R2 + 5.0, 1)]
    K2_rec = round(E2 + R2 + 4.0, 1)
    K3_range = [round(K2_rec - 5.0, 1), round(K2_rec - 3.0, 1)]
    K3_rec = round(K2_rec - 4.0, 1)

    # Base flange
    S1_no_boss_range = [round(1.3 * d1, 1), round(1.5 * d1, 1)]
    S1_no_boss_rec = round(1.4 * d1, 1)
    S1_with_boss_range = [round(1.4 * d1, 1), round(1.7 * d1, 1)]
    S2_with_boss_range = [round(1.0 * d1, 1), round(1.1 * d1, 1)]
    K1 = round(3.0 * d1, 1)
    q_min = round(K1 + 2.0 * delta, 1)

    # Clearances
    clear_wall_range = [round(1.0 * delta, 1), round(1.2 * delta, 1)]
    clear_sump_range = [round(3.0 * delta, 1), round(5.0 * delta, 1)]
    clear_side_min = round(delta, 1)

    # Recommended foundation bolt count Z
    if stages == 1:
        z_bolts = 4 if aw <= 220.0 else 6
    elif stages == 2:
        z_bolts = 6 if aw <= 350.0 else 8
    else:
        z_bolts = 6 if aw <= 250.0 else 8

    # Accessories (Bang 18-4, 18-5, 18-6, 18-7)
    insp_cover = next(c for c in cfg["inspection_covers_bang_18_5"] if aw <= c["max_aw_mm"])
    drain_plug = next(p for p in cfg["oil_drain_plugs_bang_18_7"] if aw <= p["max_aw_mm"])
    breather = next(b for b in cfg["breather_plugs_bang_18_6"] if aw <= b["max_aw_mm"])
    dowel = next(dw for dw in cfg["dowel_pins_bang_18_4"] if aw <= dw["max_aw_mm"])

    return {
        "center_distance_aw_mm": aw,
        "stages": stages,
        "material_default": cfg["material_default"],
        "walls": {
            "body_delta_mm": delta,
            "body_delta_cast_mm": delta_cast,
            "cover_delta1_mm": delta1_exact,
            "cover_delta1_cast_mm": delta1_cast,
            "formula_delta": "delta = max(6, 0.03 * aw + 3) mm",
            "formula_delta1": "delta1 = 0.9 * delta (cast practical min 6 mm)",
        },
        "stiffening_ribs": {
            "thickness_e_range_mm": [e_min, e_max],
            "thickness_e_recommended_mm": e_rec,
            "max_height_h_mm": rib_h_max,
            "draft_angle_deg": 2.0,
            "formula": "e = (0.8..1.0) * delta; h < 5 * delta; draft ~ 2 deg",
        },
        "bolts": {
            "foundation_d1": {"designation": f"M{d1}", "diameter_mm": d1, "raw_min_mm": round(d1_raw, 2), "recommended_count_Z": z_bolts},
            "bearing_side_d2": {"designation": f"M{d2}", "diameter_mm": d2, "formula_range_mm": d2_range},
            "housing_flange_d3": {"designation": f"M{d3}", "diameter_mm": d3, "formula_range_mm": d3_range},
            "bearing_cap_d4": {"designation": f"M{d4}", "diameter_mm": d4, "formula_range_mm": d4_range},
            "inspection_cover_d5": {"designation": f"M{d5}", "diameter_mm": d5, "formula_range_mm": d5_range},
        },
        "flanges_and_base": {
            "body_flange_S3_mm": S3_rec,
            "body_flange_S3_range_mm": S3_range,
            "cover_flange_S4_mm": S4_rec,
            "cover_flange_S4_range_mm": S4_range,
            "bearing_boss_E2_mm": E2,
            "bearing_boss_R2_mm": R2,
            "bearing_boss_width_K2_mm": K2_rec,
            "bearing_boss_width_K2_range_mm": K2_range,
            "housing_flange_width_K3_mm": K3_rec,
            "housing_flange_width_K3_range_mm": K3_range,
            "base_thickness_S1_no_boss_mm": S1_no_boss_rec,
            "base_thickness_S1_no_boss_range_mm": S1_no_boss_range,
            "base_thickness_S1_with_boss_range_mm": S1_with_boss_range,
            "base_thickness_S2_with_boss_range_mm": S2_with_boss_range,
            "base_width_K1_mm": K1,
            "base_total_width_q_min_mm": q_min,
        },
        "internal_clearances_mm": {
            "gear_to_inner_wall_Delta_range": clear_wall_range,
            "gear_tip_to_sump_Delta1_range": clear_sump_range,
            "gear_to_gear_side_min": clear_side_min,
        },
        "accessories": {
            "inspection_cover_bang_18_5": {k: v for k, v in insp_cover.items() if k != "max_aw_mm"},
            "oil_drain_plug_bang_18_7": {k: v for k, v in drain_plug.items() if k != "max_aw_mm"},
            "breather_plug_bang_18_6": {k: v for k, v in breather.items() if k != "max_aw_mm"},
            "dowel_pins_bang_18_4": {
                "count": 2,
                **{k: v for k, v in dowel.items() if k != "max_aw_mm"},
            },
        },
        "design_notes": [
            "Do NOT use a compressible gasket on the split cover-body parting plane passing through bearing bores; grind/scrape metal-to-metal with liquid sealant (Trinh Chat T2 p.86).",
            "Slope gearbox sump floor 1-2 deg toward the oil drain plug (p.94); plan 0.4-0.8 L lubricating oil per kW transmitted (p.86).",
            "Specify artificial aging (stress-relief annealing) of GX15-32 castings before final bearing-bore machining (Fig 21-18, p.169).",
        ],
        "warnings": warnings,
        "standards": ["TCVN 1659:1975 (GX15-32)", "ISO 185:2020", "ISO 261:1998"],
        "source": "Trinh Chat & Le Van Uyen, Tinh toan thiet ke he dan dong co khi (Tap 2), Bang 18-1..18-7 (p.85-94)",
    }


__all__ = [
    "calc_gearbox_housing_dims",
    "lookup_gear_accuracy",
    "lookup_machine_joint_fit",
    "lookup_spline_fit",
]
