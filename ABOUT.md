# YOICE

This project is a full application stack for personalized speech-to-text, built around scripted read-aloud enrollment and incremental user-specific adaptation.

In simple terms, it is trying to do this:

1. Create a user.
2. Let that user upload voice recordings.
3. Clean and organize those recordings into a usable dataset.
4. Transcribe audio with a shared speech recognition model.
5. Log transcription results and optional corrections for review.
6. Eventually train a user-specific NeMo linear adapter so the system can recognize that user better.

## Key Terms

- `ASR` means automatic speech recognition. It is software that turns speech into text.
- A `base model` is the general speech recognizer shared by all users.
- An `adapter` is a smaller user-specific add-on to the base model. The main acoustic path now targets NeMo linear adapters instead of copying a whole fine-tuned model per user.
- `NeMo` is NVIDIA's toolkit for speech and language models. In this repo it is the current speech-model integration and the first adapter path to investigate.
- `torch` is the machine learning runtime used to execute model code on CPU or GPU.
- A `manifest` is a text file listing audio files and their transcripts so training code knows what data to use.
- Adapter training writes smaller adapter-only weights such as `adapter_weights.pt`. A user either has those NeMo linear adapter weights available or falls back to the shared base model.

## High-Level Design

The app itself is thin. It boots FastAPI, loads configuration, registers API routes, and mounts a small static Voice Profile Console at `/console`. Most backend work lives in services. A separate React/Vite dashboard called YOICE also lives in `ui/voice-learning-dashboard/` for a more non-technical, presentation-friendly view of the same voice-profile workflow. That dashboard now signs users up or in through the backend, then loads dashboard state from persisted SQLAlchemy records through `GET /dashboard/{user_id}`.

The project follows this structure:

- `routes`: HTTP endpoints that accept requests and return responses.
- `services`: business logic and workflow orchestration.
- `repositories`: small database access helpers.
- `models`: SQLAlchemy ORM models for persisted state.
- `storage`: filesystem-based artifact storage.
- `utils`: audio normalization, transcript normalization, and manifest generation.

The backend uses:

- FastAPI for the HTTP API
- PostgreSQL for local metadata and state, backed by the `postgres` Docker service and the repository's `var/postgres` data directory
- Local filesystem storage for audio files, manifests, and adapter artifacts
- Redis for queued adapter-training jobs, with a dedicated Docker Compose worker service
  that can consume those jobs outside the API process
- NeMo and Torch as the current speech-model stack
- Caddy as the public HTTPS reverse proxy for `minicapstone.duckdns.org`; Caddy forwards traffic to the frontend nginx container, which forwards `/api` requests to FastAPI

In the Compose setup, Caddy is the intended public entrypoint. Backend,
Postgres, and Redis host port mappings bind to `127.0.0.1` for local debugging
instead of exposing those services directly to the internet.

The Compose backend healthcheck calls `/health` from inside the container and
uses a startup grace period because first boot on a small server can be slow
while migrations and Python ML imports complete.
The Docker entrypoint also bootstraps any missing SQLAlchemy tables before
running Alembic migrations. This keeps fresh Postgres deployments working even
though the current migration history starts after the earliest MVP tables were
first created.

The FastAPI app title now defaults to `YOICE`. The default CORS origins cover
the Vite development dashboard on port `5173`, the local Docker/nginx dashboard
on port `8080`, and the deployed Caddy origin at
`https://minicapstone.duckdns.org`. Production deployments should set
`CORS_ORIGINS` to the actual domain when the frontend calls the API directly
instead of through the nginx `/api` proxy.

Supporting docs:

- `ABOUT.md`: plain-language project and API overview
- `README.md`: local setup, API startup, console usage, and saved-run replay instructions
- `FLOW.md`: live-console and replay-session walkthrough for the Voice Profile Console
- `SLIDES.md`: presentation-generation brief for explaining the MVP without a deep technical dive
- `ENROLLMENT.md`: enrollment strategy, continuous-session assumptions, and scripted prompt library
- `BUILD_PLAN.md`: current roadmap for NeMo acoustic adapters and the remaining continuous-training loop
- `UI_PLAN.md`: presentation-oriented plan for a Voice Profile Console UI
- `ui/voice-profile-console/`: static single-page console for live API use and saved-run replay demos
- `ui/voice-learning-dashboard/`: YOICE React/Vite dashboard that explains recording review, training readiness, adapter status, the pipeline timeline, and improvement trends using backend API data
- `AGENTS.md`: maintenance rules for keeping repo documentation accurate
- `requirements.txt` and `requirements-dev.txt`: installable Python dependency sets for runtime and local development
- `Dockerfile`: backend image used by the FastAPI API service and the adapter-training worker
- `ui/voice-learning-dashboard/Dockerfile`: production image for the YOICE React dashboard served by nginx
- `docker-compose.yml`: full local/Droplet-style stack for frontend, backend, Postgres, Redis, and the adapter-training worker
- `scripts/fetch_prompts.sh`: create database tables when needed, run migrations, create a user and enrollment session, then save a prompt bundle and readable prompt list
- `scripts/upload_and_train.sh`: run migrations, upload recorded clips for a saved prompt bundle, trigger training, and optionally run inference
- `scripts/probe_nemo_adapters.py`: research script that checks whether the configured NeMo ASR model can add, train, save, and reload adapter-only weights
- `SESSION.md`: chronological record of the coding-agent session and major implementation decisions

## Core Data Stored By The System

- `User`: identity and consent flags
- `VoiceProfile`: personalization state for a user
- `Recording`: uploaded audio plus metadata like transcript, duration, quality, review state, and split
- `Adapter`: a user-specific NeMo linear adapter record and its evaluation metrics
- `InferenceLog`: a record of each transcription result
- `Correction`: the original transcript and the corrected one, stored for review and future training-data work
- `EnrollmentSession`: a continuous prompt session and its progress counters
- `DatasetSnapshot`: a versioned manifest set built from accepted recordings
- `TrainingJob`: a persistent adapter-training job record

Existing local databases need to be migrated when the ORM models gain new columns. The helper scripts run Alembic migrations by default so old tables are updated before the scripts call API routes.

## Route-By-Route API Walkthrough

The enrollment flow now has two route types:

- routes that serve scripted prompt packs and prompt items to the client
- routes that accept the resulting recorded audio and store it

The current personalization stack is intentionally narrow:

- the base ASR transcription path is still the shared model
- adapter artifacts carry an `acoustic_training_plan.json` file that defines the acoustic training attempt
- adapter artifacts use a versioned contract with `adapter_metadata.json`, `adapter_config.json`, and `evaluation_report.json`
- if a user has enough accepted recordings and the runtime environment has NeMo plus Lightning available, the current backend can train a NeMo encoder linear adapter and write adapter-only weights
- accepted enrollment uploads now increment per-user refresh counters and can automatically enqueue an adapter-training job after enough new clean clips accumulate
- the dedicated Compose `worker` service runs the Redis queue consumer so queued adapter-training jobs can move to `running` without a manual API call
- after training, only a candidate adapter that passes the publish gate becomes active;
  otherwise the previous active adapter remains in use, or the user stays on the shared
  base model if no adapter has been published yet
- the local NeMo adapter probe showed that the current model can use encoder adapters after NeMo's adapter-compatible module replacement step, and the backend now follows that sequence
- inference can load adapter-only weights on demand; if that fails, it falls back to the shared base model
- users with too little accepted data stay on the shared base model

### `GET /health`

What it is trying to achieve:

Confirm that the API server is running.

How it works:

It does not use a service or the database. It simply returns a small success payload.

Why it exists:

This is a standard operational endpoint for checks by developers, monitoring tools, and load balancers.

### `GET /console`

What it is trying to achieve:

Serve a presentation-friendly Voice Profile Console from the same FastAPI app.

How it works:

The route returns `ui/voice-profile-console/index.html`, while `/console/assets/...` serves the console's JavaScript and CSS. Because it is served from the API origin, live mode can call the existing backend routes without a separate frontend server or CORS setup.

What the console can do:

- load live state for a user from `GET /users/{user_id}/voice-profile`, `GET /adapters/{user_id}/status`, and `GET /enrollment/{user_id}/progress`
- start enrollment sessions and fetch prompt batches
- upload one clip or a batch of clips in prompt order
- show refresh thresholds, open job state, artifact paths, and publish status
- run an open local-demo training job through `POST /adapters/jobs/{job_id}/run`
- run inference on a stored recording or uploaded audio and show whether acoustic adapter personalization was used
- load a saved `runs/<run-dir>` folder in replay mode for demos where live NeMo training should not run during the presentation

Important limitation:

The console is intentionally a thin frontend over the existing API. It does not train anything in the browser and it does not replace the local worker or NeMo runtime.
For continuous queue processing, run the Compose `worker` service; otherwise queued
adapter jobs wait until a worker or the manual job-run route processes them.

## YOICE React Dashboard

The repository also includes a standalone React/Vite dashboard under
`ui/voice-learning-dashboard/`. The product name shown in the UI is `YOICE`.
This is the non-technical product UI for the MVP. It is separate from the older
static `/console` demo page.

What it is trying to achieve:

Make the adaptive ASR workflow understandable for people who should not need to
read curl commands, database rows, or backend logs. YOICE presents the system as
a voice-learning flow: record a prompt, see whether the clip was accepted,
understand how much clean data has been collected, and see whether a
user-specific adapter is active or whether the backend is still using the shared
base model.

How it works today:

- it runs as a Vite development app, separate from the FastAPI `/console` route
- it uses functional React components, hooks, plain CSS, and simple SVG charts
- it has a simple signup/login screen backed by `POST /auth/signup` and `POST /auth/login`
- it loads the visible dashboard state from `GET /dashboard/{user_id}`
- it defaults to calling the backend through `/api`; Vite proxies that path locally, and the production nginx frontend proxies it to the backend container
- it includes a browser microphone recording flow, converts the captured browser audio to WAV, then uploads the clip to the backend enrollment route for real review and persistence
- it uses a black presentation-oriented layout with a text-only YOICE brand in the left sidebar, a top navbar, card surfaces that match the page background, smaller lighter typography, and teal action accents
- it uses the local `ui/assets/closeup-shot-microphone-black.jpg` image in the recording review panel
- it uses the backend prompt stack: the first prompt is the current prompt, and after a saved recording attempt that prompt moves to the bottom of the stack whether the clip was accepted or rejected
- it includes inline tooltips for the dashboard voice-profile terms: base model, training status, and active adapter
- it includes plain-language worker activity such as queued, running, finished, or failed so users can tell whether training is waiting for the worker or has returned to collecting data
- it polls the dashboard snapshot while a job is queued or training so worker start/finish changes appear without a manual refresh

The dashboard is organized into four main pages:

### Dashboard Page

This is the first screen after login.

It shows:

- a compact system summary for personalization mode, clean clips toward the next refresh, worker state, and latest snapshot
- the "Read This Prompt" recording card
- the current prompt from the active prompt stack
- browser recording controls
- current refresh-window counters, not lifetime totals:
  - accepted this refresh
  - needs retake this refresh
  - attempted this refresh
- the latest review result, including whether the clip was accepted or rejected and why
- the voice profile status below the recording card

The voice profile status intentionally shows only the fields that matter for the
current product direction:

- base model
- training status
- active adapter

It does not show phrase-set mode or other lightweight personalization modes,
because the current runtime policy is only `nemo_linear_adapter` or fallback to
the unchanged base model.

### Learning Process Page

This page explains whether there is enough clean data for the next adapter
refresh.

It shows:

- accepted recordings since the last refresh as a threshold progress bar
- accepted audio seconds since the last refresh as a threshold progress bar
- worker/job activity in plain language
- total accepted recordings as a count-only value
- total accepted audio seconds as a count-only value
- unique prompts covered as a count-only value
- accepted/rejected/session summary facts
- latest dataset snapshot version when one exists

The current-refresh bars answer "are we ready to refresh again?" The total
counts answer "how much data has this user collected overall?" They are shown
differently so the UI does not imply that a lifetime total like `15 / 5` is the
same thing as current refresh readiness.

### Pipeline Timeline Page

This page makes the backend workflow transparent.

It shows the latest recording moving through:

- recorded
- audio normalized
- quality reviewed
- accepted into the dataset or rejected for training
- included in a manifest snapshot
- training queued
- training running
- evaluation complete
- published to the voice profile

The timeline treats a successfully trained but unpublished candidate as evaluated
but inactive. If the candidate does not meet the publish gate, the UI explains
that the previous active adapter remains in use, or that the shared base model
remains active when the user has not published an adapter yet.

### Performance Page

This page gives a lightweight view of change over time.

It shows:

- recognition quality trend from adapter evaluation data when available
- accepted versus rejected recordings over recent activity
- accepted audio seconds accumulating over time

These charts are intentionally simple. They are meant to explain progress and
system behavior in a presentation, not replace detailed ML experiment tracking.

Important limitation:

The dashboard still does not train anything in the browser. Adapter training and
inference remain backend responsibilities. The dashboard also does not include
manual transcript-correction flows, phrase-set personalization, or device/context
scenario cards.

### `POST /auth/signup`

What it is trying to achieve:

Create a login-backed user account for the React dashboard.

How it works:

The route stores the user in the SQLAlchemy database, saves a salted password hash, and creates the user's `VoiceProfile` immediately. It returns the persisted user and voice profile so the frontend can load the dashboard.

### `POST /auth/login`

What it is trying to achieve:

Let an existing user return to their saved voice-profile dashboard.

How it works:

The route verifies the supplied password against the stored password hash. If the user exists and the password matches, it returns the persisted user and voice profile. The current frontend stores that returned user locally and uses the user id for later dashboard requests.

### `GET /dashboard/{user_id}`

What it is trying to achieve:

Return one backend-shaped snapshot for the React dashboard.

How it works:

The route loads the user, voice profile, active prompt session, prompt stack, adapter refresh status, current refresh-window counters, plain-language worker activity, enrollment progress, latest recording, latest training job, latest inference proof, artifact paths, simple performance summaries, and pipeline timeline from persisted backend state. If the user has no active prompt session yet, it creates one so the dashboard can immediately show a real prompt. The dashboard always treats the first prompt in the returned stack as the current prompt.

### `POST /users`

What it is trying to achieve:

Create a new user so the rest of the system has an identity to attach recordings, inference logs, and personalization data to.

How it works:

The route checks whether the email already exists. If not, it creates a `User` record and also creates a `VoiceProfile` record for that user.

Why it creates a voice profile immediately:

The design assumes each user may eventually have personalized ASR data. Instead of waiting until later, the system creates that placeholder up front.

What the voice profile stores:

- which base model the user is tied to
- which adapter version is currently active
- previous, candidate, and published adapter versions for refresh lineage
- how many accepted clips and accepted audio seconds have accumulated since the last refresh
- the current frontend-facing training status
- whether enrollment is still pending or active

### `GET /users/{user_id}/voice-profile`

What it is trying to achieve:

Return the current personalization state for a user.

How it works:

The route looks up the user's `VoiceProfile` by `user_id`. If no profile exists, it returns `404`.

Why it matters:

This is how a client can tell whether the user has an active personalized adapter yet.

### `POST /enrollment/{user_id}/recordings`

What it is trying to achieve:

Accept a recording from a user and turn it into structured data the rest of the system can use.

This is one of the most important routes in the project.

What the client sends:

- the audio file
- a `session_id`
- an optional `prompt_id` from the scripted prompt catalog
- a prompt type
- optional prompt text
- optional device and environment labels
- optional human transcript

If `prompt_id` is sent, the backend can tie the uploaded recording to a known scripted prompt instead of treating the text as completely free-form.

How it works:

The route calls `EnrollmentService`.

`EnrollmentService` does the following:

1. Makes sure the user has a `VoiceProfile`.
2. Saves the raw uploaded audio to local storage.
3. Creates a normalized WAV file at a standard sample rate.
4. Computes lightweight audio quality metadata such as duration and a rough quality score.
5. Runs recording review so the clip can be marked accepted or rejected for training.
6. Normalizes transcript text if a transcript or prompt text is available.
7. Stores a `Recording` row in the database.
8. Moves the recorded prompt to the bottom of the active session's prompt stack,
   whether the clip was accepted or rejected.
9. If the clip is accepted, increments the user's accepted-since-refresh counters.
10. If total data and new-data thresholds are both met, creates and enqueues an adapter-training job.

Why audio is normalized:

Uploaded audio can come in many formats and sample rates. Models behave more consistently when audio is converted into a standard representation.

Why transcript text is normalized:

Training and evaluation are easier when text is consistent. Lowercasing and removing punctuation helps reduce meaningless differences.

What the recording record stores:

- where the normalized audio file lives
- prompt information
- device and environment labels
- sample rate and duration
- transcript and normalized transcript
- optional QA transcript and prompt-match score
- accepted or rejected training state
- rejection reason if the clip should be reread
- a rough quality score
- dataset split state

What happens after an accepted recording:

- `VoiceProfile.accepted_recordings_since_last_adapter_refresh` increases by one
- `VoiceProfile.accepted_audio_seconds_since_last_adapter_refresh` increases by the clip duration
- if no training job is already open and the thresholds are met, the backend creates a `TrainingJob` with trigger `accepted_clip_threshold`
- the job is pushed onto the Redis-backed adapter-training queue when `AUTO_ENQUEUE_ADAPTER_TRAINING=true`
- rejected recordings stay stored for debugging, but they do not increment refresh counters

The current local smoke-test thresholds are intentionally low: 5 accepted recordings and 15 accepted audio seconds for both the first acoustic run and each new automatic refresh. These are app configuration values, not NeMo requirements.

What stronger recording review now checks:

- minimum and maximum clip duration
- rough audio quality score
- clipping ratio
- how much of the clip appears to contain speech instead of silence
- how much silence appears before and after the speech
- prompt-match score from the base ASR model when runtime is available
- whether the read appears incomplete or skips too many expected prompt words

How the current gate is split:

- hard rejects: clip duration, rough audio quality, clipping, and minimum detected speech seconds
- soft warnings only: speech ratio, leading silence, trailing silence, prompt-match score, and expected prompt-token coverage

Why this matters:

Acoustic personalization is sensitive to bad examples, but an overly strict gate can throw away usable recordings. The current setup keeps obvious failures as hard rejects and treats the weaker heuristics as advisory.

Why this route is called `enrollment`:

In this project, enrollment means collecting the user's voice data and metadata so the system can personalize later.

### `POST /enrollment/{user_id}/sessions`

What it is trying to achieve:

Start a continuous read-aloud session and return the first batch of prompts.

How it works:

The route calls `EnrollmentSessionService`, which creates an `EnrollmentSession`, chooses a prompt pack, and returns a small prompt batch.
Internally, `prompt_history` now acts as the active prompt stack for that session:
the first prompt is the next one to record, and the remaining prompts wait behind it.

Why it exists:

This is the backend support for the product idea that users can keep going through prompt batches for as long as they want, instead of being locked into a fixed one-shot enrollment flow.

### `POST /enrollment/{user_id}/sessions/{session_id}/next`

What it is trying to achieve:

Return the next batch of prompts for the current session.

How it works:

The backend peeks at the first prompts in the active prompt stack without rotating
them. A prompt rotates only after the user submits a recording attempt for it.

### `POST /enrollment/{user_id}/sessions/{session_id}/complete`

What it is trying to achieve:

Close a session and summarize how many accepted and rejected recordings it produced.

### `GET /enrollment/{user_id}/progress`

What it is trying to achieve:

Return progress data the frontend can use for engagement features.

How it works:

It summarizes accepted recordings, rejected recordings, completed sessions, unique prompt coverage, streak days, and the latest dataset snapshot version.

### `GET /enrollment/packs`

What it is trying to achieve:

Return the available scripted prompt packs so a client can decide what type of read-aloud prompts to serve next.

How it works:

The route calls `EnrollmentPromptService`, which reads from the static prompt catalog and returns pack metadata such as pack id, title, description, prompt count, and template count.

Why it exists:

The product is moving toward continuous scripted sessions. That requires the frontend to ask the backend what packs are available instead of hardcoding prompts into the client.

### `GET /enrollment/prompts`

What it is trying to achieve:

Return a batch of scripted prompts for the current enrollment session.

How it works:

The route calls `EnrollmentPromptService` with optional filters such as pack id, template inclusion, offset, and limit. The service slices the prompt catalog and returns a batch that the client can display one at a time.

Why it exists:

This is the first backend step toward a continuous prompt flow where the user can keep reading prompts as long as they want instead of being limited to a fixed weekly or fixed-length plan.

### `GET /enrollment/prompts/{prompt_id}`

What it is trying to achieve:

Return one specific scripted prompt from the catalog.

How it works:

The route looks up a prompt by id through `EnrollmentPromptService`. If the id does not exist, it returns `404`.

Why it exists:

This gives the frontend and later QA/training flows a stable identifier for each scripted prompt instead of relying only on raw text.

### `POST /enrollment/{user_id}/manifests`

What it is trying to achieve:

Turn a user's stored recordings into training files that model-training code can consume.

How it works:

The route calls `PreprocessingService`.

`PreprocessingService` does two main things:

1. It uses only accepted recordings.
2. It assigns each accepted recording to `train`, `val`, or `test`.
3. It writes a JSONL manifest file for each split.
4. It creates a versioned `DatasetSnapshot`.

What those splits mean:

- `train`: data used to fit the model
- `val`: data used to check progress during training
- `test`: held-out data used for final evaluation

How the split assignment works:

It uses a stable prompt-based split key so the same scripted prompt stays in the same split. That helps avoid leakage where the model sees the same prompt text in both training and evaluation.

For tiny smoke-test datasets, the service rebalances splits enough to avoid empty `train`, `val`, or `test` manifests when there are at least three accepted recordings.

What a manifest file contains:

- audio file path
- duration
- transcript text
- speaker or user id
- device and environment metadata
- split label

Why the project uses manifests:

Training systems usually want a simple dataset file instead of reaching into the application's database directly. The manifest is the bridge between application data and model training.

### `POST /inference/{user_id}/recordings/{recording_id}`

What it is trying to achieve:

Transcribe a recording that is already stored in the system.

How it works:

The route calls `InferenceService`.

`InferenceService` does the following:

1. Loads the requested `Recording`.
2. Checks whether the user has an active adapter.
3. Uses the base ASR service to transcribe the audio, with acoustic adapter weights when available.
4. Stores an `InferenceLog` row describing what happened.

What `BaseASRService` does:

- loads the configured NeMo speech model
- places it on the configured Torch device such as CPU
- calls the model's transcription method on audio file paths
- unwraps NeMo hypothesis objects so API responses and evaluation use only the recognized text, not the model's debug metadata

What that means in plain language:

NeMo supplies the speech model. Torch is the runtime that actually executes that model. This service hides those details and exposes a simple "transcribe this file" interface.

Current behavior:

The system now has two inference paths:

- if the active adapter includes NeMo adapter-only weights, `InferenceService` loads the configured base model, replaces adapter-compatible modules, loads those weights, enables the saved adapter name, and transcribes with that adapter attached
- otherwise it transcribes with the shared base model unchanged

There is no phrase-set-only runtime mode and no legacy full-model inference path. If adapter weights are missing or fail to load, inference falls back to the shared base model.

What gets logged:

- user id
- request id
- recording id
- model version
- adapter version only when adapter weights were actually used
- whether personalization was applied
- latency
- transcript text
- whether fallback behavior was used

Why inference is logged:

If the transcript is later corrected, the system needs a record of the original output.

### `POST /inference/{user_id}/batch`

What it is trying to achieve:

Transcribe an uploaded audio file immediately without first turning it into an enrollment recording.

How it works:

The route saves the uploaded file to a temporary location in local storage, then calls `InferenceService.transcribe_uploaded_file`.

How this differs from the stored-recording route:

- it does not require a `recording_id`
- it logs the result with `recording_id = None`
- it is meant for quick batch transcription
- it can use active NeMo adapter weights when they exist; otherwise it uses the shared base model unchanged

Why this route exists:

It provides a usable transcription endpoint even while the full personalization workflow is still incomplete.

### `POST /adapters/{user_id}/train`

What it is trying to achieve:

Train or refresh a user-specific NeMo linear adapter from that user's recordings.

How it works:

The route calls `AdapterService`.

`AdapterService` does the following:

1. Builds fresh manifests using `PreprocessingService`.
2. Builds an acoustic training plan.
3. Stops and leaves the user on the base model if there is not enough accepted clean data.
4. Stops and leaves the user on the base model if NeMo adapter execution is disabled or unavailable.
5. Runs NeMo adapter training when the plan is ready and the strategy is `nemo_linear_adapter`.
6. Creates an `Adapter` row and calls `AdapterTrainingBackend.train(...)` only when adapter weights were produced.
7. Stores returned metrics and artifact paths.
8. Applies a simple publish rule to decide whether the adapter should become active.
9. If published, deactivates older adapters and updates the user's `VoiceProfile`.

What `AdapterTrainingBackend` does today:

It writes the current artifact contract for a user refresh. That contract keeps `adapter_metadata.json` as the route-visible artifact and writes sidecar files for adapter config and evaluation results.

The artifact kind says what was actually produced:

- `nemo_linear_adapter`: the acoustic path produced NeMo adapter-only weights, normally `adapter_weights.pt`

The training flow now does the following:

- writes an acoustic training plan next to the adapter artifact
- checks whether the user has enough accepted recordings and accepted audio duration
- if the thresholds are met and `ACOUSTIC_TRAINING_STRATEGY=nemo_linear_adapter`, attempts a real NeMo adapter-only training run from the generated manifests
- replaces adapter-compatible NeMo modules, adds a per-version encoder adapter, freezes the base model, unfreezes only adapter parameters, and saves adapter-only weights
- writes an adapter training report when that adapter run succeeds
- does not create any personalization artifact when the user does not yet have enough data
- writes `adapter_config.json` and `evaluation_report.json` next to `adapter_metadata.json`
- returns the sidecar artifact paths from the training route and queued-job result payload

The acoustic training plan captures:

- which base model should be fine-tuned
- which manifest files should be used
- the readiness thresholds for acoustic training
- the expected adapter-only weights path for the NeMo adapter strategy
- the training hyperparameters that the runtime should use, including adapter dimension and dropout

The adapter metadata captures:

- `adapter_kind`
- base model id and runtime
- manifest paths
- sidecar artifact paths
- adapter weight URI and adapter name when adapter-only training succeeds
- evaluation metrics and publish decision
- fallback behavior

What it still does not do yet:

- it does not yet have stronger enrollment QA such as VAD or forced alignment
- broad adapter training verification still depends on a fully provisioned NeMo runtime and enough accepted user data

What `WER` means:

WER stands for Word Error Rate. It is a common speech-recognition metric that measures how different a transcript is from the correct text. Lower is better.

Why the project uses adapters:

The idea is to share one large general model across all users and only train a smaller user-specific add-on. That is cheaper and easier to manage than training a whole custom model per user.

The code uses `Adapter` for the broad backend artifact. When enough accepted audio is available and the NeMo runtime is present, the acoustic path produces small adapter-only weights. When there is not enough data, the user remains on the shared base model.

### `GET /adapters/{user_id}/status`

What it is trying to achieve:

Tell the frontend where the user's adapter refresh loop currently stands.

How it works:

The route returns a small status payload built from `VoiceProfile`, accepted recordings, and any open training job.

The status can be:

- `collecting_data`: the user is still building up enough accepted clips
- `queued`: a refresh job is pending, queued, or retrying
- `training`: a worker is running the refresh job
- `published`: the last refresh passed the publish gate
- `blocked`: the backend could not enqueue automatically or auto-enqueue is disabled
- `failed`: the current refresh failed or reached dead-letter state

The payload also includes:

- active, previous, candidate, and published adapter versions
- accepted recording and audio-second counters since the last refresh
- total accepted recording and audio-second counts
- the configured total-data and new-data thresholds
- the open job id and job status when one exists

### `POST /adapters/{user_id}/jobs`

What it is trying to achieve:

Create a persistent training job instead of training inline in the request.

How it works:

The route creates a `TrainingJob` row. It can also immediately enqueue that job onto the Redis-backed adapter-training queue when the client passes `enqueue=true`.

Training jobs now track retry state. A failed run moves to `retrying` until it reaches `TRAINING_JOB_MAX_ATTEMPTS`, then it moves to `dead_letter`.

### `POST /adapters/jobs/{job_id}/run`

What it is trying to achieve:

Run a queued training job through the queue-agnostic worker path.

### `POST /adapters/jobs/{job_id}/enqueue`

What it is trying to achieve:

Push an existing training job onto the Redis-backed queue so a worker can pick it up later.

How it works:

The route uses `TrainingQueueService`, which writes the job ID to Redis and marks the job status as `queued`.
The dedicated Docker Compose `worker` service runs `python -m app.workers.training_worker`.
That process blocks on Redis, pulls queued job IDs, and calls the same job runner used by
the manual `/run` route.

Jobs in `dead_letter` cannot be re-enqueued without creating a new job.

### `GET /adapters/jobs/{job_id}`

What it is trying to achieve:

Fetch the current state of a training job, including success or failure details.

### `GET /adapters/queue/stats`

What it is trying to achieve:

Return lightweight operational information about the Redis-backed training queue.

How it works:

The route returns the queue name and current queue depth.

### `POST /corrections/{user_id}/{inference_log_id}`

What it is trying to achieve:

Store the corrected transcript after the model makes a mistake.

How it works:

The route calls `CorrectionService`.

`CorrectionService` does the following:

1. Loads the original `InferenceLog`.
2. Creates a `Correction` row with the original transcript and corrected transcript.
3. Checks whether enough corrected data now exists to justify retraining.

What the route accepts:

- corrected transcript
- optional number of audio seconds represented by that correction

Why it stores both original and corrected text:

That pair is the feedback signal. It tells the system what the model predicted and what it should have predicted instead.

How retraining readiness is decided:

The service counts the user's corrections and total corrected audio seconds, then compares those numbers with thresholds from configuration.

Why this route matters:

This is the improvement loop. Without corrections, the system has no structured evidence of where it is failing.

## The Overall Workflow

The routes form a single pipeline:

1. Create a user.
2. Upload enrollment recordings.
3. Build manifests from those recordings.
4. Train or refresh a user-specific NeMo linear adapter when enough accepted clean recordings exist.
5. Run transcription.
6. Collect corrections.
7. Keep corrections for review and future training-data work; they do not create a separate runtime personalization mode.

Because of that, this is not just a generic transcription API. It is an application scaffold for personalized speech recognition.

## What Is Real Today And What Is Still Scaffolded

Currently implemented:

- FastAPI routes and request handling
- PostgreSQL-backed local database by default, with SQLAlchemy models and repositories kept database-portable
- filesystem storage for audio and artifacts
- audio normalization and simple quality inspection
- accepted/rejected recording review with prompt-match scoring when ASR runtime is available
- stronger training-data gating using speech activity, silence checks, clipping checks, and prompt completeness checks
- manifest generation
- dataset snapshots and training jobs
- enrollment sessions and progress tracking
- accepted-since-refresh counters on voice profiles
- threshold-triggered adapter-training enqueue after accepted uploads
- frontend-facing adapter refresh status at `GET /adapters/{user_id}/status`
- base-model transcription path
- acoustic training-plan generation tied to adapter artifacts
- adapter artifact contract v3 with metadata, config, and evaluation sidecars
- NeMo adapter-only training runtime for encoder linear adapters, using the accepted-recording manifests
- adapter-only weight save/load during inference, with fallback to base ASR
- static Voice Profile Console at `/console` for live API demos and replaying saved run folders
- standalone YOICE React dashboard under `ui/voice-learning-dashboard/` wired to backend signup/login, dashboard snapshot, and enrollment upload routes
- Dockerized deployment path with a backend image, frontend nginx image, Postgres, Redis, persistent local volumes, and a worker service
- NeMo adapter probe script that successfully adds, freezes, trains for one CPU step, saves, and reloads an adapter-only artifact for `stt_en_conformer_ctc_small`
- Redis-backed training-job queue plus worker entrypoints and a dedicated Docker Compose `worker` service
- retry and dead-letter job states for failed training runs
- inference logging
- correction tracking and retraining-threshold checks

Not fully implemented yet:

- stronger training-data validation such as VAD or forced alignment
- broad runtime verification in a fully provisioned NeMo environment
- complete migration history for all pre-existing tables before the first Phase 4 revision
- broad automated test coverage

## Main Design Choice Behind The Repo

The project is intentionally built so basic batch transcription works first, while the personalization layer is added incrementally.

That is why many pieces are real at the application level but still stubbed at the machine-learning level:

- the data collection loop is present
- the storage and metadata model are present
- the training orchestration is present
- the NeMo adapter-only training and online attach/load path now exist as a first pass, but still need broader real-data validation

This makes the repo useful as an MVP backend and a clean foundation for later production work.
