# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
FROM python:3.11-slim@sha256:7032841967d07aa3353905945dc186901c89b6b319c61425f4439f677a4a8a34

ENV PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app:/app/jiuwen_memory_entry/core
WORKDIR /app

COPY pyproject.toml ./
COPY jiuwen_memory ./jiuwen_memory
COPY jiuwen_memory_entry ./jiuwen_memory_entry
COPY scripts ./scripts
COPY deploy/dbs/image/constraints.txt /tmp/dbs-constraints.txt
RUN pip install --no-cache-dir -c /tmp/dbs-constraints.txt \
    ".[agent]" anthropic "PyMySQL[rsa]" argon2-cffi
RUN python -m pip check \
    && python -B -c "from jiuwen_memory.common.llm.llm_impl._core_messages import Messages"

EXPOSE 8137
ENTRYPOINT ["sh", "-c", "if [ -n \"$DBS_EMBEDDING_BASE_URL\" ]; then export DBS_EMBEDDER_TARGET=openai; fi; exec \"$@\"", "--"]
CMD ["python", "-m", "jiuwen_memory_entry.http_server", "--auth-mode", "required", \
     "--host", "0.0.0.0", "--port", "8137", "/config/agent-memory.yaml"]
