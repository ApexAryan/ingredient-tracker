# How the swaps were tested

Two ways to pick a healthier swap were compared. Both only pick products in the same category that grade clearly better.

- **Weighted:** a score built from name words, ingredients, type of food and nutrition, where rare words count more.
- **Simple:** the product whose name shares the most words, and the best grade when several share the same.

Each round drew 150 products graded C, D or E at random. An AI judged the two picks side by side in random order,
without being told which was which, and saved its answers before they were scored.

| Round | Same pick | No clear difference | Weighted better | Simple better | Chance of a gap this big by luck |
|---|---|---|---|---|---|
| 1 (`test.csv`) | 51 | 37 | 22 | 40 | 3% |
| 2 (`test2.csv`), after fixing what round 1 showed | 60 | 26 | 21 | 43 | 0.8% |

**The simple method won both times, so the site uses it.** Its picks are in these files as they were judged. The weighted
version is in commit `8a2bc29`.

The better swap is the one a shopper would more easily accept in place of the original: the same sort of food first,
then the same flavor or use, then the healthier of the two. When one side offered no swap, the other won only if its
pick was acceptable.

## What was added afterwards, and not tested this way

- A swap never adds meat or fish to a food that has none, and keeps claims such as "vegan" or "gluten free".
- A product with the same single ingredient, such as another brand's coconut oil, is not offered. The food is the same,
  so a better grade there comes from a label mistake. Meat is the exception, because leaner cuts really differ.
- A swap with a closeness score under 25 is left out. The number was chosen by looking at these same picks, and it is not
  precise: weak names also hide some good swaps.
- A swap with more than three times the calories per 100 g is left out. It is usually a dry form of the food, such as soup
  mix for canned soup, and grades compare equal weights.
- Between two equal swaps, the one with a newer label wins.

With these rules the first choice is unchanged for 273 of the 300 tested products, different for 13 and gone for 14.
Of the 9 picks judged to be a different food, 7 are gone or replaced. So are 11 of the 83 picks judged better than the other method's.

## Limits

- The AI that wrote the swap finder also judged it. No person checked the answers.
- The weighted method was the only one that said "no swap", so those pairs were not fully blind.
- `tune.csv` holds 60 other products that were used while building the weighted method.
