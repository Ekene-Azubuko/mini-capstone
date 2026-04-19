#!/bin/sh
set -e

if [ "${RUN_DB_MIGRATIONS:-1}" = "1" ]; then
  alembic upgrade head
fi

exec "$@"
