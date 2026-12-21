"""Deterministic base-36 LexoRank fractional indexing (REQ-046, ADR-012).

Ranks use canonical ASCII (`COLLATE "C"`) format:
    ``<bucket>|<6-char base-36 integer>:<optional base-36 fraction without trailing '0'>``

Example: ``"0|hzzzzz:"``.

Because the integer portion has fixed width 6 and trailing zeros are stripped
from the fractional portion, ASCII lexicographical order (PostgreSQL ``COLLATE "C"``)
is strictly equivalent to numerical order within a bucket.
"""

from __future__ import annotations

from dataclasses import dataclass

BASE: int = 36
ALPHABET: str = "0123456789abcdefghijklmnopqrstuvwxyz"
_ALPHABET_SET: frozenset[str] = frozenset(ALPHABET)
INT_WIDTH: int = 6
MAX_INT: int = BASE**INT_WIDTH - 1  # 2_176_782_335 ("zzzzzz")
DEFAULT_BUCKET: str = "0"
VALID_BUCKETS: frozenset[str] = frozenset({"0", "1", "2"})
DEFAULT_STEP: int = BASE**2  # 1_296 ("000100")
REBALANCE_THRESHOLD: int = 48

INITIAL_RANK: str = f"{DEFAULT_BUCKET}|hzzzzz:"
MIN_RANK: str = f"{DEFAULT_BUCKET}|{'0' * INT_WIDTH}:"
MAX_RANK: str = f"{DEFAULT_BUCKET}|{'z' * INT_WIDTH}:"


@dataclass(frozen=True, slots=True)
class ParsedRank:
    bucket: str
    int_part: str
    frac_part: str


@dataclass(frozen=True, slots=True)
class RankCalculation:
    rank: str
    needs_rebalance: bool


def _to_base36(value: int, width: int) -> str:
    if value < 0:
        raise ValueError("Base-36 value must be non-negative")
    digits: list[str] = []
    n = value
    while n > 0:
        n, rem = divmod(n, BASE)
        digits.append(ALPHABET[rem])
    encoded = "".join(reversed(digits)) if digits else "0"
    if len(encoded) > width:
        raise ValueError(f"Base-36 value {encoded!r} exceeds fixed width {width}")
    return encoded.rjust(width, "0")


def parse_rank(rank: str) -> ParsedRank:
    """Parse and validate a canonical base-36 LexoRank string."""
    if not isinstance(rank, str) or len(rank) < 9:
        raise ValueError(f"Invalid LexoRank format: {rank!r}")
    if rank[1] != "|" or rank[2 + INT_WIDTH] != ":":
        raise ValueError(f"Invalid LexoRank separators: {rank!r}")
    bucket = rank[0]
    if bucket not in VALID_BUCKETS:
        raise ValueError(f"Invalid LexoRank bucket: {bucket!r}")
    int_part = rank[2 : 2 + INT_WIDTH]
    frac_part = rank[3 + INT_WIDTH :]
    if any(ch not in _ALPHABET_SET for ch in int_part):
        raise ValueError(f"Invalid LexoRank integer digits: {int_part!r}")
    if any(ch not in _ALPHABET_SET for ch in frac_part):
        raise ValueError(f"Invalid LexoRank fractional digits: {frac_part!r}")
    if frac_part.endswith("0"):
        raise ValueError(f"LexoRank fractional part must not have trailing zero: {rank!r}")
    return ParsedRank(bucket=bucket, int_part=int_part, frac_part=frac_part)


def is_valid_rank(rank: str) -> bool:
    """Return True if ``rank`` is a valid canonical LexoRank string."""
    try:
        parse_rank(rank)
    except ValueError:
        return False
    return True


def needs_rebalance(rank: str) -> bool:
    """Return True when a rank exceeds the 48-char rebalance guard."""
    return len(rank) > REBALANCE_THRESHOLD


def next_bucket(bucket: str) -> str:
    """Return the next rotation bucket (0 -> 1 -> 2 -> 0) for background rebalancing."""
    if bucket not in VALID_BUCKETS:
        raise ValueError(f"Invalid LexoRank bucket: {bucket!r}")
    return str((int(bucket) + 1) % 3)


def rank_initial(bucket: str = DEFAULT_BUCKET) -> str:
    """Return the canonical midpoint initial rank for a bucket."""
    if bucket not in VALID_BUCKETS:
        raise ValueError(f"Invalid LexoRank bucket: {bucket!r}")
    return f"{bucket}|hzzzzz:"


def _midpoint_parsed(lower: ParsedRank, upper: ParsedRank) -> str:
    if lower.bucket != upper.bucket:
        raise ValueError("Cannot compute midpoint across different LexoRank buckets")
    lower_str = f"{lower.bucket}|{lower.int_part}:{lower.frac_part}"
    upper_str = f"{upper.bucket}|{upper.int_part}:{upper.frac_part}"
    if not (lower_str < upper_str):
        raise ValueError(f"Lower rank {lower_str!r} must be strictly less than upper rank {upper_str!r}")

    scale = max(len(lower.frac_part), len(upper.frac_part))
    a_val = int(lower.int_part + lower.frac_part.ljust(scale, "0"), BASE)
    b_val = int(upper.int_part + upper.frac_part.ljust(scale, "0"), BASE)

    if b_val - a_val == 1:
        scale += 1
        a_val *= BASE
        b_val *= BASE

    mid_val = (a_val + b_val) // 2
    mid_digits = _to_base36(mid_val, INT_WIDTH + scale)
    mid_int = mid_digits[:INT_WIDTH]
    mid_frac = mid_digits[INT_WIDTH:].rstrip("0")
    return f"{lower.bucket}|{mid_int}:{mid_frac}"


def mid(lower: str | None, upper: str | None) -> str:
    """Compute a canonical base-36 LexoRank strictly between ``lower`` and ``upper``.

    - ``mid(None, None)`` returns ``INITIAL_RANK``.
    - ``mid(lower, None)`` appends after ``lower``.
    - ``mid(None, upper)`` prepends before ``upper``.
    - ``mid(lower, upper)`` bisects strictly between ``lower`` and ``upper``.
    """
    if lower is None and upper is None:
        return INITIAL_RANK

    if lower is not None and upper is None:
        parsed_lower = parse_rank(lower)
        lower_int = int(parsed_lower.int_part, BASE)
        if lower_int + DEFAULT_STEP <= MAX_INT:
            return f"{parsed_lower.bucket}|{_to_base36(lower_int + DEFAULT_STEP, INT_WIDTH)}:"
        if lower_int < MAX_INT:
            return f"{parsed_lower.bucket}|{_to_base36(MAX_INT, INT_WIDTH)}:"
        # Already at zzzzzz; append midpoint fractional digit 'i' (18)
        return f"{parsed_lower.bucket}|{'z' * INT_WIDTH}:{parsed_lower.frac_part}i"

    if lower is None and upper is not None:
        parsed_upper = parse_rank(upper)
        upper_int = int(parsed_upper.int_part, BASE)
        if upper_int > DEFAULT_STEP:
            return f"{parsed_upper.bucket}|{_to_base36(upper_int - DEFAULT_STEP, INT_WIDTH)}:"
        min_bound = ParsedRank(bucket=parsed_upper.bucket, int_part="0" * INT_WIDTH, frac_part="")
        if upper_int == 0 and parsed_upper.frac_part == "":
            raise ValueError(f"Cannot compute rank before minimum rank {upper!r}")
        return _midpoint_parsed(min_bound, parsed_upper)

    assert lower is not None and upper is not None
    return _midpoint_parsed(parse_rank(lower), parse_rank(upper))


def rank_between(lower: str | None, upper: str | None) -> RankCalculation:
    """Compute a LexoRank between ``lower`` and ``upper`` and flag rebalance if len > 48."""
    rank = mid(lower, upper)
    return RankCalculation(rank=rank, needs_rebalance=needs_rebalance(rank))


def rank_after(lower: str) -> RankCalculation:
    """Compute a LexoRank strictly after ``lower``."""
    return rank_between(lower, None)


def rank_before(upper: str) -> RankCalculation:
    """Compute a LexoRank strictly before ``upper``."""
    return rank_between(None, upper)


def rebalance_ranks(count: int, bucket: str = DEFAULT_BUCKET) -> list[str]:
    """Generate ``count`` evenly spaced canonical LexoRanks in ``bucket``."""
    if bucket not in VALID_BUCKETS:
        raise ValueError(f"Invalid LexoRank bucket: {bucket!r}")
    if count < 0 or count > MAX_INT:
        raise ValueError(f"Invalid rebalance count: {count}")
    if count == 0:
        return []
    if count == 1:
        return [rank_initial(bucket)]
    step = MAX_INT // (count + 1)
    if step < 1:
        raise ValueError(f"Rebalance count {count} exceeds integer spacing capacity")
    return [f"{bucket}|{_to_base36(step * idx, INT_WIDTH)}:" for idx in range(1, count + 1)]
