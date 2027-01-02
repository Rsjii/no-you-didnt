#!/usr/bin/env bash
# scripts/site_and_pr.sh OUT SITE MESSAGE: the pages and badges in OUT to the checked-out site SITE (gh-pages) in one
# commit, and OUT/entries/*.json to the branch server-checks, into one open pull request a person merges.
# Needs GH_TOKEN and REPO. Used by the seed-scan and claim workflows; nothing here runs a submitted package.
set -euo pipefail
OUT=$1 SITE=$2 MSG=$3 BRANCH=server-checks
git config --global user.name "github-actions[bot]"
git config --global user.email "41898282+github-actions[bot]@users.noreply.github.com"
if ls "$OUT"/check-*.html > /dev/null 2>&1; then
  mkdir -p "$SITE/badges" "$SITE/checks"
  cp "$OUT"/check-*.html "$SITE/" && cp "$OUT"/badges/*.json "$SITE/badges/" && cp "$OUT"/checks/*.json "$SITE/checks/"
  if [ -f "$OUT/server-index.json" ]; then cp "$OUT/server-index.json" "$SITE/"; fi  # the board adds the servers it lists
  (cd "$SITE" && git add -A && { git diff --cached --quiet || { git commit -q -m "$MSG" && git push -q; }; })
fi
ls "$OUT"/entries/*.json > /dev/null 2>&1 || exit 0
WORK=$(mktemp -d)
git clone -q "https://x-access-token:${GH_TOKEN}@github.com/${REPO}.git" "$WORK"
cd "$WORK"
if git ls-remote --exit-code --heads origin "$BRANCH" > /dev/null; then git switch -q "$BRANCH"; else git switch -q -c "$BRANCH"; fi
mkdir -p results/checks && cp "$OUT"/entries/*.json results/checks/
git add -A
git diff --cached --quiet && exit 0
git commit -q -m "$MSG" && git push -q origin "$BRANCH"
if [ -z "$(gh pr list -R "$REPO" --head "$BRANCH" --state open --json number --jq '.[0].number')" ]; then
  gh pr create -R "$REPO" --head "$BRANCH" --base main --title "Server checks" \
    --body "Entries from the seed scan, the add-a-server form and claims. Each page and badge is already live; merging adds them to the board table." > /dev/null
fi
