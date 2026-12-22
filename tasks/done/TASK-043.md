# TASK-043: Admin Diagnostics Web UI & Keyboard/Help Modal

- **Milestone:** M4 (Reports, Importer, Diagnostics, Visual Polish & MVP Pilot Cut)
- **Traces to:** REQ-079, REQ-078, NFR-011
- **Owner Role(s):** Frontend Agent
- **Protected Paths Touched:** No
- **Dependencies:** TASK-041, TASK-042

## Context Read Manifest (L2/L3 Budget <= 2.5k tokens)
- **Code Files:**
  - `apps/web/src/App.tsx`
  - `apps/web/src/shared/AppShell.tsx`
  - `apps/web/src/features/admin/AuditLogPage.tsx`
- **Blueprint Line Ranges:**
  - `qa_diagnostics_slos_backups`: `docs/blueprint/10-quality-and-observability.md:68-87`
  - `ux_keyboard_shortcuts`: `docs/blueprint/09-ux-ia-and-design-system.md:82-96`

## Scope (Exact Files Expected)
- `apps/web/src/features/admin/AdminDiagnosticsPage.tsx`
- `apps/web/src/shared/HelpShortcutsModal.tsx`
- Wire `/admin/diagnostics` and `?` Help modal shortcut in `apps/web/src/App.tsx`

## Acceptance Criteria (Given / When / Then)
1. **Given** an `ORG_ADMIN` or `ORG_AUDITOR` visiting `/admin/diagnostics`,
   **Then** live DB latency/revision, worker heartbeat status, Slack mode/outbox/DLQ/degraded bindings, disk telemetry bar, backup & restore status, and top 10 recent deduplicated errors render cleanly.
2. **Given** an authenticated user pressing `?` outside editable fields or clicking "Shortcuts & Help",
   **Then** an accessible keyboard-shortcut & help modal opens and closes cleanly on `Escape`.

## Verification Commands (Must All Exit 0)
- `pnpm --dir apps/web typecheck`
- `pnpm --dir apps/web lint`
- `pnpm --dir apps/web build`
- `uv run --directory apps/api python ../../scripts/check_design_system.py`
