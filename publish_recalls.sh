#!/bin/sh
# Put a recall result online: ./publish_recalls.sh <folder> <git address>
# The "recalls" branch holds one commit that is replaced each time. The site reads it from there.
set -eu
for f in status recalls alerts; do test -s "$1/$f.json" || { echo "$1/$f.json is missing"; exit 1; }; done
name=$(git config user.name)
email=$(git config user.email)
copy=$(mktemp -d)
cp "$1/status.json" "$1/recalls.json" "$1/alerts.json" "$copy"
cd "$copy"
git init -q -b recalls
git config user.name "$name"
git config user.email "$email"
git add -A
git commit -q -m "Recalls checked $(date -u +%F)"
git push -q --force "$2" recalls
echo "Uploaded. The site shows it within a few minutes."
