import json

import pytest

from ingredient_tracker import releases

KNOWN = ["2026-04-30", "2026-10-29"]


def page(*dates):
    return "".join(f'<a href="/fdc-datasets/FoodData_Central_branded_food_csv_{d}.zip">' for d in dates)


def test_only_newer_releases_are_added():
    html = page("2019-12-17", "2026-10-29", "2027-10-28", "2027-04-29", "2027-04-29")
    assert releases.add_new(html, KNOWN) == [*KNOWN, "2027-04-29", "2027-10-28"]


def test_nothing_new():
    assert releases.add_new(page("2026-04-30", "2026-10-29"), KNOWN) == KNOWN


def test_a_changed_page_fails_loudly():
    with pytest.raises(ValueError, match="no releases found"):
        releases.add_new("<html>Under maintenance</html>", KNOWN)


def test_a_release_stays_unfinished_until_a_run_completes(tmp_path, monkeypatch):
    html = tmp_path / "page.html"
    html.write_text(page(*KNOWN, "2027-04-29"))
    monkeypatch.setattr(releases, "PAGE", html.as_uri())
    monkeypatch.setattr(releases, "TO_LOAD", tmp_path / "releases.json")
    monkeypatch.setattr(releases, "FINISHED", tmp_path / "finished.json")

    assert releases.check()
    assert releases.check()  # the first run failed, so it is still waiting
    releases.finish()
    assert not releases.check()
    assert json.loads((tmp_path / "finished.json").read_text()) == [*KNOWN, "2027-04-29"]
