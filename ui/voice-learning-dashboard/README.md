# YOICE Dashboard

React and Vite frontend for YOICE.

The dashboard signs users up or in through the FastAPI backend, records audio in the browser, uploads clips for backend review, and renders persisted dashboard state from the API.

- `POST /auth/signup`
- `POST /auth/login`
- `GET /dashboard/{user_id}`
- `POST /enrollment/{user_id}/recordings`

Run it locally:

```bash
npm install
npm run dev
```

Open:

```bash
http://127.0.0.1:5173
```

During local Vite development, `/api` is proxied to `http://127.0.0.1:8000`.

Build it:

```bash
npm run build
```

Build the production frontend container from the repository root:

```bash
docker build -f ui/voice-learning-dashboard/Dockerfile .
```

The production container serves the built dashboard with nginx and proxies `/api/*` to the backend container.
