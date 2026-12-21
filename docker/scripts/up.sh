#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"

COMPOSE=(docker compose -f docker/docker-compose.yml -f docker/docker-compose.ory.yml)
export COMPOSE_PROJECT_NAME="${COMPOSE_PROJECT_NAME:-trainhard-dev}"

if [[ ! -f docker/ory/dev-user.json ]]; then
  cp docker/ory/dev-user.sample.json docker/ory/dev-user.json
fi

dump_container_diagnostics() {
  local service=$1
  echo "--- docker compose ps (after failure: ${service}) ---" >&2
  "${COMPOSE[@]}" ps -a >&2 || true
  echo "--- docker compose logs ${service} (last 50 lines) ---" >&2
  "${COMPOSE[@]}" logs --tail 50 "${service}" >&2 2>/dev/null || true
}

wait_for_container_success() {
  local service=$1
  local cid
  cid=$("${COMPOSE[@]}" ps -a -q "${service}")
  local timeout=$((SECONDS + 120))
  local status exit_code

  while true; do
    status=$(docker inspect -f '{{.State.Status}}' "${cid}" 2>/dev/null || echo "")
    if [[ "${status}" == "exited" ]]; then
      exit_code=$(docker inspect -f '{{.State.ExitCode}}' "${cid}")
      if [[ "${exit_code}" == "0" ]]; then
        return 0
      fi
      echo "Provisioning job '${service}' exited with code ${exit_code}" >&2
      dump_container_diagnostics "${service}"
      exit 1
    fi
    if (( SECONDS >= timeout )); then
      echo "Timed out waiting for '${service}' to complete" >&2
      dump_container_diagnostics "${service}"
      exit 1
    fi
    sleep 0.5
  done
}

"${COMPOSE[@]}" up -d --wait --wait-timeout 120 \
  db mail ory-db kratos-migrate hydra-migrate kratos hydra kratos-ui
"${COMPOSE[@]}" up -d hydra-setup kratos-setup
for svc in hydra-setup kratos-setup; do
  wait_for_container_success "$svc"
done
echo "Dev stack is up. Postgres: localhost:${TH_DB_PORT:-5435}  Hydra: :${TH_HYDRA_PUBLIC_PORT:-4444}  Kratos UI: :${TH_KRATOS_UI_PORT:-4455}  Mailpit: :${TH_MAIL_UI_PORT:-8025}"
echo "Start the app on the host with: pixi run api    and    pixi run ui"
