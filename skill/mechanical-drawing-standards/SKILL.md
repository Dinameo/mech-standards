---
name: mechanical-drawing-standards
description: Deterministic Mechanical Drawing Standards assistant for TCVN, ISO GPS/TPD, and ASME Y14.5-2018. Use whenever answering questions about mechanical engineering drawings, limits and fits (ISO 286 / TCVN 2244-2245), general tolerances (ISO 2768 / TCVN 2263 / ISO 22081), GD&T frames (ISO 1101 / TCVN 5906 / ASME Y14.5), tapers/cones (ISO 3040), MMR/LMR bonus tolerances (ISO 2692), surface texture (TCVN 5707 / ISO 21920), or verifying TCVN/ISO standard codes and validity.
---

# Mechanical Drawing Standards (Neuro-Symbolic Protocol)

## Mandatory Operating Rules

### 1. Confirm Governing Standard System First
Before interpreting any drawing note, tolerance, projection, or GD&T callout, **explicitly confirm or state the governing standard system**:
- **TCVN / ISO GPS** (`TCVN 5906:2007`, `ISO 8015:2011`, `ISO 1101:2017`):
  - Default principle: **Independency Principle** (`ISO 8015:2011`) — linear size tolerance does NOT automatically control form unless `Ⓔ` (Envelope Requirement) is explicitly specified.
  - Default projection: **First-Angle Projection** (Method E, `TCVN 7582-2:2006` / `ISO 5456-2`).
  - **14 geometric characteristics** (retains Concentricity `◎` and Symmetry `⌯`).
- **ASME Y14.5-2018 (R2024)**:
  - Default principle: **Rule #1 (Envelope Principle)** — perfect form at MMC is required by default unless `Ⓘ` (Independency) is explicitly specified.
  - Default projection: **Third-Angle Projection**.
  - **12 geometric characteristics** (**Concentricity and Symmetry were REMOVED in 2018**; use Position, Runout, or Profile instead).

If the user's drawing does not state the governing system, state your assumption explicitly (`TCVN/ISO` for Vietnamese / European drawings; `ASME Y14.5-2018` for US/imperial drawings) and ask to confirm when the difference changes pass/fail interpretation.

### 2. NEVER Guess Numbers or Standard Validity — Always Call Tools
LLMs must **NEVER** recall tolerance table values, fit limits, general tolerances, taper angles, bonus tolerances, or standard code validity from memory.

**ALWAYS** execute the deterministic `mech-standards` MCP tools (or equivalent `mech-standards` CLI commands):

| Task | MCP Tool | CLI Equivalent |
|---|---|---|
| Check standard code, VN status, ISO equivalent, traps | `resolve_standard` | `mech-standards resolve "<code>"` |
| Look up hole/shaft tolerance zone (`H7`, `g6`, `K7`, `M6`...) | `lookup_tolerance_zone` | `mech-standards zone <D_mm> <zone>` |
| Compute hole-shaft fit (`H7/g6`, `H7/p6`, clearances, type) | `lookup_fit` | `mech-standards fit <D_mm> <H/s>` |
| General tolerances (`TCVN 2263-1/2`, `ISO 2768-mK`) | `lookup_general_tolerance` | `mech-standards general <D_mm> <class> --category <cat>` |
| Cone / taper geometry (`ISO 3040`, `TCVN 4367`) | `calc_taper` | `mech-standards taper --D ... --d ... --L ...` |
| MMR/LMR (MMC/LMC) bonus tolerance & Virtual Condition | `calc_bonus_tolerance` | `mech-standards bonus --type ... --min ... --max ... --actual ... --geo ...` |
| Validate a GD&T feature control frame (`ISO` vs `ASME`) | `verify_gdt_frame` | `mech-standards gdt <char> <tol> --system <ISO\|ASME> ...` |
| Surface texture (`Ra`, `N`-grade, `lr/ln`, legacy class) | `lookup_surface_texture` | `mech-standards surface --ra ...` |
| Search & cite verified standard clauses (EN/VI, FTS5) | `search_standards_clauses` | `mech-standards search "<query>" --system <sys>` |
| Solve 1D dimension chain (worst-case, RSS, equal-IT allocation) | `solve_dimension_chain` | `mech-standards chain --links '<json>' --mode <forward\|inverse>` |
| ISO metric threads (`M1.6`–`M64`, fine, ISO 965-1, tap drill, ISO 273, DIN 912) | `lookup_metric_thread` | `mech-standards thread <M10\|M12x1.25> --class 6H/6g` |
| Parallel keys & keyways (`DIN 6885-A` / `TCVN 2261` + live ISO 286) | `lookup_key_keyway` | `mech-standards keyway <d_mm> --fit <free\|normal\|tight>` |
| Rolling bearing shaft & housing fits (`ISO 492` / `TCVN 1484` + ISO 286) | `lookup_bearing_fit` | `mech-standards bearing-fit <d_mm> --od <D_mm> --load-type ...` |
| Standard machine tapers (`MT0`–`MT7`, `ISO30`–`ISO50`, `BS1`–`BS12`, `ME4`–`ME200`) | `lookup_standard_taper` | `mech-standards std-taper <MT2\|ISO40\|BS10\|ME80>` |
| Standard engineering materials (`C45`, `CT3`, `SUS304`, `GX20-40`, `Al6061-T6`...) | `lookup_material` | `mech-standards material "<query>"` |
| Structured HCMUTE + Trinh Chat T2 + TCVN/ISO drawing review checklist | `get_drawing_review_checklist` | `mech-standards checklist --type <all\|general\|manufacturing\|assembly\|schematic>` |
| Standard gearbox & machine joint fits (`H7/k6`, `H7/m6`, `H7/e8`, `H7/s6` + Ra/GD&T) | `lookup_machine_joint_fit` | `mech-standards joint-fit <joint_type> <D_mm> --load <light\|normal\|heavy>` |
| Straight-sided splines (`TCVN 2324` / `ISO 14`: `z×d×D×b` + live ISO 286 limits) | `lookup_spline_fit` | `mech-standards spline <d_mm> --series <light\|medium\|heavy> --centering <minor_d\|major_D\|flank_b> --fit <sliding\|removable\|fixed>` |
| Cylindrical gear accuracy (`TCVN 1067:1984` / `ISO 1328-1`: `7-7-7-B`, `F_p`, `f_pt`, `F_beta`, `j_nmin`) | `lookup_gear_accuracy` | `mech-standards gear-accuracy --spec <7-7-7-B> --module <m> --pitch-dia <d> --velocity <v> --type <spur\|helical>` |
| Cast iron gearbox housing structural sizing (Trinh Chat T2 Table 18-1..18-7) | `calc_gearbox_housing_dims` | `mech-standards housing-dims <aw_mm> --stages <1\|2\|3>` |
| Shaft preliminary sizing & Shigley Marin / DE-Goodman / DE-ASME-Elliptic fatigue | `calc_shaft_design` | `mech-standards shaft-design --torque <T> --sut <Sut> --sy <Sy> ...` |
| ISO 898-1 / Shigley Ch. 8 metric bolted tension joint preload, torque & factors | `calc_bolted_joint` | `mech-standards bolted-joint <M12> --class 8.8 --load <P> --stiffness-c <C>` |
| ISO 281 / Shigley Ch. 11 / Trinh Chat T1 rolling bearing life & required `C` | `calc_bearing_life` | `mech-standards bearing-life --type ball --fr <Fr> --rpm <n> --C <C>` |
| Cylindrical spur/helical gear geometry (`ISO 54`), contact ratios & mesh forces | `calc_gear_geometry_forces` | `mech-standards gear-design --module <mn> --z1 <z1> --z2 <z2> --helix <beta>` |
| Classical V-belt drive geometry (`ISO 4184`, `Z/O..E`), exact center distance & wrap angle | `calc_vbelt_drive` | `mech-standards vbelt-drive <A\|B\|C> <d1_mm> --ratio <u> --rpm1 <n1>` |
| Curated mechanism catalog (Neil Sclater 5th Ed.: 39 mechanisms across 7 families, EN/VI) | `lookup_mechanism` | `mech-standards mechanism --query "<q>" --category <cat> --conversion <tag>` |
| Four-bar linkage Grashof classification, extreme transmission angles & loop-closure kinematics | `calc_four_bar_linkage` | `mech-standards four-bar --ground <L1> --input <L2> --coupler <L3> --output <L4> --angle <deg>` |
| Classic mechanism kinematics & forces (external Geneva wheel, slider-crank, power screw) | `calc_mechanism_kinematics` | `mech-standards mech-kinematics <geneva_external\|slider_crank\|power_screw> ...` |
| Inspect 3D STEP/IGES CAD model features & mass (`[cad]` extra) | `inspect_step_model` | `mech-standards inspect-step <part.step> --material C45` |
| Export 3D STEP/IGES to 2D TCVN/ISO/ASME DXF/SVG/PDF (`[cad]` extra) | `export_step_drawing` | `mech-standards export-drawing <part.step> --out <dir> --sheet A3 --system ISO` |

### 3. Mandatory Citation & Warning Format
Whenever citing a Vietnamese or international standard, ALWAYS report all 5 fields from `resolve_standard`:
1. **Exact TCVN code & year** (e.g., `TCVN 2263-2:2007`)
2. **Vietnam validity status** (`active`, `legacy_active`, `superseded`, `not_adopted`, or `non_mechanical_trap`)
3. **ISO equivalent** (e.g., `ISO 2768-2:1989`)
4. **Latest ISO update / status** (e.g., `ISO 22081:2021` — ISO 2768-2 withdrawn)
5. **Any code-trap or replacement warnings** returned by the tool.

### 4. High-Risk Code Traps to Flag Immediately
Always run `resolve_standard` when encountering these frequently confused codes:
- `TCVN 3743:1983` = Industrial lighting (**NOT** welding — welding is `TCVN 3746:1983` / `ISO 2553:2019`).
- `TCVN 7573:2006` = Hot-rolled carbon steel sheet (`ISO 16160:2005`, **NOT** Parts list `ISO 7573` which is `TCVN 3824:2008`).
- `TCVN 7582-1..4:2006` = Projection methods (`ISO 5456-1..4`, **NOT** Parts list).
- `TCVN 7584:2006` = Cylindrical gear modules (`ISO 54:1996`, **NOT** Cones `ISO 3040:2016`).
- `TCVN 2244-1` / `TCVN 2244-2` = **Non-existent VSQI split codes** (use `TCVN 2244:1999` + `TCVN 2245:1999`).
- `TCVN 2-74` (`TCVN 2:1974`), `TCVN 3821:1983`, `TCVN 5705:1993`, `TCVN 2511:1995` = **Superseded** legacy codes.
- `ISO 2768-2:1989` (`TCVN 2263-2:2007`) = **Withdrawn at ISO level**, replaced by `ISO 22081:2021`.
- `ISO 1302:2002` / `ISO 4287:1997` (`TCVN 5707:2007` / `TCVN 5120:2007`) = **Withdrawn at ISO level**, replaced by `ISO 21920-1/2/3:2021` (note: ISO 21920-1 switches default from 16%-rule to max-rule).

## References
- [references/standards-matrix.md](references/standards-matrix.md) — Verified TCVN ↔ ISO ↔ Latest ISO matrix and trap table.
- [references/iso-vs-asme-rules.md](references/iso-vs-asme-rules.md) — Detailed ISO GPS vs ASME Y14.5-2018 comparison.
