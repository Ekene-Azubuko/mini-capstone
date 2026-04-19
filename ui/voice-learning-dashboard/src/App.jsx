import { useEffect, useState } from "react";

import Dashboard from "./pages/Dashboard.jsx";
import { login, signup } from "./services/dashboardService.js";

const STORAGE_KEY = "yoice-dashboard-session";

export default function App() {
  const [session, setSession] = useState(null);

  useEffect(() => {
    const stored = window.localStorage.getItem(STORAGE_KEY);
    if (stored) {
      setSession(JSON.parse(stored));
    }
  }, []);

  function saveSession(nextSession) {
    window.localStorage.setItem(STORAGE_KEY, JSON.stringify(nextSession));
    setSession(nextSession);
  }

  function logout() {
    window.localStorage.removeItem(STORAGE_KEY);
    setSession(null);
  }

  if (!session?.user) {
    return <AuthPage onAuthenticated={saveSession} />;
  }

  return <Dashboard session={session} onLogout={logout} />;
}

function AuthPage({ onAuthenticated }) {
  const [mode, setMode] = useState("login");
  const [form, setForm] = useState({
    email: "",
    password: "",
    language_code: "en-US",
    consent_personalization: true,
    consent_research: false,
  });
  const [status, setStatus] = useState("idle");
  const [error, setError] = useState("");

  async function handleSubmit(event) {
    event.preventDefault();
    setStatus("submitting");
    setError("");

    try {
      const payload =
        mode === "signup"
          ? await signup(form)
          : await login({ email: form.email, password: form.password });
      onAuthenticated(payload);
    } catch (err) {
      setError(err.message || "Could not continue.");
      setStatus("idle");
    }
  }

  function updateField(field, value) {
    setForm((current) => ({ ...current, [field]: value }));
  }

  return (
    <main className="auth-shell">
      <section className="auth-card">
        <div>
          <p className="eyebrow">YOICE</p>
          <h1>{mode === "signup" ? "Create your voice profile" : "Welcome back"}</h1>
          <p>
            Sign in to load your persisted recordings, adapter status, and training progress
            from the backend database.
          </p>
        </div>

        <form className="auth-form" onSubmit={handleSubmit}>
          <label>
            Email
            <input
              type="email"
              value={form.email}
              onChange={(event) => updateField("email", event.target.value)}
              required
            />
          </label>

          <label>
            Password
            <input
              type="password"
              value={form.password}
              minLength={8}
              onChange={(event) => updateField("password", event.target.value)}
              required
            />
          </label>

          {mode === "signup" ? (
            <>
              <label>
                Language
                <input
                  value={form.language_code}
                  onChange={(event) => updateField("language_code", event.target.value)}
                  required
                />
              </label>
              <label className="check-row">
                <input
                  type="checkbox"
                  checked={form.consent_personalization}
                  onChange={(event) =>
                    updateField("consent_personalization", event.target.checked)
                  }
                />
                Allow this app to build a voice profile from accepted recordings.
              </label>
            </>
          ) : null}

          {error ? <p className="inline-warning">{error}</p> : null}

          <button className="primary-button" type="submit" disabled={status === "submitting"}>
            {status === "submitting" ? "Checking..." : mode === "signup" ? "Create account" : "Log in"}
          </button>
        </form>

        <button
          className="ghost-button"
          type="button"
          onClick={() => {
            setMode(mode === "signup" ? "login" : "signup");
            setError("");
          }}
        >
          {mode === "signup" ? "I already have an account" : "Create a new account"}
        </button>
      </section>
    </main>
  );
}
