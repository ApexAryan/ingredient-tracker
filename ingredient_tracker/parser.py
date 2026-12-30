"""Turn label text into a list of ingredients, and compare two lists.

Plain Python with no Spark, so it is quick to test and easy to explain. The idea is to
remove everything that can differ without the food changing (capitals, punctuation,
"contains 2% or less of", spelling variants), then compare what is left.
"""
import re
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from functools import lru_cache

# Different names for the same thing. Applied after cleaning, so entries are singular capitals.
SYNONYMS = {
    "ASCORBIC ACID": "VITAMIN C", "TOCOPHEROL": "VITAMIN E", "MIXED TOCOPHEROL": "VITAMIN E",
    "CYANOCOBALAMIN": "VITAMIN B12", "CHOLECALCIFEROL": "VITAMIN D3", "FOLIC ACID": "VITAMIN B9",
    "THIAMINE MONONITRATE": "VITAMIN B1", "THIAMIN MONONITRATE": "VITAMIN B1",
    "THIAMINE": "VITAMIN B1", "THIAMIN": "VITAMIN B1", "RIBOFLAVIN": "VITAMIN B2",
    "NIACIN": "VITAMIN B3", "NIACINAMIDE": "VITAMIN B3", "PYRIDOXINE HYDROCHLORIDE": "VITAMIN B6",
    "SODIUM BICARBONATE": "BAKING SODA", "BICARBONATE OF SODA": "BAKING SODA",
    "CORNSTARCH": "CORN STARCH", "MODIFIED CORNSTARCH": "MODIFIED CORN STARCH",
    "FOOD STARCH MODIFIED": "MODIFIED FOOD STARCH", "REDUCED IRON": "IRON", "FERROUS SULFATE": "IRON",
    "NONFAT MILK": "SKIM MILK", "FAT FREE MILK": "SKIM MILK", "NON FAT MILK": "SKIM MILK",
    "NATURAL FLAVORING": "NATURAL FLAVOR", "ARTIFICIAL FLAVORING": "ARTIFICIAL FLAVOR",
    "SOYA LECITHIN": "SOY LECITHIN", "EVAPORATED CANE JUICE": "CANE SUGAR",
    "AGAVE NECTAR": "AGAVE SYRUP", "COCOA LIQUOR": "CHOCOLATE LIQUOR", "COCOA MASS": "CHOCOLATE LIQUOR",
    "UNSWEETENED CHOCOLATE": "CHOCOLATE LIQUOR", "POWDERED CELLULOSE": "CELLULOSE POWDER",
    "SEA SALT": "SALT", "KOSHER SALT": "SALT",      # kosher salt is a grain size, not a dietary claim
}

# Words that describe the job an ingredient does, or introduce a list, rather than name a food.
NOT_INGREDIENTS = {
    "", "INGREDIENT", "PRESERVATIVE", "COLOR", "COLOR ADDED", "ADDED COLOR", "ADDED", "EMULSIFIER",
    "AN EMULSIFIER", "LEAVENING", "ANTIOXIDANT", "THICKENER", "SWEETENER", "ALSO", "MINERAL", "VITAMIN",
    "VITAMIN AND MINERAL", "ANTI CAKING", "ANTI CAKING AGENT", "ANTICAKING AGENT", "PROCESSING AID",
    "DOUGH CONDITIONER", "ACIDULANT", "STABILIZER", "A MILK DERIVATIVE", "MILK DERIVATIVE",
    "FIRMING AID", "FIRMING AGENT", "ACIDITY REGULATOR", "ANTI DUSTING", "ANTI DUSTING AGENT", "MINERAL NUTRIENT",
    "MINIMALLY PROCESSED", "NO ARTIFICIAL INGREDIENT",
    "OTHER TREE NUT", "TREE NUT",
    # Every cheese has these, and "CULTURED MILK" and "MILK, CHEESE CULTURE" say the same thing.
    "CHEESE CULTURE", "CULTURE",
}
# Whole phrases that are notes about an ingredient, marketing claims, or yogurt cultures.
NOTE = re.compile(
    r"^(?:ADDED )?(?:TO|FOR) |^PRESERVE |^ADDED (?:AS|FOR|TO) |^AN? .*DERIVATIVE$|^CERTIFIED BY |^NOT A SOURCE OF"
    r"|\b(?:LIVE|ACTIVE) .*CULTURE|\b(?:BULGARICU?S?|THERMOPHILU?S?|ACIDOPHILU?S?|BIFIDU?S?|BIFIDOBACTERIUM|CASEI|PARACASEI|RHAMNOSU?S?)\b")

# Words found in sentences, not in ingredient names: "OUR CHEESE IS MADE FROM MILK THAT IS RBST FREE".
SENTENCE = re.compile(r"\b(?:IS|ARE|HAS|BEEN|NOT|FOUND|OUR|THAT|THAN|ADDS|PPM|RBST)\b")

# Adjectives about handling. They do not change which ingredient it is.
HANDLING = re.compile(r"\b(?:PURE|FILTERED|FRESH|VEGETARIAN|MICROBIAL|PASTEURI[SZ]ED|SQUEEZED|MILLED|EXPELLER PRESSED|"
                      r"NON ?GMO|FAIR TRADE)\b")

# A word here makes it a different ingredient: corn syrup is not high fructose corn syrup,
# and kosher gelatin can come from a different source than gelatin.
MEANINGFUL = {"KOSHER", "HALAL", "HYDROGENATED", "HYDROLYZED", "FRUCTOSE", "MODIFIED", "ARTIFICIAL", "SOLID"}

DYE = re.compile(r"\b(RED|YELLOW|BLUE|GREEN) (?:NO |LAKE )?(\d+)\b")
PURPOSE = (r"(?:ADDED )?(?:TO|FOR) (?:HELP )?(?:PRESERVE|PROTECT|MAINTAIN|RETAIN|PREVENT|PROMOTE)[A-Z ]*"
           r"|(?:USED )?(?:TO|AS A|FOR) (?:FRESHNESS|COLOR|NATURAL COLOR|FLAVOR|QUALITY|TARTNESS|PRESERVATIVE)"
           r"|PRESERVES FRESHNESS|ADDED FOR COLOR")
SMALL_AMOUNT = (r"(?:(?:AND|ALSO) )?(?:CONTAINS?:? |WITH )?(?:LESS THAN|<) ?\d+(?:\.\d+)? ?%(?: OR LESS)?"
                r"(?: EACH)?(?: OF)?(?: EACH)?(?: OF)?(?: THE FOLLOWING)?:?"
                r"|(?:(?:AND|ALSO) )?(?:CONTAINS?:? )?\d+(?:\.\d+)? ?% OR LESS"
                r"(?: EACH)?(?: OF)?(?: EACH)?(?: OF)?(?: THE FOLLOWING)?:?")
# Allergen and factory statements after the list. "CONTAINS 2% OR LESS OF" must not match,
# because real ingredients follow it.
TRAILER = re.compile(
    r"(?:(?<=[.\])])|(?<=\s))\s*(?:ALLERG\w*[^.:]*:"
    r"|(?<=[.\])]\s)CONTAINS?\b(?!:?\s*(?:LESS|<|\d|ONE|TWO|OR)\b|:?\s*<|:?\s*\d)"
    r"|(?<=[.\])])CONTAINS?\b(?!:?\s*(?:LESS|<|\d|ONE|TWO|OR)\b|:?\s*<|:?\s*\d)"
    r"|CONTAINS?:\s*(?:MILK|WHEAT|SOY|EGGS?|PEANUTS?|TREE NUTS?|FISH|SESAME)\b"
    r"|MAY CONTAIN|MANUFACTURED (?:IN|ON)|MADE (?:IN|ON) (?:A|SHARED|EQUIPMENT)|PROCESSED (?:IN|ON)|DISTRIBUTED BY).*$",
    re.S)


@lru_cache(maxsize=500_000)
def normalize(name: str) -> str:
    """One ingredient name in a standard form: 'Tocopherols*' -> 'VITAMIN E'."""
    t = re.sub(r"[^A-Z0-9&/ ]", " ", name)
    t = re.sub(r"\bFD ?& ?C\b|\bLAKE\b|\bORGANIC\b|\bNO (?=\d)", " ", t)
    t = re.sub(r"^\s*(?:AND/OR|AND|OR)\b", " ", t)
    t = HANDLING.sub(" ", t)
    words = [w[:-1] if len(w) > 3 and w.endswith("S") and not w.endswith(("SS", "US")) else w for w in t.split()]
    t = " ".join(words)
    t = re.sub(r"^DEHYDRATED\b", "DRIED", t)
    return SYNONYMS.get(t, t)


def _clean(text: str) -> str:
    """Upper-case text with notes, headings and allergen statements removed."""
    s = re.sub(r"<[^>]{0,20}>|&NBSP;?|_X000D_", " ", text.upper()).replace("&AMP;", "&")
    s = re.sub(r"\s+", " ", s.replace("’", "'").replace("TWO PERCENT", "2%").replace(" PERCENT", "%")).strip()
    s = re.sub(r"\bFD ?& ?C\b", " ", s)
    s = re.sub(r"\b(RED|YELLOW|BLUE) (\d+)(?: (?:AND|&) |, ?)(\d+)\b", r"\1 \2, \1 \3", s)
    s = re.sub(r"\bNO\. ?(?=\d)", "NO ", s)          # "RED NO. 40" is not two sentences
    s = re.sub(r"\b(?:\d+ )?LIVE (?:AND|&) ACTIVE\b", "ACTIVE", s)
    s = TRAILER.sub("", s)
    s = re.sub(r"^\W*(?:(?:OTHER |GOOD )?INGREDIENTS?\b\W*)?(?:MADE (?:FROM|WITH)\b:?)?", "", s)
    s = re.sub(SMALL_AMOUNT, ",", s)
    s = re.sub(r"\bNOT MORE THAN \d+(?:\.\d+)? ?%(?: OF)?", ",", s)
    s = re.sub(rf"\b(?:{PURPOSE})\b", " ", s)
    s = re.sub(r"\bWATER SUFFICIENT TO RECONSTITUTE\b", "WATER, ", s)
    s = re.sub(r"\bJUICES? FROM CONCENTRATES?\b", "JUICE CONCENTRATE", s)
    s = re.sub(r"\b100 ?%", " ", s)
    # Expand the common pairs first, so splitting on "and" below cannot break them.
    s = re.sub(r"\b(NATURAL|ARTIFICIAL) ?(?:AND|&|/) ?(NATURAL|ARTIFICIAL) (FLAVOR|COLOR)(?:ING)?S?\b", r"\1 \3, \2 \3", s)
    s = re.sub(r"\bMONO ?-? ?(?:AND|&) ?DI ?-?GLYCERIDES?\b", "MONO DIGLYCERIDES", s)
    return re.sub(r"\bVITAMINS? (?:AND|&) MINERALS?\b(?: BLEND\b)?:?", ", ", s)


SPLIT = re.compile(r"([(\[{]|[)\]}]|:|[,;|]|\.(?=\s|$)|\bAND ?/ ?OR\b|\bAND\b|\bOR\b|\bINCLUDING\b| & )")


def parse_groups(text: str | None) -> tuple[list[str], dict[str, set[str]]]:
    """Names in label order, plus which names were listed inside each one's brackets."""
    names, groups, stack, last = {}, {}, [], None
    pieces = SPLIT.split(_clean(text)) if text else []
    for i in range(0, len(pieces), 2):
        mark = pieces[i + 1] if i + 1 < len(pieces) else ""
        name = normalize(pieces[i])
        # A name before a colon is a heading ("CRUST: FLOUR, WATER"), not an ingredient.
        if len(name) > 1 and name not in NOT_INGREDIENTS and not NOTE.search(name) and not SENTENCE.search(name) and mark != ":":
            names[name] = None
            for parent in filter(None, stack):
                if parent != name:
                    groups.setdefault(parent, set()).add(name)
            last = name
        elif pieces[i].strip():
            last = None
        if mark and mark in "([{":
            stack.append(last)
        elif mark and mark in ")]}" and stack:
            last = stack.pop()
    return list(names), groups


def parse(text: str | None) -> list[str]:
    """Ingredient names in label order, sub-ingredients included, repeats removed."""
    return parse_groups(text)[0]


@dataclass
class Comparison:
    kind: str                                   # see compare()
    added: list[str] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)
    lost_organic: list[str] = field(default_factory=list)   # still present, no longer called organic

    @property
    def is_real(self) -> bool:
        return self.kind in ("change", "rewrite")


def _same_thing(a: str, b: str) -> bool:
    """True when two names are probably one ingredient: 'SALT'/'SEA SALT', or a misspelling."""
    if DYE.search(a) or DYE.search(b):
        return a == b                           # RED 3 and RED 40 look alike but are not
    x, y = set(a.split()), set(b.split())
    if (x ^ y) & MEANINGFUL:
        return False
    if x <= y or y <= x:
        return True
    return SequenceMatcher(None, a.replace(" ", ""), b.replace(" ", "")).ratio() >= 0.84


def _split_joined(joined: str, names: set[str]) -> list[str]:
    """Undo a missing comma: 'SPINACH POWDER SALT' -> ['SPINACH POWDER', 'SALT'] if both are in names."""
    words, found = joined.split(), []

    def known(n):
        name = " ".join(words[:n])
        return next((v for v in (name, SYNONYMS.get(name)) if v in names), None)

    while words:
        size = next((n for n in range(len(words), 0, -1) if known(n)), 0)
        if not size:
            return []
        found.append(known(size))
        words = words[size:]
    return found if len(found) > 1 else []


def _only_detail(x: str, others: list[str], own_groups: dict, other_names: list[str], other_groups: dict) -> bool:
    """True when a leftover name reflects how the label is written rather than what is in the food."""
    if DYE.search(x):
        return False
    # A group name such as "CARAMEL (SUGAR, CREAM)". Its contents are compared on their own.
    # One item in brackets is usually a source, as in "WHEY (MILK)", so whey itself still counts.
    if len(own_groups.get(x, ())) > 1 or (x in own_groups and (x.startswith("VEGETABLE ") or "JUICE" in x)):
        return True
    # Contents newly spelled out: "TOMATO CONCENTRATE" became "TOMATO CONCENTRATE (WATER, TOMATO PASTE)".
    if any(x in kids and p in other_names and not other_groups.get(p) for p, kids in own_groups.items()):
        return True
    # A missing comma joined two names on one of the labels.
    return any(f" {x} " in f" {y} " or f" {y} " in f" {x} " for y in others if not set(x.split()) ^ set(y.split()) & MEANINGFUL)


def _cut_off(old: str, new: str) -> bool:
    """True when the shorter label is the start of the longer one and stops inside a name."""
    short, long = sorted((_clean(old).strip(), _clean(new).strip()), key=len)
    return len(short) > 80 and long.startswith(short) and bool(re.match(r" ?\w", long[len(short):]))


def organic_names(text: str) -> set[str]:
    """Ingredients with the word "organic" directly in their own name."""
    return {normalize(p) for p in SPLIT.split(_clean(text)) if p and re.search(r"\bORGANIC\b", p)}


def lost_organic(old: str, new: str, still_there: set[str]) -> list[str]:
    """Ingredients that were labeled organic and still appear, but no longer as organic.

    Many labels write "HONEY*" with a footnote saying "*organic". If the new label has any
    footnote mark we cannot tell, so nothing is reported.
    """
    if re.search(r"[*†‡+^•¹²]|\b(?:ALL|CERTIFIED) ORGANIC\b|\bORGANIC INGREDIENT", new.upper()):
        return []
    before, after = organic_names(old), organic_names(new)
    # "ORGANIC JUICES (ORANGE, MANGO)" covers everything inside the brackets.
    for group, inside in parse_groups(new)[1].items():
        if group in after:
            after = after | inside
    return [n for n in parse(old) if n in before and n in still_there and n not in after]


def compare(old: str | None, new: str | None) -> Comparison:
    """Classify the difference between two labels.

    blank    one side has no list       format   same ingredients, same order
    order    same ingredients moved     wording  only names or detail differ
    change   something added/removed    rewrite  little in common, maybe a different product
    cut_off  one label stops mid-word, so the missing part is a data error
    """
    (a, a_groups), (b, b_groups) = parse_groups(old), parse_groups(new)
    if not a or not b:
        return Comparison("blank")
    organic = lost_organic(old, new, set(b))
    if a == b:
        return Comparison("format", lost_organic=organic)
    if set(a) == set(b):
        return Comparison("order", lost_organic=organic)

    removed, added = [x for x in a if x not in set(b)], [x for x in b if x not in set(a)]
    for joined, separate, names in ((removed, added, set(b)), (added, removed, set(a))):
        for x in list(joined):
            if parts := _split_joined(x, names):
                joined.remove(x)
                separate[:] = [y for y in separate if y not in parts]
    for x in list(removed):
        match = next((y for y in added if _same_thing(x, y)), None)
        if match:
            removed.remove(x)
            added.remove(match)
    if _cut_off(old, new):
        return Comparison("cut_off")
    all_removed, all_added = removed, added
    removed = [x for x in all_removed if not _only_detail(x, all_added, a_groups, b, b_groups)]
    added = [x for x in all_added if not _only_detail(x, all_removed, b_groups, a, a_groups)]
    if not removed and not added:
        return Comparison("wording", lost_organic=organic)
    shared = len(set(a) & set(b)) / min(len(a), len(b))
    return Comparison("rewrite" if shared < 0.4 else "change", added, removed, organic)
