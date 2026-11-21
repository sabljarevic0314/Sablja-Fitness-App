"""Which region of the reference anatomy chart (assets/bodymap/labels.png) belongs to which muscle.

Region ids come from tools/build_bodymap.py (run it with --debug to see them). Front figure x < 420,
side figure 420-650, back figure > 650 (pixels of the 1024 px wide reference).
"""

_F = {
    # ---- front view ----
    (13, 14): ("front_delts", "side_delts"),
    (20, 21): ("chest",),
    (27, 28, 35, 38): ("biceps",),
    (56, 66, 57, 68): ("forearms",),
    (39, 41, 48, 49, 69, 70, 78, 79, 40, 43, 46, 47, 65, 67, 72, 77, 80, 82, 94): ("abs",),
    (36, 37): ("obliques",),
    (95, 98, 113): ("hip_flexors", "abductors"),
    (89, 90): ("abductors",),
    (100, 101, 103, 104): ("adductors",),
    (96, 97, 115, 116, 133, 134, 137, 114): ("quads",),
    (149, 150, 151, 152): ("calves",),
    # ---- side view ----
    (15,): ("front_delts", "side_delts", "rear_delts"),
    (33,): ("lats",),
    (42, 52, 71): ("abs",),
    (34,): ("obliques", "lower_back"),
    (99,): ("glutes",),
    (107,): ("quads",),
    (123, 105, 106): ("hamstrings",),
    (148, 153, 154): ("calves",),
    # ---- back view ----
    (16, 19): ("rear_delts", "side_delts"),
    (9, 10, 11, 22, 24, 25): ("traps",),
    (31, 32): ("lats", "upper_back"),
    (17, 18, 23, 26): ("upper_back",),
    (29, 30): ("triceps",),
    (58, 59): ("forearms",),
    (54, 73, 74): ("lower_back",),
    (85, 86, 91, 88): ("abductors", "glutes"),
    (92, 93): ("glutes",),
    (120, 124, 125, 126, 127, 128, 129, 130, 132, 135, 136): ("hamstrings",),
    (121, 122): ("hamstrings", "adductors"),
    (143, 146, 147, 158, 159, 160): ("calves",),
}

REGION_MUSCLES: dict[int, tuple[str, ...]] = {r: muscles for regions, muscles in _F.items() for r in regions}
