#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
source "$SCRIPT_DIR/_common.sh"

APP_URL="${APP_URL:-http://127.0.0.1:8000}"
EMAIL="${EMAIL:-demo1@example.com}"
LANGUAGE_CODE="${LANGUAGE_CODE:-en-US}"
CONSENT_PERSONALIZATION="${CONSENT_PERSONALIZATION:-true}"
CONSENT_RESEARCH="${CONSENT_RESEARCH:-false}"
PACK_ID="${PACK_ID:-assistant_command}"
PROMPT_COUNT="${PROMPT_COUNT:-5}"
INCLUDE_TEMPLATES="${INCLUDE_TEMPLATES:-false}"
INIT_DB="${INIT_DB:-1}"
RUN_DB_MIGRATIONS="${RUN_DB_MIGRATIONS:-1}"
USER_ID="${USER_ID:-}"
RUN_DIR="${RUN_DIR:-runs/run-$(date +%Y%m%d%H%M%S)}"

require_cmd curl
require_cmd python

mkdir -p "$RUN_DIR"

if [[ "$INIT_DB" == "1" ]]; then
  echo "Creating database tables..."
  (
    cd "$REPO_ROOT"
    python -c "from app.db.init_db import create_all; create_all()"
  )
fi

if [[ "$RUN_DB_MIGRATIONS" == "1" ]]; then
  echo "Applying database migrations..."
  run_db_migrations "$REPO_ROOT"
fi

if [[ -z "$USER_ID" ]]; then
  echo "Creating user..."
  curl -fsS -X POST "$APP_URL/users" \
    -H "Content-Type: application/json" \
    -d "{
      \"email\": \"$EMAIL\",
      \"language_code\": \"$LANGUAGE_CODE\",
      \"consent_personalization\": $CONSENT_PERSONALIZATION,
      \"consent_research\": $CONSENT_RESEARCH
    }" > "$RUN_DIR/user.json"
  pretty_print "$RUN_DIR/user.json"
  USER_ID="$(json_get "$RUN_DIR/user.json" "id")"
else
  cat > "$RUN_DIR/user.json" <<JSON
{"id":"$USER_ID","email":"$EMAIL","language_code":"$LANGUAGE_CODE"}
JSON
fi

echo "Starting enrollment session..."
curl -fsS -X POST "$APP_URL/enrollment/$USER_ID/sessions" \
  -H "Content-Type: application/json" \
  -d "{
    \"prompt_count\": $PROMPT_COUNT,
    \"include_templates\": $INCLUDE_TEMPLATES,
    \"pack_id\": \"$PACK_ID\"
  }" > "$RUN_DIR/session.json"
pretty_print "$RUN_DIR/session.json"

SESSION_ID="$(json_get "$RUN_DIR/session.json" "session.id")"

python - "$RUN_DIR/session.json" "$APP_URL" "$RUN_DIR" "$USER_ID" "$SESSION_ID" <<'PY'
import json
import sys
from pathlib import Path

session_path = Path(sys.argv[1])
app_url = sys.argv[2]
run_dir = Path(sys.argv[3])
user_id = sys.argv[4]
session_id = sys.argv[5]
session_payload = json.loads(session_path.read_text(encoding="utf-8"))

bundle = {
    "app_url": app_url,
    "user_id": user_id,
    "session_id": session_id,
    "prompts": session_payload["prompts"],
}
(run_dir / "prompt_bundle.json").write_text(json.dumps(bundle, indent=2), encoding="utf-8")

lines = [
    f"User ID: {user_id}",
    f"Session ID: {session_id}",
    "",
    "Record one clip per prompt in this order.",
    "Save them as 1.wav, 2.wav, 3.wav, and so on in your clips directory.",
    "",
]
for index, prompt in enumerate(session_payload["prompts"], start=1):
    lines.append(f"{index}. [{prompt['prompt_id']}] {prompt['text']}")
(run_dir / "prompts.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
PY

echo
echo "Prompt bundle written to: $RUN_DIR/prompt_bundle.json"
echo "Readable prompt list written to: $RUN_DIR/prompts.txt"
echo "Next step:"
echo "  Record or reuse clips for these prompts in order as 1.wav, 2.wav, ... then run:"
echo "  RUN_DIR=$RUN_DIR CLIPS_DIR=clips ./scripts/upload_and_train.sh"
echo "  Use CLIP_EXTENSION=mp3 if your clips are 1.mp3, 2.mp3, ..."
