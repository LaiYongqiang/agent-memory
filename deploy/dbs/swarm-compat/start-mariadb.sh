#!/usr/bin/env bash
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
# Select one Swarm authentication mode or the standard DBS HTTP service.
set -euo pipefail

case "${JIUWEN_MEMORY_EE_INTERNAL:-false}:${JIUWEN_MEMORY_ISSUE_TENANT_KEYS:-false}" in
    false:false)
        exec /usr/local/bin/python3 -m jiuwen_memory_entry.http_server \
            --auth-mode required --host 0.0.0.0 --port 8137 /config/agent-memory.yaml
        ;;
    true:false)
        config_override=/tmp/agent-memory-config.yml
        if [[ ( -e "$config_override" || -L "$config_override" ) && ! -f "$config_override" ]]; then
            echo "Trusted Swarm config override must be a regular file" >&2
            exit 1
        fi
        cd /app/agent-memory
        exec /bin/bash docker/jiuwenswarm-ee/trusted/start.sh
        ;;
    false:true)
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
        echo "Use true or false for the Swarm mode flags and enable at most one" >&2
        exit 2
        ;;
esac
