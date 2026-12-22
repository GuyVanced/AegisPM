# AegisPM — Employee Quickstart (5-Minute Daily Guide)

## 1. Morning Triage (`My Work`)
Open `/my-work` after signing in. Your work is grouped into three scannable bands:
1. **Blocked / Urgent** — resolve or escalate these first.
2. **Assigned Active** — ordered by due date and priority.
3. **Watching & Unread Mentions** — jump directly to `/inbox` (`J`/`K` to step through notifications).

## 2. Create & Update Tickets Fast (Keyboard-First)
| Shortcut | Action |
|---|---|
| `C` | Open **Quick Create** modal from anywhere |
| `Ctrl+K` / `Cmd+K` | Open **Command Palette** (jump to `CORE-12`, switch projects, toggle theme) |
| `/` | Open **Global Full-Text Search** |
| `[` | Collapse / expand left navigation sidebar |
| `M` | Move focused Board card to another status column without a mouse |
| `Alt+Up` / `Alt+Down` | Reorder focused Backlog row (when sorted by Rank) |
| `?` | Open Keyboard Shortcuts & Quick Help modal |

## 3. Blocking, Unblocking & QA Gate
- Moving a ticket to **Blocked** requires a brief blocker reason so teammates immediately know what is needed.
- On QA-gated projects, contributors move finished work to **In Review**; a `QA_REVIEWER`, `PROJECT_LEAD`, or `PROJECT_ADMIN` approves to **Done** or returns to **In Progress** with feedback.
- If someone edits the same ticket while you are typing, AegisPM displays a non-destructive **Conflict Banner** (`409`) so no work is silently overwritten.

## 4. Slack Notification Control
- Only high-signal events (Blocked, Assigned, `@mention`, Review/Done transitions, Sprint start/complete) post to your project's private Slack channel.
- Manage your personal theme, timezone, and Slack mention mute preferences under **Profile Settings** (`/settings/profile`).
