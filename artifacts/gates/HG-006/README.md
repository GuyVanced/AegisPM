# Human Gate HG-006 — Pilot Employee UAT Execution & Go-Live Pack

## 1. Pre-Prepared UAT Assets
- **Full UAT Pack & 5 Persona Scripts:** `docs/uat/UAT-PACK.md` (Dev, QA, PM, Non-Dev, Admin)
- **Timed Usability Script (`<= 90s` first ticket, `NFR-019`):** `docs/uat/usability-script.md`
- **Structured Pilot Feedback Intake:** `docs/uat/feedback-intake.md`
- **15-Minute Pilot Kick-Off Walkthrough:** `docs/guides/training-walkthrough-script.md`
- **Role Guides:** `docs/guides/employee-quickstart.md`, `pm-and-lead-guide.md`, `non-dev-team-guide.md`, `admin-operations-guide.md`

## 2. Launching the Seeded UAT Environment
```powershell
pwsh -NoProfile -File .\scripts\bootstrap.ps1
uv run --directory apps/api aegis-cli seed --profile=uat
```

## 3. Go-Live Sign-Off Criteria
- 0 unresolved P0/P1 defects.
- `>= 90%` unassisted task completion across 5 observed employee sessions.
- Median first-ticket creation time `<= 90s`.
- Verified `backup` + `restore-verify` pass on the production host.
- Reply `"Approve HG-006 Go-Live"` (or drop defect notes into `docs/uat/feedback-intake.md`).
