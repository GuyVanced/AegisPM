# AegisPM — Admin Operations Guide

## 1. User Provisioning & Zero-Orphan Offboarding
- **Onboard:** `/admin/users` -> Create User -> copy the 24-hour one-time setup link -> send privately -> assign project memberships under `/p/<KEY>/settings/members`.
- **Offboard:** `/admin/users` -> **Deactivate** -> select reassignment target (or `Unassigned`) for all open tickets. AegisPM atomically revokes all browser sessions & PATs, reassigns tickets, logs `user.deactivated` in the immutable Audit Log, and warns if the user was sole `PROJECT_ADMIN`.

## 2. Isolated Private Slack Channels
- Each project binds strictly to **one unique private Slack channel** (`/p/<KEY>/settings/slack`). Attempting to reuse a channel across two projects is rejected (`409 CHANNEL_ALREADY_BOUND`).
- Click **Verify & Send Test Alert** after binding. If a binding shows `DEGRADED`, re-invite `@AegisPM` to that private channel and click **Retry** on any `DLQ`/`CONFIG_ERROR` rows in the Delivery Log.

## 3. Live Diagnostics & Audit Trail
- `/admin/diagnostics`: inspect PostgreSQL latency & Alembic revision, Worker heartbeat freshness (`< 30s`), Slack mode/outbox/DLQ depth, degraded bindings, attachment disk usage (amber `75%`, red `85%`), last backup & restore drill status, and top 10 deduplicated redacted errors.
- `/admin/audit`: search immutable before/after JSON diffs (protected by a PostgreSQL trigger blocking `UPDATE`/`DELETE`) and export to CSV/JSON.

## 4. Backups, Restore Drills & Upgrades
- **Backup:** `./scripts/backup.sh --label nightly` (Linux) or `pwsh -File .\scripts\backup.ps1 -Label nightly` (Windows). Encrypts with `age` public key (`BACKUP_AGE_PUBLIC_KEY`); private key stays offline in the company password vault.
- **Restore Drill:** `./scripts/restore-verify.sh` or `pwsh -File .\scripts\restore-verify.ps1` boots an ephemeral `postgres:16.6-alpine` container, validates integrity + audit trigger, and logs `SUCCESS` to Diagnostics.
- **Upgrade / Rollback:** `./scripts/deploy.sh --tag <release>` / `pwsh -File .\scripts\deploy.ps1 -Tag <release>` runs a pre-upgrade backup, migrates, verifies `/readyz`, and auto-rolls back on failure.
