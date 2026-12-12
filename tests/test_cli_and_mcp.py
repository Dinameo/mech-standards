"""CLI smoke tests and live MCP stdio JSON-RPC integration tests."""

from __future__ import annotations

import asyncio
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


def _run_cli(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "mech_standards.cli", *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )


def test_cli_smoke_subcommands() -> None:
    p_fit = _run_cli("fit", "30", "H7/g6")
    assert p_fit.returncode == 0
    fit_data = json.loads(p_fit.stdout)
    assert fit_data["fit_type"] == "clearance"
    assert fit_data["min_clearance_um"] == 7
    assert fit_data["max_clearance_um"] == 41

    p_res = _run_cli("resolve", "TCVN 3743")
    assert p_res.returncode == 0
    res_data = json.loads(p_res.stdout)
    assert res_data["standard"]["status_vn"] == "non_mechanical_trap"

    p_gdt = _run_cli("gdt", "concentricity", "0.05", "--system", "ASME", "--datums", "A", "--diameter")
    assert p_gdt.returncode == 0
    gdt_data = json.loads(p_gdt.stdout)
    assert gdt_data["valid"] is False

    p_gen = _run_cli("general", "150", "K", "--category", "perpendicularity")
    assert p_gen.returncode == 0
    gen_data = json.loads(p_gen.stdout)
    assert gen_data["tolerance_mm"] == 0.6
    assert any("ISO 22081:2021" in w for w in gen_data["warnings"])

    p_err = _run_cli("zone", "-5", "H7")
    assert p_err.returncode == 1
    assert "error" in json.loads(p_err.stderr)


def test_mcp_stdio_live_end_to_end() -> None:
    """Spawn live `python -m mech_standards.mcp_server` over stdio and run full MCP handshake + tool calls."""

    async def _exercise_mcp() -> dict[str, Any]:
        params = StdioServerParameters(
            command=sys.executable,
            args=["-m", "mech_standards.mcp_server"],
            cwd=str(Path(__file__).resolve().parents[1]),
        )
        async with (
            stdio_client(params) as (read_stream, write_stream),
            ClientSession(read_stream, write_stream) as session,
        ):
            init_res = await session.initialize()
            tools_res = await session.list_tools()
            resources_res = await session.list_resources()
            prompts_res = await session.list_prompts()

            fit_call = await session.call_tool(
                "lookup_fit",
                {"nominal_mm": 30, "hole_or_fit": "H7/g6"},
            )
            resolve_call = await session.call_tool(
                "resolve_standard",
                {"code_or_query": "TCVN 2244-1"},
            )
            gdt_call = await session.call_tool(
                "verify_gdt_frame",
                {
                    "characteristic": "concentricity",
                    "tolerance_mm": 0.05,
                    "system": "ASME",
                    "datums": ["A"],
                    "diameter_zone": True,
                },
            )
            search_call = await session.call_tool(
                "search_standards_clauses",
                {"query": "ISO 2768-2 withdrawal", "system": "TCVN/ISO", "limit": 2},
            )

            server_info = init_res.server_info
            return {
                "server_name": server_info.name,
                "tool_names": sorted(t.name for t in tools_res.tools),
                "resource_uris": sorted(str(r.uri) for r in resources_res.resources),
                "prompt_names": sorted(p.name for p in prompts_res.prompts),
                "fit_payload": json.loads(fit_call.content[0].text),
                "resolve_payload": json.loads(resolve_call.content[0].text),
                "gdt_payload": json.loads(gdt_call.content[0].text),
                "search_payload": json.loads(search_call.content[0].text),
            }

    out = asyncio.run(_exercise_mcp())
    assert out["server_name"] == "mech-standards"
    assert out["tool_names"] == [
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
        "export_step_drawing",
        "get_drawing_review_checklist",
        "inspect_step_model",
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
    assert "mech-standards://registry/summary" in out["resource_uris"]
    assert "mech-standards://gdt/iso-vs-asme" in out["resource_uris"]
    assert "review_mechanical_drawing" in out["prompt_names"]

    assert out["fit_payload"]["fit"] == "H7/g6"
    assert out["fit_payload"]["fit_type"] == "clearance"
    assert out["fit_payload"]["min_clearance_um"] == 7
    assert out["fit_payload"]["max_clearance_um"] == 41

    assert out["resolve_payload"]["found"] is True
    assert any("do NOT exist in VSQI" in w for w in out["resolve_payload"]["standard"]["warnings"])

    assert out["gdt_payload"]["valid"] is False
    assert any("REMOVED in ASME Y14.5-2018" in e for e in out["gdt_payload"]["errors"])

    assert out["search_payload"]["results"][0]["clause_id"] == "TCVN-2263-2-2007-ISO-22081"


def test_mcp_stdio_preserves_informative_error_details() -> None:
    """QA regression: invalid-parameter MCP calls must return is_error=True with specific diagnostic text."""

    async def _exercise_errors() -> dict[str, tuple[bool, str]]:
        params = StdioServerParameters(
            command=sys.executable,
            args=["-m", "mech_standards.mcp_server"],
            cwd=str(Path(__file__).resolve().parents[1]),
        )
        async with (
            stdio_client(params) as (read_stream, write_stream),
            ClientSession(read_stream, write_stream) as session,
        ):
            await session.initialize()
            zone_err = await session.call_tool("lookup_tolerance_zone", {"nominal_mm": -5, "zone": "H7"})
            fit_err = await session.call_tool("lookup_fit", {"nominal_mm": 30, "hole_or_fit": "g6/H7"})
            gen_err = await session.call_tool(
                "lookup_general_tolerance",
                {"nominal_mm": 0.2, "tolerance_class": "m", "category": "linear"},
            )
            return {
                "zone": (bool(zone_err.is_error), zone_err.content[0].text),
                "fit": (bool(fit_err.is_error), fit_err.content[0].text),
                "gen": (bool(gen_err.is_error), gen_err.content[0].text),
            }

    errs = asyncio.run(_exercise_errors())
    assert errs["zone"][0] is True
    assert "out of ISO 286-1 range" in errs["zone"][1]

    assert errs["fit"][0] is True
    assert "must be a HOLE" in errs["fit"][1]

    assert errs["gen"][0] is True
    assert "outside the tabulated ISO 2768-1 range" in errs["gen"][1]
