# AegisPM — Timed Usability Test Script (`NFR-019`)

Facilitator runs 20-minute observed sessions with 5 employees (1 Dev, 1 QA, 1 Designer, 1 PM, 1 Ops). Do **not** give manual hints unless the participant is stuck for > 2 minutes (mark as "Assisted").

| Task # | Prompt Given to Participant | Target Time | Observed (s) | Assisted? (Y/N) | Notes |
|---|---|---|---|---|---|
| 1 | Sign in and create a new ticket titled "Test onboarding flow" in your project. | `<= 90s` | | | |
| 2 | Filter your project backlog to High-priority items, copy the URL, and open it in a new tab. | `<= 45s` | | | |
| 3 | Move your ticket to `Blocked` with a blocker reason, then unblock it back to `In Progress`. | `<= 45s` | | | |
| 4 | Open the Board and move one card to the next column using keyboard (`M`) or drag-and-drop. | `<= 30s` | | | |
| 5 | *(PM/Dev)* Inspect Reports Burndown/Velocity OR *(Non-Dev)* verify zero Sprint clutter on Reports. | `<= 60s` | | | |

**Pass Rule:** Median Task 1 time `<= 90s`; `>= 90%` unassisted completion across all 25 task runs.
