#!/usr/bin/env bash

require_cmd() {
  if ! command -v "$1" >/dev/null 2>&1; then
    echo "Missing required command: $1" >&2
    exit 1
  fi
}

json_get() {
  local file="$1"
  local expr="$2"
  python - "$file" "$expr" <<'PY'
import json
import sys

def get_value(data, expr):
    value = data
    for part in expr.split('.'):
        if part.isdigit():
            value = value[int(part)]
        else:
            value = value[part]
    return value

path = sys.argv[1]
expr = sys.argv[2]
with open(path, "r", encoding="utf-8") as fh:
    data = json.load(fh)
value = get_value(data, expr)
if isinstance(value, bool):
    print("true" if value else "false")
elif value is None:
    print("")
else:
    print(value)
PY
}

pretty_print() {
  local file="$1"
  python -m json.tool "$file"
}

run_db_migrations() {
  local repo_root="${1:-.}"
  (
    cd "$repo_root"
    python -m alembic upgrade head
  )
}
