"""MCP stdio server (`mech-standards-mcp`) exposing all 30 deterministic mechanical standards, design, mechanism & CAD tools."""

from __future__ import annotations

import json
from importlib import resources
from typing import Any

try:
    from mcp.server.mcpserver import MCPServer as _BaseMCPServer
    from mcp.server.mcpserver.exceptions import ToolError as _ToolError
except ImportError:  # pragma: no cover — fallback for mcp 1.x
    from mcp.server.fastmcp import FastMCP as _BaseMCPServer  # type: ignore[no-redef]
    from mcp.server.fastmcp.exceptions import ToolError as _ToolError  # type: ignore[no-redef]


def _invoke_tool(fn: Any, *args: Any, **kwargs: Any) -> Any:
    """Invoke a deterministic engine function, surfacing ValueError as MCP ToolError with full diagnostics."""
    try:
        return fn(*args, **kwargs)
    except (ValueError, TypeError) as exc:
        raise _ToolError(str(exc)) from exc

from mech_standards import __version__
from mech_standards.engine import (
    calc_bearing_life as _calc_bearing_life,
)
from mech_standards.engine import (
    calc_bolted_joint as _calc_bolted_joint,
)
from mech_standards.engine import (
    calc_bonus_tolerance as _calc_bonus_tolerance,
)
from mech_standards.engine import (
    calc_four_bar_linkage as _calc_four_bar_linkage,
)
from mech_standards.engine import (
    calc_gear_geometry_forces as _calc_gear_geometry_forces,
)
from mech_standards.engine import (
    calc_gearbox_housing_dims as _calc_gearbox_housing_dims,
)
from mech_standards.engine import (
    calc_mechanism_kinematics as _calc_mechanism_kinematics,
)
from mech_standards.engine import (
    calc_shaft_design as _calc_shaft_design,
)
from mech_standards.engine import (
    calc_taper as _calc_taper,
)
from mech_standards.engine import (
    calc_vbelt_drive as _calc_vbelt_drive,
)
from mech_standards.engine import (
    get_drawing_review_checklist as _get_drawing_review_checklist,
)
from mech_standards.engine import (
    lookup_bearing_fit as _lookup_bearing_fit,
)
from mech_standards.engine import (
    lookup_fit as _lookup_fit,
)
from mech_standards.engine import (
    lookup_gear_accuracy as _lookup_gear_accuracy,
)
from mech_standards.engine import (
    lookup_general_tolerance as _lookup_general_tolerance,
)
from mech_standards.engine import (
    lookup_key_keyway as _lookup_key_keyway,
)
from mech_standards.engine import (
    lookup_machine_joint_fit as _lookup_machine_joint_fit,
)
from mech_standards.engine import (
    lookup_material as _lookup_material,
)
from mech_standards.engine import (
    lookup_mechanism as _lookup_mechanism,
)
from mech_standards.engine import (
    lookup_metric_thread as _lookup_metric_thread,
)
from mech_standards.engine import (
    lookup_spline_fit as _lookup_spline_fit,
)
from mech_standards.engine import (
    lookup_standard_taper as _lookup_standard_taper,
)
from mech_standards.engine import (
    lookup_surface_texture as _lookup_surface_texture,
)
from mech_standards.engine import (
    lookup_tolerance_zone as _lookup_tolerance_zone,
)
from mech_standards.engine import (
    resolve_standard as _resolve_standard,
)
from mech_standards.engine import (
    search_standards_clauses as _search_standards_clauses,
)
from mech_standards.engine import (
    solve_dimension_chain as _solve_dimension_chain,
)
from mech_standards.engine import (
    verify_gdt_frame as _verify_gdt_frame,
)

SERVER_INSTRUCTIONS = (
    "Neuro-Symbolic Mechanical Drawing Standards Server (TCVN / ISO / ASME). "
    "NEVER guess tolerance values, fit limits, general tolerances, GD&T rules, or TCVN/ISO validity from memory. "
    "Always confirm the governing standard system (TCVN/ISO 8015 Independency vs ASME Y14.5-2018 Rule #1 Envelope) "
    "and call these deterministic tools for every lookup, calculation, validation, and clause citation."
)


def create_server() -> Any:
    """Create and configure the mech-standards MCP server with all 30 tools, resources, and prompts."""
    server = _BaseMCPServer(
        name="mech-standards",
        version=__version__,
        instructions=SERVER_INSTRUCTIONS,
    )

    @server.tool()
    def resolve_standard(code_or_query: str) -> dict[str, Any]:
        """Resolve a mechanical drawing standard code (TCVN / ISO / ASME / BS), its Vietnam validity status, ISO equivalent, latest ISO edition, replacements, and known code traps (e.g., TCVN 3743 vs 3746, TCVN 7573 vs 3824, TCVN 7582, TCVN 7584, TCVN 2244-1, ISO 2768-2)."""
        return _invoke_tool(_resolve_standard, code_or_query)

    @server.tool()
    def lookup_tolerance_zone(nominal_mm: float, zone: str) -> dict[str, Any]:
        """Look up exact ISO 286-1:2010 / ISO 286-2:2010 / TCVN 2244-2245:1999 limit deviations (um and mm) for a single hole (uppercase, e.g. 'H7', 'K7', 'M6') or shaft (lowercase, e.g. 'g6', 'p6', 'js6') tolerance zone."""
        return _invoke_tool(_lookup_tolerance_zone, nominal_mm=nominal_mm, zone=zone)

    @server.tool()
    def lookup_fit(
        nominal_mm: float,
        hole_or_fit: str,
        shaft_zone: str | None = None,
    ) -> dict[str, Any]:
        """Compute exact ISO 286 / TCVN 2245 hole-shaft fit limits, max/min clearance or interference, fit classification (clearance/transition/interference), and fit basis. Pass either 'H7/g6' in hole_or_fit or separate hole_or_fit='H7' and shaft_zone='g6'."""
        return _invoke_tool(
            _lookup_fit,
            nominal_mm=nominal_mm,
            hole_or_fit=hole_or_fit,
            shaft_zone=shaft_zone,
        )

    @server.tool()
    def lookup_general_tolerance(
        nominal_mm: float,
        tolerance_class: str,
        category: str = "linear",
    ) -> dict[str, Any]:
        """Look up general tolerances per TCVN 2263-1:2007 (ISO 2768-1: linear, chamfer_radius, angular; classes f/m/c/v) or TCVN 2263-2:2007 (ISO 2768-2: straightness_flatness, perpendicularity, symmetry, circular_runout; classes H/K/L, with ISO 22081:2021 withdrawal warning)."""
        return _invoke_tool(
            _lookup_general_tolerance,
            nominal_mm=nominal_mm,
            tolerance_class=tolerance_class,
            category=category,
        )

    @server.tool()
    def calc_taper(
        large_diameter_mm: float | None = None,
        small_diameter_mm: float | None = None,
        length_mm: float | None = None,
        taper_ratio: float | str | None = None,
        included_angle_deg: float | None = None,
        half_angle_deg: float | None = None,
    ) -> dict[str, Any]:
        """Solve cone/taper geometry per ISO 3040:2016 and TCVN 4367:1986 (C = (D-d)/L = 2*tan(alpha/2)). Provide (D, d, L) or one of taper_ratio (e.g. '1:10' or 0.1), included_angle_deg, or half_angle_deg."""
        return _invoke_tool(
            _calc_taper,
            large_diameter_mm=large_diameter_mm,
            small_diameter_mm=small_diameter_mm,
            length_mm=length_mm,
            taper_ratio=taper_ratio,
            included_angle_deg=included_angle_deg,
            half_angle_deg=half_angle_deg,
        )

    @server.tool()
    def calc_bonus_tolerance(
        feature_type: str,
        min_size_mm: float,
        max_size_mm: float,
        actual_size_mm: float,
        geometric_tolerance_mm: float,
        modifier: str = "M",
        system: str = "ISO",
    ) -> dict[str, Any]:
        """Calculate exact MMR/LMR (ISO 2692:2021) or MMC/LMC (ASME Y14.5-2018) bonus tolerance, total allowable geometric tolerance, and virtual condition (MMVC/LMVC/VC)."""
        return _invoke_tool(
            _calc_bonus_tolerance,
            feature_type=feature_type,
            min_size_mm=min_size_mm,
            max_size_mm=max_size_mm,
            actual_size_mm=actual_size_mm,
            geometric_tolerance_mm=geometric_tolerance_mm,
            modifier=modifier,
            system=system,
        )

    @server.tool()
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
        """Validate a GD&T feature control frame deterministically under ISO GPS (TCVN 5906:2007 / ISO 1101:2017 / ISO 8015:2011) or ASME Y14.5-2018 (R2024). Enforces ASME 2018 removal of concentricity & symmetry, datum rules, diameter zone compatibility, and material/principle modifiers."""
        return _invoke_tool(
            _verify_gdt_frame,
            characteristic=characteristic,
            tolerance_mm=tolerance_mm,
            system=system,
            datums=datums,
            diameter_zone=diameter_zone,
            material_modifier=material_modifier,
            applied_to=applied_to,
            extra_modifiers=extra_modifiers,
        )

    @server.tool()
    def lookup_surface_texture(
        ra_um: float | None = None,
        n_grade: str | None = None,
        legacy_tcvn_class: int | None = None,
        process: str | None = None,
        application: str | None = None,
    ) -> dict[str, Any]:
        """Look up surface texture parameters, ISO 4288/21920 cut-off sampling lengths (lr/ln), ISO 1302 N-grades, legacy TCVN 2511:1995 roughness classes (1..14), machining process Ra ranges, and functional recommendations."""
        return _invoke_tool(
            _lookup_surface_texture,
            ra_um=ra_um,
            n_grade=n_grade,
            legacy_tcvn_class=legacy_tcvn_class,
            process=process,
            application=application,
        )

    @server.tool()
    def search_standards_clauses(
        query: str,
        system: str | None = None,
        domain: str | None = None,
        limit: int = 5,
    ) -> dict[str, Any]:
        """Search verified mechanical drawing standard clauses using Hybrid SQLite FTS5 BM25 + exact standard-code boosting. Supports Vietnamese and English queries and system filtering ('TCVN/ISO', 'ASME', 'BS')."""
        return _invoke_tool(
            _search_standards_clauses,
            query=query,
            system=system,
            domain=domain,
            limit=limit,
        )

    @server.tool()
    def solve_dimension_chain(
        links: list[dict[str, Any]],
        mode: str = "forward",
        target_closing_tol_mm: float | None = None,
        allocation_method: str = "equal_it",
        confidence_k: float = 1.0,
    ) -> dict[str, Any]:
        """Solve a 1D linear dimension chain: forward mode computes exact worst-case (ES_sigma, EI_sigma, T_sigma) and probabilistic RSS; inverse mode allocates tolerances by equal_it (with compensating link) or equal_tolerance."""
        return _invoke_tool(
            _solve_dimension_chain,
            links=links,
            mode=mode,
            target_closing_tol_mm=target_closing_tol_mm,
            allocation_method=allocation_method,
            confidence_k=confidence_k,
        )

    @server.tool()
    def lookup_metric_thread(
        designation: str,
        tolerance_class: str = "6H/6g",
    ) -> dict[str, Any]:
        """Look up ISO metric screw thread basic profile (d2, d1, H1), ISO 965-1 / TCVN 1917 nut & bolt limit dimensions (6H/6g, 6H/6h, 7H/6g, 6G/6e, 5H/4h), tap drill size, ISO 273 clearance holes, and DIN 912 / ISO 4762 counterbore dimensions."""
        return _invoke_tool(
            _lookup_metric_thread,
            designation=designation,
            tolerance_class=tolerance_class,
        )

    @server.tool()
    def lookup_key_keyway(
        shaft_diameter_mm: float,
        fit_type: str = "normal",
    ) -> dict[str, Any]:
        """Look up DIN 6885-A / TCVN 2261 parallel key size (b x h), shaft/hub keyway depths (t1, t2) with tolerances, and live ISO 286 width limits for free (H9/D10), normal (N9/JS9), or tight (P9/P9) keyway fits."""
        return _invoke_tool(
            _lookup_key_keyway,
            shaft_diameter_mm=shaft_diameter_mm,
            fit_type=fit_type,
        )

    @server.tool()
    def lookup_bearing_fit(
        bore_mm: float,
        outer_diameter_mm: float | None = None,
        load_type: str = "rotating_inner",
        load_intensity: str = "normal",
        bearing_type: str = "ball",
    ) -> dict[str, Any]:
        """Select recommended rolling bearing shaft and housing ISO 286 tolerance zones (ISO 492 / TCVN 1484) with live um/mm limits based on load_type (rotating_inner/rotating_outer/indeterminate), load_intensity (light/normal/heavy), and bearing_type (ball/roller)."""
        return _invoke_tool(
            _lookup_bearing_fit,
            bore_mm=bore_mm,
            outer_diameter_mm=outer_diameter_mm,
            load_type=load_type,
            load_intensity=load_intensity,
            bearing_type=bearing_type,
        )

    @server.tool()
    def lookup_standard_taper(designation: str) -> dict[str, Any]:
        """Look up standard machine tool tapers: Morse (MT0-MT7), ISO 7:24 Steep (ISO30/40/45/50), Brown & Sharpe (BS1-BS12), and Metric 1:20 (ME4-ME200) with exact taper ratio, included/half angles, and gauge diameters."""
        return _invoke_tool(_lookup_standard_taper, designation=designation)

    @server.tool()
    def lookup_material(query: str) -> dict[str, Any]:
        """Look up density, Young's modulus, Poisson's ratio, yield strength, UTS, typical hardness, and applications for common engineering materials (C45, CT3, 40Cr, SUS304, SUS316, GX15-32, GX20-40, Al6061-T6, Al7075-T6, CuZn37, CuSn10)."""
        return _invoke_tool(_lookup_material, query=query)

    @server.tool()
    def get_drawing_review_checklist(drawing_type: str = "all") -> dict[str, Any]:
        """Return structured HCMUTE + Trinh Chat T2 + TCVN/ISO mechanical drawing review checklist rules filtered by drawing_type ('all', 'general', 'manufacturing', 'assembly', or 'schematic')."""
        return _invoke_tool(_get_drawing_review_checklist, drawing_type=drawing_type)

    @server.tool()
    def lookup_machine_joint_fit(
        joint_type: str,
        nominal_mm: float,
        load_condition: str = "normal",
    ) -> dict[str, Any]:
        """Select standard machine & gearbox joint ISO 286 fits (gear_to_shaft, coupling_to_shaft, bearing_inner_to_shaft, bearing_outer_to_housing, bearing_cap_to_housing, oil_slinger_to_shaft, spacer_sleeve_to_shaft, dowel_pin_to_housing, bearing_cup_to_housing, worm_wheel_rim_to_hub) with live um clearances/interferences, recommended Ra, GD&T controls, and Trinh Chat T2 / Ninh Duc Ton citations."""
        return _invoke_tool(
            _lookup_machine_joint_fit,
            joint_type=joint_type,
            nominal_mm=nominal_mm,
            load_condition=load_condition,
        )

    @server.tool()
    def lookup_spline_fit(
        nominal_d_mm: float,
        series: str = "medium",
        centering: str = "minor_d",
        fit_type: str = "sliding",
    ) -> dict[str, Any]:
        """Look up TCVN 2324:1978 / ISO 14:1982 straight-sided spline geometry (z x d x D x b across light/medium/heavy series), centering mode (minor_d, major_D, flank_b), drawing callout, and live ISO 286 um limits for d, D, and tooth width b."""
        return _invoke_tool(
            _lookup_spline_fit,
            nominal_d_mm=nominal_d_mm,
            series=series,
            centering=centering,
            fit_type=fit_type,
        )

    @server.tool()
    def lookup_gear_accuracy(
        accuracy_spec: str | None = None,
        module_mm: float | None = None,
        pitch_diameter_mm: float | None = None,
        peripheral_velocity_ms: float | None = None,
        gear_type: str = "spur",
    ) -> dict[str, Any]:
        """Decode TCVN 1067:1984 / ISO 1328-1 cylindrical gear accuracy notation (e.g., '7-7-7-B', '8-7-7-C', '8-7-6-Ba'), recommend grade from peripheral velocity v (m/s) for spur or helical gears, and return tabulated F_p, F_r, f_pt, f_f, F_beta, and minimum backlash j_nmin with center-distance tolerance ±f_a."""
        return _invoke_tool(
            _lookup_gear_accuracy,
            accuracy_spec=accuracy_spec,
            module_mm=module_mm,
            pitch_diameter_mm=pitch_diameter_mm,
            peripheral_velocity_ms=peripheral_velocity_ms,
            gear_type=gear_type,
        )

    @server.tool()
    def calc_gearbox_housing_dims(
        center_distance_aw_mm: float,
        stages: int = 1,
    ) -> dict[str, Any]:
        """Deterministically calculate cast iron (GX15-32) gearbox housing structural dimensions per Trinh Chat T2 Table 18-1..18-7: wall thicknesses delta/delta1, stiffening ribs e/h, rounded ISO metric bolts d1..d5 (M6..M36), flange & base thicknesses, internal clearances, inspection cover, breather, dowel pins, and oil drain plug."""
        return _invoke_tool(
            _calc_gearbox_housing_dims,
            center_distance_aw_mm=center_distance_aw_mm,
            stages=stages,
        )

    @server.tool()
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
        """Deterministically size and verify rotating shafts per Trinh Chat T1 Ch. 10 (preliminary d_sb, equivalent moment M_td, standard diameters) and Shigley Ch. 6-7 (Marin factors ka..ke, DE-Goodman / DE-ASME-Elliptic / Gerber / Soderberg fatigue, Langer first-cycle yield, and exact kb(d)-converged minimum diameter)."""
        return _invoke_tool(
            _calc_shaft_design,
            torque_nm=torque_nm,
            power_kw=power_kw,
            speed_rpm=speed_rpm,
            bending_moment_nm=bending_moment_nm,
            allowable_tau_mpa=allowable_tau_mpa,
            allowable_sigma_mpa=allowable_sigma_mpa,
            sut_mpa=sut_mpa,
            sy_mpa=sy_mpa,
            ma_nm=ma_nm,
            mm_nm=mm_nm,
            ta_nm=ta_nm,
            tm_nm=tm_nm,
            surface_finish=surface_finish,
            reliability_pct=reliability_pct,
            temperature_c=temperature_c,
            kf=kf,
            kfs=kfs,
            diameter_mm=diameter_mm,
            target_safety_factor=target_safety_factor,
            criterion=criterion,
        )

    @server.tool()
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
        """Deterministically calculate ISO 898-1 / Shigley Ch. 8 metric bolted tension joint properties (M5-M36, classes 4.6-12.9): tensile stress area At, Sp/Sy/Sut, proof load Fp, preload Fi (0.75*Fp reusable or 0.90*Fp permanent), tightening torque T=K*Fi*d, and service-load bolt/member forces plus proof (np), load (nL), and joint separation (n0) factors."""
        return _invoke_tool(
            _calc_bolted_joint,
            thread_size=thread_size,
            property_class=property_class,
            joint_type=joint_type,
            torque_coeff_k=torque_coeff_k,
            external_load_kn=external_load_kn,
            stiffness_c=stiffness_c,
            kb_kn_mm=kb_kn_mm,
            km_kn_mm=km_kn_mm,
        )

    @server.tool()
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
        """Deterministically compute rolling bearing equivalent dynamic load Q=(X*V*Fr+Y*Fa)*kt*kd, ISO 281 reliability factor a1 (90-99.95%), rating life L10/L10h/Lna/Lnah, and/or inverse required basic dynamic capacity C_req (ball p=3, roller p=10/3)."""
        return _invoke_tool(
            _calc_bearing_life,
            bearing_type=bearing_type,
            radial_load_kn=radial_load_kn,
            axial_load_kn=axial_load_kn,
            speed_rpm=speed_rpm,
            X=X,
            Y=Y,
            V=V,
            kt=kt,
            kd=kd,
            reliability_pct=reliability_pct,
            dynamic_rating_c_kn=dynamic_rating_c_kn,
            target_life_hours=target_life_hours,
        )

    @server.tool()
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
        """Deterministically calculate cylindrical spur/helical gear pair geometry (ISO 54 / TCVN 2257 module verification, mt, alpha_t, pitch/tip/root/base diameters, working center distance aw, contact ratios epsilon_alpha/epsilon_beta), mesh forces (Ft, Fr, Fa), pitch-line velocity, and TCVN 1067:1984 accuracy grade recommendation."""
        return _invoke_tool(
            _calc_gear_geometry_forces,
            module_n_mm=module_n_mm,
            z1=z1,
            z2=z2,
            helix_angle_deg=helix_angle_deg,
            pressure_angle_deg=pressure_angle_deg,
            face_width_mm=face_width_mm,
            torque1_nm=torque1_nm,
            power_kw=power_kw,
            speed1_rpm=speed1_rpm,
            x1=x1,
            x2=x2,
        )

    @server.tool()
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
        """Deterministically size and validate classical V-belt drives (Z/O, A, B, C, D, E) per Trinh Chat T1 Ch. 4 & ISO 4184: validates d1 >= d1_min and v <= v_max, snaps d2 and pitch length L to standard series, solves exact center distance a, checks wrap angle alpha1 >= 120 deg and flex frequency i <= 10 Hz, and computes circumferential force Ft."""
        return _invoke_tool(
            _calc_vbelt_drive,
            profile=profile,
            d1_mm=d1_mm,
            ratio=ratio,
            d2_mm=d2_mm,
            speed1_rpm=speed1_rpm,
            power_kw=power_kw,
            slip_factor=slip_factor,
            target_center_distance_mm=target_center_distance_mm,
        )

    @server.tool()
    def lookup_mechanism(
        mechanism_id: str | None = None,
        query: str | None = None,
        category: str | None = None,
        input_motion: str | None = None,
        output_motion: str | None = None,
        motion_conversion: str | None = None,
        limit: int = 10,
    ) -> dict[str, Any]:
        """Look up curated mechanical mechanisms from Neil Sclater's Sourcebook (39 mechanisms across 7 families: linkages, intermittent_motion, cams_and_followers, gears_and_drives, couplings_clutches_brakes, screws_and_linear, springs_and_flexures) by exact mechanism_id, strict motion/category filters, or bilingual EN/VI keyword query."""
        return _invoke_tool(
            _lookup_mechanism,
            mechanism_id=mechanism_id,
            query=query,
            category=category,
            input_motion=input_motion,
            output_motion=output_motion,
            motion_conversion=motion_conversion,
            limit=limit,
        )

    @server.tool()
    def calc_four_bar_linkage(
        ground_mm: float,
        input_link_mm: float,
        coupler_mm: float,
        output_link_mm: float,
        crank_angle_deg: float | None = None,
        assembly_mode: str = "open",
    ) -> dict[str, Any]:
        """Deterministically classify a planar four-bar linkage by Grashof's law (crank_rocker, double_crank_drag_link, double_rocker_grashof, rocker_crank, change_point, non_grashof_triple_rocker), compute extreme transmission angles (flagging mu_min < 40 deg or mu_max > 140 deg), and optionally solve exact open/crossed loop-closure kinematics."""
        return _invoke_tool(
            _calc_four_bar_linkage,
            ground_mm=ground_mm,
            input_link_mm=input_link_mm,
            coupler_mm=coupler_mm,
            output_link_mm=output_link_mm,
            crank_angle_deg=crank_angle_deg,
            assembly_mode=assembly_mode,
        )

    @server.tool()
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
        """Deterministically solve kinematics and forces for classic mechanisms: 'geneva_external' (center distance, dwell/indexing ratios, exact peak angular velocity & acceleration), 'slider_crank' (inline/offset stroke, time ratio Q, exact displacement/velocity/acceleration), or 'power_screw' (trapezoidal/Acme/square raising & lowering torques, self-locking check, and efficiency)."""
        return _invoke_tool(
            _calc_mechanism_kinematics,
            mechanism_type=mechanism_type,
            n_slots=n_slots,
            crank_radius_mm=crank_radius_mm,
            crank_rpm=crank_rpm,
            rod_length_mm=rod_length_mm,
            crank_angle_deg=crank_angle_deg,
            offset_mm=offset_mm,
            pitch_diameter_mm=pitch_diameter_mm,
            pitch_mm=pitch_mm,
            axial_load_n=axial_load_n,
            friction_coeff=friction_coeff,
            starts=starts,
            thread_angle_deg=thread_angle_deg,
            collar_friction_coeff=collar_friction_coeff,
            collar_diameter_mm=collar_diameter_mm,
        )

    @server.tool()
    def inspect_step_model(
        step_path: str,
        material: str = "C45",
    ) -> dict[str, Any]:
        """Inspect a 3D STEP/IGES CAD file (requires optional `mech-standards[cad]` extra) and deterministically extract exact bounding box, volume, surface area, mass, internal holes, external cylinders, fillets, tapers/cones, and primary datum plane candidates."""
        from mech_standards.cad import inspect_step_model as _inspect_step_model

        return _invoke_tool(_inspect_step_model, step_path=step_path, material=material)

    @server.tool()
    def export_step_drawing(
        step_path: str,
        output_dir: str,
        title: str = "CHI TIET CO KHI",
        drawing_no: str = "BV-01",
        material: str = "C45",
        sheet_size: str = "A3",
        scale: str = "auto",
        system: str = "ISO",
        general_tol_class: str = "m",
        general_geo_class: str = "K",
        default_ra_um: float = 6.3,
        feature_tolerances: list[dict[str, Any]] | None = None,
        gdt_callouts: list[dict[str, Any]] | None = None,
        formats: list[str] | None = None,
    ) -> dict[str, Any]:
        """Generate standards-compliant 2D engineering drawings (.dxf, .svg, .pdf) from a 3D STEP/IGES CAD model using OpenCASCADE HLR projections, automatic TCVN 7286 scaling, TCVN 3821 title block, and deterministic ISO 286 / ISO 2768 / GD&T / surface texture integration."""
        from mech_standards.cad import export_step_drawing as _export_step_drawing

        return _invoke_tool(
            _export_step_drawing,
            step_path=step_path,
            output_dir=output_dir,
            title=title,
            drawing_no=drawing_no,
            material=material,
            sheet_size=sheet_size,
            scale=scale,
            system=system,
            general_tol_class=general_tol_class,
            general_geo_class=general_geo_class,
            default_ra_um=default_ra_um,
            feature_tolerances=feature_tolerances,
            gdt_callouts=gdt_callouts,
            formats=formats,
        )
    @server.resource(
        "mech-standards://registry/summary",
        name="standards_registry_summary",
        description="Complete summary of registered TCVN / ISO / ASME / BS mechanical drawing standards and known code traps.",
        mime_type="application/json",
    )
    def get_registry_summary() -> str:
        text = (
            resources.files("mech_standards.data")
            .joinpath("standards_registry.json")
            .read_text(encoding="utf-8")
        )
        data = json.loads(text)
        summary = [
            {
                "code": s["code"],
                "system": s["system"],
                "status_vn": s["status_vn"],
                "iso_equivalent": s["iso_equivalent"],
                "latest_iso": s["latest_iso"],
                "title_en": s["title_en"],
            }
            for s in data["standards"]
        ]
        return json.dumps({"count": len(summary), "standards": summary}, ensure_ascii=False, indent=2)

    @server.resource(
        "mech-standards://gdt/iso-vs-asme",
        name="gdt_iso_vs_asme_rules",
        description="Structured rules comparing ISO GPS (TCVN 5906 / ISO 1101 / ISO 8015) vs ASME Y14.5-2018 (R2024).",
        mime_type="application/json",
    )
    def get_gdt_rules() -> str:
        return (
            resources.files("mech_standards.data")
            .joinpath("gdt_rules.json")
            .read_text(encoding="utf-8")
        )

    @server.prompt(
        name="review_mechanical_drawing",
        description="Structured neuro-symbolic workflow prompt for reviewing a mechanical engineering drawing.",
    )
    def review_mechanical_drawing_prompt(
        system: str = "TCVN/ISO",
        drawing_context: str = "",
    ) -> str:
        return (
            f"You are reviewing a mechanical engineering drawing governed by **{system}**.\n"
            "Follow the Neuro-Symbolic Standards Protocol strictly:\n"
            "1. Confirm the governing standard system first: TCVN/ISO (ISO 8015 Independency Principle default, First-Angle projection default) "
            "vs ASME Y14.5-2018 (Rule #1 Envelope default, Third-Angle projection default, 12 GD&T characteristics).\n"
            "2. NEVER estimate or recall tolerance table values from memory — ALWAYS invoke `lookup_fit`, `lookup_tolerance_zone`, "
            "`lookup_general_tolerance`, `calc_taper`, `calc_bonus_tolerance`, `verify_gdt_frame`, `lookup_surface_texture`, "
            "`resolve_standard`, and `search_standards_clauses`.\n"
            "3. Report exact TCVN code, publication year, Vietnam validity status, ISO equivalent, and latest ISO update (flagging withdrawn "
            "ISO 2768-2 -> ISO 22081:2021, ISO 1302/4287 -> ISO 21920:2021, and any code traps).\n"
            f"\nDrawing context:\n{drawing_context or '(provide drawing notes, title block, fits, and GD&T frames)'}"
        )

    return server


mcp = create_server()


def main() -> None:
    """Run the mech-standards MCP server over stdio."""
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
