"""Parser tests for the official food databases.

Fineli uses a tiny synthetic package in the real file format. The other sources are tested against
the real downloaded files in data/raw/<key>/ when present (skipped otherwise - they're not in git)."""
import zipfile
from pathlib import Path

import pytest

from calorie_app import sources
from calorie_app.db import Database
from calorie_app.sources._util import num

RAW = Path(__file__).resolve().parent.parent / "data" / "raw"


def test_num_notations():
    assert num("12,5") == 12.5 and num("(11.3)") == 11.3 and num(7) == 7.0
    assert num("Tr") == 0 and num("(Tr)") == 0 and num("traces") == 0 and num("< 0,2") == 0
    for missing in ("-", "N", "", None, "*", "(0)x"[:0]):
        assert num(missing) is None
    assert num("(0)") == 0


def test_fineli_synthetic(tmp_path):
    files = {
        "foodname_EN.csv": "FOODID;FOODNAME;LANG\n1;Rye bread;EN\n2;Mystery;EN\n",
        "food.csv": "FOODID;FOODNAME;FOODTYPE;PROCESS;EDPORT;IGCLASS;IGCLASSP;FUCLASS;FUCLASSP\n"
                    "1;Ruisleipä;FOOD;BAK;100;BREAD;CEREAL;BREADRYE;BREAD\n",
        "fuclass_EN.csv": "THSCODE;DESCRIPT;LANG\nBREADRYE;Rye breads;EN\n",
        "component.csv": "EUFDNAME;COMPUNIT;CMPCLASS;CMPCLASSP\nENERC;KJ;ENERGY;MACROCMP\nNA;MG;MINERAL;MINERAL\n",
        "component_value.csv": "FOODID;EUFDNAME;BESTLOC;ACQTYPE;METHTYPE\n"
                               "1;ENERC;1046,0;S;S\n1;PROT;8,5;S;S\n1;CHOAVL;40,1;S;S\n1;FAT;1,7;S;S\n"
                               "1;FIBC;11,6;S;S\n1;NA;400,0;S;S\n2;PROT;5,0;S;S\n",
        "foodaddunit.csv": "FOODID;FOODUNIT;MASS\n1;KPL_S;30,00\n",
        "foodunit_EN.csv": "THSCODE;DESCRIPT;LANG\nKPL_S;slice, small;EN\n",
    }
    z = tmp_path / "fineli.zip"
    with zipfile.ZipFile(z, "w") as zf:
        for name, text in files.items():
            zf.writestr(f"Fineli_Rel20/{name}", text.encode("cp1252"))
    db = Database(tmp_path / "t.db")
    n = sources.import_source(db, "fineli", [z], progress=lambda m: None)
    assert n == 1  # 'Mystery' has only protein -> skipped rather than given an invented kcal
    f = db.search_foods("rye", 1)[0]
    assert f.source == "Fineli (Finland)" and f.category == "Rye breads"
    assert f.kcal == pytest.approx(1046 / 4.184, abs=0.1) and f.sodium == 400
    assert db.portions_for(f.id) == [("slice, small", 30.0)]
    # re-import keeps ids stable
    sources.import_source(db, "fineli", [z], progress=lambda m: None)
    assert db.search_foods("rye", 1)[0].id == f.id


REAL = {
    "usda_sr": ("Egg, whole, raw, fresh", 143),
    "usda_fndds": ("Lasagna with meat", None),
    "cnf": ("Egg, chicken, whole, fresh or frozen, raw", 145),
    "ciqual": ("Egg, raw", None),
    "cofid": ("Eggs, chicken, whole, raw", 131),
    "mext": ("Eggs, hen, whole, raw", 142),
    "taiwan": ("Dumpling", None),
    "bls": ("Pasta egg-free, raw", 346),
    "swiss": ("Chicken egg, whole, hard boiled", 156),
    "norway": ("Egg white, boiled", 42),
    "frida": ("Eggs, chicken, egg white, raw", 44),
    "ausnut": ("Noodle, wheat with egg, boiled", 166),
    "sweden": ("Beef tallow", 884),
}


def test_plausibility_filter():
    assert sources.plausible(250, {"protein": 10, "carbs": 30, "fat": 10})
    assert not sources.plausible(476666666666667, {"protein": 10})      # broken spreadsheet cell
    assert not sources.plausible(300, {"protein": 60, "carbs": 60, "fat": 10})  # > 100 g per 100 g
    assert not sources.plausible(300, {"protein": 10, "sugar": 150})
    assert sources.plausible(394, {"protein": 0, "carbs": 105, "fat": 0, "sugar": 105})  # CoFID white sugar


@pytest.mark.parametrize("key", list(REAL))
def test_real_source_files(key, tmp_path):
    src = sources.BY_KEY[key]
    paths = sources.local_paths(src)
    if not all(p.exists() for p in paths):
        pytest.skip(f"{key} files not downloaded")
    db = Database(tmp_path / "t.db")
    n = sources.import_source(db, key, paths, progress=lambda m: None)
    assert n > 300
    name, kcal = REAL[key]
    hits = [f for f in db.search_foods(name, 20, source=src.label) if f.name.lower().startswith(name.lower())]
    assert hits, f"{name!r} not found in {src.label}"
    if kcal:
        assert hits[0].kcal == pytest.approx(kcal, abs=3)
    # sanity: no food has impossible macros
    bad = db.query("SELECT COUNT(*) n FROM foods WHERE protein + carbs + fat > 112 OR kcal > 950 OR kcal < 0 OR carbs < 0")[0]["n"]
    assert bad == 0
