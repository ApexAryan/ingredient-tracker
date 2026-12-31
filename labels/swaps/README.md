# How the swaps were tested

150 products graded C, D or E were drawn at random (`test.csv`). For each one, the swap finder and a simple
method (the better-graded product in the same category that shares the most words) each picked one swap.
An AI judged the picks side by side in random order, without being told which was which, and saved its answers
(`test_answers.csv`) before they were scored.

The better swap is the one a shopper would more easily accept in place of the original: the same sort of food
first, then the same flavor or use, then the healthier of the two. `=` means no clear difference. When one side
offered no swap, the other won only if its pick was acceptable, and "no swap" won if the pick was a different food.

The simple method almost always offers something, so "no swap" gave away which side was the swap finder.
`tune.csv` holds 60 other products that were used to improve the swap finder.
