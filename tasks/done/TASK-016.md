# TASK-016: M2 Alembic Migration `0003` & Core Domain ORM Models

- **Milestone:** M2 (Tickets, FSM, Subtasks, Attachments, Search & My Work)
- **Traces to:** REQ-031, REQ-032, REQ-033, REQ-034, REQ-035, REQ-036, REQ-037, REQ-039, REQ-040, REQ-043, REQ-046, REQ-064, REQ-066, REQ-068, NFR-014
- **Owner Role(s):** Architect Agent, Backend Agent
- **Protected Paths Touched:** Yes (`apps/api/alembic/versions/**`) -> Security Reviewer REQUIRED
- **Dependencies:** None (first M2 slice)

## Context Read Manifest (L2/L3 Budget <= 2.5k tokens)
- **Code Files:**
  - `apps/api/alembic/env.py`
  - `apps/api/alembic/versions/0002_m1_identity_rbac_projects.py`
  - `apps/api/src/aegispm/audit/models.py`
- **Blueprint Line Ranges (from `docs/state/BLUEPRINT_MAP.yaml`):**
  - `04_2_core_entities_ownership_invariants`: `docs/blueprint/04-domain-and-data.md` (`L56-L88`)
  - `04_3_1_id_ticket_key_strategy_req_031_asm_023`: `docs/blueprint/04-domain-and-data.md` (`L91-L97`)
  - `04_3_5_full_text_search_indexing_req_066_nfr_001`: `docs/blueprint/04-domain-and-data.md` (`L127-L143`)

## Scope (Exact Files Expected)
- `apps/api/src/aegispm/shared/models.py` (`IdempotencyKey`)
- `apps/api/src/aegispm/audit/models.py` (add `idx_audit_events_project_resource`)
- `apps/api/src/aegispm/tickets/models.py` (`ProjectCounter`, `Ticket`, `TicketLabel`, `TicketLink`, `TicketWatcher`, `Comment`, `SavedView`)
- `apps/api/src/aegispm/attachments/models.py` (`FileBlob`, `Attachment`)
- `apps/api/src/aegispm/notifications/models.py` (`InAppNotification`)
- `apps/api/alembic/env.py` (register new M2 models)
- `apps/api/alembic/versions/0003_m2_tickets_attachments_search.py`
- `apps/api/tests/test_m2_schema.py`

## Acceptance Criteria (Given / When / Then)
1. **Given** a fresh or M1-migrated PostgreSQL 16 database,
   **When** `uv run alembic upgrade head`, `downgrade -1`, `upgrade head`, and `alembic check` run,
   **Then** all commands exit `0` with zero metadata drift (`No new upgrade operations detected.`).
2. **Given** `tickets`, `ticket_links`, `file_blobs`, `idempotency_keys`, and `saved_views` tables exist,
   **When** inserting invalid types/priorities, negative story points, `version < 1`, self-links, or blobs > 25 MB,
   **Then** PostgreSQL enforces all CHECK and UNIQUE constraints and `trg_tickets_search_tsv` populates `search_tsv` automatically.

## Verification Commands (Must All Exit 0)
- `uv run --directory apps/api pytest tests/test_migrations.py tests/test_m2_schema.py`
- `uv run --directory apps/api mypy --strict src tests`
- `uv run --directory apps/api lint-imports`
- `pwsh -NoProfile -File .\scripts\ci.ps1`
