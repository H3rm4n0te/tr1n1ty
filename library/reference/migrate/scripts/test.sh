#!/usr/bin/env bash
# Usage: scripts/test.sh [mix test arguments...]
#
# Starts a throwaway PostgreSQL cluster (unix socket only, no TCP, trust auth, server
# timezone UTC) in a temporary directory, creates the database `billing`, runs
# `mix test` against it, then stops the cluster and deletes it (also on failure or Ctrl-C).
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH="$HOME/.local/bin:$PATH"
export MIX_ENV=test HEX_OFFLINE=1

port=54329
tmp=$(mktemp -d /tmp/billing-pg.XXXXXX)
cleanup() {
  pg_ctl -D "$tmp/data" -m immediate stop >/dev/null 2>&1 || true
  rm -rf "$tmp"
}
trap cleanup EXIT
trap 'exit 130' INT TERM

initdb -D "$tmp/data" -U postgres --auth=trust -E UTF8 --locale=C >"$tmp/initdb.log" 2>&1 ||
  { cat "$tmp/initdb.log"; exit 1; }
pg_ctl -D "$tmp/data" -l "$tmp/postgres.log" -w -t 60 \
  -o "-c listen_addresses='' -k $tmp -p $port -c timezone=UTC -c fsync=off -c synchronous_commit=off -c full_page_writes=off -c max_connections=100" \
  start >/dev/null
createdb -h "$tmp" -p "$port" -U postgres billing

export BILLING_DB_SOCKET_DIR="$tmp" BILLING_DB_PORT="$port"
mix test "$@"
