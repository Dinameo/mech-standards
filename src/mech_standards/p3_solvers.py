"""Deterministic Stage 4 (P3 — Final Stage) mechanism catalog & kinematic solvers.

Synthesized and cross-verified from:
- Neil Sclater, Mechanisms and Mechanical Devices Sourcebook, 5th Edition (McGraw-Hill, 2011)
- Budynas & Nisbett, Shigley's Mechanical Engineering Design (Ch. 8 — Power Screws)
- ISO 2901:2016 (ISO metric trapezoidal screw threads)

Covers:
1. lookup_mechanism          — Bilingual (EN/VI) catalog lookup & strict filter search across 39 mechanisms (7 families)
2. calc_four_bar_linkage     — Grashof classification, extreme transmission angles, and exact loop-closure kinematics
3. calc_mechanism_kinematics — Deterministic kinematic & force solvers for external Geneva wheel, slider-crank, and power screw
"""

from __future__ import annotations

import json
import math
import re
from functools import lru_cache
from importlib import resources
from typing import Any

from mech_standards.db import fold_vietnamese

_MECHANISM_TYPES: tuple[str, ...] = ("geneva_external", "slider_crank", "power_screw")
_ASSEMBLY_MODES: tuple[str, ...] = ("open", "crossed")


@lru_cache(maxsize=4)
def _load_p3_json(filename: str) -> dict[str, Any]:
    text = (
        resources.files("mech_standards.data")
        .joinpath(filename)
        .read_text(encoding="utf-8")
    )
    return json.loads(text)


def _norm_token(val: str) -> str:
    return re.sub(r"[\s\-/]+", "_", val.strip().lower())


def _require_finite_float(value: Any, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"{name} must be a finite number, got {value!r}.")
    fval = float(value)
    if not math.isfinite(fval):
        raise ValueError(f"{name} must be a finite number, got {value!r}.")
    return fval


def _require_positive_float(value: Any, name: str) -> float:
    fval = _require_finite_float(value, name)
    if fval <= 0.0:
        raise ValueError(f"{name} must be > 0, got {fval}.")
    return fval


def _require_int_ge(value: Any, name: str, minimum: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"{name} must be an integer >= {minimum}, got {value!r}.")
    if value < minimum:
        raise ValueError(f"{name} must be >= {minimum}, got {value}.")
    return value


def _clamp(value: float, lo: float = -1.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, value))


def _wrap_deg_180(angle_deg: float) -> float:
    """Wrap an angle in degrees to (-180, 180]."""
    wrapped = (angle_deg + 180.0) % 360.0 - 180.0
    if wrapped <= -180.0:
        return 180.0
    return wrapped


@lru_cache(maxsize=1)
def _catalog_vocabularies() -> dict[str, list[str]]:
    data = _load_p3_json("mechanisms_catalog.json")
    mechs = data["mechanisms"]
    return {
        "categories": sorted({m["category"] for m in mechs}),
        "input_motions": sorted({m["input_motion"] for m in mechs}),
        "output_motions": sorted({m["output_motion"] for m in mechs}),
        "motion_conversions": sorted(
            {tag for m in mechs for tag in m["motion_conversion"]}
        ),
    }


def _score_mechanism(entry: dict[str, Any], folded_query: str, tokens: list[str]) -> float:
    id_text = fold_vietnamese(entry["id"]).lower()
    name_en = fold_vietnamese(entry["name_en"]).lower()
    name_vi = fold_vietnamese(entry["name_vi"]).lower()
    cat_text = fold_vietnamese(entry["category"]).lower()
    conv_text = " ".join(fold_vietnamese(t).lower() for t in entry["motion_conversion"])
    body_parts = [
        entry["input_motion"],
        entry["output_motion"],
        entry["summary_en"],
        entry["summary_vi"],
        *entry["governing_relations"],
        *entry["pros"],
        *entry["cons"],
        *entry["design_cautions"],
        *entry["typical_applications"],
        entry["source_ref"],
    ]
    body_text = fold_vietnamese(" ".join(body_parts)).lower()

    score = 0.0
    if folded_query in id_text or folded_query in name_en or folded_query in name_vi:
        score += 12.0
    elif folded_query in body_text:
        score += 4.0

    id_words = set(re.findall(r"[\w]+", id_text))
    name_words = set(re.findall(r"[\w]+", f"{name_en} {name_vi}"))
    meta_words = set(re.findall(r"[\w]+", f"{cat_text} {conv_text}"))
    body_words = set(re.findall(r"[\w]+", body_text))

    for tok in tokens:
        if tok in id_words or tok in name_words:
            score += 5.0
        elif tok in meta_words:
            score += 3.5
        elif tok in body_words:
            score += 1.5
        elif len(tok) >= 4 and (
            tok in id_text or tok in name_en or tok in name_vi or tok in body_text
        ):
            score += 1.0

    return score


# ---------------------------------------------------------------------------
# 1. Mechanism Catalog Lookup & Bilingual Search
# ---------------------------------------------------------------------------
def lookup_mechanism(
    mechanism_id: str | None = None,
    query: str | None = None,
    category: str | None = None,
    input_motion: str | None = None,
    output_motion: str | None = None,
    motion_conversion: str | None = None,
    limit: int = 10,
) -> dict[str, Any]:
    """Look up mechanical mechanisms by exact ID, strict motion/category filters, or bilingual EN/VI query."""
    limit_val = _require_int_ge(limit, "limit", 1)
    if limit_val > 100:
        raise ValueError(f"limit must be between 1 and 100, got {limit_val}.")

    data = _load_p3_json("mechanisms_catalog.json")
    all_mechs: list[dict[str, Any]] = data["mechanisms"]
    vocab = _catalog_vocabularies()

    cat_norm: str | None = None
    if category is not None:
        cat_norm = _norm_token(category)
        if cat_norm not in vocab["categories"]:
            raise ValueError(
                f"Unknown category '{category}'. Valid categories: {vocab['categories']}"
            )

    in_norm: str | None = None
    if input_motion is not None:
        in_norm = _norm_token(input_motion)
        if in_norm not in vocab["input_motions"]:
            raise ValueError(
                f"Unknown input_motion '{input_motion}'. Valid input_motions: {vocab['input_motions']}"
            )

    out_norm: str | None = None
    if output_motion is not None:
        out_norm = _norm_token(output_motion)
        if out_norm not in vocab["output_motions"]:
            raise ValueError(
                f"Unknown output_motion '{output_motion}'. Valid output_motions: {vocab['output_motions']}"
            )

    conv_norm: str | None = None
    if motion_conversion is not None:
        conv_norm = _norm_token(motion_conversion)
        if conv_norm not in vocab["motion_conversions"]:
            raise ValueError(
                f"Unknown motion_conversion '{motion_conversion}'. "
                f"Valid motion_conversions: {vocab['motion_conversions']}"
            )

    if mechanism_id is not None:
        mid_norm = _norm_token(mechanism_id)
        if not mid_norm:
            raise ValueError("mechanism_id must not be empty.")
        matched = next((m for m in all_mechs if m["id"] == mid_norm), None)
        if matched is None:
            hints = [m["id"] for m in all_mechs if mid_norm in m["id"] or m["id"] in mid_norm][:5]
            hint_str = f" Close matches: {hints}." if hints else ""
            raise ValueError(
                f"Unknown mechanism_id '{mechanism_id}'.{hint_str} "
                f"Valid categories to browse: {vocab['categories']}. "
                "Use query or category/motion filters to discover mechanism IDs."
            )
        # If filters were also passed, check they are consistent with the requested ID
        if cat_norm and matched["category"] != cat_norm:
            raise ValueError(
                f"mechanism_id '{mid_norm}' belongs to category '{matched['category']}', not '{cat_norm}'."
            )
        if in_norm and matched["input_motion"] != in_norm:
            raise ValueError(
                f"mechanism_id '{mid_norm}' has input_motion '{matched['input_motion']}', not '{in_norm}'."
            )
        if out_norm and matched["output_motion"] != out_norm:
            raise ValueError(
                f"mechanism_id '{mid_norm}' has output_motion '{matched['output_motion']}', not '{out_norm}'."
            )
        if conv_norm and conv_norm not in matched["motion_conversion"]:
            raise ValueError(
                f"mechanism_id '{mid_norm}' does not have motion_conversion '{conv_norm}' "
                f"(has {matched['motion_conversion']})."
            )
        return {
            "mode": "exact_id",
            "query": query,
            "filters": {
                "mechanism_id": mid_norm,
                "category": cat_norm,
                "input_motion": in_norm,
                "output_motion": out_norm,
                "motion_conversion": conv_norm,
            },
            "catalog_total": len(all_mechs),
            "total_matched": 1,
            "mechanism": matched,
            "mechanisms": [matched],
            "available_categories": vocab["categories"],
            "available_input_motions": vocab["input_motions"],
            "available_output_motions": vocab["output_motions"],
            "available_motion_conversions": vocab["motion_conversions"],
            "source": data["metadata"]["source"],
        }

    candidates = [
        m
        for m in all_mechs
        if (cat_norm is None or m["category"] == cat_norm)
        and (in_norm is None or m["input_motion"] == in_norm)
        and (out_norm is None or m["output_motion"] == out_norm)
        and (conv_norm is None or conv_norm in m["motion_conversion"])
    ]

    if query is not None:
        folded_q = fold_vietnamese(query).strip().lower()
        tokens = re.findall(r"[\w]+", folded_q, flags=re.UNICODE)
        if not tokens:
            raise ValueError("query must contain at least one searchable word.")
        scored: list[tuple[float, dict[str, Any]]] = []
        for entry in candidates:
            s = _score_mechanism(entry, folded_q, tokens)
            if s > 0.0:
                scored.append((s, entry))
        scored.sort(key=lambda item: (-item[0], item[1]["id"]))
        ranked_mechs = [
            {**entry, "relevance_score": round(score, 2)}
            for score, entry in scored[:limit_val]
        ]
        total_matched = len(scored)
        mode = "search"
    else:
        candidates_sorted = sorted(candidates, key=lambda m: (m["category"], m["id"]))
        ranked_mechs = candidates_sorted[:limit_val]
        total_matched = len(candidates_sorted)
        mode = "filter" if any(x is not None for x in (cat_norm, in_norm, out_norm, conv_norm)) else "browse"

    return {
        "mode": mode,
        "query": query,
        "filters": {
            "mechanism_id": None,
            "category": cat_norm,
            "input_motion": in_norm,
            "output_motion": out_norm,
            "motion_conversion": conv_norm,
        },
        "catalog_total": len(all_mechs),
        "total_matched": total_matched,
        "returned_count": len(ranked_mechs),
        "mechanisms": ranked_mechs,
        "available_categories": vocab["categories"],
        "available_input_motions": vocab["input_motions"],
        "available_output_motions": vocab["output_motions"],
        "available_motion_conversions": vocab["motion_conversions"],
        "source": data["metadata"]["source"],
    }


# ---------------------------------------------------------------------------
# 2. Four-Bar Linkage Grashof Classification & Exact Loop-Closure Solver
# ---------------------------------------------------------------------------
def calc_four_bar_linkage(
    ground_mm: float,
    input_link_mm: float,
    coupler_mm: float,
    output_link_mm: float,
    crank_angle_deg: float | None = None,
    assembly_mode: str = "open",
) -> dict[str, Any]:
    """Classify a planar four-bar linkage by Grashof's law, compute extreme transmission angles, and solve exact loop-closure position."""
    l1 = _require_positive_float(ground_mm, "ground_mm")
    l2 = _require_positive_float(input_link_mm, "input_link_mm")
    l3 = _require_positive_float(coupler_mm, "coupler_mm")
    l4 = _require_positive_float(output_link_mm, "output_link_mm")

    mode_norm = assembly_mode.strip().lower()
    if mode_norm not in _ASSEMBLY_MODES:
        raise ValueError(
            f"Invalid assembly_mode '{assembly_mode}'. Valid modes: {list(_ASSEMBLY_MODES)}."
        )

    theta2_deg: float | None = None
    if crank_angle_deg is not None:
        theta2_deg = _require_finite_float(crank_angle_deg, "crank_angle_deg")

    links = [l1, l2, l3, l4]
    sorted_links = sorted(links)
    s, p, q, l_max = sorted_links
    sum_other_3 = s + p + q
    if l_max >= sum_other_3 - 1e-12:
        raise ValueError(
            f"Four-bar closure inequality violated: longest link ({l_max} mm) must be strictly less than "
            f"sum of the other three links ({sum_other_3} mm)."
        )

    sl_sum = s + l_max
    pq_sum = p + q
    grashof_diff = sl_sum - pq_sum  # < 0: Grashof, == 0: change-point, > 0: non-Grashof

    warnings: list[str] = []
    if abs(grashof_diff) <= 1e-9:
        grashof_regime = "change_point"
        mechanism_class = "change_point"
        shortest_link_role = "change_point_ambiguous"
        input_can_rotate_360 = (abs(l1 - l2) >= abs(l3 - l4) - 1e-9) and (
            (l1 + l2) <= (l3 + l4) + 1e-9
        )
        warnings.append(
            "Change-point mechanism (s + l = p + q): all four links become collinear at dead center "
            "and may switch assembly branch unless guided by inertia, springs, or an auxiliary link."
        )
    elif grashof_diff < 0.0:
        grashof_regime = "grashof"
        # Under strict Grashof (s + l < p + q), shortest link s is strictly unique.
        if abs(l2 - s) <= 1e-12:
            mechanism_class = "crank_rocker"
            shortest_link_role = "input_link_L2"
            input_can_rotate_360 = True
        elif abs(l1 - s) <= 1e-12:
            mechanism_class = "double_crank_drag_link"
            shortest_link_role = "ground_L1"
            input_can_rotate_360 = True
        elif abs(l3 - s) <= 1e-12:
            mechanism_class = "double_rocker_grashof"
            shortest_link_role = "coupler_L3"
            input_can_rotate_360 = False
        else:
            mechanism_class = "rocker_crank"
            shortest_link_role = "output_link_L4"
            input_can_rotate_360 = False
    else:
        grashof_regime = "non_grashof"
        mechanism_class = "non_grashof_triple_rocker"
        shortest_link_role = "none_non_grashof"
        input_can_rotate_360 = False

    transmission_angles: dict[str, Any] | None = None
    if mechanism_class in ("crank_rocker", "double_crank_drag_link"):
        d_min = abs(l1 - l2)
        d_max = l1 + l2
        cos_mu_at_dmin = _clamp((l3 * l3 + l4 * l4 - d_min * d_min) / (2.0 * l3 * l4))
        cos_mu_at_dmax = _clamp((l3 * l3 + l4 * l4 - d_max * d_max) / (2.0 * l3 * l4))
        mu_at_0 = math.degrees(math.acos(cos_mu_at_dmin))
        mu_at_180 = math.degrees(math.acos(cos_mu_at_dmax))
        mu_min = min(mu_at_0, mu_at_180)
        mu_max = max(mu_at_0, mu_at_180)
        min_effective_mu = min(mu_min, 180.0 - mu_max)
        meets_40_140 = (mu_min >= 40.0) and (mu_max <= 140.0)
        if not meets_40_140:
            warnings.append(
                f"Poor force transmission: extreme transmission angles [{mu_min:.2f} deg, {mu_max:.2f} deg] "
                "violate the recommended [40 deg, 140 deg] operating window (binding/jamming risk)."
            )
        transmission_angles = {
            "mu_at_crank_0_deg": round(mu_at_0, 6),
            "mu_at_crank_180_deg": round(mu_at_180, 6),
            "mu_min_deg": round(mu_min, 6),
            "mu_max_deg": round(mu_max, 6),
            "min_effective_acute_deg": round(min_effective_mu, 6),
            "passes_40_to_140_deg_rule": meets_40_140,
        }

    position_analysis: dict[str, Any] | None = None
    if theta2_deg is not None:
        theta2_rad = math.radians(theta2_deg)
        ax = l2 * math.cos(theta2_rad)
        ay = l2 * math.sin(theta2_rad)
        dx = l1 - ax
        dy = -ay
        bd = math.hypot(dx, dy)

        min_reach = abs(l3 - l4)
        max_reach = l3 + l4
        if bd < min_reach - 1e-12 or bd > max_reach + 1e-12:
            raise ValueError(
                f"Linkage cannot assemble at crank_angle_deg={theta2_deg}: diagonal BD = {bd:.6f} mm "
                f"is outside reachable triangle bounds [|L3 - L4| = {min_reach:.6f}, L3 + L4 = {max_reach:.6f}] mm."
            )
        if bd <= 1e-12:
            raise ValueError(
                f"Singular fold configuration at crank_angle_deg={theta2_deg}: crank pin A coincides with "
                "ground pivot O4 (BD = 0 mm), leaving coupler angle indeterminate."
            )

        phi = math.atan2(dy, dx)
        cos_alpha = _clamp((l3 * l3 + bd * bd - l4 * l4) / (2.0 * l3 * bd))
        alpha = math.acos(cos_alpha)
        theta3_rad = phi + alpha if mode_norm == "open" else phi - alpha

        bx = ax + l3 * math.cos(theta3_rad)
        by = ay + l3 * math.sin(theta3_rad)
        theta4_rad = math.atan2(by, bx - l1)

        cos_mu = _clamp((l3 * l3 + l4 * l4 - bd * bd) / (2.0 * l3 * l4))
        mu_deg = math.degrees(math.acos(cos_mu))

        # Exact loop-closure residual check: L2*e^(i*th2) + L3*e^(i*th3) - L1 - L4*e^(i*th4) == 0
        res_x = (l2 * math.cos(theta2_rad) + l3 * math.cos(theta3_rad)) - (
            l1 + l4 * math.cos(theta4_rad)
        )
        res_y = (l2 * math.sin(theta2_rad) + l3 * math.sin(theta3_rad)) - (
            l4 * math.sin(theta4_rad)
        )
        residual_mm = math.hypot(res_x, res_y)

        if mu_deg < 40.0 or mu_deg > 140.0:
            msg = (
                f"Instantaneous transmission angle mu = {mu_deg:.2f} deg at crank_angle_deg={theta2_deg} "
                "is outside the recommended [40 deg, 140 deg] range."
            )
            if msg not in warnings:
                warnings.append(msg)

        position_analysis = {
            "crank_angle_deg": round(theta2_deg, 6),
            "assembly_mode": mode_norm,
            "diagonal_bd_mm": round(bd, 6),
            "coupler_angle_theta3_deg": round(_wrap_deg_180(math.degrees(theta3_rad)), 6),
            "output_angle_theta4_deg": round(_wrap_deg_180(math.degrees(theta4_rad)), 6),
            "transmission_angle_mu_deg": round(mu_deg, 6),
            "joint_a_mm": {"x": round(ax, 6), "y": round(ay, 6)},
            "joint_b_mm": {"x": round(bx, 6), "y": round(by, 6)},
            "loop_closure_residual_mm": residual_mm,
        }

    return {
        "links_mm": {
            "ground_L1": l1,
            "input_L2": l2,
            "coupler_L3": l3,
            "output_L4": l4,
        },
        "grashof": {
            "shortest_s_mm": s,
            "longest_l_mm": l_max,
            "other_p_mm": p,
            "other_q_mm": q,
            "s_plus_l_mm": round(sl_sum, 6),
            "p_plus_q_mm": round(pq_sum, 6),
            "margin_pq_minus_sl_mm": round(pq_sum - sl_sum, 6),
            "regime": grashof_regime,
            "mechanism_class": mechanism_class,
            "shortest_link_role": shortest_link_role,
            "input_can_rotate_360": input_can_rotate_360,
        },
        "extreme_transmission_angles": transmission_angles,
        "position_analysis": position_analysis,
        "warnings": warnings,
        "source_ref": "Neil Sclater, 5th Ed., Ch. 1 (p. 7) & Ch. 5 (Four-Bar Linkages & Optimum Force Transmission, pp. 90, 121-123)",
    }


# ---------------------------------------------------------------------------
# 3. Classic Mechanism Kinematics & Force Solvers
# ---------------------------------------------------------------------------
def _solve_geneva_external(
    n_slots: int | None,
    crank_radius_mm: float | None,
    crank_rpm: float | None,
) -> dict[str, Any]:
    if n_slots is None or crank_radius_mm is None or crank_rpm is None:
        raise ValueError(
            "mechanism_type='geneva_external' requires n_slots (int >= 3), "
            "crank_radius_mm (> 0), and crank_rpm (> 0)."
        )
    n = _require_int_ge(n_slots, "n_slots", 3)
    r = _require_positive_float(crank_radius_mm, "crank_radius_mm")
    rpm = _require_positive_float(crank_rpm, "crank_rpm")

    beta0 = math.pi / n
    sin_b = math.sin(beta0)
    tan_b = math.tan(beta0)
    cot_b = 1.0 / tan_b

    m = 1.0 / sin_b
    center_distance = r * m
    wheel_radius = r * cot_b  # == sqrt(C^2 - R^2)
    min_slot_depth_centerline = wheel_radius - (center_distance - r)

    wheel_index_angle_deg = 360.0 / n
    crank_indexing_angle_deg = 180.0 - 360.0 / n
    crank_dwell_angle_deg = 180.0 + 360.0 / n
    indexing_ratio = 0.5 - 1.0 / n
    dwell_ratio = 0.5 + 1.0 / n

    omega1 = 2.0 * math.pi * rpm / 60.0
    max_omega_ratio = sin_b / (1.0 - sin_b)
    max_wheel_omega = omega1 * max_omega_ratio

    entry_alpha_ratio = tan_b
    entry_alpha = (omega1 ** 2) * entry_alpha_ratio

    k_term = (1.0 + m * m) / (4.0 * m)
    cos_theta_peak = _clamp(math.sqrt(k_term * k_term + 2.0) - k_term, -1.0, 1.0)
    theta_peak_rad = math.acos(cos_theta_peak)
    sin_theta_peak = math.sin(theta_peak_rad)
    denom_peak = 1.0 + m * m - 2.0 * m * cos_theta_peak
    max_alpha_ratio = (m * (m * m - 1.0) * sin_theta_peak) / (denom_peak ** 2)
    max_wheel_alpha = (omega1 ** 2) * max_alpha_ratio

    warnings: list[str] = []
    if n == 3:
        warnings.append(
            "HIGH SHOCK WARNING: 3-slot external Geneva wheel experiences extreme peak angular acceleration "
            f"({max_alpha_ratio:.2f} * omega1^2) and impact jerk; Neil Sclater Ch. 7 advises n >= 4 for most drives."
        )
    elif n > 18:
        warnings.append(
            f"Large slot count (n = {n} > 18) yields a very large wheel diameter relative to crank radius "
            f"(C/R = {m:.3f}); consider a star-wheel or cam indexer."
        )

    return {
        "mechanism_type": "geneva_external",
        "inputs": {
            "n_slots": n,
            "crank_radius_mm": r,
            "crank_rpm": rpm,
        },
        "geometry": {
            "half_angle_beta0_deg": round(math.degrees(beta0), 6),
            "ratio_m": round(m, 6),
            "center_distance_mm": round(center_distance, 6),
            "wheel_radius_mm": round(wheel_radius, 6),
            "min_slot_depth_centerline_mm": round(min_slot_depth_centerline, 6),
            "slot_depth_note": (
                "Centerline radial travel from wheel pitch radius R_w to innermost pin center (C - R). "
                "Add drive-pin/roller radius r_p plus bottom clearance (typically 1-2 mm) for physical slot depth, "
                "and outer diameter D = 2*sqrt(r_p^2 + R_w^2)."
            ),
        },
        "timing": {
            "wheel_index_angle_deg": round(wheel_index_angle_deg, 6),
            "crank_indexing_angle_deg": round(crank_indexing_angle_deg, 6),
            "crank_dwell_angle_deg": round(crank_dwell_angle_deg, 6),
            "indexing_ratio": round(indexing_ratio, 6),
            "dwell_ratio": round(dwell_ratio, 6),
        },
        "kinematics": {
            "crank_omega_rad_s": round(omega1, 6),
            "max_wheel_omega_ratio": round(max_omega_ratio, 6),
            "max_wheel_omega_rad_s": round(max_wheel_omega, 6),
            "entry_exit_alpha_ratio": round(entry_alpha_ratio, 6),
            "entry_exit_alpha_rad_s2": round(entry_alpha, 6),
            "peak_alpha_crank_angle_deg": round(math.degrees(theta_peak_rad), 6),
            "max_wheel_alpha_ratio": round(max_alpha_ratio, 6),
            "max_wheel_alpha_rad_s2": round(max_wheel_alpha, 6),
        },
        "warnings": warnings,
        "source_ref": "Neil Sclater, 5th Ed., Ch. 7 (Kinematics of External Geneva Wheels, Table I & II, pp. 198-200)",
    }


def _solve_slider_crank(
    crank_radius_mm: float | None,
    rod_length_mm: float | None,
    crank_angle_deg: float,
    offset_mm: float,
    crank_rpm: float | None,
) -> dict[str, Any]:
    if crank_radius_mm is None or rod_length_mm is None:
        raise ValueError(
            "mechanism_type='slider_crank' requires crank_radius_mm (> 0) and rod_length_mm (> 0)."
        )
    r = _require_positive_float(crank_radius_mm, "crank_radius_mm")
    l_rod = _require_positive_float(rod_length_mm, "rod_length_mm")
    theta_deg = _require_finite_float(crank_angle_deg, "crank_angle_deg")
    e = _require_finite_float(offset_mm, "offset_mm")

    if l_rod <= r + abs(e) + 1e-12:
        raise ValueError(
            f"Slider-crank rotatability violated: rod_length_mm ({l_rod} mm) must be strictly greater than "
            f"crank_radius_mm + |offset_mm| ({r + abs(e)} mm) for full 360-degree crank rotation."
        )

    rpm_val: float | None = None
    if crank_rpm is not None:
        rpm_val = _require_positive_float(crank_rpm, "crank_rpm")

    lam = r / l_rod
    ecc_ratio = e / l_rod

    x_max = math.sqrt((l_rod + r) ** 2 - e * e)
    x_min = math.sqrt((l_rod - r) ** 2 - e * e)
    stroke = x_max - x_min

    gamma1 = math.asin(e / (l_rod + r))
    gamma2 = math.asin(e / (l_rod - r))
    theta_ext_deg = math.degrees(gamma1)
    theta_ret_deg = 180.0 + math.degrees(gamma2)

    delta_theta_1 = theta_ret_deg - theta_ext_deg  # 180 + (gamma2 - gamma1)
    delta_theta_2 = 360.0 - delta_theta_1          # 180 - (gamma2 - gamma1)
    slow_angle = max(delta_theta_1, delta_theta_2)
    fast_angle = min(delta_theta_1, delta_theta_2)
    time_ratio_q = slow_angle / fast_angle

    theta = math.radians(theta_deg)
    sin_beta = _clamp((r * math.sin(theta) - e) / l_rod, -1.0, 1.0)
    beta = math.asin(sin_beta)
    cos_beta = math.cos(beta)
    tan_beta = sin_beta / cos_beta

    x_mm = r * math.cos(theta) + l_rod * cos_beta
    disp_from_tdc = x_max - x_mm

    kinematics_block: dict[str, Any] | None = None
    if rpm_val is not None:
        omega = 2.0 * math.pi * rpm_val / 60.0
        r_m = r / 1000.0
        l_m = l_rod / 1000.0

        beta_dot = (r_m * omega * math.cos(theta)) / (l_m * cos_beta)
        beta_ddot = (
            (beta_dot ** 2) * sin_beta - (r_m * (omega ** 2) * math.sin(theta)) / l_m
        ) / cos_beta

        v_m_s = -r_m * omega * (math.sin(theta) + math.cos(theta) * tan_beta)
        a_m_s2 = (
            -r_m * (omega ** 2) * math.cos(theta)
            - l_m * beta_ddot * sin_beta
            - l_m * (beta_dot ** 2) * cos_beta
        )
        kinematics_block = {
            "crank_rpm": rpm_val,
            "crank_omega_rad_s": round(omega, 6),
            "slider_velocity_m_s": round(v_m_s, 6),
            "slider_acceleration_m_s2": round(a_m_s2, 6),
            "rod_omega_rad_s": round(beta_dot, 6),
            "rod_alpha_rad_s2": round(beta_ddot, 6),
        }

    warnings: list[str] = []
    if lam > 0.30:
        warnings.append(
            f"High connecting-rod ratio lambda = r/l = {lam:.3f} (> 0.30): elevated slider side thrust "
            "and secondary harmonic shaking forces."
        )

    return {
        "mechanism_type": "slider_crank",
        "inputs": {
            "crank_radius_mm": r,
            "rod_length_mm": l_rod,
            "crank_angle_deg": theta_deg,
            "offset_mm": e,
            "crank_rpm": rpm_val,
        },
        "geometry": {
            "is_offset": abs(e) > 1e-12,
            "rod_ratio_lambda": round(lam, 6),
            "eccentricity_ratio": round(ecc_ratio, 6),
            "extended_dead_center_x_mm": round(x_max, 6),
            "retracted_dead_center_x_mm": round(x_min, 6),
            "stroke_mm": round(stroke, 6),
            "extended_dead_center_angle_deg": round(theta_ext_deg, 6),
            "retracted_dead_center_angle_deg": round(theta_ret_deg, 6),
            "slow_stroke_angle_deg": round(slow_angle, 6),
            "fast_stroke_angle_deg": round(fast_angle, 6),
            "time_ratio_q": round(time_ratio_q, 6),
        },
        "position": {
            "crank_angle_deg": round(theta_deg, 6),
            "rod_angle_beta_deg": round(math.degrees(beta), 6),
            "slider_displacement_x_mm": round(x_mm, 6),
            "displacement_from_tdc_mm": round(disp_from_tdc, 6),
        },
        "kinematics": kinematics_block,
        "warnings": warnings,
        "source_ref": "Neil Sclater, 5th Ed., Ch. 5 (Design of Slider-Crank Mechanisms, p. 129)",
    }


def _solve_power_screw(
    pitch_diameter_mm: float | None,
    pitch_mm: float | None,
    axial_load_n: float | None,
    friction_coeff: float | None,
    starts: int,
    thread_angle_deg: float,
    collar_friction_coeff: float,
    collar_diameter_mm: float | None,
) -> dict[str, Any]:
    if (
        pitch_diameter_mm is None
        or pitch_mm is None
        or axial_load_n is None
        or friction_coeff is None
    ):
        raise ValueError(
            "mechanism_type='power_screw' requires pitch_diameter_mm (> 0), pitch_mm (> 0), "
            "axial_load_n (> 0), and friction_coeff (> 0)."
        )

    dm = _require_positive_float(pitch_diameter_mm, "pitch_diameter_mm")
    p = _require_positive_float(pitch_mm, "pitch_mm")
    f_load = _require_positive_float(axial_load_n, "axial_load_n")
    mu = _require_positive_float(friction_coeff, "friction_coeff")
    n_starts = _require_int_ge(starts, "starts", 1)

    theta_n = _require_finite_float(thread_angle_deg, "thread_angle_deg")
    if theta_n < 0.0 or theta_n >= 90.0:
        raise ValueError(f"thread_angle_deg must be in [0, 90), got {theta_n}.")

    mu_c = _require_finite_float(collar_friction_coeff, "collar_friction_coeff")
    if mu_c < 0.0:
        raise ValueError(f"collar_friction_coeff must be >= 0, got {mu_c}.")

    dc: float | None = None
    if collar_diameter_mm is not None:
        dc = _require_positive_float(collar_diameter_mm, "collar_diameter_mm")
    if mu_c > 0.0 and dc is None:
        raise ValueError(
            "collar_diameter_mm (> 0) is required when collar_friction_coeff > 0."
        )

    lead = n_starts * p
    alpha = math.radians(theta_n / 2.0)
    cos_alpha = math.cos(alpha)

    lead_angle_rad = math.atan(lead / (math.pi * dm))
    mu_eff = mu / cos_alpha
    phi_prime_rad = math.atan(mu_eff)

    denom_raise = math.pi * dm * cos_alpha - mu * lead
    if denom_raise <= 0.0:
        raise ValueError(
            f"Power screw raising torque diverges / jams (pi*dm*cos(alpha) = {math.pi * dm * cos_alpha:.4f} "
            f"<= mu*L = {mu * lead:.4f}; lambda + phi' >= 90 deg)."
        )

    t_raise_thread = (f_load * dm / 2000.0) * (
        (math.pi * mu * dm + lead * cos_alpha) / denom_raise
    )
    denom_lower = math.pi * dm * cos_alpha + mu * lead
    t_lower_thread = (f_load * dm / 2000.0) * (
        (math.pi * mu * dm - lead * cos_alpha) / denom_lower
    )
    t_collar = (f_load * mu_c * dc / 2000.0) if (mu_c > 0.0 and dc is not None) else 0.0

    t_raise_total = t_raise_thread + t_collar
    t_lower_total = t_lower_thread + t_collar

    is_self_locking = t_lower_thread > 0.0
    self_locking_margin_deg = math.degrees(phi_prime_rad - lead_angle_rad)

    eta_thread = (f_load * (lead / 1000.0)) / (2.0 * math.pi * t_raise_thread)
    eta_overall = (f_load * (lead / 1000.0)) / (2.0 * math.pi * t_raise_total)

    if abs(theta_n) <= 1e-9:
        profile_hint = "square_thread"
    elif abs(theta_n - 29.0) <= 0.5:
        profile_hint = "acme_29deg"
    elif abs(theta_n - 30.0) <= 0.5:
        profile_hint = "iso_trapezoidal_30deg"
    else:
        profile_hint = "custom_trapezoidal"

    warnings: list[str] = []
    if not is_self_locking:
        warnings.append(
            f"NOT SELF-LOCKING: lead angle ({math.degrees(lead_angle_rad):.2f} deg) >= effective friction angle "
            f"({math.degrees(phi_prime_rad):.2f} deg); axial load can backdrive the screw unless held by a brake."
        )
    elif self_locking_margin_deg < 2.0:
        warnings.append(
            f"Marginal self-locking safety margin ({self_locking_margin_deg:.2f} deg < 2.0 deg): "
            "vibration or reduced lubrication friction could cause unintended backdriving."
        )

    return {
        "mechanism_type": "power_screw",
        "inputs": {
            "pitch_diameter_mm": dm,
            "pitch_mm": p,
            "starts": n_starts,
            "axial_load_n": f_load,
            "friction_coeff": mu,
            "thread_angle_deg": theta_n,
            "collar_friction_coeff": mu_c,
            "collar_diameter_mm": dc,
        },
        "geometry": {
            "thread_profile_hint": profile_hint,
            "lead_mm": round(lead, 6),
            "lead_angle_deg": round(math.degrees(lead_angle_rad), 6),
            "half_thread_angle_deg": round(theta_n / 2.0, 6),
            "effective_friction_coeff": round(mu_eff, 6),
            "effective_friction_angle_deg": round(math.degrees(phi_prime_rad), 6),
        },
        "torques_nm": {
            "raising_thread_nm": round(t_raise_thread, 6),
            "lowering_thread_nm": round(t_lower_thread, 6),
            "collar_nm": round(t_collar, 6),
            "total_raising_nm": round(t_raise_total, 6),
            "total_lowering_nm": round(t_lower_total, 6),
        },
        "self_locking": {
            "is_self_locking": is_self_locking,
            "margin_deg": round(self_locking_margin_deg, 6),
        },
        "efficiency": {
            "thread_efficiency": round(eta_thread, 6),
            "thread_efficiency_pct": round(eta_thread * 100.0, 4),
            "overall_efficiency": round(eta_overall, 6),
            "overall_efficiency_pct": round(eta_overall * 100.0, 4),
        },
        "warnings": warnings,
        "source_ref": "Neil Sclater, 5th Ed., Ch. 1 (p. 4) & Ch. 11 (pp. 293-297); Shigley Ch. 8 Eqs. (8-1..8-6); ISO 2901:2016",
    }


def calc_mechanism_kinematics(
    mechanism_type: str,
    n_slots: int | None = None,
    crank_radius_mm: float | None = None,
    crank_rpm: float | None = None,
    rod_length_mm: float | None = None,
    crank_angle_deg: float = 0.0,
    offset_mm: float = 0.0,
    pitch_diameter_mm: float | None = None,
    pitch_mm: float | None = None,
    axial_load_n: float | None = None,
    friction_coeff: float | None = None,
    starts: int = 1,
    thread_angle_deg: float = 30.0,
    collar_friction_coeff: float = 0.0,
    collar_diameter_mm: float | None = None,
) -> dict[str, Any]:
    """Deterministically solve kinematics & forces for classic mechanisms ('geneva_external', 'slider_crank', or 'power_screw')."""
    if not isinstance(mechanism_type, str) or not mechanism_type.strip():
        raise ValueError(
            f"mechanism_type must be a non-empty string. Valid types: {list(_MECHANISM_TYPES)}."
        )
    mtype = _norm_token(mechanism_type)
    if mtype == "geneva_external":
        return _solve_geneva_external(
            n_slots=n_slots,
            crank_radius_mm=crank_radius_mm,
            crank_rpm=crank_rpm,
        )
    if mtype == "slider_crank":
        return _solve_slider_crank(
            crank_radius_mm=crank_radius_mm,
            rod_length_mm=rod_length_mm,
            crank_angle_deg=crank_angle_deg,
            offset_mm=offset_mm,
            crank_rpm=crank_rpm,
        )
    if mtype == "power_screw":
        return _solve_power_screw(
            pitch_diameter_mm=pitch_diameter_mm,
            pitch_mm=pitch_mm,
            axial_load_n=axial_load_n,
            friction_coeff=friction_coeff,
            starts=starts,
            thread_angle_deg=thread_angle_deg,
            collar_friction_coeff=collar_friction_coeff,
            collar_diameter_mm=collar_diameter_mm,
        )
    raise ValueError(
        f"Unknown mechanism_type '{mechanism_type}'. Valid types: {list(_MECHANISM_TYPES)}."
    )


__all__ = [
    "calc_four_bar_linkage",
    "calc_mechanism_kinematics",
    "lookup_mechanism",
]
