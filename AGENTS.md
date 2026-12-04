# Sablja Fitness App — Agent Instructions

## Token, Output & Git Rules
- **Replies:** after code work, 1–3 lines (changed files, test status, bug/blocker); no tool narration or diffs. Questions get a direct, complete answer.
- **Flag bugs explicitly** (data integrity, licensing, packaging, UI threading).
- **Read narrowly:** this file's map usually names the file—grep the symbol, read ±60 lines. Never read whole: `calorie_app/lifting.py` (105 KB), `tools/blender/exercises3d.py` (84 KB), `calorie_app/db.py` (44 KB). Never open `docs/exercise_prompts.md`, `data/`, `seed/`, `assets/`, `build/`, `dist/`. `README.md` is for end users; skip it unless editing it.
- **Quiet commands:** cap output (`| Select-Object -Last 20`; build logs go to a file, read only the tail). Don't re-read a file just edited. No subagents unless asked.
- **Verify:** after code edits run the tests once. **Never** run `flet build`, `ISCC`, `build_seed.py` or Blender renders unless the user asks.
- **Git:** Commit with the configured git author; never change it. Ask before committing or releasing. Update this file/skills when invariants change; log milestones in `CHANGELOG.md`.

## Stack & Dev Commands
Python 3.14 + **Flet 1.1.2** (Flutter) + SQLite; Windows desktop + Android. Repo: `sabljarevic0314/Sablja-Fitness-App` (public, free / donation-supported via Ko-fi).
```powershell
.venv\Scripts\python main.py                        # dev app (delete build/windows if a stale exe hijacks the client)
.venv\Scripts\python -m pytest -q --tb=short tests   # includes headless narrow/wide/Android UI builds
```
Dev env vars (`$env:NAME="..."`): `SABLJA_DATA_DIR`, `SABLJA_NO_AUTO_DOWNLOAD=1`, `SABLJA_START_VIEW=Fitness:weights:bench_press`.

## File Map
- `main.py` -> `calorie_app/ui/app.py` (Shell: window modes, `NavigationRail` wide >=1000px / `NavigationBar` narrow, setup wizard, seeding)
- `mobile_main.py` -> `calorie_app/mobile/` (`app.py` `PhoneShell` reuses `Shell`; `views.py` phone Foods/Settings) — Android entry point
- `calorie_app/config.py` — `IS_ANDROID`, paths (`SABLJA_DATA_DIR` / `%LOCALAPPDATA%\Sablja Fitness App` / Android app storage), `APP_VERSION`, meals, `REPO_URL`, `GITHUB_API`, `DONATE_LINKS` (Ko-fi)
- `calorie_app/db.py` — Schema + `PRAGMA user_version` migrations + queries
- `calorie_app/nutrition.py` — Mifflin-St Jeor BMR/TDEE, `adaptive_tdee`, `classify_day` (diverging), `day_score` (0–100: kcal 70 + water 20 + weigh-in 10), EMA weight trend (`alpha=0.1`)
- `calorie_app/sources/` & `food_import.py` & `data_io.py` — Official food DBs, CSV/XLSX/JSON column-mapping importer, backup/restore/reset
- `calorie_app/exercise.py` & `lifting.py` — 100 cardio METs (Keytel HR option, `lifting_session_estimate`) + 100 lifting exercises, 12 programs x 3 levels (`DayPlan`/`Slot`)
- `calorie_app/figure_png.py`, `figure.py`, `body.py`, `bodymap.py` — 3D PNG -> 2D PNG -> procedural figure; recoloured muscle chart
- `calorie_app/reminders.py`, `photos.py`, `units.py`, `insights.py`, `updates.py` — Windows toasts (`Sablja.SabljaFitnessApp`), EXIF-stripped journal photos, metric storage w/ imperial UI, rule-based insights, updater
- `calorie_app/ui/` — `common.py` (`AppContext`, `night_theme`, `DAY_COLORS`), `onboarding.py`, `profile_form.py`, `today.py`, `add_food.py`, `custom_foods.py`, `fitness.py`, `cardio.py`, `lifting.py`, `sets.py` (rest timer, auto-progression, Epley e1RM), `calendar_view.py`, `journal.py`, `insights.py`, `foods.py`, `import_dialog.py`, `goals.py`, `settings.py`
- `installer/` — `setup.iss` (Inno), `build_msix.py` (Microsoft Store); `PRIVACY.md` — store privacy policy

## Non-Negotiable Domain & UI Invariants
- **Food provenance:** Only official commercial-safe DBs (`calorie_app/sources/`), user recipes, `Label (user-entered)` ("My own food": name + kcal required, rest optional), quick-add kcal (`food_id NULL`), or `My import: <name>`. Log rows **snapshot** kcal/macros at log time.
- **Meal keys (never rename):** `breakfast, snack1, lunch, snack2, dinner`.
- **Targets & Calendar:** `ctx.current_targets()` snapshots today into `daily_targets` (floor 1500 m / 1200 f unless manual override; rate ±1 kg/wk). Calendar colors: green ±10%, amber +10–20%, red >+20%, light blue -10–30%, dark blue + warning <-30%; Today = outline only. `db.exercise_credit()` adds net `(MET-1)*kg*h` only for rows with `in_budget=1`.
- **Themes:** Light (teal) + Night (`#101010` bg, `#1B1B1B` cards, `#EDEDED` text, `#FF8A1F` orange accent). Always use `ON_ACCENT` (never raw `WHITE`) on `ACCENT` (`ft.Colors.PRIMARY`), and keep exercise/bodymap art on white cards (`PAPER_TEXT`) in both themes.

## Android (same codebase)
- Goal is a compact **phone-first redesign**, not the Windows UI ported; desktop views reused in `mobile/` are interim.
- Branch on `config.IS_ANDROID` (read through the module so tests can patch it). No window controls, reminders or updater there.
- Top-level controls go through `add_screen()` (SafeArea). Open links with `ctx.open_url()`, never `webbrowser`.
- Saving files needs `save_file(src_bytes=...)` (see `FoodsView._export`); pickers can't filter by `.db`/`.tsv`.
- User data is private app storage: uninstalling (or changing the signing key) erases it.

## Flet 1.1.2 Gotchas
- `ft.run(main)`; dialogs via `page.show_dialog()` / `page.pop_dialog()` (`SnackBar` is a dialog); `FilePicker` in `page.services` (`await fp.pick_files()`).
- `Dropdown` uses `on_select` + `ft.DropdownOption(key, text)`. Pass image **bytes** to `ft.Image(src=...)`.
- **Layout:** Never put `expand=True` inside `Row(wrap=True)` (grey error box). Use `ResponsiveRow` + `col={...}` instead of `max_width` inside an expanded `Row`.
- **Async:** Pass `async def` directly (`on_click=self._fn`) or `lambda e: page.run_task(self._fn, arg)`—never `lambda e: self._fn(arg)` (unawaited coroutine silently no-ops). Background threads must schedule UI updates thread-safely.

## On-Demand Task Guides (Read ONLY When Needed)
- Food DBs, parsers, seed DB & commercial licenses -> `.agents/skills/food-sources/SKILL.md`
- 3D Blender exercises, 2D poses & visual contact-sheet verification -> `.agents/skills/blender-exercises/SKILL.md`
- Building `flet build` (Windows, Android APK) / Inno Setup / MSIX / itch.io / Winget releases -> `.agents/skills/release/SKILL.md`
- Version history & roadmap -> `CHANGELOG.md`
