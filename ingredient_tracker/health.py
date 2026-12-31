"""Grade a product A to E from its label, and keep the reasons.

The baseline is the published 2023 Nutri-Score formula. Points for calories, sugar, saturated fat and
salt count against a food; points for protein, fiber, and fruit, vegetables or legumes count for it.
Tables: Scientific Committee of the Nutri-Score, 2022 report (foods) and 2023 report (drinks).

USDA does not say how much of a food is fruit or vegetables, so that share is estimated from the
order of the ingredients. Plain Python with no Spark, like the parser.
"""
import re
from dataclasses import dataclass, field

from .parser import SMALL_AMOUNT, _clean, normalize

KJ = 4.184
TENTHS = [round(0.2 * i, 1) for i in range(1, 21)]
# A food earns one point for each value it is above.
ENERGY = [335 * i for i in range(1, 11)]
SUGAR = [3.4, 6.8, 10, 14, 17, 20, 24, 27, 31, 34, 37, 41, 44, 48, 51]
SATURATED = list(range(1, 11))
PROTEIN = [2.4, 4.8, 7.2, 9.6, 12, 14, 17]
FIBER = [3.0, 4.1, 5.2, 6.3, 7.4]
PRODUCE = {40: 1, 60: 2, 80: 5}
FAT_ENERGY = [120 * i for i in range(1, 11)]
FAT_SHARE = [10, 16, 22, 28, 34, 40, 46, 52, 58, 64]  # one point for each value reached
DRINK_ENERGY = [30, 90, 150, 210, 240, 270, 300, 330, 360, 390]
DRINK_SUGAR = [0.5, 2, 3.5, 5, 6, 7, 8, 9, 10, 11]
DRINK_PROTEIN = [1.2, 1.5, 1.8, 2.1, 2.4, 2.7, 3.0]
DRINK_PRODUCE = {40: 2, 60: 4, 80: 6}
SWEETENER_POINTS = 4
# The highest score for A, B, C and D.
CUTOFFS = {"food": (0, 2, 10, 18), "fat": (-6, 2, 10, 18), "drink": (None, 2, 6, 9)}

DRINKS = {
    "Fruit & Vegetable Juice, Nectars & Fruit Drinks", "Soda", "Water", "Other Drinks", "Milk", "Iced & Bottle Tea",
    "Energy, Protein & Muscle Recovery Drinks", "Plant Based Milk", "Milk/Milk Substitutes", "Sport Drinks",
    "Plant Based Water", "Coffee", "Breakfast Drinks", "Coffee/Coffee Substitutes", "Coffee/Tea/Substitutes",
    "Tea and Infusions/Tisanes", "Tea Bags", "Drinks Flavoured - Ready to Drink", "Meal Replacement Supplements",
    "Non Alcoholic Beverages - Ready to Drink", "Non Alcoholic Beverages  Ready to Drink", "Powdered Drinks",
    "Non Alcoholic Beverages - Not Ready to Drink", "Non Alcoholic Beverages  Not Ready to Drink", "Milk Additives",
}
FATS = {
    "Vegetable & Cooking Oils", "Butter & Spread", "Butter/Butter Substitutes", "Oils Edible", "Fats Edible", "Cream",
    "Cream/Cream Substitutes", "Nut & Seed Butters", "Nuts/Seeds - Prepared/Processed", "Nuts/Seeds  Prepared/Processed",
    "Nuts/Seeds - Prepared/Processed (Shelf Stable)", "Nuts/Seeds - Unprepared/Unprocessed (In Shell)",
    "Nuts/Seeds - Unprepared/Unprocessed (Perishable)",
}
# Nuts are sold next to popcorn and trail mix, so these count as nuts only when a nut or seed comes first.
MAYBE_NUTS = {"Popcorn, Peanuts, Seeds & Related Snacks", "Wholesome Snacks", "Other Snacks", "Other Grains & Seeds",
              "Snacks", "Fruit/Nuts/Seeds Combination"}
CHEESE = {"Cheese", "Cheese/Cheese Substitutes", "Processed Cheese & Cheese Novelties"}
MEAT = re.compile(r"MEAT|SAUSAGE|BACON|SALAMI|HOTDOG|PATTIES|BEEF|PORK|OTHER DELI")
# Not everyday foods, or outside what the formula was made for.
NOT_GRADED = re.compile(r"(?<!NON )(?<!NON-)ALCOHOL|\bBEER\b|SUPPLEMENT|VITAMIN|INFANT|WEIGHT CONTROL|HEALTH CARE|HYGIENE|GARDENING|MEDIA|MINERALS"
                        r"|REMEDIES|BAKING ACCESSORIES|VARIETY PACKS|CHEWING GUM", re.I)

NUT = re.compile(r"\b(?:ALMOND|CASHEW|PEANUT|WALNUT|PECAN|PISTACHIO|HAZELNUT|FILBERT|MACADAMIA|BRAZIL NUT|PINE NUT|PIGNOLIA|MIXED NUT|NUT"
                 r"|SUNFLOWER (?:SEED|KERNEL)|PUMPKIN (?:SEED|KERNEL)|PEPITA|SESAME(?: SEED)?|FLAX ?SEED|CHIA(?: SEED)?|HEMP (?:SEED|HEART))S?\b")
RED_MEAT = re.compile(r"\b(?:BEEF|PORK|HAM|BACON|VEAL|LAMB|MUTTON|VENISON|BISON|GOAT|ELK|PROSCIUTTO)\b")
SWEETENER = re.compile(r"\b(?:SUCRALOSE|SPLENDA|ASPARTAME|ACESULFAME|ACE ?K|SACCHARIN|NEOTAME|ADVANTAME|CYCLAMATE|THAUMATIN|NEOHESPERIDIN"
                       r"|STEVIA|STEVIOL|STEVIOSIDE|REB(?:AUDIOSIDE|IANA)? ?[A-Z]?|MONK ?FRUIT|LUO HAN GUO|MOGROSIDE)\b")
PLAIN_WATER = re.compile(r"^(?:(?:PURIFIED|SPRING|MINERAL|NATURAL|SPARKLING|CARBONATED|ARTESIAN|DISTILLED|DRINKING|STILL|DEIONIZED|REVERSE|OSMOSIS"
                         r"|FROM|AND|FOR|TASTE|ADDED|FLUORIDE|SODIUM|OZONE|WATER|CARBON DIOXIDE|CALCIUM|MAGNESIUM|POTASSIUM|CHLORIDE|BICARBONATE"
                         r"|SULFATE|BAKING|SODA|SALT|MINERALS?|ELECTROLYTES?) ?)+$")
PRODUCE_NAME = re.compile(
    r"\b(?:APPLE|APRICOT|BANANA|BERRY|BERRIE|\w+BERRY|\w+BERRIE|CHERRY|CHERRIE|CITRUS|CLEMENTINE|CURRANT|DATE|FIG|GRAPE|GRAPEFRUIT|GUAVA|KIWI|KIWIFRUIT"
    r"|LEMON|LIME|LYCHEE|MANDARIN|MANGO|MANGOE|MELON|WATERMELON|CANTALOUPE|HONEYDEW|NECTARINE|ORANGE|PAPAYA|PASSION ?FRUIT|PEACH|PEACHE|PEAR|PINEAPPLE|PLANTAIN"
    r"|PLUM|POMEGRANATE|PRUNE|RAISIN|SULTANA|TANGERINE|ACAI|FRUIT|JACKFRUIT|PERSIMMON|TAMARIND"
    r"|ARTICHOKE|ARUGULA|ASPARAGU?S?|AVOCADO|BEET|BOK CHOY|BROCCOLI|BRUSSELS? SPROUT|CABBAGE|CARROT|CAULIFLOWER|CELERY|CELERIAC|CHARD|COLLARD|CUCUMBER|EGGPLANT"
    r"|ENDIVE|FENNEL|GARLIC|JALAPENO|KALE|KOHLRABI|LEEK|LETTUCE|MUSHROOM|OKRA|OLIVE|ONION|PARSNIP|BELL PEPPER|(?:RED|GREEN|YELLOW|CHILI|CHILE|SERRANO|BANANA|HABANERO|POBLANO|CHIPOTLE) PEPPER"
    r"|PEPPER(?:ONCINI)|PICKLE|PUMPKIN|RADISH|RADISHE|RHUBARB|ROMAINE|SAUERKRAUT|SCALLION|SEAWEED|NORI|SHALLOT|SPINACH|SPROUT|SQUASH|SWEET CORN|TOMATILLO|TOMATO|TOMATOE|TURNIP"
    r"|WATERCRESS|ZUCCHINI|VEGETABLE"
    r"|BEAN|CHICKPEA|CHICK PEA|GARBANZO|LENTIL|PEA|EDAMAME|SOYBEAN|HUMMU?S)S?\b")
# "Apple" in these is a flavor, a fat, a starch or a sugar rather than the fruit.
NOT_PRODUCE = re.compile(r"\b(?:FLAVOR|FLAVORING|EXTRACT|OIL|STARCH|PROTEIN|SYRUP|SUGAR|SEED|COLOR|VINEGAR|WINE|FIBER|LECITHIN|GUM|ACID|PECTIN|COCOA|COFFEE|VANILLA|JELLY BEAN"
                         r"|BUTTER|CARAMEL|TEA|WATER|SPICE|POWDER|PEEL|ZEST|ESSENCE|DISTILLATE|SAUCE|JELLY|CHIP|CARRAGEENAN|BRAN|SOY ?MILK|ISOLATE|DATE SUGAR|PEPPER FLAKE|BLACK PEPPER)S?\b")
# In these aisles corn is sweet corn, a vegetable, and food without an ingredient list is the plant itself.
PRODUCE_AISLE = re.compile(r"^(?:Canned|Frozen|Pre-Packaged Fruit &) (?:Vegetables|Fruit)$|^Pre-Packaged Fruit & Vegetables$|^Vegetables|^Fruits? ")
CONCENTRATE = re.compile(r"\bCONCENTRATE\b")
SUGARS = re.compile(r"\b(?:SUGAR(?! SNAP)|SYRUP|HONEY|MOLASSES?|DEXTROSE|FRUCTOSE|GLUCOSE|SUCROSE|MALTOSE|AGAVE(?: NECTAR)?|CANE JUICE|TREACLE|JAGGERY|PILONCILLO)\b")
FRUIT_OIL = re.compile(r"\b(?:OLIVE|AVOCADO)\b.*\bOIL\b")


@dataclass
class Item:
    """A top-level ingredient, or one inside another's brackets."""
    name: str
    share: float                    # estimated share of the food, 0 to 100
    children: list["Item"] = field(default_factory=list)


def _split(text: str) -> list[str]:
    """Split on commas and semicolons that are not inside brackets."""
    parts, depth, start = [], 0, 0
    for i, c in enumerate(text):
        if c in "([{":
            depth += 1
        elif c in ")]}":
            depth = max(0, depth - 1)
        elif c in ",;" and not depth:
            parts.append(text[start:i])
            start = i + 1
    return [p.strip() for p in [*parts, text[start:]] if p.strip(" .,*")]


def shares(n: int, total: float = 100.0) -> list[float]:
    """Expected share of each of n ingredients when only their order is known.

    This is the average over every way of dividing the total into n parts listed largest first.
    """
    out, tail = [0.0] * n, 0.0
    for i in range(n, 0, -1):
        tail += 1 / i
        out[i - 1] = total * tail / n
    return out


def items(ingredients: str | None, total: float = 100.0, depth: int = 0) -> list[Item]:
    """Ingredients with estimated shares. Anything after "less than 2% of" gets at most 2%."""
    text = ingredients or ""
    small = []
    if not depth:
        found = re.search(SMALL_AMOUNT, text.upper().replace("TWO PERCENT", "2%"))
        if found and found.start() > 5:
            small = _split(_clean(text[found.end():]))
            text = text[:found.start()]
        text = _clean(text)
    main = _split(text)
    if not main:
        return []
    minor = min(2.0, 20.0 / len(small)) if small else 0.0
    out = []
    for part, share in zip([*main, *small], [*shares(len(main), total - minor * len(small)), *[minor] * len(small)]):
        head, bracket, rest = part.partition("(") if "(" in part else part.partition("[")
        inside = rest.rstrip(" .)]") if bracket else ""
        head = head.rsplit(":", 1)[-1]
        out.append(Item(normalize(head), share, items(inside, share, depth + 1) if inside and depth < 3 else []))
    return out


def share_of(found: list[Item], match) -> float:
    """Total share of the ingredients that match, looking inside brackets when the outer name does not."""
    return sum(i.share if match(i.name) else share_of(i.children, match) for i in found)


def leaves(found: list[Item]) -> list[Item]:
    return [leaf for i in found for leaf in (leaves(i.children) or [i])]


def is_produce(name: str) -> bool:
    name = name.replace("SUGAR SNAP", "SNAP").replace("HEARTS OF PALM", "VEGETABLE").replace("HEART OF PALM", "VEGETABLE")
    return bool(PRODUCE_NAME.search(name)) and not NOT_PRODUCE.search(name) and not CONCENTRATE.search(name)


def produce_share(kind: str, name: str, category: str, ingredients: str | None, found: list[Item]) -> float:
    if PRODUCE_AISLE.search(category):
        if not found:
            return 100.0 if is_produce(normalize(name)) else 0.0
        return share_of(found, lambda n: is_produce(n) or bool(re.search(r"\bCORN$", n)))
    if kind == "drink":
        names = [i.name for i in found]
        juice = lambda n: bool(PRODUCE_NAME.search(n)) and not re.search(r"FLAVOR|EXTRACT|SUGAR|SYRUP|COLOR|SOYBEAN|\bBEAN|TEA\b", n)
        # Water plus concentrate is juice again, as long as nothing else of substance was added.
        if any(map(juice, names)) and not SUGARS.search(" ".join(names)) and all(
                juice(n) or n in ("WATER", "FILTERED WATER") or re.search(r"VITAMIN|ACID|CALCIUM|PECTIN|FLAVOR", n) for n in names):
            whole = re.search(r"100 ?%", name) or not any(n.endswith("WATER") for n in names) or CONCENTRATE.search(names[-1] if names else "") \
                or "FROM CONCENTRATE" in (ingredients or "").upper()
            return 100.0 if whole else share_of(found, juice)
        return share_of(found, juice)
    if kind == "fat":
        return share_of(found, lambda n: is_produce(n) or bool(FRUIT_OIL.search(n)))
    return share_of(found, is_produce)


def kind_of(category: str | None, found: list[Item], unit: str | None, kcal: float | None) -> str:
    """'drink', 'fat' (oils, butter, cream, nuts, seeds), 'cheese', 'meat' (red) or 'food'."""
    category, first = category or "", found[0].name if found else ""
    # A drink mix is graded as sold. The drink table is only for what is ready to drink.
    if category in DRINKS:
        return "drink" if unit == "ml" or (kcal is not None and kcal < 100) else "food"
    if category in FATS or (category in MAYBE_NUTS and NUT.search(first)):
        return "fat"
    if category in CHEESE:
        return "cheese"
    if MEAT.search(category.upper()) and RED_MEAT.search(first):
        return "meat"
    return "food"


def above(value: float, steps: list[float]) -> int:
    return sum(value > s for s in steps)


def between(value: float, steps: list[float], past_end: float = 0.0) -> float:
    """Like above(), but moves gradually from one step to the next instead of jumping.

    A value just over step 3 is 3 points and one just under step 4 is almost 4. past_end is what each
    further step of the same size is worth after the table runs out.
    """
    full = above(value, steps)
    if full == 0:
        return 0.0
    width = (steps[full] if full < len(steps) else 2 * steps[-1] - steps[-2]) - steps[full - 1]
    over = (value - steps[full - 1]) / width
    return full + over if full < len(steps) else full + min(over, len(steps)) * past_end


def bonus(share: float, steps: dict[int, int]) -> int:
    return max([points for s, points in steps.items() if share > s], default=0)


def letter(score: int, kind: str, water: bool = False) -> str:
    if water:
        return "A"
    cutoffs = CUTOFFS.get(kind, CUTOFFS["food"])
    return next((g for g, top in zip("ABCD", cutoffs) if top is not None and int(score // 1) <= top), "E")


@dataclass
class Grade:
    grade: str | None                 # A to E, or None with the reason in "status"
    status: str                       # ok, missing, implausible, not_graded
    kind: str = "food"
    score: float | None = None
    points: dict[str, float] = field(default_factory=dict)  # what counted against (+) and for (-) the food
    produce: float | None = None      # estimated share of fruit, vegetables and legumes
    sweetener: bool = False


FACTS = ["status", "kcal", "protein", "carbs", "fat", "saturated_fat", "sugar", "added_sugar", "sodium_mg", "fiber",
         "sugar_alcohol", "serving_unit"]


WHOLE_GRAIN = re.compile(r"\bWHOLE (?:GRAIN|WHEAT|OAT|ROLLED|CORN|RYE|BARLEY|SPELT|DURUM|MILLET|SORGHUM|KAMUT|EINKORN|WHITE)\b|WHOLEGRAIN|\bWHOLE ?MEAL"
                         r"|\bROLLED OAT|\bOAT(?:S|MEAL| GROAT| FLOUR)?$|\bSTEEL CUT OAT|\bBROWN RICE(?! SYRUP)|\bWILD RICE|\bQUINOA|\bBUCKWHEAT"
                         r"|\bAMARANTH|\bTEFF|\bMILLET|\bFARRO|\bBULGUR|\bPOPCORN|\bPOPPING CORN|\bFREEKEH")
# What each additive is worth when additives count. The published formula ignores all of them outside drinks.
ADDITIVES = {
    "partially hydrogenated oil": (3.0, re.compile(r"PARTIALLY HYDROGENATED")),
    "artificial dye": (1.0, re.compile(r"\b(?:RED|YELLOW|BLUE|GREEN)\s*(?:LAKE)?\s*(?:NO\.?|NUMBER|#)?\s*(?:40|[1-6])\b|ARTIFICIAL COLOR|TITANIUM DIOXIDE")),
    "low-calorie sweetener": (1.0, SWEETENER),
    "nitrite or nitrate": (1.0, re.compile(r"\bNITR[IA]TE")),
    "artificial flavor": (0.5, re.compile(r"ARTIFICIAL (?:\w+ )?FLAVOR|\bVANILLIN")),
    "preservative": (0.5, re.compile(r"\b(?:BHA|BHT|TBHQ|BENZOATE|SORBATE|PROPIONATE|EDTA|PROPYL ?PARABEN)\b")),
}
ADDITIVE_LIMIT = 4.0


@dataclass(frozen=True)
class Rules:
    """Changes to the published formula. With all of them off, the result is the baseline."""
    gradual: bool = False    # points rise smoothly, and still rise a little past the end of a table
    natural: bool = False    # sugar from plain fruit or milk counts half
    grains: bool = False     # up to 3 points off for whole grains
    additives: bool = False  # up to 4 points for the additives above


def natural_sugar(facts: dict, kind: str, category: str, found: list[Item]) -> float:
    """Sugar that came with fruit or milk. Juice is left out: guidelines treat its sugar like added sugar."""
    if kind == "drink" and "Milk" not in category:
        return 0.0
    if facts.get("added_sugar") is not None:
        return max(0.0, facts["sugar"] - facts["added_sugar"])
    return 0.0 if share_of(found, lambda n: bool(SUGARS.search(n) or CONCENTRATE.search(n))) else facts["sugar"]


def additives_in(ingredients: str | None) -> dict[str, float]:
    text = (ingredients or "").upper()
    return {name: cost for name, (cost, pattern) in ADDITIVES.items() if pattern.search(text)}


def grade(facts: dict, name: str | None, category: str | None, ingredients: str | None, rules: Rules = Rules()) -> Grade:
    """facts holds the columns written by nutrition.py."""
    if NOT_GRADED.search(category or "") and "Food/Beverage" not in (category or ""):
        return Grade(None, "not_graded")
    found = items(ingredients)
    if (category or "") in ("Water", "Plant Based Water") and found and all(PLAIN_WATER.match(i.name) for i in found):
        return Grade("A", "ok", "drink", 0, {}, 0.0)
    if facts.get("status") != "ok":
        return Grade(None, facts.get("status") or "missing")
    kcal, sugar, saturated, fat = facts["kcal"], facts["sugar"], facts["saturated_fat"], facts["fat"]
    if found and SUGARS.search(found[0].name) and sugar < 5 and facts["carbs"] > 20:
        return Grade(None, "implausible")  # mostly sugar, yet the label says none
    kind = kind_of(category, found, facts.get("serving_unit"), kcal)
    produce = produce_share(kind, (name or "").upper(), category or "", ingredients, found)
    sweet = bool(SWEETENER.search((ingredients or "").upper()))
    salt = facts["sodium_mg"] * 2.5 / 1000
    drink, energy = kind == "drink", kcal * KJ
    if rules.natural:
        sugar -= natural_sugar(facts, kind, category or "", found) / 2
    count = (lambda v, steps, past=0.25: between(v, steps, past)) if rules.gradual else (lambda v, steps, past=0: above(v, steps))

    bad = {"sugar": count(sugar, DRINK_SUGAR if drink else SUGAR), "salt": count(salt, TENTHS)}
    if kind == "fat":
        ratio = 100 * saturated / fat if fat else 0
        bad |= {"calories": count(saturated * 37, FAT_ENERGY),
                "saturated_fat": count(ratio, FAT_SHARE) if rules.gradual else sum(ratio >= s for s in FAT_SHARE)}
    else:
        bad |= {"calories": count(energy, DRINK_ENERGY if drink else ENERGY), "saturated_fat": count(saturated, SATURATED)}
    if drink and sweet:
        bad["sweetener"] = SWEETENER_POINTS
    good = {"fiber": count(facts.get("fiber") or 0, FIBER, 0), "produce": bonus(produce, DRINK_PRODUCE if drink else PRODUCE)}
    protein = count(facts["protein"], DRINK_PROTEIN if drink else PROTEIN, 0)
    total = sum(bad.values())
    if drink or kind == "cheese" or total < (7 if kind == "fat" else 11):
        good["protein"] = min(protein, 2) if kind == "meat" else protein
    if rules.grains:
        good["whole_grain"] = 3 * share_of(found, lambda n: bool(WHOLE_GRAIN.search(n))) / 100
    if rules.additives:
        found_additives = additives_in(ingredients)
        if drink:
            found_additives.pop("low-calorie sweetener", None)  # already counted
        bad["additives"] = min(ADDITIVE_LIMIT, sum(found_additives.values()))
        total += bad["additives"]
    score = total - sum(good.values())
    if rules.gradual or rules.grains or rules.additives:
        score = round(score, 2)
    points = {k: v for k, v in bad.items() if v} | {k: -v for k, v in good.items() if v}
    return Grade(letter(score, kind), "ok", kind, score, points, round(produce, 1), sweet)


def version(rules: Rules):
    return lambda *product: grade(*product, rules)


VERSIONS = {"baseline": version(Rules())} | {f"+ {f}": version(Rules(**{f: True})) for f in Rules.__dataclass_fields__}
# Chosen on the tuning pairs and half of the FDA check. A fifth idea, estimating missing fiber, changed nothing.
IMPROVED = Rules(gradual=True, natural=True, grains=True, additives=True)
VERSIONS["improved"] = version(IMPROVED)
