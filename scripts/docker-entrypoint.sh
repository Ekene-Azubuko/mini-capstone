#!/bin/sh
set -e

if [ "${RUN_DB_BOOTSTRAP:-1}" = "1" ]; then
  python -m app.db.init_db
fi

if [ "${RUN_DB_MIGRATIONS:-1}" = "1" ]; then
  alembic upgrade head
fi

exec "$@"
