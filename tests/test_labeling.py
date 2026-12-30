import json
import threading
import urllib.error
import urllib.request
from http.server import HTTPServer

import pytest

from ingredient_tracker import evaluate, sample
from ingredient_tracker.label import make_handler
from ingredient_tracker.settle import combine

ROWS = [dict(id="1-2", split="tune", product_name="Bar", brand="Acme", old_ingredients="SUGAR, RED 40", new_ingredients="SUGAR"),
        dict(id="2-2", split="tune", product_name="Bar", brand="Acme", old_ingredients="SUGAR", new_ingredients="Sugar."),
        dict(id="3-2", split="tune", product_name="Bar", brand="Acme", old_ingredients="SUGAR, SALT", new_ingredients="SUGAR")]


def test_score_counts_false_alarms_misses_and_unsure():
    s = evaluate.score(ROWS, {"1-2": "real", "2-2": "real", "3-2": "not_real"})
    assert (s["right"], s["missed"], s["false_alarm"]) == (1, ["2-2"], ["3-2"])
    s = evaluate.score(ROWS, {"1-2": "unsure"})
    assert (s["unsure"], s["unlabeled"]) == (1, 2)


def test_sample_is_never_overwritten(tmp_path):
    sample.write(ROWS, tmp_path / "s.csv")
    with pytest.raises(FileExistsError):
        sample.write(ROWS, tmp_path / "s.csv")


def test_draw_is_repeatable_and_split_in_half(spark):
    changes = spark.createDataFrame([(str(b), 2, "A", "B") for b in range(50)],
                                    "barcode string, version long, old_ingredients string, new_ingredients string")
    products = spark.createDataFrame([(str(b), "Bar", None, "Acme") for b in range(50)],
                                     "barcode string, product_name string, brand_name string, brand_owner string")
    a, b = sample.draw(changes, products, 10), sample.draw(changes.repartition(7), products, 10)
    assert a == b and len({r["id"] for r in a}) == 10
    assert [r["split"] for r in a].count("test") == 5 and a[0]["brand"] == "Acme"


def test_final_draw_leaves_out_seen_products(spark):
    changes = spark.createDataFrame([(str(b), 2, "A", "B") for b in range(20)],
                                    "barcode string, version long, old_ingredients string, new_ingredients string")
    products = spark.createDataFrame([(str(b), "Bar", None, "Acme") for b in range(20)],
                                     "barcode string, product_name string, brand_name string, brand_owner string")
    rows = sample.draw(changes, products, 20, "x", {str(b) for b in range(15)}, "final")
    assert {r["id"] for r in rows} == {f"{b}-2" for b in range(15, 20)}
    assert {r["split"] for r in rows} == {"final"}


def test_page_saves_labels_hides_split_and_rejects_bad_input(tmp_path):
    sample.write(ROWS, tmp_path / "s.csv")
    labels = tmp_path / "l.csv"
    server = HTTPServer(("127.0.0.1", 0), make_handler(tmp_path / "s.csv", labels))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_port}"

    def post(body, kind="application/json"):
        req = urllib.request.Request(base + "/label", json.dumps(body).encode(), {"Content-Type": kind})
        try:
            return urllib.request.urlopen(req).status
        except urllib.error.HTTPError as e:
            return e.code

    try:
        assert all("split" not in i for i in json.load(urllib.request.urlopen(base + "/items"))["items"])
        assert post({"id": "1-2", "label": "real"}) == 200
        assert post({"id": "1-2", "label": "not_real"}) == 200      # changed their mind
        assert post({"id": "nope", "label": "real"}) == 400
        assert post({"id": "1-2", "label": "maybe"}) == 400
        assert post({"id": "1-2", "label": "real"}, "text/plain") == 404
    finally:
        server.shutdown()
    assert evaluate.read_labels(labels) == {"1-2": "not_real"}


def test_final_labels_follow_the_order_of_authority():
    human = {"a": "real", "b": "unsure", "c": "not_real"}
    ai = {"a": "not_real", "b": "real", "c": "not_real", "d": "real"}
    rows = combine(["a", "b", "c", "d"], human, ai, {3: ("real", "why")})
    assert [(r["label"], r["source"]) for r in rows] == [("real", "human"), ("real", "ai"), ("real", "settled"), ("real", "ai")]
