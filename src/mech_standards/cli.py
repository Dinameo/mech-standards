"""CLI entrypoint (`mech-standards`) for deterministic mechanical drawing standards lookup."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

from mech_standards import __version__
from mech_standards.db import build_database
from mech_standards.engine import (
    calc_bearing_life,
    calc_bolted_joint,
    calc_bonus_tolerance,
    calc_four_bar_linkage,
    calc_gear_geometry_forces,
    calc_gearbox_housing_dims,
    calc_mechanism_kinematics,
    calc_shaft_design,
    calc_taper,
    calc_vbelt_drive,
    get_drawing_review_checklist,
    lookup_bearing_fit,
    lookup_fit,
    lookup_gear_accuracy,
    lookup_general_tolerance,
    lookup_key_keyway,
    lookup_machine_joint_fit,
    lookup_material,
    lookup_mechanism,
    lookup_metric_thread,
    lookup_spline_fit,
    lookup_standard_taper,
    lookup_surface_texture,
    lookup_tolerance_zone,
    resolve_standard,
    search_standards_clauses,
    solve_dimension_chain,
    verify_gdt_frame,
)


def _configure_stdio_utf8() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8")


def _print_result(data: dict[str, Any], fmt: str) -> None:
    if fmt == "compact":
        print(json.dumps(data, ensure_ascii=False, separators=(",", ":")))
    elif fmt == "text":
        for k, v in data.items():
            if isinstance(v, (dict, list)):
                print(f"{k}: {json.dumps(v, ensure_ascii=False)}")
            else:
                print(f"{k}: {v}")
    else:
        print(json.dumps(data, ensure_ascii=False, indent=2))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="mech-standards",
        description="Deterministic Mechanical Drawing Standards Engine (TCVN / ISO / ASME).",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument(
        "--format",
        choices=("json", "compact", "text"),
        default="json",
        help="Output format (default: json).",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_resolve = sub.add_parser("resolve", help="Resolve standard code, VN status, ISO equivalent, and traps.")
    p_resolve.add_argument("code", help="Standard code (e.g., 'TCVN 2-74', 'TCVN 3743', 'ISO 2768-2').")

    p_zone = sub.add_parser("zone", help="Look up ISO 286 / TCVN 2245 tolerance zone.")
    p_zone.add_argument("nominal_mm", type=float, help="Nominal diameter/size in mm (0 < D <= 3150).")
    p_zone.add_argument("zone", help="Tolerance zone (e.g., H7, g6, JS7, K7, M6).")

    p_fit = sub.add_parser("fit", help="Look up ISO 286 / TCVN 2245 hole-shaft fit.")
    p_fit.add_argument("nominal_mm", type=float, help="Nominal diameter/size in mm.")
    p_fit.add_argument("hole_or_fit", help="Fit string like 'H7/g6' or hole zone like 'H7'.")
    p_fit.add_argument("shaft", nargs="?", default=None, help="Optional shaft zone when passing separate args.")

    p_gen = sub.add_parser("general", help="Look up TCVN 2263-1/2 (ISO 2768-1/2) general tolerance.")
    p_gen.add_argument("nominal_mm", type=float, help="Nominal size in mm.")
    p_gen.add_argument("tolerance_class", help="Part 1: f, m, c, v | Part 2: H, K, L.")
    p_gen.add_argument(
        "--category",
        default="linear",
        help="linear, chamfer_radius, angular, straightness_flatness, perpendicularity, symmetry, circular_runout.",
    )

    p_taper = sub.add_parser("taper", help="Calculate cone/taper geometry per ISO 3040:2016.")
    p_taper.add_argument("--D", dest="large_diameter_mm", type=float, default=None, help="Large diameter D (mm).")
    p_taper.add_argument("--d", dest="small_diameter_mm", type=float, default=None, help="Small diameter d (mm).")
    p_taper.add_argument("--L", dest="length_mm", type=float, default=None, help="Axial length L (mm).")
    p_taper.add_argument("--ratio", dest="taper_ratio", default=None, help="Taper ratio (e.g. '1:10' or 0.1).")
    p_taper.add_argument("--angle", dest="included_angle_deg", type=float, default=None, help="Full cone angle (deg).")
    p_taper.add_argument("--half-angle", dest="half_angle_deg", type=float, default=None, help="Half angle (deg).")

    p_bonus = sub.add_parser("bonus", help="Calculate MMR/LMR (MMC/LMC) bonus tolerance & virtual condition.")
    p_bonus.add_argument("--type", dest="feature_type", required=True, choices=("hole", "shaft", "internal", "external"))
    p_bonus.add_argument("--min", dest="min_size_mm", type=float, required=True)
    p_bonus.add_argument("--max", dest="max_size_mm", type=float, required=True)
    p_bonus.add_argument("--actual", dest="actual_size_mm", type=float, required=True)
    p_bonus.add_argument("--geo", dest="geometric_tolerance_mm", type=float, required=True)
    p_bonus.add_argument("--modifier", default="M", help="M/MMR/MMC, L/LMR/LMC, or RFS.")
    p_bonus.add_argument("--system", default="ISO", choices=("ISO", "ASME"))

    p_gdt = sub.add_parser("gdt", help="Verify GD&T feature control frame (ISO GPS vs ASME Y14.5-2018).")
    p_gdt.add_argument("characteristic", help="Characteristic (e.g. position, flatness, concentricity).")
    p_gdt.add_argument("tolerance_mm", type=float, help="Tolerance value in mm.")
    p_gdt.add_argument("--system", default="ISO", help="ISO (TCVN/ISO) or ASME.")
    p_gdt.add_argument("--datums", nargs="*", default=None, help="Datum references (e.g. A B C).")
    p_gdt.add_argument("--diameter", action="store_true", help="Specify cylindrical Ø tolerance zone.")
    p_gdt.add_argument("--modifier", default=None, help="Material modifier (M, L, M+R).")
    p_gdt.add_argument("--applied-to", default="feature_of_size", choices=("feature_of_size", "surface"))
    p_gdt.add_argument("--extra", nargs="*", default=None, help="Extra modifiers (e.g. E, I, CZ, P).")

    p_surf = sub.add_parser("surface", help="Look up surface texture (TCVN 5707/5120/2511 & ISO 21920).")
    p_surf.add_argument("--ra", dest="ra_um", type=float, default=None, help="Target Ra value in um.")
    p_surf.add_argument("--n-grade", default=None, help="ISO 1302 N-grade (N1..N12).")
    p_surf.add_argument("--legacy-class", type=int, default=None, help="Legacy TCVN 2511:1995 class (1..14).")
    p_surf.add_argument("--process", default=None, help="Machining process (e.g. grinding, turning).")
    p_surf.add_argument("--application", default=None, help="Functional application (e.g. rolling_bearing_seat).")

    p_search = sub.add_parser("search", help="Hybrid FTS5 BM25 clause search.")
    p_search.add_argument("query", help="Search query (English or Vietnamese).")
    p_search.add_argument("--system", default=None, help="Filter by system: TCVN/ISO, ISO, ASME, BS.")
    p_search.add_argument("--domain", default=None, help="Filter by domain.")
    p_search.add_argument("--limit", type=int, default=5, help="Max results (1..50).")

    p_db = sub.add_parser("build-db", help="Build or rebuild the cached SQLite FTS5 knowledge base.")
    p_db.add_argument("--rebuild", action="store_true", help="Force rebuild of cached database.")

    p_chain = sub.add_parser("chain", help="Solve linear dimension chain (forward worst-case/RSS or inverse allocation).")
    p_chain.add_argument("--links", required=True, help="JSON list of chain link dicts.")
    p_chain.add_argument("--mode", default="forward", choices=("forward", "inverse", "allocation"))
    p_chain.add_argument("--target-tol", dest="target_closing_tol_mm", type=float, default=None, help="Target closing tolerance in mm (inverse mode).")
    p_chain.add_argument("--method", dest="allocation_method", default="equal_it", choices=("equal_it", "equal_tolerance"))
    p_chain.add_argument("--k", dest="confidence_k", type=float, default=1.0, help="RSS confidence factor k (default 1.0).")

    p_thread = sub.add_parser("thread", help="Look up ISO metric thread profile, ISO 965-1 limits, tap drill, ISO 273 clearance, DIN 912 counterbore.")
    p_thread.add_argument("designation", help="Thread designation (e.g., 'M10', 'M12x1.25', 'M20').")
    p_thread.add_argument("--class", dest="tolerance_class", default="6H/6g", help="ISO 965-1 tolerance class (default: 6H/6g).")

    p_keyway = sub.add_parser("keyway", help="Look up DIN 6885-A / TCVN 2261 parallel key & keyway with live ISO 286 width limits.")
    p_keyway.add_argument("shaft_diameter_mm", type=float, help="Shaft diameter in mm (6 < d <= 500).")
    p_keyway.add_argument("--fit", dest="fit_type", default="normal", choices=("free", "normal", "tight"))

    p_bearing = sub.add_parser("bearing-fit", help="Select rolling bearing shaft & housing ISO 286 fits (ISO 492 / TCVN 1484).")
    p_bearing.add_argument("bore_mm", type=float, help="Bearing bore diameter d in mm.")
    p_bearing.add_argument("--od", dest="outer_diameter_mm", type=float, default=None, help="Optional bearing outer diameter D in mm.")
    p_bearing.add_argument("--load-type", default="rotating_inner", choices=("rotating_inner", "rotating_outer", "indeterminate"))
    p_bearing.add_argument("--load-intensity", default="normal", choices=("light", "normal", "heavy"))
    p_bearing.add_argument("--bearing-type", default="ball", choices=("ball", "roller"))

    p_staper = sub.add_parser("std-taper", help="Look up standard machine tool taper (MT0-MT7, ISO30-ISO50, BS1-BS12, ME4-ME200).")
    p_staper.add_argument("designation", help="Standard taper designation (e.g., 'MT2', 'ISO40', 'BS10', 'ME80').")

    p_mat = sub.add_parser("material", help="Look up standard mechanical engineering material properties.")
    p_mat.add_argument("query", help="Material code or alias (e.g., 'C45', 'SUS304', 'Al6061-T6', 'GX20-40').")

    p_chk = sub.add_parser("checklist", help="Return HCMUTE + TCVN/ISO structured drawing review checklist.")
    p_chk.add_argument("--type", dest="drawing_type", default="all", help="all, general, manufacturing, assembly, or schematic.")

    p_jfit = sub.add_parser("joint-fit", help="Look up standard machine/gearbox joint fit + live ISO 286 limits (Trinh Chat T2 Ch. 20).")
    p_jfit.add_argument("joint_type", help="Joint type (e.g. gear_to_shaft, coupling_to_shaft, bearing_cap_to_housing, dowel_pin_to_housing, worm_wheel_rim_to_hub).")
    p_jfit.add_argument("nominal_mm", type=float, help="Nominal mating diameter in mm.")
    p_jfit.add_argument("--load", dest="load_condition", default="normal", choices=("light", "normal", "heavy"), help="Load/operation condition (default: normal).")

    p_spline = sub.add_parser("spline", help="Look up TCVN 2324 / ISO 14 straight-sided spline geometry & live ISO 286 limits.")
    p_spline.add_argument("nominal_d_mm", type=float, help="Standard spline minor diameter d in mm (e.g. 23, 28, 36, 42, 52).")
    p_spline.add_argument("--series", default="medium", choices=("light", "medium", "heavy"), help="Spline series (default: medium).")
    p_spline.add_argument("--centering", default="minor_d", choices=("minor_d", "major_D", "flank_b"), help="Centering surface (default: minor_d).")
    p_spline.add_argument("--fit", dest="fit_type", default="sliding", choices=("sliding", "removable", "fixed"), help="Spline fit type (default: sliding).")

    p_gear = sub.add_parser("gear-accuracy", help="Decode TCVN 1067:1984 / ISO 1328-1 gear accuracy, recommend grade from v, and look up tolerances.")
    p_gear.add_argument("--spec", dest="accuracy_spec", default=None, help="Gear accuracy notation (e.g. '7-7-7-B', '8-7-7-C', '8-7-6-Ba').")
    p_gear.add_argument("--module", dest="module_mm", type=float, default=None, help="Normal/transverse module m in mm (1..16).")
    p_gear.add_argument("--pitch-dia", dest="pitch_diameter_mm", type=float, default=None, help="Pitch diameter d in mm.")
    p_gear.add_argument("--velocity", dest="peripheral_velocity_ms", type=float, default=None, help="Peripheral pitch-line velocity v in m/s.")
    p_gear.add_argument("--type", dest="gear_type", default="spur", choices=("spur", "helical"), help="Gear tooth type (default: spur).")

    p_house = sub.add_parser("housing-dims", help="Calculate cast iron gearbox housing dimensions per Trinh Chat T2 Table 18-1..18-7.")
    p_house.add_argument("center_distance_aw_mm", type=float, help="Largest stage center distance aw in mm.")
    p_house.add_argument("--stages", type=int, default=1, choices=(1, 2, 3), help="Number of reducer stages (1, 2, or 3; default: 1).")

    p_shaft = sub.add_parser("shaft-design", help="Preliminary shaft sizing (Trinh Chat T1 Ch. 10) & Shigley Ch. 6-7 Marin/DE-Goodman fatigue analysis.")
    p_shaft.add_argument("--torque", dest="torque_nm", type=float, default=None, help="Steady torque T in N*m.")
    p_shaft.add_argument("--power", dest="power_kw", type=float, default=None, help="Transmitted power P in kW (with --rpm).")
    p_shaft.add_argument("--rpm", dest="speed_rpm", type=float, default=None, help="Rotational speed n in rpm.")
    p_shaft.add_argument("--moment", dest="bending_moment_nm", type=float, default=None, help="Resultant bending moment M in N*m.")
    p_shaft.add_argument("--tau", dest="allowable_tau_mpa", type=float, default=20.0, help="Allowable shear stress [tau] in MPa (default: 20).")
    p_shaft.add_argument("--sigma", dest="allowable_sigma_mpa", type=float, default=None, help="Optional allowable bending stress [sigma] in MPa.")
    p_shaft.add_argument("--sut", dest="sut_mpa", type=float, default=None, help="Ultimate tensile strength Sut in MPa (enables Shigley fatigue).")
    p_shaft.add_argument("--sy", dest="sy_mpa", type=float, default=None, help="Yield strength Sy in MPa (enables Shigley fatigue).")
    p_shaft.add_argument("--ma", dest="ma_nm", type=float, default=None, help="Alternating bending moment Ma in N*m.")
    p_shaft.add_argument("--mm", dest="mm_nm", type=float, default=0.0, help="Midrange bending moment Mm in N*m.")
    p_shaft.add_argument("--ta", dest="ta_nm", type=float, default=0.0, help="Alternating torque Ta in N*m.")
    p_shaft.add_argument("--tm", dest="tm_nm", type=float, default=None, help="Midrange torque Tm in N*m.")
    p_shaft.add_argument("--finish", dest="surface_finish", default="machined", choices=("ground", "machined", "cold_drawn", "hot_rolled", "as_forged"))
    p_shaft.add_argument("--reliability", dest="reliability_pct", type=float, default=99.0, help="Reliability in percent (default: 99.0).")
    p_shaft.add_argument("--temp", dest="temperature_c", type=float, default=20.0, help="Operating temperature in C (default: 20).")
    p_shaft.add_argument("--kf", type=float, default=1.0, help="Bending fatigue stress concentration factor Kf.")
    p_shaft.add_argument("--kfs", type=float, default=1.0, help="Torsion fatigue stress concentration factor Kfs.")
    p_shaft.add_argument("--diameter", dest="diameter_mm", type=float, default=None, help="Optional shaft diameter d in mm to check.")
    p_shaft.add_argument("--sf", dest="target_safety_factor", type=float, default=2.0, help="Target safety factor n (default: 2.0).")
    p_shaft.add_argument("--criterion", default="goodman", choices=("goodman", "asme_elliptic", "soderberg", "gerber"))

    p_bolt = sub.add_parser("bolted-joint", help="ISO 898-1 / Shigley Ch. 8 metric bolted tension joint preload, torque & safety factors.")
    p_bolt.add_argument("thread_size", help="Metric coarse thread size (M5..M36, e.g., M12).")
    p_bolt.add_argument("--class", dest="property_class", default="8.8", help="ISO 898-1 property class (4.6, 4.8, 5.8, 8.8, 9.8, 10.9, 12.9).")
    p_bolt.add_argument("--joint-type", dest="joint_type", default="reusable", choices=("reusable", "permanent"))
    p_bolt.add_argument("--k", dest="torque_coeff_k", type=float, default=0.20, help="Torque coefficient K (default: 0.20).")
    p_bolt.add_argument("--load", dest="external_load_kn", type=float, default=None, help="External tensile load P per bolt in kN.")
    p_bolt.add_argument("--stiffness-c", dest="stiffness_c", type=float, default=None, help="Joint stiffness constant C = kb/(kb+km) in (0, 1).")
    p_bolt.add_argument("--kb", dest="kb_kn_mm", type=float, default=None, help="Bolt stiffness kb in kN/mm.")
    p_bolt.add_argument("--km", dest="km_kn_mm", type=float, default=None, help="Member stiffness km in kN/mm.")

    p_blife = sub.add_parser("bearing-life", help="ISO 281 / Shigley Ch. 11 / Trinh Chat T1 Ch. 11 rolling bearing life & required dynamic rating C.")
    p_blife.add_argument("--type", dest="bearing_type", default="ball", choices=("ball", "roller"), help="Bearing type (ball p=3, roller p=10/3).")
    p_blife.add_argument("--fr", dest="radial_load_kn", type=float, default=0.0, help="Radial load Fr in kN.")
    p_blife.add_argument("--fa", dest="axial_load_kn", type=float, default=0.0, help="Axial load Fa in kN.")
    p_blife.add_argument("--rpm", dest="speed_rpm", type=float, required=True, help="Shaft speed n in rpm.")
    p_blife.add_argument("--X", dest="X", type=float, default=1.0, help="Radial load factor X (default: 1.0).")
    p_blife.add_argument("--Y", dest="Y", type=float, default=0.0, help="Axial load factor Y (default: 0.0).")
    p_blife.add_argument("--V", dest="V", type=float, default=1.0, help="Rotation factor V (1.0 inner rotating, 1.2 outer rotating).")
    p_blife.add_argument("--kt", dest="kt", type=float, default=1.0, help="Temperature factor kt (default: 1.0).")
    p_blife.add_argument("--kd", dest="kd", type=float, default=1.0, help="Shock/load factor kd (default: 1.0).")
    p_blife.add_argument("--reliability", dest="reliability_pct", type=float, default=90.0, help="Reliability in percent (90..99.95, default: 90).")
    p_blife.add_argument("--C", dest="dynamic_rating_c_kn", type=float, default=None, help="Bearing basic dynamic load rating C in kN.")
    p_blife.add_argument("--target-hours", dest="target_life_hours", type=float, default=None, help="Target rating life in hours (to solve C_req).")

    p_gdes = sub.add_parser("gear-design", help="Cylindrical spur/helical gear geometry, ISO 54 module check, contact ratios & mesh forces.")
    p_gdes.add_argument("--module", dest="module_n_mm", type=float, required=True, help="Normal module mn in mm.")
    p_gdes.add_argument("--z1", type=int, required=True, help="Pinion tooth count z1.")
    p_gdes.add_argument("--z2", type=int, required=True, help="Gear tooth count z2.")
    p_gdes.add_argument("--helix", dest="helix_angle_deg", type=float, default=0.0, help="Helix angle beta in deg (0 for spur).")
    p_gdes.add_argument("--pressure-angle", dest="pressure_angle_deg", type=float, default=20.0, help="Normal pressure angle alpha_n in deg (default: 20).")
    p_gdes.add_argument("--face-width", dest="face_width_mm", type=float, default=None, help="Face width bw in mm.")
    p_gdes.add_argument("--torque1", dest="torque1_nm", type=float, default=None, help="Pinion torque T1 in N*m.")
    p_gdes.add_argument("--power", dest="power_kw", type=float, default=None, help="Transmitted power P in kW.")
    p_gdes.add_argument("--rpm1", dest="speed1_rpm", type=float, default=None, help="Pinion speed n1 in rpm.")
    p_gdes.add_argument("--x1", type=float, default=0.0, help="Pinion profile shift x1.")
    p_gdes.add_argument("--x2", type=float, default=0.0, help="Gear profile shift x2.")

    p_vbelt = sub.add_parser("vbelt-drive", help="Classical V-belt geometry, ISO 4184 standard snapping, exact center distance & wrap angle.")
    p_vbelt.add_argument("profile", help="Classical V-belt profile (Z/O, A, B, C, D, E).")
    p_vbelt.add_argument("d1_mm", type=float, help="Small pulley pitch diameter d1 in mm.")
    p_vbelt.add_argument("--ratio", type=float, default=None, help="Target transmission ratio u.")
    p_vbelt.add_argument("--d2", dest="d2_mm", type=float, default=None, help="Large pulley pitch diameter d2 in mm.")
    p_vbelt.add_argument("--rpm1", dest="speed1_rpm", type=float, default=1450.0, help="Small pulley speed n1 in rpm (default: 1450).")
    p_vbelt.add_argument("--power", dest="power_kw", type=float, default=None, help="Transmitted power P in kW.")
    p_vbelt.add_argument("--slip", dest="slip_factor", type=float, default=0.015, help="Elastic slip factor (default: 0.015).")
    p_vbelt.add_argument("--center-dist", dest="target_center_distance_mm", type=float, default=None, help="Optional target center distance a in mm.")

    p_mech = sub.add_parser("mechanism", help="Look up curated Neil Sclater mechanical mechanisms by ID, filters, or EN/VI query.")
    p_mech.add_argument("--id", dest="mechanism_id", default=None, help="Exact mechanism ID (e.g. external_geneva_wheel, crank_rocker).")
    p_mech.add_argument("--query", default=None, help="Bilingual EN/VI keyword search query.")
    p_mech.add_argument("--category", default=None, help="Filter by mechanism family (e.g. linkages, intermittent_motion).")
    p_mech.add_argument("--input-motion", dest="input_motion", default=None, help="Filter by canonical input motion.")
    p_mech.add_argument("--output-motion", dest="output_motion", default=None, help="Filter by canonical output motion.")
    p_mech.add_argument("--conversion", dest="motion_conversion", default=None, help="Filter by motion_conversion tag (e.g. rotary_to_linear).")
    p_mech.add_argument("--limit", type=int, default=10, help="Maximum mechanisms returned (1..100, default: 10).")

    p_fourbar = sub.add_parser("four-bar", help="Classify planar four-bar linkage (Grashof), extreme transmission angles & loop-closure kinematics.")
    p_fourbar.add_argument("--ground", dest="ground_mm", type=float, required=True, help="Ground link L1 (mm).")
    p_fourbar.add_argument("--input", dest="input_link_mm", type=float, required=True, help="Input link L2 (mm).")
    p_fourbar.add_argument("--coupler", dest="coupler_mm", type=float, required=True, help="Coupler link L3 (mm).")
    p_fourbar.add_argument("--output", dest="output_link_mm", type=float, required=True, help="Output link L4 (mm).")
    p_fourbar.add_argument("--angle", dest="crank_angle_deg", type=float, default=None, help="Optional input crank angle theta2 (deg) for loop-closure solve.")
    p_fourbar.add_argument("--mode", dest="assembly_mode", default="open", choices=("open", "crossed"), help="Assembly mode (open or crossed; default: open).")

    p_mkin = sub.add_parser("mech-kinematics", help="Deterministic kinematic & force solver for external Geneva wheel, slider-crank, or power screw.")
    p_mkin.add_argument("mechanism_type", help="Mechanism type: geneva_external, slider_crank, or power_screw.")
    p_mkin.add_argument("--n-slots", dest="n_slots", type=int, default=None, help="Geneva slot count n >= 3.")
    p_mkin.add_argument("--crank-radius", dest="crank_radius_mm", type=float, default=None, help="Crank radius R (mm) for Geneva or slider-crank.")
    p_mkin.add_argument("--rpm", dest="crank_rpm", type=float, default=None, help="Crank speed (rpm) for Geneva or slider-crank.")
    p_mkin.add_argument("--rod-length", dest="rod_length_mm", type=float, default=None, help="Connecting rod length l (mm) for slider-crank.")
    p_mkin.add_argument("--angle", dest="crank_angle_deg", type=float, default=0.0, help="Crank angle theta (deg) for slider-crank (default: 0).")
    p_mkin.add_argument("--offset", dest="offset_mm", type=float, default=0.0, help="Slider offset e (mm) for offset slider-crank (default: 0).")
    p_mkin.add_argument("--pitch-dia", dest="pitch_diameter_mm", type=float, default=None, help="Mean pitch diameter dm (mm) for power screw.")
    p_mkin.add_argument("--pitch", dest="pitch_mm", type=float, default=None, help="Thread pitch p (mm) for power screw.")
    p_mkin.add_argument("--load", dest="axial_load_n", type=float, default=None, help="Axial load F (N) for power screw.")
    p_mkin.add_argument("--mu", dest="friction_coeff", type=float, default=None, help="Thread friction coefficient mu for power screw.")
    p_mkin.add_argument("--starts", type=int, default=1, help="Number of thread starts (>= 1, default: 1).")
    p_mkin.add_argument("--thread-angle", dest="thread_angle_deg", type=float, default=30.0, help="Included thread angle (deg: 0 square, 29 Acme, 30 ISO Tr; default: 30).")
    p_mkin.add_argument("--collar-mu", dest="collar_friction_coeff", type=float, default=0.0, help="Collar friction coefficient (default: 0).")
    p_mkin.add_argument("--collar-dia", dest="collar_diameter_mm", type=float, default=None, help="Mean collar diameter dc (mm).")

    p_step = sub.add_parser(
        "inspect-step",
        help="Inspect a 3D STEP/IGES CAD file (requires optional [cad] extra) and extract mechanical features.",
    )
    p_step.add_argument("step_path", help="Path to 3D .step/.stp/.iges/.igs CAD file.")
    p_step.add_argument("--material", default="C45", help="Material designation (default: C45).")

    p_draw = sub.add_parser(
        "export-drawing",
        help="Export 3D STEP/IGES model to 2D TCVN/ISO/ASME engineering drawings (.dxf, .svg, .pdf).",
    )
    p_draw.add_argument("step_path", help="Path to 3D .step/.stp/.iges/.igs CAD file.")
    p_draw.add_argument("--out", dest="output_dir", required=True, help="Output directory for generated drawings.")
    p_draw.add_argument("--title", default="CHI TIET CO KHI", help="Part title for title block.")
    p_draw.add_argument("--drawing-no", dest="drawing_no", default="BV-01", help="Drawing number / code.")
    p_draw.add_argument("--material", default="C45", help="Material designation (default: C45).")
    p_draw.add_argument("--sheet", dest="sheet_size", default="A3", choices=("A3", "A4"), help="Sheet size (A3 or A4).")
    p_draw.add_argument("--scale", default="auto", help="Drawing scale ('auto' or TCVN 7286 ratio like '1:1', '1:2').")
    p_draw.add_argument("--system", default="ISO", choices=("ISO", "ASME"), help="Projection & GD&T standard system.")
    p_draw.add_argument("--tol-class", dest="general_tol_class", default="m", help="ISO 2768-1 class (f, m, c, v).")
    p_draw.add_argument("--geo-class", dest="general_geo_class", default="K", help="ISO 2768-2 class (H, K, L).")
    p_draw.add_argument("--ra", dest="default_ra_um", type=float, default=6.3, help="Default surface roughness Ra (um).")
    p_draw.add_argument(
        "--feature-tol",
        dest="feature_tol",
        nargs="+",
        action="extend",
        default=None,
        help="Optional feature tolerances as DIAM=ZONE pairs (e.g. --feature-tol 20=H7 40=H7).",
    )
    p_draw.add_argument(
        "--gdt-json",
        dest="gdt_json",
        default=None,
        help="Optional JSON array of GD&T callout dicts validated via verify_gdt_frame.",
    )
    p_draw.add_argument(
        "--formats",
        default="dxf,svg,pdf",
        help="Comma-separated output formats from dxf,svg,pdf (default: dxf,svg,pdf).",
    )

    return parser


def main(argv: list[str] | None = None) -> int:
    _configure_stdio_utf8()
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        if args.command == "resolve":
            res = resolve_standard(args.code)
        elif args.command == "zone":
            res = lookup_tolerance_zone(args.nominal_mm, args.zone)
        elif args.command == "fit":
            res = lookup_fit(args.nominal_mm, args.hole_or_fit, args.shaft)
        elif args.command == "general":
            res = lookup_general_tolerance(args.nominal_mm, args.tolerance_class, args.category)
        elif args.command == "taper":
            res = calc_taper(
                large_diameter_mm=args.large_diameter_mm,
                small_diameter_mm=args.small_diameter_mm,
                length_mm=args.length_mm,
                taper_ratio=args.taper_ratio,
                included_angle_deg=args.included_angle_deg,
                half_angle_deg=args.half_angle_deg,
            )
        elif args.command == "bonus":
            res = calc_bonus_tolerance(
                feature_type=args.feature_type,
                min_size_mm=args.min_size_mm,
                max_size_mm=args.max_size_mm,
                actual_size_mm=args.actual_size_mm,
                geometric_tolerance_mm=args.geometric_tolerance_mm,
                modifier=args.modifier,
                system=args.system,
            )
        elif args.command == "gdt":
            res = verify_gdt_frame(
                characteristic=args.characteristic,
                tolerance_mm=args.tolerance_mm,
                system=args.system,
                datums=args.datums,
                diameter_zone=args.diameter,
                material_modifier=args.modifier,
                applied_to=args.applied_to,
                extra_modifiers=args.extra,
            )
        elif args.command == "surface":
            res = lookup_surface_texture(
                ra_um=args.ra_um,
                n_grade=args.n_grade,
                legacy_tcvn_class=args.legacy_class,
                process=args.process,
                application=args.application,
            )
        elif args.command == "search":
            res = search_standards_clauses(
                query=args.query,
                system=args.system,
                domain=args.domain,
                limit=args.limit,
            )
        elif args.command == "build-db":
            path = build_database(rebuild=args.rebuild)
            res = {"status": "ok", "db_path": str(path), "rebuilt": args.rebuild}
        elif args.command == "chain":
            try:
                parsed_links = json.loads(args.links)
            except json.JSONDecodeError as exc:
                raise ValueError(f"Invalid JSON in --links: {exc}") from exc
            res = solve_dimension_chain(
                links=parsed_links,
                mode=args.mode,
                target_closing_tol_mm=args.target_closing_tol_mm,
                allocation_method=args.allocation_method,
                confidence_k=args.confidence_k,
            )
        elif args.command == "thread":
            res = lookup_metric_thread(
                designation=args.designation,
                tolerance_class=args.tolerance_class,
            )
        elif args.command == "keyway":
            res = lookup_key_keyway(
                shaft_diameter_mm=args.shaft_diameter_mm,
                fit_type=args.fit_type,
            )
        elif args.command == "bearing-fit":
            res = lookup_bearing_fit(
                bore_mm=args.bore_mm,
                outer_diameter_mm=args.outer_diameter_mm,
                load_type=args.load_type,
                load_intensity=args.load_intensity,
                bearing_type=args.bearing_type,
            )
        elif args.command == "std-taper":
            res = lookup_standard_taper(args.designation)
        elif args.command == "material":
            res = lookup_material(args.query)
        elif args.command == "checklist":
            res = get_drawing_review_checklist(args.drawing_type)
        elif args.command == "joint-fit":
            res = lookup_machine_joint_fit(
                joint_type=args.joint_type,
                nominal_mm=args.nominal_mm,
                load_condition=args.load_condition,
            )
        elif args.command == "spline":
            res = lookup_spline_fit(
                nominal_d_mm=args.nominal_d_mm,
                series=args.series,
                centering=args.centering,
                fit_type=args.fit_type,
            )
        elif args.command == "gear-accuracy":
            res = lookup_gear_accuracy(
                accuracy_spec=args.accuracy_spec,
                module_mm=args.module_mm,
                pitch_diameter_mm=args.pitch_diameter_mm,
                peripheral_velocity_ms=args.peripheral_velocity_ms,
                gear_type=args.gear_type,
            )
        elif args.command == "housing-dims":
            res = calc_gearbox_housing_dims(
                center_distance_aw_mm=args.center_distance_aw_mm,
                stages=args.stages,
            )
        elif args.command == "shaft-design":
            res = calc_shaft_design(
                torque_nm=args.torque_nm,
                power_kw=args.power_kw,
                speed_rpm=args.speed_rpm,
                bending_moment_nm=args.bending_moment_nm,
                allowable_tau_mpa=args.allowable_tau_mpa,
                allowable_sigma_mpa=args.allowable_sigma_mpa,
                sut_mpa=args.sut_mpa,
                sy_mpa=args.sy_mpa,
                ma_nm=args.ma_nm,
                mm_nm=args.mm_nm,
                ta_nm=args.ta_nm,
                tm_nm=args.tm_nm,
                surface_finish=args.surface_finish,
                reliability_pct=args.reliability_pct,
                temperature_c=args.temperature_c,
                kf=args.kf,
                kfs=args.kfs,
                diameter_mm=args.diameter_mm,
                target_safety_factor=args.target_safety_factor,
                criterion=args.criterion,
            )
        elif args.command == "bolted-joint":
            res = calc_bolted_joint(
                thread_size=args.thread_size,
                property_class=args.property_class,
                joint_type=args.joint_type,
                torque_coeff_k=args.torque_coeff_k,
                external_load_kn=args.external_load_kn,
                stiffness_c=args.stiffness_c,
                kb_kn_mm=args.kb_kn_mm,
                km_kn_mm=args.km_kn_mm,
            )
        elif args.command == "bearing-life":
            res = calc_bearing_life(
                bearing_type=args.bearing_type,
                radial_load_kn=args.radial_load_kn,
                axial_load_kn=args.axial_load_kn,
                speed_rpm=args.speed_rpm,
                X=args.X,
                Y=args.Y,
                V=args.V,
                kt=args.kt,
                kd=args.kd,
                reliability_pct=args.reliability_pct,
                dynamic_rating_c_kn=args.dynamic_rating_c_kn,
                target_life_hours=args.target_life_hours,
            )
        elif args.command == "gear-design":
            res = calc_gear_geometry_forces(
                module_n_mm=args.module_n_mm,
                z1=args.z1,
                z2=args.z2,
                helix_angle_deg=args.helix_angle_deg,
                pressure_angle_deg=args.pressure_angle_deg,
                face_width_mm=args.face_width_mm,
                torque1_nm=args.torque1_nm,
                power_kw=args.power_kw,
                speed1_rpm=args.speed1_rpm,
                x1=args.x1,
                x2=args.x2,
            )
        elif args.command == "vbelt-drive":
            res = calc_vbelt_drive(
                profile=args.profile,
                d1_mm=args.d1_mm,
                ratio=args.ratio,
                d2_mm=args.d2_mm,
                speed1_rpm=args.speed1_rpm,
                power_kw=args.power_kw,
                slip_factor=args.slip_factor,
                target_center_distance_mm=args.target_center_distance_mm,
            )
        elif args.command == "mechanism":
            res = lookup_mechanism(
                mechanism_id=args.mechanism_id,
                query=args.query,
                category=args.category,
                input_motion=args.input_motion,
                output_motion=args.output_motion,
                motion_conversion=args.motion_conversion,
                limit=args.limit,
            )
        elif args.command == "four-bar":
            res = calc_four_bar_linkage(
                ground_mm=args.ground_mm,
                input_link_mm=args.input_link_mm,
                coupler_mm=args.coupler_mm,
                output_link_mm=args.output_link_mm,
                crank_angle_deg=args.crank_angle_deg,
                assembly_mode=args.assembly_mode,
            )
        elif args.command == "mech-kinematics":
            res = calc_mechanism_kinematics(
                mechanism_type=args.mechanism_type,
                n_slots=args.n_slots,
                crank_radius_mm=args.crank_radius_mm,
                crank_rpm=args.crank_rpm,
                rod_length_mm=args.rod_length_mm,
                crank_angle_deg=args.crank_angle_deg,
                offset_mm=args.offset_mm,
                pitch_diameter_mm=args.pitch_diameter_mm,
                pitch_mm=args.pitch_mm,
                axial_load_n=args.axial_load_n,
                friction_coeff=args.friction_coeff,
                starts=args.starts,
                thread_angle_deg=args.thread_angle_deg,
                collar_friction_coeff=args.collar_friction_coeff,
                collar_diameter_mm=args.collar_diameter_mm,
            )
        elif args.command == "inspect-step":
            from mech_standards.cad import inspect_step_model

            res = inspect_step_model(step_path=args.step_path, material=args.material)
        elif args.command == "export-drawing":
            from mech_standards.cad import export_step_drawing

            feat_tols: list[dict[str, Any]] | None = None
            if args.feature_tol:
                feat_tols = []
                for token in args.feature_tol:
                    for item in token.split(","):
                        item = item.strip()
                        if not item:
                            continue
                        if "=" not in item:
                            raise ValueError(
                                f"Invalid --feature-tol '{item}'. Expected format DIAM=ZONE (e.g. 20=H7)."
                            )
                        d_s, z_s = item.split("=", 1)
                        feat_tols.append({"diameter_mm": float(d_s.strip()), "zone": z_s.strip()})

            gdt_list: list[dict[str, Any]] | None = None
            if args.gdt_json:
                parsed_gdt = json.loads(args.gdt_json)
                if not isinstance(parsed_gdt, list):
                    raise ValueError("--gdt-json must be a JSON array of GD&T callout objects.")
                gdt_list = parsed_gdt

            fmt_list = [f.strip().lower() for f in args.formats.split(",") if f.strip()]
            res = export_step_drawing(
                step_path=args.step_path,
                output_dir=args.output_dir,
                title=args.title,
                drawing_no=args.drawing_no,
                material=args.material,
                sheet_size=args.sheet_size,
                scale=args.scale,
                system=args.system,
                general_tol_class=args.general_tol_class,
                general_geo_class=args.general_geo_class,
                default_ra_um=args.default_ra_um,
                feature_tolerances=feat_tols,
                gdt_callouts=gdt_list,
                formats=fmt_list,
            )
        else:
            parser.error(f"Unknown command: {args.command}")
            return 2

        _print_result(res, args.format)
        return 0
    except (ValueError, TypeError) as exc:
        err = {"error": str(exc), "command": args.command}
        print(json.dumps(err, ensure_ascii=False, indent=2), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
