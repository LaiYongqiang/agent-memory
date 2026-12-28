# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
FROM python:3.11-slim@sha256:7032841967d07aa3353905945dc186901c89b6b319c61425f4439f677a4a8a34

ENV PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app:/app/jiuwen_memory_entry/core
WORKDIR /app

# Keep the previous Swarm command path for deployments that override CMD.
# Data and key directories must come from the deployment, never from the image.
RUN pip install --no-cache-dir watchdog==7.1.1 sqlite-vec==0.1.9 \
    && install -d -m 0770 -o 1000 -g 0 /app/agent-memory/config
COPY deploy/dbs/swarm-compat/serve.py deploy/dbs/swarm-compat/update_conf.py \
     /app/agent-memory/docker/jiuwenswarm-ee/
COPY deploy/dbs/swarm-compat/start.sh /app/agent-memory/docker/jiuwenswarm-ee/start-ee.sh
COPY deploy/dbs/swarm-compat/start-mariadb.sh /app/agent-memory/docker/jiuwenswarm-ee/start.sh
COPY docker/jiuwenswarm-ee/start.sh docker/jiuwenswarm-ee/update_conf.py \
     docker/jiuwenswarm-ee/config.example.yml /app/agent-memory/docker/jiuwenswarm-ee/trusted/
COPY docker/jiuwenswarm-ee/serve.py /app/agent-memory/docker/jiuwenswarm-ee/trusted/upstream_serve.py
COPY deploy/dbs/swarm-internal/serve.py /app/agent-memory/docker/jiuwenswarm-ee/trusted/serve.py

COPY pyproject.toml ./
COPY jiuwen_memory ./jiuwen_memory
COPY jiuwen_memory_entry ./jiuwen_memory_entry
COPY jiuwen_memory_adapter ./jiuwen_memory_adapter
COPY scripts ./scripts
COPY deploy/dbs/image/constraints.txt /tmp/dbs-constraints.txt
RUN pip install --no-cache-dir -c /tmp/dbs-constraints.txt \
    ".[agent]" anthropic "PyMySQL[rsa]" argon2-cffi
RUN python -m pip check \
    && python -B -c "from jiuwen_memory.common.llm.llm_impl._anthropic_messages import Messages"

EXPOSE 8137
ENTRYPOINT ["sh", "-c", "if [ -n \"$DBS_EMBEDDING_BASE_URL\" ]; then export DBS_EMBEDDER_TARGET=openai; fi; exec \"$@\"", "--"]
CMD ["/bin/bash", "/app/agent-memory/docker/jiuwenswarm-ee/start.sh"]
