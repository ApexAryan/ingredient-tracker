#!/bin/sh
# Put the site online: uploads site/, with its data, to the gh-pages branch that GitHub Pages serves.
# The branch holds one commit that is replaced each time, so old data does not pile up.
set -eu
cd "$(dirname "$0")"
test -s site/data/products.json || { echo "Run 'make site' first."; exit 1; }

remote=$(git remote get-url origin)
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
echo "Uploaded. GitHub takes a minute or two to update the site."
