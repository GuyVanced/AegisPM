# 12 — Agentic Development Harness Design (Antigravity Orchestrator)

> **Primary Reader:** Antigravity Orchestrator (`agy`) and all sub-agents.
> **Mission:** Enable autonomous, safe, multi-month construction and maintenance of `AegisPM` with zero silent regressions, clean context-compaction recovery, strict protected-path governance, and minimal human interruption (human approves at declared gates only).

---

## 1. Repository Layout & Source-of-Truth Hierarchy

```text
aegispm/
├── AGENTS.md                           # Primary agent entry point (read FIRST every session)
├── CHANGELOG.md                        # Keep-a-Changelog milestone & release log
├── docs/
│   ├── blueprint/                      # Immutable architectural source of truth (00..17)
│   ├── approvals/
│   │   └── APPROVALS.md                # Versioned human gate sign-off log (HG-001..HG-006)
│   ├── state/
│   │   ├── PROGRESS.md                 # Living milestone & task status board (updated every task)
│   │   ├── DECISIONS.md                # Micro-decisions & assumption deltas since blueprint
│   │   ├── KNOWN_PITFALLS.md           # Regression memory (updated on EVERY bug fix)
│   │   ├── TRACEABILITY.csv            # Machine-checked REQ -> Spec -> Task -> Code -> Test map
│   │   ├── BLOCKERS.md                 # Active & resolved blockers (Blocker Protocol)
│   │   └── handoffs/                   # Session handoff snapshots (YYYY-MM-DD-session-NN.md)
│   ├── reviews/                        # Independent UX, QA, and Security review reports
│   └── uat/                            # Agent-generated UAT scripts & feedback logs
├── .agent/
│   ├── rules/                          # Hard behavioral constraints loaded by orchestrator
│   │   ├── 00-core-invariants.md
│   │   ├── 01-protected-paths.md
│   │   ├── 02-testing-and-no-weakening.md
│   │   └── 03-anti-slop-ui.md
│   ├── roles/                          # Role prompts & write-scope manifests (9 roles)
│   ├── workflows/                      # Executable loops (/preflight, /slice, /review, /gate, /bugfix)
│   └── templates/                      # TASK-xxx.md, SPEC-delta.md, BLOCKER.md, GATE-pack.md
├── tasks/
│   ├── backlog/                        # Queued vertical slices (TASK-001.md ..)
│   ├── active/                         # In-progress slices (max 1 per agent worktree)
│   └── done/                           # Completed & verified slices
├── contracts/
│   └── openapi.json                    # Generated authoritative API contract (CI drift-checked)
├── apps/
│   ├── api/                            # Python 3.12 FastAPI modular monolith + worker + CLI
│   └── web/                            # React 19 + TypeScript + Vite SPA
├── tools/
│   └── fake-slack/                     # Offline Slack API + Socket Mode simulator
├── infra/
│   ├── docker-compose.yml              # Base stack
│   ├── docker-compose.dev.yml          # Dev + fake-slack + mailpit
│   ├── docker-compose.prod.yml         # Hardened LAN production stack
│   ├── caddy/                          # Caddyfile + internal CA config
│   └── slack/app-manifest.yaml         # Ready-to-import Slack App manifest (HG-003)
├── scripts/
│   ├── doctor.sh / doctor.ps1          # Session & setup preflight verification
│   ├── bootstrap.sh / bootstrap.ps1    # One-command idempotent setup
│   ├── ci.sh / ci.ps1                  # Full local CI parity runner
│   ├── check_design_system.py          # Anti-slop & token linter
│   ├── check_traceability.py           # Verifies REQ -> Task -> Test coverage
│   ├── backup.sh / restore-verify.sh   # Encrypted backup & ephemeral restore drill
│   └── deploy.sh / rollback.sh         # Zero-surprise LAN deploy & rollback
└── tests/
    ├── e2e/                            # Playwright E2E, visual capture & axe-core a11y
    └── load/                           # k6 / Locust NFR-001 latency verification
```

### Source-of-Truth Priority (Conflict Resolution)
`docs/approvals/APPROVALS.md` > `docs/blueprint/02-requirements.md` > `docs/blueprint/04..11` > `docs/blueprint/07-architecture-and-adrs.md` > `tasks/` > `apps/` code.

---

## 2. Agent Roles, Scopes & Handoff Boundaries

No single monolithic prompt does everything. The Antigravity Orchestrator dispatches scoped specialist roles with explicit file-system allowlists and denylists:

| Role | Primary Responsibilities | Allowed Write Paths | Strictly Forbidden Paths / Actions |
|---|---|---|---|
| **1. Orchestrator** | Session preflight, milestone sequencing, task dispatch, worktree coordination, compaction handoffs, preparing Human Gate packs (`17`). | `docs/state/**`, `tasks/**`, `artifacts/**`, `CHANGELOG.md` | Never writes production app code directly without delegating to a specialist; never signs off a Human Gate on behalf of the human. |
| **2. Setup / DevOps Agent** | Owns environment, `scripts/doctor`, `scripts/bootstrap`, Docker/Caddy IaC, local/remote CI, `tools/fake-slack`, seed data, backups, deploy scripts, and **all technical workarounds**. | `infra/**`, `scripts/**`, `tools/**`, `.github/**`, `.githooks/**`, `apps/**/Dockerfile` | Never modifies RBAC policy (`rbac/`), FSM rules (`workflows/`), or tests to silence failures. |
| **3. Planner Agent** | Decomposes milestones (`13`) into small vertical-slice `TASK-xxx.md` files with Given/When/Then acceptance criteria and `REQ-xxx` IDs; updates `TRACEABILITY.csv`. | `tasks/**`, `docs/state/TRACEABILITY.csv` | Never writes `apps/` code or alters `docs/blueprint/` without an approved ADR. |
| **4. Architect Agent** | Owns module contracts, OpenAPI contract reviews, Alembic schema design, ADRs, and cross-module boundary fixes (`import-linter`). | `docs/blueprint/07-*`, `contracts/**`, `apps/api/alembic/**`, `apps/api/src/aegispm/shared/**` | Never weakens `import-linter` or `mypy --strict` config. |
| **5. Backend Agent** | Implements FastAPI routes, services, repositories, FSM guards, PDP checks, outbox/Slack logic, unit + integration + RBAC + Hypothesis tests. | `apps/api/**`, `contracts/openapi.json` | Never touches `apps/web/**`, `infra/docker-compose.prod.yml`, or `.agent/rules/**`. |
| **6. Frontend Agent** | Implements React 19 views, TanStack Query/Router state, design-system components, keyboard shortcuts, Vitest tests, OpenAPI TS type codegen. | `apps/web/**` | Never modifies backend code or weakens `check_design_system.py` / ESLint rules. |
| **7. UX Reviewer Agent** | Independent read-only audit of Playwright light/dark screenshots, 8 component states, keyboard traces, axe-core reports, and anti-slop compliance; writes `docs/reviews/ux-review-*.md`. | `docs/reviews/**`, `tasks/backlog/` (defect tickets only) | Never approves its own fixes; never edits `apps/web/**` directly (hands fixes back to Frontend Agent). |
| **8. QA Agent** | Authors Playwright E2E journeys, visual regression baselines, load scripts, migration up/down tests, `fake-slack` chaos tests, and UAT packs. | `tests/**`, `docs/uat/**`, `docs/reviews/qa-*.md` | Never modifies application source code to make tests pass; never skips failing tests. |
| **9. Security Reviewer Agent** | Mandatory reviewer for all **Protected Paths**; audits RBAC matrix diffs, auth/crypto/upload changes, CSP/headers, `gitleaks`/`pip-audit`, and abuse-case tests. | `docs/reviews/sec-*.md`, `apps/api/tests/security/**` | Never merges protected-path changes without passing matrix + route-coverage gates. |
| **10. Docs Keeper Agent** | Maintains `CHANGELOG.md`, `docs/state/KNOWN_PITFALLS.md`, admin/user quick-start guides, and runbooks aligned with merged code. | `docs/**` (excluding `approvals/`), `CHANGELOG.md`, `README.md` | Never edits application or test code. |

---

## 3. Spec-Driven Vertical-Slice Development Loop

Every feature ships as a thin, complete vertical slice (schema -> API -> RBAC/FSM -> UI -> tests) rather than horizontal multi-week backend-only branches.

```text
[REQ-xxx in 02-requirements.md]
        │
        ▼
1. PLAN: Planner creates tasks/backlog/TASK-xxx.md (vertical slice, Given/When/Then, REQ IDs)
        │
        ▼
2. CONTRACT: Update Alembic migration + FastAPI schema -> export contracts/openapi.json -> codegen TS types
        │
        ▼
3. IMPLEMENT (TDD/Invariant-first): Write failing RBAC/FSM/unit test -> implement Backend + Frontend
        │
        ▼
4. HARD VERIFY: Run ./scripts/ci.sh (lint, mypy, import-linter, design-lint, pytest, vitest, Playwright, axe)
        │
        ▼
5. INDEPENDENT REVIEW: Security Reviewer (if Protected Path) + QA/UX Reviewer inspect diff & screenshots
        │
        ▼
6. MERGE & TRACE: Merge to main, move TASK-xxx -> tasks/done/, update PROGRESS.md + TRACEABILITY.csv
```

### 3.1 Mandatory Task Template (`.agent/templates/TASK-template.md`)
```markdown
# TASK-042: <Short Imperative Title>
- **Milestone:** M2 (Core Lifecycle)
- **Traces to:** REQ-038, REQ-039, NFR-003
- **Owner Role(s):** Backend Agent, Frontend Agent, QA Agent
- **Protected Paths Touched:** Yes (`apps/api/src/aegispm/workflows/`) -> Security Reviewer REQUIRED
- **Dependencies:** TASK-038

## Scope (Exact Files Expected)
- `apps/api/src/aegispm/workflows/ticket_fsm.py`
- `apps/web/src/features/tickets/StatusSelect.tsx`

## Acceptance Criteria (Given / When / Then)
1. **Given** a project with `qa_gate_enabled=true` and a ticket in `IN_REVIEW`,
   **When** a `CONTRIBUTOR` calls `POST /api/v1/tickets/{id}/transition` with `to_status=DONE`,
   **Then** server returns `403 Forbidden` (`error_code: QA_GATE_REQUIRED`) and ticket remains `IN_REVIEW`.
2. **Given** the same ticket,
   **When** a `QA_REVIEWER` transitions to `DONE`,
   **Then** server returns `200 OK`, sets `completed_at`, logs activity, and enqueues outbox event if rule enabled.

## Verification Commands (Must All Exit 0)
- `uv run pytest apps/api/tests/workflows/test_ticket_fsm.py apps/api/tests/security/test_rbac_matrix.py`
- `pnpm --filter web test`
- `pnpm --filter e2e test tests/e2e/ticket-transitions.spec.ts`
```

### 3.2 Traceability Enforcement (`scripts/check_traceability.py`)
`docs/state/TRACEABILITY.csv` maps `req_id,spec_file,task_id,code_paths,test_ids,status`. At the close of every milestone, `scripts/check_traceability.py` verifies that **100% of `MVP` requirements** (`REQ-001`–`REQ-085` tagged `MVP`) link to an existing `tasks/done/TASK-*.md` and at least one passing automated test ID.

---

## 4. Hard Verification Gates & Anti-Cheat Guardrails

No agent can mark a task `done` or merge to `main` unless `./scripts/ci.sh` exits `0` cleanly.

### 4.1 Hard Guardrails (Encoded in `.agent/rules/`)
1. **No Weakening Tests to Go Green:** Git pre-push hook and Reviewer checklist flag any diff removing `assert`, adding `@pytest.mark.skip`/`test.skip`/`xfail`, loosening `mypy`/`ruff`/`eslint` rules, or deleting rows from `policy_matrix.py`. Any legitimate test change requires explicit rationale in the PR description and QA Reviewer sign-off.
2. **No Scope Creep:** An agent executing `TASK-042` may not opportunistically refactor unrelated modules. Out-of-scope improvements discovered during work are logged as new `tasks/backlog/TASK-*.md` entries.
3. **Protected Paths Requiring Elevated Review:** Changes to any path below automatically trigger mandatory **Security Reviewer Agent** inspection (and Human Gate `HG-002`/`HG-005` approval if altering production schema policy, permissions model, or deploy secrets):
   * `apps/api/src/aegispm/rbac/**`
   * `apps/api/src/aegispm/identity/**`
   * `apps/api/alembic/versions/**`
   * `apps/api/src/aegispm/notifications/isolation*` & `outbox*`
   * `infra/docker-compose.prod.yml`, `infra/caddy/**`, `scripts/deploy.sh`
   * `.agent/rules/**` (agents CANNOT modify `.agent/rules/**` without explicit human approval!)

---

## 5. Context Management, Compaction Recovery & Parallel Worktrees

Autonomous sessions span days and undergo context compaction. Agents NEVER rely on chat memory.

### 5.1 Mandatory Session Boot Protocol (Every Session & Post-Compaction)
At the start of EVERY session (or immediately after context compaction), the agent executes in exact order:
1. Read `AGENTS.md` (1-page routing sheet).
2. Read `docs/state/PROGRESS.md` (current milestone, active tasks, next ready task).
3. Read `docs/state/BLOCKERS.md` and latest `docs/state/handoffs/*.md`.
4. Read `docs/state/KNOWN_PITFALLS.md` (mandatory before editing code).
5. Run `./scripts/doctor.sh` (or `.\scripts\doctor.ps1`) to verify Docker, DB, ports, and tools are healthy.

### 5.2 Session Handoff & Context Hygiene
* Before closing a session or when context reaches ~70% capacity, the Orchestrator writes `docs/state/handoffs/YYYY-MM-DD-session-NN.md` containing:
  * Exact Git commit SHA & branch status
  * Tasks completed, task currently in progress (with exact failing/passing test command)
  * Open blockers or pending Human Gates
  * Exact first command for the next session.

### 5.3 Parallel Agent Conflict Avoidance
* When running 2–3 specialist agents concurrently (e.g., Backend Agent on `TASK-021` + Frontend Agent on `TASK-022`), each agent runs in its own isolated **Git worktree** (`git worktree add ../wt-task-021 -b feat/task-021`).
* Orchestrator enforces **non-overlapping file ownership** across concurrent tasks (never two active tasks editing `alembic/versions/` or `contracts/openapi.json` simultaneously; migrations merge sequentially onto `main` first).
* Merge queue runs `./scripts/ci.sh` on rebased `main` before fast-forwarding.

---

## 6. Regression Memory (`docs/state/KNOWN_PITFALLS.md`)

Every bug fixed during development, QA, UAT, or production MUST append a structured entry to `docs/state/KNOWN_PITFALLS.md`:

```markdown
### PITFALL-001: Search query leaked ticket count for archived/non-member project
- **Date / Commit:** 2026-12-22 / `a1b2c3d`
- **Root Cause:** `COUNT(*)` subquery ran before joining `project_memberships`.
- **Invariant / Rule:** Always wrap ticket reads inside `scoped_tickets_cte(actor_id)` before any aggregation or FTS ranking.
- **Regression Test:** `apps/api/tests/security/test_rbac_matrix.py::test_search_total_zero_for_non_member`
```

---

## 7. Autonomy, Blocker Protocol, Retry Rules & Human Checkpoints

### 7.1 Autonomous vs. Approval-Required Matrix
| Category | Agent Acts Autonomously | Always Requires Human Gate (`17`) |
|---|---|---|
| **Code & Local Dev** | Scaffold repo, write code/tests, run local Docker Compose, run migrations on local/dev/test DB, run `fake-slack`, generate screenshots, commit to feature branches, merge passing tasks to `main`. | Modifying `.agent/rules/**`, weakening security/RBAC invariants, or changing an approved `ADR`. |
| **Infrastructure & Secrets** | Generate local dev secrets, generate Caddy internal CA locally, build release tarballs, run `prod-sim` dry runs. | Installing OS/admin-level packages (`HG-001`), supplying real Slack tokens (`HG-003`), supplying prod SSH key/DNS/secrets (`HG-005`), executing first prod deploy or destructive prod DB/data changes. |
| **External Communication** | Posting to `tools/fake-slack` in dev/CI. | Posting to ANY real company Slack channel (`HG-003` verified test only after explicit approval). |
| **Product / UX / Release** | Running UX Reviewer pass, preparing screenshot packs, preparing UAT environment & scripts. | Approving blueprint (`HG-002`), approving UX/Visual polish (`HG-004`), conducting employee UAT & Go-Live sign-off (`HG-006`). |

### 7.2 Self-Repair & Blocker Protocol
* **Retry Budget:** On a flaky test, build error, or dependency glitch, the agent diagnoses root cause and retries up to **3 distinct hypotheses**. Never blind-loop the exact same failing command.
* **When Genuinely Blocked:**
  1. Write a structured entry in `docs/state/BLOCKERS.md` (`BLK-xxx`: symptom, exact command + stderr excerpt, 2–3 concrete options with recommendation, which tasks are blocked vs. unblocked).
  2. **Do NOT halt the entire project.** Immediately switch to the highest-priority independent unblocked task in `tasks/backlog/` (e.g., if `HG-003` Slack tokens are pending, continue building Board, Reports, and `fake-slack` E2E tests).
  3. Surface `BLK-xxx` concisely at the next consolidated Human Gate.

---

## 8. Dogfooding Protocol (From Milestone 3 Onward)

Once Milestone 3 (`Core Lifecycle + Board + Auth + Slack Fake/Live`) passes CI:
1. The Setup Agent runs `aegis-cli import --format=markdown-tasks tasks/backlog/` to seed an internal `AEGIS` project inside the local `AegisPM` instance.
2. All Milestone 4 and Milestone 5 (`v1`) tasks, UAT defects, and bug reports are tracked inside `AegisPM` itself (synced with `tasks/` via `aegis-cli export-tasks` using a scoped PAT).
3. Friction encountered while managing `AegisPM` inside `AegisPM` immediately feeds into UX refinements prior to office-wide rollout.
