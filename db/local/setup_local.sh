#!/usr/bin/env bash
# Creates a local dev/test database that mimics Supabase. Requires a local
# PostgreSQL superuser (default: postgres). Usage: ./db/local/setup_local.sh
set -euo pipefail
DB=${DB:-astroveda_dev}
APP_USER=${APP_USER:-astroveda}
APP_PASS=${APP_PASS:-devpass}
HERE=$(cd "$(dirname "$0")" && pwd)
psql -v ON_ERROR_STOP=1 -c "do \$\$ begin create role $APP_USER login password '$APP_PASS'; exception when duplicate_object then null; end \$\$;"
psql -c "create database $DB owner $APP_USER" || true
psql -v ON_ERROR_STOP=1 -q -d "$DB" -f "$HERE/supabase_stub.sql" -f "$HERE/../migrations/001_init.sql"
psql -v ON_ERROR_STOP=1 -q -d "$DB" -c "grant authenticated to $APP_USER; grant anon to $APP_USER; grant insert, select on auth.users to $APP_USER;"
echo "Ready: postgresql://$APP_USER:$APP_PASS@localhost:5432/$DB"
