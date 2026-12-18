# 09 — UX Architecture, Information Architecture & Anti-Slop Design System

> **Traces to:** `REQ-006`, `REQ-025`, `REQ-042`, `REQ-048`, `REQ-051`, `REQ-054`, `REQ-064`, `REQ-067`–`REQ-073`, `REQ-078`, `REQ-083`, `NFR-002`, `NFR-003`, `NFR-011`, `HG-004`.

---

## 1. Visual Identity & Anti-Slop Positioning

### 1.1 Aesthetic Direction: **"Industrial Slate & Precision Amber"** (`RECOMMENDATION`)
Internal engineering and digital operations tools are stared at for 6–8 hours a day. They should feel like a precision cockpit (Linear, Raycast, Swiss railway timetables), **never** like a flashy SaaS landing page.
* **Surfaces:** Cool neutral graphite/slate hierarchy (`#F8F9FB` light canvas / `#0E1116` dark canvas) with crisp 1px hairline structural borders instead of soft muddy drop shadows.
* **Primary Brand Accent:** Deep Cobalt Steel (`#1D5FD6` light / `#5B9BFF` dark) for active states, primary actions, and keyboard focus rings.
* **Signal Accent:** High-contrast Precision Amber (`#B45309` / `#F59E0B`) reserved strictly for `Blocked` / `Urgent` / WIP-limit attention signals so risk pops instantly across a dense board.
* **Typography:** `Inter` (UI prose, crisp numerals with `font-variant-numeric: tabular-nums`) + `JetBrains Mono` (ticket keys `CORE-142`, sprint metrics, shortcut badges, timestamps, audit payloads). Both fonts are **self-hosted WOFF2** in `apps/web/public/fonts/` so the LAN app works 100% offline with zero Google Fonts requests.

### 1.2 Enforceable Anti-Slop Rules (Hard Automated Lint & Visual Checks)
Every anti-slop rule below is enforced by CI (`scripts/check_design_system.py` + ESLint + Playwright):

| Anti-Slop Rule | Automated Enforcement Mechanism |
|---|---|
| **No generic purple/violet/indigo SaaS gradients** | Regex lint fails build if `linear-gradient` / `bg-gradient-*` or raw hex purples (`#7c3aed`, `#8b5cf6`, `#6366f1`) appear in `apps/web/src/`. |
| **No unthemed component-library defaults** | Radix UI primitives are unstyled; all Tailwind classes must reference semantic design tokens (`bg-surface-1`, `text-ink-primary`, `border-hairline`) — arbitrary hex literals (`bg-[#...]`) banned in components outside `tokens.css`. |
| **No emoji used as UI icons** | AST/regex lint blocks Unicode emoji characters (`\p{Extended_Pictographic}`) in JSX/TSX source files and translation strings. All icons use **Lucide React** (`strokeWidth={1.75}`, explicit size tokens `14px`/`16px`/`20px`). |
| **No decorative glassmorphism or card-in-card nesting** | CSS lint forbids `backdrop-filter: blur` outside modal backdrops; max 1 card elevation level (no nested bordered cards inside cards on board/overview screens). |
| **No placeholder / Lorem Ipsum / fake metrics** | Lint fails on `lorem`, `ipsum`, `foo bar`, `TODO_COPY`, `John Doe`, or hardcoded fake KPI numbers in chart/dashboard components. Every screenshot and UAT build uses realistic seeded office data (`04-domain-and-data.md`). |
| **No vague empty states** | Every empty state component MUST supply all 3 required props: `title` (specific), `explanation` (why empty), and `action` (primary CTA or clear next step, hidden if user lacks permission). |
| **Consistent 4px spatial rhythm** | Custom ESLint Tailwind rule permits only approved spacing scale tokens (`0, 1, 1.5, 2, 3, 4, 5, 6, 8, 10, 12`); arbitrary `p-[13px]` values fail lint. |

---

## 2. Information Architecture & Navigation Model

```text
Persistent Left Rail (224px expanded / 56px icon-collapsed, shortcut `[`)
├── Global Section
│   ├── Search / Command Palette Trigger (Cmd/Ctrl+K)
│   ├── My Work (Home)                        -> /my-work
│   ├── Notifications Inbox (unread count)    -> /inbox
│   └── Portfolio Overview (role-gated)       -> /portfolio
├── Projects Section (Strictly filtered to member projects only)
│   └── [Active Project Switcher: CORE, DES, OPS...]
│       ├── Overview                          -> /p/:key/overview
│       ├── Board (Active Sprint or Kanban)   -> /p/:key/board
│       ├── Backlog & List                    -> /p/:key/backlog
│       ├── Sprint Planning (if sprints=true) -> /p/:key/sprints
│       ├── Reports                           -> /p/:key/reports
│       └── Project Settings (Admin/Lead)     -> /p/:key/settings/{general|members|slack|import}
└── Bottom Utility Rail
    ├── Admin Console (ORG_ADMIN/AUDITOR)     -> /admin/{users|projects|slack|diagnostics|audit}
    └── User Profile, Theme & Density Toggle  -> /settings/profile
```

* **Adaptive Non-Dev Chrome (`REQ-054`):** When a project has `sprints_enabled == false` (Design Review, General Ops templates), **Sprint Planning**, **Story Points**, and **Velocity/Burndown** tabs disappear completely — zero engineering jargon cluttering non-dev screens.

---

## 3. Complete Screen Inventory (16 Key Screens & Flows)

| # | Screen / Route | Primary User Goal | Key Functional Elements |
|---|---|---|---|
| 1 | **First-Run Wizard** (`/setup`) | Guided local setup when started without CLI bootstrap (`REQ-082`) | Org name, timezone, initial Admin account, optional sample `DEMO` project toggle. Locked permanently (404) once initialized. |
| 2 | **Login & Session Recovery** (`/login`) | Fast secure LAN sign-in (`REQ-001`) | Email + password, caps-lock warning, clear lockout countdown on 429, zero brand-fluff hero panels. |
| 3 | **My Work Home** (`/my-work`) | Daily morning triage (`REQ-069`) | 3 scannable bands: `Blocked / Urgent` -> `Assigned Active (due soon first)` -> `Watching / Unread Mentions`; inline status/priority edits; quick-create `C`. |
| 4 | **Project Overview** (`/p/:key/overview`) | Project pulse at a glance (`REQ-025`) | Active sprint progress bar (or Kanban WIP summary), Blocked list with reasons, Overdue items, member roster with role badges, Slack channel health pill. |
| 5 | **Backlog & Filtered List** (`/p/:key/backlog`) | Grooming, bulk triage, saved views (`REQ-046`, `REQ-052`, `REQ-068`) | Dense tabular list, filter bar serialized to URL, Saved Views tabs, multi-select checkboxes + floating bulk-action bar, inline rank/priority/assignee edit. |
| 6 | **Sprint Planning** (`/p/:key/sprints`) | Plan, start, complete/rollover sprints (`REQ-047`–`REQ-049`) | Split pane (Backlog left, Planned Sprint right), live capacity vs. committed points meter, Start Sprint modal, Complete Sprint rollover wizard. |
| 7 | **Board** (`/p/:key/board`) | Daily standup & card flow (`REQ-051`, `REQ-053`) | Horizontal workflow columns with WIP limit warning headers, swimlane toggle (None/Assignee/Epic/Priority), `@dnd-kit` drag + keyboard move (`M`), live SSE pulse indicator. |
| 8 | **Ticket Detail** (`/p/:key/tickets/:ticketKey` & slide-over drawer `?ticket=`) | Deep work & collaboration (`REQ-031`–`REQ-043`) | Left pane: inline title, Markdown description (preview/edit), Subtasks checklist + progress bar, Typed Links, Attachments dropzone, Chronological Activity/Comments with `@mention`. Right sticky metadata rail: Status dropdown (respecting `_permissions.allowed_transitions`), Assignee, Priority, Sprint, Epic, Estimate, Due Date, Labels, Watchers, Cycle-time readout. |
| 9 | **Global Search** (`/search?q=...` + `Cmd/Ctrl+K`) | Instant retrieval across authorized projects (`REQ-066`) | Key jump (`CORE-142` jumps directly), highlighted FTS snippets, project/status/assignee/archived facets, zero leakage of non-member projects. |
| 10 | **Reports** (`/p/:key/reports`) | Data-driven retros & status updates (`REQ-070`–`REQ-075`) | Sprint Burndown (ideal vs. actual + scope-change markers), Velocity (last 6 sprints), Cycle Time & Aging table (tickets stuck >3d), Team Workload bar chart, CSV/JSON export. |
| 11 | **Notifications Inbox** (`/inbox`) | Catch up on mentions & assignments (`REQ-064`) | Unread/All filter, Mark All Read, keyboard `J`/`K` + `E` archive/read, split preview jumping straight to ticket. |
| 12 | **Project Settings — General** (`/p/:key/settings/general`) | Configure template toggles & labels (`REQ-026`) | Sprints toggle, QA gate toggle, label CRUD with approved palette swatches, Archive Project action with explicit confirmation modal. |
| 13 | **Project Settings — Members & Roles** (`/p/:key/settings/members`) | Manage project RBAC (`REQ-023`) | Member table, role selector, Add Member picker, inline guard preventing removing last `PROJECT_ADMIN`. |
| 14 | **Project Settings — Slack Integration** (`/p/:key/settings/slack`) | Isolated channel binding & rules (`REQ-057`–`REQ-062`) | Private channel binding (auto-create or bind existing ID), privacy/membership verification badge, event rule toggles (with quiet-hours & digest time), **Send Test Alert** button, scoped Delivery Log + Replay button. |
| 15 | **Admin Console & Diagnostics** (`/admin/*`) | Org governance & operational health (`REQ-078`, `REQ-079`) | User directory (create, deactivate + reassign-work wizard, generate reset link, revoke sessions), Project registry, Global Slack Socket Mode status, Diagnostics (DB/worker/outbox/DLQ/disk/last backup/recent errors). |
| 16 | **Audit Log** (`/admin/audit`) | Security & compliance trail (`REQ-016`, `REQ-017`) | Filterable immutable table (actor, project, action, resource, override badge, timestamp), expandable JSON before/after diff drawer, CSV/JSON export. |

---

## 4. Daily-Driver Interaction Principles

### 4.1 Keyboard-First Shortcuts (Active when focus is not in text input)
| Shortcut | Action |
|---|---|
| `Cmd/Ctrl + K` | Open Command Palette (jump to ticket/project, create ticket, toggle dark mode/density) |
| `C` | Open Quick Create Ticket modal (pre-filled with current project; `Cmd/Ctrl+Enter` submits) |
| `/` | Focus Search / Filter input |
| `J` / `K` | Move highlight down / up in lists, backlog, inbox, or board column |
| `Enter` | Open highlighted ticket detail drawer |
| `S` | Open inline Status transition menu for highlighted/open ticket |
| `A` | Open inline Assignee picker (`I` assigns to self) |
| `P` | Open inline Priority picker (`1` Urgent, `2` High, `3` Medium, `4` Low) |
| `M` | Keyboard Move Card between board columns / Alt+Up/Down reorder rank (`NFR-011`) |
| `G` then `M` / `B` / `L` / `R` | Go to My Work / Board / Backlog / Reports |
| `?` | Open Keyboard Shortcuts reference dialog |

### 4.2 Density Modes & Perceived Speed (`REQ-006`, `NFR-003`)
* **Comfortable (default):** 44px list row height, 14px body text, generous click targets (`>= 32px`).
* **Compact:** 34px list row height, 13px body text, tight board cards showing 35% more tickets per viewport for triage/standup screens.
* **Skeleton-Only Loading:** Fixed-dimension skeletons matching exact list/card heights prevent Cumulative Layout Shift (`CLS < 0.05`). Zero full-screen blocking spinners after initial boot.

---

## 5. Coded Design System Tokens (`apps/web/src/styles/tokens.css`)

```css
/* Design System: Industrial Slate & Precision Amber — Source of Truth */
:root {
  /* Surfaces (Light Mode) */
  --surface-canvas: #F8F9FB;
  --surface-1: #FFFFFF;
  --surface-2: #F1F4F8;
  --surface-3: #E6EBF2;
  --surface-inverse: #11161F;

  /* Ink / Typography (WCAG AA >= 4.5:1 verified on surface-1 & canvas) */
  --ink-primary: #111827;      /* 16.5:1 on white */
  --ink-secondary: #475467;    /* 7.4:1 on white */
  --ink-muted: #667085;        /* 4.9:1 on white */
  --ink-inverse: #F9FAFB;

  /* Borders */
  --border-hairline: #E2E8F0;
  --border-strong: #CBD5E1;
  --border-focus: #1D5FD6;

  /* Brand & Semantic Accents */
  --accent-primary: #1D5FD6;       /* Cobalt Steel — 5.6:1 with white text */
  --accent-primary-hover: #174DB0;
  --accent-primary-soft: #EBF2FE;

  --signal-blocked: #B45309;       /* Precision Amber — 5.0:1 with white */
  --signal-blocked-bg: #FEF3C7;
  --signal-danger: #B91C1C;        /* 6.5:1 with white */
  --signal-danger-bg: #FEE2E2;
  --signal-success: #15803D;       /* 5.1:1 with white */
  --signal-success-bg: #DCFCE7;
  --signal-review: #0369A1;        /* 5.9:1 with white */
  --signal-review-bg: #E0F2FE;

  /* Typography */
  --font-sans: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
  --font-mono: 'JetBrains Mono', ui-monospace, SFMono-Regular, Menlo, monospace;

  --text-xs: 0.75rem;     /* 12px / 16px */
  --text-sm: 0.8125rem;   /* 13px / 18px */
  --text-base: 0.875rem;  /* 14px / 20px — high-density app baseline */
  --text-lg: 1.0rem;      /* 16px / 24px */
  --text-xl: 1.25rem;     /* 20px / 28px */

  /* Radii & Elevation */
  --radius-sm: 4px;
  --radius-md: 6px;
  --radius-lg: 8px;
  --shadow-popover: 0 4px 16px -2px rgba(15, 23, 42, 0.10), 0 0 0 1px var(--border-hairline);
  --shadow-modal: 0 16px 40px -8px rgba(15, 23, 42, 0.22), 0 0 0 1px var(--border-strong);

  /* Motion (disabled automatically under prefers-reduced-motion) */
  --ease-snappy: cubic-bezier(0.2, 0, 0, 1);
  --dur-fast: 100ms;
  --dur-base: 160ms;
}

[data-theme="dark"] {
  --surface-canvas: #0E1116;
  --surface-1: #151A22;
  --surface-2: #1C232E;
  --surface-3: #252E3D;
  --surface-inverse: #F8FAFC;

  --ink-primary: #F1F5F9;      /* 15.2:1 on #151A22 */
  --ink-secondary: #94A3B8;    /* 6.4:1 on #151A22 */
  --ink-muted: #7C8CA3;        /* 4.8:1 on #151A22 */
  --ink-inverse: #0F172A;

  --border-hairline: #263041;
  --border-strong: #37455C;
  --border-focus: #5B9BFF;

  --accent-primary: #3B82F6;
  --accent-primary-hover: #60A5FA;
  --accent-primary-soft: #172540;

  --signal-blocked: #F59E0B;
  --signal-blocked-bg: #2E210A;
  --signal-danger: #F87171;
  --signal-danger-bg: #311518;
  --signal-success: #4ADE80;
  --signal-success-bg: #12291C;
  --signal-review: #38BDF8;
  --signal-review-bg: #102636;
}
```

---

## 6. Component Inventory & Mandatory 8-State Matrix

Every reusable UI primitive in `apps/web/src/components/ui/` MUST handle and have Playwright visual tests for all 8 states:

| State | Standard Rendering Rule Across Data Components (Board, Backlog, Ticket Detail, Reports, Inbox, Settings) |
|---|---|
| **1. Empty** | Specific title + reason + single role-aware primary CTA (e.g., `"No tickets in Sprint 15"` / `"Drag items from Backlog or press C to create one"`). Never blank white space. |
| **2. Loading** | Geometry-matched skeleton pulse (`aria-busy="true"`). Immediate render; zero layout shift. |
| **3. Partial** | Loaded sections render immediately while secondary panels (e.g., activity feed or burndown chart) load independently; partial bulk-action responses display exact succeeded vs. failed ticket breakdown. |
| **4. Error** | Inline non-destructive Problem Details alert displaying server `title` + `detail` + `request_id` copy button + **Retry** button. Never raw stack traces or "Something went wrong." |
| **5. Permission-Denied** | For forbidden actions on an accessible resource: control disabled with tooltip explaining required role (`"Requires QA Reviewer or Project Lead"`). For unauthorized direct URL: clean `404 Not Found` view indistinguishable from nonexistent project (`REQ-012`). |
| **6. Offline / Disconnected** | Top slim amber banner when SSE disconnects or `navigator.onLine === false`: `"Connection lost — viewing cached data. Changes will retry when reconnected."` Disables destructive submits cleanly. |
| **7. Conflict (`409`)** | Non-destructive inline Conflict Banner preserving user's draft text with side-by-side latest server fields + two actions (`Reload Latest & Copy Draft` vs. `Force Save`). |
| **8. Success** | Immediate UI state transition + concise bottom-right toast (`role="status"`, auto-dismiss 4s, Undo link for reversible moves like archive/soft-delete). |

---

## 7. Microcopy, Accessibility & Responsive Rules

* **Microcopy Rules:** Action-first button verbs (`Start Sprint`, `Bind Channel`, `Deactivate & Reassign`, never vague `OK`/`Submit`); concise sentence-case headers; explicit timestamps (`Today 14:22` with full ISO UTC tooltip on hover); zero exclamation-mark cheerleading (`"Awesome! You crushed it!"` is banned).
* **WCAG 2.2 AA (`NFR-011`):** Visible 2px focus ring (`--border-focus` with 2px offset) on all interactive controls; color is NEVER the sole state indicator (status pills and priority badges pair distinct Lucide icon + text label + semantic color); `aria-live="polite"` announcements on board card keyboard moves and filter updates; `prefers-reduced-motion: reduce` collapses all transitions to `0ms`.
* **Responsive Breakpoints:** Desktop primary (`>= 1280px`: expanded sidebar + full board/split planning); Tablet (`768px–1279px`: auto-collapsed icon rail + horizontal scroll board); Mobile (`< 768px`: focused triage mode — My Work, Inbox, Ticket Detail, List view with single-column stacked board).

---

## 8. Agent-Driven UX Verification & Gate `HG-004` Pack

Because autonomous agents build the UI and the human only approves (`HG-004`), UX quality is enforced mechanically before requesting human review:

1. **Automated Screenshot Matrix (`tests/e2e/visual_capture.spec.ts`):** Captures deterministic PNGs at `1440x900` (desktop light + dark) and `1024x768` across all 16 screens plus key states (empty, conflict banner, permission-disabled, blocked ticket, Slack binding degraded) using seeded `CORE`/`DES`/`OPS` data.
2. **Design-System & Anti-Slop Lint (`scripts/check_design_system.py`):** Verifies zero prohibited hex codes, zero emoji icons, zero lorem strings, zero banned gradients, and valid token coverage.
3. **Automated Accessibility Audit (`@axe-core/playwright`):** Runs WCAG 2.2 AA ruleset on every captured screen; fails CI on any `critical` or `serious` violation.
4. **UX Reviewer Agent Pass (`12-agentic-harness.md`):** Before surfacing `HG-004`, the independent UX Reviewer agent inspects the captured screenshot pack, contrast report, keyboard-navigation test trace, and bundle budget against the 10-point heuristic checklist below and logs findings in `docs/reviews/ux-review-m<N>.md`.
5. **Human Gate `HG-004` Presentation Pack:** The orchestrator presents one clean folder (`artifacts/ux-gate/`) containing the side-by-side light/dark PNG gallery, interactive walkthrough notes, axe report (0 violations), bundle size readout, and a direct link to the local running UAT server.

### 8.1 UX Review Heuristics Checklist (Agent & Human)
- [ ] Can a developer create a ticket and move it to `In Progress` in < 10 seconds using keyboard only?
- [ ] Does a non-dev project (`DES`, `OPS`) contain zero Sprint / Story Point / Velocity UI clutter?
- [ ] Are `Blocked` tickets visually unmistakable on both Light and Dark boards without relying on color alone?
- [ ] Does copying a filtered URL into a new tab reproduce the exact view?
- [ ] Do all 8 component states render cleanly without layout shift or cryptic error text?
- [ ] Is typography crisp (`tabular-nums` on aligned point/date columns, `JetBrains Mono` on keys)?
- [ ] Zero emoji icons, zero generic gradients, zero nested card-in-card clutter?

### 8.2 Real-Employee Usability Test Plan (Agent-Prepared, Human-Facilitated at `HG-006`)
The Setup/QA agent generates `docs/uat/usability-script.md` and provisions an isolated `uat` Compose environment with seeded `CORE` and `DES` projects. Five real office employees (1 Dev, 1 QA, 1 Designer, 1 PM, 1 Ops/Non-Dev) run 20-minute observed sessions completing 5 unassisted timed tasks (first ticket creation `<= 90s`, standup board filter + share URL, block & unblock ticket with Slack check, sprint rollover, non-dev approval move). Agent provides structured Markdown feedback capture templates for immediate ingestion into v1 tickets.
