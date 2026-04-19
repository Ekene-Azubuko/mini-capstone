# YOICE

YOICE is a personalized speech recognition application stack using:
- FastAPI
- PostgreSQL
- Redis
- local object storage abstraction
- NeMo ASR integration point
- shared base model plus per-user adapter artifacts

This repository is intentionally built so batch transcription works first while streaming can be added later.

## Local Setup

Use Python `3.11`.

Create a virtual environment and install the runtime stack:

```bash
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

If you also want tests and linting tools:

```bash
pip install -r requirements-dev.txt
```

Minimum infrastructure for running the app:

- PostgreSQL
- Redis

The checked-in shell environment used during development here was missing almost the entire Python runtime stack, including `pydantic`, `fastapi`, `sqlalchemy`, `torch`, `torchaudio`, `nemo`, and the test tools. Installing the requirements files above is the first step before trying the API, training jobs, or tests.

Create your local env file before starting the app:

```bash
cp .env.example .env
```

The local prompt/upload scripts run Alembic migrations by default so existing development databases pick up new columns. Set `RUN_DB_MIGRATIONS=0` only when you intentionally want to skip that step.

For a fast smoke test of the whole flow, the checked-in `.env.example` uses permissive audio acceptance settings and adapter refresh thresholds of 5 accepted clips and 15 accepted audio seconds. Restart the API after changing `.env`, because settings are loaded at process start.

## Run The Full Docker Stack

The project now has Docker packaging for both the FastAPI backend and the YOICE React dashboard. This is the closest local match to a simple DigitalOcean Droplet deployment.

Create your environment file:

```bash
cp .env.example .env
```

Then start the full stack:

```bash
docker compose up -d --build
```

This starts:

- `caddy`: public HTTPS entrypoint for `https://minicapstone.duckdns.org`
- `frontend`: nginx serving the built YOICE dashboard on the private Docker network
- `backend`: FastAPI internally and on local `127.0.0.1:8000`
- `worker`: Redis-backed adapter-training worker
- `postgres`: PostgreSQL with data persisted under `./var/postgres`
- `redis`: Redis with append-only data persisted under `./var/redis`

Public browser traffic enters through Caddy on ports `80` and `443`. Caddy
automatically requests and renews the TLS certificate for
`minicapstone.duckdns.org`, then reverse-proxies traffic to the frontend nginx
container. The frontend calls the backend through `/api`, so deployed browser
traffic stays on one public origin and microphone recording can work over HTTPS.
The frontend nginx container proxies `/api/*` to the backend container.
Backend, Postgres, and Redis are bound to `127.0.0.1` on the host for local
debugging and are not meant to be public internet services.

Useful commands:

```bash
docker compose logs -f backend
docker compose logs -f worker
docker compose logs -f caddy
docker compose ps
docker compose down
```

If `frontend` fails with `dependency backend failed to start`, check the backend
first:

```bash
docker compose ps
docker compose logs --tail=200 backend
```

That message means the backend container did not answer `/health` before Docker
marked it unhealthy. On small servers the first backend start can be slow because
the image imports the Python ML stack and runs database setup. The Docker
entrypoint first bootstraps any missing tables, then runs Alembic migrations.
This matters on a fresh deployment because this MVP's migration history starts
after the original schema. The Compose healthcheck includes a startup grace
period, but a real traceback in the backend logs should be fixed before
restarting the frontend.

For a DigitalOcean Droplet, install Docker and the Compose plugin, clone the repo, create `.env`, set production values such as `CADDY_SITE_ADDRESS=minicapstone.duckdns.org`, `POSTGRES_PASSWORD=<strong-password>`, and `CORS_ORIGINS=https://minicapstone.duckdns.org`, then run `docker compose up -d --build`. Keep `./var/postgres`, `./var/redis`, `./var/storage`, `./var/models`, and `./var/caddy` on persistent disk.

Before starting Caddy, make sure the DuckDNS record for
`minicapstone.duckdns.org` points to the Droplet's public IP and the firewall
allows inbound `80/tcp` and `443/tcp`:

```bash
sudo ufw allow 80/tcp
sudo ufw allow 443/tcp
sudo ufw allow OpenSSH
sudo ufw status
```

Then open:

```text
https://minicapstone.duckdns.org
```

For DigitalOcean App Platform, use the backend `Dockerfile` for the API and worker components, use `ui/voice-learning-dashboard/Dockerfile` for the frontend component, and prefer managed PostgreSQL and managed Redis. Set `DATABASE_URL`, `REDIS_URL`, `STORAGE_ROOT`, `MODEL_CACHE_DIR`, and `VITE_API_BASE_URL` in the platform environment.

## Start The API And Console Locally

Start PostgreSQL, Redis, and the adapter-training worker:

```bash
docker compose up -d postgres redis
docker compose up -d --build worker
```

The first worker build can take a while because the image installs the Python ML stack,
including Torch and NeMo. Once it is running, queued adapter-training jobs are pulled from
Redis automatically. If you start only `postgres` and `redis`, jobs can still be enqueued,
but they will remain `queued` until you run a worker. If Redis already has queued jobs,
starting `worker` will begin processing them immediately.

Start the FastAPI app:

```bash
source .venv/bin/activate
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open the Voice Profile Console:

```bash
http://127.0.0.1:8000/console
```

If port `8000` is busy, start the app on `8001` instead:

```bash
uvicorn app.main:app --host 127.0.0.1 --port 8001
```

Then open:

```bash
http://127.0.0.1:8001/console
```

When using port `8001`, pass that URL to the helper scripts:

```bash
APP_URL=http://127.0.0.1:8001 ./scripts/fetch_prompts.sh
```

## Get A User ID

The console needs a user ID because all recordings, prompts, adapters, and jobs are attached to one user.

The easiest way to create a fresh user and get prompts is:

```bash
APP_URL=http://127.0.0.1:8000 EMAIL=fresh-$(date +%s)@example.com PROMPT_COUNT=5 PACK_ID=assistant_command ./scripts/fetch_prompts.sh
```

Use `APP_URL=http://127.0.0.1:8001` if your API is running on port `8001`.

This creates a fresh run directory under `runs/` with:

- `user.json`
- `prompt_bundle.json`
- `prompts.txt`

The user ID appears in the script output and in `runs/<run-dir>/prompts.txt`.

You can also print it directly:

```bash
python -c 'import json; print(json.load(open("runs/<your-run-dir>/prompt_bundle.json"))["user_id"])'
```

## Use A Live Console Session

Live mode talks directly to the running backend.

1. Open `/console`.
2. Paste the user ID from `prompt_bundle.json` or `prompts.txt`.
3. Click **Load live status**.
4. Pick a prompt pack or leave **Auto rotation** selected.
5. Click **Start session**.
6. Read the current prompt and choose an audio file for it.
7. Click **Upload clip**.
8. Repeat until the threshold panel shows enough accepted clips and seconds.
9. If an open job appears, click **Run open job** for a local demo run.
10. Use **Run inference** with a stored recording ID or a new uploaded audio file.

For batch upload in live mode, choose several audio files in prompt order and click **Upload batch**. The console expects the files to match the displayed prompt order.

The console does not record microphone audio in the browser yet. Record clips separately, then upload the files through the console.

## Create A Saved Session For Replay

You can also use the scripts to create a saved run folder for replay mode.

First fetch prompts:

```bash
APP_URL=http://127.0.0.1:8000 EMAIL=fresh-$(date +%s)@example.com PROMPT_COUNT=5 PACK_ID=assistant_command ./scripts/fetch_prompts.sh
```

Record or reuse clips for those prompts in order as `1.wav`, `2.wav`, and so on in your clips directory. If your clips are MP3 files named `1.mp3` through `5.mp3`, run:

```bash
RUN_DIR=runs/<your-run-dir> CLIPS_DIR=clips CLIP_EXTENSION=mp3 ./scripts/upload_and_train.sh
```

`TRAIN_MODE=auto` uploads clips, checks `GET /adapters/{user_id}/status`, and runs one local queued worker job when the upload crossed the refresh threshold. Use `TRAIN_MODE=inline` to call the train endpoint directly, `TRAIN_MODE=queue` to create/enqueue a job manually, or `TRAIN_MODE=none` to upload only. When the dedicated Compose worker is already running, set `RUN_LOCAL_WORKER=0` so the script does not also try to process the same queue locally.

## Replay A Saved Session

Replay mode reads JSON files from a saved `runs/<run-dir>` folder. It does not call the backend or retrain.

1. Open `/console`.
2. Find **Replay run folder** at the top.
3. Select the whole `runs/<run-dir>` folder, not a single JSON file.
4. The console loads prompts, recording results, adapter status, job output, artifact paths, and inference proof from the saved files.

Replay is the best mode for presentations because it can show a completed adapter flow without waiting for NeMo training during the talk.

## Run The YOICE React Dashboard

The repo also includes a beginner-friendly React/Vite dashboard named YOICE under `ui/voice-learning-dashboard/`.

It signs users up or in through the FastAPI backend and loads the dashboard from persisted SQLAlchemy data. In local Vite development, requests to `/api` are proxied to `http://127.0.0.1:8000`, so start the backend first, then run Vite:

```bash
cd ui/voice-learning-dashboard
npm install
npm run dev
```

Open:

```bash
http://127.0.0.1:5173
```

Build it:

```bash
npm run build
```

Build the frontend Docker image from the repository root:

```bash
docker build -f ui/voice-learning-dashboard/Dockerfile .
```
