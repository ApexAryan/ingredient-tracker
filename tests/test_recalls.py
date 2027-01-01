import json
from datetime import date

import pytest

from ingredient_tracker import recalls as r

TODAY = date(2026, 12, 31)
CATALOG = r.Catalog(["813104021679\tBrad's", "7874211226" + r.check_digit("7874211226") + "\tGreat Value", "111\tClover", "222\tBowl & Basket", "333\tMeijer", "444\tAmy's"])


def report(**more):
    return {"recall_number": "H-1", "event_id": "9", "recall_initiation_date": "20261013", "report_date": "20261118", "recalling_firm": "Snack Right Super Foods, Inc.",
            "product_description": "Brad's Crunchy Kale, 2 oz bags with UPC 813104021679.", "reason_for_recall": "Thallium", "classification": "Class II",
            "status": "Ongoing", "code_info": "Lots 33525-1", "distribution_pattern": "IL"} | more


def alert(**more):
    return {"path": "/safety/x/amys-wrap", "field_change_date_2": "12/16/2026", "field_brand_name": '<a href="/safety/x/amys-wrap">Amy’s</a>',
            "field_product_description": "Breakfast Tofu Scramble Wrap", "field_recall_reason_description": "Milk &amp; egg", "field_company_name": "Amy’s Kitchen",
            "field_regulated_product_field": "Food &amp; Beverages"} | more


def build(reports=(), alerts=(), pages=None):
    return r.build(list(reports), list(alerts), CATALOG, {}, TODAY, read=lambda found, seen: pages or {})


@pytest.mark.parametrize("text, found", [
    ("UPC 813104021679.", {"813104021679"}), ("UPC 8 13104 02167 9", {"813104021679"}), ("0-813104-021679", {"813104021679"}),
    ("813104021678", set()),                                         # the last digit is wrong
    ("GTIN 00813104021679", {"813104021679"}), ("case 10813104021676", {"813104021679"}),
    ("UPC 81310402167", {"813104021679"}),                           # without the last digit
    ("UPC 78742-11226", {"7874211226" + r.check_digit("7874211226")}),  # nor the zero in front
    ("Call 1-888-463-6332 or 800-555-1234", set()), ("UPC questions? 1-888-463-6332", set()), ("Lot 81310402167", set())])
def test_barcodes(text, found):
    assert r.barcodes(text) == found


def test_check_digit():
    assert r.check_digit("81310402167") == "9" and r.check_digit("03600029145") == "2"


@pytest.mark.parametrize("listed, brands", [
    ("Clover Farms", []), ("Clover, Amy’s", ["CLOVER", "AMYS"]), ("Bowl & Basket", ["BOWL & BASKET"]), ("Amy's and Meijer", ["AMYS", "MEIJER"]),
    ("Frederick’s by Meijer", []), ("Clover Foods, Inc.", ["CLOVER"])])
def test_brands_have_to_match_in_full(listed, brands):
    assert CATALOG.branded(listed) == brands


def test_a_product_is_recalled_only_by_its_barcode():
    status, full = build([report()], [alert()])
    assert status["products"] == {"813104021679": [1]} and status["brands"] == {"AMYS": [0]}
    assert status["recalls"][1]["reason"] == "Thallium" and status["recalls"][1]["level"] == 2 and status["recalls"][0]["reason"] == "Milk & egg"
    assert [x[0] for x in full["recalls"]] == ["2026-12-16", "2026-10-13"] and full["recalls"][1][-1] == ["813104021679"]


def test_a_report_is_only_tied_to_the_brand_it_names():
    many = alert(path="/x/bread", field_change_date_2="10/14/2026", field_brand_name="Great Value, Amy’s, Meijer", field_company_name="Snack Right Super Foods")
    assert build([report(product_description="Meijer white bread")], [many])[0]["brands"] == {"MEIJER": [0]}
    assert set(build([report(product_description="White bread")], [many])[0]["brands"]) == {"GREAT VALUE", "AMYS", "MEIJER"}


def test_an_alert_and_its_report_are_one_recall():
    link = "/safety/x/brads"
    status, full = build([report()], [alert(path=link, field_change_date_2="10/14/2026", field_brand_name="Brad’s", field_company_name="Snack Right Super Foods")])
    assert len(full["recalls"]) == 1 and status["recalls"][0]["url"].endswith(link) and status["recalls"][0]["brand"] == "Brad’s" and not status["brands"]


def test_a_barcode_on_the_alerts_page_ties_it_to_the_product():
    status, _ = build([], [alert()], {"amys-wrap": ["444"]})
    assert status["products"] == {"444": [0]} and not status["brands"]


@pytest.mark.parametrize("state, open_", [("Ongoing", True), ("Completed", False), ("Terminated", False)])
def test_a_finished_recall_is_past(state, open_):
    assert build([report(status=state)])[0]["recalls"][0]["open"] is open_


def test_an_old_alert_without_a_report_is_past():
    status, full = build([], [alert(field_change_date_2="06/01/2025")])
    assert not status["brands"] and full["recalls"][0][5] == 0


def test_pet_food_and_drugs_are_left_out():
    assert build([], [alert(field_regulated_product_field="Animal &amp; Veterinary, Food &amp; Beverages"), alert(field_regulated_product_field="Drugs")])[1]["recalls"] == []


def test_older_alerts_stay_when_fda_drops_them():
    now, last_year, recent = alert(path="a"), alert(path="b", field_change_date_2="06/01/2024"), alert(path="c", field_change_date_2="11/01/2026")
    assert [a["path"] for a in r.keep_older([now], [now, last_year, recent], TODAY)] == ["a", "b"]


def test_fdas_table():
    cells = ["<time>12/30/2026</time>", '<a href="/safety/x/cheese">Point Reyes</a>', "Soft Cheese", "Food &amp; Beverages", "Listeria", "Giacomini", "", ""]
    page = "<table><tr><th>Date</th></tr><tr>" + "".join(f'<td class="a">{c}</td>' for c in cells) + "</tr></table>"
    found = r.from_alert(r.table_alerts(page)[0])
    assert (found["id"], found["date"], found["brand"], found["product"]) == ("cheese", "2026-12-30", "Point Reyes", "Soft Cheese")
    with pytest.raises(ValueError):
        r.table_alerts("<p>Access denied</p>")


def test_a_page_is_read_once_and_a_refusal_stops(monkeypatch):
    asked = []

    def fetch(url):
        asked.append(url)
        if url == "c":
            raise r.urllib.error.HTTPError(url, 403, "no", None, None)
        return "Company Announcement</h2> UPC 813104021679 Company Contact Information 1-800"

    monkeypatch.setattr(r, "fetch", fetch)
    monkeypatch.setattr(r.time, "sleep", lambda s: None)
    pages = r.read_pages([{"id": i, "url": i} for i in "abcd"], {"a": []})
    assert asked == ["b", "c"] and pages == {"a": [], "b": ["813104021679"]}


def test_a_failed_download_keeps_the_last_result(monkeypatch, tmp_path):
    (tmp_path / "status.json").write_text("last good result")
    monkeypatch.setattr(r, "fetch", lambda url: "[]")
    monkeypatch.setattr(r.time, "sleep", lambda s: None)
    monkeypatch.setattr(r, "CATALOG", (tmp_path / "status.json").as_uri())
    with pytest.raises(Exception):
        r.main(tmp_path)
    assert (tmp_path / "status.json").read_text() == "last good result"


def test_a_cut_off_download_is_tried_again(monkeypatch):
    class Answer:
        def __init__(self, read): self.read = read
        def __enter__(self): return self
        def __exit__(self, *_): pass

    def cut(error):
        def read(): raise error
        return read

    waits = []
    monkeypatch.setattr(r.time, "sleep", waits.append)
    answers = [Answer(cut(ConnectionResetError(54, "reset"))), Answer(cut(r.http.client.IncompleteRead(b"half"))), Answer(lambda: b"whole")]
    monkeypatch.setattr(r.urllib.request, "urlopen", lambda *_, **__: answers.pop(0))
    assert r.fetch("https://x") == "whole" and waits == [5, 20]
    answers[:] = [Answer(cut(ConnectionResetError(54, "reset")))] * 4
    with pytest.raises(ConnectionResetError):
        r.fetch("https://x")
    assert answers == []


def test_the_last_product_list_is_used_when_the_download_fails(monkeypatch, tmp_path):
    kept, ours = tmp_path / "data" / "kept.gz", tmp_path / "ours.gz"
    monkeypatch.setattr(r, "fetch_bytes", lambda url: r.gzip.compress(b"1\tA\n2\tB"))
    assert r.product_list(ours, kept) == ["1\tA", "2\tB"]

    def broken(url): raise ConnectionResetError(54, "reset")
    for bad in (broken, lambda url: r.gzip.compress(b"3\tC")[:-9], lambda url: b"<html>"):
        monkeypatch.setattr(r, "fetch_bytes", bad)
        assert r.product_list(ours, kept) == ["1\tA", "2\tB"]
    kept.unlink()
    monkeypatch.setattr(r, "fetch_bytes", broken)
    with pytest.raises(ConnectionResetError):
        r.product_list(ours, kept)


def test_reports_only_never_asks_fdas_website(monkeypatch, tmp_path):
    """GitHub is refused there, so the alerts and their barcodes come from the last result."""
    asked = []
    alert = {"path": "/safety/x/kale", "field_change_date_2": "12/20/2026", "field_brand_name": "Brad's", "field_company_name": "Brad's",
             "field_product_description": "Kale", "field_regulated_product_field": "Food & Beverages", "field_recall_reason_description": "Thallium"}
    last = {"checked": "2026-12-21T00:00+00:00", "pages": {"kale": ["813104021679"]}, "alerts": [alert] * 300}
    (tmp_path / "alerts.json").write_text(json.dumps(last))
    (tmp_path / "catalog").write_bytes(r.gzip.compress(b"813104021679\tBrad's"))
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(r, "CATALOG", (tmp_path / "catalog").as_uri())
    monkeypatch.setattr(r, "fetch", lambda url: asked.append(url))
    monkeypatch.setattr(r, "reports", lambda today: [{}] * 3000)
    monkeypatch.setattr(r, "from_report", lambda _: {"id": "r", "date": "2024-02-01", "reported": "2024-02-08", "company": "Other", "product": "", "reason": "", "level": 1, "open": False, "lots": "", "url": ""})
    r.main(tmp_path / "out", tmp_path, only_reports=True)
    status, alerts = (json.loads((tmp_path / "out" / f).read_text()) for f in ("status.json", "alerts.json"))
    assert asked == [] and alerts == last and status["alerts"] == last["checked"] < status["checked"]
    assert [status["recalls"][i]["reason"] for i in status["products"]["813104021679"]] == ["Thallium"]
