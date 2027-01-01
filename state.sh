#!/bin/sh
# The tables the weekly GitHub job needs, kept as files on the repo's "state" release. The newest three are kept.
#   ./state.sh get    download the newest copy into data/, for example to bring a computer up to date
#   ./state.sh put    upload the tables in data/
# Everything in it comes from USDA's public data or is already on the site.
set -eu
cd "$(dirname "$0")"
parts="silver/records silver/facts silver/ingredient_changes updates smartlabel/changes.json photos releases.json finished.json published.json"
newest() { gh release view state --json assets -q '[.assets[].name | select(endswith(".tar"))] | sort | reverse | .[]'; }

case "${1:-}" in
get)
  file=$(newest | head -1)
  test -n "$file" || { echo "No saved tables found."; exit 1; }
  mkdir -p data/state
  gh release download state -p "$file" -p "$file.sha256" -D data/state --clobber
  (cd data/state && shasum -a 256 -c "$file.sha256")
  # Delta tables must not be mixed with an older copy's files.
  rm -rf data/silver/records data/silver/facts data/silver/ingredient_changes
  tar -xf "data/state/$file" -C data
  rm -r data/state
  echo "Loaded $file"
  ;;
put)
  for p in $parts; do test -e "data/$p" || { echo "data/$p is missing"; exit 1; }; done
  file="tables-$(date -u +%Y-%m-%d-%H%M).tar"
  mkdir -p data/state
  (cd data && COPYFILE_DISABLE=1 tar -cf "state/$file" $parts)
  (cd data/state && shasum -a 256 "$file" > "$file.sha256")
  gh release view state > /dev/null 2>&1 || gh release create state --latest=false -t "Tables for the weekly update" \
    -n "Used by the weekly job (.github/workflows/updates.yml). The newest three copies are kept."
  gh release upload state "data/state/$file.sha256" "data/state/$file"
  rm -r data/state
  newest | tail -n +4 | while read -r old; do
    gh release delete-asset state "$old" -y
    gh release delete-asset state "$old.sha256" -y
  done
  echo "Saved $file"
  ;;
*) sed -n 2,5p "$0"; exit 1 ;;
esac
