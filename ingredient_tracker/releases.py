"""Which USDA releases to load, and which ones the pipeline has finished.

data/releases.json  releases to load, starting from config.RELEASES
data/finished.json  releases included in the last run that completed every step
"""
import json
import re
import urllib.request

from .config import DATA, RELEASES

PAGE = "https://fdc.nal.usda.gov/download-datasets"
LINK = re.compile(r"FoodData_Central_branded_food_csv_(\d{4}-\d{2}-\d{2})\.zip")
TO_LOAD, FINISHED = DATA / "releases.json", DATA / "finished.json"


def read(path) -> list[str]:
    return json.loads(path.read_text()) if path.exists() else []


def write(path, releases: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_suffix(".part")
    part.write_text(json.dumps(releases) + "\n")
    part.replace(path)


def to_load() -> list[str]:
    return read(TO_LOAD) or RELEASES


def add_new(page: str, known: list[str]) -> list[str]:
    """Known releases plus any newer ones on the page. Older ones are left alone:
    every release already contains the older records."""
    listed = set(LINK.findall(page))
    if not listed:
        raise ValueError(f"no releases found on {PAGE}: the page may have changed")
    return known + sorted(r for r in listed if r > max(known))


def check() -> bool:
    """Look for new releases. True when there is something the pipeline has not finished."""
    with urllib.request.urlopen(PAGE, timeout=60) as r:
        releases = add_new(r.read().decode("utf-8", "replace"), to_load())
    write(TO_LOAD, releases)
    return waiting()


def waiting() -> bool:
    return to_load() != read(FINISHED)


def finish() -> None:
    write(FINISHED, to_load())
