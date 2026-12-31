"""Finds labels that list an allergen the label before them did not mention.

The words are in site/allergens.js, so this and the website's dietary check always agree.
"""
import json
import re
from pathlib import Path

RULES = json.loads(Path("site/allergens.js").read_text(encoding="utf-8").split("\nexport default ", 1)[1].strip().rstrip(";"))
find = lambda pattern: re.compile(pattern, re.I | re.A)  # letters and word ends as JavaScript sees them
DENIED, TRACES = find(RULES["denied"]), find(RULES["traces"])
NO_LIST = re.compile(r"see (?:the )?(?:package|label)", re.I)
# LOOSE also finds words run together, such as "SOYLECITHIN". It is only used to decide that the old label had it.
LOOSE = {name: find(r["no"].replace(r"\b", "")) for name, r in RULES["allergens"].items()}
WORDS = {name: (find(r["no"]), find(r["maybe"]) if "maybe" in r else None, [find(RULES["alike"].get(x, x)) for x in r.get("ignore", [])])
         for name, r in RULES["allergens"].items()}


def listed(label: str) -> tuple[set[str], set[str]]:
    """The allergens a label lists, and all it so much as mentions: "may contain milk", or a word like "margarine"."""
    text = label.replace("’", "'")
    traces = " ".join(m[0] for m in TRACES.finditer(text))
    text = DENIED.sub(" ", TRACES.sub(" ", text))
    sure, mentioned = set(), set()
    for name, (no, maybe, ignore) in WORDS.items():
        body, trace = text, traces
        for pattern in ignore:
            body, trace = pattern.sub(" ", body), pattern.sub(" ", trace)
        if no.search(body):
            sure.add(name)
        if name in sure or LOOSE[name].search(body) or (maybe and maybe.search(body)) or no.search(trace):
            mentioned.add(name)
    return sure, mentioned


letters = lambda text: re.sub(r"[^a-z0-9]", "", text.lower())
LONGEST = 6  # words in an ingredient's name; anything longer is a sentence
LAST = 20  # letters at the end of the old label to look for in the new one


def cut_off(old: str, new: str) -> bool:
    """Whether the old label may be missing its start or end, so what else is on the new one need not be new."""
    if letters(new).find(letters(old)[:LAST]) > 40:
        return True  # it starts partway through
    if len(new) <= len(old):
        return False
    if old.count("(") + old.count("[") > old.count(")") + old.count("]"):
        return True
    if re.search(r"[.*†)\]]\s*$", old):
        return letters(old)[-LAST:] in letters(new)[:-1] and not re.search(r"[.*†]\s*$", old)
    last = re.split(r"[^\w]+", old.strip())[-1]
    return letters(old)[-LAST:] in letters(new)[:-1] or bool(last and re.search(rf"\b{re.escape(last)}\w", new, re.I) and not re.search(rf"\b{re.escape(last)}\b", new, re.I))


def new_allergens(old: str | None, new: str | None, added: list[str]) -> list[str]:
    """Allergens the new label lists and the old one did not mention, in the order of the rule file.

    One of the added ingredients has to name it, because the text around a list ("free of milk") can mislead.
    """
    if not old or not new or NO_LIST.match(old):
        return []
    before, now = listed(old)[1], listed(new)[0]
    named = set().union(*(listed(x)[0] for x in added if len(x.split()) <= LONGEST))
    found = [name for name in WORDS if name in now & named and name not in before]
    return [] if found and cut_off(old, new) else found
