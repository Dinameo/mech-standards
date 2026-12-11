# Verified TCVN ↔ ISO ↔ ASME Mechanical Drawing Standards Matrix

> Always confirm exact status programmatically with `resolve_standard(code)`.

## 1. Drawing Layout, Projections, Lines, Views & Machine Elements

| Domain | Active / Primary TCVN | Status VN | ISO Equivalent | Latest ISO | Replaces / Notes |
|---|---|---|---|---|---|
| Sheet sizes & layout | `TCVN 7285:2003` | `active` | `ISO 5457:1999` | `ISO 5457:2017` | Replaces `TCVN 2:1974` (`TCVN 2-74`) |
| Title block fields | `TCVN 3821:2008` | `active` | `ISO 7200:2004` | `ISO 7200:2004` | Replaces `TCVN 3821:1983` (`3821-83`) |
| Parts list (BOM) | `TCVN 3824:2008` | `active` | `ISO 7573:1983` | `ISO 7573:2008` | Replaces `TCVN 3824:1983`. **NOT** `TCVN 7573` or `TCVN 7582` |
| Item references | `TCVN 7287:2003` | `active` | `ISO 6433:1981` | `ISO 6433:2012` | Balloons / leader item numbers |
| Scales | `TCVN 7286:2003` | `active` | `ISO 5455:1979` | `ISO 5455:1979` | Replaces `TCVN 3-74` |
| Lettering (incl. CAD) | `TCVN 7284-0/2:2003`, `7284-5:2005` | `active` | `ISO 3098-0/2/5` | `ISO 3098-1:2015` | Type A/B lettering |
| Projection methods | `TCVN 7582-1..4:2006` | `active` | `ISO 5456-1..4:1996` | `ISO 5456-1..4:1996` | **TRAP**: Projection methods, NOT Parts list |
| Lines & leaders | `TCVN 8-1:2015`, `8-20/22/24:2002` | `active` | `ISO 128-1/20/22/24` | `ISO 128-2:2022` | Consolidated at ISO level into `ISO 128-2:2022` |
| Views, cuts, sections | `TCVN 8-30/40/44:2003`, `8-34:2002`, `8-50:2005` | `active` | `ISO 128-30/34/40/44/50` | `ISO 128-3:2022` | Consolidated at ISO level into `ISO 128-3:2022` |
| Screw threads | `TCVN 5907:1995` | `active` | `ISO 6410-1:1993` | `ISO 6410-1:2021` | Replaces `TCVN 204-66`, `TCVN 12-85` |
| Gears (drawing) | `TCVN 13:2008` | `active` | `ISO 2203:1973` | `ISO 2203:1973` | Replaces `TCVN 13:1978` |
| Gear modules | `TCVN 7584:2006` | `active` | `ISO 54:1996` | `ISO 54:1996` | Replaces `TCVN 2257:1977`. **TRAP**: NOT Cones (`ISO 3040`) |
| Springs | `TCVN 14-1/2:2008` | `active` | `ISO 2162-1/2:1993` | `ISO 2162-1/2:1993` | Simplified & helical compression springs |
| Welding symbols | `TCVN 3746:1983` | `legacy_active` | — | `ISO 2553:2019` | **TRAP**: `TCVN 3743:1983` is industrial lighting |
| Weld joints / defects | `TCVN 1691:1975`, `TCVN 6115-1:2015` | `legacy_active` / `active` | `ISO 6520-1:2007` | `ISO 6520-1:2007` | Manual arc joints & fusion imperfections |
| Dimensioning | `TCVN 7583-1:2006`, `TCVN 5706:1993` | `active` / `legacy_active` | `ISO 129-1:2004`, `ISO 406:1987` | `ISO 129-1:2018` | `TCVN 7583-1:2006` replaces `TCVN 5705:1993` |
| Cones & tapers | `TCVN 4367:1986`, `TCVN 135:1963` | `legacy_active` | — | `ISO 3040:2016` | `ISO 3040:2016` not yet adopted as TCVN |

## 2. Limits, Fits, General Tolerances, GD&T & Surface Texture

| Domain | Active / Primary TCVN | Status VN | ISO Equivalent | Latest ISO | Critical Notes |
|---|---|---|---|---|---|
| Limits & fits (basis) | `TCVN 2244:1999` | `active` | `ISO 286-1:1988` | `ISO 286-1:2010` | **TRAP**: `TCVN 2244-1` / `2244-2` do NOT exist |
| Limits & fits (tables) | `TCVN 2245:1999` | `active` | `ISO 286-2:1988` | `ISO 286-2:2010` | Exact tables up to 3150 mm |
| GPS size operators | — (`not_adopted`) | `not_adopted` | `ISO 14405-1/2/3` | `ISO 14405-1:2016` | Default two-point size `(LP)`, envelope `Ⓔ` |
| General tol. linear/angle | `TCVN 2263-1:2007` (`TCVN 7294-1:2003`) | `active` | `ISO 2768-1:1989` | `ISO 2768-1:1989` | Classes `f, m, c, v` |
| General tol. geometrical | `TCVN 2263-2:2007` | `active` | `ISO 2768-2:1989` | **`ISO 22081:2021`** | **ISO 2768-2 WITHDRAWN** at ISO level |
| GD&T tolerances | `TCVN 5906:2007` | `active` | `ISO 1101:2004` | `ISO 1101:2017` | Replaces `TCVN 5906:1995`, `384:1993`, `2510:1978` |
| Datums / Independency / MMR | — (`not_adopted`) | `not_adopted` | `ISO 5459`, `8015`, `2692` | `ISO 5459:2024`, `8015:2011`, `2692:2021` | Core ISO GPS foundation |
| Surface texture | `TCVN 5120:2007`, `2511:2007`, `5707:2007` | `active` | `ISO 4287`, `12085`, `1302` | **`ISO 21920-1/2/3:2021`** | Replaces legacy `TCVN 2511:1995` (14 classes) |
| US / UK frameworks | `ASME Y14.5-2018 (R2024)`, `BS 8888:2025` | `not_adopted` | — / ISO GPS | — | Separate ASME system vs UK ISO GPS wrapper |

## 3. Known Code Traps

| Queried Code | Actual Meaning | Correct Mechanical Drawing Standard |
|---|---|---|
| `TCVN 3743:1983` | Industrial artificial lighting (`non_mechanical_trap`) | Welding symbols: `TCVN 3746:1983` / `ISO 2553:2019` |
| `TCVN 7573:2006` | Hot-rolled carbon steel sheet (`ISO 16160:2005`) | Parts list (`ISO 7573`): `TCVN 3824:2008` |
| `TCVN 7582-1..4:2006` | Projection methods (`ISO 5456-1..4`) | Parts list: `TCVN 3824:2008` |
| `TCVN 7584:2006` | Cylindrical gear modules (`ISO 54:1996`) | Cones & tapers: `ISO 3040:2016` / `TCVN 4367:1986` |
| `TCVN 2244-1` / `2244-2` | Non-existent VSQI split codes | `TCVN 2244:1999` (Part 1) & `TCVN 2245:1999` (Part 2) |
