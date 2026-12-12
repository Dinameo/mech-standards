# mech-standards

**Deterministic Neuro-Symbolic Mechanical Drawing Standards Engine (TCVN / ISO GPS / ASME Y14.5-2018)** — exact limits and fits solver, general tolerance tables, GD&T feature control frame verifier, verified SQLite/JSON standards registry with Hybrid FTS5 BM25 clause search, CLI, MCP stdio server, and packaged AI Skill.

[![Python 3.13+](https://img.shields.io/badge/Python-3.13%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![MCP 2.x](https://img.shields.io/badge/MCP-2.x-111827)](https://modelcontextprotocol.io/)
[![Standards: TCVN · ISO GPS · ASME Y14.5-2018](https://img.shields.io/badge/Standards-TCVN%20%C2%B7%20ISO%20GPS%20%C2%B7%20ASME%20Y14.5--2018-0B5394)](#supported-standards--high-risk-code-traps)
[![Tests: 546/546 Passing](https://img.shields.io/badge/Tests-546%2F546%20Passing-16A34A)](#verification--golden-benchmark)
[![Lint: Ruff Clean](https://img.shields.io/badge/Lint-Ruff%20Clean-16A34A)](#verification--golden-benchmark)
[![License: MIT](https://img.shields.io/badge/License-MIT-4B5563)](pyproject.toml)

---

## Overview & Neuro-Symbolic Rationale

General-purpose language models frequently miscalculate `ISO 286` interval boundaries, omit hole $\Delta$-rule shifts, confuse Vietnamese TCVN codes with non-mechanical standards, and conflate `ISO 8015` Independency with `ASME Y14.5` Rule #1 Envelope requirements. `mech-standards` eliminates table recall and regulatory hallucination by routing every numerical lookup, tolerance validation, and standard-code resolution through deterministic Python code backed by structured JSON/SQLite datasets.

| Capability | Raw LLM Prompting | Pure Vector RAG | Neuro-Symbolic `mech-standards` |
|---|---|---|---|
| **ISO 286 / TCVN 2245 Numerical Accuracy** | Approximate; frequent step-boundary and $\Delta$-rule errors | Chunk-splitting degrades multi-column tolerance tables | **100% deterministic** across `> 0` to `3150 mm`, `IT01–IT18`, `a–zc` / `A–ZC`, and footnote exceptions |
| **General Tolerances (`ISO 2768` / `TCVN 2263`)** | Often confuses Part 1 (`f, m, c, v`) and Part 2 (`H, K, L`) | Retrieves text without enforcing `(lower, upper]` ranges | Exact tabulated lookup + automatic **`ISO 22081:2021` withdrawal warning** on Part 2 |
| **Standard Validity & Code Traps** | Frequently hallucinates non-existent or wrong-domain TCVN numbers | Semantic similarity collides on numeric code prefixes | Verified **66-standard registry** flagging traps (`TCVN 3743`, `7573`, `7582`, `7584`, `2244-1`) and superseded editions |
| **GD&T Governing System Separation** | Blends ISO GPS and ASME Y14.5 rules | Cannot execute structural FCF rule checks | Strict **`ISO 8015:2011` Independency** (14 characteristics) vs **`ASME Y14.5-2018` Rule #1** (12 characteristics; rejects removed `concentricity` & `symmetry`) |
| **Bilingual Clause Citation (EN / VI)** | Unverifiable clause references | Weak exact-code recall and Vietnamese diacritic sensitivity | **Hybrid SQLite FTS5 `bm25()`** with exact standard-code boosting and Vietnamese `đ/Đ` diacritic folding |

### Deterministic Mathematical Formulations

Core engineering calculations execute explicitly in [`iso286.py`](src/mech_standards/iso286.py) and [`engine.py`](src/mech_standards/engine.py):

$$
ES(\text{hole}) = -ei(\text{shaft}) + \Delta, \quad \Delta = IT _ n - IT _ {n-1} \quad (\text{ISO 286-1 for } K, M, N \le IT8;\; P\text{..}ZC \le IT7;\; 3 < D \le 500\text{ mm})
\cr
C = \frac{D - d}{L} = 2 \tan\!\left(\frac{\alpha}{2}\right), \quad S _ {\text{slope}} = \frac{C}{2} = \tan\!\left(\frac{\alpha}{2}\right) \quad (\text{ISO 3040:2016})
\cr
t _ {\text{total}} = t _ {\text{geo}} + \text{Bonus}, \quad \text{MMVC} _ {\text{hole}} = D _ {\min} - t _ {\text{geo}}, \quad \text{MMVC} _ {\text{shaft}} = D _ {\max} + t _ {\text{geo}} \quad (\text{ISO 2692:2021})
$$

---

## Architecture

`mech-standards` is organized into three decoupled layers: client interfaces (AI agents, IDEs, and terminal CLI), protocol adapters (MCP stdio server and AI Skill instructions), and the deterministic Python calculation engine plus SQLite/JSON knowledge base.

```mermaid
flowchart LR
    subgraph L1["Layer 1: Clients & Agents"]
        IDE["AI Agent / IDE (Claude Desktop, Cursor, VS Code, Orca)"]
        CLI["Terminal / Automation (mech-standards CLI)"]
    end

    subgraph L2["Layer 2: Protocol & Skill Interface"]
        MCP["MCP Stdio Server: mech-standards-mcp (30 Tools, 2 Resources, 1 Prompt)"]
        SKILL["AI Skill Protocol (SKILL.md + Standards Matrix + ISO vs ASME Rules)"]
    end

    subgraph L3["Layer 3: Deterministic Engine, Knowledge Base & Optional CAD"]
        ISO286["iso286.py (Exact ISO 286-1/2 & TCVN 2244-2245 Solver)"]
        ENGINE["engine.py + p0..p3_solvers.py (28 Deterministic Standards, Design & Mechanism Solvers)"]
        DB["SQLite + JSON Knowledge Base (66 Standards, 86 Clauses, 39 Mechanisms, FTS5 bm25)"]
        CAD["cad/ [optional] (OCP STEP/IGES HLR Projector + TCVN/ISO Layout + DXF/SVG/PDF)"]
    end

    IDE -->|"JSON-RPC over stdio"| MCP
    SKILL -.->|"Enforces tool-first protocol"| IDE
    CLI -->|"Direct Python invocation"| ENGINE
    CLI -.->|"Optional [cad] pipeline"| CAD
    MCP -->|"Tool dispatch"| ENGINE
    MCP -.->|"Optional [cad] tools"| CAD
    CAD --> ENGINE
    ENGINE --> ISO286
    ENGINE --> DB
```

---

## Live Engineering Verification Example (L-Bracket — TCVN / ISO GPS)

The A3 engineering drawing below (`BV-CK-LBR-01`, *Giá đỡ chữ L*, Material: C45 / S45C steel, Scale `1:1`, First-Angle Projection Method E per `TCVN 7582-2:2006`) is verified end-to-end using deterministic `mech-standards` MCP tool calls.

![L-Bracket Engineering Drawing (TCVN / ISO GPS, A3, 1:1)](docs/assets/l-bracket-tcvn-iso.svg)

### Deterministic MCP Verification Summary

| Drawing Feature / Callout | MCP Tool Call | Verified Deterministic Output | Governing Standard |
|---|---|---|---|
| **Precision Bore `Ø20 H7`** | `lookup_tolerance_zone(20, "H7")` | `ES = +21 μm`, `EI = 0 μm`; limits `20.000–20.021 mm` (`IT7 = 21 μm`, step `(18, 30]`) | `TCVN 2245:1999` / `ISO 286-2:2010` |
| **Recommended Pin Fit `Ø20 H7/g6`** | `lookup_fit(20, "H7/g6")` | **Clearance** (*Lắp lỏng*, hole-basis): shaft `g6` = `-7 / -20 μm`; $S _ {\max} = 41\;\mu\text{m}$, $S _ {\min} = 7\;\mu\text{m}$, $T _ f = 34\;\mu\text{m}$ | `TCVN 2244–2245:1999` / `ISO 286-1/2:2010` |
| **General Linear & Fillet Tolerances (`m`)** | `lookup_general_tolerance(D, "m", category)` | `(30, 120]` (`100, 80, 65, 60, 50, 36`): `±0.3 mm`; `(6, 30]` (`12, 11`): `±0.2 mm`; `R8` chamfer/radius `(6, ∞)`: `±1.0 mm` | `TCVN 2263-1:2007` / `ISO 2768-1:1989` |
| **General Geometrical Tolerances (`K`)** | `lookup_general_tolerance(80, "K", category)` | Flatness `(30, 100]`: `0.2 mm`; Perpendicularity `(0, 100]`: `0.4 mm` — **Warning:** `ISO 2768-2:1989` withdrawn at ISO level; use `ISO 22081:2021` for new international GPS drawings | `TCVN 2263-2:2007` / `ISO 22081:2021` |
| **GD&T Frames (3 Verified Callouts)** | `verify_gdt_frame(..., system="ISO")` | `[ ⏥ \| 0.05 ]` (Datum A surface) → `valid: true`; `[ ⊥ \| 0.05 \| A ]` (Datum B surface) → `valid: true`; `[ ⊥ \| Ø0.03 Ⓜ \| B ]` (Bore axis at MMR) → `valid: true` | `TCVN 5906:2007` / `ISO 1101:2017` / `ISO 8015:2011` |
| **MMR Bonus Tolerance (`Ø20.015 mm` actual)** | `calc_bonus_tolerance("hole", 20.0, 20.021, 20.015, 0.03, "M", "ISO")` | `MMS = 20.000 mm`, `Bonus = +0.015 mm`, total allowable perpendicularity `Ø0.045 mm`, **`MMVC = 19.970 mm`** | `ISO 2692:2021` |
| **Surface Texture (`Ra 1.6` & `Ra 6.3`)** | `lookup_surface_texture(ra_um=1.6)` & `(ra_um=6.3)` | `Ra 1.6` (`N7`, $l _ r = 0.8\text{ mm}$, $l _ n = 4.0\text{ mm}$); `Ra 6.3` (`N9`, $l _ r = 2.5\text{ mm}$, $l _ n = 12.5\text{ mm}$) — **Note:** `ISO 21920-1:2021` defaults to **max-rule** (replacing `ISO 1302` 16%-rule) | `TCVN 5707:2007` / `ISO 21920-1/2/3:2021` |

---

## Supported Standards & High-Risk Code Traps

The registry stores **66 verified standards** across Vietnam (VSQI / TCVN), ISO TC 10 / TC 213, ASME Y14, and BSI frameworks, paired with **86 curated bilingual clauses** indexed in SQLite FTS5 and a **39-mechanism catalog** synthesized across all **8/8 mechanical engineering reference sources** (Stages P0–P3 complete).

### Verified Standards Coverage Matrix

| Domain | Primary / Active TCVN | VN Status | ISO Equivalent | Latest ISO / International Edition | Notes |
|---|---|---|---|---|---|
| **Sheet Sizes & Layout** | `TCVN 7285:2003` | `active` | `ISO 5457:1999` | `ISO 5457:2017` | Replaces `TCVN 2:1974` (`TCVN 2-74`) |
| **Title Blocks & Parts Lists** | `TCVN 3821:2008`, `TCVN 3824:2008`, `TCVN 7287:2003` | `active` | `ISO 7200:2004`, `ISO 7573:1983`, `ISO 6433:1981` | `ISO 7200:2004`, `ISO 7573:2008`, `ISO 6433:2012` | Title blocks, BOM tables, item references |
| **Scales & Lettering** | `TCVN 7286:2003`, `TCVN 7284-0/2:2003`, `7284-5:2005` | `active` | `ISO 5455:1979`, `ISO 3098-0/2/5` | `ISO 5455:1979`, `ISO 3098-1:2015` | Type A/B CAD lettering |
| **Lines, Views, Cuts & Sections** | `TCVN 8-1:2015`, `8-20/22/24:2002`, `8-30/34/40/44/50` | `active` | `ISO 128-1/20/22/24/30/34/40/44/50` | `ISO 128-2:2022`, `ISO 128-3:2022` | Consolidated at ISO level |
| **Projection & Dimensioning** | `TCVN 7582-1..4:2006`, `TCVN 7583-1:2006` | `active` | `ISO 5456-1..4:1996`, `ISO 129-1:2004` | `ISO 5456-1..4:1996`, `ISO 129-1:2018` | `TCVN 7583-1:2006` replaces `TCVN 5705:1993` |
| **Machine Elements & Welds** | `TCVN 5907:1995`, `TCVN 13:2008`, `TCVN 14-1/2:2008`, `TCVN 3746:1983`, `TCVN 4367:1986` | `active` / `legacy_active` | `ISO 6410-1`, `ISO 2203`, `ISO 2162-1/2` | `ISO 6410-1:2021`, `ISO 2553:2019`, `ISO 3040:2016` | Threads, gears, springs, welding symbols, cones/tapers |
| **Limits & Fits** | `TCVN 2244:1999`, `TCVN 2245:1999` | `active` | `ISO 286-1:1988`, `ISO 286-2:1988` | `ISO 286-1:2010`, `ISO 286-2:2010` | Exact `IT01–IT18` and `a–zc` / `A–ZC` up to `3150 mm` |
| **General Tolerances** | `TCVN 2263-1:2007`, `TCVN 2263-2:2007` | `active` | `ISO 2768-1:1989`, `ISO 2768-2:1989` | `ISO 2768-1:1989`, **`ISO 22081:2021`** | `ISO 2768-2:1989` withdrawn at ISO level |
| **GD&T (ISO GPS & ASME)** | `TCVN 5906:2007` | `active` | `ISO 1101:2004` | `ISO 1101:2017`, `ISO 5459:2024`, `ISO 8015:2011`, `ISO 2692:2021`, `ASME Y14.5-2018 (R2024)` | Full ISO vs ASME system enforcement; `BS 8888:2025` registered |
| **Surface Texture** | `TCVN 5120:2007`, `TCVN 2511:2007`, `TCVN 5707:2007` | `active` | `ISO 4287:1997`, `ISO 12085:1996`, `ISO 1302:2002` | **`ISO 21920-1/2/3:2021`** | Replaces legacy `TCVN 2511:1995` (14 classes) |

### High-Risk Standard Code Traps Automatically Flagged

| Queried Code | Actual Meaning / Issue | Correct Replacement / Target Standard |
|---|---|---|
| `TCVN 3743:1983` | Industrial artificial lighting (`non_mechanical_trap`) | Welding symbols: `TCVN 3746:1983` / `ISO 2553:2019` |
| `TCVN 7573:2006` | Hot-rolled carbon steel sheet (`ISO 16160:2005`, `non_mechanical_trap`) | Parts list (`ISO 7573`): `TCVN 3824:2008` |
| `TCVN 7582-1..4:2006` | Projection methods (`ISO 5456-1..4`), frequently confused with Parts list | Parts list: `TCVN 3824:2008` |
| `TCVN 7584:2006` | Cylindrical gear modules (`ISO 54:1996`), frequently confused with Cones | Cones & tapers: `ISO 3040:2016` / `TCVN 4367:1986` |
| `TCVN 2244-1` / `TCVN 2244-2` | Non-existent VSQI split designations (`not_adopted`) | `TCVN 2244:1999` (Part 1) and `TCVN 2245:1999` (Part 2) |
| `ISO 2768-2:1989` (`TCVN 2263-2:2007`) | **Withdrawn at ISO level** (active only for legacy VN drawings) | `ISO 22081:2021` (general profile tolerances to datum system) |
| `TCVN 2-74`, `TCVN 2511:1995`, `TCVN 5705:1993` | **Superseded** legacy Vietnamese codes | `TCVN 7285:2003`, `TCVN 2511:2007` (`ISO 21920`), `TCVN 7583-1:2006` |

---

## Installation & Quick Start

Requires Python `>= 3.11` (developed and verified on Python `3.13+`).

### Global CLI & MCP Server Installation (`uv tool`)

Install both `mech-standards` and `mech-standards-mcp` directly onto your `PATH`:

```bash
uv tool install git+https://github.com/Dinameo/mech-standards.git
```

Verify installation:

```bash
mech-standards --version
mech-standards fit 30 H7/g6
```

### Local Development Setup

```bash
git clone https://github.com/Dinameo/mech-standards.git
cd mech-standards
uv venv --python 3.13
uv pip install -e ".[dev]"

# Optional: include the 3D STEP/IGES -> 2D DXF/SVG/PDF CAD pipeline
uv pip install -e ".[dev,cad]"
```

The `[cad]` extra (`cadquery-ocp>=7.8`, `ezdxf>=1.4.0`, `matplotlib>=3.9.0`) is lazily imported — all 28 core & P0/P1/P2/P3 mechanical standards, design, and mechanism tools, CLI commands, and 533 non-CAD tests remain 100% functional without CAD packages installed.

Run tests and linter:

```bash
# Linux / macOS
.venv/bin/pytest -v
.venv/bin/ruff check .

# Windows
.venv\Scripts\pytest -v
.venv\Scripts\ruff check .
```

---

## CLI Usage & Verified Outputs

The `mech-standards` CLI accepts a top-level `--format {json,compact,text}` flag (default: `json`) placed before the subcommand, plus an optional `build-db --rebuild` utility command to manage the cached SQLite FTS5 database.

All outputs below were captured directly from executing `mech-standards --format compact <subcommand>`.

### 1. Standard Code Resolution & Trap Detection (`resolve`)

```bash
mech-standards --format compact resolve "TCVN 3743"
```

```json
{"found":true,"match_type":"alias","query":"TCVN 3743","standard":{"code":"TCVN 3743:1983","year":"1983","title_vi":"Chiếu sáng nhân tạo các nhà công nghiệp và công trình công nghiệp","title_en":"Artificial lighting for industrial buildings and facilities (NON-MECHANICAL TRAP)","domain":"non_mechanical","system":"NON_MECHANICAL","status_vn":"non_mechanical_trap","iso_equivalent":null,"latest_iso":null,"iso_status":"not_applicable","replaces":[],"replaced_by":[],"aliases":["TCVN 3743","TCVN 3743-83"],"warnings":["NON-MECHANICAL TRAP: TCVN 3743:1983 is Industrial Artificial Lighting, NOT welding symbols! For welding symbols use TCVN 3746:1983 (legacy active) or ISO 2553:2019."],"official_urls":[]},"related":[]}
```

### 2. ISO 286 / TCVN 2245 Tolerance Zone Lookup (`zone`)

```bash
mech-standards --format compact zone 25 K7
```

```json
{"nominal_mm":25.0,"zone":"K7","feature_type":"hole","letter":"K","grade":"IT7","it_um":21,"upper_um":6,"lower_um":-15,"upper_mm":0.006,"lower_mm":-0.015,"max_size_mm":25.006,"min_size_mm":24.985,"mean_size_mm":24.9955,"delta_um":8,"main_step_mm":"(18, 30]","sub_step_mm":"(24, 30]","notes":["ISO 286-1 Delta rule applied: ES = -ei(k) + Delta = -2 + 8 = 6 um."],"standards":{"tcvn":["TCVN 2244:1999","TCVN 2245:1999"],"iso":["ISO 286-1:2010","ISO 286-2:2010"]}}
```

### 3. Hole-Shaft Fit Solver (`fit`)

```bash
mech-standards --format compact fit 30 H7/g6
```

```json
{"nominal_mm":30.0,"fit":"H7/g6","fit_type":"clearance","fit_type_vi":"Lắp lỏng","fit_basis":"hole_basis","hole":{"nominal_mm":30.0,"zone":"H7","feature_type":"hole","letter":"H","grade":"IT7","it_um":21,"upper_um":21,"lower_um":0,"upper_mm":0.021,"lower_mm":0.0,"max_size_mm":30.021,"min_size_mm":30.0,"mean_size_mm":30.0105,"delta_um":0,"main_step_mm":"(18, 30]","sub_step_mm":"(24, 30]","notes":[],"standards":{"tcvn":["TCVN 2244:1999","TCVN 2245:1999"],"iso":["ISO 286-1:2010","ISO 286-2:2010"]}},"shaft":{"nominal_mm":30.0,"zone":"g6","feature_type":"shaft","letter":"g","grade":"IT6","it_um":13,"upper_um":-7,"lower_um":-20,"upper_mm":-0.007,"lower_mm":-0.02,"max_size_mm":29.993,"min_size_mm":29.98,"mean_size_mm":29.9865,"delta_um":0,"main_step_mm":"(18, 30]","sub_step_mm":"(24, 30]","notes":[],"standards":{"tcvn":["TCVN 2244:1999","TCVN 2245:1999"],"iso":["ISO 286-1:2010","ISO 286-2:2010"]}},"max_clearance_um":41,"min_clearance_um":7,"max_interference_um":0,"min_interference_um":0,"max_clearance_mm":0.041,"min_clearance_mm":0.007,"max_interference_mm":0.0,"min_interference_mm":0.0,"fit_tolerance_um":34,"standards":{"tcvn":["TCVN 2244:1999","TCVN 2245:1999"],"iso":["ISO 286-1:2010","ISO 286-2:2010"]}}
```

### 4. General Tolerances (`general`)

```bash
mech-standards --format compact general 150 K --category perpendicularity
```

```json
{"nominal_mm":150.0,"category":"perpendicularity","part":2,"tolerance_class":"K","range_mm":"(100.0, 300.0]","unit":"mm","standard_vn":"TCVN 2263-2:2007 (ISO 2768-2:1989)","warnings":["ISO 2768-2:1989 was WITHDRAWN at ISO level and replaced by ISO 22081:2021. TCVN 2263-2:2007 remains active in Vietnam for legacy drawings, but new international ISO GPS drawings must use ISO 22081:2021."],"tolerance_mm":0.6,"tolerance_display":"0.6 mm"}
```

### 5. Cone / Taper Geometry (`taper`)

```bash
mech-standards --format compact taper --D 40 --d 30 --L 100
```

```json
{"large_diameter_mm":40.0,"small_diameter_mm":30.0,"length_mm":100.0,"taper_ratio":0.1,"taper_ratio_1_to_k":"1:10","slope":0.05,"slope_1_to_k":"1:20","included_angle_deg":5.72481,"included_angle_dms":"5° 43' 29.32\"","half_angle_deg":2.862405,"half_angle_dms":"2° 51' 44.66\"","standards":{"iso":["ISO 3040:2016","ISO 1119:2011"],"tcvn_legacy":["TCVN 4367:1986","TCVN 135:1963"]}}
```

### 6. MMR / LMR Bonus Tolerance & Virtual Condition (`bonus`)

```bash
mech-standards --format compact bonus --type hole --min 20.0 --max 20.021 --actual 20.015 --geo 0.03 --modifier M --system ISO
```

```json
{"system":"ISO","feature_type":"hole","modifier":"M","modifier_label":"MMR","min_size_mm":20.0,"max_size_mm":20.021,"mms_mm":20.0,"lms_mm":20.021,"actual_size_mm":20.015,"in_size_spec":true,"stated_geometric_tolerance_mm":0.03,"bonus_tolerance_mm":0.015,"max_possible_bonus_mm":0.021,"total_allowable_geometric_tolerance_mm":0.045,"virtual_condition_mm":19.97,"virtual_condition_label":"MMVC","warnings":[],"standard":"ISO 2692:2021"}
```

### 7. GD&T Feature Control Frame Validation (`gdt`)

```bash
mech-standards --format compact gdt concentricity 0.05 --system ASME --datums A --diameter
```

```json
{"valid":false,"system":"ASME","default_principle":"Rule #1 (Envelope Principle) — perfect form at MMC is required by default for regular Features of Size.","principle_override":"Independency symbol Ⓘ overrides Rule #1.","characteristic":"concentricity","symbol":"◎","name_vi":"Độ đồng tâm / đồng trục","category":"location","tolerance_mm":0.05,"diameter_zone":true,"material_modifiers":[],"extra_modifiers":[],"datums":["A"],"applied_to":"feature_of_size","errors":["REMOVED in ASME Y14.5-2018 (R2024): Concentricity was eliminated in ASME Y14.5-2018. Use Position (⌖), Circular Runout (↗), or Total Runout (⌰) instead."],"warnings":[],"governing_standards":["ASME Y14.5-2018 (R2024)"]}
```

### 8. Surface Texture Lookup (`surface`)

```bash
mech-standards --format compact surface --ra 1.6
```

```json
{"standards_vn":["TCVN 5120:2007 (ISO 4287:1997)","TCVN 2511:2007 (ISO 12085:1996)","TCVN 5707:2007 (ISO 1302:2002)"],"latest_iso":["ISO 21920-1:2021","ISO 21920-2:2021","ISO 21920-3:2021"],"warnings":["ISO 1302:2002, ISO 4287:1997, ISO 4288:1996, and ISO 12085:1996 were withdrawn and replaced by ISO 21920-1/2/3:2021. Note that ISO 21920-1:2021 defaults to max-rule rather than ISO 1302's 16%-rule unless explicitly specified. Legacy TCVN 2511:1995 (14 roughness classes) is SUPERSEDED."],"ra_query_um":1.6,"nearest_preferred_ra_um":1.6,"nearest_n_grade":"N7","cutoff_and_evaluation_mm":{"lr_mm":0.8,"ln_mm":4.0},"capable_processes":["die_casting","drilling","milling","turning","boring","reaming","broaching","grinding"]}
```

### 9. Hybrid FTS5 BM25 Clause Search (`search`)

```bash
mech-standards --format compact search "ISO 2768-2 withdrawal" --system TCVN/ISO --limit 2
```

```json
{"query":"ISO 2768-2 withdrawal","system_filter":"TCVN/ISO","domain_filter":null,"extracted_codes":["ISO 2768-2"],"total_hits":24,"results":[{"clause_id":"TCVN-2263-2-2007-ISO-22081","standard_code":"TCVN 2263-2:2007","iso_code":"ISO 2768-2:1989","clause_ref":"Withdrawal Notice & ISO 22081:2021","system":"TCVN/ISO","domain":"general_tolerances","title":"General geometrical tolerances H/K/L and ISO 2768-2 withdrawal by ISO 22081:2021 (Dung sai chung hình học không ghi dung sai riêng và thay thế ISO 22081)","content":"TCVN 2263-2:2007 (ISO 2768-2:1989) quy định dung sai chung hình học cho các yếu tố không ghi dung sai riêng (không chỉ dẫn dung sai riêng) với các cấp H, K, L for straightness/flatness, perpendicularity, symmetry, and circular run-out (H=0.1, K=0.2, L=0.5 mm, independent of nominal size). CRITICAL: ISO 2768-2:1989 was WITHDRAWN at ISO level and replaced by ISO 22081:2021, which uses general surface profile tolerances relative to an explicit datum system rather than H/K/L tables.","bm25_raw":-8.6704,"code_boost":15.0,"score":23.6704},{"clause_id":"TCVN-2263-1-2007-4","standard_code":"TCVN 2263-1:2007","iso_code":"ISO 2768-1:1989","clause_ref":"Tables 1-3","system":"TCVN/ISO","domain":"general_tolerances","title":"General tolerances for linear and angular dimensions (Dung sai chung không ghi dung sai riêng cho kích thước dài và góc)","content":"TCVN 2263-1:2007 (ISO 2768-1:1989; parallel TCVN 7294-1:2003) quy định dung sai chung cho các kích thước dài và góc không ghi dung sai riêng (không chỉ dẫn dung sai riêng). Defines four tolerance classes: f (fine), m (medium), c (coarse), and v (very coarse) for linear dimensions (0.5 to 4000 mm), external radii and chamfer heights (from 0.5 mm), and angular dimensions (indexed by the length of the shorter side). Linear dimensions below 0.5 mm must be individually toleranced.","bm25_raw":-3.4253,"code_boost":0.0,"score":3.4253}]}
```

### 10. 3D STEP/IGES Feature Inspection (`inspect-step`, optional `[cad]`)

```bash
mech-standards inspect-step part.step --material C45
```

Extracts exact bounding box, volume (`mm³`), surface area (`mm²`), material-based mass (`kg`), internal holes vs external cylinders (distinguished via surface normal direction and merged across split half-cylinders), fillets, tapers/cones (verified via `calc_taper`), and orthogonal primary datum plane candidates (`A`, `B`, `C`).

### 11. 3D STEP/IGES to 2D TCVN/ISO/ASME Drawing Export (`export-drawing`, optional `[cad]`)

```bash
mech-standards export-drawing part.step --out ./drawings \
  --title "GIA DO CHU L" --drawing-no BV-LBR-01 \
  --sheet A3 --scale auto --system ISO \
  --tol-class m --geo-class K --ra 6.3 \
  --feature-tol 20=H7 --formats dxf,svg,pdf
```

Computes exact OpenCASCADE `HLRBRep_Algo` visible/hidden edges + `TCVN 8-24:2002` centerlines for Front, Top, Side (Left for ISO Method E / Right for ASME Method A), and Isometric views; selects a collision-free `TCVN 7286:2003` scale; renders a `TCVN 7285:2003` border & `TCVN 3821:2008` (`185×55 mm`) title block with vector projection symbol; integrates `ISO 286`, `ISO 2768` (`ISO 22081:2021` notice), `verify_gdt_frame`, and `ISO 21920` notes; and exports audited AutoCAD R2010 `.dxf`, standalone vector `.svg`, and physical-size `.pdf`.

### 12. Mechanical Design Solvers & Checklist (`chain`, `thread`, `keyway`, `bearing-fit`, `std-taper`, `material`, `checklist`)

```bash
mech-standards chain --links '[{"name":"A1","nominal_mm":100,"direction":1,"upper_mm":0.05,"lower_mm":-0.05},{"name":"A2","nominal_mm":70,"direction":-1,"upper_mm":0,"lower_mm":-0.06}]' --mode forward
mech-standards thread M12x1.25 --class 6H/6g
mech-standards keyway 30 --fit normal
mech-standards bearing-fit 30 --od 62 --load-type rotating_inner --load-intensity normal --bearing-type ball
mech-standards std-taper ISO40
mech-standards material C45
mech-standards checklist --type manufacturing
```

Provides exact 1D dimension-chain analysis (forward worst-case + RSS, inverse equal-IT & equal-tolerance allocation), ISO metric thread geometry & ISO 965-1 / TCVN 1917 limit tables (tap drill, ISO 273 clearance holes, DIN 912 counterbores), DIN 6885-A / TCVN 2261 parallel key & keyway tables resolved live via `iso286`, ISO 492 rolling bearing shaft/housing fit recommendations, Morse/ISO 7:24/Brown & Sharpe/Metric 1:20 standard tapers, engineering material properties, and a structured 35-rule HCMUTE + TCVN/ISO drawing review checklist.

### 13. Gearbox & Handbook Design Solvers (`joint-fit`, `spline`, `gear-accuracy`, `housing-dims`)

```bash
mech-standards joint-fit gear_to_shaft 40 --load normal
mech-standards spline 36 --series medium --centering minor_d --fit sliding
mech-standards gear-accuracy --spec 8-7-7-C --module 4 --pitch-dia 200 --velocity 8 --type helical
mech-standards housing-dims 200 --stages 2
```

Provides verified gearbox/machine joint fits (`H7/k6`, `H7/m6`, `H7/e8`, `H7/s6`, `Ra`, GD&T controls) from Trịnh Chất Tập 2 Ch. 20, straight-sided splines (`TCVN 2324:1978` / `ISO 14:1982`) across Light/Medium/Heavy series with live ISO 286 limits, cylindrical gear accuracy decoding & tolerance tables (`TCVN 1067:1984` / `ISO 1328-1`: `F_p`, `F_r`, `f_pt`, `f_f`, `F_beta`, `j_nmin`, `±f_a`) from Ninh Đức Tốn, and cast iron gearbox housing sizing (Trịnh Chất Tập 2 Bảng 18-1..18-7).

### 14. Core Mechanical Design & Machine Elements Solvers (`shaft-design`, `bolted-joint`, `bearing-life`, `gear-design`, `vbelt-drive`)

```bash
mech-standards shaft-design --torque 120 --moment 180 --sut 650 --sy 450 --finish machined --sf 2.0
mech-standards bolted-joint M12 --class 8.8 --load 15 --stiffness-c 0.25
mech-standards bearing-life --type ball --fr 5 --rpm 1000 --C 50 --reliability 95
mech-standards gear-design --module 3 --z1 20 --z2 60 --torque1 100 --rpm1 1450
mech-standards vbelt-drive A 125 --ratio 3.0 --rpm1 1450 --power 4.0
```

Provides deterministic Shigley Ch. 6–8, 11, 13, 17 & Trịnh Chất Tập 1 Ch. 2, 4, 6, 10, 11 machine element solvers: rotating shaft preliminary sizing (`d_sb`, `M_td`) & Marin / DE-Goodman / DE-ASME-Elliptic / Langer fatigue sizing, ISO 898-1 bolted tension joint preload/torque/separation analysis, ISO 281 rolling bearing rating life (`L10`, `L10h`, `Lnah`, `a1`) & required dynamic capacity `C_req`, cylindrical spur/helical gear geometry (`ISO 54`, `epsilon_alpha`, `epsilon_beta`) & mesh forces (`Ft`, `Fr`, `Fa`) cross-linked to `TCVN 1067`, and classical V-belt geometry (`ISO 4184`, `Z/O..E`, exact center distance & wrap angle $\alpha_1 \ge 120^\circ$).

### 15. Mechanisms Catalog & Kinematic Solvers (`mechanism`, `four-bar`, `mech-kinematics`)

```bash
mech-standards mechanism --query "cơ cấu Man ngoài" --category intermittent_motion
mech-standards four-bar --ground 100 --input 30 --coupler 80 --output 70 --angle 60 --mode open
mech-standards mech-kinematics geneva_external --n-slots 6 --crank-radius 50 --rpm 120
mech-standards mech-kinematics slider_crank --crank-radius 40 --rod-length 160 --offset 20 --angle 45 --rpm 1000
mech-standards mech-kinematics power_screw --pitch-dia 29.5 --pitch 5 --load 6400 --mu 0.08 --thread-angle 0 --collar-mu 0.08 --collar-dia 40
```

Completes all **8/8 reference sources** (Neil Sclater, *Mechanisms and Mechanical Devices Sourcebook*, 5th Ed.): bilingual EN/VI catalog of **39 mechanisms across 7 families** with strict enum filter validation, planar four-bar Grashof classification & exact open/crossed loop-closure kinematics (`< 1e-9 mm` residual, $\mu \in [40^\circ, 140^\circ]$ check), external Geneva wheel indexing/dwell & exact peak velocity/acceleration, inline & offset slider-crank quick-return & velocity/acceleration kinematics, and trapezoidal/Acme/square power-screw torque, self-locking ($\lambda < \phi'$), and efficiency analysis.

---

## MCP Server Integration (`mech-standards-mcp`)

The stdio MCP server (`src/mech_standards/mcp_server.py`) exposes **30 deterministic tools** (9 core standards + 7 mechanical design P0 solvers + 4 Vietnamese handbook P1 solvers + 5 core machine element P2 solvers + 3 mechanism & kinematic P3 solvers + 2 optional `[cad]` STEP-to-2D tools), **2 JSON resources**, and **1 structured workflow prompt**. Validation errors propagate cleanly as MCP `ToolError` (`is_error: true`) with diagnostic messages.

### Exposed MCP Capabilities

| Type | Name / URI | Parameters / Format | Description |
|---|---|---|---|
| **Tool 1** | `resolve_standard` | `code_or_query: str` | Resolves TCVN / ISO / ASME / BS code, VN status, ISO equivalent, latest ISO edition, replacements, and code traps |
| **Tool 2** | `lookup_tolerance_zone` | `nominal_mm: float`, `zone: str` | Exact ISO 286 / TCVN 2245 hole or shaft limit deviations (`μm` and `mm`), limits of size, and $\Delta$-rule notes |
| **Tool 3** | `lookup_fit` | `nominal_mm: float`, `hole_or_fit: str`, `shaft_zone?: str` | Computes hole-shaft fit limits, max/min clearance or interference, fit class, and fit basis |
| **Tool 4** | `lookup_general_tolerance` | `nominal_mm: float`, `tolerance_class: str`, `category?: str` | Tabulated `TCVN 2263-1/2` (`ISO 2768-1/2`) tolerances with automatic `ISO 22081:2021` Part 2 warning |
| **Tool 5** | `calc_taper` | `large_diameter_mm?`, `small_diameter_mm?`, `length_mm?`, `taper_ratio?`, `included_angle_deg?`, `half_angle_deg?` | Solves cone/taper ratio `1:k`, slope, included angle, and half-angle per `ISO 3040:2016` / `TCVN 4367:1986` |
| **Tool 6** | `calc_bonus_tolerance` | `feature_type`, `min_size_mm`, `max_size_mm`, `actual_size_mm`, `geometric_tolerance_mm`, `modifier?`, `system?` | Computes MMR/LMR (`ISO 2692:2021`) or MMC/LMC (`ASME Y14.5-2018`) bonus tolerance and virtual condition |
| **Tool 7** | `verify_gdt_frame` | `characteristic`, `tolerance_mm`, `system?`, `datums?`, `diameter_zone?`, `material_modifier?`, `applied_to?`, `extra_modifiers?` | Validates GD&T feature control frame legality under ISO GPS vs ASME Y14.5-2018 (datum rules, `Ø` compatibility, modifiers) |
| **Tool 8** | `lookup_surface_texture` | `ra_um?`, `n_grade?`, `legacy_tcvn_class?`, `process?`, `application?` | Returns cut-off/evaluation lengths ($l _ r / l _ n$), `N`-grades, legacy `TCVN 2511:1995` mapping, processes, and `ISO 21920` notices |
| **Tool 9** | `search_standards_clauses` | `query: str`, `system?: str`, `domain?: str`, `limit?: int` | Hybrid SQLite FTS5 BM25 search with exact standard-code boosting and Vietnamese diacritic folding |
| **Tool 10** | `solve_dimension_chain` | `links`, `mode?`, `target_closing_tol_mm?`, `allocation_method?`, `confidence_k?` | 1D dimension chain solver: forward worst-case + probabilistic RSS; inverse equal-IT (with compensating link) or equal-tolerance allocation |
| **Tool 11** | `lookup_metric_thread` | `designation: str`, `tolerance_class?: str` | ISO metric coarse (`M1.6`–`M64`) & fine threads: basic $d _ 2 / d _ 1$, ISO 965-1 / TCVN 1917 nut & bolt limits, tap drill, ISO 273 clearance holes, DIN 912 counterbores |
| **Tool 12** | `lookup_key_keyway` | `shaft_diameter_mm: float`, `fit_type?: str` | DIN 6885-A / TCVN 2261 parallel key `b × h`, depths `t1 / t2`, and live ISO 286 width limits for `free`, `normal`, and `tight` fits |
| **Tool 13** | `lookup_bearing_fit` | `bore_mm`, `outer_diameter_mm?`, `load_type?`, `load_intensity?`, `bearing_type?` | ISO 492 / TCVN 1484 rolling bearing shaft & housing fit selection with live ISO 286 `μm` limits |
| **Tool 14** | `lookup_standard_taper` | `designation: str` | Standard machine tool tapers: Morse (`MT0`–`MT7`), ISO 7:24 (`ISO30`–`ISO50`), Brown & Sharpe (`BS1`–`BS12`), Metric 1:20 (`ME4`–`ME200`) |
| **Tool 15** | `lookup_material` | `query: str` | Mechanical properties (density, $E$, $\nu$, yield, UTS, hardness, applications) for standard steels, stainless, cast irons, aluminum, and copper alloys |
| **Tool 16** | `get_drawing_review_checklist` | `drawing_type?: str` | Structured 42-rule HCMUTE + Trinh Chat T2 + TCVN/ISO drawing audit checklist (`all`, `general`, `manufacturing`, `assembly`, `schematic`) |
| **Tool 17** | `lookup_machine_joint_fit` | `joint_type: str`, `nominal_mm: float`, `load_condition?: str` | Standard machine & gearbox joint fits (`gear_to_shaft`, `coupling_to_shaft`, `bearing_cap_to_housing`, `dowel_pin_to_housing`, `worm_wheel_rim_to_hub`...) with live ISO 286 limits, `Ra`, and GD&T |
| **Tool 18** | `lookup_spline_fit` | `nominal_d_mm: float`, `series?: str`, `centering?: str`, `fit_type?: str` | Straight-sided splines (`TCVN 2324:1978` / `ISO 14:1982`): Light/Medium/Heavy `z × d × D × b` geometry, callout, and live ISO 286 `μm` limits |
| **Tool 19** | `lookup_gear_accuracy` | `accuracy_spec?`, `module_mm?`, `pitch_diameter_mm?`, `peripheral_velocity_ms?`, `gear_type?` | Cylindrical gear accuracy (`TCVN 1067:1984` / `ISO 1328-1`): notation decode (`7-7-7-B`, `8-7-7-C`), velocity-based grade recommendation, `F_p`, `F_r`, `f_pt`, `f_f`, `F_beta`, `j_nmin`, and `±f_a` |
| **Tool 20** | `calc_gearbox_housing_dims` | `center_distance_aw_mm: float`, `stages?: int` | Cast iron gearbox housing sizing (Trinh Chat T2 Table 18-1..18-7): `delta`, `delta1`, ribs `e`, rounded ISO metric bolts `d1..d5` (`M6..M36`), flanges, clearances, inspection cover & drain plug |
| **Tool 21** | `calc_shaft_design` | `torque_nm?`, `power_kw?`, `speed_rpm?`, `bending_moment_nm?`, `sut_mpa?`, `sy_mpa?`, `ma_nm?`, `tm_nm?`, `surface_finish?`, `reliability_pct?`, `kf?`, `kfs?`, `diameter_mm?`, `target_safety_factor?`, `criterion?` | Preliminary shaft sizing (Trinh Chat T1 Ch. 10) & Marin / DE-Goodman / DE-ASME-Elliptic / Langer yield fatigue check & exact `kb(d)`-converged minimum diameter (Shigley Ch. 6–7) |
| **Tool 22** | `calc_bolted_joint` | `thread_size`, `property_class?`, `joint_type?`, `torque_coeff_k?`, `external_load_kn?`, `stiffness_c?`, `kb_kn_mm?`, `km_kn_mm?` | ISO 898-1 / Shigley Ch. 8 metric bolt (`M5`–`M36`, `4.6`–`12.9`) preload `Fi`, torque `T=K*Fi*d`, joint stiffness `C`, bolt/member loads, proof (`np`), overload (`nL`), and separation (`n0`) factors |
| **Tool 23** | `calc_bearing_life` | `bearing_type?`, `radial_load_kn?`, `axial_load_kn?`, `speed_rpm?`, `X?`, `Y?`, `V?`, `kt?`, `kd?`, `reliability_pct?`, `dynamic_rating_c_kn?`, `target_life_hours?` | ISO 281 / Shigley Ch. 11 / Trinh Chat T1 Ch. 11 rolling bearing equivalent dynamic load `Q`, reliability factor `a1`, rating life `L10/L10h/Lna/Lnah`, and inverse required capacity `C_req` |
| **Tool 24** | `calc_gear_geometry_forces` | `module_n_mm`, `z1`, `z2`, `helix_angle_deg?`, `pressure_angle_deg?`, `face_width_mm?`, `torque1_nm?`, `power_kw?`, `speed1_rpm?`, `x1?`, `x2?` | Cylindrical spur/helical gear geometry (`ISO 54` module check, `mt`, `alpha_t`, diameters, `aw`, `epsilon_alpha`, `epsilon_beta`), mesh forces (`Ft`, `Fr`, `Fa`), velocity, and `TCVN 1067` grade recommendation |
| **Tool 25** | `calc_vbelt_drive` | `profile`, `d1_mm`, `ratio?`, `d2_mm?`, `speed1_rpm?`, `power_kw?`, `slip_factor?`, `target_center_distance_mm?` | Classical V-belt geometry (`Z/O..E`, Trinh Chat T1 Ch. 4 / `ISO 4184`): `d1_min` & `v_max` checks, standard `d2` & `L` snapping, exact center distance `a`, wrap angle `alpha1 >= 120 deg`, and `Ft` |
| **Tool 26** | `lookup_mechanism` | `mechanism_id?`, `query?`, `category?`, `input_motion?`, `output_motion?`, `motion_conversion?`, `limit?` | Bilingual EN/VI lookup & strict filter search across 39 curated mechanisms from Neil Sclater's Sourcebook (7 families) |
| **Tool 27** | `calc_four_bar_linkage` | `ground_mm`, `input_link_mm`, `coupler_mm`, `output_link_mm`, `crank_angle_deg?`, `assembly_mode?` | Grashof classification (all 6 regimes), extreme transmission angles (`40°–140°` rule), and exact open/crossed loop-closure kinematics |
| **Tool 28** | `calc_mechanism_kinematics` | `mechanism_type`, `n_slots?`, `crank_radius_mm?`, `crank_rpm?`, `rod_length_mm?`, `crank_angle_deg?`, `offset_mm?`, `pitch_diameter_mm?`, `pitch_mm?`, `axial_load_n?`, `friction_coeff?`, `starts?`, `thread_angle_deg?`, `collar_friction_coeff?`, `collar_diameter_mm?` | Deterministic kinematic & force solvers for external Geneva wheels, inline/offset slider-cranks, and trapezoidal/Acme/square power screws |
| **Tool 29** | `inspect_step_model` | `step_path: str`, `material?: str` | *(Optional `[cad]`)* Reads 3D `.STEP`/`.STP`/`.IGES` B-Rep models to extract bbox, mass, holes, cylinders, fillets, cones/tapers, and datum planes |
| **Tool 30** | `export_step_drawing` | `step_path`, `output_dir`, `title?`, `drawing_no?`, `material?`, `sheet_size?`, `scale?`, `system?`, `general_tol_class?`, `general_geo_class?`, `default_ra_um?`, `feature_tolerances?`, `gdt_callouts?`, `formats?` | *(Optional `[cad]`)* Projects 3D STEP/IGES via OpenCASCADE HLR into TCVN/ISO or ASME A3/A4 `.dxf`, `.svg`, and `.pdf` engineering drawings with deterministic tolerance/GD&T integration |
| **Resource 1** | `mech-standards://registry/summary` | `application/json` | Complete machine-readable summary of all 66 registered standards and statuses |
| **Resource 2** | `mech-standards://gdt/iso-vs-asme` | `application/json` | Structured rule comparison between ISO GPS (`ISO 8015` / `ISO 1101`) and `ASME Y14.5-2018 (R2024)` |
| **Prompt 1** | `review_mechanical_drawing` | `system?: str`, `drawing_context?: str` | Structured neuro-symbolic drawing-review protocol enforcing governing-system confirmation and tool-first verification |

### MCP Client Configuration (Claude Desktop, Cursor, VS Code, Generic Stdio)

When installed globally on `PATH` (via `uv tool install`):

```json
{
  "mcpServers": {
    "mech-standards": {
      "command": "mech-standards-mcp",
      "args": []
    }
  }
}
```

When using a project virtual environment:

```json
{
  "mcpServers": {
    "mech-standards": {
      "command": "<path-to-venv>/mech-standards-mcp",
      "args": []
    }
  }
}
```

Or via Python module execution:

```json
{
  "mcpServers": {
    "mech-standards": {
      "command": "<path-to-venv>/python",
      "args": ["-m", "mech_standards.mcp_server"]
    }
  }
}
```

### Orca CLI Registration

```bash
orca bot tools add mech-standards-mcp --name mech-standards
```

---

## AI Skill Protocol (`skill/mechanical-drawing-standards/`)

The repository bundles a self-contained AI agent skill under [`skill/mechanical-drawing-standards/`](skill/mechanical-drawing-standards/SKILL.md):

- [`SKILL.md`](skill/mechanical-drawing-standards/SKILL.md) — Mandatory four-step neuro-symbolic operating protocol:
  1. Explicitly confirm the governing system (`TCVN/ISO 8015` vs `ASME Y14.5-2018`) before interpreting tolerances.
  2. Prohibit guessing tolerance numbers, fit limits, or standard validity from memory; require calling the corresponding MCP tool or CLI subcommand.
  3. Enforce 5-field citation formatting (TCVN code & year, Vietnam status, ISO equivalent, latest ISO edition, warnings).
  4. Immediately flag high-risk code traps (`TCVN 3743`, `7573`, `7582`, `7584`, `2244-1`, `ISO 2768-2`, `ISO 1302`/`4287`).
- [`references/standards-matrix.md`](skill/mechanical-drawing-standards/references/standards-matrix.md) — Verified TCVN ↔ ISO ↔ ASME reference matrix and trap lookup table.
- [`references/iso-vs-asme-rules.md`](skill/mechanical-drawing-standards/references/iso-vs-asme-rules.md) — Concise ISO GPS vs ASME Y14.5-2018 rule comparison, datum policies, and bonus tolerance formulas.

Copy or symlink `skill/mechanical-drawing-standards/` into your agent's skills directory (for example `.agents/skills/mechanical-drawing-standards/`) alongside the `mech-standards-mcp` server to enforce deterministic standards compliance automatically.

---

## Verification & Golden Benchmark

Every release is verified against a **546-test deterministic benchmark and integration suite** and `ruff` static analysis:

```bash
pytest -v          # 546 passed
ruff check .       # All checks passed!
```

| Verification Suite Category | Test Cases | Coverage Scope |
|---|---|---|
| **ISO 286 / TCVN 2244–2245 Limits & Fits** | 80 | `IT01–IT18` spot checks, 55 tolerance zone benchmarks (boundaries `3..3150 mm`, $\Delta$-rules, `M6 (250, 315]` footnote, `JS/js`, `J/j`, `cd/ef/fg`), 12 fit calculations, 12 invalid/swapped input rejections |
| **General Tolerances (`TCVN 2263-1/2` / `ISO 2768-1/2`)** | 33 | Linear & chamfer/radius (`f, m, c, v`), angular arcminute limits, Part 2 (`H, K, L`) with `ISO 22081:2021` warning, out-of-range validation |
| **Standards Registry & Code-Trap Detection** | 19 | Active, legacy-active, superseded, non-adopted, and non-mechanical trap resolution across TCVN, ISO, ASME, and BS |
| **GD&T Frame Verifier (`ISO GPS` vs `ASME Y14.5-2018`)** | 4 | ASME removal of `concentricity` & `symmetry`, ISO retention, datum policies, `Ø` zone legality, `RPR`, `Ⓔ`/`Ⓘ` overrides, zero-tolerance modifiers |
| **Bonus Tolerance, Taper & Surface Texture** | 3 | `ISO 2692` MMR/LMR & `ASME` MMC/LMC bonus + virtual condition, `ISO 3040` cone solver, `TCVN 5707` / `ISO 21920` cut-off lengths & legacy class mapping |
| **Hybrid FTS5 BM25 Search & QA Regressions** | 7 | Exact-code boost, system filtering, 5-column `bm25()` weighting, Vietnamese `đ/Đ` folding parity, size-independent `ISO 2768-2` circular run-out (`> 0 mm`) |
| **CLI Smoke & Live MCP Stdio Integration** | 3 | Subprocess CLI verification, live JSON-RPC stdio MCP handshake (`30 tools`, `2 resources`, `1 prompt`), informative `ToolError` propagation |
| **3D STEP-to-2D CAD Pipeline (`[cad]`)** | 13 | OpenCASCADE STEP fixtures (L-bracket, 1:10 taper stepped shaft, flanged plate, stepped mounting block, coaxial counterbore), HLR projections, TCVN/ISO & ASME A3/A4 entity-level zero-collision audits (up to 4 stacked GD&T frames), 0-error DXF audit, SVG/PDF verification, invalid GD&T rejection, CLI & live MCP stdio CAD E2E |
| **Stage 1 (P0) Mechanical Design Solvers** | 90 | Dimension chains (forward worst-case + RSS, inverse equal-IT & equal-tolerance), ISO metric coarse & fine threads (`ISO 965-1`, tap drills, `ISO 273`, `DIN 912`), `DIN 6885-A` parallel keys + live `ISO 286`, `ISO 492` bearing fits, standard tapers, materials, HCMUTE checklist, expanded bilingual FTS5 clauses, CLI & live MCP stdio E2E |
| **Stage 2 (P1) Vietnamese Handbook Solvers** | 86 | Gearbox/machine joint fits (`H7/k6`, `H7/m6`, `H7/e8`, `H7/s6` + live `ISO 286`), `TCVN 2324` / `ISO 14` straight-sided splines (Light/Medium/Heavy), `TCVN 1067:1984` / `ISO 1328-1` cylindrical gear accuracy & tolerances (`F_p`, `F_r`, `f_pt`, `f_f`, `F_beta`, `j_nmin`, `±f_a`), Trịnh Chất T2 Table 18-1..18-7 cast housing sizing, 42-rule checklist, 57 bilingual FTS5 clauses, CLI & live MCP stdio E2E |
| **Stage 3 (P2) Core Mechanical Design Solvers** | 112 | Shaft preliminary sizing & Shigley Marin/DE-Goodman/DE-ASME-Elliptic/Langer fatigue (incl. Shigley Ex. 6-3, 6-4, 7-1 & `d=51 mm` `kb` boundary), ISO 898-1 bolted joints (`M5`–`M36`, `4.6`–`12.9`, coarse pitch validation, preload/torque/separation), ISO 281:2007 bearing life & `C_req` (`90–99.95%` Table 1 & Shigley Ex. 11-1), cylindrical gear geometry/forces (`ISO 54`, Shigley Ex. 13-9, shifted helical `beta_w`), classical V-belt drives (`ISO 4184`, `Z/O..E`, pulley clearance guard), 72 bilingual FTS5 clauses, CLI & live MCP stdio E2E |
| **Stage 4 (P3 — Final) Mechanisms & Kinematics** | 96 | Curated Neil Sclater 39-mechanism catalog across 7 families (bilingual EN/VI search & strict enum filter checks), four-bar Grashof classification (all 6 regimes), extreme transmission angles & `< 1e-9 mm` loop-closure residuals, external Geneva wheel exact peak velocity/acceleration verified against 10,000-point sweeps, inline & offset slider-crank verified against central finite differences, power screw torque/self-locking/efficiency (Shigley Ex. 8-1), 86 bilingual FTS5 clauses, CLI & live 30-tool MCP stdio E2E |
| **Total** | **546** | **546/546 Passing · 0 Ruff Issues** |

---

## Project Structure & Official References

```text
mech-standards/
├── docs/
│   └── assets/
│       └── l-bracket-tcvn-iso.svg             # Standalone A3 TCVN / ISO GPS engineering drawing SVG
├── skill/
│   └── mechanical-drawing-standards/
│       ├── SKILL.md                           # Neuro-symbolic agent protocol
│       └── references/
│           ├── standards-matrix.md            # Verified TCVN <-> ISO <-> ASME matrix
│           └── iso-vs-asme-rules.md           # ISO 8015 vs ASME Y14.5-2018 rule sheet
├── src/
│   └── mech_standards/
│       ├── __init__.py                        # Public Python API exports
│       ├── iso286.py                          # Exact ISO 286-1/2 (TCVN 2244-2245) solver
│       ├── db.py                              # Deterministic SQLite builder + Hybrid FTS5 BM25 search
│       ├── engine.py                          # Unified deterministic engine (28 standards, design & mechanism solvers)
│       ├── p0_solvers.py                      # Dimension chain, thread, keyway, bearing, taper, material & checklist solvers
│       ├── p1_solvers.py                      # Machine joint fits, TCVN 2324 splines, TCVN 1067 gears & gearbox housing solvers
│       ├── p2_solvers.py                      # Shaft fatigue, ISO 898-1 bolted joint, ISO 281 bearing life, gear & V-belt solvers
│       ├── p3_solvers.py                      # Mechanism catalog, four-bar Grashof/loop-closure, Geneva, slider-crank & power screw solvers
│       ├── cli.py                             # `mech-standards` CLI entrypoint
│       ├── mcp_server.py                      # `mech-standards-mcp` MCP stdio server (30 tools)
│       ├── cad/                               # Optional [cad] 3D STEP-to-2D drawing pipeline
│       │   ├── __init__.py                    # Lazy dependency guard & public CAD entrypoints
│       │   ├── step_reader.py                 # OpenCASCADE STEP/IGES B-Rep feature extractor
│       │   ├── projector.py                   # HLRBRep_Algo 4-view projector & centerlines
│       │   ├── layout.py                      # TCVN 7285/7286/3821 & ASME sheet layout engine
│       │   └── exporters.py                   # DXF R2010 (ezdxf), standalone SVG, vector PDF
│       └── data/
│           ├── standards_registry.json        # 66 verified TCVN / ISO / ASME / BS standards
│           ├── clauses_corpus.json            # 86 bilingual curated standard & mechanism clauses
│           ├── iso286_tables.json             # ISO 286-1/2 IT grades & fundamental deviation tables
│           ├── iso2768_tables.json            # ISO 2768-1/2 (TCVN 2263-1/2) general tolerance tables
│           ├── gdt_rules.json                 # ISO GPS vs ASME Y14.5-2018 GD&T validation rules
│           ├── surface_texture.json           # TCVN 5707/5120/2511 & ISO 21920 surface texture datasets
│           ├── drawing_review_checklist.json  # 42 HCMUTE + Trinh Chat T2 + TCVN/ISO drawing audit rules
│           ├── threads_and_fasteners.json     # ISO metric threads, ISO 965-1, ISO 273, DIN 912 tables
│           ├── keys_and_bearings.json         # DIN 6885-A parallel keys & ISO 492 bearing fit matrices
│           ├── standard_tapers_and_materials.json # Morse/ISO/B&S/Metric tapers & engineering materials
│           ├── reducer_and_machine_fits.json  # Gearbox joint fits & Table 18-1..18-7 housing datasets
│           ├── splines_and_gears.json         # TCVN 2324 straight splines & TCVN 1067 gear accuracy tables
│           ├── fatigue_and_fasteners.json     # Marin fatigue factors, ISO 898-1 bolts, shaft series & efficiencies
│           ├── bearings_and_belts.json        # ISO 281 bearing factors & ISO 4184 / Trinh Chat V-belt tables
│           ├── gear_modules_and_design.json   # ISO 54 / TCVN 2257 gear modules, basic rack & ratio tables
│           └── mechanisms_catalog.json        # 39 curated bilingual mechanisms across 7 families (Neil Sclater 5th Ed.)
├── tests/
│   ├── test_golden_benchmark.py               # 146 deterministic engineering & QA regression tests
│   ├── test_cli_and_mcp.py                    # 3 CLI smoke & live 30-tool MCP stdio integration tests
│   ├── test_cad_step_pipeline.py              # 13 3D STEP-to-2D CAD pipeline, QA geometric audit & E2E tests
│   ├── test_tkck_p0.py                        # 90 Stage 1 (P0) mechanical design solver, CLI & MCP E2E tests
│   ├── test_tkck_p1.py                        # 86 Stage 2 (P1) handbook solver, checklist, FTS5, CLI & MCP tests
│   ├── test_tkck_p2.py                        # 112 Stage 3 (P2) shaft, bolt, bearing, gear, V-belt, FTS5, CLI & MCP tests
│   └── test_tkck_p3.py                        # 96 Stage 4 (P3) mechanism catalog, four-bar, Geneva, slider-crank, power screw, FTS5, CLI & 30-tool MCP tests
├── pyproject.toml
└── README.md
```

### Authoritative Standards Bodies & Portals

- **Vietnam Standards and Quality Institute (VSQI) Standards Database:** [https://tieuchuan.vsqi.gov.vn/](https://tieuchuan.vsqi.gov.vn/)
- **National Standards Portal of Vietnam (TCVN):** [https://tcvn.gov.vn/](https://tcvn.gov.vn/)
- **ISO/TC 10 — Technical Product Documentation (TPD):** [https://committee.iso.org/home/tc10](https://committee.iso.org/home/tc10)
- **ISO/TC 213 — Dimensional and Geometrical Product Specifications and Verification (GPS):** [https://committee.iso.org/home/tc213](https://committee.iso.org/home/tc213)
- **ASME Y14.5 — Dimensioning and Tolerancing:** [https://www.asme.org/codes-standards/find-codes-standards/y14-5-dimensioning-tolerancing](https://www.asme.org/codes-standards/find-codes-standards/y14-5-dimensioning-tolerancing)
