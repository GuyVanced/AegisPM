#!/usr/bin/env python3
"""Verify TRACEABILITY.csv completeness against REQ-001..REQ-085 and NFR-001..NFR-020."""

from __future__ import annotations

import argparse
import csv
import pathlib
import sys

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
TRACE_PATH = REPO_ROOT / "docs/state/TRACEABILITY.csv"


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate AegisPM requirement traceability")
    parser.add_argument("--init", action="store_true", help="Verify all 105 REQ/NFR IDs are registered")
    parser.add_argument("--milestone", help="Enforce DONE + task/test links for a completed milestone (e.g. M1)")
    args = parser.parse_args()

    if not TRACE_PATH.is_file():
        print(f"TRACEABILITY_ERROR missing {TRACE_PATH}", file=sys.stderr)
        return 1

    with TRACE_PATH.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        rows = list(reader)

    ids = {r["req_id"] for r in rows}
    expected_reqs = {f"REQ-{i:03d}" for i in range(1, 86)}
    expected_nfrs = {f"NFR-{i:03d}" for i in range(1, 21)}
    missing = sorted((expected_reqs | expected_nfrs) - ids)
    if missing:
        print(f"TRACEABILITY_ERROR missing IDs: {missing[:10]} (total {len(missing)})", file=sys.stderr)
        return 1

    if args.milestone:
        failures: list[str] = []
        for r in rows:
            if r["milestone"] == args.milestone and r["priority"] == "MVP":
                if r["status"] != "DONE" or not r["task_id"] or not r["test_ids"]:
                    failures.append(f"{r['req_id']} (status={r['status']}, task={r['task_id']}, tests={r['test_ids']})")
        if failures:
            print(f"TRACEABILITY_ERROR incomplete for {args.milestone}: {failures}", file=sys.stderr)
            return 1

    print(f"TRACEABILITY_OK rows={len(rows)} reqs=85 nfrs=20")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
