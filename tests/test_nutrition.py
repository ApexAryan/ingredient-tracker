import zipfile

import pytest

from ingredient_tracker.nutrition import build, facts_from_release, hides_sugar, package_size, status


@pytest.mark.parametrize("weight, size", [
    ("16 oz/454 g", (454.0, "g")),
    ("52 fl oz/1.53 L", (1530.0, "ml")),
    ("12 ONZ", (340.2, "g")),
    ("8.4 FL OZ", (248.4, "ml")),
    ("1.5 lbs", (680.4, "g")),
    ("1 GAL/3.78 L", (3780.0, "ml")),
    ("6 EA", (None, None)),
    ("0 g", (None, None)),
    (None, (None, None)),
])
def test_package_sizes(weight, size):
    assert package_size(weight) == size


# serving, kcal, protein, carbs, fat, saturated fat, sugar, sodium, fiber, sugar alcohol
@pytest.mark.parametrize("facts, expected", [
    ((40, 375, 12.5, 67.5, 6.25, 1.25, 2.5, 0, 10, None), "ok"),            # oats
    ((14, 857, 0, 0, 100, 14.3, 0, 0, 0, None), "ok"),                      # olive oil
    ((5, 0, 0, 20, 0, 0, 0, 0, None, None), "ok"),                          # 5 g serving rounded down to 0 calories
    ((30, 200, 0, 83, 0, 0, 0, 0, None, 80), "ok"),                         # sugar-free candy
    ((40, 375, 12.5, 67.5, 6.25, None, 2.5, 0, 10, None), "missing"),
    ((40, 1570, 12.5, 67.5, 6.25, 1.25, 2.5, 0, 10, None), "implausible"),  # kilojoules in the calorie field
    ((40, 100, 12.5, 67.5, 6.25, 1.25, 2.5, 0, 10, None), "implausible"),
    ((100, 400, 10, 50, 10, 30, 5, 0, None, None), "implausible"),          # more saturated fat than fat
    ((100, 400, 60, 60, 10, 1, 5, 0, None, None), "implausible"),           # adds up to 130 g
])
def test_status(facts, expected):
    assert status(*facts) == expected


COKE = "CARBONATED WATER, HIGH FRUCTOSE CORN SYRUP, CARAMEL COLOR, PHOSPHORIC ACID"


# ingredients, serving, kcal, carbs, sugar
@pytest.mark.parametrize("label, expected", [
    ((COKE, 360, 0, 0, 0), True),
    ((COKE, 355, 39, 10.99, 10.99), False),                                                   # the record is right
    (("CARBONATED WATER, CARAMEL COLOR, ASPARTAME, PHOSPHORIC ACID", 360, 0, 0, 0), False),   # diet
    (("SALT, SUGAR, PAPRIKA", 1, 0, 0, 0), False),                                            # rounds down to zero
    (("WATER, SUGAR ALCOHOL (ERYTHRITOL), CITRIC ACID", 355, 0, 0, 0), False),
    (("WATER (WATER, SALT, VINEGAR), SPICE, VINEGAR, SUGAR", 30, 0, 0, 0), False),            # only a little
    ((None, 360, 0, 0, 0), False),
])
def test_sugar_that_the_facts_leave_out(label, expected):
    assert hides_sugar(*label) is expected


def test_one_row_per_product_and_nothing_left_behind(spark, tmp_path):
    q = lambda rows: "\n".join(",".join(f'"{v}"' for v in r) for r in rows) + "\n"
    head = ["fdc_id", "ingredients", "serving_size", "serving_size_unit", "household_serving_fulltext", "not_a_significant_source_of",
            "preparation_state_code"]
    (tmp_path / "b.csv").write_text(q([head, [1, "OATS", "30.0", "GRM", "1 cup", "", ""],
                                      [2, "MILK", "240.0", "MLT", "", "NOT A SIGNIFICANT SOURCE OF SATURATED FAT, FIBER AND TOTAL SUGARS.", ""],
                                      [3, "", "5", "IU", "", "", "PREPARED"], [4, COKE, "360", "MLT", "1 can", "", ""]]))
    facts = {1: {1008: 400, 1003: 10, 1005: 70, 1004: 9, 1258: 1, 2000: 20, 1093: 500, 9999: 1},
             2: {1008: 40, 1003: 0, 1005: 10, 1004: 0.1, 1093: 5}, 99: {1008: 1},
             4: {n: 0 for n in (1008, 1003, 1005, 1004, 1258, 2000, 1093)}}
    with zipfile.ZipFile(tmp_path / "r.zip", "w") as z:
        z.writestr("rel/food_nutrient.csv", q([["id", "fdc_id", "nutrient_id", "amount"],
                                              *[[0, f, n, a] for f, v in facts.items() for n, a in v.items()]]))
    products = spark.createDataFrame([("111111", 1, "16 oz/454 g"), ("222222", 2, None), ("333333", 3, None), ("444444", 4, None)],
                                     "barcode string, latest_fdc_id long, package_weight string")
    wanted = products.selectExpr("latest_fdc_id as fdc_id")
    facts_from_release(spark, tmp_path / "r.zip", tmp_path / "b.csv", wanted, lambda df: df.write.parquet(str(tmp_path / "facts")))
    counts = build(spark, spark.read.parquet(str(tmp_path / "facts")), products, tmp_path / "out")
    assert counts == {"ok": 2, "missing": 1, "implausible": 1}
    a, b, c, _ = spark.read.parquet(str(tmp_path / "out")).orderBy("barcode").collect()
    assert (a.kcal, a.fiber, a.serving_unit, a.package_amount) == (400, None, "g", 454.0)
    assert (b.saturated_fat, b.fiber, b.sugar, b.serving_unit) == (0, 0, 0, "ml")
    assert (c.kcal, c.serving_size, c.as_prepared) == (None, None, True)
    assert sorted(p.name for p in tmp_path.iterdir()) == ["b.csv", "facts", "out", "r.zip"]
