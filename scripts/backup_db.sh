#!/usr/bin/env bash
set -euo pipefail

ROOT="${1:-$(cd "$(dirname "$0")/.." && pwd)}"
TS="$(date -u +%Y%m%dT%H%M%SZ)"
OUTDIR="$ROOT/.backups"
mkdir -p "$OUTDIR"; chmod 700 "$OUTDIR"

if [ -n "${APP_DATABASE_URL:-}" ]; then
  PG_CONTAINER="${PG_CONTAINER:-ai-dev-factory-v01-postgres-1}"
  OUT="$OUTDIR/ai_dev_factory_pg_${TS}.dump.gz"
  umask 077
  docker exec -e PGPASSWORD="${POSTGRES_PASSWORD:-}" "$PG_CONTAINER" \
    pg_dump -U "${POSTGRES_USER:-ai_dev_factory}" -d "${POSTGRES_DB:-ai_dev_factory}" \
    | gzip > "$OUT"
  SIZE="$(stat -f%z "$OUT")"
  echo "BACKUP_BACKEND=postgres FILE=$OUT SIZE=$SIZE CONTAINER=$PG_CONTAINER"
else
  DB="$ROOT/.data/app.db"
  OUT="$OUTDIR/ai_dev_factory_sqlite_${TS}.db"
  umask 077
  sqlite3 "$DB" ".backup '$OUT'"
  SIZE="$(stat -f%z "$OUT")"
  TABLES="$(sqlite3 "$OUT" "select count(*) from sqlite_master where type='table' and name not like 'sqlite_%'")"
  VER="$(sqlite3 "$OUT" "select version_num from alembic_version")"
  echo "BACKUP_BACKEND=sqlite FILE=$OUT SIZE=$SIZE TABLES=$TABLES ALEMBIC_VERSION=$VER"
fi
