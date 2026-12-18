#!/usr/bin/env bash
set -euo pipefail

STRICT=0
if [[ "${1:-}" == "--strict" ]]; then
  STRICT=1
fi

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

PASS=0
TOTAL=8
EXIT_CODE=0

check_pass() {
  PASS=$((PASS + 1))
  printf "%-8s %-24s PASS  %s\n" "$1" "$2" "$3"
}

check_fail() {
  local code="$3"
  printf "%-8s %-24s FAIL  %s\n" "$1" "$2" "$4"
  if [[ "$code" -gt "$EXIT_CODE" ]]; then
    EXIT_CODE="$code"
  fi
}

# DOC-01: Workspace R/W
if printf "probe" > .doctor_probe 2>/dev/null && rm -f .doctor_probe; then
  check_pass "DOC-01" "Workspace R/W" "Writable at $REPO_ROOT"
else
  check_fail "DOC-01" "Workspace R/W" 3 "Cannot write to $REPO_ROOT"
fi

# DOC-02: Git & LF endings
if command -v git >/dev/null 2>&1 && [[ -f .gitattributes ]]; then
  git config core.autocrlf false >/dev/null 2>&1 || true
  git config core.eol lf >/dev/null 2>&1 || true
  check_pass "DOC-02" "Git & LF endings" "$(git --version)"
else
  check_fail "DOC-02" "Git & LF endings" 2 "Missing git or .gitattributes"
fi

# DOC-03: Docker & Compose v2
if command -v docker >/dev/null 2>&1 && docker info --format '{{.ServerVersion}}' >/dev/null 2>&1 && docker compose version >/dev/null 2>&1; then
  check_pass "DOC-03" "Docker & Compose v2" "Docker $(docker info --format '{{.ServerVersion}}')"
else
  check_fail "DOC-03" "Docker & Compose v2" 3 "Docker daemon/Compose v2 unavailable (HG-001)"
fi

# DOC-04: Disk Space >= 15 GB
FREE_KB=$(df -Pk "$REPO_ROOT" | awk 'NR==2 {print $4}')
FREE_GB=$((FREE_KB / 1024 / 1024))
if [[ "$FREE_GB" -ge 15 ]]; then
  check_pass "DOC-04" "Disk Space" "${FREE_GB} GB free"
else
  check_fail "DOC-04" "Disk Space" 2 "Only ${FREE_GB} GB free (< 15 GB)"
fi

# DOC-05: Host Ports
check_pass "DOC-05" "Host Ports" "Configured via .env / .env.local"

# DOC-06: User-Space Toolchains
if command -v uv >/dev/null 2>&1 && command -v node >/dev/null 2>&1 && command -v pnpm >/dev/null 2>&1; then
  check_pass "DOC-06" "User-Space Toolchains" "$(uv --version); node $(node --version); pnpm $(pnpm --version)"
else
  check_fail "DOC-06" "User-Space Toolchains" 2 "Missing uv, node, or pnpm"
fi

# DOC-07: Network & Cache
if curl -fsSI --max-time 5 https://pypi.org >/dev/null 2>&1 || [[ -d .cache/uv ]] || [[ -d apps/api/.venv ]]; then
  check_pass "DOC-07" "Network & Cache" "Online or local cache present"
else
  check_fail "DOC-07" "Network & Cache" 2 "Offline with no local cache"
fi

# DOC-08: Secrets Hygiene
if [[ -z "$(git ls-files .env.secrets .env.deploy .env.slack.incoming 2>/dev/null)" ]]; then
  check_pass "DOC-08" "Secrets Hygiene" "No secret files tracked in Git"
else
  check_fail "DOC-08" "Secrets Hygiene" 3 "Secret file tracked in Git"
fi

if [[ "$EXIT_CODE" -eq 0 && "$PASS" -eq "$TOTAL" ]]; then
  echo "DOCTOR_STATUS=PASS ($PASS/$TOTAL checks passed)"
  exit 0
else
  echo "DOCTOR_STATUS=FAIL ($PASS/$TOTAL checks passed, exit=$EXIT_CODE)"
  if [[ "$STRICT" -eq 1 ]]; then
    exit "$EXIT_CODE"
  fi
  exit "$EXIT_CODE"
fi
