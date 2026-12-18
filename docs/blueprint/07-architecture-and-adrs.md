# 07 — System Architecture, Stack, Local IaC & ADRs

> **Traces to:** `REQ-056`–`REQ-085`, `NFR-001`–`NFR-020`, `ASM-003`, `ASM-005`, `ASM-010`, `ASM-012`–`ASM-015`.

---

## 1. Architecture Options Comparison

Evaluated against our scale envelope: **30–100 users, 10–25 active projects, 500–1,500 tickets/month (~100k tickets over 5 years), single 4–8 vCPU / 16 GB RAM office Linux server, 2–4 hrs/week post-MVP maintenance** (`ASM-001`, `ASM-003`, `ASM-005`).

| Criterion | Option A: **Modular Monolith + Outbox Worker** (SELECTED) | Option B: Microservices (Auth, Tickets, Slack, Reports) | Option C: Classic Unstructured Monolith |
|---|---|---|---|
| **Transactional Integrity** | **Strong:** Ticket write + audit event + Slack outbox commit in ONE Postgres transaction. | Weak: Requires distributed sagas/CDC across DBs. | Strong initially, erodes as cross-table shortcuts proliferate. |
| **Operational Footprint** | **Low:** 4 prod containers (`caddy`, `api`, `worker`, `postgres`), < 4 GB RAM. | High: 10+ containers, service discovery, message broker, high RAM/ops cost. | Low, same container count. |
| **Agentic Maintainability** | **High:** Enforced module contracts (`import-linter`) keep parallel agents isolated without network serialization tax. | Poor: Cross-service schema breaks and slow local E2E testing. | Poor: Circular imports and hidden coupling break agent edits over months. |
| **Scale-Up Path** | Clean: Outbox worker and Slack bridge already run in a separate process (`worker`), extractable cleanly if ever needed. | Over-engineered for 100 users. | Hard to split later due to tangled imports. |
| **Verdict** | **SELECT (`ADR-002`)** | Reject (unjustified complexity) | Reject (regression-prone) |

---

## 2. Enforced Modular Monolith Boundaries (`NFR-015`)

```mermaid
flowchart LR
    Browser[Office LAN Browsers] -->|HTTPS 443| Caddy[Caddy Reverse Proxy + Internal CA]
    Caddy -->|/api/* & /healthz| API[FastAPI Modular Monolith]
    Caddy -->|Static SPA| Web[Built React 19 Static Bundle]
    API -->|SQL + LISTEN/NOTIFY| PG[(PostgreSQL 16)]
    API -->|Content-Addressed Blobs| Disk[(Local Volume /data/blobs)]
    Worker[Background Worker + Slack Socket Mode] -->|SKIP LOCKED Outbox Poll| PG
    Worker -->|Outbound WSS + HTTPS 443| Slack[Slack API / Local fake-slack]
```

### 2.1 Backend Module Boundaries (`apps/api/src/aegispm/`)
1. `shared/` — DB engine, config, logging, OTel, `lexorank`, crypto, Problem Details errors, idempotency. (Imports nothing from domain modules.)
2. `identity/` — Users, sessions, PATs, password hashing, `AuthProvider`.
3. `rbac/` — Global/project roles, memberships, centralized `PDP`, permission matrix. (May import `identity` interfaces only.)
4. `audit/` — Append-only `audit_events` writer & query service. (Importable by all domain modules.)
5. `projects/` — Projects, templates, settings, archival.
6. `workflows/` — Workflow templates, statuses, FSM transition evaluators (pure domain logic + config).
7. `sprints/` — Sprint CRUD, lifecycle FSM, rollover orchestration.
8. `tickets/` — Tickets, subtasks, links, comments, labels, watchers, FTS search.
9. `attachments/` — Magic-byte validation, SHA-256 blob storage, streaming download, orphan GC.
10. `notifications/` — Slack bindings, rules, transactional outbox writer, `NotificationChannel` interface, Socket Mode runner, in-app inbox.
11. `reports/` — Daily burndown snapshotting, velocity, cycle-time, workload, portfolio aggregations.
12. `imports/` — CSV / Jira CSV / Trello JSON dry-run & execution pipelines.

**Mechanical Enforcement (`import-linter` in `pyproject.toml`, hard CI gate):**
* Each module exposes a public `service.py` + `schemas.py` facade.
* **Rule:** Module A may NEVER import `models.py` or `repository.py` directly from Module B. Violations fail CI immediately.
* Frontend enforces analogous rules via `eslint-plugin-boundaries` (`features/*` may only import from `shared/*`, never internals of another feature).

---

## 3. Recommended Tech Stack

| Layer | Technology (Pinned Baseline) | Justification |
|---|---|---|
| **Backend Runtime & API** | Python 3.12 + FastAPI 0.115+ + Pydantic v2 + Uvicorn (`uv` package manager) | Matches team ecosystem (`ASM-010`), first-class OpenAPI 3.1 generation, async SSE support, strict `mypy` typing, fast `uv` deterministic installs. |
| **ORM & Migrations** | SQLAlchemy 2.0 (async `psycopg` v3 driver) + Alembic | Explicit SQL control for `FOR UPDATE SKIP LOCKED`, `tsvector`, partial indexes, and tested up/down migrations. |
| **Database, Queue, Search & PubSub** | **PostgreSQL 16** (single engine) | Eliminates Redis, RabbitMQ, and Elasticsearch ops in MVP (`ADR-005`). Handles relational state, `tsvector` + `pg_trgm` FTS, transactional outbox queue (`FOR UPDATE SKIP LOCKED`), and SSE `LISTEN/NOTIFY`. |
| **Background Worker** | Dedicated Python `worker` entrypoint (`aegis-worker`) | Runs outbox poller (500ms / `NOTIFY`-woken), scheduled cron tasks (daily overdue digest, daily burndown snapshot, weekly blob GC), and Slack Socket Mode listener in one lean container. |
| **Frontend** | TypeScript 5.6 + React 19 + Vite 6 + pnpm | Fast HMR, <250 KB gzipped bundle (`NFR-002`), huge ecosystem, clean static build served by Caddy (no Node SSR server in prod). |
| **Frontend Libraries** | TanStack Query v5, TanStack Router, Tailwind CSS v4, Radix UI Primitives, `@dnd-kit/core` + `@dnd-kit/sortable`, React Hook Form + Zod, `openapi-typescript`, Recharts (lean SVG charts for burndown/velocity), Lucide React icons | Accessible headless primitives (WCAG 2.2 AA), zero unthemed UI-kit bloat, end-to-end generated API types from OpenAPI. |
| **File Storage** | Local mounted volume (`/var/lib/aegispm/blobs`) behind `BlobStore` interface | Zero MinIO/S3 container overhead for ~50 GB/year (`ASM-003`); `BlobStore` protocol allows drop-in S3/MinIO migration later. |
| **Reverse Proxy & Internal TLS** | Caddy 2 (`caddy:2.9-alpine`) | Native automatic internal CA (`tls internal`) for `pm.office.local` / LAN IP, zero-config HTTP/2 & TLS 1.3, serves built frontend assets directly, proxies `/api/*` and SSE with zero buffering. |

---

## 4. Local Infrastructure-as-Code & Deployment Topology

All infrastructure lives in `infra/` and is executed idempotently by the Setup Agent (`16-setup-runbook.md`).

### 4.1 Docker Compose Profiles (`infra/docker-compose.yml` + overlays)
* **Production (`docker-compose.prod.yml`):** 4 containers only:
  1. `caddy` (ports `80`, `443` bound to LAN interface; serves React static bundle + internal TLS + security headers)
  2. `api` (FastAPI + Uvicorn 2–4 workers; internal port `8000` only; runs `alembic upgrade head` via dedicated one-shot `migrate` init container before traffic switches)
  3. `worker` (Outbox processor + Scheduler + Slack Socket Mode; outbound HTTPS 443 only)
  4. `postgres` (`postgres:16-alpine`; internal network only; tuned for 16 GB host: `shared_buffers=2GB`, `effective_cache_size=6GB`, `work_mem=16MB`)
* **Development / CI (`docker-compose.dev.yml`):** Adds `fake-slack` (local Slack API + Socket Mode simulator on internal port `9090`), `mailpit` (future v1 SMTP test harness), and exposes hot-reload ports on `127.0.0.1` only.
* **Environment Parity:** Dev, Staging (`prod-sim`), and Production build from the **exact same multi-stage `Dockerfile`** and pinned lockfiles (`uv.lock`, `pnpm-lock.yaml`).

### 4.2 Zero-Surprise Upgrades & Rollback (`14-onboarding-and-ops.md`)
1. `scripts/deploy.sh` runs preflight checks -> takes mandatory pre-upgrade encrypted DB backup -> pulls/loads versioned immutable image tag (`aegispm:<git-sha>`) -> runs `migrate` container -> starts `api` + `worker` -> polls `/readyz` for 60s.
2. If `/readyz` fails, `scripts/rollback.sh` restores previous image tag (and pre-upgrade DB dump if schema migrated) automatically.

---

## 5. API Design & Contract Discipline

* **Contract-First OpenAPI 3.1:** Backend exports deterministic `contracts/openapi.json` via `uv run aegis-cli export-openapi`. Frontend generates TypeScript client types via `pnpm run generate:api-types`. CI fails if `contracts/openapi.json` or generated types are out of sync with backend code.
* **Versioning:** URI prefix `/api/v1/...`. Additive fields are non-breaking; breaking changes require `/api/v2/` or deprecation window.
* **Pagination:** Keyset/cursor pagination (`?cursor=<opaque>&limit=50`, max `100`) on activity logs, comments, audit logs, and notifications; offset/cursor hybrid on filtered ticket tables returning `{ "items": [...], "next_cursor": "...", "total_estimate": 142 }`.
* **Error Model (RFC 9457 Problem Details [`FACT`]):**
  ```json
  {
    "type": "https://aegispm.local/errors/invalid-transition",
    "title": "Invalid ticket transition",
    "status": 422,
    "detail": "Transition from IN_PROGRESS to DONE requires QA_REVIEWER or PROJECT_LEAD when QA gate is enabled.",
    "error_code": "QA_GATE_REQUIRED",
    "request_id": "req_01J..."
  }
  ```
* **Idempotency Keys:** `Idempotency-Key` header supported on all non-idempotent `POST` creation/import/bulk endpoints.
* **Rate Limiting:** Per-IP and per-actor sliding window limits enforced at API middleware (Auth login: `20/15m`; PAT/API general: `300/min`; Bulk/Export/Import: `10/min`), returning `429 Too Many Requests` + `Retry-After`.
* **Outbound Webhooks (v1, `REQ-084`):** Project-scoped webhook endpoints subscribed to domain events, delivered via the same `notification_outbox` with `X-Aegis-Signature: sha256=<hmac>` and 5s timeout.

---

## 6. Scalability Envelope & Bottleneck Roadmap

| Dimension | Current Office (`ASM-003`) | 24-Mo Target | Comfort Ceiling (This Architecture) | First Bottleneck & Scale-Up Path |
|---|---|---|---|---|
| **Users (Total / Concurrent)** | 30–50 / ~20 | 100 / ~50 | 300 / ~120 | **Uvicorn SSE connections:** Move SSE fanout to Redis Pub/Sub only if concurrent SSE streams exceed 250. |
| **Active Projects** | 10–15 | 25 | 150 | **Slack Socket Mode rate limits:** Per-channel tier limits (`1 msg/sec/channel`); already mitigated by coalescing & per-channel outbox pacing. |
| **Tickets (Total)** | ~15k/yr | ~40k | ~500k | **PostgreSQL FTS latency (>300ms p95):** Partition `audit_events` by year; swap search repository adapter to Meilisearch only if FTS p95 exceeds 250ms. |
| **Attachments** | ~25 GB/yr | ~100 GB | ~200 GB (on 250 GB SSD) | **Disk capacity (>75% full):** Swap `LocalBlobStore` for `S3BlobStore` (MinIO or office NAS mount) with zero API/schema changes. |

---

## 7. Architecture Decision Records (`ADR-001`–`ADR-014`)

### `ADR-001`: Custom Build vs. Adopt Self-Hosted PM Platform
* **Context:** Need locally hosted PM app with strict per-project Slack isolation over inbound-blocked LAN, deep RBAC/state guards, and Linear-grade daily UX (`03-build-vs-adopt.md`).
* **Options:** (1) Plane CE, (2) OpenProject CE, (3) Redmine, (4) YouTrack Paid, (5) Custom `AegisPM`.
* **Decision:** Build custom `AegisPM`.
* **Consequences:** Full control over RBAC, Slack isolation, and UX; accepts ~2–4 hrs/week owned maintenance mitigated by Antigravity harness and strict MVP scope.
* **Revisit If:** Maintenance drops to 0 hrs/week or leadership approves recurring YouTrack/Plane Enterprise seat budget and relaxes Slack isolation guarantees.

### `ADR-002`: Modular Monolith with Separate Worker Process
* **Context:** Single-host LAN deployment maintained by a small team + autonomous coding agents.
* **Options:** (1) Microservices, (2) Unstructured monolith, (3) Enforced Modular Monolith + Outbox Worker.
* **Decision:** Enforced Modular Monolith (`import-linter` boundaries) + single `worker` container.
* **Consequences:** Single-DB ACID transactions for outbox/audit, fast E2E CI, zero distributed-tracing overhead; requires discipline to honor module facades.
* **Revisit If:** User count exceeds 500 or independent deployment cadence across >3 engineering squads is required.

### `ADR-003`: Backend Stack — Python 3.12 + FastAPI + SQLAlchemy 2 + `uv`
* **Context:** Team already develops Python backends with `uv` and Alembic (`ASM-010`).
* **Options:** (1) Python/FastAPI, (2) TypeScript/NestJS, (3) Go/Chi.
* **Decision:** Python 3.12 + FastAPI + SQLAlchemy 2.0 async + Alembic + `uv`.
* **Consequences:** Native OpenAPI 3.1 schema generation, fast deterministic installs via `uv`, strong typing via `mypy --strict`; slightly higher per-request CPU than Go (irrelevant at <=300 users).
* **Revisit If:** Maintainer team transitions exclusively to Go or Node.js.

### `ADR-004`: Frontend Stack — React 19 + TypeScript + Vite + Tailwind v4 + Radix UI
* **Context:** Daily-driver keyboard-first SPA with strict accessibility and anti-slop design tokens (`09-ux-ia-and-design-system.md`).
* **Options:** (1) React + Vite SPA, (2) Next.js SSR, (3) HTMX + Jinja templates.
* **Decision:** React 19 + TypeScript + Vite static SPA served by Caddy.
* **Consequences:** Zero Node runtime in production, rich optimistic drag-and-drop and keyboard UX, clean OpenAPI type codegen; no SEO needed for internal LAN app.
* **Revisit If:** Public SEO-indexed portal pages become a requirement.

### `ADR-005`: Single-Database PostgreSQL 16 (No Redis/RabbitMQ/Elasticsearch in MVP)
* **Context:** Minimize single-host operational failure modes and RAM usage (`NFR-018`).
* **Options:** (1) Postgres + Redis + RabbitMQ + Meilisearch, (2) PostgreSQL 16 only.
* **Decision:** PostgreSQL 16 handles relational storage, `tsvector`/`pg_trgm` FTS, transactional outbox queue (`FOR UPDATE SKIP LOCKED`), and `LISTEN/NOTIFY` SSE.
* **Consequences:** One stateful service to back up, monitor, and restore; zero cache/broker desync bugs.
* **Revisit If:** Search p95 exceeds 250ms, outbox throughput exceeds 100 jobs/sec sustained, or concurrent SSE exceeds 250 connections.

### `ADR-006`: Local Content-Addressed File Storage Behind `BlobStore` Protocol
* **Context:** ~50 GB/year attachments under 25 MB on local 250 GB SSD (`ASM-003`, `ASM-019`).
* **Options:** (1) MinIO S3 container, (2) Postgres `BYTEA`, (3) Local SHA-256 content-addressed filesystem behind `BlobStore` interface.
* **Decision:** Local filesystem volume `/var/lib/aegispm/blobs/aa/bb/<sha256>` with `BlobStore` abstraction.
* **Consequences:** Automatic deduplication, zero MinIO ops overhead, simple rsync/tar backups; tied to single host until switched to S3/NFS.
* **Revisit If:** Attachment volume exceeds 150 GB or horizontal multi-host API scaling is adopted.

### `ADR-007`: Real-Time Sync via SSE + Postgres `LISTEN/NOTIFY` (Over WebSockets)
* **Context:** Live board/inbox updates during standups without heavy bidirectional socket state.
* **Options:** (1) WebSockets, (2) Short polling, (3) Server-Sent Events (SSE).
* **Decision:** SSE over HTTPS/2 via Caddy with Postgres `LISTEN/NOTIFY` minimal invalidation events.
* **Consequences:** Native browser auto-reconnect, works seamlessly through proxies, standard cookie auth, mutations remain normal REST calls with idempotency/ETags.
* **Revisit If:** Collaborative real-time multi-cursor document editing (CRDT) is ever added.

### `ADR-008`: Slack Integration via Socket Mode + Web API + Transactional Outbox
* **Context:** Office LAN server has zero inbound public ports; outbound HTTPS 443 allowed (`ASM-005`).
* **Options:** (1) Public Events API (requires reverse tunnel/public ingress), (2) Incoming Webhooks only (no channel metadata/private verification/commands), (3) Socket Mode + Web API + Outbox.
* **Decision:** Socket Mode + Web API + Transactional Outbox (`08-slack-integration.md`).
* **Consequences:** Zero public attack surface, strict private-channel verification, resilient offline queuing; requires one `xapp-` app-level token alongside `xoxb-` bot token at `HG-003`.
* **Revisit If:** Server becomes strictly air-gapped (disable Slack module) or app migrates to public cloud with >100 workspaces.

### `ADR-009`: Caddy Reverse Proxy with Agent-Generated Internal TLS CA
* **Context:** LAN app needs real HTTPS for `Secure` cookies, Web Crypto, and browser security without public Let's Encrypt HTTP-01 challenges.
* **Options:** (1) Plain HTTP on LAN (breaks Secure cookies/security), (2) Nginx + manual OpenSSL scripts, (3) Caddy 2 with `tls internal` / agent-managed root CA.
* **Decision:** Caddy 2 with deterministic internal root CA stored in `infra/certs/` (public root cert exported for one-time office workstation trust at `HG-005`).
* **Consequences:** Automatic leaf cert renewal for `pm.office.local` and LAN IP SAN, simple Caddyfile, strict security headers built in.
* **Revisit If:** IT provides an enterprise PKI / ACME internal CA or public DNS-01 Let's Encrypt certificate.

### `ADR-010`: Local Argon2id Auth + Session Cookies in MVP, OIDC Interface for v1
* **Context:** Fast MVP delivery without blocking on corporate IdP setup (`ASM-006`).
* **Options:** (1) Keycloak container + OIDC on Day 1, (2) JWT in `localStorage`, (3) Argon2id + HttpOnly session cookies behind `AuthProvider` interface.
* **Decision:** Argon2id + server-side opaque session cookies (`HttpOnly`, `Secure`, `SameSite=Lax`) + `AuthProvider` protocol.
* **Consequences:** Instant session revocation on offboarding (unlike stateless JWTs), zero XSS token theft via `localStorage`, clean drop-in OIDC in v1.
* **Revisit If:** Company mandates SSO prior to pilot launch.

### `ADR-011`: UUIDv7 Primary Keys + Atomic Monotonic `PROJ-123` Keys
* **Context:** Need non-enumerable internal IDs and human-friendly immutable ticket references.
* **Options:** (1) Auto-increment integer PKs, (2) Random UUIDv4, (3) UUIDv7 + `project_counters` atomic sequence.
* **Decision:** UUIDv7 PKs + `project_counters` for `PROJ-123`.
* **Consequences:** Zero ID enumeration, optimal Postgres B-tree index locality, familiar Jira/Linear ticket keys.
* **Revisit If:** Never expected; core schema invariant.

### `ADR-012`: LexoRank Fractional Indexing for Drag-and-Drop Ordering
* **Context:** Frequent board/backlog reordering during sprint planning without locking full lists.
* **Options:** (1) Integer positions (O(N) updates), (2) Floating point (precision exhaustion quickly), (3) Base-36 LexoRank strings with background rebalance guard.
* **Decision:** Base-36 LexoRank (`COLLATE "C"`).
* **Consequences:** O(1) single-row reorder writes, conflict-resistant concurrent drags; requires small pure-Python utility and rare rebalance job.
* **Revisit If:** Never expected.

### `ADR-013`: Four Verified Workflow Templates in MVP (No Arbitrary Graph Editor)
* **Context:** Prevent Jira-style configuration sprawl and state-machine regressions (`02-requirements.md`).
* **Options:** (1) Arbitrary custom workflow graph editor in MVP, (2) Single rigid Scrum workflow, (3) 4 built-in verified templates (Scrum, Kanban, Design, Ops) with toggleable QA/Sprint flags.
* **Decision:** 4 verified templates in MVP; controlled custom-status extension evaluated in v2.
* **Consequences:** Immediate adoption for both dev and non-dev teams, 100% property-tested FSMs, zero admin configuration paralysis.
* **Revisit If:** A new department requires distinct states unsupported by the 4 templates + optional QA/Approval toggles.

### `ADR-014`: OpenAPI Contract-First Type Generation & Local Fake-Slack Harness
* **Context:** Autonomous agents working across frontend, backend, and Slack integrations over months will drift without mechanical contracts.
* **Options:** (1) Handwritten TS interfaces + manual Slack testing, (2) Generated OpenAPI TS types + containerized `tools/fake-slack` server.
* **Decision:** Mandatory `contracts/openapi.json` -> `openapi-typescript` pipeline + local `fake-slack` server for 100% offline CI and E2E tests.
* **Consequences:** Compile-time API drift detection, zero human wait during Slack development, deterministic isolation/chaos testing.
* **Revisit If:** Never; foundational harness invariant.
