"""Newer labels from brands' SmartLabel pages, for products whose USDA record is old.

    python -m ingredient_tracker.smartlabel collect   # slow: about one request a second per site
    python -m ingredient_tracker.smartlabel compare   # each new label against USDA's newest one
    python -m ingredient_tracker.smartlabel refresh   # the same, after USDA's records changed and without the saved pages

SmartLabel's terms only allow this with written permission, so get your own before running "collect".
It obeys robots.txt, never retries a refusal, and can be stopped and started again.
"""
import json
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.request
import urllib.robotparser
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import quote, urljoin, urlsplit

import duckdb

from .config import DATA
from .parser import Comparison, compare, parse

FOLDER = DATA / "smartlabel"
INDEX, PAGES, CHANGES = FOLDER / "index.jsonl", FOLDER / "pages.jsonl", FOLDER / "changes.json"
SEARCH = "https://api.smartlabel.org/api/search?product=&perPage=500&page={}"
AGENT = "ingredient-tracker/1.0"
RECENT = date(2024, 1, 1)
PAUSE = 1.0  # seconds between requests to one site
GIVE_UP = 8  # failures in a row before a site is left alone

# The two page formats we can read. Other sites refused automated visits or need another method.
# Hormel is left out because its pages show today's date instead of the label's.
TWO_FILES = {"smartlabel.pepsico.info", "smartlabel.myproduct.info", "smartlabel.hersheys.com", "smartlabel.mondelez.info",
             "smartlabel-hv.scanbuy.com", "smartlabel1.fullcirclemarketbrand.com"}
ONE_FILE = {"smartlabel.syndigo.com", "smartlabel.foodclub.com", "smartlabel.fullcirclemarketbrand.com"}


class ListReader(HTMLParser):
    """Collect each ingredient with its depth. A nested <ul> holds the parts of the ingredient above it."""

    def __init__(self):
        super().__init__()
        self.depth, self.tag, self.items = 0, None, []

    def handle_starttag(self, tag, attrs):
        classes = (dict(attrs).get("class") or "").split()
        if tag == "ul":
            self.depth += 1
        # Headings such as "Contains 2% or less of" are a plain <span> with only the second class.
        elif {"list-title", "linked-list__text"} & set(classes) or (tag == "span" and "itemList-fontFix" in classes):
            self.tag = tag
            self.items.append([self.depth, ""])

    def handle_endtag(self, tag):
        if tag == "ul":
            self.depth -= 1
        if tag == self.tag:
            self.tag = None

    def handle_data(self, text):
        if self.tag:
            self.items[-1][1] += text


def read_list(html: str) -> str:
    """The page's nested list as one line of label text: "Rice (Water, Salt), Sugar"."""
    reader = ListReader()
    reader.feed(html)
    out, level = "", 1
    for depth, text in reader.items:
        text = " ".join(text.split()).strip(" ,;")
        if not text:
            continue
        if not out:
            out, depth = text, 1
        elif depth > level:
            depth = level + 1  # never open more than one bracket at a time
            out += f" ({text}"
        else:
            out += ")" * (level - depth) + f", {text}"
        level = depth
    return out + ")" * (level - 1)


def read_date(html: str) -> str | None:
    found = re.search(r"updated on\s*(\d{1,2}-[A-Za-z]{3}-\d{4})", html)
    return datetime.strptime(found[1], "%d-%b-%Y").date().isoformat() if found else None


def fetch(url: str) -> str:
    request = urllib.request.Request(quote(url, safe=":/?=&%"), headers={"User-Agent": AGENT})
    with urllib.request.urlopen(request, timeout=30) as r:
        return r.read(3_000_000).decode("utf-8", "replace")


def rules(host: str) -> urllib.robotparser.RobotFileParser | None:
    """The site's robots.txt. A missing file allows everything; any other failure means stay away."""
    robots = urllib.robotparser.RobotFileParser()
    try:
        robots.parse(fetch(f"https://{host}/robots.txt").splitlines())
    except urllib.error.HTTPError as e:
        if e.code != 404:
            return None
        robots.parse([])
    except OSError:
        return None
    return robots


def read_page(url: str, usda_date: str) -> dict:
    """A page's date and, only when it is newer than USDA's record and recent, its ingredient list."""
    html = fetch(url)
    page = {"date": read_date(html), "list": None}
    if not page["date"] or page["date"] < max(usda_date, RECENT.isoformat()):
        return page
    if urlsplit(url).hostname in TWO_FILES:
        product = re.search(r"getSection\('([0-9a-f-]{36})'", html) or re.search(
            r"(?<!images/)\b([0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12})\b", html)
        if product:
            time.sleep(PAUSE)
            page["list"] = fetch(urljoin(url, f"{product[1]}-ingredients.html"))
    else:
        start = html.find("data-name='ingredients'")
        if start >= 0:
            page["list"] = html[start:html.find("data-name='allergens'", start)]
    return page


def save_index() -> None:
    FOLDER.mkdir(parents=True, exist_ok=True)
    part, page, last = INDEX.with_suffix(".part"), 1, 1
    with part.open("w", encoding="utf-8") as out:
        while page <= last:
            data = json.loads(fetch(SEARCH.format(page)))["data"]
            last = data["last_page"]
            out.writelines(json.dumps(r) + "\n" for r in data["data"])
            page += 1
            time.sleep(PAUSE)
    part.rename(INDEX)


def read_lines(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f]


def short(barcode: str) -> str:
    return (barcode or "").lstrip("0")


def usda_products() -> dict:
    """Barcode without leading zeros -> (barcode, date of USDA's newest record, its ingredients, name)."""
    with duckdb.connect(str(DATA / "warehouse.duckdb"), read_only=True) as db:
        return {short(b): (b, str(d), text, name) for b, d, text, name in db.sql(
            "select barcode, last_verified, current_ingredients, product_name from dim_products").fetchall()}


def collect_site(host: str, todo: list, out) -> str:
    robots = rules(host)
    if robots is None:
        return f"{host}: no access"
    failed = saved = 0
    for barcode, url, usda_date in todo:
        if not robots.can_fetch(AGENT, url):
            continue
        time.sleep(PAUSE)
        try:
            page = read_page(url, usda_date)
        except urllib.error.HTTPError as e:
            if e.code in (401, 403, 429):
                return f"{host}: stopped, the site refused ({e.code}) after {saved:,} pages"
            page = {"date": None, "list": None, "error": e.code}
        except OSError as e:
            failed += 1
            if failed >= GIVE_UP:
                return f"{host}: stopped after {GIVE_UP} failures in a row ({e})"
            continue  # not saved, so the next run tries it again
        failed = 0
        saved += 1
        out.write(json.dumps({"barcode": barcode, "url": url, **page}) + "\n")
        out.flush()
    return f"{host}: {saved:,} pages"


def collect() -> None:
    if not INDEX.exists():
        save_index()
    ours, done = usda_products(), {p["url"] for p in read_lines(PAGES)}
    todo: dict[str, list] = {h: [] for h in sorted(TWO_FILES | ONE_FILE)}
    for r in read_lines(INDEX):
        host, key = urlsplit(r["url"] or "").hostname, short(r["upc"])
        if host in todo and key in ours and ours[key][1] < RECENT.isoformat() and r["url"] not in done:
            done.add(r["url"])
            todo[host].append((ours[key][0], r["url"], ours[key][1]))
    print(f"{sum(map(len, todo.values())):,} pages to read", flush=True)
    with PAGES.open("a", encoding="utf-8") as out, ThreadPoolExecutor(len(todo)) as pool:
        for message in pool.map(lambda h: collect_site(h, todo[h], out), todo):
            print(message, flush=True)


def newest(pages: list[dict]) -> dict[str, dict]:
    """The newest dated page with a readable list for each barcode."""
    best = {}
    for p in pages:
        if p["list"] and (text := read_list(p["list"])) and p["date"] > best.get(p["barcode"], {"date": ""})["date"]:
            best[p["barcode"]] = {**p, "text": text}
    return best


# Differences in how the two sources write a label, not in the food. The shared parser is locked to
# keep its measured score, so these are handled here. Names are as the parser returns them.
SAME = {
    "SODIUM POLYPHOSPHATE": "SODIUM HEXAMETAPHOSPHATE", "WHOLE CORN": "CORN", "MODIFIED FOOD STARCH": "MODIFIED CORN STARCH",
    "BUTYLATED HYDROXYTOLUENE": "BHT", "POTASSIUM SALT": "POTASSIUM CHLORIDE", "BUTTERFAT": "MILK FAT", "MILKFAT": "MILK FAT",
    "CHICORY FIBER SYRUP": "CHICORY ROOT FIBER", "CHICORY ROOT EXTRACT": "CHICORY ROOT FIBER",
    "REDUCED PROTEIN WHEY": "WHEY", "WHEY SOLID": "WHEY", "NONFAT DRY MILK": "SKIM MILK", "NONFAT MILK": "SKIM MILK",
    "FERRIC PHOSPHATE": "IRON", "FERRIC ORTHOPHOSPHATE": "IRON", "TOMATO CONCENTRATE": "CONCENTRATED JUICE OF TOMATOE",
    "ASCORBIC ACID ADDED AS A DOUGH CONDITIONER": "VITAMIN C", "SWEETCREAM BUTTERMILK": "BUTTERMILK", "SWEET CREAM BUTTERMILK": "BUTTERMILK",
}
NOT_AN_INGREDIENT = re.compile(
    r"^(MADE FROM|CONTAINS? |MAY CONTAIN|PHENYLKETONURIC|CAFFEINE CONTENT|RAINFOREST ALLIANCE|NATURALLY FLAVORED|CURED WITH|PROCESSED WITH ALKALI"
    r"|(AND/OR|A B VITAMIN|FOLATE|LACTI|WATER ADDED|HIGH OLEIC|DRIED|USED|WITH PRESERVATIVE|[TR]BST FREE)$)")
SEVERAL_PRODUCTS = re.compile(r"\b(VARIETY|ASSORTED|ASSORTMENT|MULTIPACK)\b")

OIL = r"(?:PALM KERNEL|PALM|COCONUT|CORN|CANOLA|SOYBEAN|SUNFLOWER|SAFFLOWER|COTTONSEED|RAPESEED|PEANUT)"
OIL_GROUP = re.compile(r"\bOILS?\s*[(\[{][^)\]}]*")
OIL_PAIR = re.compile(rf"\b{OIL}(?: AND/OR (?:[A-Z]+ )?{OIL})+(?= OILS?\b)")
REWORD = [(re.compile(pattern), to) for pattern, to in (
    (r"[†‡]", ""), (r"&\s*/\s*OR\b", "AND/OR"), (r"\bGRADE A\b|\bBLEND OF(?= PALM)", ""),
    (r"\bIRON \(III\) PHOSPHATE", "FERRIC PHOSPHATE"), (r"\bASCORBIC AND CITRIC ACIDS?\b", "ASCORBIC ACID, CITRIC ACID"),
    (r"\bFRUIT AND VEGETABLE JUICE", "FRUIT JUICE, VEGETABLE JUICE"), (r"\bWITH SUNFLOWER OIL ADDED", ", SUNFLOWER OIL"),
)]


def name_every_oil(m: re.Match) -> str:
    """"CORN, CANOLA AND/OR SUNFLOWER OIL" becomes "CORN OIL, CANOLA OIL AND/OR SUNFLOWER OIL"."""
    return re.sub(rf"\b({OIL})\b(?! (?:OIL|KERNEL|STARCH|SYRUP|FLOUR))", r"\1 OIL", m[0])


HEADING = re.compile(r"(?:(?:LESS TH[AE]N [\d.]+ ?%|[\d.]+ ?% OR LESS)(?: OF)?(?: EACH)?(?: OF)?(?: THE)?(?: FOLLOWING)?|\bFOLLOWING(?: OILS)?):? ?\(")


def open_headings(label: str) -> str:
    """"SUGAR, LESS THAN 2% OF: (SALT, RED 40)" without the brackets, which the parser would read as parts of the sugar."""
    while m := HEADING.search(label):
        depth, end = 1, m.end()
        while end < len(label) and depth:
            depth += {"(": 1, ")": -1}.get(label[end], 0)
            end += 1
        inside = label[m.end():end - 1] if not depth else label[m.end():]
        label = f"{label[:m.end() - 1].rstrip()} {inside}{label[end:]}"
    return label


def reword(label: str) -> str:
    """The label in one common style, used only for comparing. The site shows the original."""
    label = unicodedata.normalize("NFKD", label.replace("’", "'")).upper()
    label = " ".join("".join(c for c in label if not unicodedata.combining(c)).split())
    for pattern, to in REWORD:
        label = pattern.sub(to, label)
    label = open_headings(label)
    label = OIL_PAIR.sub(lambda m: name_every_oil(m).removesuffix(" OIL"), label)
    return OIL_GROUP.sub(name_every_oil, label)


def real_change(product: str, old: str, new: str) -> Comparison:
    old, new = reword(old), reword(new)
    c = compare(old, new)
    if not c.is_real:
        return c
    if SEVERAL_PRODUCTS.search(product.upper()):
        return Comparison("several_products")  # each page may list only some of the flavors

    def left(names: list[str], other_label: str) -> list[str]:
        there = {SAME.get(n, n) for n in parse(other_label)}
        return [n for n in names if SAME.get(n, n) not in there and not NOT_AN_INGREDIENT.match(n)]

    added, removed = left(c.added, old), left(c.removed, new)
    return Comparison(c.kind if added or removed else "wording", added, removed, c.lost_organic)


def compare_all(pages: dict[str, dict]) -> dict:
    """One entry per product with a newer SmartLabel list, whether or not the ingredients changed."""
    ours, out = {b: rest for b, *rest in usda_products().values()}, []
    for barcode, page in sorted(pages.items()):
        if barcode not in ours or not ours[barcode][1] or page["date"] <= ours[barcode][0]:
            continue
        c = real_change(ours[barcode][2], ours[barcode][1], page["text"])
        out.append({"barcode": barcode, "usda_date": ours[barcode][0], "date": page["date"], "url": page["url"],
                    "kind": c.kind, "is_real": c.is_real, "added": c.added, "removed": c.removed,
                    "lost_organic": c.lost_organic, "old": ours[barcode][1], "new": page["text"]})
    if len({x["barcode"] for x in out}) != len(out):
        raise ValueError("a product appears twice")
    part = CHANGES.with_suffix(".part")
    part.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    part.rename(CHANGES)
    return {"newer labels": len(out), "with a change": sum(x["is_real"] for x in out)}


def saved() -> dict[str, dict]:
    """The labels in changes.json. One that USDA has caught up with is left out of the next comparison for good."""
    return {x["barcode"]: {"date": x["date"], "url": x["url"], "text": x["new"]} for x in json.loads(CHANGES.read_text(encoding="utf-8"))}


if __name__ == "__main__":
    if sys.argv[1:] == ["collect"]:
        collect()
    elif sys.argv[1:] == ["compare"]:
        print(compare_all(newest(read_lines(PAGES))))
    elif sys.argv[1:] == ["refresh"]:
        print(compare_all(saved()))
    else:
        sys.exit(__doc__)
