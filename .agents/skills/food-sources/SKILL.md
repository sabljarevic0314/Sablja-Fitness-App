---
name: food-sources
description: >-
  Use this skill whenever adding, editing, debugging, or checking licensing for food-composition databases,
  parsers in calorie_app/sources/, seed/foods_seed.db generation, or custom food imports in Sablja Fitness.
---

# Sablja Fitness — Food Databases & Commercial Licensing

## Ground Rules
1. **Official sources only** in `calorie_app/sources/`: government or university food-composition tables. No crowdsourced DBs (Open Food Facts, MyFitnessPal, Nutritionix). Every food row stores `source` + `source_code` and displays attribution in UI (`sources.SOURCES`).
2. **Commercial-use license mandatory** (app is distributed with donations and through stores): only CC0, OGL, Etalab, CC BY 4.0, or explicit commercial-permitted tables may be registered.
   - FAO/INFOODS tables (`SMILING`, `Bangladesh INFS`, `WAFCT`) are non-commercial and were removed; `sources.purge_removed_sources()` purges them from old installs on startup while preserving historical log snapshots.
3. **Seed bundling (`seed/foods_seed.db`):**
   - Built via `.venv\Scripts\python tools/build_seed.py` from `data/raw/<key>/` (raw files are never redistributed).
   - Must be built with `PRAGMA journal_mode=DELETE` (never WAL — `C:\Program Files` installs cannot create `-shm` files).
   - Read via `sources._SeedCopy` (temp copy) on first run (`load_seed`) and incremental `sync_seed()` on updates; startup housekeeping may only toast on error, never crash.
4. **Plausibility & energy rules (`sources.write()`):**
   - Upserts on `(source, source_code)` so food IDs (favorites, recipes, logs) survive re-imports.
   - Clamps tiny negative carbs-by-difference (`-2..0 g`) to `0`.
   - Drops rows failing `plausible()`: kcal `0–950`, macros `<= 112 g` (CoFID sugar reaches 105 g monosaccharide eq.).
   - Never derive kcal from incomplete macros: keep rows missing energy only if protein, carbs, AND fat were all analysed (`4/4/9`); otherwise skip.
   - Carbs basis: USDA/CNF/MEXT = total by difference (incl. fibre); Ciqual/CoFID/Fineli = available carbs.

## Registered Databases (`calorie_app/sources/`)

| Key | `foods.source` Label (NEVER rename) | Rows | Parser / Format Notes |
|---|---|---:|---|
| `usda_sr` | `USDA SR Legacy` | 7,793 | Seeded on first run |
| `usda_foundation` | `USDA Foundation` | 378 | Use 2026-04-30 release (2026-10-29 lacked `food.csv`) |
| `usda_fndds` | `USDA FNDDS` | 5,431 | Mixed dishes; legacy nutrient numbers (`208`, `203`, ...) |
| `cnf` | `Canadian Nutrient File` | 5,690 | `cp1252` CSVs; portions = factor x 100 g; `canada.ca` can reset connections (`download()` retries 3x) |
| `ciqual` | `Ciqual (France)` | 3,403 | English `.xlsx` (Zenodo); decimal commas, `< 0,2`, `traces` |
| `cofid` | `CoFID (UK)` | 2,854 | `.xlsx` sheets `1.3 Proximates` + `1.4 Inorganics`; `N` = n/a, `Tr` = 0 |
| `fineli` | `Fineli (Finland)` | — | CC BY 4.0, manual zip download (Cloudflare blocks scripts): `.venv\Scripts\python -m calorie_app.sources fineli path\to\basic_package_2.zip`; `;` CSV, kJ, decimal commas |
| `mext` | `MEXT (Japan)` | 2,538 | 2023 JP `.xlsx` values + 2015 EN names by food number (416 keep JP names) |
| `taiwan` | `Taiwan FDA` | 2,213 | OGD Licence v1.0; long-format CSV in zip; `English (中文)` |
| `bls` | `BLS (Germany)` | 7,140 | CC BY 4.0; BLS 4.0 zip -> `.xlsx`, cols `CODE Name [unit/100g]` |
| `swiss` | `Swiss FCDB (Switzerland)` | 1,216 | Commercial allowed w/ attribution; `.xlsx` sheet `Generic Foods` (skip branded), header row 3, `n.d.` |
| `norway` | `Matvaretabellen (Norway)` | 2,118 | CC BY 4.0; EN JSON (`foods.json` + `food-groups.json`) |
| `frida` | `Frida (Denmark)` | 1,381 | CC BY 4.0; figshare `.xlsx` `Data_Table` + `Food` |
| `sweden` | `Livsmedelsverket (Sweden)` | ~2,600 | CC BY 4.0; `tools/fetch_sweden.py` -> `data/raw/sweden/livsmedel_en.json` (seed only) |
| `ausnut` | `AUSNUT 2023 (Australia)` | 3,741 | FSANZ CC BY 4.0; 3 `.xlsx` files (profiles in kJ, details, measures) |

## Already Researched — Do Not Re-Investigate
- **Rejected (license blocks commercial use):** NEVO NL, Australia AFCD (CC BY-SA viral), BEDCA ES, TBCA BR (paid), FAO/INFOODS.
- **Rejected (unofficial/print-only):** India IFCT 2017 (PDF only; GitHub CSV is unofficial), China (print-only; OCR copies unofficial — Taiwan FDA covers Chinese dishes), Kenya 2018 / Malawi 2019 (PDF only).
- **Blocked on bulk access:** Singapore SG FoodID (license OK, no bulk file), Korea RDA/MFDS (`data.go.kr` 15137343 requires login / Korean-only names; `koreanfood.rda.go.kr` TLS mismatch — never bypass TLS).

## Commands
```powershell
.venv\Scripts\python -m calorie_app.sources          # list status
.venv\Scripts\python -m calorie_app.sources <key>    # download + import one source
.venv\Scripts\python tools/build_seed.py             # rebuild seed/foods_seed.db
SABLJA_NO_AUTO_DOWNLOAD=1 .venv\Scripts\python main.py
```
