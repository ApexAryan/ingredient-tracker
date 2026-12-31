"""Links to product photos, which the site shows from where they are kept.

    python -m ingredient_tracker.photos openfoodfacts   # reads a 1.6 GB list as it downloads; the list is not saved
    python -m ingredient_tracker.photos smartlabel      # slow: one page a second per site

Open Food Facts photos are taken by volunteers and free to use with credit (CC BY-SA 3.0). SmartLabel photos need the
same written permission as its labels, and are only used for products Open Food Facts has no photo of.
"""
import csv
import gzip
import io
import json
import re
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urljoin, urlsplit

from .config import DATA
from .smartlabel import AGENT, GIVE_UP, PAGES, PAUSE, TWO_FILES, fetch, read_lines, rules, short, usda_products

FOLDER = DATA / "photos"
OPEN, SMART = FOLDER / "openfoodfacts.json", FOLDER / "smartlabel.jsonl"
LIST = "https://static.openfoodfacts.org/data/en.openfoodfacts.org.products.csv.gz"
HOST = "https://images.openfoodfacts.org/images/products/"
PHOTO = re.compile(r"""<meta[^>]+og:image["'][^>]*content=["']([^"']+)""")


def folder(barcode: str) -> str:
    """Where Open Food Facts keeps a product's photos: 16000196131 -> 001/600/019/6131"""
    code = barcode.zfill(13)
    return f"{code[:3]}/{code[3:6]}/{code[6:9]}/{code[9:]}"


def photo_name(barcode: str, url: str) -> str | None:
    """The part of a photo's address that can't be worked out from the barcode: "front_en.55"."""
    found = re.fullmatch(re.escape(HOST + folder(barcode)) + r"/(front_\w+\.\d+)\.200\.jpg", url or "")
    return found[1] if found else None


def read_list(lines, ours: set[str]) -> dict[str, list[str]]:
    """barcode -> [photo name, the product's name there], for our products."""
    rows, out = csv.reader(lines, delimiter="\t", quoting=csv.QUOTE_NONE), {}
    head = next(rows)
    code, name, photo = (head.index(c) for c in ("code", "product_name", "image_small_url"))
    for row in rows:
        if len(row) > photo and (barcode := short(row[code])) in ours and (found := photo_name(barcode, row[photo])):
            out[barcode] = [found, row[name]]
    return out


def open_food_facts() -> None:
    csv.field_size_limit(10**9)
    ours = set(usda_products())
    with urllib.request.urlopen(urllib.request.Request(LIST, headers={"User-Agent": AGENT}), timeout=120) as r:
        found = read_list(io.TextIOWrapper(gzip.GzipFile(fileobj=r), encoding="utf-8", errors="replace", newline="\n"), ours)
    if len(found) < 50_000:
        raise ValueError(f"only {len(found):,} photos, so the list is probably cut short or has changed")
    part = OPEN.with_suffix(".part")
    part.write_text(json.dumps(found, ensure_ascii=False), encoding="utf-8")
    part.rename(OPEN)
    print(f"{len(found):,} of {len(ours):,} products have a photo")


def photo_of(url: str, html: str) -> str | None:
    found = PHOTO.search(html)
    return urljoin(url, found[1]) if found else None


def read_site(host: str, todo: list, out) -> str:
    robots, saved, failed = rules(host), 0, 0
    if robots is None:
        return f"{host}: no access"
    for barcode, url in todo:
        if not robots.can_fetch(AGENT, url):
            continue
        time.sleep(PAUSE)
        try:
            photo = photo_of(url, fetch(url))
        except urllib.error.HTTPError as e:
            if e.code in (401, 403, 429):
                return f"{host}: stopped, the site refused ({e.code}) after {saved:,} pages"
            photo = None
        except OSError as e:
            failed += 1
            if failed >= GIVE_UP:
                return f"{host}: stopped after {GIVE_UP} failures in a row ({e})"
            continue  # not saved, so the next run tries it again
        failed = 0
        saved += 1
        out.write(json.dumps({"barcode": barcode, "url": url, "photo": photo}) + "\n")
        out.flush()
    return f"{host}: {saved:,} pages"


def smart_label() -> None:
    done, todo = {p["url"] for p in read_lines(SMART)}, {h: [] for h in sorted(TWO_FILES)}
    for p in read_lines(PAGES):
        host = urlsplit(p["url"]).hostname
        if host in todo and not p.get("error") and p["url"] not in done:
            done.add(p["url"])
            todo[host].append((short(p["barcode"]), p["url"]))
    print(f"{sum(map(len, todo.values())):,} pages to read", flush=True)
    with SMART.open("a", encoding="utf-8") as out, ThreadPoolExecutor(len(todo)) as pool:
        for message in pool.map(lambda h: read_site(h, todo[h], out), todo):
            print(message, flush=True)


def alike(a: str | None, b: str | None) -> bool:
    """True if two product names share a word. Endings are ignored, so "truffle" and "truffles" match."""
    words = lambda name: {w[:5] for w in re.findall(r"[^\W\d_]{4,}", (name or "").lower())} - {"flavo", "organ", "natur", "origi"}
    return bool(words(a) & words(b))


def load(names: dict[str, str]) -> dict[str, str]:
    """barcode -> "front_en.55" for Open Food Facts, or a full address for SmartLabel. names holds our product names.

    Stores reuse barcodes of 8 digits or fewer for their own products, so for those the names must also be alike.
    """
    out = {p["barcode"]: p["photo"] for p in read_lines(SMART) if (p["photo"] or "").startswith("https://")}
    if OPEN.exists():
        out |= {b: photo for b, (photo, name) in json.loads(OPEN.read_text(encoding="utf-8")).items() if len(b) > 8 or alike(name, names.get(b))}
    return out


if __name__ == "__main__":
    FOLDER.mkdir(parents=True, exist_ok=True)
    jobs = {("openfoodfacts",): open_food_facts, ("smartlabel",): smart_label}
    if tuple(sys.argv[1:]) not in jobs:
        sys.exit(__doc__)
    jobs[tuple(sys.argv[1:])]()
