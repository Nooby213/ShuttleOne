#!/bin/bash
# Checks a running private site: SITE_PASSWORD=... deploy/check.sh <address>
# It signs in with one wrong and one right password, and changes no data.
set -euo pipefail
site=${1:?address}
password=${SITE_PASSWORD:?the password of the site}
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

fail() { echo "FAIL: $1"; exit 1; }
status() { curl --silent --max-time 60 --output "$work/body" --write-out '%{http_code}' "$@"; }

[ "$(curl --silent --max-time 60 --retry 24 --retry-delay 5 --retry-all-errors --fail \
  --output /dev/null --write-out '%{http_code}' "$site/healthz")" = 204 ] || fail "not healthy"

pages=(/ /tournaments /players/statistics /products /products/alerts /clubs /admin)

# Without the login nothing answers, whatever the kind of request.
for path in "${pages[@]}" /api/v1/meta /healthz/x /login/x "/tournaments?_rsc=1"; do
  [ "$(status "$site$path")" = 303 ] || fail "$path answers without a login"
  ! grep -q "<" "$work/body" || fail "$path sends more than the way to the login"
  [ "$(status --request POST --header 'Next-Action: 00' --data '' "$site$path")" = 401 ] \
    || fail "$path takes a POST without a login"
done
[ "$(status --cookie "__Host-session=9999999999.$(printf 'A%.0s' {1..43})" "$site/")" = 303 ] \
  || fail "a made-up session works"
[ "$(status --header 'x-middleware-subrequest: src/proxy:src/proxy:src/proxy:src/proxy:src/proxy' "$site/")" = 303 ] \
  || fail "the check can be skipped"
[ "$(status --data-urlencode "password=wrong" "$site/login")" = 401 ] || fail "a wrong password works"

# The password goes through a file, so it is not in the process list.
printf '%s' "$password" >"$work/password"
code=$(status --dump-header "$work/headers" --data-urlencode "password@$work/password" \
  --data-urlencode "next=//evil.test" "$site/login")
[ "$code" = 303 ] || fail "the password does not work ($code)"
tr -d '\r' <"$work/headers" | grep -qix 'location: /' || fail "the login leads to another site"
cookie=$(tr -d '\r' <"$work/headers" | sed -n 's/^set-cookie: \(__Host-session=[^;]*\);.*/\1/ip')

for path in "${pages[@]}"; do
  code=$(status --cookie "$cookie" "$site$path")
  [ "$code" = 200 ] || fail "$path answers $code after the login"
  if grep -q "데모 버전입니다" "$work/body"; then fail "$path shows demo data or cannot reach the API"; fi
done
[ "$(status --cookie "$cookie" "$site/api/v1/meta")" = 404 ] || fail "the API can be reached from outside"
echo "OK: $site"
