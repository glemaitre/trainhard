#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"

COMPOSE=(docker compose -f docker/docker-compose.yml -f docker/docker-compose.keycloak.yml)
export COMPOSE_PROJECT_NAME="${COMPOSE_PROJECT_NAME:-trainhard-dev}"

# 300 s covers the Keycloak JVM start and realm import (~50 s to healthy).
"${COMPOSE[@]}" up -d --wait --wait-timeout 300 --remove-orphans db mail keycloak-db keycloak
echo "Dev stack is up. Postgres: localhost:${TH_DB_PORT:-5435}  Keycloak: http://localhost:${TH_KEYCLOAK_PORT:-9090}  Mailpit: :${TH_MAIL_UI_PORT:-8025}"
echo "Log in as dev@trainhard.local / dev-password (realm trainhard)."
echo "Start the app on the host with: pixi run api    and    pixi run ui"
