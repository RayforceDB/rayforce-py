#!/usr/bin/env bash
# Open the pull request that sets VERSION on dev: a branch off dev's head with
# the version bumped in pyproject.toml, setup.py and rayforce/__init__.py, and
# the changelog's ## **Unreleased** entries moved under ## **`VERSION`** - <today>.
#
# dev only takes pull requests, so this commit goes through one like any
# other. Once it is merged, `make ship` opens the dev -> master pull request,
# and that one's merge starts .github/workflows/build-wheels.yml.
set -euo pipefail

version="${1:-}"
# PEP 440: X.Y.Z, optionally aN, bN or rcN.
if ! grep -qE '^[0-9]+\.[0-9]+\.[0-9]+((a|b|rc)[0-9]+)?$' <<<"$version"; then
  echo "usage: make release VERSION=X.Y.Z   (or X.Y.ZaN, X.Y.ZbN, X.Y.ZrcN)" >&2
  exit 2
fi

cd "$(dirname "$0")/.."
die() { echo "$1" >&2; exit 1; }

[ -z "$(git status --porcelain --untracked-files=no)" ] || die "the working tree has changes; commit or stash them first"
git fetch --quiet origin dev
if git ls-remote --exit-code --tags origin "refs/tags/$version" >/dev/null; then
  die "tag $version already exists on origin"
fi
current="$(git show origin/dev:pyproject.toml | sed -n 's/^version = "\(.*\)"$/\1/p' | head -1)"
[ "$current" != "$version" ] || die "dev is already at $version"

# What is released must be written down: stop if nothing sits under Unreleased.
entries="$(git show origin/dev:CHANGELOG.md | awk '/^## \*\*Unreleased\*\*$/ { on = 1; next } /^## / { on = 0 } on && /^- /' | wc -l)"
[ "$entries" -gt 0 ] || die "CHANGELOG.md has no entries under '## **Unreleased**'"

git switch --quiet -c "release/$version" origin/dev

# -i.bak, then remove: the one spelling of in-place sed that GNU and BSD share.
sed -i.bak "s/^version = \"$current\"\$/version = \"$version\"/" pyproject.toml rayforce/__init__.py
sed -i.bak "s/version=\"$current\"/version=\"$version\"/" setup.py
sed -i.bak "s/^## \*\*Unreleased\*\*\$/## **\`$version\`** - $(date -u +%Y-%m-%d)/" CHANGELOG.md
rm pyproject.toml.bak rayforce/__init__.py.bak setup.py.bak CHANGELOG.md.bak

[ "$(grep -l "\"$version\"" pyproject.toml setup.py rayforce/__init__.py | wc -l)" -eq 3 ] \
  || die "the version is not in all three of pyproject.toml, setup.py and rayforce/__init__.py; their layout changed"
notes="$(./scripts/changelog-section.sh "$version" | tail -n +2)"

git commit --quiet -am "release: $version"
git push --quiet -u origin "release/$version"
gh pr create --base dev --label skip-changelog --title "release: $version" --body "$notes

---
After the merge, \`make ship\` opens the \`dev\` -> \`master\` pull request; merging that one publishes."
echo "Next: get the pull request merged, then run: make ship"
