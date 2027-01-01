import datetime as dt

from ingredient_tracker import history

COLS = ("fdc_id gtin_upc product_name brand_owner brand_name ingredients package_weight "
        "branded_food_category data_source market_country modified_date available_date trade_channel release_date").split()


def row(fdc_id, gtin, ingredients, date, country="United States", release="2026-10-29", name="Bar"):
    return (str(fdc_id), gtin, name, "Acme", "Acme", ingredients, "10 oz", "Snacks", "LI", country, date, date, None, release)


def build(spark, rows):
    bronze = spark.createDataFrame(rows, ", ".join(f"{c} string" for c in COLS))
    records = history.us_only(history.clean_records(bronze))
    versions = history.ingredient_versions(records)
    v = [r.asDict() for r in versions.orderBy("barcode", "version").collect()]
    p = {r.barcode: r.asDict() for r in history.products(records, versions).collect()}
    return v, p


def test_repeated_records_become_one_period_and_a_change_starts_another(spark):
    v, p = build(spark, [
        row(1, "0012345678905", "SUGAR, RED 40", "2021-01-01"),
        row(2, "0012345678905", "SUGAR, RED 40", "2022-01-01"),
        row(3, "0012345678905", "SUGAR, BEET JUICE", "2023-01-01"),
    ])
    assert [(x["ingredients"], x["records"], x["is_current"]) for x in v] == [
        ("SUGAR, RED 40", 2, False), ("SUGAR, BEET JUICE", 1, True)]
    assert v[0]["replaced_on"] == dt.date(2023, 1, 1) and v[1]["replaced_on"] is None
    assert p["12345678905"]["ingredient_versions"] == 2
    assert p["12345678905"]["last_verified"] == dt.date(2023, 1, 1)


def test_change_and_change_back_is_three_periods(spark):
    v, _ = build(spark, [row(i, "12345678905", t, f"202{i}-01-01") for i, t in enumerate(["A", "B", "A"], 1)])
    assert [x["ingredients"] for x in v] == ["A", "B", "A"]


def test_barcode_forms_match(spark):
    v, p = build(spark, [row(1, "00012345678905", "A", "2021-01-01"), row(2, "0-12345-67890-5", "B", "2022-01-01")])
    assert len(p) == 1 and len(v) == 2


def test_same_record_in_two_releases_counts_once_and_newest_copy_wins(spark):
    v, p = build(spark, [
        row(1, "12345678905", "OLD", "2021-01-01", release="2026-04-30"),
        row(1, "12345678905", "FIXED", "2021-01-01", release="2026-10-29"),
    ])
    assert [x["ingredients"] for x in v] == ["FIXED"]
    assert p["12345678905"]["records"] == 1


def test_blank_list_is_not_a_change_but_product_is_kept(spark):
    v, p = build(spark, [
        row(1, "12345678905", "A", "2021-01-01"), row(2, "12345678905", " ", "2022-01-01"),
        row(3, "12345678905", "A", "2023-01-01"), row(4, "99999999999", None, "2023-01-01"),
    ])
    assert [(x["barcode"], x["records"]) for x in v] == [("12345678905", 2)]
    assert p["99999999999"]["ingredient_versions"] == 0


def test_non_us_and_bad_barcodes_are_dropped(spark):
    _, p = build(spark, [
        row(1, "12345678905", "A", "2021-01-01", country="New Zealand"),
        row(2, "000", "A", "2021-01-01"), row(3, None, "A", "2021-01-01"),
        row(4, "22222222222", "A", "2021-01-01", country="US"),
    ])
    assert set(p) == {"22222222222"}


def test_invisible_characters_at_the_ends_are_not_a_change(spark):
    v, _ = build(spark, [
        row(1, "12345678905", "SUGAR, SALT", "2021-01-01"),
        row(2, "12345678905", "\u00a0SUGAR, SALT\t", "2022-01-01"),
    ])
    assert [(x["ingredients"], x["records"]) for x in v] == [("SUGAR, SALT", 2)]
