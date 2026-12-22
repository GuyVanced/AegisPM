"""Verify Vite production initial JS bundle stays under the 250 KB gzipped budget (NFR-002)."""

from __future__ import annotations

import gzip
import pathlib
import sys

MAX_GZIP_BYTES = 250 * 1024


def main() -> int:
    dist_assets = pathlib.Path(__file__).resolve().parents[1] / "apps" / "web" / "dist" / "assets"
    if not dist_assets.is_dir():
        print(f"BUNDLE_BUDGET_FAIL: missing build dir {dist_assets} (run pnpm --dir apps/web build)")
        return 1

    js_files = sorted(dist_assets.glob("*.js"))
    if not js_files:
        print("BUNDLE_BUDGET_FAIL: no JS bundles found")
        return 1

    total_gzip = 0
    for f in js_files:
        gz = len(gzip.compress(f.read_bytes(), compresslevel=9))
        total_gzip += gz
        print(f"  {f.name}: raw={f.stat().st_size / 1024:.1f}KB gzip={gz / 1024:.1f}KB")

    kb = total_gzip / 1024.0
    if total_gzip > MAX_GZIP_BYTES:
        print(f"BUNDLE_BUDGET_FAIL: {kb:.1f}KB gzipped exceeds 250.0KB budget")
        return 1

    print(f"BUNDLE_BUDGET_OK total_js_gzip_kb={kb:.2f} budget_kb=250.0")
    return 0


if __name__ == "__main__":
    sys.exit(main())
