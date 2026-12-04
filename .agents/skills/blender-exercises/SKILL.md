---
name: blender-exercises
description: >-
  Use this skill when editing 3D or 2D exercise illustrations, poses, equipment, body map art,
  or running Blender renders in Sablja Fitness (tools/blender/, calorie_app/figure.py, calorie_app/bodymap.py).
---

# Sablja Fitness — 3D Blender & 2D Exercise Illustrations

## Resolution Order (`calorie_app/figure_png.py`)
First match wins, rendered on white cards (`PAPER_TEXT` captions) in both Light and Night themes:
1. `assets/exercises3d/<key>_<step>.png` — 3D scene (`step` = `0, 1, 2`)
2. `assets/exercises/<key>.png` — 3-panel 2D art
3. Live 2D fallback (`calorie_app/figure.py` + `calorie_app/body.py`)

## 3D Pipeline (`tools/blender/`, Blender 5.3 + MPFB CC0 Human)
- **Coordinate frame (`rig3d.py`):** `x` forward, `y` left, `z` up (metres). Pelvis + pitch/roll, spine/neck flexion, shoulder girdle, analytic two-bone IK with elbow/knee pole so limbs only bend anatomically, grip solver until closed hand sits on bar, palm direction -> forearm twist. Prints `PROBLEMS` on unreachable IK targets—fix those in the exercise spec!
- **Files:**
  - `tools/blender/rig3d.py` — 3D posing & IK solver
  - `tools/blender/equipment3d.py` — 3D bars, plates, dumbbells, benches, racks, cables, machines
  - `tools/blender/exercises3d.py` — 84 KB! **Never read whole**; grep `def <exercise_key>` or `<exercise_key>` first and read ±50 lines. Defines camera `az/el` + 3 step functions `(P, E)`.
  - `tools/blender/render_exercises.py` — Toon shading + Freestyle inner contours + floor disc
  - `tools/blender/shrink.py` — Compresses rendered PNGs into `assets/exercises3d/`

## Render & Self-Verify Workflow (Avoid Multi-Turn Visual Loops!)
1. Render **only** the modified exercise key(s) to a temporary output folder first:
   ```powershell
   "C:/Program Files/Blender Foundation/Blender 5.3/blender.exe" -b --python tools/blender/render_exercises.py -- <key1> <key2> --exact --out C:/Temp/ex_check
   ```
2. Check stdout for `PROBLEMS` warnings (unreachable grip/IK).
3. **Visually inspect** the rendered `<key>_0.png`, `<key>_1.png`, `<key>_2.png` with the Read tool before replying to the user: verify limbs aren't twisted/clipped, hands grip the bar/handles, and arms stay visible over the torso.
4. Once clean, render to the real target and run shrink:
   ```powershell
   "C:/Program Files/Blender Foundation/Blender 5.3/blender.exe" -b --python tools/blender/render_exercises.py -- <key1> <key2> --exact
   .venv\Scripts\python tools/blender/shrink.py
   ```

## 2D Poses & Body Map
- **2D poses (`figure.py`):** Side view faces right; angles absolute (`0` down, `90` forward, `180` up). Use IK targets (`hand=`, `ankle=`, `abend`/`kbend`) when bar path matters; lateral movements use `view="front"` or `"back"`.
- **Verify 2D poses:** `.venv\Scripts\python tools/preview_figures.py C:/Temp/fig_check <filter>` + `.venv\Scripts\python -m pytest -q tests/test_fitness.py` (verifies joints stay on canvas), then inspect the generated sheet PNG with the Read tool.
- **Body map (`bodymap.py`, `tools/build_bodymap.py`):** Built from `assets/bodymap/` (`ink.png`, `labels.png`, `mask.png`, `region_classes.txt`). `assets/bodymap/reference.png` is excluded from packaged builds.
