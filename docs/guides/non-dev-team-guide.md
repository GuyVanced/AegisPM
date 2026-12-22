# AegisPM — Non-Dev Team Guide (Design & Ops Kanban)

## 1. Zero Engineering Jargon
Projects created with the **Design Review** (`DES`) or **General Ops** (`OPS`) template run in continuous Kanban mode (`sprints_enabled = false`):
- **Sprint Planning**, **Story Points**, **Velocity**, and **Burndown** tabs are hidden automatically.
- Columns reflect your actual workflow (e.g., `Brief -> Designing -> Design Review -> Approved` or `Triage -> Working -> Blocked -> Done`).

## 2. Daily Workflow
1. Open `/p/<KEY>/board` to see all active requests and WIP limits.
2. Press `C` to log a new deliverable or ops request with a due date and reference links (Figma, Google Docs, runbooks) in the Markdown description.
3. Drag cards across columns—or focus a card and press `M` to move it via keyboard. Changes appear on teammates' open screens within 1 second via live SSE sync.
4. Drag-and-drop screenshots or PDFs directly into the ticket's **Attachments** panel (max 25 MB/file).
5. Use `@name` inside comments to notify specific project members (only members of your project appear in autocomplete).

## 3. Sharing Views & Checking Flow Health
- Filter the Backlog or Board and copy the URL to share an exact filtered view with stakeholders.
- Open `/p/<KEY>/reports` for **Cycle-Time & Status Aging** (tickets sitting `>= 3` days) and **Team Workload** balance without sprint clutter.
