# Matching recalls to products by name

Many FDA recall notices give no barcode. A rule that matched them by brand, product name and package size was tried on
FDA recalls reported from 2013 to 2023, which were not used to write it. An AI read the first 100 matches, in random
order with at most two per recall, and judged whether the notice meant that product.

**82 of 100 were right.** The bar, set beforehand, was 90, so the rule is not used. Typical mistakes were another flavor
or size of the same brand. No person checked the answers.

The site ties a recall to a product only when its barcode is in the notice. For the rest it shows open recalls from the
same brand and asks the reader to check. `names.csv` holds the 100 matches.
