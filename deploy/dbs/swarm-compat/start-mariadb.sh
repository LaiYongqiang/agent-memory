#!/usr/bin/env bash
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
# Keep the original HTTP command unless the deployment explicitly requests EE issuance.
set -euo pipefail

case "${JIUWEN_MEMORY_ISSUE_TENANT_KEYS:-false}" in
    false)
        exec /usr/local/bin/python3 -m jiuwen_memory_entry.http_server \
            --auth-mode required --host 0.0.0.0 --port 8137 /config/agent-memory.yaml
        ;;
    true)
        # Never silently replace the mounted service configuration with a demo profile.
        if [[ ! -s /tmp/agent-memory-config.yml || ! -r /tmp/agent-memory-config.yml ]]; then
            echo "Tenant issuance requires a readable /tmp/agent-memory-config.yml" >&2
            exit 1
        fi
        if [[ ! -d /run/memory-keys || ! -w /run/memory-keys ]]; then
            echo "Tenant issuance requires a writable /run/memory-keys volume" >&2
            exit 1
        fi
        cd /app/agent-memory
        exec /bin/bash docker/jiuwenswarm-ee/start-ee.sh
        ;;
    *)
        echo "JIUWEN_MEMORY_ISSUE_TENANT_KEYS must be true or false" >&2
        exit 2
        ;;
esac
