#!/usr/bin/env python3
"""Anti-slop & Industrial Slate design system linter for apps/web/src/."""

from __future__ import annotations

import pathlib
import re
import sys

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "apps/web/src"
TOKENS_FILE = SRC_DIR / "styles" / "tokens.css"

REQUIRED_TOKENS = [
    "--surface-canvas",
    "--surface-1",
    "--ink-primary",
    "--border-hairline",
    "--accent-primary",
    "--signal-blocked",
    "--font-sans",
    "--font-mono",
]

BANNED_PURPLE_HEX = re.compile(r"#(?:7c3aed|8b5cf6|6366f1|a855f7|9333ea|4f46e5)\b", re.IGNORECASE)
BANNED_GRADIENT = re.compile(r"(?:linear-gradient\s*\(|radial-gradient\s*\(|bg-gradient-to-)", re.IGNORECASE)
BANNED_ARBITRARY_HEX = re.compile(r"(?:bg|text|border|ring|fill|stroke)-\[#[0-9a-fA-F]{3,8}\]")
BANNED_ARBITRARY_SPACE = re.compile(r"\b(?:p|px|py|pt|pb|pl|pr|m|mx|my|mt|mb|ml|mr|gap)-\[\d+px\]")
BANNED_LOREM = re.compile(r"\b(?:lorem|ipsum|TODO_COPY|John\s+Doe|Jane\s+Doe)\b", re.IGNORECASE)
# Broad Unicode pictographic emoji ranges
EMOJI_RE = re.compile(
    "["
    "\U0001F300-\U0001F9FF"
    "\U0001FA00-\U0001FAFF"
    "\u2600-\u26FF"
    "\u2700-\u27BF"
    "]"
)


def main() -> int:
    errors: list[str] = []

    if not TOKENS_FILE.is_file():
        errors.append(f"Missing required design tokens file: {TOKENS_FILE}")
    else:
        tokens_text = TOKENS_FILE.read_text(encoding="utf-8")
        for tok in REQUIRED_TOKENS:
            if tok not in tokens_text:
                errors.append(f"{TOKENS_FILE}: missing required semantic token {tok}")

    if not SRC_DIR.is_dir():
        errors.append(f"Missing source directory: {SRC_DIR}")
    else:
        for path in sorted(SRC_DIR.rglob("*")):
            if not path.is_file():
                continue
            if path.suffix not in {".ts", ".tsx", ".css"}:
                continue
            rel = path.as_posix()
            # Skip generated OpenAPI types
            if rel.endswith("src/api/generated.ts"):
                continue
            lines = path.read_text(encoding="utf-8").splitlines()
            is_tokens = path.resolve() == TOKENS_FILE.resolve()
            for idx, line in enumerate(lines, start=1):
                if BANNED_PURPLE_HEX.search(line):
                    errors.append(f"{rel}:{idx}: banned SaaS purple/indigo hex literal")
                if BANNED_GRADIENT.search(line):
                    errors.append(f"{rel}:{idx}: banned gradient usage")
                if BANNED_LOREM.search(line):
                    errors.append(f"{rel}:{idx}: banned placeholder/lorem text")
                if EMOJI_RE.search(line):
                    errors.append(f"{rel}:{idx}: banned Unicode emoji in UI source (use lucide-react)")
                if not is_tokens:
                    if BANNED_ARBITRARY_HEX.search(line):
                        errors.append(f"{rel}:{idx}: arbitrary hex Tailwind utility outside tokens.css")
                    if BANNED_ARBITRARY_SPACE.search(line):
                        errors.append(f"{rel}:{idx}: arbitrary px spacing outside 4px scale")
                    if "backdrop-filter" in line and "modal" not in line.lower():
                        errors.append(f"{rel}:{idx}: backdrop-filter blur banned outside modal backdrops")

    if errors:
        for err in errors:
            print(f"DESIGN_LINT_ERROR: {err}", file=sys.stderr)
        return 1

    print("DESIGN_SYSTEM_OK errors=0")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
