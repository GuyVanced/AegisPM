# Known Pitfalls & Regression Memory

> **L0 Boot Rule:** Read ONLY the Index table below during session boot. Read full `PITFALL-xxx` entries only when touching the affected subsystem. Every bug fix MUST add a failing-first regression test and append a structured entry here.

## Index
| ID | Date | Subsystem | Summary | Regression Test |
|---|---|---|---|---|
| `PITFALL-001` | 2026-12-21 | Async SQLAlchemy / Optimistic Concurrency | `session.rollback()` expires ORM attributes even with `expire_on_commit=False`, causing `MissingGreenlet` if ORM fields are read afterward. | `tests/test_tickets_crud.py::test_optimistic_concurrency_conflict_preserves_server_state` |

---

## PITFALL-001: Accessing ORM Attributes After `await session.rollback()` Raises `MissingGreenlet`
- **Subsystem:** `apps/api/src/aegispm/tickets/service.py` (general AsyncSession pattern)
- **Root Cause:** `async_sessionmaker(expire_on_commit=False)` only disables expiration on `commit()`, NOT on `rollback()`. Calling `await session.rollback()` unconditionally expires all attributes on loaded ORM instances (`ticket.id`, `project.key`, etc.). Accessing any expired attribute afterwards triggers a synchronous lazy refresh inside `AsyncSession`, crashing with `sqlalchemy.exc.MissingGreenlet`.
- **Prevention Rule:** Before calling `await session.rollback()`, copy every scalar identifier/field needed post-rollback (e.g., `ticket_id = ticket.id`, `project_key = project.key`) into plain Python local variables.
- **Regression Test:** `apps/api/tests/test_tickets_crud.py::test_optimistic_concurrency_conflict_preserves_server_state` (stale `If-Match` `DELETE` conflict fallback).
