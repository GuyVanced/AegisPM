# Workflow: /gate

1. Verify all milestone exit criteria and `./scripts/ci.sh` pass cleanly.
2. Create `artifacts/gates/HG-00X/` from `.agent/templates/GATE-pack-template.md` with proof logs, checklists, and minimal 1-reply human action.
3. Write `docs/state/handoffs/session-NN-<slug>.md` so next boot takes <2.5k tokens.
4. Present gate pack concisely to human and immediately continue any unblocked independent tasks (never stall).
5. Upon human reply, append signed record to `docs/approvals/APPROVALS.md` and run post-gate verification.
