#!/bin/bash
# Runs the sources that are due and prints counts only. The Actions log of this repository is
# public, so the collectors' own output, which can quote an error with its data, stays hidden.
# The reasons of a failure are on the site's /admin page.
set -uo pipefail
log=$(mktemp)
trap 'rm -f "$log"' EXIT

cd "$(dirname "$0")/../backend"
uv run --no-sync python -m app.collectors --due >"$log" 2>&1
result=$?

jq --raw-input --raw-output '
  fromjson? | select(.message == "collection finished")
  | "\(.source): \(.status), created \(.created), updated \(.updated), unchanged \(.unchanged), failed \(.failed)"
' "$log"
if [ $result -ne 0 ]; then
  echo "Finished with errors: $(grep -oE '^[A-Za-z_.]+(Error|Exception|NotAllowed)\b' "$log" | sort -u | paste -sd ' ')"
elif ! grep -q "collection finished" "$log"; then
  echo "Nothing is due."
fi
exit $result
