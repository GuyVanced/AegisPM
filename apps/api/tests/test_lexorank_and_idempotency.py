"""Tests for LexoRank fractional indexing and Idempotency-Key helpers (TASK-017)."""

from __future__ import annotations

import asyncio
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import psycopg
import pytest
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from aegispm.shared.errors import AegisError
from aegispm.shared.idempotency import (
    DEFAULT_TTL,
    compute_request_hash,
    execute_idempotent,
    format_weak_etag,
    lookup_idempotency,
    normalize_idempotency_key,
    parse_if_match_version,
    purge_expired_idempotency_keys,
    resolve_expected_version,
    store_idempotency,
)
from aegispm.shared.lexorank import (
    INITIAL_RANK,
    MAX_RANK,
    MIN_RANK,
    REBALANCE_THRESHOLD,
    is_valid_rank,
    mid,
    needs_rebalance,
    next_bucket,
    parse_rank,
    rank_after,
    rank_before,
    rank_between,
    rank_initial,
    rebalance_ranks,
)
from tests.conftest import run_async


class _SamplePayload(BaseModel):
    title: str
    priority: str
    tags: list[str]
    due_at: datetime | None = None


def _sync_dsn(test_database_url: str) -> str:
    return test_database_url.replace("postgresql+psycopg://", "postgresql://")


# ---------------------------------------------------------------------------
# LexoRank unit tests (REQ-046)
# ---------------------------------------------------------------------------


def test_lexorank_initial_append_and_prepend() -> None:
    first = rank_between(None, None)
    assert first.rank == INITIAL_RANK == rank_initial()
    assert not first.needs_rebalance
    assert is_valid_rank(first.rank)

    after1 = rank_after(first.rank)
    after2 = rank_after(after1.rank)
    before1 = rank_before(first.rank)
    before2 = rank_before(before1.rank)

    ordered = [before2.rank, before1.rank, first.rank, after1.rank, after2.rank]
    assert ordered == sorted(ordered)
    assert len(set(ordered)) == len(ordered)
    assert all(is_valid_rank(r) for r in ordered)


def test_lexorank_repeated_seam_bisection_and_rebalance_flag() -> None:
    low = "0|hzzzzz:"
    high = "0|i00000:"
    assert low < high

    first_mid = rank_between(low, high)
    assert first_mid.rank == "0|hzzzzz:i"
    assert low < first_mid.rank < high
    assert not first_mid.needs_rebalance

    # Repeatedly bisect at the exact same seam until len(rank) > 48
    upper = high
    saw_rebalance = False
    generated: list[str] = []
    for _ in range(260):
        calc = rank_between(low, upper)
        assert is_valid_rank(calc.rank)
        assert low < calc.rank < upper
        assert calc.needs_rebalance == (len(calc.rank) > REBALANCE_THRESHOLD)
        assert needs_rebalance(calc.rank) == calc.needs_rebalance
        generated.append(calc.rank)
        upper = calc.rank
        if calc.needs_rebalance:
            saw_rebalance = True
            break

    assert saw_rebalance, "Expected rebalance flag once len(rank) exceeds 48"
    assert len(generated[-1]) > REBALANCE_THRESHOLD
    # Every newly inserted rank was strictly smaller than the previous one
    assert list(reversed(generated)) == sorted(generated)

    # Upper-seam repeated bisection (moving lower up toward high) also stays strictly ordered
    lower = low
    for _ in range(80):
        calc = rank_between(lower, high)
        assert is_valid_rank(calc.rank)
        assert lower < calc.rank < high
        lower = calc.rank


def test_lexorank_alternating_insertions_preserve_strict_order() -> None:
    ranks = [INITIAL_RANK, rank_after(INITIAL_RANK).rank]
    # Insert 100 items at alternating interior positions
    for idx in range(100):
        insert_pos = (idx * 7) % (len(ranks) - 1) + 1
        left = ranks[insert_pos - 1]
        right = ranks[insert_pos]
        calc = rank_between(left, right)
        assert left < calc.rank < right
        assert is_valid_rank(calc.rank)
        ranks.insert(insert_pos, calc.rank)

    assert ranks == sorted(ranks)
    assert len(set(ranks)) == len(ranks)


def test_lexorank_boundary_extremes_and_trailing_zero_normalization() -> None:
    # Trailing zero normalization: midpoint between 0z (35) and 11 (37) is 10 -> stripped to "1"
    normalized = mid("0|000000:0z", "0|000000:11")
    assert normalized == "0|000000:1"
    assert "0|000000:0z" < normalized < "0|000000:11"

    # Asymmetric fractional lengths & carry across integer boundary
    asym = mid("0|000000:1", "0|000000:101")
    assert "0|000000:1" < asym < "0|000000:101" and is_valid_rank(asym)
    carry = mid("0|000000:z", "0|000001:")
    assert "0|000000:z" < carry < "0|000001:" and is_valid_rank(carry)

    # Near-MAX_RANK append clamps to MAX_RANK before extending fractionally
    near_max = rank_after("0|zzzzzy:")
    assert near_max.rank == MAX_RANK
    assert near_max.rank > "0|zzzzzy:"

    # Appending past MAX_RANK extends fractional digits cleanly
    cur = MAX_RANK
    for _ in range(45):
        nxt = rank_after(cur)
        assert cur < nxt.rank
        assert is_valid_rank(nxt.rank)
        cur = nxt.rank
    assert needs_rebalance(cur)

    # Prepending from exact DEFAULT_STEP ("0|000100:") must bisect smoothly, never landing on MIN_RANK
    cur = "0|000100:"
    for _ in range(30):
        prev = rank_before(cur)
        assert MIN_RANK < prev.rank < cur
        assert is_valid_rank(prev.rank)
        cur = prev.rank

    # Non-default buckets ("1", "2") work identically for between/after/before
    for bkt in ("1", "2"):
        b_init = rank_initial(bkt)
        b_next = rank_after(b_init)
        b_prev = rank_before(b_init)
        b_mid = rank_between(b_prev.rank, b_next.rank)
        assert b_prev.rank < b_mid.rank < b_next.rank
        assert all(r.startswith(f"{bkt}|") for r in (b_prev.rank, b_mid.rank, b_next.rank))

    with pytest.raises(ValueError, match="minimum rank"):
        rank_before(MIN_RANK)


def test_lexorank_validation_and_rebalance_helpers() -> None:
    invalid_samples = [
        "",
        "0|abc:",
        "3|hzzzzz:",
        "0/hzzzzz:",
        "0|hzzzzz;",
        "0|HZZZZZ:",
        "0|hzzzzz:0",
        "0|hzzzzz:1a0",
        "0|hzzzzz:!",
    ]
    for bad in invalid_samples:
        assert not is_valid_rank(bad)
        with pytest.raises(ValueError):
            parse_rank(bad)

    with pytest.raises(ValueError, match="strictly less"):
        rank_between("0|i00000:", "0|hzzzzz:")
    with pytest.raises(ValueError, match="strictly less"):
        rank_between("0|hzzzzz:", "0|hzzzzz:")
    with pytest.raises(ValueError, match="different LexoRank buckets"):
        rank_between("0|hzzzzz:", "1|i00000:")

    assert next_bucket("0") == "1"
    assert next_bucket("1") == "2"
    assert next_bucket("2") == "0"
    with pytest.raises(ValueError):
        next_bucket("9")

    assert rebalance_ranks(0) == []
    assert rebalance_ranks(1, bucket="1") == ["1|hzzzzz:"]
    rebalanced = rebalance_ranks(25, bucket="2")
    assert len(rebalanced) == 25
    assert rebalanced == sorted(rebalanced)
    assert all(is_valid_rank(r) and r.startswith("2|") and not needs_rebalance(r) for r in rebalanced)


def test_lexorank_postgres_collate_c_parity(test_database_url: str) -> None:
    # Build a tricky mixed list spanning integer & fractional ranks
    ranks = [
        "0|000000:",
        "0|000000:00i",
        "0|000000:01",
        "0|000000:0z",
        "0|000000:1",
        "0|000000:11",
        "0|hzzzzz:",
        "0|hzzzzz:i",
        "0|i00000:",
        "0|zzzzzz:",
        "0|zzzzzz:i",
    ]
    assert ranks == sorted(ranks)

    with psycopg.connect(_sync_dsn(test_database_url)) as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT r
            FROM unnest(%s::text[]) AS t(r)
            ORDER BY r COLLATE "C" ASC
            """,
            (list(reversed(ranks)),),
        )
        db_sorted = [row[0] for row in cur.fetchall()]
    assert db_sorted == ranks


# ---------------------------------------------------------------------------
# Idempotency & ETag tests (REQ-039)
# ---------------------------------------------------------------------------


def test_compute_request_hash_and_key_normalization() -> None:
    h1 = compute_request_hash({"b": 2, "a": 1, "nested": {"y": True, "x": None}})
    h2 = compute_request_hash({"nested": {"x": None, "y": True}, "a": 1, "b": 2})
    h3 = compute_request_hash({"a": 1, "b": 3})
    assert len(h1) == 64
    assert h1 == h2
    assert h1 != h3

    ts = datetime(2026, 12, 21, 10, 0, tzinfo=UTC)
    model_hash = compute_request_hash(_SamplePayload(title="Fix", priority="HIGH", tags=["auth"], due_at=ts))
    dict_hash = compute_request_hash({"priority": "HIGH", "tags": ["auth"], "title": "Fix", "due_at": ts})
    assert model_hash == dict_hash

    uid = uuid.uuid4()
    assert compute_request_hash({"id": uid, "ts": ts, "bin": b"abc"}) == compute_request_hash(
        {"bin": b"abc", "ts": ts, "id": uid}
    )
    assert len(compute_request_hash(b"raw-attachment-bytes")) == 64

    assert normalize_idempotency_key(None) is None
    assert normalize_idempotency_key("  req-123  ") == "req-123"

    for bad_key in ("", "   ", "x" * 129, "bad\nkey", "key\r\n", "\tkey"):
        with pytest.raises(AegisError) as exc_info:
            normalize_idempotency_key(bad_key)
        assert exc_info.value.status == 400
        assert exc_info.value.error_code == "INVALID_IDEMPOTENCY_KEY"


def test_etag_and_if_match_helpers() -> None:
    assert format_weak_etag(1) == 'W/"1"'
    assert format_weak_etag(42) == 'W/"42"'
    with pytest.raises(ValueError):
        format_weak_etag(0)
    with pytest.raises(ValueError):
        format_weak_etag(2_147_483_648)

    assert parse_if_match_version(None) is None
    assert parse_if_match_version('W/"7"') == 7
    assert parse_if_match_version('"7"') == 7
    assert parse_if_match_version("7") == 7

    for bad in (
        "",
        'W/"0"',
        'W/"2147483648"',
        'W/"99999999999999999999"',
        "W/7",
        '"7',
        '7"',
        'W/"7',
        'W/7"',
        'W/"\u0661"',
        "invalid",
        "*",
    ):
        with pytest.raises(AegisError) as exc_info:
            parse_if_match_version(bad)
        assert exc_info.value.status == 400

    assert resolve_expected_version('W/"5"', None) == 5
    assert resolve_expected_version(None, 5) == 5
    assert resolve_expected_version('W/"5"', 5) == 5

    with pytest.raises(AegisError) as missing_exc:
        resolve_expected_version(None, None)
    assert missing_exc.value.status == 400
    assert missing_exc.value.error_code == "VERSION_REQUIRED"

    for bad_body_version in (0, -1, 2_147_483_648):
        with pytest.raises(AegisError) as invalid_body_exc:
            resolve_expected_version(None, bad_body_version)
        assert invalid_body_exc.value.status == 400
        assert invalid_body_exc.value.error_code == "INVALID_VERSION"

    with pytest.raises(AegisError) as mismatch_exc:
        resolve_expected_version('W/"5"', 6)
    assert mismatch_exc.value.status == 400
    assert mismatch_exc.value.error_code == "VERSION_MISMATCH"


def test_idempotency_replay_conflict_scoping_and_ttl_expiry(test_database_url: str) -> None:
    suffix = uuid.uuid4().hex[:8]
    org_id = uuid.uuid4()
    actor1_id = uuid.uuid4()
    actor2_id = uuid.uuid4()

    dsn = _sync_dsn(test_database_url)
    with psycopg.connect(dsn) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO organizations (id, name, slug, default_timezone)
                VALUES (%s, %s, %s, 'UTC')
                """,
                (org_id, f"Idem Org {suffix}", f"idem-org-{suffix}"),
            )
            for idx, uid in enumerate((actor1_id, actor2_id), start=1):
                cur.execute(
                    """
                    INSERT INTO users (
                        id, org_id, email, password_hash, display_name,
                        global_role, status, timezone, failed_login_count
                    )
                    VALUES (%s, %s, %s, 'hash', %s, 'ORG_MEMBER', 'ACTIVE', 'UTC', 0)
                    """,
                    (uid, org_id, f"idem-{idx}-{suffix}@office.local", f"Idem User {idx}"),
                )
        conn.commit()

    async def _run_scenario() -> None:
        engine = create_async_engine(test_database_url, poolclass=NullPool)
        session_factory = async_sessionmaker(engine, expire_on_commit=False)
        base_time = datetime(2026, 12, 21, 10, 0, tzinfo=UTC)
        endpoint = "/api/v1/projects/CORE/tickets"
        idem_key = f"idem-{suffix}"
        payload_a: dict[str, Any] = {"title": "Implement LexoRank", "priority": "HIGH"}
        payload_b: dict[str, Any] = {"title": "Different payload", "priority": "LOW"}

        try:
            # 1. First execution runs action and persists response
            calls = 0

            async def create_ticket() -> tuple[int, dict[str, Any]]:
                nonlocal calls
                calls += 1
                return 201, {"key": "CORE-101", "version": 1, "call": calls}

            async with session_factory() as session:
                first = await execute_idempotent(
                    session,
                    key=idem_key,
                    actor_id=actor1_id,
                    endpoint=endpoint,
                    payload=payload_a,
                    action=create_ticket,
                    now=base_time,
                )
                await session.commit()

            assert calls == 1
            assert not first.replayed
            assert first.status_code == 201
            assert first.body == {"key": "CORE-101", "version": 1, "call": 1}

            # 2. Replay with identical payload (different key order) within 24h returns cached response
            async with session_factory() as session:
                replay = await execute_idempotent(
                    session,
                    key=idem_key,
                    actor_id=actor1_id,
                    endpoint=endpoint,
                    payload={"priority": "HIGH", "title": "Implement LexoRank"},
                    action=create_ticket,
                    now=base_time + timedelta(hours=23, minutes=59),
                )
                await session.commit()

            assert calls == 1, "Action must not re-execute on idempotent replay"
            assert replay.replayed
            assert replay.status_code == 201
            assert replay.body == {"key": "CORE-101", "version": 1, "call": 1}

            # 3. Replay with different payload hash within 24h raises 409 Conflict
            async with session_factory() as session:
                with pytest.raises(AegisError) as conflict_exc:
                    await execute_idempotent(
                        session,
                        key=idem_key,
                        actor_id=actor1_id,
                        endpoint=endpoint,
                        payload=payload_b,
                        action=create_ticket,
                        now=base_time + timedelta(hours=1),
                    )
                await session.rollback()

            assert conflict_exc.value.status == 409
            assert conflict_exc.value.error_code == "IDEMPOTENCY_KEY_CONFLICT"
            assert calls == 1

            # 4. Same key for a different actor or different endpoint is isolated
            async with session_factory() as session:
                other_actor = await execute_idempotent(
                    session,
                    key=idem_key,
                    actor_id=actor2_id,
                    endpoint=endpoint,
                    payload=payload_b,
                    action=create_ticket,
                    now=base_time + timedelta(minutes=5),
                )
                other_endpoint = await execute_idempotent(
                    session,
                    key=idem_key,
                    actor_id=actor1_id,
                    endpoint="/api/v1/projects/OPS/tickets",
                    payload=payload_b,
                    action=create_ticket,
                    now=base_time + timedelta(minutes=5),
                )
                await session.commit()

            assert not other_actor.replayed and other_actor.body == {
                "key": "CORE-101",
                "version": 1,
                "call": 2,
            }
            assert not other_endpoint.replayed and other_endpoint.body == {
                "key": "CORE-101",
                "version": 1,
                "call": 3,
            }

            # 5. Failed action does not cache key; retry succeeds
            fail_key = f"fail-{suffix}"

            async def failing_action() -> tuple[int, dict[str, Any]]:
                raise RuntimeError("transient error")

            async with session_factory() as session:
                with pytest.raises(RuntimeError, match="transient error"):
                    await execute_idempotent(
                        session,
                        key=fail_key,
                        actor_id=actor1_id,
                        endpoint=endpoint,
                        payload=payload_a,
                        action=failing_action,
                        now=base_time,
                    )
                await session.rollback()

            async with session_factory() as session:
                recovered = await execute_idempotent(
                    session,
                    key=fail_key,
                    actor_id=actor1_id,
                    endpoint=endpoint,
                    payload=payload_a,
                    action=create_ticket,
                    now=base_time,
                )
                await session.commit()
            assert not recovered.replayed
            assert calls == 4

            # 6. Missing Idempotency-Key executes action directly without caching
            async with session_factory() as session:
                no_key = await execute_idempotent(
                    session,
                    key=None,
                    actor_id=actor1_id,
                    endpoint=endpoint,
                    payload=payload_a,
                    action=create_ticket,
                    now=base_time,
                )
                await session.commit()
            assert not no_key.replayed
            assert calls == 5

            # 7. Exact 24h boundary expires the record; same key can be reused with a different payload
            exact_ttl = base_time + DEFAULT_TTL
            async with session_factory() as session:
                reused = await execute_idempotent(
                    session,
                    key=idem_key,
                    actor_id=actor1_id,
                    endpoint=endpoint,
                    payload=payload_b,
                    action=create_ticket,
                    now=exact_ttl,
                )
                await session.commit()

            assert not reused.replayed
            assert calls == 6
            assert reused.body == {"key": "CORE-101", "version": 1, "call": 6}

            # 7b. 204 No Content (response_body=None) caches and replays cleanly
            no_body_key = f"nobody-{suffix}"

            async def empty_action() -> tuple[int, dict[str, Any] | None]:
                return 204, None

            async with session_factory() as session:
                res_204 = await execute_idempotent(
                    session,
                    key=no_body_key,
                    actor_id=actor1_id,
                    endpoint=endpoint,
                    payload={"op": "delete"},
                    action=empty_action,
                    now=base_time,
                )
                await session.commit()
            assert not res_204.replayed and res_204.status_code == 204 and res_204.body is None

            async with session_factory() as session:
                res_204_replay = await execute_idempotent(
                    session,
                    key=no_body_key,
                    actor_id=actor1_id,
                    endpoint=endpoint,
                    payload={"op": "delete"},
                    action=empty_action,
                    now=base_time + timedelta(minutes=1),
                )
                await session.commit()
            assert (
                res_204_replay.replayed and res_204_replay.status_code == 204 and res_204_replay.body is None
            )

            # 8. Direct store_idempotency IntegrityError path: 409 on active mismatch, replaces expired row
            race_key = f"race-{suffix}"
            h_a = compute_request_hash(payload_a)
            h_b = compute_request_hash(payload_b)
            async with session_factory() as session:
                await store_idempotency(
                    session,
                    key=race_key,
                    actor_id=actor1_id,
                    endpoint=endpoint,
                    request_hash=h_a,
                    response_status=201,
                    response_body={"ok": True},
                    now=base_time,
                )
                await session.commit()

            async with session_factory() as session:
                with pytest.raises(AegisError) as race_exc:
                    await store_idempotency(
                        session,
                        key=race_key,
                        actor_id=actor1_id,
                        endpoint=endpoint,
                        request_hash=h_b,
                        response_status=201,
                        response_body={"ok": False},
                        now=base_time,
                    )
                assert race_exc.value.status == 409
                # Same hash returns winning row
                same = await store_idempotency(
                    session,
                    key=race_key,
                    actor_id=actor1_id,
                    endpoint=endpoint,
                    request_hash=h_a,
                    response_status=201,
                    response_body={"ok": True},
                    now=base_time,
                )
                assert same.response_status == 201
                looked_up = await lookup_idempotency(
                    session,
                    key=race_key,
                    actor_id=actor1_id,
                    endpoint=endpoint,
                    request_hash=h_a,
                    now=base_time,
                )
                assert looked_up is not None and looked_up.replayed
                await session.commit()

            # Direct store_idempotency after TTL replaces the expired row instead of raising 409
            async with session_factory() as session:
                replaced = await store_idempotency(
                    session,
                    key=race_key,
                    actor_id=actor1_id,
                    endpoint=endpoint,
                    request_hash=h_b,
                    response_status=200,
                    response_body={"replaced": True},
                    now=exact_ttl + timedelta(seconds=1),
                )
                await session.commit()
            assert replaced.response_status == 200
            assert replaced.response_body_json == {"replaced": True}

            # 9. Concurrent duplicate requests serialize under pg_advisory_xact_lock (action runs once)
            concurrent_key = f"conc-{suffix}"
            concurrent_calls = 0

            async def _run_concurrent_worker(payload: dict[str, Any]) -> tuple[bool, int]:
                nonlocal concurrent_calls
                async with session_factory() as session:

                    async def _slow_action() -> tuple[int, dict[str, Any]]:
                        nonlocal concurrent_calls
                        concurrent_calls += 1
                        await asyncio.sleep(0.05)
                        return 201, {"created": concurrent_calls}

                    res = await execute_idempotent(
                        session,
                        key=concurrent_key,
                        actor_id=actor1_id,
                        endpoint=endpoint,
                        payload=payload,
                        action=_slow_action,
                        now=exact_ttl + timedelta(seconds=2),
                    )
                    await session.commit()
                    return res.replayed, res.status_code

            r1, r2 = await asyncio.gather(
                _run_concurrent_worker(payload_a),
                _run_concurrent_worker(payload_a),
            )
            assert concurrent_calls == 1
            assert sorted([r1[0], r2[0]]) == [False, True]
            assert r1[1] == 201 and r2[1] == 201

            # 10. purge_expired_idempotency_keys deletes expired rows and preserves fresh ones
            async with session_factory() as session:
                deleted = await purge_expired_idempotency_keys(session, now=exact_ttl + timedelta(minutes=10))
                await session.commit()
                # actor2/other_endpoint/fail_key/no_body_key created at base_time (+5m) expired,
                # while reused, replaced race_key, and concurrent_key (created at exact_ttl+) are fresh!
                assert deleted >= 4
                remaining: int = int(
                    (
                        await session.execute(
                            text("SELECT COUNT(*) FROM idempotency_keys WHERE actor_id IN (:a1, :a2)"),
                            {"a1": actor1_id, "a2": actor2_id},
                        )
                    ).scalar_one()
                )
                assert remaining == 3
        finally:
            await engine.dispose()

    try:
        run_async(_run_scenario())
    finally:
        with psycopg.connect(dsn) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "DELETE FROM idempotency_keys WHERE actor_id IN (%s, %s)",
                    (actor1_id, actor2_id),
                )
                cur.execute("DELETE FROM users WHERE id IN (%s, %s)", (actor1_id, actor2_id))
                cur.execute("DELETE FROM organizations WHERE id = %s", (org_id,))
            conn.commit()
