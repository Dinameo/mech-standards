# ISO GPS (TCVN / ISO) vs ASME Y14.5-2018 (R2024) Rules

> Always validate feature control frames deterministically with `verify_gdt_frame(...)` and bonus calculations with `calc_bonus_tolerance(...)`.

## Core Comparison

| Aspect | TCVN / ISO GPS (`TCVN 5906:2007` / `ISO 1101:2017` / `ISO 8015:2011`) | ASME Y14.5-2018 (R2024) |
|---|---|---|
| **Default Size–Form Principle** | **Independency Principle** (`ISO 8015:2011`) — size and form are independent | **Rule #1 (Envelope Principle)** — perfect form at MMC is required by default |
| **Override Symbol** | `Ⓔ` (Envelope Requirement, `ISO 14405-1`) | `Ⓘ` (Independency, `ASME Y14.5-2018`) |
| **Number of GD&T Characteristics** | **14** | **12** |
| **Concentricity (`◎`) & Symmetry (`⌯`)** | **Valid** (location tolerances requiring datums) | **REMOVED in 2018** — use Position (`⌖`), Runout (`↗`/`⌰`), or Profile (`⌓`) |
| **Material Condition Modifiers** | `Ⓜ` (MMR), `Ⓛ` (LMR), `Ⓡ` (RPR — Reciprocity, must pair with `Ⓜ` or `Ⓛ`) per `ISO 2692:2021` | `Ⓜ` (MMC), `Ⓛ` (LMC) — no `Ⓡ` Reciprocity modifier |
| **Default Projection** | First-Angle Projection (Method E, `TCVN 7582-2:2006`) | Third-Angle Projection (`ASME Y14.3`) |
| **Welding Reference Line** | `ISO 2553:2019` System A (dual reference line: solid + dashed) | `AWS A2.4` / `ISO 2553` System B (single reference line) |
| **General Geometrical Tolerances** | `ISO 22081:2021` (replaces withdrawn `ISO 2768-2:1989`; VN legacy `TCVN 2263-2:2007`) | General profile note (e.g., `⌓ 0.5 A B C` all over) |
| **Surface Texture Default Limit Rule** | `TCVN 5707:2007` (`ISO 1302`): 16%-rule; `ISO 21920-1:2021`: **max-rule** | `ASME B46.1` / `ASME Y14.36` |

## Datum Reference Rules (Both Systems)
- **Form** (`straightness`, `flatness`, `circularity`, `cylindricity`): **Datums FORBIDDEN**.
- **Orientation** (`perpendicularity`, `angularity`, `parallelism`): **At least 1 datum REQUIRED**.
- **Location** (`position`, plus ISO `concentricity`, `symmetry`): **At least 1 datum REQUIRED** (single-segment FCF).
- **Runout** (`circular_runout`, `total_runout`): **At least 1 datum REQUIRED**.
- **Profile** (`profile_of_a_line`, `profile_of_a_surface`): **Datums OPTIONAL** (without datums = form only; with datums = form + orientation + location).

## Bonus Tolerance & Virtual Condition Formulas
- **Internal Feature (Hole / Slot)**:
  - `MMS = D_min`, `LMS = D_max`
  - At `Ⓜ` (MMR/MMC): `Bonus = D_actual - D_min`, `MMVC = D_min - t_geo`
  - At `Ⓛ` (LMR/LMC): `Bonus = D_max - D_actual`, `LMVC = D_max + t_geo`
- **External Feature (Shaft / Pin / Tab)**:
  - `MMS = D_max`, `LMS = D_min`
  - At `Ⓜ` (MMR/MMC): `Bonus = D_max - D_actual`, `MMVC = D_max + t_geo`
  - At `Ⓛ` (LMR/LMC): `Bonus = D_actual - D_min`, `LMVC = D_min - t_geo`
- **Total Allowable Geometric Tolerance**: `t_total = t_geo + Bonus` (only valid when `D_min <= D_actual <= D_max`).
