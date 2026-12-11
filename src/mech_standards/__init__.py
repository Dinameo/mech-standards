"""mech-standards: Neuro-Symbolic Mechanical Drawing Standards Core."""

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

__version__ = "0.1.0"

__all__ = [
    "__version__",
    "calc_bonus_tolerance",
    "calc_taper",
    "lookup_fit",
    "lookup_general_tolerance",
    "lookup_surface_texture",
    "lookup_tolerance_zone",
    "resolve_standard",
    "search_standards_clauses",
    "verify_gdt_frame",
]
