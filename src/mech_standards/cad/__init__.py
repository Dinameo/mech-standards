"""Optional 3D STEP/IGES to 2D TCVN/ISO/ASME engineering drawing CAD pipeline (`mech-standards[cad]`)."""

from __future__ import annotations

from importlib import import_module
from typing import Any

CAD_INSTALL_HINT = (
    'Optional CAD dependencies are not installed. Install them with: '
    'pip install "mech-standards[cad]" (or uv pip install -e ".[cad]" on Python 3.11-3.13).'
)

_REQUIRED_CAD_MODULES = (
    ("OCP.STEPControl", "cadquery-ocp"),
    ("ezdxf", "ezdxf"),
    ("matplotlib", "matplotlib"),
)


def ensure_cad_dependencies() -> None:
    """Verify that optional CAD dependencies (`cadquery-ocp`, `ezdxf`, `matplotlib`) are installed."""
    missing: list[str] = []
    for mod_name, pkg_name in _REQUIRED_CAD_MODULES:
        try:
            import_module(mod_name)
        except ImportError:
            missing.append(pkg_name)
    if missing:
        raise ValueError(
            f"Missing optional CAD packages: {', '.join(missing)}. {CAD_INSTALL_HINT}"
        )


def inspect_step_model(step_path: str, material: str = "C45") -> dict[str, Any]:
    """Read a 3D STEP/IGES file and deterministically extract mass properties and mechanical features."""
    ensure_cad_dependencies()
    from mech_standards.cad.step_reader import inspect_step_model as _inspect

    return _inspect(step_path=step_path, material=material)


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
    feature_tolerances: list[dict[str, Any]] | dict[str, str] | None = None,
    gdt_callouts: list[dict[str, Any]] | None = None,
    formats: list[str] | None = None,
) -> dict[str, Any]:
    """Generate TCVN/ISO GPS (or ASME Y14.5-2018) 2D engineering drawings (.dxf, .svg, .pdf) from a 3D STEP/IGES model."""
    ensure_cad_dependencies()
    from mech_standards.cad.exporters import export_step_drawing as _export

    return _export(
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


__all__ = [
    "CAD_INSTALL_HINT",
    "ensure_cad_dependencies",
    "export_step_drawing",
    "inspect_step_model",
]
