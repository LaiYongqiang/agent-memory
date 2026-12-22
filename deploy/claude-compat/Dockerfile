# syntax=docker/dockerfile:1
# Keep the application, Core and entrypoint from the tested multi-architecture release.
FROM docker.io/laiyongqiang/agent-memory-mariadb-all@sha256:b1449c6804cebec00d6a39f5c8c4e08905e7d974ce743725097b12813bf89c18

RUN --mount=type=bind,source=requirements.txt,target=/tmp/compat.txt \
    python -m pip install --no-cache-dir --disable-pip-version-check --no-deps \
        --only-binary=:all: --require-hashes -r /tmp/compat.txt \
    && python -m pip check

RUN --network=none --mount=type=bind,source=check_messages.py,target=/tmp/check_messages.py \
    --mount=type=tmpfs,target=/tmp/work \
    cd /tmp/work && python -B /tmp/check_messages.py
