import pytest

from ingredient_tracker import photos

GOOD = photos.HOST + "001/600/019/6131/front_en.55.200.jpg"


def test_folders_match_open_food_facts():
    assert photos.folder("16000196131") == "001/600/019/6131" and photos.folder("3017620422003") == "301/762/042/2003"


@pytest.mark.parametrize("url, found", [
    (GOOD, "front_en.55"), (GOOD.replace("front_en", "front_pt-br"), None), (GOOD.replace("6131/", "6132/"), None),
    (GOOD.replace("https://images", "https://evil"), None), ("", None), (None, None)])
def test_only_a_front_photo_of_that_barcode_counts(url, found):
    assert photos.photo_name("16000196131", url) == found


def test_reading_the_list():
    rows = ["code\tproduct_name\timage_small_url", f"0016000196131\tCheerios \"big\"\t{GOOD}", f"0016000196139\tNot ours\t{GOOD}", "0016000196131"]
    assert photos.read_list(rows, {"16000196131"}) == {"16000196131": ["front_en.55", 'Cheerios "big"']}


def test_a_smartlabel_page():
    assert photos.photo_of("https://a.com/x/index.html", '<meta property="og:image" content="images/1.jpg">') == "https://a.com/x/images/1.jpg"
    assert photos.photo_of("https://a.com/", "<p>none</p>") is None


def test_open_food_facts_comes_first(monkeypatch, tmp_path):
    monkeypatch.setattr(photos, "OPEN", tmp_path / "o.json"); monkeypatch.setattr(photos, "SMART", tmp_path / "s.jsonl")
    (tmp_path / "s.jsonl").write_text('{"barcode": "100000000001", "photo": "https://a/1.jpg"}\n{"barcode": "2", "photo": "https://a/2.jpg"}\n{"barcode": "3", "photo": null}\n{"barcode": "4", "photo": "http://a/4.jpg"}\n')
    assert photos.load({}) == {"100000000001": "https://a/1.jpg", "2": "https://a/2.jpg"}
    (tmp_path / "o.json").write_text('{"100000000001": ["front_en.5", "One"]}')
    assert photos.load({}) == {"100000000001": "front_en.5", "2": "https://a/2.jpg"}


def test_a_short_barcode_needs_a_matching_name(monkeypatch, tmp_path):
    monkeypatch.setattr(photos, "OPEN", tmp_path / "o.json"); monkeypatch.setattr(photos, "SMART", tmp_path / "none")
    (tmp_path / "o.json").write_text('{"1072739": ["front_en.4", "Yogur sabores"], "3424005": ["front_en.5", "milk chocolates"], "100000000001": ["front_en.6", "Autre"]}')
    names = {"1072739": "Jolly Rancher, Hard Candy", "3424005": "Milk Chocolate Bar", "100000000001": "Other"}
    assert photos.load(names) == {"3424005": "front_en.5", "100000000001": "front_en.6"}


def test_names_alike():
    assert photos.alike("Chocolate Truffles", "truffle") and not photos.alike("Natural Flavored Soda", "Naturally flavored chips")
    assert not photos.alike(None, "Soda") and not photos.alike("", "")
