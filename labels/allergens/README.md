# New allergen alerts

An alert says a product's newer label lists an allergen that the label before it did not mention. An AI read the old and
new label of 100 random alerts at a time and judged whether that was true. The bar, set beforehand, was 90.

| Round | Right, of 100 | What was fixed afterwards |
|---|---|---|
| 1 | about 70 | Soybean oil written in many ways, old labels that were cut off |
| 2 | 88 | Text run together, vegan cheese, statements about shared equipment |
| 3 | 81 | "Free of milk" lists, soy shortening, labels missing their start. An added ingredient now has to name the allergen |
| 4 | **93** | Oyster mushrooms, graham flavor, vegan ghee, butter lettuce |

Each round used alerts not seen before, but the rules were changed between rounds, so 93 may be a little optimistic. The
last fixes came after round 4 and were not scored again. No person checked the answers.

Rounds 1 to 4 used USDA labels. For alerts that compare a USDA label with a newer SmartLabel one, the AI also read 50 of
the 65, and none was clearly wrong.

An alert compares two labels. It does not prove the recipe changed: the older label may have been incomplete.
`alerts.csv` holds round 4.
