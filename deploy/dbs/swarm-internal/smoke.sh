#!/usr/bin/env bash
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
set -euo pipefail
image=${1:?Usage: bash smoke.sh IMAGE}
cd "$(dirname "$0")"

cid=
data=$(docker volume create)
cleanup() {
    if [[ -n "$cid" ]]; then docker rm -f "$cid" >/dev/null; fi
    docker volume rm "$data" >/dev/null
}
trap cleanup EXIT

docker run --rm --network none -v "$data:/app/agent-memory/data" \
    --entrypoint chown "$image" 1000:1000 /app/agent-memory/data
options=(--network none --user 1000:1000
         -e HOME=/tmp -v "$data:/app/agent-memory/data" -e JIUWEN_MEMORY_EE_INTERNAL=true)

reject_startup() {
    local expected="$1" message="$2" status=0 output
    shift 2
    output=$(docker run --rm "${options[@]}" "$@" "$image" 2>&1) || status=$?
    if [[ "$status" != "$expected" || "$output" != *"$message"* ]]; then
        printf 'Expected exit %s and message %s, got exit %s\n%s\n' \
            "$expected" "$message" "$status" "$output" >&2
        return 1
    fi
}
reject_startup 1 'requires an AgentServer gateway key' -e JIUWEN_MEMORY_API_KEY=
reject_startup 2 'enable at most one' -e JIUWEN_MEMORY_ISSUE_TENANT_KEYS=true
JIUWEN_MEMORY_API_KEY=$(openssl rand -hex 32)
export JIUWEN_MEMORY_API_KEY
reject_startup 1 'config override must be a regular file' -e JIUWEN_MEMORY_API_KEY \
    -v "$data:/tmp/agent-memory-config.yml:ro"
echo 'PASS: missing key, conflicting modes and directory config mounts are rejected'

for phase in write reopen; do
    cid=$(docker run -d "${options[@]}" -e JIUWEN_MEMORY_API_KEY "$image")
    docker exec -i "$cid" python - "$phase" < check.py
    printf 'PASS: trusted Swarm %s, user registration, Bot and user isolation, cross-session recall\n' "$phase"
    docker stop "$cid" >/dev/null
    exit_code=$(docker inspect --format '{{.State.ExitCode}}' "$cid")
    if [[ "$exit_code" != 0 ]]; then
        printf 'Trusted Swarm did not exit cleanly after Docker stop (exit %s)\n' "$exit_code" >&2
        exit 1
    fi
    echo 'PASS: trusted Swarm exits cleanly on default Docker stop'
    docker rm "$cid" >/dev/null
    cid=
done
