# TASK-021: Secure File Attachments (`BlobStore`, Magic-Byte MIME, SHA-256 Dedup & Thumbnails)

- **Milestone:** M2 (Tickets, FSM, Subtasks, Attachments, Search & My Work)
- **Traces to:** REQ-037
- **Owner Role(s):** Backend Agent, Security Reviewer
- **Protected Paths Touched:** No
- **Dependencies:** TASK-018

## Context Read Manifest (L2/L3 Budget <= 2.5k tokens)
- **Code Files:**
  - `apps/api/src/aegispm/attachments/models.py`
  - `apps/api/src/aegispm/shared/config.py`
- **Blueprint Line Ranges (from `docs/state/BLUEPRINT_MAP.yaml`):**
  - `11_4_file_upload_security_architecture_req_037_asm_`: `docs/blueprint/11-security.md` (`L52-L63`)

## Scope (Exact Files Expected)
- `apps/api/src/aegispm/attachments/blob_store.py`
- `apps/api/src/aegispm/attachments/service.py`
- `apps/api/src/aegispm/attachments/router.py`
- `apps/api/src/aegispm/main.py`
- `apps/api/tests/test_attachments.py`

## Acceptance Criteria (Given / When / Then)
1. **Given** a file upload <= 25 MB with matching allowlisted extension and magic bytes,
   **When** `POST /api/v1/tickets/{ticket_key}/attachments` runs,
   **Then** it deduplicates by SHA-256 on disk (`0640`), rejects `.svg`/`.html`/`.exe`/spoofed MIME bytes with `422`, and enforces 100 MB per-ticket cap.
2. **Given** an authenticated download or raster thumbnail request,
   **When** `GET /api/v1/attachments/{id}/download` or `/thumbnail` runs,
   **Then** PDP `project:read` is enforced (`404` for non-members) with `Content-Disposition: attachment` and `X-Content-Type-Options: nosniff`.

## Verification Commands (Must All Exit 0)
- `uv run --directory apps/api pytest tests/test_attachments.py tests/security/test_route_auth_coverage.py`
- `uv run --directory apps/api mypy --strict src tests`
