#!/bin/bash
# Checks a running public demo: deploy/check.sh <address>
set -euo pipefail
site=${1:?address}

fail() { echo "FAIL: $1"; exit 1; }
status() { curl --silent --max-time 60 --output /dev/null --write-out '%{http_code}' "$site$1"; }

curl --silent --fail --max-time 60 --retry 24 --retry-delay 5 --retry-all-errors "$site/healthz" >/dev/null \
  || fail "the site did not become healthy"

for path in / /tournaments /players/statistics /products; do
  page=$(curl --silent --fail --max-time 60 "$site$path") || fail "$path did not open"
  grep -q "데모 버전입니다" <<<"$page" || fail "$path does not say that the data is synthetic"
done
grep -q "가상" <<<"$(curl --silent --fail --max-time 60 "$site/tournaments")" || fail "no tournaments"

# Nobody logs in, so management and club members must not exist here.
for path in /admin /clubs /products/alerts; do
  [ "$(status "$path")" = 404 ] || fail "$path is open to visitors"
done
for path in /api/v1/meta /api/v1/admin/sources /api/v1/clubs; do
  [ "$(status "$path")" = 404 ] || fail "the API is reachable at $path"
done
curl --silent --head --max-time 60 "$site/" | grep -qi '^x-robots-tag: noindex' || fail "search engines are allowed"
echo "OK: $site"
