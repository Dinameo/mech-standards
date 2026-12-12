"""Unified deterministic mechanical drawing standards engine."""

from __future__ import annotations

import json
import math
import re
from functools import lru_cache
from importlib import resources
from pathlib import Path
from typing import Any

from mech_standards.db import query_standard_by_code, search_clauses
from mech_standards.iso286 import lookup_fit as _iso286_lookup_fit
from mech_standards.iso286 import lookup_tolerance_zone as _iso286_lookup_zone
from mech_standards.p0_solvers import (
    get_drawing_review_checklist,
    lookup_bearing_fit,
    lookup_key_keyway,
    lookup_material,
    lookup_metric_thread,
    lookup_standard_taper,
    solve_dimension_chain,
)
from mech_standards.p1_solvers import (
    calc_gearbox_housing_dims,
    lookup_gear_accuracy,
    lookup_machine_joint_fit,
    lookup_spline_fit,
)
from mech_standards.p2_solvers import (
    calc_bearing_life,
    calc_bolted_joint,
    calc_gear_geometry_forces,
    calc_shaft_design,
    calc_vbelt_drive,
)
from mech_standards.p3_solvers import (
    calc_four_bar_linkage,
    calc_mechanism_kinematics,
    lookup_mechanism,
)


@lru_cache(maxsize=4)
def _load_json(filename: str) -> dict[str, Any]:
    text = (
        resources.files("mech_standards.data")
        .joinpath(filename)
        .read_text(encoding="utf-8")
    )
    return json.loads(text)


# ---------------------------------------------------------------------------
# 1. Standard registry resolution
# ---------------------------------------------------------------------------
def resolve_standard(code_or_query: str, db_path: Path | str | None = None) -> dict[str, Any]:
    """Resolve a TCVN / ISO / ASME / BS standard code, validity status, ISO equivalent, and traps."""
    return query_standard_by_code(code_or_query, db_path=db_path)


# ---------------------------------------------------------------------------
# 2 & 3. ISO 286 / TCVN 2244-2245 tolerance zones & fits
# ---------------------------------------------------------------------------
def lookup_tolerance_zone(nominal_mm: float, zone: str) -> dict[str, Any]:
    """Look up exact ISO 286-1/2 / TCVN 2245 limit deviations for a hole or shaft zone."""
    return _iso286_lookup_zone(nominal_mm, zone)


def lookup_fit(
    nominal_mm: float,
    hole_or_fit: str,
    shaft_zone: str | None = None,
) -> dict[str, Any]:
    """Look up exact ISO 286 / TCVN 2245 fit limits, clearances, interferences, and fit type."""
    return _iso286_lookup_fit(nominal_mm, hole_or_fit, shaft_zone)


# ---------------------------------------------------------------------------
# 4. General tolerances — TCVN 2263-1/2 (ISO 2768-1/2)
# ---------------------------------------------------------------------------
_ISO2768_CATEGORY_MAP = {
    "linear": ("part1_linear", 1),
    "length": ("part1_linear", 1),
    "chamfer_radius": ("part1_external_radius_chamfer", 1),
    "chamfer": ("part1_external_radius_chamfer", 1),
    "radius": ("part1_external_radius_chamfer", 1),
    "external_radius": ("part1_external_radius_chamfer", 1),
    "angular": ("part1_angular", 1),
    "angle": ("part1_angular", 1),
    "straightness_flatness": ("part2_straightness_flatness", 2),
    "straightness": ("part2_straightness_flatness", 2),
    "flatness": ("part2_straightness_flatness", 2),
    "perpendicularity": ("part2_perpendicularity", 2),
    "symmetry": ("part2_symmetry", 2),
    "circular_runout": ("part2_circular_runout", 2),
    "runout": ("part2_circular_runout", 2),
}


def lookup_general_tolerance(
    nominal_mm: float,
    tolerance_class: str,
    category: str = "linear",
) -> dict[str, Any]:
    """Look up general tolerance per TCVN 2263-1:2007 (ISO 2768-1) or TCVN 2263-2:2007 (ISO 2768-2)."""
    cat_key = category.strip().lower()
    if cat_key not in _ISO2768_CATEGORY_MAP:
        raise ValueError(
            f"Unsupported category '{category}'. Valid categories: {sorted(_ISO2768_CATEGORY_MAP.keys())}"
        )
    table_key, part_num = _ISO2768_CATEGORY_MAP[cat_key]
    data = _load_json("iso2768_tables.json")
    table = data[table_key]

    cls = tolerance_class.strip()
    if part_num == 1:
        cls = cls.lower()
        if cls not in ("f", "m", "c", "v"):
            raise ValueError(
                f"Invalid ISO 2768-1 class '{tolerance_class}' for category '{category}'. "
                "Use 'f', 'm', 'c', or 'v'."
            )
    else:
        cls = cls.upper()
        if cls not in ("H", "K", "L"):
            raise ValueError(
                f"Invalid ISO 2768-2 class '{tolerance_class}' for category '{category}'. "
                "Use 'H', 'K', or 'L'."
            )

    if nominal_mm <= 0.0:
        raise ValueError(f"Nominal size must be > 0 mm, got {nominal_mm}.")

    matched_row: dict[str, Any] | None = None
    for row in table["ranges"]:
        lo = row["lower"]
        hi = row["upper"]
        lo_ok = (nominal_mm >= lo) if row.get("lower_inclusive") else (nominal_mm > lo)
        hi_ok = True if hi is None else (nominal_mm <= hi)
        if lo_ok and hi_ok:
            matched_row = row
            break

    if matched_row is None:
        raise ValueError(
            f"Nominal size {nominal_mm} mm is outside the tabulated ISO 2768-{part_num} range for '{category}'."
        )

    val = matched_row[cls]
    if val is None:
        raise ValueError(
            f"ISO 2768-{part_num} class '{cls}' is not specified for nominal size {nominal_mm} mm "
            f"in category '{category}' — specify an individual tolerance on the drawing."
        )

    lo_bracket = "[" if matched_row.get("lower_inclusive") else "("
    hi_str = "∞" if matched_row["upper"] is None else str(matched_row["upper"])
    hi_bracket = ")" if matched_row["upper"] is None else "]"
    warnings: list[str] = []
    if part_num == 2:
        warnings.append(data["metadata"]["part2_warning"])

    result: dict[str, Any] = {
        "nominal_mm": nominal_mm,
        "category": cat_key,
        "part": part_num,
        "tolerance_class": cls,
        "range_mm": f"{lo_bracket}{matched_row['lower']}, {hi_str}{hi_bracket}",
        "unit": table["unit"],
        "standard_vn": data["metadata"]["part1_standard"] if part_num == 1 else data["metadata"]["part2_standard"],
        "warnings": warnings,
    }

    if table["unit"] == "deg_min":
        result["tolerance"] = val["label"]
        result["arcmin"] = val["arcmin"]
        result["degrees"] = val["degrees"]
    else:
        result["tolerance_mm"] = val
        result["tolerance_display"] = f"±{val} mm" if part_num == 1 else f"{val} mm"

    return result


# ---------------------------------------------------------------------------
# 5. Cone & Taper calculator — ISO 3040:2016 / TCVN 4367:1986 / TCVN 135:1963
# ---------------------------------------------------------------------------
def _deg_to_dms(deg: float) -> str:
    sign = "-" if deg < 0 else ""
    d_abs = abs(deg)
    d = int(d_abs)
    rem_min = (d_abs - d) * 60.0
    m = int(rem_min)
    s = round((rem_min - m) * 60.0, 2)
    if s >= 60.0:
        s -= 60.0
        m += 1
    if m >= 60:
        m -= 60
        d += 1
    return f"{sign}{d}° {m}' {s:.2f}\""


def _parse_ratio(ratio: float | str) -> float:
    if isinstance(ratio, (int, float)):
        val = float(ratio)
    else:
        s = ratio.strip()
        if ":" in s:
            num_s, den_s = s.split(":", 1)
            val = float(num_s) / float(den_s)
        elif "/" in s:
            num_s, den_s = s.split("/", 1)
            val = float(num_s) / float(den_s)
        else:
            val = float(s)
    if val <= 0.0:
        raise ValueError(f"Taper ratio must be > 0, got {ratio}.")
    return val


def calc_taper(
    large_diameter_mm: float | None = None,
    small_diameter_mm: float | None = None,
    length_mm: float | None = None,
    taper_ratio: float | str | None = None,
    included_angle_deg: float | None = None,
    half_angle_deg: float | None = None,
) -> dict[str, Any]:
    """Deterministically solve cone/taper geometry per ISO 3040:2016 & TCVN 4367:1986.

    Relationships:
        C = (D - d) / L = 2 * tan(alpha / 2)
        S = C / 2 = tan(alpha / 2)
    Provide either:
        - D, d, L
        - taper_ratio (e.g. '1:10' or 0.1) or included_angle_deg or half_angle_deg,
          optionally with any 2 of (D, d, L) to solve the 3rd.
    """
    D = large_diameter_mm
    d = small_diameter_mm
    L = length_mm

    if D is not None and D <= 0:
        raise ValueError("large_diameter_mm must be > 0.")
    if d is not None and d < 0:
        raise ValueError("small_diameter_mm must be >= 0.")
    if L is not None and L <= 0:
        raise ValueError("length_mm must be > 0.")
    if D is not None and d is not None and D <= d:
        raise ValueError("large_diameter_mm must be strictly greater than small_diameter_mm.")

    C: float | None = None
    if taper_ratio is not None:
        C = _parse_ratio(taper_ratio)
    elif included_angle_deg is not None:
        if included_angle_deg <= 0 or included_angle_deg >= 180:
            raise ValueError("included_angle_deg must be in (0, 180).")
        C = 2.0 * math.tan(math.radians(included_angle_deg / 2.0))
    elif half_angle_deg is not None:
        if half_angle_deg <= 0 or half_angle_deg >= 90:
            raise ValueError("half_angle_deg must be in (0, 90).")
        C = 2.0 * math.tan(math.radians(half_angle_deg))

    if C is None:
        if D is not None and d is not None and L is not None:
            C = (D - d) / L
        else:
            raise ValueError(
                "Insufficient inputs: provide (large_diameter_mm, small_diameter_mm, length_mm) "
                "OR one of (taper_ratio, included_angle_deg, half_angle_deg)."
            )
    else:
        # Solve missing D, d, or L if two of three are given
        if D is not None and d is not None and L is None:
            L = (D - d) / C
        elif D is not None and L is not None and d is None:
            d = D - C * L
            if d < 0:
                raise ValueError(
                    f"Computed small_diameter_mm ({d:.4f} mm) is negative for D={D}, L={L}, C={C:.6f}."
                )
        elif d is not None and L is not None and D is None:
            D = d + C * L

    slope = C / 2.0
    half_angle = math.degrees(math.atan(slope))
    included_angle = 2.0 * half_angle
    inv_c = 1.0 / C
    inv_s = 1.0 / slope

    return {
        "large_diameter_mm": round(D, 6) if D is not None else None,
        "small_diameter_mm": round(d, 6) if d is not None else None,
        "length_mm": round(L, 6) if L is not None else None,
        "taper_ratio": round(C, 8),
        "taper_ratio_1_to_k": f"1:{round(inv_c, 4):g}",
        "slope": round(slope, 8),
        "slope_1_to_k": f"1:{round(inv_s, 4):g}",
        "included_angle_deg": round(included_angle, 6),
        "included_angle_dms": _deg_to_dms(included_angle),
        "half_angle_deg": round(half_angle, 6),
        "half_angle_dms": _deg_to_dms(half_angle),
        "standards": {
            "iso": ["ISO 3040:2016", "ISO 1119:2011"],
            "tcvn_legacy": ["TCVN 4367:1986", "TCVN 135:1963"],
        },
    }


# ---------------------------------------------------------------------------
# 6. Bonus tolerance & Virtual Condition — ISO 2692:2021 / ASME Y14.5-2018
# ---------------------------------------------------------------------------
def calc_bonus_tolerance(
    feature_type: str,
    min_size_mm: float,
    max_size_mm: float,
    actual_size_mm: float,
    geometric_tolerance_mm: float,
    modifier: str = "M",
    system: str = "ISO",
) -> dict[str, Any]:
    """Calculate exact MMR/MMC or LMR/LMC bonus tolerance, total allowable geometric tolerance, and virtual condition."""
    ft = feature_type.strip().lower()
    if ft in ("hole", "internal", "slot"):
        ft_norm = "hole"
    elif ft in ("shaft", "external", "pin", "tab"):
        ft_norm = "shaft"
    else:
        raise ValueError(f"Invalid feature_type '{feature_type}'. Use 'hole'/'internal' or 'shaft'/'external'.")

    if max_size_mm < min_size_mm:
        raise ValueError("max_size_mm must be >= min_size_mm.")
    if geometric_tolerance_mm < 0:
        raise ValueError("geometric_tolerance_mm must be >= 0.")

    sys_norm = system.strip().upper()
    if sys_norm not in ("ISO", "ASME"):
        raise ValueError(f"Invalid system '{system}'. Use 'ISO' or 'ASME'.")

    mod = modifier.strip().upper()
    if mod in ("M", "MMR", "MMC"):
        mod_norm = "M"
        mod_label = "MMR" if sys_norm == "ISO" else "MMC"
    elif mod in ("L", "LMR", "LMC"):
        mod_norm = "L"
        mod_label = "LMR" if sys_norm == "ISO" else "LMC"
    elif mod in ("RFS", "NONE", ""):
        mod_norm = "RFS"
        mod_label = "Independency (no material modifier)" if sys_norm == "ISO" else "RFS"
    else:
        raise ValueError(f"Invalid modifier '{modifier}'. Use 'M'/'MMR'/'MMC', 'L'/'LMR'/'LMC', or 'RFS'.")

    # Determine MMS/MMC and LMS/LMC
    if ft_norm == "hole":
        mms = min_size_mm
        lms = max_size_mm
    else:
        mms = max_size_mm
        lms = min_size_mm

    in_size_spec = min_size_mm <= actual_size_mm <= max_size_mm

    if mod_norm == "M":
        departure = abs(actual_size_mm - mms) if in_size_spec else 0.0
        virtual_condition = (
            mms - geometric_tolerance_mm if ft_norm == "hole" else mms + geometric_tolerance_mm
        )
        vc_label = "MMVC" if sys_norm == "ISO" else "VC (at MMC)"
    elif mod_norm == "L":
        departure = abs(actual_size_mm - lms) if in_size_spec else 0.0
        virtual_condition = (
            lms + geometric_tolerance_mm if ft_norm == "hole" else lms - geometric_tolerance_mm
        )
        vc_label = "LMVC" if sys_norm == "ISO" else "VC (at LMC)"
    else:
        departure = 0.0
        virtual_condition = None
        vc_label = "Not applicable (RFS / no modifier)"

    bonus_mm = round(departure, 6)
    total_geo_tol_mm = round(geometric_tolerance_mm + bonus_mm, 6)
    max_possible_bonus_mm = round(max_size_mm - min_size_mm, 6) if mod_norm in ("M", "L") else 0.0

    warnings: list[str] = []
    if not in_size_spec:
        warnings.append(
            f"SIZE OUT OF SPEC: actual_size_mm={actual_size_mm} is outside [{min_size_mm}, {max_size_mm}] mm; "
            "part fails size requirement regardless of geometric tolerance."
        )

    return {
        "system": sys_norm,
        "feature_type": ft_norm,
        "modifier": mod_norm,
        "modifier_label": mod_label,
        "min_size_mm": min_size_mm,
        "max_size_mm": max_size_mm,
        "mms_mm": mms,
        "lms_mm": lms,
        "actual_size_mm": actual_size_mm,
        "in_size_spec": in_size_spec,
        "stated_geometric_tolerance_mm": geometric_tolerance_mm,
        "bonus_tolerance_mm": bonus_mm,
        "max_possible_bonus_mm": max_possible_bonus_mm,
        "total_allowable_geometric_tolerance_mm": total_geo_tol_mm if in_size_spec else None,
        "virtual_condition_mm": round(virtual_condition, 6) if virtual_condition is not None else None,
        "virtual_condition_label": vc_label,
        "warnings": warnings,
        "standard": "ISO 2692:2021" if sys_norm == "ISO" else "ASME Y14.5-2018 (R2024)",
    }


# ---------------------------------------------------------------------------
# 7. GD&T Feature Control Frame Verifier — ISO vs ASME
# ---------------------------------------------------------------------------
def verify_gdt_frame(
    characteristic: str,
    tolerance_mm: float,
    system: str = "ISO",
    datums: list[str] | None = None,
    diameter_zone: bool = False,
    material_modifier: str | None = None,
    applied_to: str = "feature_of_size",
    extra_modifiers: list[str] | None = None,
) -> dict[str, Any]:
    """Deterministically verify a GD&T feature control frame under ISO GPS or ASME Y14.5-2018."""
    rules = _load_json("gdt_rules.json")
    sys_norm = system.strip().upper()
    if sys_norm in ("TCVN", "TCVN/ISO", "ISO"):
        sys_norm = "ISO"
    elif sys_norm != "ASME":
        raise ValueError(f"Unsupported GD&T system '{system}'. Use 'ISO' (or 'TCVN/ISO') or 'ASME'.")

    sys_info = rules["systems"][sys_norm]
    chars = rules["characteristics"]

    # Resolve characteristic name or alias
    char_key_raw = characteristic.strip().lower().replace(" ", "_").replace("-", "_")
    char_key: str | None = None
    if char_key_raw in chars:
        char_key = char_key_raw
    else:
        for k, spec in chars.items():
            if char_key_raw in spec.get("aliases", []):
                char_key = k
                break
    if char_key is None:
        raise ValueError(
            f"Unknown GD&T characteristic '{characteristic}'. Valid characteristics: {sorted(chars.keys())}"
        )

    spec = chars[char_key]
    errors: list[str] = []
    warnings: list[str] = []

    if tolerance_mm < 0:
        errors.append(f"Geometric tolerance value must be >= 0 mm, got {tolerance_mm}.")
    elif tolerance_mm == 0 and (material_modifier or "").strip().upper() not in ("M", "MMR", "MMC", "L", "LMR", "LMC"):
        errors.append(
            "Zero geometric tolerance (0.0) is only meaningful with a material modifier Ⓜ (MMR/MMC) or Ⓛ (LMR/LMC)."
        )

    # 1. System validity (ASME Y14.5-2018 removed concentricity & symmetry!)
    if sys_norm == "ASME" and not spec["asme_valid"]:
        errors.append(spec["asme_rejection_reason"])

    # 2. Datum policy enforcement
    datum_list = [d.strip().upper() for d in (datums or []) if d and d.strip()]
    policy = spec["datum_policy"]
    if policy == "forbidden" and datum_list:
        errors.append(
            f"Form characteristic '{char_key}' ({spec['symbol']}) MUST NOT reference any datum (got datums: {datum_list})."
        )
    elif policy == "required" and not datum_list:
        errors.append(
            f"{spec['category'].title()} characteristic '{char_key}' ({spec['symbol']}) REQUIRES at least one datum reference."
        )
    if len(datum_list) != len(set(datum_list)):
        errors.append(f"Duplicate datum letter found in datum reference frame: {datum_list}.")

    # 3. Diameter zone Ø compatibility
    applied_norm = applied_to.strip().lower()
    if diameter_zone:
        if not spec["diameter_zone_allowed"]:
            errors.append(
                f"Diameter tolerance zone 'Ø' is NOT permitted for '{char_key}' ({spec['symbol']})."
            )
        elif char_key == "straightness" and applied_norm == "surface":
            errors.append(
                "Diameter tolerance zone 'Ø' on straightness is ONLY valid for an axis/derived median line, NOT a surface element."
            )

    # 4. Material modifiers (M, L, R) & extra modifiers
    mod_tokens: list[str] = []
    if material_modifier and material_modifier.strip():
        raw_mod = material_modifier.strip().upper()
        for tok in re.split(r"[\s,+]+", raw_mod):
            if tok in ("MMR", "MMC"):
                mod_tokens.append("M")
            elif tok in ("LMR", "LMC"):
                mod_tokens.append("L")
            elif tok == "RPR":
                mod_tokens.append("R")
            elif tok:
                mod_tokens.append(tok)

    extra_tokens = [m.strip().upper() for m in (extra_modifiers or []) if m and m.strip()]

    if "M" in mod_tokens and "L" in mod_tokens:
        errors.append("Cannot combine both M (MMR/MMC) and L (LMR/LMC) on the same tolerance zone.")

    for m_tok in mod_tokens:
        if m_tok == "R":
            if sys_norm == "ASME":
                errors.append(
                    "Reciprocity Requirement Ⓡ (RPR) is an ISO 2692:2021 modifier and is NOT part of ASME Y14.5-2018."
                )
            elif "M" not in mod_tokens and "L" not in mod_tokens:
                errors.append(
                    "Reciprocity Requirement Ⓡ (RPR, ISO 2692:2021) MUST accompany Ⓜ (MMR) or Ⓛ (LMR)."
                )
        elif m_tok in ("M", "L"):
            if not spec["material_modifier_allowed"]:
                errors.append(
                    f"Material modifier '{m_tok}' is NOT permitted for '{char_key}' ({spec['symbol']})."
                )
            elif applied_norm == "surface":
                errors.append(
                    f"Material modifier '{m_tok}' applies ONLY to a Feature of Size (axis/center plane), NOT a single surface."
                )
        else:
            errors.append(f"Unrecognized material modifier '{m_tok}'. Use M (MMR/MMC), L (LMR/LMC), or R (RPR in ISO).")

    # Check system-specific extra modifiers (e.g., E vs I)
    for em in extra_tokens:
        if sys_norm == "ISO" and em == "I":
            errors.append(
                "Modifier Ⓘ (Independency) is an ASME Y14.5-2018 modifier; ISO 8015 already defaults to Independency (use Ⓔ for Envelope)."
            )
        elif sys_norm == "ASME" and em == "E":
            errors.append(
                "Modifier Ⓔ (Envelope) is an ISO 14405-1 modifier; ASME Y14.5-2018 already defaults to Rule #1 Envelope (use Ⓘ for Independency)."
            )
        elif em not in sys_info["valid_modifiers"]:
            warnings.append(f"Modifier '{em}' is not in the standard {sys_norm} modifier list: {sys_info['valid_modifiers']}.")

    return {
        "valid": len(errors) == 0,
        "system": sys_norm,
        "default_principle": sys_info["default_principle"],
        "principle_override": sys_info["principle_override"],
        "characteristic": char_key,
        "symbol": spec["symbol"],
        "name_vi": spec["name_vi"],
        "category": spec["category"],
        "tolerance_mm": tolerance_mm,
        "diameter_zone": diameter_zone,
        "material_modifiers": mod_tokens,
        "extra_modifiers": extra_tokens,
        "datums": datum_list,
        "applied_to": applied_norm,
        "errors": errors,
        "warnings": warnings,
        "governing_standards": sys_info["governing_standards"],
    }


# ---------------------------------------------------------------------------
# 8. Surface Texture Lookup — TCVN 5120/2511/5707:2007 & ISO 21920-1..3:2021
# ---------------------------------------------------------------------------
def lookup_surface_texture(
    ra_um: float | None = None,
    n_grade: str | None = None,
    legacy_tcvn_class: int | None = None,
    process: str | None = None,
    application: str | None = None,
) -> dict[str, Any]:
    """Look up surface texture parameters, cut-off lengths, N-grades, legacy TCVN 2511:1995 classes, or process/application ranges."""
    data = _load_json("surface_texture.json")
    warnings = [data["metadata"]["warning"]]

    if all(x is None for x in (ra_um, n_grade, legacy_tcvn_class, process, application)):
        raise ValueError(
            "Provide at least one parameter: ra_um, n_grade, legacy_tcvn_class, process, or application."
        )

    result: dict[str, Any] = {
        "standards_vn": data["metadata"]["standards_vn"],
        "latest_iso": data["metadata"]["latest_iso"],
        "warnings": warnings,
    }

    target_ra: float | None = ra_um

    if n_grade is not None:
        ng = n_grade.strip().upper()
        matched_n = next((row for row in data["iso1302_n_grades"] if row["grade"] == ng), None)
        if matched_n is None:
            raise ValueError(f"Invalid ISO 1302 roughness grade '{n_grade}'. Use N1..N12.")
        result["n_grade"] = matched_n
        if target_ra is None:
            target_ra = matched_n["ra_um"]

    if legacy_tcvn_class is not None:
        matched_leg = next(
            (row for row in data["tcvn_2511_1995_legacy_classes"] if row["class_no"] == legacy_tcvn_class),
            None,
        )
        if matched_leg is None:
            raise ValueError(f"Invalid legacy TCVN 2511:1995 class '{legacy_tcvn_class}'. Valid classes: 1..14.")
        result["legacy_tcvn_2511_1995"] = matched_leg
        warnings.append(
            f"TCVN 2511:1995 Class {legacy_tcvn_class} is SUPERSEDED — convert to explicit Ra <= {matched_leg['ra_max_um']} um "
            f"(or Rz <= {matched_leg['rz_max_um']} um) per TCVN 5707:2007 / ISO 21920-1:2021."
        )
        if target_ra is None:
            target_ra = matched_leg["ra_max_um"]

    if target_ra is not None:
        if target_ra <= 0:
            raise ValueError(f"ra_um must be > 0, got {target_ra}.")
        preferred = data["ra_preferred_series_um"]
        nearest_ra = min(preferred, key=lambda v: abs(v - target_ra))
        cutoff = next(
            (
                c
                for c in data["cutoff_sampling_lengths_iso4288_21920"]
                if c["ra_lower_excl_um"] < target_ra <= c["ra_upper_incl_um"]
            ),
            None,
        )
        matching_n = min(data["iso1302_n_grades"], key=lambda row: abs(row["ra_um"] - target_ra))
        capable_processes = [
            p["process"]
            for p in data["machining_processes"]
            if p["ra_min_um"] <= target_ra <= p["ra_max_um"]
        ]
        result["ra_query_um"] = target_ra
        result["nearest_preferred_ra_um"] = nearest_ra
        result["nearest_n_grade"] = matching_n["grade"]
        result["cutoff_and_evaluation_mm"] = (
            {"lr_mm": cutoff["lr_mm"], "ln_mm": cutoff["ln_mm"]} if cutoff else None
        )
        result["capable_processes"] = capable_processes

    if process is not None:
        proc_key = process.strip().lower().replace(" ", "_")
        matched_proc = next(
            (p for p in data["machining_processes"] if p["process"] == proc_key), None
        )
        if matched_proc is None:
            valid_procs = [p["process"] for p in data["machining_processes"]]
            raise ValueError(f"Unknown process '{process}'. Valid processes: {valid_procs}")
        result["process"] = matched_proc

    if application is not None:
        app_key = application.strip().lower().replace(" ", "_")
        matched_app = next(
            (a for a in data["functional_recommendations"] if a["application"] == app_key),
            None,
        )
        if matched_app is None:
            valid_apps = [a["application"] for a in data["functional_recommendations"]]
            raise ValueError(f"Unknown application '{application}'. Valid applications: {valid_apps}")
        result["application_recommendation"] = matched_app

    return result


# ---------------------------------------------------------------------------
# 9. Hybrid FTS5 BM25 Clause Search
# ---------------------------------------------------------------------------
def search_standards_clauses(
    query: str,
    system: str | None = None,
    domain: str | None = None,
    limit: int = 5,
    db_path: Path | str | None = None,
) -> dict[str, Any]:
    """Search verified standard clauses using SQLite FTS5 BM25 + exact standard-code boosting."""
    return search_clauses(query=query, system=system, domain=domain, limit=limit, db_path=db_path)


__all__ = [
    "calc_bearing_life",
    "calc_bolted_joint",
    "calc_bonus_tolerance",
    "calc_four_bar_linkage",
    "calc_gear_geometry_forces",
    "calc_gearbox_housing_dims",
    "calc_mechanism_kinematics",
    "calc_shaft_design",
    "calc_taper",
    "calc_vbelt_drive",
    "get_drawing_review_checklist",
    "lookup_bearing_fit",
    "lookup_fit",
    "lookup_gear_accuracy",
    "lookup_general_tolerance",
    "lookup_key_keyway",
    "lookup_machine_joint_fit",
    "lookup_material",
    "lookup_mechanism",
    "lookup_metric_thread",
    "lookup_spline_fit",
    "lookup_standard_taper",
    "lookup_surface_texture",
    "lookup_tolerance_zone",
    "resolve_standard",
    "search_standards_clauses",
    "solve_dimension_chain",
    "verify_gdt_frame",
]
