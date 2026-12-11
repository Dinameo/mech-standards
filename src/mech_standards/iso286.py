"""Deterministic ISO 286-1:2010 / ISO 286-2:2010 / TCVN 2244-2245:1999 limits & fits engine."""

from __future__ import annotations

import json
import re
from functools import lru_cache
from importlib import resources
from typing import Any

_ZONE_RE = re.compile(r"^([A-Za-z]{1,2})(01|0|[1-9]|1[0-8])$")

_SHAFT_CLEARANCE_LETTERS = frozenset({"a", "b", "c", "cd", "d", "e", "ef", "f", "fg", "g", "h"})
_SHAFT_UPPER_LETTERS = frozenset(
    {"k", "m", "n", "p", "r", "s", "t", "u", "v", "x", "y", "z", "za", "zb", "zc"}
)
_ALL_SHAFT_LETTERS = _SHAFT_CLEARANCE_LETTERS | {"js", "j"} | _SHAFT_UPPER_LETTERS
_ALL_HOLE_LETTERS = frozenset(letter.upper() for letter in _ALL_SHAFT_LETTERS)

_GRADE_TO_INDEX: dict[str, int] = {
    "IT01": 0,
    "IT0": 1,
    **{f"IT{n}": n + 1 for n in range(1, 19)},
}


@lru_cache(maxsize=1)
def _load_tables() -> dict[str, Any]:
    data_text = (
        resources.files("mech_standards.data")
        .joinpath("iso286_tables.json")
        .read_text(encoding="utf-8")
    )
    return json.loads(data_text)


def _find_main_step(nominal_mm: float) -> tuple[int, dict[str, Any]]:
    if nominal_mm <= 0.0 or nominal_mm > 3150.0:
        raise ValueError(
            f"Nominal size {nominal_mm} mm is out of ISO 286-1 range (must satisfy 0 < D <= 3150 mm)."
        )
    tables = _load_tables()
    for idx, step in enumerate(tables["main_steps"]):
        if step["lower"] < nominal_mm <= step["upper"]:
            return idx, step
    raise ValueError(f"No ISO 286-1 main size step found for {nominal_mm} mm.")


def _find_sub_step(nominal_mm: float) -> dict[str, Any]:
    if nominal_mm <= 0.0 or nominal_mm > 3150.0:
        raise ValueError(
            f"Nominal size {nominal_mm} mm is out of ISO 286-1 range (must satisfy 0 < D <= 3150 mm)."
        )
    tables = _load_tables()
    for step in tables["shaft_substeps"]:
        if step["lower"] < nominal_mm <= step["upper"]:
            return step
    raise ValueError(f"No ISO 286-1 sub-step found for {nominal_mm} mm.")


def _normalize_grade(grade: str) -> str:
    g = grade.strip().upper()
    if not g.startswith("IT"):
        g = f"IT{g}"
    if g not in _GRADE_TO_INDEX:
        raise ValueError(
            f"Invalid ISO 286 IT grade '{grade}'. Valid grades: IT01, IT0, IT1..IT18."
        )
    return g


def _grade_numeric(grade_name: str) -> int:
    """Return numeric ordering for grade: IT01=-1, IT0=0, IT1=1..IT18=18."""
    if grade_name == "IT01":
        return -1
    return int(grade_name[2:])


def parse_tolerance_zone(zone: str) -> tuple[str, str, str]:
    """Parse an ISO 286 tolerance zone string into (letter, grade_name, feature_type).

    Example:
        'H7'  -> ('H', 'IT7', 'hole')
        'g6'  -> ('g', 'IT6', 'shaft')
        'JS7' -> ('JS', 'IT7', 'hole')
        'js6' -> ('js', 'IT6', 'shaft')
    """
    cleaned = zone.strip()
    m = _ZONE_RE.match(cleaned)
    if not m:
        raise ValueError(
            f"Invalid ISO 286 tolerance zone '{zone}'. Expected format like 'H7', 'g6', 'JS7', 'cd8'."
        )
    letter, grade_str = m.group(1), m.group(2)
    if letter.isupper():
        if letter not in _ALL_HOLE_LETTERS:
            raise ValueError(f"Invalid ISO 286 hole fundamental deviation letter '{letter}'.")
        feature_type = "hole"
    elif letter.islower():
        if letter not in _ALL_SHAFT_LETTERS:
            raise ValueError(f"Invalid ISO 286 shaft fundamental deviation letter '{letter}'.")
        feature_type = "shaft"
    else:
        raise ValueError(
            f"Mixed-case tolerance letter '{letter}' in '{zone}' is invalid. "
            "Use UPPERCASE for holes (e.g. JS7, CD8) and lowercase for shafts (e.g. js7, cd8)."
        )
    return letter, f"IT{grade_str}", feature_type


def lookup_it_tolerance(nominal_mm: float, grade: str) -> float:
    """Look up exact ISO 286-1 Table 1 standard tolerance value IT (in micrometers)."""
    grade_name = _normalize_grade(grade)
    _, step = _find_main_step(nominal_mm)
    val = step["it"][_GRADE_TO_INDEX[grade_name]]
    if val is None:
        raise ValueError(
            f"Standard tolerance grade {grade_name} is not defined in ISO 286-1 for nominal size "
            f"{nominal_mm} mm (> 500 mm)."
        )
    return float(val)


def _compute_delta_um(main_step: dict[str, Any], grade_name: str, nominal_mm: float) -> float:
    """Compute ISO 286-1 Table 5 Delta = IT_n - IT_{n-1} (in micrometers).

    Per ISO 286-1:2010 Table 5:
    - For nominal size <= 3 mm: Delta = 0 for all grades.
    - For nominal size > 500 mm: Delta = 0 (Delta rule does not apply above 500 mm).
    - For 3 < nominal_mm <= 500 mm and IT3..IT8: Delta = IT_n - IT_{n-1}.
    - For IT01..IT2: Delta = 0.
    """
    grade_num = _grade_numeric(grade_name)
    if nominal_mm <= 3.0 or nominal_mm > 500.0 or grade_num < 3 or grade_num > 8:
        return 0.0
    idx = _GRADE_TO_INDEX[grade_name]
    it_n = main_step["it"][idx]
    it_prev = main_step["it"][idx - 1]
    return float(it_n) - float(it_prev)


def _clean_zero(val: float) -> float:
    return 0.0 if val == 0.0 else val


def _fmt_um(val: float) -> int | float:
    val = _clean_zero(val)
    return int(val) if float(val).is_integer() else round(val, 4)


def lookup_tolerance_zone(nominal_mm: float, zone: str) -> dict[str, Any]:
    """Compute exact ISO 286-1:2010 / ISO 286-2:2010 / TCVN 2245:1999 limit deviations."""
    letter, grade_name, feature_type = parse_tolerance_zone(zone)
    tables = _load_tables()
    main_idx, main_step = _find_main_step(nominal_mm)
    sub_step = _find_sub_step(nominal_mm)
    it_um = lookup_it_tolerance(nominal_mm, grade_name)
    grade_num = _grade_numeric(grade_name)

    notes: list[str] = []
    delta_um = 0.0

    if feature_type == "shaft":
        if letter in _SHAFT_CLEARANCE_LETTERS:
            es = sub_step["es"].get(letter)
            if es is None:
                raise ValueError(
                    f"Shaft deviation '{letter}' is not defined in ISO 286-1 for nominal size "
                    f"{nominal_mm} mm ({sub_step['lower']}..{sub_step['upper']} mm)."
                )
            upper_um = float(es)
            lower_um = upper_um - it_um
        elif letter == "js":
            half = it_um / 2.0
            upper_um = half
            lower_um = -half
        elif letter == "j":
            key = f"j{grade_name[2:]}"
            j_table = tables["shaft_j_ei"].get(key)
            if j_table is None or main_idx >= len(j_table) or j_table[main_idx] is None:
                raise ValueError(
                    f"Shaft tolerance zone '{letter}{grade_name[2:]}' is not defined in ISO 286-1 "
                    f"for nominal size {nominal_mm} mm (use js for other grades or sizes > 500 mm)."
                )
            lower_um = float(j_table[main_idx])
            upper_um = lower_um + it_um
        elif letter == "k":
            if 4 <= grade_num <= 7 and nominal_mm <= 500.0:
                lower_um = float(sub_step["ei"]["k_4_7"])
            else:
                lower_um = float(sub_step["ei"]["k_other"])
            upper_um = lower_um + it_um
        else:
            ei = sub_step["ei"].get(letter)
            if ei is None:
                raise ValueError(
                    f"Shaft deviation '{letter}' is not defined in ISO 286-1 for nominal size "
                    f"{nominal_mm} mm ({sub_step['lower']}..{sub_step['upper']} mm)."
                )
            lower_um = float(ei)
            upper_um = lower_um + it_um
    else:
        # Hole (uppercase A..ZC)
        shaft_letter = letter.lower()
        if shaft_letter in _SHAFT_CLEARANCE_LETTERS:
            es_shaft = sub_step["es"].get(shaft_letter)
            if es_shaft is None:
                raise ValueError(
                    f"Hole deviation '{letter}' is not defined in ISO 286-1 for nominal size "
                    f"{nominal_mm} mm ({sub_step['lower']}..{sub_step['upper']} mm)."
                )
            lower_um = -float(es_shaft)
            upper_um = lower_um + it_um
        elif letter == "JS":
            half = it_um / 2.0
            upper_um = half
            lower_um = -half
        elif letter == "J":
            key = f"J{grade_name[2:]}"
            J_table = tables["hole_J_ES"].get(key)
            if J_table is None or main_idx >= len(J_table) or J_table[main_idx] is None:
                raise ValueError(
                    f"Hole tolerance zone '{letter}{grade_name[2:]}' is not defined in ISO 286-1 "
                    f"for nominal size {nominal_mm} mm (defined only for J6, J7, J8 <= 500 mm; use JS otherwise)."
                )
            upper_um = float(J_table[main_idx])
            lower_um = upper_um - it_um
        elif letter == "K":
            if nominal_mm <= 500.0 and grade_num <= 8:
                delta_um = _compute_delta_um(main_step, grade_name, nominal_mm)
                ei_k = float(sub_step["ei"]["k_4_7"])
                upper_um = -ei_k + delta_um
                lower_um = upper_um - it_um
                if delta_um:
                    notes.append(f"ISO 286-1 Delta rule applied: ES = -ei(k) + Delta = {-ei_k:g} + {delta_um:g} = {upper_um:g} um.")
            else:
                upper_um = 0.0
                lower_um = -it_um
                notes.append("ISO 286-1 rule: Hole K for grades > IT8 (or > 500 mm) has ES = 0 um.")
        elif letter == "M":
            ei_m = float(sub_step["ei"]["m"])
            if 250.0 < nominal_mm <= 315.0 and grade_name == "IT6":
                upper_um = -9.0
                lower_um = upper_um - it_um
                delta_um = _compute_delta_um(main_step, grade_name, nominal_mm)
                notes.append(
                    "ISO 286-1 Table 4 footnote b exception applied: M6 in (250, 315] mm uses ES = -9 um (not -11 um)."
                )
            elif nominal_mm <= 500.0 and grade_num <= 8:
                delta_um = _compute_delta_um(main_step, grade_name, nominal_mm)
                upper_um = -ei_m + delta_um
                lower_um = upper_um - it_um
                if delta_um:
                    notes.append(f"ISO 286-1 Delta rule applied: ES = -ei(m) + Delta = {-ei_m:g} + {delta_um:g} = {upper_um:g} um.")
            else:
                upper_um = -ei_m
                lower_um = upper_um - it_um
        elif letter == "N":
            ei_n = float(sub_step["ei"]["n"])
            if nominal_mm <= 500.0 and grade_num <= 8:
                delta_um = _compute_delta_um(main_step, grade_name, nominal_mm)
                upper_um = -ei_n + delta_um
                lower_um = upper_um - it_um
                if delta_um:
                    notes.append(f"ISO 286-1 Delta rule applied: ES = -ei(n) + Delta = {-ei_n:g} + {delta_um:g} = {upper_um:g} um.")
            elif nominal_mm <= 3.0 and grade_num > 8:
                upper_um = -4.0
                lower_um = upper_um - it_um
                notes.append("ISO 286-1 Table 4 rule: Hole N (> IT8) for <= 3 mm uses ES = -4 um.")
            elif nominal_mm <= 500.0 and grade_num > 8:
                upper_um = 0.0
                lower_um = -it_um
                notes.append("ISO 286-1 Table 4 rule: Hole N (> IT8) for > 3..500 mm uses ES = 0 um.")
            else:
                upper_um = -ei_n
                lower_um = upper_um - it_um
        else:
            # Holes P..ZC
            ei_shaft = sub_step["ei"].get(shaft_letter)
            if ei_shaft is None:
                raise ValueError(
                    f"Hole deviation '{letter}' is not defined in ISO 286-1 for nominal size "
                    f"{nominal_mm} mm ({sub_step['lower']}..{sub_step['upper']} mm)."
                )
            if nominal_mm <= 500.0 and grade_num <= 7:
                delta_um = _compute_delta_um(main_step, grade_name, nominal_mm)
                upper_um = -float(ei_shaft) + delta_um
                lower_um = upper_um - it_um
                if delta_um:
                    notes.append(
                        f"ISO 286-1 Delta rule applied: ES = -ei({shaft_letter}) + Delta = {-float(ei_shaft):g} + {delta_um:g} = {upper_um:g} um."
                    )
            else:
                upper_um = -float(ei_shaft)
                lower_um = upper_um - it_um

    upper_mm = _clean_zero(round(upper_um / 1000.0, 6))
    lower_mm = _clean_zero(round(lower_um / 1000.0, 6))
    max_size_mm = _clean_zero(round(nominal_mm + upper_mm, 6))
    min_size_mm = _clean_zero(round(nominal_mm + lower_mm, 6))
    mean_size_mm = _clean_zero(round((max_size_mm + min_size_mm) / 2.0, 6))

    return {
        "nominal_mm": nominal_mm,
        "zone": f"{letter}{grade_name[2:]}",
        "feature_type": feature_type,
        "letter": letter,
        "grade": grade_name,
        "it_um": _fmt_um(it_um),
        "upper_um": _fmt_um(upper_um),
        "lower_um": _fmt_um(lower_um),
        "upper_mm": upper_mm,
        "lower_mm": lower_mm,
        "max_size_mm": max_size_mm,
        "min_size_mm": min_size_mm,
        "mean_size_mm": mean_size_mm,
        "delta_um": _fmt_um(delta_um),
        "main_step_mm": f"({main_step['lower']}, {main_step['upper']}]",
        "sub_step_mm": f"({sub_step['lower']}, {sub_step['upper']}]",
        "notes": notes,
        "standards": {
            "tcvn": ["TCVN 2244:1999", "TCVN 2245:1999"],
            "iso": ["ISO 286-1:2010", "ISO 286-2:2010"],
        },
    }


def lookup_fit(
    nominal_mm: float,
    hole_or_fit: str,
    shaft_zone: str | None = None,
) -> dict[str, Any]:
    """Compute exact ISO 286 / TCVN 2245 hole-shaft fit limits, clearances, interferences, and classification.

    Accepts either:
        lookup_fit(30, "H7/g6")
        lookup_fit(30, "H7", "g6")
    """
    if shaft_zone is None:
        parts = re.split(r"[/\-\s]+", hole_or_fit.strip())
        if len(parts) != 2:
            raise ValueError(
                f"Invalid fit specification '{hole_or_fit}'. Expected 'H7/g6' or separate hole_zone and shaft_zone."
            )
        hole_zone_str, shaft_zone_str = parts[0], parts[1]
    else:
        hole_zone_str = hole_or_fit.strip()
        shaft_zone_str = shaft_zone.strip()

    hole = lookup_tolerance_zone(nominal_mm, hole_zone_str)
    shaft = lookup_tolerance_zone(nominal_mm, shaft_zone_str)

    if hole["feature_type"] != "hole":
        raise ValueError(
            f"First zone '{hole_zone_str}' must be a HOLE (uppercase letter), got shaft."
        )
    if shaft["feature_type"] != "shaft":
        raise ValueError(
            f"Second zone '{shaft_zone_str}' must be a SHAFT (lowercase letter), got hole."
        )

    es_hole = float(hole["upper_um"])
    ei_hole = float(hole["lower_um"])
    es_shaft = float(shaft["upper_um"])
    ei_shaft = float(shaft["lower_um"])

    max_clearance_um = es_hole - ei_shaft  # S_max = ES - ei
    min_clearance_um = ei_hole - es_shaft  # S_min = EI - es

    if min_clearance_um >= 0.0:
        fit_type = "clearance"
        fit_type_vi = "Lắp lỏng"
        max_interference_um = 0.0
        min_interference_um = 0.0
    elif max_clearance_um <= 0.0:
        fit_type = "interference"
        fit_type_vi = "Lắp chặt (lắp dôi)"
        max_interference_um = -min_clearance_um  # N_max = es - EI
        min_interference_um = -max_clearance_um  # N_min = ei - ES
    else:
        fit_type = "transition"
        fit_type_vi = "Lắp trung gian"
        max_interference_um = -min_clearance_um
        min_interference_um = 0.0

    if hole["letter"] == "H" and shaft["letter"] == "h":
        fit_basis = "both_basic"
    elif hole["letter"] == "H":
        fit_basis = "hole_basis"
    elif shaft["letter"] == "h":
        fit_basis = "shaft_basis"
    else:
        fit_basis = "mixed"

    fit_tolerance_um = float(hole["it_um"]) + float(shaft["it_um"])

    return {
        "nominal_mm": nominal_mm,
        "fit": f"{hole['zone']}/{shaft['zone']}",
        "fit_type": fit_type,
        "fit_type_vi": fit_type_vi,
        "fit_basis": fit_basis,
        "hole": hole,
        "shaft": shaft,
        "max_clearance_um": _fmt_um(max_clearance_um),
        "min_clearance_um": _fmt_um(min_clearance_um),
        "max_interference_um": _fmt_um(max_interference_um),
        "min_interference_um": _fmt_um(min_interference_um),
        "max_clearance_mm": _clean_zero(round(max_clearance_um / 1000.0, 6)),
        "min_clearance_mm": _clean_zero(round(min_clearance_um / 1000.0, 6)),
        "max_interference_mm": _clean_zero(round(max_interference_um / 1000.0, 6)),
        "min_interference_mm": _clean_zero(round(min_interference_um / 1000.0, 6)),
        "fit_tolerance_um": _fmt_um(fit_tolerance_um),
        "standards": {
            "tcvn": ["TCVN 2244:1999", "TCVN 2245:1999"],
            "iso": ["ISO 286-1:2010", "ISO 286-2:2010"],
        },
    }
