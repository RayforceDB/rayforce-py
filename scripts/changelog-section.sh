#!/usr/bin/env bash
# Print one version's section of CHANGELOG.md, heading included, and fail when
# there is none. The release workflow runs it before publishing, so a release
# without notes stops there, and again for the GitHub Release and the Zulip
# announcement, so all three read the same text.
#
# A heading is ## **`X.Y.Z`**, optionally followed by a date:
# ## **`X.Y.Z`** - 2026-12-06
set -euo pipefail

version="${1:?usage: $0 VERSION}"
root="$(cd "$(dirname "$0")/.." && pwd)"

awk -v heading="## **\`${version}\`**" '
  index($0, heading) == 1 { found = 1; on = 1; print; next }
  on && /^## / { exit }
  on { print }
  END { if (!found) { print "CHANGELOG.md has no section for " heading > "/dev/stderr"; exit 1 } }
' "$root/CHANGELOG.md"
