#!/usr/bin/env python3
"""Verify or copy self-hosted Inter & JetBrains Mono WOFF2 fonts with SHA256SUMS."""

from __future__ import annotations

import argparse
import hashlib
import pathlib
import shutil
import sys

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
FONTS_DIR = REPO_ROOT / "apps/web/public/fonts"
SHA_FILE = FONTS_DIR / "SHA256SUMS"

FONT_SPECS = [
    ("inter-400.woff2", str(REPO_ROOT / "apps/web/node_modules/@fontsource/inter/files/inter-latin-400-normal.woff2")),
    ("inter-500.woff2", str(REPO_ROOT / "apps/web/node_modules/@fontsource/inter/files/inter-latin-500-normal.woff2")),
    ("inter-600.woff2", str(REPO_ROOT / "apps/web/node_modules/@fontsource/inter/files/inter-latin-600-normal.woff2")),
    ("inter-700.woff2", str(REPO_ROOT / "apps/web/node_modules/@fontsource/inter/files/inter-latin-700-normal.woff2")),
    ("jetbrains-mono-400.woff2", str(REPO_ROOT / "apps/web/node_modules/@fontsource/jetbrains-mono/files/jetbrains-mono-latin-400-normal.woff2")),
    ("jetbrains-mono-500.woff2", str(REPO_ROOT / "apps/web/node_modules/@fontsource/jetbrains-mono/files/jetbrains-mono-latin-500-normal.woff2")),
]


def sha256_file(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify self-hosted WOFF2 fonts")
    parser.add_argument("--fetch-if-missing", action="store_true")
    args = parser.parse_args()

    FONTS_DIR.mkdir(parents=True, exist_ok=True)

    if args.fetch_if_missing:
        for target_name, src_rel in FONT_SPECS:
            target = FONTS_DIR / target_name
            if not target.is_file() or target.stat().st_size == 0:
                src = pathlib.Path(src_rel)
                if not src.is_file():
                    print(f"FONTS_ERROR missing source {src}. Run pnpm --dir apps/web install first.", file=sys.stderr)
                    return 1
                shutil.copyfile(src, target)

        sums = [f"{sha256_file(FONTS_DIR / name)}  {name}" for name, _ in FONT_SPECS]
        SHA_FILE.write_bytes(("\n".join(sums) + "\n").encode("utf-8"))

    if not SHA_FILE.is_file():
        print(f"FONTS_ERROR missing {SHA_FILE}", file=sys.stderr)
        return 1

    expected: dict[str, str] = {}
    for line in SHA_FILE.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        digest, fname = line.split(None, 1)
        expected[fname.strip()] = digest.strip()

    if len(expected) != len(FONT_SPECS):
        print(f"FONTS_ERROR expected {len(FONT_SPECS)} entries in SHA256SUMS, got {len(expected)}", file=sys.stderr)
        return 1

    for name, _ in FONT_SPECS:
        fpath = FONTS_DIR / name
        if not fpath.is_file():
            print(f"FONTS_ERROR missing {fpath}", file=sys.stderr)
            return 1
        actual = sha256_file(fpath)
        if expected.get(name) != actual:
            print(f"FONTS_ERROR checksum mismatch for {name}", file=sys.stderr)
            return 1

    print(f"FONTS_VERIFIED count={len(FONT_SPECS)} offline_ready=true")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
