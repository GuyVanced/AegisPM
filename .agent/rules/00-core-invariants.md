# Rule 00 — Core Invariants

1. **Source-of-Truth Hierarchy:** Resolve conflicts strictly in order:
   `docs/approvals/APPROVALS.md` > `docs/blueprint/02-requirements.md` > `docs/blueprint/04..11` > `docs/blueprint/07-architecture-and-adrs.md` > `tasks/` > `apps/` code.
2. **Decisions Already Made:** Honor all logged defaults (`ASM-001`–`ASM-025`) and ADRs (`ADR-001`–`ADR-014`). Never pause to ask already-decided questions.
3. **Human Only Approves (`HG-001`–`HG-006`):** Agents own 100% of environment setup, coding, local Docker Compose, migrations, seeds, fake-slack verification, and packaging. While waiting on any gate, pivot immediately to unblocked tasks.
4. **Blocker Protocol:** After 3 distinct diagnostic hypotheses on a genuine blocker, write `BLK-xxx` to `docs/state/BLOCKERS.md` (symptom, exact stderr, 2–3 options + recommendation) and switch to the next unblocked task.
5. **LF Line Endings:** All source, script, config, and blueprint files MUST use UTF-8 (no BOM) and LF (`\n`), enforced by `.gitattributes` and `.githooks/pre-commit`.
6. **Dogfooding:** From Milestone 3 exit onward, track M4/M5 tasks and UAT defects inside the local `AegisPM` `AEGIS` project synced with `tasks/`.
