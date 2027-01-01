import json
import os
import urllib.error
from datetime import date
from pathlib import Path

import pytest

from ingredient_tracker import records, updates
from ingredient_tracker.changes import ingredient_changes
from ingredient_tracker.history import clean_records, food_service, ingredient_versions


def food(fdc_id, barcode="00000000111112", ingredients="SUGAR, OATS", day="2026-11-19", **more):
    return {"fdcId": fdc_id, "gtinUpc": barcode, "description": " Fruit Rings", "ingredients": ingredients, "publishedDate": day,
            "modifiedDate": "2026-10-01", "marketCountry": "US", "servingSize": 30.0, "servingSizeUnit": "GRM",
            "foodNutrients": [{"nutrientId": 1008, "value": 400}, {"nutrientId": 1003, "value": 5.0}, {"nutrientId": 9999, "value": 1}, {"nutrientId": 1004}]} | more


class Api:
    """Answers like USDA's: pages of foods published between two days."""
    def __init__(self, foods): self.foods, self.asked = foods, []

    def __call__(self, startDate, endDate, pageSize, pageNumber, **_):
        self.asked.append((startDate, endDate, pageNumber))
        found = sorted((f for f in self.foods if startDate <= f["publishedDate"] <= endDate), key=lambda f: f["fdcId"])
        return {"totalHits": len(found), "foods": found[(pageNumber - 1) * pageSize:pageNumber * pageSize]}


@pytest.fixture
def folder(tmp_path, monkeypatch):
    monkeypatch.setattr(updates, "to_load", lambda: ["2026-04-30", "2026-10-29"])
    return tmp_path / "updates"


def test_every_page_is_read_and_long_periods_are_split(monkeypatch):
    foods = [food(i, day=f"2026-11-{1 + i % 30:02}") for i in range(950)]
    monkeypatch.setattr(updates, "MOST", 500)
    api = Api(foods)
    found = updates.published(date(2026, 11, 1), date(2026, 11, 30), api)
    assert sorted(f["fdcId"] for f in found) == list(range(950))
    monkeypatch.setattr(updates, "MOST", 20)
    with pytest.raises(ValueError, match="more than the API can list"):
        updates.published(date(2026, 11, 1), date(2026, 11, 30), api)


def test_a_short_answer_is_not_taken_for_the_whole():
    short = lambda **_: {"totalHits": 300, "foods": [food(1)]}
    with pytest.raises(ValueError, match="has 300 records .* sent 1"):
        updates.published(date(2026, 11, 1), date(2026, 11, 2), short)


def test_only_new_records_are_saved_until_a_run_finishes(folder):
    api = Api([food(1, day="2026-10-22"), food(2), food(3, day="2026-07-01")])
    assert updates.check(folder, api, date(2026, 12, 1))
    assert api.asked[0][0] == "2026-09-14"                       # 45 days before the newest release
    assert [f["fdcId"] for f in updates.load("2026-12-01", folder)] == [1, 2]
    assert updates.check(folder, api, date(2026, 12, 8))         # nothing new, but the first run failed
    assert updates.waiting(folder) == ["2026-12-01"]
    updates.finish(folder)
    assert not updates.check(folder, api, date(2026, 12, 15))
    api.foods.append(food(4, day="2026-11-01"))                  # added late, with an older date
    assert updates.check(folder, api, date(2026, 12, 22)) and updates.waiting(folder) == ["2026-12-22"]
    api.foods.append(food(5))                                    # the same day again
    updates.finish(folder)
    assert updates.check(folder, api, date(2026, 12, 22)) and updates.waiting(folder) == ["2026-12-22"]
    assert [f["fdcId"] for f in updates.load("2026-12-22", folder)] == [4, 5]


def test_nothing_is_saved_when_the_api_has_nothing_or_fails(folder):
    assert not updates.check(folder, Api([]), date(2026, 12, 1)) and not folder.exists()

    def broken(**_): raise ConnectionResetError
    with pytest.raises(ConnectionResetError):
        updates.check(folder, broken, date(2026, 12, 1))
    assert not folder.exists()


def test_cut_off_answers_are_tried_again_and_refusals_are_not(monkeypatch):
    class Answer:
        def __init__(self, body): self.body = body
        def __enter__(self): return self
        def __exit__(self, *_): pass
        def read(self): return self.body

    monkeypatch.setenv("FDC_API_KEY", "secret")
    monkeypatch.setattr(updates.time, "sleep", lambda s: None)
    answers, asked = [Answer(b'{"totalHits": 1, "fo'), Answer(b'{"totalHits": 0}')], []
    monkeypatch.setattr(updates.urllib.request, "urlopen", lambda r, **_: asked.append(r) or answers.pop(0))
    assert updates.ask(query="*") == {"totalHits": 0}
    assert "secret" not in asked[0].full_url and asked[0].headers["X-api-key"] == "secret"

    def refused(r, **_):
        asked.append(r)
        raise urllib.error.HTTPError(r.full_url, 403, "no", None, None)
    asked.clear()
    monkeypatch.setattr(updates.urllib.request, "urlopen", refused)
    with pytest.raises(urllib.error.HTTPError):
        updates.ask(query="*")
    assert len(asked) == 1


def save(folder, day, foods):
    updates.check(folder, Api(foods), date.fromisoformat(day))


def test_merging_twice_changes_nothing(spark, folder, monkeypatch, tmp_path):
    tmp_path = Path(os.path.relpath(tmp_path))  # like the real folder
    monkeypatch.setattr(updates, "FOLDER", folder)
    save(folder, "2026-11-20", [food(1, day="2026-10-22"), food(2)])
    rows, amounts = records.from_api(spark, ["2026-11-20"])
    records.replace(clean_records(rows.where("fdc_id = 1")), tmp_path, "records")
    records.replace(records.nutrition.facts(amounts, rows.where("fdc_id = 1")), tmp_path, "facts")
    records.merge(spark, clean_records(rows), tmp_path, "records")  # a run that stopped before the second table
    assert records.read(spark, tmp_path, "facts").count() == 1
    assert records.add_new(spark, tmp_path, ["2026-11-20"]) == (0, 0)
    assert records.read(spark, tmp_path, "facts").count() == 2
    first = records.version(spark, tmp_path, "records")
    assert records.add_new(spark, tmp_path, ["2026-11-20"]) == (0, 0)
    got = {r.fdc_id: r for r in records.read(spark, tmp_path, "records").collect()}
    assert sorted(got) == [1, 2] and got[2].product_name == "Fruit Rings" and got[2].barcode == "111112" and got[2].record_date == date(2026, 11, 19)
    facts = {r.fdc_id: r for r in records.read(spark, tmp_path, "facts").collect()}
    assert (facts[2].kcal, facts[2].protein, facts[2].fat, facts[2].serving_size) == (400, 5, None, "30.0")

    save(folder, "2026-11-27", [food(2), food(3, ingredients="OATS", day="2026-11-25")])
    monkeypatch.setattr(updates, "load", lambda day, _: [food(2, ingredients="CORRECTED"), food(3)])
    assert records.add_new(spark, tmp_path, ["2026-11-27"]) == (1, 1)
    assert records.missed(spark, tmp_path, first, "2026-11-01") == (1, 2)


def test_compared_labels_are_reused(spark):
    versions = ingredient_versions(spark.createDataFrame(
        [("1", 1, date(2026, 1, 1), "SUGAR, RED 40"), ("1", 2, date(2026, 2, 1), "SUGAR"), ("2", 3, date(2026, 1, 1), "OATS"), ("2", 4, date(2026, 3, 1), "OATS, SALT")],
        "barcode string, fdc_id long, record_date date, ingredients string"))
    full = ingredient_changes(versions)
    marked = full.where("barcode = '1'").selectExpr("* except (kind)", "'from before' as kind")
    got = {r.barcode: r for r in ingredient_changes(versions, marked).collect()}
    assert got["1"].kind == "from before" and got["1"].removed == ["RED 40"]
    assert got["2"].kind == "change" and got["2"].added == ["SALT"]
    assert sorted(ingredient_changes(versions, full).collect()) == sorted(full.collect())
    assert ingredient_changes(versions, full).columns == full.columns


@pytest.mark.parametrize("channels, expected", [
    ('["CHILD_NUTRITION_FOOD_PROGRAMS"]', True), ('["FOOD_SERVICE","ONLINE"]', True), ('["FOOD_SERVICE","GROCERY"]', False), ('["ONLINE"]', False), (None, False)])
def test_food_service(spark, channels, expected):
    df = spark.createDataFrame([(channels,)], "c string")
    assert df.select(food_service("c").alias("x")).first().x is expected


def test_the_api_row_has_the_columns_of_the_files():
    row = updates.row(food(7, tradeChannels=["GROCERY", "ONLINE"], packageWeight=""))
    assert set(row) | {"release_date"} == {c.split()[0] for c in records.ROW.split(", ")}
    assert json.loads(row["trade_channel"]) == ["GROCERY", "ONLINE"] and row["package_weight"] is None and row["fdc_id"] == "7"
    assert updates.row(food(7, tradeChannels=["NO_TRADE_CHANNEL"]))["trade_channel"] is None
