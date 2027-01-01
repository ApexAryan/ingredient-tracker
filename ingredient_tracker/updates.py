"""New USDA records between releases, from FoodData Central's API. Needs a free key in FDC_API_KEY.

USDA adds records every month but publishes the full files only about twice a year. Each check asks for everything published
since shortly before the newest record we have, and keeps the records we have not seen.

data/updates/<date>.json.gz   the new records of one check, as USDA sent them
data/updates/finished.json    the checks included in the last run that completed every step

The API only returns each product's newest record. A label that is replaced between two checks is missed until the
next full release, which has every version.

Run it with python3 -m ingredient_tracker.updates to only look. It exits with 99 when there is nothing new.
"""
import gzip
import http.client
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from .config import DATA
from . import releases
from .releases import read, to_load, write

API = "https://api.nal.usda.gov/fdc/v1/foods/search"
FOLDER = DATA / "updates"
NOTHING_NEW = 99  # exit code for "nothing to do"
OVERLAP = 45      # days to look back, for records that were added late
PER_PAGE = 200    # the most the API allows
MOST = 10_000     # the API stops counting here, so a longer period is asked for in parts
NAMES = {"fdc_id": "fdcId", "gtin_upc": "gtinUpc", "product_name": "description", "brand_owner": "brandOwner", "brand_name": "brandName",
         "ingredients": "ingredients", "package_weight": "packageWeight", "branded_food_category": "foodCategory", "data_source": "dataSource",
         "market_country": "marketCountry", "modified_date": "modifiedDate", "available_date": "publishedDate", "serving_size": "servingSize",
         "serving_size_unit": "servingSizeUnit", "household_serving_fulltext": "householdServingFullText",
         "preparation_state_code": "preparationStateCode"}


def key() -> str:
    return os.environ.get("FDC_API_KEY", "").strip()


def ask(**params) -> dict:
    """One page of results. The key goes in a header so it never shows up in a log."""
    request = urllib.request.Request(f"{API}?{urllib.parse.urlencode(params)}", headers={"X-Api-Key": key(), "User-Agent": "ingredient-tracker/1.0"})
    for wait in (5, 20, 60, None):
        try:
            with urllib.request.urlopen(request, timeout=120) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            if e.code in (400, 401, 403, 404, 429) or wait is None:
                raise
        except (OSError, http.client.HTTPException, json.JSONDecodeError):
            if wait is None:
                raise
        time.sleep(wait)


def published(start: date, end: date, ask=ask) -> list[dict]:
    """Every branded food published between two days, both included."""
    found, page = {}, 1
    while True:
        answer = ask(query="*", dataType="Branded", startDate=start.isoformat(), endDate=end.isoformat(),
                     pageSize=PER_PAGE, pageNumber=page, sortBy="fdcId", sortOrder="asc")
        total = answer["totalHits"]
        if total >= MOST:
            if start == end:
                raise ValueError(f"{total:,} records on {start}, more than the API can list")
            middle = start + (end - start) // 2
            return published(start, middle, ask) + published(middle + timedelta(days=1), end, ask)
        found |= {f["fdcId"]: f for f in answer["foods"]}
        if page * PER_PAGE >= total:
            break
        page += 1
    if len(found) != total:
        raise ValueError(f"the API says it has {total:,} records from {start} to {end} but sent {len(found):,}")
    return list(found.values())


def row(food: dict) -> dict:
    """One API record under the names the release files use. Everything is text, as in the files."""
    out = {ours: None if food.get(theirs) in (None, "") else str(food[theirs]) for ours, theirs in NAMES.items()}
    channels = [c for c in food.get("tradeChannels") or [] if c != "NO_TRADE_CHANNEL"]  # The files leave these blank.
    out["trade_channel"] = json.dumps(channels, separators=(",", ":")) if channels else None
    out["not_a_significant_source_of"] = None  # The API leaves it out. No record since 2024 uses it.
    return out


def amounts(food: dict) -> dict[int, float]:
    return {n["nutrientId"]: float(n["value"]) for n in food.get("foodNutrients", []) if n.get("value") is not None}


def checks(folder: Path = FOLDER) -> list[str]:
    """The days on which new records were saved, oldest first."""
    return sorted(p.name[:10] for p in folder.glob("*.json.gz") if re.fullmatch(r"\d{4}-\d\d-\d\d\.json\.gz", p.name))


def load(day: str, folder: Path = FOLDER) -> list[dict]:
    return json.loads(gzip.decompress((folder / f"{day}.json.gz").read_bytes()))


def waiting(folder: Path = FOLDER) -> list[str]:
    """Checks whose records are not part of a completed run yet."""
    done = read(folder / "finished.json")
    return [d for d in checks(folder) if d not in done]


def check(folder: Path = FOLDER, ask=ask, today: date | None = None) -> bool:
    """Save records we have not seen. True when there are some that no completed run includes."""
    today = today or datetime.now(timezone.utc).date()
    seen, newest = set(), max(to_load())
    for day in checks(folder):
        for food in load(day, folder):
            seen.add(food["fdcId"])
            newest = max(newest, food["publishedDate"])
    new = [f for f in published(date.fromisoformat(newest) - timedelta(days=OVERLAP), today, ask) if f["fdcId"] not in seen]
    if new:
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"{today}.json.gz"
        if path.exists():  # a second check on the same day
            new = load(str(today), folder) + new
        part = path.with_suffix(".part")
        part.write_bytes(gzip.compress(json.dumps(new, separators=(",", ":")).encode(), mtime=0))
        part.replace(path)
        finished = folder / "finished.json"
        write(finished, [d for d in read(finished) if d != str(today)])
    print(f"API: {len(new):,} new records" + (f", published up to {max(f['publishedDate'] for f in new)}" if new else ""))
    return bool(waiting(folder))


def finish(folder: Path = FOLDER) -> None:
    if checks(folder):
        write(folder / "finished.json", checks(folder))


def look() -> bool:
    """Check both sources. True when a run is needed."""
    release = releases.check()
    print(f"releases: {', '.join(to_load())}{' (new)' if release else ''}")
    if not key():
        print("API: skipped, because FDC_API_KEY is not set")
    new = check() if key() else bool(waiting())
    if not (release or new):
        print("nothing new to load")
    return release or new


if __name__ == "__main__":
    sys.exit(0 if look() else NOTHING_NEW)
