#!/usr/bin/env bash
set -euo pipefail

ROOT="${1:-$(cd "$(dirname "$0")/.." && pwd)}"
FILE="${2:?usage: restore_check.sh <root> <backup_file>}"
case "$FILE" in
  *.db)
    TMP="$(mktemp /tmp/ai_dev_restore_sqlite.XXXXXX.db)"
    cp "$FILE" "$TMP"; chmod 600 "$TMP"
    INTEG="$(sqlite3 "$TMP" "pragma integrity_check")"
    TABLES="$(sqlite3 "$TMP" "select count(*) from sqlite_master where type='table' and name not like 'sqlite_%'")"
    VER="$(sqlite3 "$TMP" "select version_num from alembic_version")"
    rm -f "$TMP"
    echo "RESTORE_CHECK=sqlite INTEGRITY=$INTEG TABLES=$TABLES ALEMBIC_VERSION=$VER"
    ;;
  *.dump.gz|*.gz)
    PG_CONTAINER="${PG_CONTAINER:-ai-dev-factory-v01-postgres-1}"
    TEMPDB="${RESTORE_TEMP_DB:-ai_dev_restore_check_db}"
    SQLTMP="$(mktemp /tmp/ai_dev_pg_restore.XXXXXX.sql)"
    gunzip -c "$FILE" > "$SQLTMP"; chmod 600 "$SQLTMP"
    umask 077
    docker exec -e PGPASSWORD="${POSTGRES_PASSWORD:-}" "$PG_CONTAINER" \
      psql -U "${POSTGRES_USER:-ai_dev_factory}" -d postgres \
      -c "DROP DATABASE IF EXISTS ${TEMPDB};" >/dev/null
    docker exec -e PGPASSWORD="${POSTGRES_PASSWORD:-}" "$PG_CONTAINER" \
      psql -U "${POSTGRES_USER:-ai_dev_factory}" -d postgres \
      -c "CREATE DATABASE ${TEMPDB};" >/dev/null
    docker exec -i "$PG_CONTAINER" bash -lc "cat > /tmp/restore.sql" < "$SQLTMP"
    docker exec -e PGPASSWORD="${POSTGRES_PASSWORD:-}" "$PG_CONTAINER" \
      psql -U "${POSTGRES_USER:-ai_dev_factory}" -d "$TEMPDB" \
      -f /tmp/restore.sql >/dev/null
    TABLES="$(docker exec -e PGPASSWORD="${POSTGRES_PASSWORD:-}" "$PG_CONTAINER" \
      psql -U "${POSTGRES_USER:-ai_dev_factory}" -d "$TEMPDB" \
      -Atc "select count(*) from pg_tables where schemaname='public';")"
    VER="$(docker exec -e PGPASSWORD="${POSTGRES_PASSWORD:-}" "$PG_CONTAINER" \
      psql -U "${POSTGRES_USER:-ai_dev_factory}" -d "$TEMPDB" \
      -Atc "select version_num from alembic_version;")"
    docker exec -e PGPASSWORD="${POSTGRES_PASSWORD:-}" "$PG_CONTAINER" \
      psql -U "${POSTGRES_USER:-ai_dev_factory}" -d postgres \
      -c "DROP DATABASE IF EXISTS ${TEMPDB};" >/dev/null
    docker exec "$PG_CONTAINER" rm -f /tmp/restore.sql >/dev/null || true
    rm -f "$SQLTMP"
    echo "RESTORE_CHECK=postgres TABLES=$TABLES ALEMBIC_VERSION=$VER TEMPDB_DROPPED=yes"
    ;;
  *)
    echo "RESTORE_CHECK=fail unknown_backup_format" >&2
    exit 1
esac
