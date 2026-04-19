#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
source "$SCRIPT_DIR/_common.sh"

RUN_DIR="${RUN_DIR:-}"
PROMPT_BUNDLE="${PROMPT_BUNDLE:-}"
CLIPS_DIR="${CLIPS_DIR:-clips}"
CLIP_EXTENSION="${CLIP_EXTENSION:-${CLIPS_EXTENSION:-wav}}"
PROMPT_TYPE="${PROMPT_TYPE:-scripted}"
DEVICE_TYPE="${DEVICE_TYPE:-local_mic}"
ENVIRONMENT_TYPE="${ENVIRONMENT_TYPE:-quiet_room}"
RUN_INFERENCE="${RUN_INFERENCE:-1}"
TRAIN_MODE="${TRAIN_MODE:-auto}" # auto | inline | queue | none
RUN_LOCAL_WORKER="${RUN_LOCAL_WORKER:-1}"
FALLBACK_INLINE_TRAIN="${FALLBACK_INLINE_TRAIN:-1}"
RUN_DB_MIGRATIONS="${RUN_DB_MIGRATIONS:-1}"

require_cmd curl
require_cmd python

if [[ -z "$PROMPT_BUNDLE" ]]; then
  if [[ -z "$RUN_DIR" ]]; then
    echo "Set RUN_DIR or PROMPT_BUNDLE before running this script." >&2
    exit 1
  fi
  PROMPT_BUNDLE="$RUN_DIR/prompt_bundle.json"
fi

if [[ ! -f "$PROMPT_BUNDLE" ]]; then
  echo "Prompt bundle not found: $PROMPT_BUNDLE" >&2
  exit 1
fi

if [[ -z "$RUN_DIR" ]]; then
  RUN_DIR="$(cd "$(dirname "$PROMPT_BUNDLE")" && pwd)"
fi

if [[ "$RUN_DB_MIGRATIONS" == "1" ]]; then
  echo "Applying database migrations..."
  run_db_migrations "$REPO_ROOT"
fi

APP_URL="$(json_get "$PROMPT_BUNDLE" "app_url")"
USER_ID="$(json_get "$PROMPT_BUNDLE" "user_id")"
SESSION_ID="$(json_get "$PROMPT_BUNDLE" "session_id")"
PROMPT_COUNT="$(python - "$PROMPT_BUNDLE" <<'PY'
import json
import sys
with open(sys.argv[1], "r", encoding="utf-8") as fh:
    bundle = json.load(fh)
print(len(bundle["prompts"]))
PY
)"

echo "Uploading clips from $CLIPS_DIR using prompt bundle $PROMPT_BUNDLE ..."
FIRST_ACCEPTED_RECORDING_ID=""
ACCEPTED_COUNT=0
for ((i=0; i<PROMPT_COUNT; i++)); do
  clip_path="$CLIPS_DIR/$((i + 1)).$CLIP_EXTENSION"
  if [[ ! -f "$clip_path" ]]; then
    echo "Missing clip: $clip_path" >&2
    exit 1
  fi

  prompt_id="$(json_get "$PROMPT_BUNDLE" "prompts.$i.prompt_id")"
  prompt_text="$(json_get "$PROMPT_BUNDLE" "prompts.$i.text")"
  response_file="$RUN_DIR/recording_$((i + 1)).json"

  echo "Uploading $clip_path for prompt $prompt_id"
  curl -fsS -X POST "$APP_URL/enrollment/$USER_ID/recordings" \
    -F "session_id=$SESSION_ID" \
    -F "prompt_id=$prompt_id" \
    -F "prompt_type=$PROMPT_TYPE" \
    -F "prompt_text=$prompt_text" \
    -F "device_type=$DEVICE_TYPE" \
    -F "environment_type=$ENVIRONMENT_TYPE" \
    -F "file=@$clip_path;type=audio/$CLIP_EXTENSION" > "$response_file"
  pretty_print "$response_file"

  accepted="$(json_get "$response_file" "accepted_for_training")"
  if [[ "$accepted" == "true" ]]; then
    ACCEPTED_COUNT=$((ACCEPTED_COUNT + 1))
    if [[ -z "$FIRST_ACCEPTED_RECORDING_ID" ]]; then
      FIRST_ACCEPTED_RECORDING_ID="$(json_get "$response_file" "id")"
    fi
  fi
done

echo "Accepted clips uploaded: $ACCEPTED_COUNT / $PROMPT_COUNT"

echo "Enrollment progress..."
curl -fsS "$APP_URL/enrollment/$USER_ID/progress" > "$RUN_DIR/progress.json"
pretty_print "$RUN_DIR/progress.json"

echo "Adapter refresh status..."
curl -fsS "$APP_URL/adapters/$USER_ID/status" > "$RUN_DIR/adapter_status.json"
pretty_print "$RUN_DIR/adapter_status.json"
AUTO_JOB_ID="$(json_get "$RUN_DIR/adapter_status.json" "job_id")"

run_local_worker_and_fetch_job() {
  local job_id="$1"
  if [[ "$RUN_LOCAL_WORKER" == "1" ]]; then
    echo "Running one queued training job locally..."
    python -c "from app.workers.training_worker import run_training_queue_worker; run_training_queue_worker(max_jobs=1)"
  else
    echo "Skipping local worker because RUN_LOCAL_WORKER=$RUN_LOCAL_WORKER"
  fi

  echo "Fetching final job state..."
  curl -fsS "$APP_URL/adapters/jobs/$job_id" > "$RUN_DIR/job_final.json"
  pretty_print "$RUN_DIR/job_final.json"
}

run_inline_training() {
  echo "Running inline adapter training..."
  curl -fsS -X POST "$APP_URL/adapters/$USER_ID/train" > "$RUN_DIR/train.json"
  pretty_print "$RUN_DIR/train.json"
}

case "$TRAIN_MODE" in
  auto)
    if [[ -n "$AUTO_JOB_ID" ]]; then
      echo "Using auto-enqueued training job: $AUTO_JOB_ID"
      run_local_worker_and_fetch_job "$AUTO_JOB_ID"
    elif [[ "$FALLBACK_INLINE_TRAIN" == "1" ]]; then
      echo "No auto-enqueued job found; falling back to inline training."
      run_inline_training
    else
      echo "No auto-enqueued job found; skipping training because FALLBACK_INLINE_TRAIN=$FALLBACK_INLINE_TRAIN."
    fi
    ;;
  queue)
    if [[ -n "$AUTO_JOB_ID" ]]; then
      echo "Using existing auto-enqueued training job: $AUTO_JOB_ID"
      JOB_ID="$AUTO_JOB_ID"
    else
      echo "Creating and enqueueing training job..."
      curl -fsS -X POST "$APP_URL/adapters/$USER_ID/jobs?enqueue=true" > "$RUN_DIR/job.json"
      pretty_print "$RUN_DIR/job.json"
      JOB_ID="$(json_get "$RUN_DIR/job.json" "id")"
    fi
    run_local_worker_and_fetch_job "$JOB_ID"
    ;;
  inline)
    run_inline_training
    ;;
  none)
    echo "Skipping training because TRAIN_MODE=none."
    ;;
  *)
    echo "Unknown TRAIN_MODE=$TRAIN_MODE. Use auto, inline, queue, or none." >&2
    exit 1
    ;;
esac

echo "Final adapter refresh status..."
curl -fsS "$APP_URL/adapters/$USER_ID/status" > "$RUN_DIR/adapter_status_final.json"
pretty_print "$RUN_DIR/adapter_status_final.json"

echo "Voice profile..."
curl -fsS "$APP_URL/users/$USER_ID/voice-profile" > "$RUN_DIR/voice_profile.json"
pretty_print "$RUN_DIR/voice_profile.json"

if [[ "$RUN_INFERENCE" == "1" && -n "$FIRST_ACCEPTED_RECORDING_ID" ]]; then
  echo "Running inference on first accepted recording..."
  curl -fsS -X POST "$APP_URL/inference/$USER_ID/recordings/$FIRST_ACCEPTED_RECORDING_ID" > "$RUN_DIR/inference.json"
  pretty_print "$RUN_DIR/inference.json"
else
  echo "Skipping inference because no accepted recording was captured."
fi

echo "Upload and training flow complete."
echo "Run directory: $RUN_DIR"
echo "User ID: $USER_ID"
echo "Session ID: $SESSION_ID"
