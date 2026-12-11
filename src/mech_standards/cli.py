"""CLI entrypoint (`mech-standards`) for deterministic mechanical drawing standards lookup."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

from mech_standards import __version__
from mech_standards.db import build_database
from mech_standards.engine import (
    calc_bonus_tolerance,
    calc_taper,
    lookup_fit,
    lookup_general_tolerance,
    lookup_surface_texture,
    lookup_tolerance_zone,
    resolve_standard,
    search_standards_clauses,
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
