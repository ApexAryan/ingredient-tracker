"""Recall check: python -m ingredient_tracker.recalls <output folder> [<folder with the last result> [reports]]

Reads FDA's food recalls and finds the products they name. Needs only Python.

FDA publishes recalls twice. An alert comes out within days, usually without a barcode. The weekly report often
comes a month or more later, but has lot codes, a risk level and often barcodes. Both are read.

FDA's website, which has the alerts, turns GitHub's servers away as possible abuse. That is respected: with "reports", only
the weekly reports are read, from openFDA, which is meant for programs, and the alerts are the ones in the last result.
GitHub does that every day. The full check runs on a person's own computer.

A product counts as recalled only when its barcode is in the notice. Matching by name was right too seldom
(labels/recalls/README.md), so for the rest the site shows open alerts from the same brand.

Meat, poultry and egg products are recalled by USDA, whose site refuses programs, so those are not covered.

status.json   products and brands with a recall, the details of those recalls, and when each source was last read
recalls.json  every recall since SINCE, for the Recalls page
alerts.json   the alerts and the barcodes on their pages, for the next run
"""
import gzip
import html
import http.client
import json
import re
import sys
import time
import urllib.error
import urllib.request
import zlib
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

SINCE = date(2024, 1, 1)
AGENT = "ingredient-tracker/1.0"
REPORTS = "https://api.fda.gov/food/enforcement.json?search=report_date:[{}+TO+{}]&sort=report_date:desc&limit=1000&skip={}"
FDA = "https://www.fda.gov"
TABLE = f"{FDA}/safety/recalls-market-withdrawals-safety-alerts"
ALERTS = f"{FDA}/datatables-json/recalls-market-withdrawals.json"
REPORT_PAGE = "https://www.accessdata.fda.gov/scripts/ires/?Event={}"
CATALOG = "https://apexaryan.github.io/ingredient-tracker/data/catalog.txt.gz"  # barcode and brand of every product
PAUSE = 30        # seconds between FDA pages, as its robots.txt asks
READ_PAGES = 120  # days: older alerts are in the weekly reports by now, which have better details
MOST_PAGES = 100  # in one run
OLD = 365         # days after which an alert with no weekly report counts as past
SAME = 45         # days between an alert and the start of the recall in the report for the two to be the same

clean = lambda text: " ".join(html.unescape(re.sub(r"<[^>]+>", " ", str(text or ""))).split())


def fetch_bytes(url: str) -> bytes:
    """The whole answer. A connection that is cut off is tried again; a refusal is not."""
    request = urllib.request.Request(url, headers={"User-Agent": AGENT})
    for wait in (5, 20, 60, None):
        try:
            with urllib.request.urlopen(request, timeout=90) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code in (401, 403, 404, 429) or wait is None:
                raise
        except (OSError, http.client.HTTPException):
            if wait is None:
                raise
        time.sleep(wait)


def fetch(url: str) -> str:
    return fetch_bytes(url).decode("utf-8", "replace")


def product_list(ours: Path = Path("site/data/catalog.txt.gz"), kept: Path = Path("data/catalog.txt.gz")) -> list[str]:
    """Barcode and brand of every product: from this copy of the site, else the live site, else the last one downloaded."""
    unpack = lambda packed: gzip.decompress(packed).decode("utf-8").splitlines()
    if ours.exists():
        return unpack(ours.read_bytes())
    try:
        packed = fetch_bytes(CATALOG)
        lines = unpack(packed)
    except (OSError, EOFError, zlib.error, http.client.HTTPException) as e:
        if not kept.exists():
            raise
        print(f"The product list didn't download ({e}), so the last one is used.")
        return unpack(kept.read_bytes())
    kept.parent.mkdir(parents=True, exist_ok=True)
    kept.write_bytes(packed)
    return lines


# Barcodes

def check_digit(first: str) -> str:
    """The last digit of a barcode, from the ones before it."""
    return str(-sum(int(c) * (3 if i % 2 == 0 else 1) for i, c in enumerate(reversed(first))) % 10)


NUMBER = re.compile(r"(?<![\dA-Za-z-])\d(?:[ -]{0,2}\d){9,13}(?![\dA-Za-z]|-\d)")
SAYS_UPC = re.compile(r"\b(?:UPC|GTIN|EAN|BAR ?CODE)S?\b", re.I)
PHONE = re.compile(r"(?:1[ -]?)?\(?\d{3}\)?[ -]\d{3}[ -]\d{4}")


def barcodes(text: str) -> set[str]:
    """Every barcode in a notice, without leading zeros.

    A number counts only when its last digit checks out. That rules out phone numbers and most lot codes. The last
    digit, and a zero in front, are often left off, so 10 or 11 digits are accepted right after the word UPC. A case
    code gives the item in it."""
    found = set()
    for m in NUMBER.finditer(text):
        digits = re.sub(r"\D", "", m[0])
        if len(digits) < 12:
            if SAYS_UPC.search(text[max(0, m.start() - 40):m.start()]) and not PHONE.fullmatch(m[0]):
                found.add((digits + check_digit(digits)).lstrip("0"))
                if digits[-1] == check_digit(digits[:-1]):  # it may be complete, with only the zeros missing
                    found.add(digits.lstrip("0"))
        elif digits[-1] == check_digit(digits[:-1]):
            if len(digits) == 14 and digits[0] != "0":
                digits = digits[1:13] + check_digit(digits[1:13])
            found.add(digits.lstrip("0"))
    return found - {""}


# Our products

plain = lambda text: re.sub(r"[^A-Z0-9%&]+", " ", (text or "").upper().replace("'", "").replace("’", "")).strip()  # as brandKey in site/recalls.js


NOT_BRANDS = {"", "MORE", "NO BRAND", "NONE", "UNBRANDED", "VARIOUS", "MULTIPLE", "GENERIC", "OTHER", "N A"}  # words FDA also uses in its brand column


class Catalog:
    def __init__(self, lines):
        rows = [line.split("\t") for line in lines]
        self.codes, self.brands = {code for code, _ in rows}, {plain(brand) for _, brand in rows} - NOT_BRANDS

    def known(self, name: str) -> list[str]:
        name = plain(name)
        short = re.sub(r"(?: (?:INC|LLC|CO|CORP|CORPORATION|COMPANY|BRAND|FOODS))+$", "", name)
        return [n for n in (name, short) if len(n) > 1 and n in self.brands][:1]

    def branded(self, listed: str) -> list[str]:
        """Our brands among the ones an alert lists. Only whole entries count, so "Clover Farms" is not Clover."""
        found = []
        for part in re.split(r"[,;/|]", listed):  # "Bowl & Basket" is one brand, "Kroger and Meijer" are two
            found += self.known(part) or [b for bit in re.split(r"\band\b|&", part) for b in self.known(bit)]
        return list(dict.fromkeys(found))


# FDA's two sources

def reports(today: date) -> list[dict]:
    out, skip = [], 0
    while True:
        page = json.loads(fetch(REPORTS.format(SINCE.strftime("%Y%m%d"), today.strftime("%Y%m%d"), skip)))
        out += page["results"]
        skip += 1000
        if skip >= page["meta"]["results"]["total"]:
            return out


iso = lambda text: datetime.strptime(text, "%Y%m%d").date().isoformat()


def from_report(r: dict) -> dict:
    return {"id": r["recall_number"], "event": r["event_id"], "date": iso(r["recall_initiation_date"]), "reported": iso(r["report_date"]),
            "company": clean(r["recalling_firm"]), "product": clean(r["product_description"]), "reason": clean(r["reason_for_recall"]),
            "level": {"Class I": 1, "Class II": 2, "Class III": 3}.get(r["classification"]), "open": r["status"] == "Ongoing",
            "lots": clean(f"{r.get('code_info') or ''} {r.get('more_code_info') or ''}"), "where": clean(r["distribution_pattern"]),
            "url": REPORT_PAGE.format(r["event_id"])}


ROW = re.compile(r"<tr[^>]*>(.*?)</tr>", re.S)
CELL = re.compile(r"<td[^>]*>(.*?)</td>", re.S)


def table_alerts(page: str) -> list[dict]:
    """The newest alerts from the table on FDA's page. The full file runs about a day behind it."""
    out = []
    for cells in (CELL.findall(row) for row in ROW.findall(page)):
        link = re.search(r'href="([^"]+)"', cells[1]) if len(cells) >= 6 else None
        if link:
            out.append({"path": html.unescape(link[1]), "field_change_date_2": clean(cells[0]), "field_brand_name": cells[1],
                        "field_product_description": cells[2], "field_regulated_product_field": cells[3],
                        "field_recall_reason_description": cells[4], "field_company_name": cells[5]})
    if not out:
        raise ValueError("FDA's alert table could not be read")
    return out


def from_alert(a: dict) -> dict:
    day = datetime.strptime(clean(a["field_change_date_2"]), "%m/%d/%Y").date().isoformat()
    path = a["path"].removeprefix(FDA)
    return {"id": path.rstrip("/").rsplit("/", 1)[1], "date": day, "reported": day, "company": clean(a["field_company_name"]),
            "brand": clean(a["field_brand_name"]), "product": clean(a["field_product_description"]),
            "reason": clean(a["field_recall_reason_description"]), "level": None, "open": True, "url": FDA + path}


FIELDS = ("path", "field_change_date_2", "field_brand_name", "field_product_description", "field_regulated_product_field",
          "field_recall_reason_description", "field_company_name")


def is_food(alert: dict) -> bool:
    kinds = clean(alert["field_regulated_product_field"])
    return "Food & Beverages" in kinds and "Animal" not in kinds


def keep_older(now: list[dict], before: list[dict], today: date) -> list[dict]:
    """Each January FDA drops alerts from earlier years from its list. The ones already read are kept.
    A missing alert from the last year is left out, because FDA may have taken it back."""
    listed = {a["path"] for a in now}
    old = lambda a: (today - datetime.strptime(a["field_change_date_2"], "%m/%d/%Y").date()).days > OLD
    return now + [a for a in before if a["path"] not in listed and old(a)]


def announcement(page: str) -> str:
    """The text of an alert between its heading and the company's contact details, without FDA's own phone numbers."""
    start = page.find("Company Announcement</h2>")
    text = page[start if start >= 0 else page.find("Company Announcement Date"):]
    return clean(text.split("Company Contact Information")[0].split("Content current as of")[0])


def read_pages(alerts: list[dict], seen: dict[str, list[str]]) -> dict[str, list[str]]:
    """The barcodes on the alerts' own pages. A page is read once: seen holds the earlier ones."""
    out = {a["id"]: seen[a["id"]] for a in alerts if a["id"] in seen}
    for a in [a for a in alerts if a["id"] not in seen][:MOST_PAGES]:
        time.sleep(PAUSE)
        try:
            out[a["id"]] = sorted(barcodes(announcement(fetch(a["url"]))))
        except urllib.error.HTTPError as e:
            print(f"could not read {a['url']}: {e.code}", flush=True)
            if e.code in (401, 403, 429) or "abuse-detection" in str(e.filename):
                break  # asked to stop
        except OSError as e:
            print(f"could not read {a['url']}: {e}", flush=True)
    return out


# Putting them together

company_key = lambda r: " ".join(plain(r["company"]).split()[:2])
days = lambda a, b: abs((date.fromisoformat(a) - date.fromisoformat(b)).days)


def merge(found: list[dict], alerts: list[dict]) -> list[dict]:
    """All recalls, newest first. An alert that also has a weekly report gives it its brand and link, and is then dropped."""
    by_company = defaultdict(list)
    for r in found:
        by_company[company_key(r)].append(r)
    kept = []
    for a in alerts:
        same = [r for r in by_company[company_key(a)] if days(r["date"], a["date"]) <= SAME]
        for r in same:
            r |= {"url": a["url"], "brand": a["brand"]}
        # The report may cover only some of the alert's products, so its barcodes are kept with the first one.
        if not same:
            kept.append(a)
        elif a["codes"]:
            same[0]["codes"] = sorted({*same[0]["codes"], *a["codes"]})
    return sorted(found + kept, key=lambda r: (r["date"], r["id"]), reverse=True)


def match(recalls: list[dict], catalog: Catalog) -> tuple[dict[str, list[int]], dict[str, list[int]]]:
    """Which recalls name each product, by barcode, and which open ones without one of our barcodes name each brand."""
    products, brands = defaultdict(list), defaultdict(list)
    for i, r in enumerate(recalls):
        ours = [c for c in r["codes"] if c in catalog.codes]
        for code in ours:
            products[code].append(i)
        if r["open"] and not ours:
            listed = catalog.branded(r.get("brand", ""))
            # An alert may list ten store brands while each of its reports covers one of them.
            for brand in [b for b in listed if f" {b} " in f" {plain(r['product'])} "] or listed:
                brands[brand].append(i)
    return products, brands


def shorten(text: str, most: int) -> str:
    return text if len(text) <= most else text[:most].rsplit(" ", 1)[0] + "…"


def build(raw_reports: list[dict], raw_alerts: list[dict], catalog: Catalog, seen: dict, today: date, read=read_pages) -> tuple[dict, dict]:
    found = [from_report(r) for r in raw_reports]
    for r in found:
        r["codes"] = sorted(barcodes(f"{r['product']} {r['lots']}"))
    alerts = list({a["id"]: a for a in map(from_alert, filter(is_food, raw_alerts)) if a["date"] >= SINCE.isoformat()}.values())
    recent = (today - timedelta(days=READ_PAGES)).isoformat()
    for a in alerts:
        a["open"] = days(a["date"], today.isoformat()) <= OLD
    pages = read(sorted((a for a in alerts if a["date"] >= recent), key=lambda a: a["date"], reverse=True), seen)
    for a in alerts:
        a["codes"] = pages.get(a["id"], [])
    recalls = merge(found, alerts)
    products, brands = match(recalls, catalog)
    used = sorted({i for hits in (*products.values(), *brands.values()) for i in hits})
    place = {i: k for k, i in enumerate(used)}
    detail = lambda r: {k: v for k, v in {
        "id": r["id"], "date": r["date"], "company": r["company"], "brand": r.get("brand"), "product": shorten(r["product"], 300),
        "reason": shorten(r["reason"], 300), "level": r["level"], "open": r["open"], "lots": shorten(r.get("lots", ""), 400),
        "where": shorten(r.get("where", ""), 160), "url": r["url"]}.items() if v not in (None, "")}
    named = defaultdict(list)
    for code, hits in products.items():
        for i in hits:
            named[i].append(code)
    now = datetime.now(timezone.utc).isoformat(timespec="minutes")
    status = {"checked": now, "since": SINCE.isoformat(), "newest": recalls[0]["reported"] if recalls else None,
              "recalls": [detail(recalls[i]) for i in used], "products": {c: [place[i] for i in hits] for c, hits in sorted(products.items())},
              "brands": {b: [place[i] for i in hits] for b, hits in sorted(brands.items())}}
    full = {"checked": now, "pages": pages, "recalls": [
        [r["date"], shorten(r.get("brand") or r["company"], 60), shorten(r["product"], 160), shorten(r["reason"], 160), r["level"], int(r["open"]), r["url"], named[i]]
        for i, r in enumerate(recalls)]}
    return status, full


def main(out: Path, last: Path | None = None, only_reports: bool = False) -> None:
    today = datetime.now(timezone.utc).date()
    catalog = Catalog(product_list())
    before = last and last / "alerts.json"
    kept = json.loads(before.read_text(encoding="utf-8")) if before and before.exists() else {"pages": {}}
    # Any failure here stops the run, so the last good result stays in place and its date shows its age.
    if only_reports:
        alerts, read = kept["alerts"], lambda _, seen: seen
    else:
        older = json.loads(fetch(ALERTS))
        time.sleep(PAUSE)
        newest = {a["path"].removeprefix(FDA): a for a in [*older, *table_alerts(fetch(TABLE))]}
        alerts, read = keep_older([{k: a[k] for k in FIELDS} for a in newest.values() if is_food(a)], kept.get("alerts", []), today), read_pages
        kept["checked"] = datetime.now(timezone.utc).isoformat(timespec="minutes")
    found = reports(today)
    if len(alerts) < 300 or len(found) < 3000:
        raise ValueError(f"only {len(alerts)} alerts and {len(found)} reports, so something is missing")
    status, full = build(found, alerts, catalog, kept["pages"], today, read)
    kept |= {"pages": full.pop("pages"), "alerts": alerts}
    status["alerts"] = full["alerts"] = kept["checked"]
    out.mkdir(parents=True, exist_ok=True)
    for name, data in (("status.json", status), ("recalls.json", full), ("alerts.json", kept)):
        (out / name).write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"{len(full['recalls']):,} recalls, newest {status['newest']}. {len(status['products']):,} products named by barcode, "
          f"{len(status['brands']):,} brands with an open alert. Alerts read {kept['checked']}.")


if __name__ == "__main__":
    if len(sys.argv) not in (2, 3, 4) or sys.argv[3:] not in ([], ["reports"]):
        sys.exit(__doc__)
    main(*map(Path, sys.argv[1:3]), only_reports=len(sys.argv) == 4)
