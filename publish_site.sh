#!/bin/sh
# Put the site online: uploads site/, with its data, to the gh-pages branch that GitHub Pages serves.
# The branch holds one commit that is replaced each time, so old data does not pile up.
# The weekly job passes the git address to push to.
set -eu
cd "$(dirname "$0")"
test -s site/data/products.json && test -s site/sitemap.xml || { echo "Run 'make site' first."; exit 1; }

# The weekly job on GitHub may have published newer data than this computer has.
updated='import json, sys; print(json.load(sys.stdin).get("updated", ""))'
ours=$(python3 -c "$updated" < site/data/summary.json)
live=$(curl -fsS --compressed "https://apexaryan.github.io/ingredient-tracker/data/summary.json?$(date +%s)" | python3 -c "$updated")
newest=$(printf '%s\n%s\n' "$ours" "$live" | sort | tail -1)
test "$newest" = "$ours" || { echo "The live site has records up to $live, newer than $ours here. Run 'make state update site' first."; exit 1; }

# GitHub Pages allows 1 GB.
size=$(du -sm site | cut -f1)
test "$size" -lt 900 || { echo "The site is $size MB, too close to GitHub's limit of 1 GB."; exit 1; }

remote=${1:-$(git remote get-url origin)}
name=$(git config user.name)
email=$(git config user.email)
copy=$(mktemp -d)

cp -R site/. "$copy"
cd "$copy"
touch .nojekyll # serve the files as they are
git init -q -b gh-pages
git config user.name "$name"
git config user.email "$email"
git add -A
git commit -q -m "Publish the site"
git push -q --force "$remote" gh-pages
rm -rf "$copy"
echo "Uploaded. GitHub takes a minute or two to update the site."
