import { AlertTriangle, Lock, Moon, Shield, Sun } from "lucide-react";
import { FormEvent, KeyboardEvent, useState } from "react";
import { ApiError, apiFetch, setCsrfToken } from "../../shared/apiClient";
import { NavUser } from "../../shared/AppShell";
import { ThemeMode } from "../../shared/theme";

interface LoginResponse {
  user: NavUser;
  csrf_token: string;
}

interface LoginPageProps {
  theme: ThemeMode;
  onToggleTheme: () => void;
  onAuthenticated?: (user: NavUser) => void;
}

export function LoginPage({ theme, onToggleTheme, onAuthenticated }: LoginPageProps) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [capsLockOn, setCapsLockOn] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [requestId, setRequestId] = useState<string | null>(null);

  const handleKeyEvent = (e: KeyboardEvent<HTMLInputElement>) => {
    setCapsLockOn(e.getModifierState("CapsLock"));
  };

  const handleSubmit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    setErrorMsg(null);
    setRequestId(null);
    if (!email.trim() || !password) {
      setErrorMsg("Enter your work email and password to sign in.");
      return;
    }

    setSubmitting(true);
    try {
      const res = await apiFetch<LoginResponse>("/api/v1/auth/login", {
        method: "POST",
        body: JSON.stringify({ email: email.trim(), password }),
      });
      setCsrfToken(res.csrf_token);
      onAuthenticated?.(res.user);
    } catch (err) {
      if (err instanceof ApiError) {
        setErrorMsg(`${err.title}: ${err.detail}`);
        setRequestId(err.requestId);
      } else {
        setErrorMsg("Unable to reach the authentication service.");
      }
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <main className="min-h-screen bg-surface-canvas text-ink-primary flex flex-col items-center justify-center p-4">
      <div className="w-full max-w-sm bg-surface-1 border border-border-hairline rounded-md p-6">
        <div className="flex items-center justify-between mb-6">
          <div className="flex items-center gap-2">
            <Shield className="w-5 h-5 text-accent-primary" strokeWidth={1.75} aria-hidden="true" />
            <span className="text-base font-semibold tracking-tight text-ink-primary">AegisPM</span>
            <span className="font-mono text-xs px-1.5 py-0.5 rounded bg-surface-2 text-ink-secondary border border-border-hairline">
              LAN
            </span>
          </div>
          <button
            type="button"
            onClick={onToggleTheme}
            aria-label={theme === "dark" ? "Switch to light mode" : "Switch to dark mode"}
            className="p-1.5 rounded border border-border-hairline bg-surface-2 text-ink-secondary hover:text-ink-primary"
          >
            {theme === "dark" ? (
              <Sun className="w-4 h-4" strokeWidth={1.75} />
            ) : (
              <Moon className="w-4 h-4" strokeWidth={1.75} />
            )}
          </button>
        </div>

        <h1 className="text-lg font-semibold text-ink-primary mb-1">Sign in to AegisPM</h1>
        <p className="text-sm text-ink-secondary mb-5">Local office workspace authentication.</p>

        <form onSubmit={handleSubmit} className="space-y-4" noValidate>
          <div>
            <label htmlFor="login-email" className="block text-xs font-medium text-ink-secondary mb-1.5">
              Work email
            </label>
            <input
              id="login-email"
              name="email"
              type="email"
              autoComplete="username"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="name@office.local"
              className="w-full h-9 px-3 text-sm rounded bg-surface-canvas border border-border-strong text-ink-primary placeholder:text-ink-muted"
            />
          </div>

          <div>
            <label htmlFor="login-password" className="block text-xs font-medium text-ink-secondary mb-1.5">
              Password
            </label>
            <input
              id="login-password"
              name="password"
              type="password"
              autoComplete="current-password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              onKeyDown={handleKeyEvent}
              onKeyUp={handleKeyEvent}
              className="w-full h-9 px-3 text-sm rounded bg-surface-canvas border border-border-strong text-ink-primary"
            />
          </div>

          {capsLockOn && (
            <div
              role="status"
              className="flex items-center gap-2 px-3 py-2 rounded text-xs bg-signal-blocked-bg text-signal-blocked border border-border-hairline"
            >
              <AlertTriangle className="w-4 h-4 shrink-0" strokeWidth={1.75} aria-hidden="true" />
              <span>Caps Lock is active.</span>
            </div>
          )}

          {errorMsg && (
            <div
              role="alert"
              className="px-3 py-2 rounded text-xs bg-signal-danger-bg text-signal-danger border border-border-hairline space-y-1"
            >
              <div>{errorMsg}</div>
              {requestId && <div className="font-mono text-xs opacity-80">ID: {requestId}</div>}
            </div>
          )}

          <button
            type="submit"
            disabled={submitting}
            className="w-full h-9 px-4 rounded text-sm font-medium bg-accent-primary hover:bg-accent-primary-hover text-ink-inverse flex items-center justify-center gap-2 disabled:opacity-60"
          >
            <Lock className="w-4 h-4" strokeWidth={1.75} aria-hidden="true" />
            <span>{submitting ? "Signing in..." : "Sign in"}</span>
          </button>
        </form>
      </div>
    </main>
  );
}
