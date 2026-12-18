import { CheckCircle2, Shield } from "lucide-react";
import { FormEvent, useState } from "react";
import { ApiError, apiFetch } from "../../shared/apiClient";

interface SetupWizardPageProps {
  onSetupComplete: () => void;
}

export function SetupWizardPage({ onSetupComplete }: SetupWizardPageProps) {
  const [orgName, setOrgName] = useState("Office Engineering");
  const [timezone, setTimezone] = useState("Asia/Kathmandu");
  const [adminName, setAdminName] = useState("System Admin");
  const [adminEmail, setAdminEmail] = useState("admin@office.local");
  const [adminPassword, setAdminPassword] = useState("");
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    setSubmitting(true);
    try {
      await apiFetch("/api/v1/setup/initialize", {
        method: "POST",
        body: JSON.stringify({
          org_name: orgName,
          timezone,
          admin_name: adminName,
          admin_email: adminEmail,
          admin_password: adminPassword,
        }),
      });
      onSetupComplete();
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.detail : "Setup initialization failed.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <main className="min-h-screen bg-surface-canvas text-ink-primary flex items-center justify-center p-4">
      <div className="w-full max-w-md bg-surface-1 border border-border-hairline rounded-md p-6">
        <div className="flex items-center gap-2 mb-4">
          <Shield className="w-5 h-5 text-accent-primary" strokeWidth={1.75} aria-hidden="true" />
          <h1 className="text-lg font-semibold">Initialize AegisPM Workspace</h1>
        </div>
        <p className="text-sm text-ink-secondary mb-5">
          Configure your organization and initial ORG_ADMIN account. This wizard locks permanently after completion.
        </p>
        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label htmlFor="setup-org" className="block text-xs font-medium text-ink-secondary mb-1">
              Organization name
            </label>
            <input
              id="setup-org"
              value={orgName}
              onChange={(e) => setOrgName(e.target.value)}
              required
              className="w-full h-9 px-3 text-sm rounded bg-surface-canvas border border-border-strong"
            />
          </div>
          <div>
            <label htmlFor="setup-tz" className="block text-xs font-medium text-ink-secondary mb-1">
              Default IANA timezone
            </label>
            <input
              id="setup-tz"
              value={timezone}
              onChange={(e) => setTimezone(e.target.value)}
              required
              className="w-full h-9 px-3 text-sm font-mono rounded bg-surface-canvas border border-border-strong"
            />
          </div>
          <div>
            <label htmlFor="setup-name" className="block text-xs font-medium text-ink-secondary mb-1">
              Admin display name
            </label>
            <input
              id="setup-name"
              value={adminName}
              onChange={(e) => setAdminName(e.target.value)}
              required
              className="w-full h-9 px-3 text-sm rounded bg-surface-canvas border border-border-strong"
            />
          </div>
          <div>
            <label htmlFor="setup-email" className="block text-xs font-medium text-ink-secondary mb-1">
              Admin email
            </label>
            <input
              id="setup-email"
              type="email"
              value={adminEmail}
              onChange={(e) => setAdminEmail(e.target.value)}
              required
              className="w-full h-9 px-3 text-sm rounded bg-surface-canvas border border-border-strong"
            />
          </div>
          <div>
            <label htmlFor="setup-pw" className="block text-xs font-medium text-ink-secondary mb-1">
              Admin password (12+ chars)
            </label>
            <input
              id="setup-pw"
              type="password"
              value={adminPassword}
              onChange={(e) => setAdminPassword(e.target.value)}
              required
              minLength={12}
              className="w-full h-9 px-3 text-sm rounded bg-surface-canvas border border-border-strong"
            />
          </div>
          {errorMsg && (
            <div role="alert" className="px-3 py-2 rounded text-xs bg-signal-danger-bg text-signal-danger">
              {errorMsg}
            </div>
          )}
          <button
            type="submit"
            disabled={submitting}
            className="w-full h-9 px-4 rounded text-sm font-medium bg-accent-primary hover:bg-accent-primary-hover text-ink-inverse flex items-center justify-center gap-2"
          >
            <CheckCircle2 className="w-4 h-4" strokeWidth={1.75} aria-hidden="true" />
            <span>{submitting ? "Initializing..." : "Complete Workspace Setup"}</span>
          </button>
        </form>
      </div>
    </main>
  );
}
