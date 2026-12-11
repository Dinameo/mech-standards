# mech-standards

**Neuro-Symbolic Mechanical Drawing Standards Core (TCVN / ISO / ASME)** — deterministic tolerance engine, verified SQLite/JSON standards knowledge base, Hybrid FTS5 BM25 clause search, CLI, MCP stdio server, and packaged AI Skill.

> **Core Principle:** LLMs must never guess tolerance table numbers, GD&T rules, or standard validity from memory. All numerical lookups, standard resolution, and GD&T validations execute deterministically in Python against verified structured datasets.

## Features

- **Exact ISO 286-1:2010 / ISO 286-2:2010 / TCVN 2244–2245:1999 Engine (`iso286.py`)**
  - Full `IT01..IT18` Table 1 values across `> 0` up to `3150 mm` (strict `(lower, upper]` interval boundaries).
  - Exact shaft fundamental deviations (`a..zc`) and hole fundamental deviations (`A..ZC`), including ISO 286-1 **$\Delta$ rules** (`K, M, N <= IT8`, `P..ZC <= IT7`), `<= 3 mm` ($\Delta = 0$) rules, `J6/J7/J8`, `j5..j8`, `N9..N18`, and the `M6 (250..315] ES = -9 μm` footnote exception.
  - Fit solver (`H7/g6`, `H7/k6`, `H7/p6`, shaft-basis `K7/h6`, etc.) with exact clearances, interferences, fit classification, and fit basis.
- **Exact General Tolerances (`TCVN 2263-1:2007` / `ISO 2768-1` & `TCVN 2263-2:2007` / `ISO 2768-2`)**
  - Linear, external radii/chamfers, angular (`f, m, c, v`), plus straightness/flatness, perpendicularity, symmetry, and circular runout (`H, K, L`) with automatic **`ISO 22081:2021` withdrawal warning**.
- **Verified Standards Registry & Trap Detector (`standards_registry.json` + SQLite)**
  - Resolves TCVN, ISO, ASME, and BS standards with Vietnam validity status, ISO equivalents, latest ISO editions, replacements, and code-trap warnings (`TCVN 3743` vs `3746`, `TCVN 7573` vs `3824`, `TCVN 7582`, `TCVN 7584`, `TCVN 2244-1/2`, `TCVN 2-74`, `TCVN 2511:1995`, `ISO 2768-2`).
- **Deterministic GD&T Frame Verifier (`ISO GPS` vs `ASME Y14.5-2018 (R2024)`)**
  - Enforces ISO 8015 Independency (`Ⓔ` override, 14 characteristics) vs ASME Rule #1 Envelope (`Ⓘ` override, 12 characteristics — rejects removed `concentricity` & `symmetry`), datum policies, `Ø` zone compatibility, and `MMR/LMR/RPR` vs `MMC/LMC`.
- **Cone/Taper Calculator (`ISO 3040:2016`), Bonus Tolerance & Virtual Condition (`ISO 2692:2021`), Surface Texture (`TCVN 5707/5120/2511` & `ISO 21920-1..3:2021`)**.
- **Hybrid SQLite FTS5 BM25 Clause Search**
  - Unicode diacritic-insensitive tokenization (`unicode61 remove_diacritics 2`) supporting Vietnamese & English queries, exact standard-code boosting, and system filtering (`TCVN/ISO`, `ASME`, `BS`).
- **CLI (`mech-standards`), MCP Stdio Server (`mech-standards-mcp`), and Packaged AI Skill (`skill/mechanical-drawing-standards/`)**.

## Installation (`uv` + Python 3.13)

```bash
uv venv --python 3.13
uv pip install -e ".[dev]"
```

Run the test suite (including 80+ verified golden benchmarks and live MCP stdio verification):

```bash
.venv/Scripts/pytest -v        # Windows
# .venv/bin/pytest -v          # Linux/macOS
```

## CLI Usage (`mech-standards`)

```bash
# Resolve standard code & trap checks
mech-standards resolve "TCVN 3743"
mech-standards resolve "TCVN 2244-1"
mech-standards resolve "ISO 2768-2"

# Exact ISO 286 / TCVN 2245 tolerance zone & fit lookups
mech-standards zone 25 K7
mech-standards fit 30 H7/g6
mech-standards fit 50 H7 p6

# General tolerances (TCVN 2263-1/2 / ISO 2768-1/2)
mech-standards general 85 m --category linear
mech-standards general 150 K --category perpendicularity

# Taper / Cone geometry (ISO 3040:2016)
mech-standards taper --D 40 --d 30 --L 100
mech-standards taper --ratio 1:10 --D 50 --L 80

# MMR/LMR (MMC/LMC) bonus tolerance & virtual condition
mech-standards bonus --type hole --min 20.0 --max 20.021 --actual 20.015 --geo 0.05 --modifier M --system ISO

# GD&T feature control frame validation
mech-standards gdt concentricity 0.05 --system ASME --datums A --diameter
mech-standards gdt position 0.1 --system ISO --datums A B --diameter --modifier M

# Surface texture (TCVN 5707/5120/2511 & ISO 21920)
mech-standards surface --ra 1.6
mech-standards surface --legacy-class 7

# Hybrid FTS5 BM25 clause search
mech-standards search "ISO 2768-2 withdrawal" --system ISO
mech-standards search "concentricity removed" --system ASME
```

## MCP Stdio Server Registration (`mech-standards-mcp`)

Register `mech-standards-mcp` in any MCP-compatible client (e.g., Claude Desktop, Cursor, Orca, Antigravity):

```json
{
  "mcpServers": {
    "mech-standards": {
      "command": "/absolute/path/to/.venv/Scripts/mech-standards-mcp.exe",
      "args": []
    }
  }
}
```

Or run directly via Python module:

```json
{
  "mcpServers": {
    "mech-standards": {
      "command": "/absolute/path/to/.venv/Scripts/python.exe",
      "args": ["-m", "mech_standards.mcp_server"]
    }
  }
}
```

### Exposed MCP Tools (9)
1. `resolve_standard`
2. `lookup_tolerance_zone`
3. `lookup_fit`
4. `lookup_general_tolerance`
5. `calc_taper`
6. `calc_bonus_tolerance`
7. `verify_gdt_frame`
8. `lookup_surface_texture`
9. `search_standards_clauses`

Plus MCP resources (`mech-standards://registry/summary`, `mech-standards://gdt/iso-vs-asme`) and prompt (`review_mechanical_drawing`).

## Packaged AI Skill

The companion AI Skill lives in [`skill/mechanical-drawing-standards/`](skill/mechanical-drawing-standards/SKILL.md) with reference sheets:
- [`skill/mechanical-drawing-standards/SKILL.md`](skill/mechanical-drawing-standards/SKILL.md)
- [`skill/mechanical-drawing-standards/references/standards-matrix.md`](skill/mechanical-drawing-standards/references/standards-matrix.md)
- [`skill/mechanical-drawing-standards/references/iso-vs-asme-rules.md`](skill/mechanical-drawing-standards/references/iso-vs-asme-rules.md)

## Project Layout

```text
src/mech_standards/
  __init__.py
  iso286.py            # Exact ISO 286-1/2 (TCVN 2244-2245) limits & fits engine
  db.py                # Deterministic SQLite builder + Hybrid FTS5 BM25 search
  engine.py            # Unified 9-function deterministic engine
  cli.py               # `mech-standards` CLI entrypoint
  mcp_server.py        # `mech-standards-mcp` MCP stdio server
  data/                # Verified JSON knowledge datasets
skill/mechanical-drawing-standards/
  SKILL.md
  references/
tests/
  test_golden_benchmark.py
  test_cli_and_mcp.py
```
