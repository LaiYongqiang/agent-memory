#!/usr/bin/env bash
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
set -euo pipefail

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source_commit="${DBS_SOURCE_COMMIT:-$(git -C "$script_dir" rev-parse HEAD)}"

compose() {
  DBS_DEFAULT_AGENT_IMAGE="dbs-agent-memory:${source_commit:0:12}" \
    docker compose --env-file "${DBS_ENV_FILE:-$script_dir/.env}" \
    -f "$script_dir/compose.yaml" "$@"
}

agent_image() {
  local env_file="${DBS_ENV_FILE:-$script_dir/.env}"
  if [[ -z "${DBS_ENV_FILE:-}" && ! -f "$env_file" ]]; then
    env_file=/dev/null
  fi
  DBS_ENV_FILE="$env_file" compose config --format json agent-memory \
    | python3 -c 'import json, sys; print(json.load(sys.stdin)["services"]["agent-memory"]["image"])'
}

embedding_compose() {
  local env_file="${DBS_ENV_FILE:-$script_dir/.env}"
  local default_image=""
  [[ -f "$env_file" ]] || env_file=/dev/null
  if [[ -z "${DBS_TEI_IMAGE:-}" ]]; then
    local tei=ghcr.io/huggingface/text-embeddings-inference
    case "$(uname -m)" in
      arm64|aarch64)
        default_image="$tei:cpu-arm64-1.10@sha256:1ca2c15cc7134cc0d57c99605b3956a32f406fda8b33ecdc8306980476d26548"
        ;;
      x86_64)
        default_image="$tei:cpu-1.10@sha256:dea45f2894045c6679a26d2327944311ca89bc06e6f4eecfd160937ce63e1896"
        ;;
      *) echo "Set DBS_TEI_IMAGE to a TEI image for this architecture" >&2; return 1 ;;
    esac
  fi
  DBS_DEFAULT_TEI_IMAGE="$default_image" DBS_ENV_FILE="$env_file" compose --profile embedding "$@"
}

prepare_embedding() {
  local model_dir
  model_dir="$(embedding_compose config --format json embedding | python3 -c '
import json, sys
from pathlib import Path

volumes = json.load(sys.stdin)["services"]["embedding"]["volumes"]
weight = next(volume["source"] for volume in volumes if volume["target"] == "/model/pytorch_model.bin")
print(Path(weight).parent)
')"
  python3 "$script_dir/prepare_model.py" "$model_dir"
}

check_image_revision() {
  local image="$1" revision
  revision="$(docker image inspect --format '{{index .Config.Labels "org.opencontainers.image.revision"}}' "$image")"
  if [[ "$revision" != "$source_commit" ]]; then
    echo "Expected source revision $source_commit for $image, found $revision" >&2
    return 1
  fi
}

init_schema() {
  local image schema
  image="$(agent_image)"
  check_image_revision "$image"
  schema="$(docker run --rm -i --network none --pull never --entrypoint sh "$image" -se <<'DDL'
cat /app/scripts/mariadb_kv_schema.sql /app/scripts/mariadb_fulltext_schema.sql
printf '%s\n' 'CREATE DATABASE IF NOT EXISTS agent_memory_vector;' 'USE agent_memory_vector;'
cat /app/scripts/mariadb_vector_schema.sql
printf '%s\n' "GRANT SELECT, INSERT, UPDATE, DELETE ON agent_memory_vector.agent_memory_vectors TO 'agent_memory'@'%';"
DDL
  )"
  compose up --no-recreate --detach --wait --wait-timeout 120 mariadb
  printf '%s\n' "$schema" | compose exec -T mariadb sh -c \
    'MYSQL_PWD="$MARIADB_ROOT_PASSWORD" exec mariadb -u root "$MARIADB_DATABASE"'
}

# Use only the candidate image and a disposable database on the same loopback device.
deployment_baselines() (
  local image="$1" mariadb_image db attempt
  mariadb_image="$(docker inspect --format '{{.Image}}' "$(compose ps --status running -q mariadb)")"
  export MARIADB_PASSWORD
  MARIADB_PASSWORD="$(openssl rand -hex 24)"
  db="$(docker run -d --rm --pull never --network none --tmpfs /var/lib/mysql \
    -e MARIADB_RANDOM_ROOT_PASSWORD=1 -e MARIADB_DATABASE=baseline \
    -e MARIADB_USER=probe -e MARIADB_PASSWORD "$mariadb_image")"
  trap 'docker rm -f "$db" >/dev/null' EXIT
  for attempt in {1..60}; do
    if docker exec "$db" sh -c \
      'MYSQL_PWD="$MARIADB_PASSWORD" exec mariadb -h 127.0.0.1 -u probe baseline -e "SELECT 1"' \
      >/dev/null 2>&1; then
      break
    fi
    if [[ "$attempt" == 60 ]]; then
      echo "Temporary MariaDB did not become ready" >&2
      exit 1
    fi
    sleep 2
  done
  docker run --rm --pull never --network none --entrypoint sh "$image" -ec '
    cat /app/scripts/mariadb_kv_schema.sql /app/scripts/mariadb_fulltext_schema.sql
    sed "s/VECTOR(1024)/VECTOR(768)/g" /app/scripts/mariadb_vector_schema.sql
  ' | docker exec -i "$db" sh -c \
    'MYSQL_PWD="$MARIADB_PASSWORD" exec mariadb -h 127.0.0.1 -u probe baseline'
  export AM_BASELINE_DB_PASSWORD="$MARIADB_PASSWORD"
  docker run --rm --pull never --network "container:$db" -e AM_BASELINE_DB_PASSWORD \
    -v "$script_dir/../../tests/integration/deploy:/baselines:ro" \
    --entrypoint python "$image" -B /baselines/release_baselines.py
)

live_baselines() {
  local root="$script_dir/../../tests/integration/deploy" check
  local -a runner=(compose exec -T
    -e "AM_SMOKE_CONFIG=${AM_SMOKE_CONFIG:?Set the in-container config path}"
    -e "AM_MARIADB_WRITE=${AM_MARIADB_WRITE:-0}" agent-memory python -B -)
  "${runner[@]}" read < "$root/mariadb_smoke/check_mariadb.py"
  if [[ "${AM_MARIADB_WRITE:-0}" == 1 ]]; then
    for check in kv fulltext vector; do
      "${runner[@]}" "$check" < "$root/mariadb_smoke/check_mariadb.py"
    done
  fi
  "${runner[@]}" < "$root/claude_gateway_smoke/check_claude.py"
  "${runner[@]}" < "$root/embedding_gateway_smoke/check_embedding.py"
}

smoke() (
  containers="$(compose ps --status running -q agent-memory)"
  if [[ -z "$containers" || "$containers" == *$'\n'* ]]; then
    echo "Smoke requires exactly one running Agent-Memory container" >&2
    exit 1
  fi
  revision="$(docker inspect --format '{{index .Config.Labels "org.opencontainers.image.revision"}}' "$containers")"
  if [[ "$revision" != "$source_commit" ]]; then
    echo "Expected running revision $source_commit, found $revision" >&2
    exit 1
  fi
  echo "PASS: one running Agent-Memory instance at $revision"
  if [[ "${1:-}" == --live ]]; then
    live_baselines
    exit 0
  fi
  deployment_baselines "$(docker inspect --format '{{.Image}}' "$containers")"
  run_id="$(compose exec -T agent-memory python -c 'from uuid import uuid4; print(uuid4().hex)' </dev/null)"
  trap 'compose exec -T agent-memory python /checks/smoke.py cleanup "$run_id" </dev/null >&2' EXIT
  record="$(compose exec -T agent-memory python /checks/smoke.py seed "$run_id" </dev/null)"
  compose restart agent-memory
  compose up --detach --no-deps --no-recreate --wait --wait-timeout 150 agent-memory
  compose exec -T agent-memory python /checks/smoke.py verify "$record" </dev/null
  compose exec -T agent-memory python /checks/smoke.py cleanup "$run_id" </dev/null
  trap - EXIT
)

case "${1:-}" in
  init-env)
    env_file="${DBS_ENV_FILE:-$script_dir/.env}"
    if [[ -f "$env_file" ]]; then
      printf 'Using existing credential file %s\n' "$env_file"
    else
      (
        umask 077
        set -C
        db_password="$(openssl rand -hex 24)"
        root_password="$(openssl rand -hex 24)"
        api_key="$(openssl rand -hex 32)"
        printf 'DBS_DB_PASSWORD=%s\nDBS_DB_ROOT_PASSWORD=%s\nAGENT_MEMORY_ROOT_API_KEY=%s\n' \
          "$db_password" "$root_password" "$api_key" > "$env_file"
      )
      printf 'Created credential file %s\n' "$env_file"
    fi
    ;;
  config) compose config --quiet ;;
  image-pull)
    published_image="${2:-docker.io/laiyongqiang/agent-memory-mariadb-all:$source_commit}"
    image="$(agent_image)"
    docker pull "$published_image"
    check_image_revision "$published_image"
    if [[ "$image" != "$published_image" ]]; then
      docker image tag "$published_image" "$image"
    fi
    ;;
  image-build)
    source_repo="${DBS_SOURCE_REPO:-https://github.com/LaiYongqiang/agent-memory.git}"
    source_ref="ref=$source_commit"
    if [[ -n "${DBS_SOURCE_BRANCH:-}" ]]; then
      source_ref="branch=$DBS_SOURCE_BRANCH"
    fi
    image="$(agent_image)"
    docker buildx build --load --file deploy/dbs/Dockerfile --tag "$image" \
      --label "org.opencontainers.image.source=$source_repo" \
      --label "org.opencontainers.image.revision=$source_commit" \
      "$source_repo?$source_ref&checksum=$source_commit"
    ;;
  up)
    init_schema
    compose up --no-build --no-deps --detach --wait --wait-timeout 150 agent-memory
    ;;
  schema-init|vector-init) init_schema ;;
  embedding-prepare) prepare_embedding ;;
  embedding-up)
    prepare_embedding
    embedding_compose up --detach --wait --wait-timeout 150 embedding
    ;;
  embedding-down) embedding_compose rm --stop --force embedding ;;
  embedding-status) embedding_compose ps embedding ;;
  status) compose --profile embedding ps ;;
  smoke)
    if [[ $# == 1 ]]; then smoke
    elif [[ $# == 2 && "$2" == --live ]]; then smoke --live
    else echo "Usage: bash $0 smoke [--live]" >&2; exit 2
    fi
    ;;
  down) compose rm --stop --force agent-memory mariadb ;;
  *)
    echo "Usage: bash $0 {init-env|config|image-build|up|status|smoke|down|schema-init}" >&2
    echo "       bash $0 smoke [--live]" >&2
    echo "       bash $0 image-pull [IMAGE_REF]" >&2
    echo "       bash $0 {embedding-prepare|embedding-up|embedding-status|embedding-down}" >&2
    exit 2
    ;;
esac
