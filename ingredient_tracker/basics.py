"""Basic foods the grocery cart can suggest, such as eggs, lentils and oats. Used by site.py.

The nutrition is the median of the matching plain products in the USDA data, so nothing extra is downloaded.
"""
import duckdb

FACTS = ["kcal", "protein", "carbs", "fat", "saturated_fat", "fiber", "sugar", "sodium_mg"]

# name, what the ingredient list must be, what the product name must have, grams in a usual package, that package in words,
# and the most a person would likely eat in a day, in grams. A name of None means any.
BASICS = [
    ("Lentils, dry", r"(green |red |brown |black |french )?lentils?", r"lentil", 454, "1 lb bag", 60),
    ("Black beans, dry", r"(black |turtle )?(turtle )?beans?", r"black.*bean", 454, "1 lb bag", 60),
    ("Chickpeas, dry", r"(chick ?peas?|garbanzo beans?|garbanzos?)( \(garbanzo beans?\))?", None, 454, "1 lb bag", 60),
    ("Pinto beans, dry", r"pinto beans?", None, 454, "1 lb bag", 60),
    ("Eggs", r"(large |grade a |cage free |fresh |whole )*eggs?", r"egg", 600, "carton of 12", 100),
    ("Egg whites", r"(100% )?(liquid )?egg whites?", r"egg white", 454, "16 oz carton", 120),
    ("Chicken breast", r"(boneless,? |skinless,? )*chicken( breasts?| breast meat)?( meat)?", r"breast", 680, "1.5 lb pack", 170),
    ("Salmon", r"(wild |atlantic |pink |sockeye |keta |alaskan )*salmon( fillets?)?", r"salmon", 340, "12 oz pack", 140),
    ("Tuna, canned", r"((white |light |chunk |solid |albacore |skipjack |yellowfin )*tuna),? (water|sea salt|salt),? ?(water|sea salt|salt)?", r"tuna", 142, "5 oz can", 100),
    ("Shrimp", r"shrimps?", r"shrimp", 340, "12 oz bag", 120),
    ("Tofu, firm", r"(water|soybeans?|soy beans?|calcium sulfate|magnesium chloride|nigari|coagulant|calcium chloride|glucono delta[- ]lactone|\(|\)|\.|,|and| )+", r"firm.*tofu|tofu.*firm", 397, "14 oz pack", 150),
    ("Greek yogurt, plain nonfat", None, r"(non-?fat|fat free|0%).*plain.*greek|greek.*plain.*(non-?fat|0%)|plain.*(non-?fat|0%).*greek", 907, "32 oz tub", 230),
    ("Cottage cheese, low fat", None, r"(low ?-?fat|1%|2%).*cottage cheese", 454, "16 oz tub", 150),
    ("Skim milk", r"(fat free |nonfat |skim |grade a )*milk,? vitamin a palmitate,? (and )?vitamin d-?3?", r"skim|fat free|nonfat", 1892, "half gallon", 480),
    ("Soy milk, unsweetened", None, r"unsweet.*soy ?milk|soy ?milk.*unsweet", 1892, "half gallon", 480),
    ("Oats", r"(whole grain |100% |quick |old fashioned )*(rolled |steel cut )?oats", r"oat", 1190, "42 oz tub", 60),
    ("Brown rice", r"(long grain |whole grain |short grain )*brown (basmati |jasmine )?rice", r"brown", 907, "2 lb bag", 90),
    ("Quinoa", r"(white |red |black |tri-?color )*quinoa", r"quinoa", 454, "1 lb bag", 80),
    ("White rice", r"(long grain |enriched )*(white |jasmine |basmati )*rice", r"(white|jasmine|basmati).*rice", 907, "2 lb bag", 90),
    ("Potatoes", r"(russet |red |gold |yellow |golden )*potato(es)?", r"potato", 2268, "5 lb bag", 300),
    ("Sweet potatoes", r"sweet ?potato(es)?", r"sweet potato", 907, "2 lbs", 250),
    ("Whole wheat pasta", r"(100% )?whole (grain )?(durum )?wheat( flour| semolina)?( flour)?", r"spaghetti|penne|pasta|rotini|linguine", 454, "1 lb box", 85),
    ("Broccoli, frozen", r"broccoli( florets| cuts)?", r"broccoli", 340, "12 oz bag", 200),
    ("Spinach, frozen", r"(chopped |leaf |cut leaf )*spinach", r"spinach", 340, "12 oz bag", 150),
    ("Green peas, frozen", r"(green |sweet |petite )*peas", r"peas", 340, "12 oz bag", 150),
    ("Carrots", r"(baby |cut |whole |peeled )*carrots?", r"carrot", 454, "1 lb bag", 150),
    ("Blueberries, frozen", r"(wild |cultivated )*blueberries", r"blueberr", 454, "1 lb bag", 150),
    ("Strawberries, frozen", r"(whole |sliced )*strawberries", r"strawberr", 454, "1 lb bag", 200),
    ("Apples", r"(gala |fuji |sliced |red |granny smith |fresh )*apples?", r"apple", 1361, "3 lb bag", 360),
    ("Almonds", r"(raw |whole |natural |dry roasted )*almonds?", r"almond", 340, "12 oz bag", 42),
    ("Walnuts", r"(raw |english )*walnuts?", r"walnut", 340, "12 oz bag", 42),
    ("Peanut butter, no sugar added", r"(dry )?(roasted )*peanuts?,?( and)? ?(sea )?(salt)?", r"butter", 454, "16 oz jar", 48),
    ("Chia seeds", r"(black |white )?chia( seeds?)?", r"chia", 340, "12 oz bag", 28),
    ("Olive oil", r"(100% )?(extra[- ]virgin )*olive oil", r"olive oil", 500, "16.9 oz bottle", 28),
]


def basics(db: duckdb.DuckDBPyConnection, enough: int = 5) -> list[dict]:
    """Foods with at least `enough` matching products."""
    db.execute("""create or replace temp table plain as
        select trim(regexp_replace(lower(current_ingredients), '^ingredients?:? ?|organic |[.*]+$|[.*]', '', 'g')) as list, lower(h.product_name) as name, h.* exclude (product_name)
        from mart_health h join dim_products p using (barcode) where h.kcal is not null and h.grade is not null""")
    out = []
    for name, ingredients, title, grams, package, daily in BASICS:
        where = " and ".join(["true"] + ([f"regexp_full_match(list, '{ingredients}')"] if ingredients else [])
                             + ([f"regexp_matches(name, '{title}')"] if title else []))
        row = db.sql(f"select count(*), {', '.join(f'median(coalesce({f}, 0))' for f in FACTS)}, mode(grade), mode(list) from plain where {where}").fetchall()[0]
        if row[0] >= enough:
            facts = {f: round(v, 1) for f, v in zip(FACTS, row[1:])} | {"added_sugar": 0}
            out.append({"name": name, "facts": facts, "grade": row[-2], "label": row[-1].upper(), "grams": grams, "package": package, "daily": daily, "from": row[0]})
    return out


if __name__ == "__main__":
    from .config import DATA
    with duckdb.connect(str(DATA / "warehouse.duckdb"), read_only=True) as db:
        found = basics(db)
        for b in found:
            print(f"{b['name']:<30} {b['from']:>5} {b['grade']} {list(b['facts'].values())[:8]} {b['label'][:40]}")
        print("too few:", {b[0] for b in BASICS} - {b["name"] for b in found})
