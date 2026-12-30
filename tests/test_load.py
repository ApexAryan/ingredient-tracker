import zipfile

import pytest

from ingredient_tracker.bronze import COLUMNS, build_bronze
from ingredient_tracker.download import unpack


def write(path, header, rows):
    q = lambda r: ",".join('"' + v.replace('"', '""') + '"' for v in r)
    path.write_text("\n".join([q(header), *map(q, rows)]) + "\n")


def test_bronze_keeps_zeros_quotes_commas_and_backslashes(spark, tmp_path):
    text = 'SUGAR, "NATURAL" FLAVOR, A\\B'
    vals = {"fdc_id": "7", "gtin_upc": "00012345", "ingredients": text}
    write(tmp_path / "b.csv", COLUMNS, [[vals.get(c, "") for c in COLUMNS]])
    write(tmp_path / "f.csv", ["fdc_id", "description"], [["7", "Bar"]])
    assert build_bronze(spark, tmp_path / "b.csv", tmp_path / "f.csv", "2026-01-01", tmp_path / "out") == 1
    r = spark.read.parquet(str(tmp_path / "out")).first()
    assert (r.gtin_upc, r.ingredients, r.product_name) == ("00012345", text, "Bar")


def test_bronze_rejects_a_row_count_mismatch(spark, tmp_path):
    write(tmp_path / "b.csv", COLUMNS, [["1"] + [""] * (len(COLUMNS) - 1)])
    write(tmp_path / "f.csv", ["fdc_id", "description"], [["1", "Bar"], ["1", "Duplicate"]])
    with pytest.raises(ValueError, match="wrote 2 rows"):
        build_bronze(spark, tmp_path / "b.csv", tmp_path / "f.csv", "2026-01-01", tmp_path / "out")


def test_unpack_takes_only_wanted_files_and_ignores_paths(tmp_path):
    z = tmp_path / "2026-01-01.zip"
    with zipfile.ZipFile(z, "w") as f:
        f.writestr("../evil/branded_food.csv", "x")
        f.writestr("rel/food.csv", "y")
        f.writestr("rel/nutrient.csv", "z")
    paths = unpack(z)
    assert {p.name for p in (tmp_path / "2026-01-01").iterdir()} == {"branded_food.csv", "food.csv"}
    assert paths["branded_food.csv"].read_text() == "x"
