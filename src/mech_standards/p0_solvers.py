"""Deterministic Stage 1 (P0) mechanical design solvers.

Covers:
1. Linear dimension chains (forward worst-case + RSS, inverse equal-tolerance & equal-IT)
2. ISO Metric screw threads & fasteners (ISO 261/724/965-1, ISO 273, DIN 912 / ISO 4762, TCVN 1917)
3. Parallel keys & keyways (DIN 6885-A / TCVN 2261 / ISO 2491 + live ISO 286 limits)
4. Rolling bearing shaft & housing fits (ISO 492 / TCVN 1484 + live ISO 286 limits)
5. Standard machine tool tapers (Morse, ISO 7:24, Brown & Sharpe, Metric 1:20)
6. Common engineering materials lookup
7. Structured HCMUTE + TCVN/ISO drawing review checklist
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
    lookup_it_tolerance as _iso286_lookup_it,
)
from mech_standards.iso286 import (
    lookup_tolerance_zone as _iso286_lookup_zone,
)

# ISO 286-1 / Dung sai lap ghep Table 2.1 tolerance unit multipliers (IT5..IT18)
_IT_UNIT_FACTORS: list[tuple[str, int]] = [
    ("IT5", 7),
    ("IT6", 10),
    ("IT7", 16),
    ("IT8", 25),
    ("IT9", 40),
    ("IT10", 64),
    ("IT11", 100),
    ("IT12", 160),
    ("IT13", 250),
    ("IT14", 400),
    ("IT15", 640),
    ("IT16", 1000),
    ("IT17", 1600),
    ("IT18", 2500),
]

_SQRT3_OVER_2 = math.sqrt(3.0) / 2.0  # 0.8660254037844386
_THREAD_RE = re.compile(
    r"^\s*M\s*(\d+(?:\.\d+)?)\s*(?:[x×*]\s*(\d+(?:\.\d+)?))?\s*$",
    re.IGNORECASE,
)
_NUT_CLASS_RE = re.compile(r"^([4-8])([GH])(?:([4-8])([GH]))?$")
_BOLT_CLASS_RE = re.compile(r"^([3-9])([efgh])(?:([468])([efgh]))?$")


@lru_cache(maxsize=8)
def _load_p0_json(filename: str) -> dict[str, Any]:
    text = (
        resources.files("mech_standards.data")
        .joinpath(filename)
        .read_text(encoding="utf-8")
    )
    return json.loads(text)


def _clean_zero(val: float) -> float:
    return 0.0 if val == 0.0 else val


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


def _fmt_pitch_key(p: float) -> str:
    return f"{p:g}"


# ---------------------------------------------------------------------------
# 1. Dimension Chain Solver (Forward Worst-Case + RSS; Inverse Allocation)
# ---------------------------------------------------------------------------
def _parse_direction(direction: Any) -> int:
    if isinstance(direction, bool):
        raise TypeError(f"Invalid link direction '{direction}'. Use 1 ('increasing') or -1 ('decreasing').")
    if isinstance(direction, (int, float)):
        if direction == 1:
            return 1
        if direction == -1:
            return -1
        raise ValueError(f"Numeric direction must be 1 or -1, got {direction}.")
    s = str(direction).strip().lower()
    if s in ("1", "+1", "+", "increasing", "inc", "tang", "tăng"):
        return 1
    if s in ("-1", "-", "decreasing", "dec", "giam", "giảm"):
        return -1
    raise ValueError(
        f"Invalid link direction '{direction}'. Use 1/'increasing' or -1/'decreasing'."
    )


def solve_dimension_chain(
    links: list[dict[str, Any]],
    mode: str = "forward",
    target_closing_tol_mm: float | None = None,
    allocation_method: str = "equal_it",
    confidence_k: float = 1.0,
) -> dict[str, Any]:
    """Deterministically solve a 1D linear dimension chain (forward stack-up or inverse allocation).

    Args:
        links: List of link dicts with keys:
            - name (str): Link identifier (e.g., 'A1').
            - nominal_mm (float): Nominal dimension > 0.
            - direction (int | str): 1 / 'increasing' or -1 / 'decreasing'.
            - upper_mm (float, optional): Upper deviation ES/es in mm (required for forward mode).
            - lower_mm (float, optional): Lower deviation EI/ei in mm (required for forward mode).
        mode: 'forward' (worst-case + RSS) or 'inverse' / 'allocation'.
        target_closing_tol_mm: Required closing link tolerance T_sigma (mm) in inverse mode.
        allocation_method: 'equal_it' (equal ISO IT grade + compensating link) or 'equal_tolerance'.
        confidence_k: Probabilistic RSS coverage factor (default 1.0 for 3-sigma Gaussian).
    """
    if not isinstance(links, list) or len(links) == 0:
        raise ValueError("links must be a non-empty list of dimension chain link dictionaries.")
    if confidence_k <= 0.0:
        raise ValueError(f"confidence_k must be > 0, got {confidence_k}.")

    mode_norm = mode.strip().lower()
    if mode_norm in ("allocation", "allocate", "inverse"):
        mode_norm = "inverse"
    elif mode_norm != "forward":
        raise ValueError(f"Unsupported mode '{mode}'. Use 'forward' or 'inverse' ('allocation').")

    parsed_links: list[dict[str, Any]] = []
    for idx, raw in enumerate(links):
        if not isinstance(raw, dict):
            raise TypeError(f"Link at index {idx} must be a dict.")
        name = str(raw.get("name") or f"A{idx + 1}")
        if "nominal_mm" not in raw:
            raise ValueError(f"Link '{name}' is missing required 'nominal_mm'.")
        nom = float(raw["nominal_mm"])
        if nom <= 0.0:
            raise ValueError(f"Link '{name}' nominal_mm must be > 0, got {nom}.")
        if "direction" not in raw:
            raise ValueError(f"Link '{name}' is missing required 'direction' (1/-1 or 'increasing'/'decreasing').")
        sign = _parse_direction(raw["direction"])

        entry: dict[str, Any] = {
            "name": name,
            "nominal_mm": nom,
            "direction": sign,
            "direction_label": "increasing" if sign == 1 else "decreasing",
        }
        if mode_norm == "forward":
            if raw.get("upper_mm") is None or raw.get("lower_mm") is None:
                raise ValueError(
                    f"Forward mode requires both 'upper_mm' and 'lower_mm' for link '{name}'."
                )
            upper = float(raw["upper_mm"])
            lower = float(raw["lower_mm"])
            if upper < lower:
                raise ValueError(
                    f"Link '{name}' has upper_mm ({upper}) < lower_mm ({lower})."
                )
            tol = upper - lower
            mid = (upper + lower) / 2.0
            entry.update(
                {
                    "upper_mm": _clean_zero(round(upper, 6)),
                    "lower_mm": _clean_zero(round(lower, 6)),
                    "tolerance_mm": _clean_zero(round(tol, 6)),
                    "mid_deviation_mm": _clean_zero(round(mid, 6)),
                }
            )
        parsed_links.append(entry)

    closing_nom = sum(lk["direction"] * lk["nominal_mm"] for lk in parsed_links)

    if mode_norm == "forward":
        es_sigma = sum(
            lk["upper_mm"] if lk["direction"] == 1 else -lk["lower_mm"]
            for lk in parsed_links
        )
        ei_sigma = sum(
            lk["lower_mm"] if lk["direction"] == 1 else -lk["upper_mm"]
            for lk in parsed_links
        )
        t_sigma = sum(lk["tolerance_mm"] for lk in parsed_links)
        em_sigma = sum(lk["direction"] * lk["mid_deviation_mm"] for lk in parsed_links)
        t_rss = confidence_k * math.sqrt(sum(lk["tolerance_mm"] ** 2 for lk in parsed_links))
        es_rss = em_sigma + t_rss / 2.0
        ei_rss = em_sigma - t_rss / 2.0

        return {
            "mode": "forward",
            "link_count": len(parsed_links),
            "closing_nominal_mm": _clean_zero(round(closing_nom, 6)),
            "worst_case": {
                "upper_mm": _clean_zero(round(es_sigma, 6)),
                "lower_mm": _clean_zero(round(ei_sigma, 6)),
                "tolerance_mm": _clean_zero(round(t_sigma, 6)),
                "max_mm": _clean_zero(round(closing_nom + es_sigma, 6)),
                "min_mm": _clean_zero(round(closing_nom + ei_sigma, 6)),
                "mid_deviation_mm": _clean_zero(round(em_sigma, 6)),
            },
            "probabilistic_rss": {
                "confidence_k": confidence_k,
                "tolerance_mm": _clean_zero(round(t_rss, 6)),
                "upper_mm": _clean_zero(round(es_rss, 6)),
                "lower_mm": _clean_zero(round(ei_rss, 6)),
                "max_mm": _clean_zero(round(closing_nom + es_rss, 6)),
                "min_mm": _clean_zero(round(closing_nom + ei_rss, 6)),
                "mid_deviation_mm": _clean_zero(round(em_sigma, 6)),
            },
            "links": parsed_links,
            "standards": ["TCVN 2244:1999", "ISO 286-1:2010"],
            "source": "Dung sai lap ghep (Ch. 5, p.348-352)",
        }

    # Inverse / tolerance allocation mode
    if target_closing_tol_mm is None or float(target_closing_tol_mm) <= 0.0:
        raise ValueError(
            "Inverse/allocation mode requires target_closing_tol_mm > 0."
        )
    target_tol_mm = float(target_closing_tol_mm)
    target_tol_um = target_tol_mm * 1000.0

    alloc_norm = allocation_method.strip().lower()
    if alloc_norm not in ("equal_it", "equal_tolerance"):
        raise ValueError(
            f"Unsupported allocation_method '{allocation_method}'. Use 'equal_it' or 'equal_tolerance'."
        )

    n = len(parsed_links)
    allocated_links: list[dict[str, Any]] = []

    if alloc_norm == "equal_tolerance":
        per_link_tol = target_tol_mm / n
        for lk in parsed_links:
            if lk["direction"] == 1:
                upper_mm, lower_mm = per_link_tol, 0.0
            else:
                upper_mm, lower_mm = 0.0, -per_link_tol
            allocated_links.append(
                {
                    **lk,
                    "allocated_tolerance_mm": _clean_zero(round(per_link_tol, 6)),
                    "upper_mm": _clean_zero(round(upper_mm, 6)),
                    "lower_mm": _clean_zero(round(lower_mm, 6)),
                    "is_compensating_link": False,
                }
            )
        verify_tol = sum(item["allocated_tolerance_mm"] for item in allocated_links)
        return {
            "mode": "inverse",
            "allocation_method": "equal_tolerance",
            "link_count": n,
            "closing_nominal_mm": _clean_zero(round(closing_nom, 6)),
            "target_closing_tol_mm": _clean_zero(round(target_tol_mm, 6)),
            "per_link_tolerance_mm": _clean_zero(round(per_link_tol, 6)),
            "verification_worst_case_tol_mm": _clean_zero(round(verify_tol, 6)),
            "allocated_links": allocated_links,
            "standards": ["TCVN 2244:1999", "ISO 286-1:2010"],
            "source": "Dung sai lap ghep (Ch. 6.2.2 p.55-56; Ch. 5 p.351-352)",
        }

    # Equal-IT allocation: i_j = 0.45 * cbrt(D_j) + 0.001 * D_j (um)
    i_factors_um: list[float] = []
    for lk in parsed_links:
        d_val = lk["nominal_mm"]
        if d_val > 3150.0:
            raise ValueError(
                f"Link '{lk['name']}' nominal_mm={d_val} exceeds ISO 286-1 maximum 3150 mm."
            )
        i_val = 0.45 * (d_val ** (1.0 / 3.0)) + 0.001 * d_val
        i_factors_um.append(i_val)

    sum_i_um = sum(i_factors_um)
    a_avg = target_tol_um / sum_i_um

    # Map a_avg to nearest ISO IT grade in log-space (ISO R5/R10 geometric progression)
    if a_avg <= _IT_UNIT_FACTORS[0][1]:
        grade_idx = 0
    elif a_avg >= _IT_UNIT_FACTORS[-1][1]:
        grade_idx = len(_IT_UNIT_FACTORS) - 1
    else:
        grade_idx = min(
            range(len(_IT_UNIT_FACTORS)),
            key=lambda idx: abs(math.log(a_avg) - math.log(_IT_UNIT_FACTORS[idx][1])),
        )

    # Ensure compensating link (last link) receives strictly positive remaining tolerance
    # when n > 1 by stepping down a grade if n-1 links consume >= target_tol_um.
    comp_idx = n - 1
    chosen_grade_idx = grade_idx
    while True:
        grade_name = _IT_UNIT_FACTORS[chosen_grade_idx][0]
        other_tols_um = [
            _iso286_lookup_it(parsed_links[j]["nominal_mm"], grade_name)
            for j in range(n)
            if j != comp_idx
        ]
        if n == 1 or sum(other_tols_um) < target_tol_um or chosen_grade_idx == 0:
            break
        chosen_grade_idx -= 1

    selected_grade, selected_a = _IT_UNIT_FACTORS[chosen_grade_idx]
    other_sum_um = 0.0
    for j, lk in enumerate(parsed_links):
        if j != comp_idx:
            tol_um = _iso286_lookup_it(lk["nominal_mm"], selected_grade)
            other_sum_um += tol_um
            tol_mm = tol_um / 1000.0
            zone_letter = "H" if lk["direction"] == 1 else "h"
            upper_mm = tol_mm if lk["direction"] == 1 else 0.0
            lower_mm = 0.0 if lk["direction"] == 1 else -tol_mm
            allocated_links.append(
                {
                    **lk,
                    "tolerance_factor_i_um": round(i_factors_um[j], 4),
                    "iso_grade": selected_grade,
                    "iso_zone": f"{zone_letter}{selected_grade[2:]}",
                    "allocated_tolerance_mm": _clean_zero(round(tol_mm, 6)),
                    "upper_mm": _clean_zero(round(upper_mm, 6)),
                    "lower_mm": _clean_zero(round(lower_mm, 6)),
                    "is_compensating_link": False,
                }
            )

    comp_lk = parsed_links[comp_idx]
    comp_tol_um = target_tol_um - other_sum_um
    if comp_tol_um <= 0.0:
        raise ValueError(
            f"Target closing tolerance {target_tol_mm} mm is too tight even at {selected_grade} "
            f"(remaining compensating tolerance = {comp_tol_um:.2f} um). Consider RSS or fewer links."
        )
    comp_tol_mm = comp_tol_um / 1000.0
    comp_upper_mm = comp_tol_mm if comp_lk["direction"] == 1 else 0.0
    comp_lower_mm = 0.0 if comp_lk["direction"] == 1 else -comp_tol_mm
    allocated_links.append(
        {
            **comp_lk,
            "tolerance_factor_i_um": round(i_factors_um[comp_idx], 4),
            "iso_grade": "compensating",
            "iso_zone": None,
            "allocated_tolerance_mm": _clean_zero(round(comp_tol_mm, 6)),
            "upper_mm": _clean_zero(round(comp_upper_mm, 6)),
            "lower_mm": _clean_zero(round(comp_lower_mm, 6)),
            "is_compensating_link": True,
        }
    )

    # Verify exact closure
    es_check = sum(
        item["upper_mm"] if item["direction"] == 1 else -item["lower_mm"]
        for item in allocated_links
    )
    ei_check = sum(
        item["lower_mm"] if item["direction"] == 1 else -item["upper_mm"]
        for item in allocated_links
    )

    return {
        "mode": "inverse",
        "allocation_method": "equal_it",
        "link_count": n,
        "closing_nominal_mm": _clean_zero(round(closing_nom, 6)),
        "target_closing_tol_mm": _clean_zero(round(target_tol_mm, 6)),
        "sum_i_um": round(sum_i_um, 4),
        "average_tolerance_units_a": round(a_avg, 3),
        "selected_it_grade": selected_grade,
        "selected_it_unit_a": selected_a,
        "compensating_link_name": comp_lk["name"],
        "verification_worst_case": {
            "upper_mm": _clean_zero(round(es_check, 6)),
            "lower_mm": _clean_zero(round(ei_check, 6)),
            "tolerance_mm": _clean_zero(round(es_check - ei_check, 6)),
        },
        "allocated_links": allocated_links,
        "standards": ["TCVN 2244:1999", "ISO 286-1:2010"],
        "source": "Dung sai lap ghep (Ch. 5, p.351-352)",
    }


# ---------------------------------------------------------------------------
# 2. ISO Metric Screw Thread & Fastener Solver (ISO 261/724/965-1, ISO 273, DIN 912)
# ---------------------------------------------------------------------------
def _r40_shift(r40: list[float], base_val: float, shift: int) -> float:
    try:
        idx = r40.index(base_val)
    except ValueError as exc:
        raise ValueError(f"Base tolerance {base_val} um not in ISO 965-1 R40 series.") from exc
    new_idx = idx + shift
    if new_idx < 0 or new_idx >= len(r40):
        raise ValueError(f"Shifted R40 index {new_idx} out of tabulated range.")
    return float(r40[new_idx])


def _lookup_td2_grade6(iso965: dict[str, Any], nominal_mm: float, pitch_key: str) -> float:
    for step in iso965["Td2_grade6_by_step_and_pitch_um"]:
        if step["lower_excl"] < nominal_mm <= step["upper_incl"]:
            val = step["pitches"].get(pitch_key)
            if val is not None:
                return float(val)
            raise ValueError(
                f"Pitch P={pitch_key} mm is not tabulated in ISO 965-1 for diameter step "
                f"({step['lower_excl']}, {step['upper_incl']}] mm."
            )
    raise ValueError(
        f"Nominal diameter {nominal_mm} mm is outside the tabulated ISO 965-1 range (0.99, 90] mm."
    )


def _compute_nut_limits(
    d: float,
    p: float,
    d2_basic: float,
    d1_basic: float,
    nut_class: str,
    iso965: dict[str, Any],
) -> dict[str, Any]:
    m = _NUT_CLASS_RE.match(nut_class)
    if not m:
        raise ValueError(
            f"Invalid internal (nut) thread tolerance class '{nut_class}'. "
            "Expected e.g. '6H', '7H', '5H', '6G', or '4H5H'."
        )
    grade_d2 = m.group(1)
    pos_d2 = m.group(2)
    grade_d1 = m.group(3) or grade_d2
    pos_d1 = m.group(4) or pos_d2
    if pos_d1 != pos_d2:
        raise ValueError(
            f"Internal thread class '{nut_class}' cannot mix different fundamental deviation letters."
        )

    pkey = _fmt_pitch_key(p)
    fdev = iso965["fundamental_deviations_um"].get(pkey)
    if fdev is None or fdev.get(pos_d2) is None:
        raise ValueError(f"Fundamental deviation '{pos_d2}' not defined in ISO 965-1 for P={pkey} mm.")
    ei_um = float(fdev[pos_d2])

    td2_base = _lookup_td2_grade6(iso965, d, pkey)
    shift_d2 = iso965["TD2_r40_shift_from_td2_grade6"][grade_d2]
    td2_um = _r40_shift(iso965["r40_values_um"], td2_base, shift_d2)

    td1_table = iso965["TD1_internal_minor_um"].get(pkey)
    if td1_table is None or td1_table.get(grade_d1) is None:
        raise ValueError(f"Internal minor diameter tolerance TD1 grade {grade_d1} not defined for P={pkey} mm.")
    td1_um = float(td1_table[grade_d1])

    ei_mm = ei_um / 1000.0
    d_min = d + ei_mm
    d2_min = d2_basic + ei_mm
    d2_max = d2_min + td2_um / 1000.0
    d1_min = d1_basic + ei_mm
    d1_max = d1_min + td1_um / 1000.0
    # Reference max major dia per MHPC p.86 / ASME B1.13M: D2_max + 0.7938566 * P
    d_max_ref = d2_max + 0.7938566 * p

    return {
        "class": nut_class,
        "fundamental_deviation_EI_um": int(ei_um) if ei_um.is_integer() else ei_um,
        "major_D_min_mm": round(d_min, 4),
        "major_D_max_ref_mm": round(d_max_ref, 4),
        "pitch_D2_min_mm": round(d2_min, 4),
        "pitch_D2_max_mm": round(d2_max, 4),
        "pitch_TD2_um": int(td2_um) if td2_um.is_integer() else td2_um,
        "pitch_EI_um": int(ei_um) if ei_um.is_integer() else ei_um,
        "pitch_ES_um": int(ei_um + td2_um) if (ei_um + td2_um).is_integer() else round(ei_um + td2_um, 2),
        "minor_D1_min_mm": round(d1_min, 4),
        "minor_D1_max_mm": round(d1_max, 4),
        "minor_TD1_um": int(td1_um) if td1_um.is_integer() else td1_um,
    }


def _compute_bolt_limits(
    d: float,
    p: float,
    d2_basic: float,
    d1_basic: float,
    bolt_class: str,
    iso965: dict[str, Any],
) -> dict[str, Any]:
    m = _BOLT_CLASS_RE.match(bolt_class)
    if not m:
        raise ValueError(
            f"Invalid external (bolt) thread tolerance class '{bolt_class}'. "
            "Expected e.g. '6g', '6h', '6e', '4h', or '4g6g'."
        )
    grade_d2 = m.group(1)
    pos_d2 = m.group(2)
    grade_d = m.group(3)
    pos_d = m.group(4) or pos_d2
    if pos_d != pos_d2:
        raise ValueError(
            f"External thread class '{bolt_class}' cannot mix different fundamental deviation letters."
        )
    if grade_d is None:
        # Single-symbol bolt class uses same grade for d if 4/6/8, else 6 (e.g. 5g -> 5g6g? Standard 5h -> d grade 4 or 6)
        grade_d = grade_d2 if grade_d2 in ("4", "6", "8") else ("4" if int(grade_d2) < 6 else "6")

    pkey = _fmt_pitch_key(p)
    fdev = iso965["fundamental_deviations_um"].get(pkey)
    if fdev is None or fdev.get(pos_d2) is None:
        raise ValueError(f"Fundamental deviation '{pos_d2}' not defined in ISO 965-1 for P={pkey} mm.")
    es_um = float(fdev[pos_d2])  # negative or 0

    td2_base = _lookup_td2_grade6(iso965, d, pkey)
    shift_d2 = iso965["td2_r40_shift_from_grade6"][grade_d2]
    td2_um = _r40_shift(iso965["r40_values_um"], td2_base, shift_d2)

    td_table = iso965["Td_external_major_um"].get(pkey)
    if td_table is None or td_table.get(grade_d) is None:
        raise ValueError(f"External major diameter tolerance Td grade {grade_d} not defined for P={pkey} mm.")
    td_um = float(td_table[grade_d])

    es_mm = es_um / 1000.0
    d_max = d + es_mm
    d_min = d_max - td_um / 1000.0
    d2_max = d2_basic + es_mm
    d2_min = d2_max - td2_um / 1000.0
    d1_max = d1_basic + es_mm
    # Min rounded root minor diameter d3_min = d2_min - 0.6160254 * P (MHPC p.87)
    d3_min = d2_min - 0.6160254 * p

    return {
        "class": bolt_class,
        "fundamental_deviation_es_um": int(es_um) if es_um.is_integer() else es_um,
        "major_d_max_mm": round(d_max, 4),
        "major_d_min_mm": round(d_min, 4),
        "major_Td_um": int(td_um) if td_um.is_integer() else td_um,
        "pitch_d2_max_mm": round(d2_max, 4),
        "pitch_d2_min_mm": round(d2_min, 4),
        "pitch_Td2_um": int(td2_um) if td2_um.is_integer() else td2_um,
        "pitch_es_um": int(es_um) if es_um.is_integer() else es_um,
        "pitch_ei_um": int(es_um - td2_um) if (es_um - td2_um).is_integer() else round(es_um - td2_um, 2),
        "minor_d1_max_mm": round(d1_max, 4),
        "minor_d3_min_rounded_root_mm": round(d3_min, 4),
    }


def lookup_metric_thread(
    designation: str,
    tolerance_class: str = "6H/6g",
) -> dict[str, Any]:
    """Look up ISO Metric screw thread basic profile, ISO 965-1 limits, tap drill, ISO 273 clearance holes, and DIN 912 counterbore."""
    if not designation or not designation.strip():
        raise ValueError("Thread designation must not be empty (e.g. 'M10', 'M12x1.25').")

    m = _THREAD_RE.match(designation.strip())
    if not m:
        raise ValueError(
            f"Invalid metric thread designation '{designation}'. Expected format like 'M10', 'M10x1.5', or 'M12x1.25'."
        )

    d = float(m.group(1))
    d_key = f"M{d:g}"
    p_explicit = float(m.group(2)) if m.group(2) is not None else None

    data = _load_p0_json("threads_and_fasteners.json")
    coarse_entry = data["coarse_threads"].get(d_key)

    series: str
    tap_drill_mm: float
    tap_drill_alt_mm: float | None = None

    if p_explicit is None:
        if coarse_entry is None:
            valid = ", ".join(data["coarse_threads"].keys())
            raise ValueError(
                f"Metric coarse thread '{d_key}' not in standard catalog ({valid}). "
                "Specify explicit pitch if using a non-coarse size."
            )
        p = float(coarse_entry["pitch_mm"])
        series = "coarse"
        tap_drill_mm = float(coarse_entry["tap_drill_mm"])
        tap_drill_alt_mm = coarse_entry["tap_drill_alt_mm"]
    else:
        p = p_explicit
        fine_key = f"M{d:g}x{p:g}"
        if coarse_entry is not None and math.isclose(p, coarse_entry["pitch_mm"], abs_tol=1e-6):
            series = "coarse"
            tap_drill_mm = float(coarse_entry["tap_drill_mm"])
            tap_drill_alt_mm = coarse_entry["tap_drill_alt_mm"]
        elif fine_key in data["fine_threads"]:
            series = "fine"
            tap_drill_mm = float(data["fine_threads"][fine_key]["tap_drill_mm"])
        else:
            # Allow any valid ISO 965-1 tabulated (d, P) combination with computed ~75% tap drill (d - P)
            pkey = _fmt_pitch_key(p)
            if pkey not in data["iso965_1"]["fundamental_deviations_um"]:
                raise ValueError(
                    f"Unsupported pitch P={p:g} mm for '{designation}'."
                )
            series = "fine" if (coarse_entry and p < coarse_entry["pitch_mm"]) else "custom"
            tap_drill_mm = round(d - p, 2)

    H = _SQRT3_OVER_2 * p
    H1 = 0.625 * H
    d2_basic = d - 0.75 * H  # d - 0.6495190528 * P
    d1_basic = d - 1.25 * H  # d - 1.0825317547 * P

    # Parse tolerance class: '6H/6g', or single '6H', or single '6g'
    tc = tolerance_class.strip()
    iso965 = data["iso965_1"]
    internal_limits: dict[str, Any] | None = None
    external_limits: dict[str, Any] | None = None

    if "/" in tc:
        parts = [part.strip() for part in tc.split("/", 1)]
        if len(parts) != 2 or not parts[0] or not parts[1]:
            raise ValueError(f"Invalid thread tolerance class '{tolerance_class}'. Expected e.g. '6H/6g'.")
        internal_limits = _compute_nut_limits(d, p, d2_basic, d1_basic, parts[0], iso965)
        external_limits = _compute_bolt_limits(d, p, d2_basic, d1_basic, parts[1], iso965)
    elif _NUT_CLASS_RE.match(tc):
        internal_limits = _compute_nut_limits(d, p, d2_basic, d1_basic, tc, iso965)
    elif _BOLT_CLASS_RE.match(tc):
        external_limits = _compute_bolt_limits(d, p, d2_basic, d1_basic, tc, iso965)
    else:
        raise ValueError(
            f"Invalid thread tolerance class '{tolerance_class}'. "
            "Use a fit pair like '6H/6g', '6H/6h', '7H/6g', or a single zone like '6H' or '6g'."
        )

    flank_clearance: dict[str, Any] | None = None
    if internal_limits and external_limits:
        s_min_um = internal_limits["pitch_EI_um"] - external_limits["pitch_es_um"]
        s_max_um = internal_limits["pitch_ES_um"] - external_limits["pitch_ei_um"]
        flank_clearance = {
            "min_pitch_clearance_um": round(s_min_um, 2),
            "max_pitch_clearance_um": round(s_max_um, 2),
            "fit_description": iso965["common_fit_classes"].get(tc),
        }

    canonical_desig = f"M{d:g}" if series == "coarse" else f"M{d:g}x{p:g}"
    return {
        "designation": canonical_desig,
        "full_designation": f"M{d:g}x{p:g}",
        "series": series,
        "nominal_major_d_mm": d,
        "pitch_mm": p,
        "fundamental_triangle_H_mm": round(H, 4),
        "thread_engagement_H1_mm": round(H1, 4),
        "basic_pitch_d2_mm": round(d2_basic, 3),
        "basic_minor_d1_mm": round(d1_basic, 3),
        "tap_drill_mm": tap_drill_mm,
        "tap_drill_alt_mm": tap_drill_alt_mm,
        "clearance_hole_iso273_mm": coarse_entry["clearance_iso273_mm"] if coarse_entry else None,
        "shcs_din912_iso4762": coarse_entry["shcs_din912"] if coarse_entry else None,
        "tolerance_class": tc,
        "internal_thread": internal_limits,
        "external_thread": external_limits,
        "flank_clearance": flank_clearance,
        "standards": ["ISO 261:1998", "ISO 724:1993", "ISO 965-1:2013", "TCVN 1917:1993", "ISO 273:1979", "DIN 912 / ISO 4762"],
        "sources": data["metadata"]["sources"],
    }


# ---------------------------------------------------------------------------
# 3. Parallel Key & Keyway Solver (DIN 6885-A / TCVN 2261 + Live ISO 286)
# ---------------------------------------------------------------------------
def lookup_key_keyway(
    shaft_diameter_mm: float,
    fit_type: str = "normal",
) -> dict[str, Any]:
    """Look up DIN 6885-A / TCVN 2261 parallel key & keyway dimensions with live ISO 286 width limits."""
    d = float(shaft_diameter_mm)
    if d <= 6.0 or d > 500.0:
        raise ValueError(
            f"Shaft diameter {d} mm is outside DIN 6885-A / TCVN 2261 parallel key range (6 < d <= 500 mm)."
        )

    ft_raw = fit_type.strip().lower()
    ft_map = {
        "free": "free",
        "sliding": "free",
        "loose": "free",
        "normal": "normal",
        "medium": "normal",
        "standard": "normal",
        "tight": "tight",
        "interference": "tight",
        "fixed": "tight",
    }
    if ft_raw not in ft_map:
        raise ValueError(
            f"Invalid fit_type '{fit_type}'. Use 'free', 'normal', or 'tight'."
        )
    ft = ft_map[ft_raw]

    data = _load_p0_json("keys_and_bearings.json")["parallel_keys_din6885_a"]
    row = next(
        (r for r in data["rows"] if r["d_lower_excl"] < d <= r["d_upper_incl"]),
        None,
    )
    if row is None:
        raise ValueError(f"No parallel key row found for shaft diameter {d} mm.")

    fit_cfg = data["fit_classes"][ft]
    b = float(row["b"])
    h = float(row["h"])
    t1 = float(row["t1"])
    t2 = float(row["t2"])
    t1_tol = float(row["t1_tol_plus"])
    t2_tol = float(row["t2_tol_plus"])

    key_b_zone = _iso286_lookup_zone(b, fit_cfg["key_width_zone"])
    key_h_zone = _iso286_lookup_zone(h, row["h_zone"])
    shaft_b_zone = _iso286_lookup_zone(b, fit_cfg["shaft_keyway_zone"])
    hub_b_zone = _iso286_lookup_zone(b, fit_cfg["hub_keyway_zone"])
    shaft_fit = _iso286_lookup_fit(b, fit_cfg["shaft_keyway_zone"], fit_cfg["key_width_zone"])
    hub_fit = _iso286_lookup_fit(b, fit_cfg["hub_keyway_zone"], fit_cfg["key_width_zone"])

    return {
        "shaft_diameter_mm": d,
        "diameter_range_mm": f"({row['d_lower_excl']}, {row['d_upper_incl']}]",
        "fit_type": ft,
        "fit_description_en": fit_cfg["description_en"],
        "fit_description_vi": fit_cfg["description_vi"],
        "key_width_b_mm": int(b) if b.is_integer() else b,
        "key_height_h_mm": int(h) if h.is_integer() else h,
        "key_designation": f"{int(b)}x{int(h)}",
        "shaft_keyway_depth_t1_mm": t1,
        "shaft_keyway_depth_t1_tol_mm": {"lower_mm": 0.0, "upper_mm": t1_tol},
        "shaft_gauge_d_minus_t1_mm": {
            "nominal_mm": round(d - t1, 4),
            "lower_mm": -t1_tol,
            "upper_mm": 0.0,
        },
        "hub_keyway_depth_t2_mm": t2,
        "hub_keyway_depth_t2_tol_mm": {"lower_mm": 0.0, "upper_mm": t2_tol},
        "hub_gauge_d_plus_t2_mm": {
            "nominal_mm": round(d + t2, 4),
            "lower_mm": 0.0,
            "upper_mm": t2_tol,
        },
        "width_tolerances": {
            "key_width": {
                "zone": key_b_zone["zone"],
                "lower_um": key_b_zone["lower_um"],
                "upper_um": key_b_zone["upper_um"],
                "min_mm": key_b_zone["min_size_mm"],
                "max_mm": key_b_zone["max_size_mm"],
            },
            "key_height": {
                "zone": key_h_zone["zone"],
                "lower_um": key_h_zone["lower_um"],
                "upper_um": key_h_zone["upper_um"],
                "min_mm": key_h_zone["min_size_mm"],
                "max_mm": key_h_zone["max_size_mm"],
            },
            "shaft_keyway": {
                "zone": shaft_b_zone["zone"],
                "lower_um": shaft_b_zone["lower_um"],
                "upper_um": shaft_b_zone["upper_um"],
                "min_mm": shaft_b_zone["min_size_mm"],
                "max_mm": shaft_b_zone["max_size_mm"],
                "fit_with_key": shaft_fit["fit"],
                "fit_type": shaft_fit["fit_type"],
            },
            "hub_keyway": {
                "zone": hub_b_zone["zone"],
                "lower_um": hub_b_zone["lower_um"],
                "upper_um": hub_b_zone["upper_um"],
                "min_mm": hub_b_zone["min_size_mm"],
                "max_mm": hub_b_zone["max_size_mm"],
                "fit_with_key": hub_fit["fit"],
                "fit_type": hub_fit["fit_type"],
            },
        },
        "standards": data["standards"],
        "source": "DIN 6885-A / TCVN 2261:1977; Dung sai lap ghep (p.33, 333)",
    }


# ---------------------------------------------------------------------------
# 4. Rolling Bearing Fit Selection Solver (ISO 492 / TCVN 1484 + Live ISO 286)
# ---------------------------------------------------------------------------
def lookup_bearing_fit(
    bore_mm: float,
    outer_diameter_mm: float | None = None,
    load_type: str = "rotating_inner",
    load_intensity: str = "normal",
    bearing_type: str = "ball",
) -> dict[str, Any]:
    """Select recommended shaft & housing ISO 286 tolerance zones for rolling bearings with live um limits."""
    d = float(bore_mm)
    if d <= 0.0 or d > 500.0:
        raise ValueError(f"Bearing bore_mm must be in (0, 500] mm, got {d}.")
    if outer_diameter_mm is not None:
        od = float(outer_diameter_mm)
        if od <= d or od > 3150.0:
            raise ValueError(
                f"outer_diameter_mm ({od}) must be > bore_mm ({d}) and <= 3150 mm."
            )
    else:
        od = None

    lt = load_type.strip().lower()
    if lt not in ("rotating_inner", "rotating_outer", "indeterminate"):
        raise ValueError(
            f"Invalid load_type '{load_type}'. Use 'rotating_inner', 'rotating_outer', or 'indeterminate'."
        )
    li = load_intensity.strip().lower()
    if li not in ("light", "normal", "heavy"):
        raise ValueError(
            f"Invalid load_intensity '{load_intensity}'. Use 'light', 'normal', or 'heavy'."
        )
    bt = bearing_type.strip().lower()
    if bt not in ("ball", "roller"):
        raise ValueError(f"Invalid bearing_type '{bearing_type}'. Use 'ball' or 'roller'.")

    data = _load_p0_json("keys_and_bearings.json")["rolling_bearing_fits"]
    shaft_row = next(
        (
            r
            for r in data["shaft_matrix"]
            if r["load_type"] == lt
            and r["bearing_type"] == bt
            and r["load_intensity"] == li
            and r["d_min"] < d <= r["d_max"]
        ),
        None,
    )
    if shaft_row is None:
        raise ValueError(
            f"No bearing shaft fit rule found for bore={d}, load_type={lt}, load_intensity={li}, bearing_type={bt}."
        )

    housing_row = data["housing_matrix"][lt][li]
    load_info = data["load_type_mapping"][lt]

    shaft_zone_str = shaft_row["zone"]
    housing_zone_str = housing_row["zone"]
    shaft_limits = _iso286_lookup_zone(d, shaft_zone_str)
    housing_limits = _iso286_lookup_zone(od, housing_zone_str) if od is not None else None

    return {
        "bore_mm": d,
        "outer_diameter_mm": od,
        "load_type": lt,
        "load_intensity": li,
        "bearing_type": bt,
        "inner_ring_load": load_info["inner_ring_load"],
        "outer_ring_load": load_info["outer_ring_load"],
        "rationale": load_info["rationale"],
        "shaft_fit": {
            "recommended_zone": shaft_zone_str,
            "precision_alternative": shaft_row["precision_alt"],
            "diameter_range_mm": f"({shaft_row['d_min']}, {shaft_row['d_max']}]",
            "note": shaft_row["note"],
            "iso286_limits": {
                "lower_um": shaft_limits["lower_um"],
                "upper_um": shaft_limits["upper_um"],
                "min_size_mm": shaft_limits["min_size_mm"],
                "max_size_mm": shaft_limits["max_size_mm"],
            },
        },
        "housing_fit": {
            "recommended_zone": housing_zone_str,
            "alternative_zone": housing_row["alt_zone"],
            "precision_alternative": housing_row["precision_alt"],
            "note": housing_row["note"],
            "iso286_limits": (
                {
                    "lower_um": housing_limits["lower_um"],
                    "upper_um": housing_limits["upper_um"],
                    "min_size_mm": housing_limits["min_size_mm"],
                    "max_size_mm": housing_limits["max_size_mm"],
                }
                if housing_limits is not None
                else None
            ),
        },
        "standards": data["standards"],
        "source": "Dung sai lap ghep (Ch. 3.3 p.28-31; Ch. 4 Tables 4.2-4.4 p.330-333); ISO 492:2014",
    }


# ---------------------------------------------------------------------------
# 5. Standard Machine Tool Tapers & Engineering Materials Lookup
# ---------------------------------------------------------------------------
def _norm_key(s: str) -> str:
    return re.sub(r"[\s_\-]+", "", s.strip().upper())


def lookup_standard_taper(designation: str) -> dict[str, Any]:
    """Look up standard machine tapers: Morse (MT0-MT7), ISO 7:24 (ISO30-ISO50), Brown & Sharpe (BS1-BS12), Metric (ME4-ME200)."""
    if not designation or not designation.strip():
        raise ValueError("Taper designation must not be empty (e.g. 'MT2', 'ISO40', 'BS10', 'ME80').")

    q_norm = _norm_key(designation)
    data = _load_p0_json("standard_tapers_and_materials.json")["standard_tapers"]

    matched: dict[str, Any] | None = None
    for code, entry in data.items():
        if _norm_key(code) == q_norm or any(_norm_key(a) == q_norm for a in entry.get("aliases", [])):
            matched = entry
            break

    if matched is None:
        available = ", ".join(sorted(data.keys()))
        raise ValueError(
            f"Unknown standard taper '{designation}'. Available tapers: {available}"
        )

    c = float(matched["taper_ratio"])
    half_deg = math.degrees(math.atan(c / 2.0))
    inc_deg = 2.0 * half_deg

    return {
        "designation": matched["designation"],
        "family": matched["family"],
        "aliases": matched["aliases"],
        "taper_ratio": round(c, 8),
        "ratio_display": matched["ratio_display"],
        "taper_per_foot_in": matched["taper_per_foot_in"],
        "included_angle_deg": round(inc_deg, 6),
        "included_angle_dms": _deg_to_dms(inc_deg),
        "half_angle_deg": round(half_deg, 6),
        "half_angle_dms": _deg_to_dms(half_deg),
        "gauge_large_dia_mm": matched["gauge_large_dia_mm"],
        "small_end_dia_mm": matched["small_end_dia_mm"],
        "plug_depth_mm": matched["plug_depth_mm"],
        "standard": matched["standard"],
        "source": matched["source"],
    }


def lookup_material(query: str) -> dict[str, Any]:
    """Look up mechanical & physical properties for standard engineering materials (C45, CT3, 40Cr, SUS304, GX20-40, Al6061-T6, etc.)."""
    if not query or not query.strip():
        raise ValueError("Material query must not be empty (e.g. 'C45', 'SUS304', 'Al6061-T6', 'GX20-40').")

    q_norm = _norm_key(query)
    q_low = query.strip().lower()
    materials = _load_p0_json("standard_tapers_and_materials.json")["materials"]

    # 1. Exact code or alias match
    for mat in materials:
        if _norm_key(mat["code"]) == q_norm or any(_norm_key(a) == q_norm for a in mat.get("aliases", [])):
            return {
                "found": True,
                "match_type": "exact",
                "query": query,
                "material": mat,
            }

    # 2. Substring match on code, aliases, or category
    matches = [
        mat
        for mat in materials
        if q_low in mat["code"].lower()
        or any(q_low in a.lower() for a in mat.get("aliases", []))
        or q_low in mat["category"].lower()
        or q_low in mat["category_vi"].lower()
    ]
    if matches:
        return {
            "found": True,
            "match_type": "partial",
            "query": query,
            "material": matches[0],
            "other_matches": [m["code"] for m in matches[1:]],
        }

    codes = ", ".join(m["code"] for m in materials)
    raise ValueError(f"Unknown material '{query}'. Available materials: {codes}")


# ---------------------------------------------------------------------------
# 6. Structured Drawing Review Checklist (HCMUTE MaiDucDai_Rev00 + TCVN/ISO)
# ---------------------------------------------------------------------------
def get_drawing_review_checklist(drawing_type: str = "all") -> dict[str, Any]:
    """Return structured HCMUTE + TCVN/ISO drawing audit rules filtered by drawing type."""
    dt_raw = drawing_type.strip().lower()
    dt_map = {
        "all": "all",
        "general": "general",
        "manufacturing": "manufacturing",
        "detail": "manufacturing",
        "part": "manufacturing",
        "che_tao": "manufacturing",
        "assembly": "assembly",
        "lap": "assembly",
        "schematic": "schematic",
        "kinematic": "schematic",
        "so_do_dong": "schematic",
    }
    if dt_raw not in dt_map:
        raise ValueError(
            f"Invalid drawing_type '{drawing_type}'. Use 'all', 'general', 'manufacturing', 'assembly', or 'schematic'."
        )
    dt = dt_map[dt_raw]

    data = _load_p0_json("drawing_review_checklist.json")
    all_rules = data["rules"]
    filtered = all_rules if dt == "all" else [r for r in all_rules if r["category"] == dt]

    counts_by_category: dict[str, int] = {}
    counts_by_severity: dict[str, int] = {}
    for r in filtered:
        counts_by_category[r["category"]] = counts_by_category.get(r["category"], 0) + 1
        counts_by_severity[r["severity"]] = counts_by_severity.get(r["severity"], 0) + 1

    return {
        "drawing_type": dt,
        "count": len(filtered),
        "counts_by_category": counts_by_category,
        "counts_by_severity": counts_by_severity,
        "rules": filtered,
        "sources": data["metadata"]["sources"],
    }
