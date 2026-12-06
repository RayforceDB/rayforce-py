#!/usr/bin/env bash
# Usage: ZULIP_BOT_API_KEY=... ./announce-release.sh VERSION [DEBUG]
#
# Posts the version's changelog section to the Zulip stream Announcements.
# Pass DEBUG=1 to print the message instead of sending it.
set -euo pipefail

VERSION="${1:?usage: $0 VERSION [DEBUG]}"
DEBUG="${2:-}"
root="$(cd "$(dirname "$0")/.." && pwd)"

SECTION="$("$root/scripts/changelog-section.sh" "$VERSION")"

# PEP 440 pre-releases: 2.5.0a1, 2.5.0b1, 2.5.0rc1.
LABEL=""
case "$VERSION" in
  *rc[0-9]*) LABEL="[RC] " ;;
  *a[0-9]*)  LABEL="[ALPHA] " ;;
  *b[0-9]*)  LABEL="[BETA] " ;;
esac

CONTENT="**${LABEL}New Rayforce-Py Version is Released!**

${SECTION}"

if [ "$DEBUG" = 1 ]; then
  echo "$CONTENT"
  exit 0
fi
[ -n "${ZULIP_BOT_API_KEY:-}" ] || { echo "Error: ZULIP_BOT_API_KEY is not set" >&2; exit 1; }

# The key goes to curl on stdin (-K -), so it is in no process's arguments. The
# text is URL-encoded: sent with -d, an `&` or `+` in a changelog entry would cut
# or change the message. --fail-with-body prints Zulip's reason on a rejection.
curl --fail-with-body -sS -X POST https://rayforcedb.zulipchat.com/api/v1/messages \
  -K - <<<"user = \"releases-bot@rayforcedb.zulipchat.com:${ZULIP_BOT_API_KEY}\"" \
  -d type=stream \
  -d "to=Announcements" \
  -d topic="Rayforce-Py" \
  --data-urlencode "content=${CONTENT}"
echo
echo "Announcement sent to Zulip"
