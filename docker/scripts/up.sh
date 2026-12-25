#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"

COMPOSE=(docker compose -f docker/docker-compose.yml -f docker/docker-compose.keycloak.yml)
export COMPOSE_PROJECT_NAME="${COMPOSE_PROJECT_NAME:-trainhard-dev}"

dump_container_diagnostics() {
  echo "--- docker compose ps (after failure) ---" >&2
  "${COMPOSE[@]}" ps -a >&2 || true
  echo "--- docker compose logs (last 50 lines) ---" >&2
  "${COMPOSE[@]}" logs --tail 50 >&2 2>/dev/null || true
}

# Run a one-shot service to completion, failing when it exits nonzero.
wait_for_container_success() {
  "${COMPOSE[@]}" run --rm "$1"
}

# 300 s covers the Keycloak JVM start and realm import (~50 s to healthy).
if ! "${COMPOSE[@]}" up -d --wait --wait-timeout 300 db mail keycloak-db keycloak storage; then
  dump_container_diagnostics
  exit 1
fi
if ! wait_for_container_success storage-setup; then
  dump_container_diagnostics
  exit 1
fi
DB_NAME="$(
python -c '
from trainhard_hub.common.config import Settings
from trainhard_hub.infrastructure.database.session import ensure_database
settings = Settings.load()
ensure_database(settings)
print(settings.db.name)
'
)"
echo "Dev stack is up. Postgres: localhost:${TH_DB_PORT:-5435}  Keycloak: http://localhost:${TH_KEYCLOAK_PORT:-9090}  Mailpit: :${TH_MAIL_UI_PORT:-8025}  S3: http://localhost:${TH_S3_PORT:-9000}  S3 console: http://localhost:${TH_S3_CONSOLE_PORT:-9001} (trainhard / trainhard-dev)"
echo "App database: $DB_NAME (created only when missing; existing data is preserved)."
echo "Log in as dev@trainhard.local / dev-password (realm trainhard)."
echo "Start the app with: pixi run dev   (or pixi run api and pixi run ui in separate terminals)"
