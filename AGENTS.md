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
Dev env vars (`$env:NAME="..."`): `SABLJA_DATA_DIR`, `SABLJA_NO_AUTO_DOWNLOAD=1`, `SABLJA_START_VIEW=Lifting:bench_press` (a tab name, or `Settings`).

## File Map
- `main.py` -> `calorie_app/ui/app.py` (start-up: seeding, setup wizard, reminder loop, updates) -> `calorie_app/desktop/shell.py` (Windows 2.0 window, see below)
- `mobile_main.py` -> `calorie_app/mobile/` — Android phone app (see Android below)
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

## Windows 2.0 = the phone screens in a PC window
- `desktop/shell.py` `DesktopShell` is `ctx.phone` for the `mobile/` screens: side rail (5 tabs) at >=1000 px, phone layout (bottom bar) below (Mini mode). `push()` opens in a 460 px right panel (section stays visible, live-refreshed); `push_page()` (desktop views: Goals, Foods, Journal, Insights, settings) takes the whole window. Esc pops. `desktop/more.py`: More + window mode, always-on-top, PC settings page (reminders/autostart, updates, report).
- Wide sections: `kit.screen(..., side=[...])` names body items shown in a second column (`Frame.wide`/`Frame.flex`, set by the shell); the phone ignores `side`. `kit.MOUSE` (set by the shell): sideways rows get a scrollbar or wrap, "Tap" reads "Click" (`kit.pc_words`). Every `mobile/` change must keep the phone identical with `MOUSE=False`.
- Preview: `.claude/launch.json` "desktop-preview" (`tools\desktop_preview.py`, port 8557, 1320×860 and 460 wide). Old desktop tab views (`ui/today.py`, `ui/fitness.py`, `ui/calendar_view.py` ...) are no longer reachable from the window.

## Android (separate screens, shared logic)
- Phone app = `mobile_main.py` -> `calorie_app/mobile/` (5 tabs: Today, Lifting, Cardio, Progress, More; other pages pushed as `ft.View`s, phone back pops them). **Never edit `calorie_app/ui/` for phone needs** — subclass or wrap instead (`mobile/views.py`).
- Phone-first design: compact `mobile/kit.py` building blocks (type scale 20/16/15/13/11, 44 px touch targets, chips scroll and never wrap), step-by-step logging, main action at the bottom. Mockup: claude.ai artifact "Sablja Fitness phone redesign mockup". Phone-native: Today (+ meal page), Log food/activity, Lifting, Cardio, exercise sets, program, library, Progress (+ day summary), More. Open work: `docs/phone_qa_checklist.md`. Journal, Goals, Foods & data, Insights and setup still reuse desktop views via `mobile/views.py` (interim).
- Phone reminders use the `reminders` table via `mobile/notify.py` (`flet-notifications`, listed under `tool.flet.android.dependencies`, version must match `flet`; lazy import only). Own week = one session per weekday (`mobile/my_workouts.py`); PRs live in `records.py` (settings JSON).
- `config.IS_ANDROID` only picks the data folder (private app storage: uninstalling or a new signing key erases it). Links: `ft.UrlLauncher`, never `webbrowser`. Saving files needs `save_file(src_bytes=...)`; pickers can't filter by `.db`/`.tsv` (`PhonePicker`).
- **Test it yourself before the user does:** `tools\phone_preview.py` (needs `pip install flet-web==1.1.2`; `.claude/launch.json` "phone-preview", port 8555, own data in `build\preview_data`) serves the phone app to the browser pane at 390×844 — tap through every changed screen and judge it as a user. Restart the server after code changes. `tests/test_mobile.py` runs Flet's own field validation on every screen (the checks a real `page.update()` does).
- Then the phone: `adb install -r build\apk\sablja-fitness-app.apk`, `adb exec-out screencap -p > shot.png`; this phone blocks `adb input` taps. Build with `--exclude build data tests tools installer dist docs .vscode .pytest_cache .agents .claude AGENTS.md CLAUDE.md CHANGELOG.md README.md PRIVACY.md assets/bodymap/reference.png` (`--exclude` replaces pyproject's list; `build/` must be excluded or preview data ships).
- Flet traps: never rebuild the container of a TextField the user is typing in (focus is lost, the phone keyboard closes) — update other controls in place; never swap in a new scrolling Column after the first render (renders blank) — use `kit.Frame`; never pass `opacity=None`; `\b` inside a Python heredoc becomes a backspace.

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
