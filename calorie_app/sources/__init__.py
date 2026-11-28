"""Official food-composition databases: registry, download, and a shared writer.

Each source module exposes `parse(paths: list[Path], progress) -> Iterable[FoodRecord]`.
Only data files are read (CSV/XLSX inside zips); nothing downloaded is ever executed.

CLI:
    python -m calorie_app.sources                # list sources and import status
    python -m calorie_app.sources usda_fndds     # download + import one source
    python -m calorie_app.sources fineli path.zip  # import a manually downloaded file
"""

from __future__ import annotations

import sys
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterable, TypedDict

from ..config import RAW_DIR
from ..db import Database

ProgressFn = Callable[[str], None]
USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) SabljaFitnessApp/1.0"


class FoodRecord(TypedDict, total=False):
    code: str           # id inside the source dataset (required)
    name: str           # English where available (required)
    category: str | None
    kcal: float | None  # per 100 g edible portion
    protein: float | None
    carbs: float | None
    fat: float | None
    fiber: float | None
    sugar: float | None
    sodium: float | None  # mg
    fdc_id: int | None    # USDA only
    portions: list[tuple[str, float]]  # (label, grams)


@dataclass
class Source:
    key: str
    label: str              # stored in foods.source - never change once shipped
    region: str
    country: str
    edition: str
    license: str
    attribution: str
    homepage: str
    parser: str             # module name in this package
    files: list[str] = field(default_factory=list)  # direct download URLs (empty = manual download)
    manual: str = ""        # instructions when files can't be downloaded automatically
    manual_exts: tuple[str, ...] = ("zip",)
    notes: str = ""
    file_names: list[str] = field(default_factory=list)  # local names when the URL doesn't end in one

    @property
    def redistributable(self) -> bool:
        """Open licence (CC0 / CC BY / OGL / Etalab ...) -> may ship pre-imported in the installer's seed database.
        Non-commercial licences are not allowed in the registry at all (the app is sold)."""
        return "non-commercial" not in self.license

    @property
    def downloadable(self) -> bool:
        return bool(self.files)


SOURCES: list[Source] = [
    Source(
        key="usda_sr", label="USDA SR Legacy", region="Americas", country="USA", edition="2018-04",
        license="Public domain (CC0 1.0)",
        attribution="U.S. Department of Agriculture, Agricultural Research Service. FoodData Central: SR Legacy.",
        homepage="https://fdc.nal.usda.gov/", parser="usda",
        files=["https://fdc.nal.usda.gov/fdc-datasets/FoodData_Central_sr_legacy_food_csv_2018-04.zip"],
        notes="~7,800 generic foods with household portions. The classic reference table.",
    ),
    Source(
        key="usda_foundation", label="USDA Foundation", region="Americas", country="USA", edition="2026-04",
        license="Public domain (CC0 1.0)",
        attribution="U.S. Department of Agriculture, Agricultural Research Service. FoodData Central: Foundation Foods.",
        homepage="https://fdc.nal.usda.gov/", parser="usda",
        files=["https://fdc.nal.usda.gov/fdc-datasets/FoodData_Central_foundation_food_csv_2026-04-30.zip"],
        notes="~470 foods with new laboratory analyses (raw ingredients).",
    ),
    Source(
        key="usda_fndds", label="USDA FNDDS", region="Americas", country="USA", edition="2021-2023",
        license="Public domain (CC0 1.0)",
        attribution="U.S. Department of Agriculture, Agricultural Research Service. FoodData Central: "
                    "Food and Nutrient Database for Dietary Studies 2021-2023.",
        homepage="https://fdc.nal.usda.gov/", parser="usda",
        files=["https://fdc.nal.usda.gov/fdc-datasets/FoodData_Central_survey_food_csv_2024-10-31.zip"],
        notes="~5,400 foods as eaten, incl. mixed dishes (pasta dishes, stews, sandwiches) with portions.",
    ),
    Source(
        key="cnf", label="Canadian Nutrient File", region="Americas", country="Canada", edition="2015",
        license="Open Government Licence - Canada",
        attribution="Health Canada. Canadian Nutrient File (CNF), 2015.",
        homepage="https://www.canada.ca/en/health-canada/services/food-nutrition/healthy-eating/nutrient-data.html",
        parser="cnf",
        files=["https://www.canada.ca/content/dam/hc-sc/migration/hc-sc/fn-an/alt_formats/zip/nutrition/"
               "fiche-nutri-data/cnf-fcen-csv.zip"],
        notes="~5,700 foods incl. Canadian products and household measures.",
    ),
    Source(
        key="ciqual", label="Ciqual (France)", region="Europe", country="France", edition="2025",
        license="Etalab Open Licence 2.0 / CC BY 4.0",
        attribution="Anses. 2025. Ciqual French food composition table.",
        homepage="https://ciqual.anses.fr/", parser="ciqual",
        files=["https://zenodo.org/records/17550133/files/Table%20Ciqual%202025_ENG_2025_11_03.xlsx?download=1"],
        notes="~3,500 foods (English names) incl. many European dishes and prepared foods.",
    ),
    Source(
        key="cofid", label="CoFID (UK)", region="Europe", country="United Kingdom", edition="2021",
        license="Open Government Licence v3.0",
        attribution="Public Health England (2021). McCance and Widdowson's Composition of Foods Integrated Dataset.",
        homepage="https://www.gov.uk/government/publications/composition-of-foods-integrated-dataset-cofid",
        parser="cofid",
        files=["https://assets.publishing.service.gov.uk/media/60538b91e90e07527df82ae4/"
               "McCance_Widdowsons_Composition_of_Foods_Integrated_Dataset_2021..xlsx"],
        notes="~2,900 UK foods and recipes.",
    ),
    Source(
        key="fineli", label="Fineli (Finland)", region="Europe", country="Finland", edition="Release 20",
        license="CC BY 4.0",
        attribution="Finnish Institute for Health and Welfare (THL). Fineli - Finnish food composition database.",
        homepage="https://fineli.fi/fineli/en/avoin-data", parser="fineli",
        manual="fineli.fi blocks automated downloads. Open fineli.fi/fineli/en/avoin-data in your browser, "
               "download 'Basic package 2' (zip), then import that file here.",
        notes="~4,200 foods incl. Nordic dishes, with household portions.",
    ),
    Source(
        key="mext", label="MEXT (Japan)", region="Asia", country="Japan", edition="8th rev. 2023 (2026 errata)",
        license="Government of Japan Standard Terms of Use (CC BY 4.0 compatible) - cite the source",
        attribution="MEXT. Standard Tables of Food Composition in Japan (Eighth Revised Edition), 2023. "
                    "English names from the 2015 English edition.",
        homepage="https://www.mext.go.jp/a_menu/syokuhinseibun/mext_00001.html", parser="mext",
        files=["https://www.mext.go.jp/content/20260327-mxt_kagsei-mext-000029402_02.xlsx",
               "https://www.mext.go.jp/component/english/__icsFiles/afieldfile/2017/12/25/1374049_1r12_1.xlsx"],
        notes="~2,500 Japanese foods. Foods added after 2015 keep their Japanese names.",
    ),
    Source(
        key="taiwan", label="Taiwan FDA", region="Asia", country="Taiwan", edition="2026 open data",
        license="Open Government Data License, version 1.0 (Taiwan) - CC BY 4.0 compatible",
        attribution="Taiwan Food and Drug Administration, Ministry of Health and Welfare. Food Nutrition Database.",
        homepage="https://data.gov.tw/en/datasets/8543", parser="taiwan",
        files=["https://data.fda.gov.tw/data/opendata/export/20/csv"], file_names=["fda_nutrition_20.zip"],
        notes="~2,200 foods common in Chinese / Taiwanese cooking; most have English names.",
    ),
    # ---- added 2026-11-28: licences checked for commercial use (the app is sold) -------------------------
    Source(
        key="bls", label="BLS (Germany)", region="Europe", country="Germany", edition="4.0 (2025)",
        license="CC BY 4.0 - free use incl. app and software development (BLS 4.0 documentation, 9.3)",
        attribution="Max Rubner-Institut (2025): Bundeslebensmittelschlüssel (BLS), Version 4.0 - Deutsche "
                    "Nährstoffdatenbank. Karlsruhe. DOI: 10.25826/Data20251217-134202-0",
        homepage="https://blsdb.de/", parser="bls",
        files=["https://blsdb.de/assets/uploads/BLS_4_0_2025_DE.zip?token=V0R5-8N88-PCI1-X0LB-62GY-KH1F-07JC-OIVW"],
        file_names=["BLS_4_0_2025_DE.zip"],
        notes="~7,100 German foods and dishes (English names): breads, cakes, sausages, ready meals.",
    ),
    Source(
        key="swiss", label="Swiss FCDB (Switzerland)", region="Europe", country="Switzerland", edition="7.1 (2026)",
        license="Free; commercial use (e.g. nutrition diary apps) allowed with acknowledgement of the source",
        attribution="Swiss Food Composition Database, Federal Food Safety and Veterinary Office FSVO. "
                    "www.naehrwertdaten.ch",
        homepage="https://naehrwertdaten.ch/en/", parser="swiss",
        files=["https://naehrwertdaten.ch/wp-content/uploads/2026/07/Swiss_food_composition_database.xlsx"],
        notes="~1,200 generic Swiss foods and dishes (branded products are left out).",
    ),
    Source(
        key="norway", label="Matvaretabellen (Norway)", region="Europe", country="Norway", edition="2026",
        license="CC BY 4.0",
        attribution="The Norwegian Food Composition Table 2026. The Norwegian Food Safety Authority. "
                    "www.matvaretabellen.no",
        homepage="https://www.matvaretabellen.no/en/", parser="norway",
        files=["https://www.matvaretabellen.no/api/en/foods.json", "https://www.matvaretabellen.no/api/en/food-groups.json"],
        file_names=["foods_en.json", "food-groups_en.json"],
        notes="~2,100 Norwegian foods (English names) with household portions; lots of fish.",
    ),
    Source(
        key="frida", label="Frida (Denmark)", region="Europe", country="Denmark", edition="5.5 (2025)",
        license="CC BY 4.0",
        attribution="Food Data (frida.fooddata.dk), version 5.5, November 2025. National Food Institute, "
                    "Technical University of Denmark. https://doi.org/10.11583/DTU.29500682",
        homepage="https://frida.fooddata.dk/", parser="frida",
        files=["https://ndownloader.figshare.com/files/60901603"], file_names=["Frida_5.5_Dataset.xlsx"],
        notes="~1,400 Danish foods (English names).",
    ),
    Source(
        key="sweden", label="Livsmedelsverket (Sweden)", region="Europe", country="Sweden", edition="2026",
        license="CC BY 4.0",
        attribution="Livsmedelsverket (Swedish Food Agency). Livsmedelsdatabasen (food composition database).",
        homepage="https://www.livsmedelsverket.se/en/about-us/open-data/food-composition-data/", parser="sweden",
        manual="Comes pre-installed. The Swedish Food Agency has no download file (one request per food), so "
               "it is updated with each app release.",
        manual_exts=("json",), file_names=["livsmedel_en.json"],
        notes="~2,600 Swedish foods and dishes (English names).",
    ),
    Source(
        key="ausnut", label="AUSNUT 2023 (Australia)", region="Oceania", country="Australia", edition="2023",
        license="CC BY 4.0 (FSANZ website licence)",
        attribution="© Food Standards Australia New Zealand. AUSNUT 2023 (Australian Food Composition Database "
                    "for nutrition surveys).",
        homepage="https://www.foodstandards.gov.au/science-data/food-nutrient-databases/ausnut", parser="ausnut",
        files=["https://www.foodstandards.gov.au/sites/default/files/2025-09/"
               "AUSNUT%202023%20-%20Food%20nutrient%20profiles.xlsx?v=20250903",
               "https://www.foodstandards.gov.au/sites/default/files/2026-03/AUSNUT-2023-Food-details-4.xlsx",
               "https://www.foodstandards.gov.au/sites/default/files/2025-08/"
               "AUSNUT%202023%20-%20Food%20measures.xlsx?v=20250829"],
        file_names=["AUSNUT 2023 - Food nutrient profiles.xlsx", "AUSNUT 2023 - Food details.xlsx",
                    "AUSNUT 2023 - Food measures.xlsx"],
        notes="~3,700 foods as eaten in Australia, with household measures.",
    ),
]
BY_KEY = {s.key: s for s in SOURCES}
REGIONS = ["Americas", "Europe", "Asia", "Oceania"]
BY_LABEL = {s.label: s for s in SOURCES}


# ---- download ----------------------------------------------------------------------------
def _filename(url: str) -> str:
    return urllib.parse.unquote(Path(urllib.parse.urlparse(url).path).name)


def local_paths(src: Source) -> list[Path]:
    names = src.file_names or [_filename(u) for u in src.files]
    return [RAW_DIR / src.key / n for n in names]


def download(src: Source, progress: ProgressFn = print, attempts: int = 3) -> list[Path]:
    """Download a source's files into data/raw/<key>/ (cached), retrying flaky servers. Returns local paths."""
    import time

    (RAW_DIR / src.key).mkdir(parents=True, exist_ok=True)
    paths = []
    for url, dest in zip(src.files, local_paths(src)):
        if not (dest.exists() and dest.stat().st_size > 0):
            tmp = dest.with_suffix(dest.suffix + ".part")
            for attempt in range(1, attempts + 1):
                progress(f"Downloading {dest.name} ..." + (f" (attempt {attempt})" if attempt > 1 else ""))
                req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "*/*"})
                try:
                    with urllib.request.urlopen(req, timeout=180) as resp, open(tmp, "wb") as out:
                        while chunk := resp.read(1 << 16):
                            out.write(chunk)
                    tmp.replace(dest)
                    break
                except (OSError, urllib.error.URLError) as err:
                    tmp.unlink(missing_ok=True)
                    code = getattr(err, "code", None)
                    if code in (401, 403, 404):
                        raise ConnectionError(
                            f"Download link returned HTTP {code} (link or token may have expired). "
                            f"Check {src.homepage} or keep the bundled version."
                        ) from err
                    if attempt == attempts:
                        host = urllib.parse.urlparse(url).netloc
                        raise ConnectionError(f"{host} refused the download ({err}). The server may be blocking "
                                              "your network or be down - try again later.") from err
                    time.sleep(2 * attempt)
        paths.append(dest)
    return paths


# ---- write -------------------------------------------------------------------------------
def plausible(kcal: float, r: FoodRecord) -> bool:
    """Reject physically impossible rows (broken spreadsheet cells, unit mix-ups).
    Per 100 g: energy 0-950 kcal (pure fat ~900), macros together <= 112 g. Carbs/sugars may slightly exceed
    100 g because some tables (UK CoFID) express them as monosaccharide equivalents (white sugar = 105 g)."""
    macros = [r.get(k) or 0 for k in ("protein", "carbs", "fat")]
    if not 0 <= kcal <= 950 or any(not 0 <= m <= 110 for m in macros) or sum(macros) > 112:
        return False
    return all(r.get(k) is None or 0 <= r[k] <= 110 for k in ("fiber", "sugar")) and \
        (r.get("sodium") is None or 0 <= r["sodium"] <= 40000)



def write(db: Database, src: Source, records: Iterable[FoodRecord], progress: ProgressFn = print) -> int:
    """Upsert records keyed by (source, source_code), so food ids - and with them favorites,
    recipes and log links - survive re-imports. Portions of touched foods are replaced."""
    rows, portions = [], []
    skipped = implausible = 0
    for r in records:
        if not r.get("name") or not r.get("code"):
            continue
        for k in ("protein", "carbs", "fat", "fiber", "sugar"):
            v = r.get(k)
            if v is not None and -2 <= v < 0:  # e.g. USDA 'carbs by difference' -0.5 g in meat: rounding, means 0
                r[k] = 0.0
        kcal = r.get("kcal")
        if kcal is None:
            # Only derive energy (Atwater 4/4/9) when all three macros were analysed; a partial
            # analysis (e.g. protein + water only) would produce a badly wrong value.
            if any(r.get(k) is None for k in ("protein", "carbs", "fat")):
                skipped += 1
                continue
            kcal = 4 * r["protein"] + 4 * r["carbs"] + 9 * r["fat"]
        if not plausible(kcal, r):
            implausible += 1
            continue
        rows.append((src.label, str(r["code"]), r.get("fdc_id"), " ".join(r["name"].split()), r.get("category"),
                     kcal, r.get("protein") or 0, r.get("carbs") or 0, r.get("fat") or 0,
                     r.get("fiber"), r.get("sugar"), r.get("sodium")))
        portions.append((str(r["code"]), r.get("portions") or []))

    notes = ([f"{skipped:,} without energy data"] if skipped else []) + \
            ([f"{implausible:,} with impossible values"] if implausible else [])
    progress(f"Writing {len(rows):,} foods" + (f" (skipped {', '.join(notes)})" if notes else "") + " ...")
    with db._lock, db.conn:
        db.conn.executemany(
            """INSERT INTO foods(source, source_code, fdc_id, name, category, kcal, protein, carbs, fat, fiber, sugar, sodium)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(source, source_code) DO UPDATE SET
                 fdc_id=excluded.fdc_id, name=excluded.name, category=excluded.category, kcal=excluded.kcal,
                 protein=excluded.protein, carbs=excluded.carbs, fat=excluded.fat, fiber=excluded.fiber,
                 sugar=excluded.sugar, sodium=excluded.sodium""",
            rows,
        )
        ids = {code: fid for code, fid in db.conn.execute(
            "SELECT source_code, id FROM foods WHERE source = ?", (src.label,))}
        db.conn.executemany("DELETE FROM portions WHERE food_id = ?", [(ids[c],) for c, _ in portions if c in ids])
        db.conn.executemany(
            "INSERT INTO portions(food_id, label, grams) VALUES (?, ?, ?)",
            [(ids[c], label, g) for c, ps in portions if c in ids for label, g in ps if g and g > 0],
        )
    progress(f"Done: {len(rows):,} foods from {src.label}.")
    return len(rows)


def import_source(db: Database, key: str, paths: list[Path] | None = None, progress: ProgressFn = print) -> int:
    """Import a source from given files, or download it first when it's downloadable."""
    import importlib

    src = BY_KEY[key]
    if paths is None:
        if not src.downloadable:
            raise ValueError(src.manual)
        paths = download(src, progress)
    parser = importlib.import_module(f"{__name__}.{src.parser}")
    progress(f"Reading {src.label} ...")
    return write(db, src, parser.parse([Path(p) for p in paths], progress), progress)


class _SeedCopy:
    """Work on a temporary copy of the seed database. The installed seed may sit in a folder the user can't
    write to (C:/Program Files) and older seeds are in WAL mode, which SQLite can't open read-only there
    ("unable to open database file" - crashed v1.1.0). A 14 MB copy takes a fraction of a second."""

    def __init__(self, seed: Path):
        self.seed = Path(seed)

    def __enter__(self) -> Path:
        import shutil
        import tempfile

        self._dir = tempfile.mkdtemp(prefix="sablja_seed_")
        path = Path(self._dir) / "seed.db"
        shutil.copyfile(self.seed, path)
        return path

    def __exit__(self, *exc) -> None:
        import shutil

        shutil.rmtree(self._dir, ignore_errors=True)


def load_seed(db: Database, seed: Path, progress: ProgressFn = print, labels: list[str] | None = None) -> int:
    """Copy foods + portions from the seed database shipped with the app (openly licensed sources,
    pre-imported at build time by tools/build_seed.py). Takes a few seconds, works offline.
    `labels`: only these sources (an upgrade adding databases); None = everything (first run)."""
    progress("Setting up the food databases ...")
    cols = "source, source_code, fdc_id, name, category, kcal, protein, carbs, fat, fiber, sugar, sodium, brand"
    only = f"WHERE source IN ({','.join('?' * len(labels))})" if labels else ""
    with _SeedCopy(seed) as copy, db._lock:
        db.conn.execute("ATTACH DATABASE ? AS seed", (str(copy),))
        try:
            with db.conn:
                db.conn.execute(f"INSERT OR IGNORE INTO foods({cols}) SELECT {cols} FROM seed.foods {only}",
                                labels or [])
                db.conn.execute(f"""INSERT INTO portions(food_id, label, grams)
                                   SELECT f.id, p.label, p.grams FROM seed.portions p
                                   JOIN seed.foods sf ON sf.id = p.food_id
                                   JOIN foods f ON f.source = sf.source AND f.source_code = sf.source_code
                                   {only.replace('source', 'sf.source')}""", labels or [])
        finally:
            db.conn.execute("DETACH DATABASE seed")
    n = db.food_count()
    progress(f"{n:,} foods ready.")
    return n


# Removed 2026-11-28: FAO/INFOODS tables are "free for private and non-commercial use" only and the app is
# sold on itch.io. Earlier versions downloaded them on the user's PC -> purge foods + cached files on start.
REMOVED_SOURCES = {"smiling": "SMILING (SE Asia)", "bangladesh": "Bangladesh (INFS)",
                   "wafct": "FAO/INFOODS West Africa"}


def purge_removed_sources(db: Database) -> int:
    """Delete foods of withdrawn sources (log rows keep their snapshot values) and their raw files."""
    import shutil

    have = dict(db.foods_by_source())
    n = sum(db.delete_source(label) for label in REMOVED_SOURCES.values() if have.get(label))
    for key in REMOVED_SOURCES:
        shutil.rmtree(RAW_DIR / key, ignore_errors=True)
    return n


def sync_seed(db: Database, seed: Path | None = None) -> list[str]:
    """After an update: add databases the new installer's seed has but this install doesn't (instead of
    downloading them). Returns the labels added."""
    import sqlite3

    from ..config import SEED_PATH

    seed = seed or SEED_PATH
    if not seed.exists() or db.food_count() == 0:
        return []
    with _SeedCopy(seed) as copy:
        con = sqlite3.connect(copy)
        try:
            in_seed = [r[0] for r in con.execute("SELECT DISTINCT source FROM foods")]
        finally:
            con.close()
    have = dict(db.foods_by_source())
    missing = [s for s in in_seed if s in BY_LABEL and not have.get(s)]
    if missing:
        load_seed(db, seed, lambda m: None, labels=missing)
    return missing


def ensure_seeded(db: Database, progress: ProgressFn = print) -> None:
    """First run: load the bundled seed database (or, without one, download USDA SR Legacy)."""
    from ..config import SEED_PATH

    if db.food_count() == 0:
        if SEED_PATH.exists():
            load_seed(db, SEED_PATH, progress)
        else:
            import_source(db, "usda_sr", progress=progress)


def main(argv: list[str]) -> int:
    db = Database()
    counts = dict(db.foods_by_source())
    if len(argv) < 2:
        for s in SOURCES:
            print(f"{s.key:16} {s.label:24} {counts.get(s.label, 0):>6,} foods   {s.license}")
        return 0
    import_source(db, argv[1], [Path(p) for p in argv[2:]] or None)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
