#!/usr/bin/env bash
# Hosted Linux verification only. Dependency installation/audits run separately.
set -euo pipefail

: "${GITHUB_WORKSPACE:?Expected an ephemeral GitHub-hosted workspace}"
: "${ENGRAM_TEST_DATABASE_URL:?Expected the synthetic local PostgreSQL service}"
cd "$GITHUB_WORKSPACE"
check_user=engram-checks
chain=ENGRAM_CHECKS
original_owner=$(stat -c '%u:%g' "$GITHUB_WORKSPACE")

cleanup() {
  sudo iptables -D OUTPUT -m owner --uid-owner "$check_user" -j "$chain" 2>/dev/null || true
  sudo ip6tables -D OUTPUT -m owner --uid-owner "$check_user" -j "$chain" 2>/dev/null || true
  sudo iptables -F "$chain" 2>/dev/null || true
  sudo iptables -X "$chain" 2>/dev/null || true
  sudo ip6tables -F "$chain" 2>/dev/null || true
  sudo ip6tables -X "$chain" 2>/dev/null || true
  sudo chown -hR -P "$original_owner" "$GITHUB_WORKSPACE"
}

sudo useradd --create-home --shell /bin/bash "$check_user"
trap cleanup EXIT
sudo iptables -N "$chain"
sudo iptables -A "$chain" -p tcp -d 127.0.0.1 --dport 5432 -j ACCEPT
# Docker may DNAT the published localhost database before OUTPUT filtering.
sudo iptables -A "$chain" -p tcp -m conntrack --ctorigdst 127.0.0.1 --ctorigdstport 5432 -j ACCEPT
sudo iptables -A "$chain" -j REJECT
sudo iptables -I OUTPUT 1 -m owner --uid-owner "$check_user" -j "$chain"
sudo ip6tables -N "$chain"
sudo ip6tables -A "$chain" -j REJECT
sudo ip6tables -I OUTPUT 1 -m owner --uid-owner "$check_user" -j "$chain"
sudo chown -hR -P "$check_user:$check_user" "$GITHUB_WORKSPACE"

# A dedicated UID keeps runner control traffic unaffected. No provider, registry,
# DNS, proxy or telemetry connection is permitted from check processes. Only the
# synthetic PostgreSQL port is reachable. Do not pass repository/provider secrets.
sudo -u "$check_user" env -i \
  HOME="/home/$check_user" PATH="$PATH" \
  GITHUB_WORKSPACE="$GITHUB_WORKSPACE" \
  ENGRAM_TEST_DATABASE_URL="$ENGRAM_TEST_DATABASE_URL" \
  CI=true NEXT_TELEMETRY_DISABLED=1 OTEL_SDK_DISABLED=true \
  OTEL_TRACES_EXPORTER=none OTEL_METRICS_EXPORTER=none OTEL_LOGS_EXPORTER=none \
  LANGSMITH_TRACING=false LANGCHAIN_TRACING_V2=false \
  PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 \
  bash --noprofile --norc <<'CHECKS'
set -euo pipefail
cd "$GITHUB_WORKSPACE"
apps/backend/.venv/bin/python -I -S - <<'PY'
import socket
try:
    socket.create_connection(('192.0.2.1', 443), timeout=2)
except ConnectionRefusedError:
    print('PASS: external TCP denied by hosted check firewall')
else:
    raise SystemExit('External network denial was not verified')
PY
apps/backend/.venv/bin/ruff check apps/backend
apps/backend/.venv/bin/ruff format --check apps/backend
apps/backend/.venv/bin/mypy --config-file apps/backend/pyproject.toml apps/backend/src
apps/backend/.venv/bin/python -m pytest -c apps/backend/pyproject.toml apps/backend/tests
apps/backend/.venv/bin/engram-worker --check
cd apps/web
npm run lint
npm run typecheck
npm test
npm run build
CHECKS
