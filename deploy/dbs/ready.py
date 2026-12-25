# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Check the dependencies required by the selected DBS profile."""

import json
import os
import sys
from urllib.request import Request, urlopen

import pymysql

from jiuwen_memory.storage._mysql import parse_kv_dsn


def check_database(dsn_env, *statements):
    params = parse_kv_dsn(os.environ[dsn_env])
    params.update(connect_timeout=2, read_timeout=2, write_timeout=2)
    with pymysql.connect(**params) as conn, conn.cursor() as cursor:
        for statement in statements:
            cursor.execute(statement)


def check_embedding(base_url):
    token = os.environ["DBS_EMBEDDING_API_KEY"]
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    health_url = os.environ["DBS_EMBEDDING_HEALTH_URL"]
    if health_url:
        with urlopen(Request(health_url, headers=headers), timeout=3):
            pass
    data = json.dumps({"model": "BAAI/bge-m3", "input": "ready"}).encode()
    request = Request(f"{base_url.rstrip('/')}/embeddings", data=data, headers=headers)
    with urlopen(request, timeout=4) as response:
        (item,) = json.load(response)["data"]
    if len(item["embedding"]) != 1024:
        raise ValueError("unexpected embedding dimensions")


def main():
    if not os.environ.get("AGENT_MEMORY_ROOT_API_KEY"):
        print("Authentication not ready: set AGENT_MEMORY_ROOT_API_KEY", file=sys.stderr)
        return 1
    stage = "HTTP"
    try:
        with urlopen("http://127.0.0.1:8137/healthz", timeout=2):
            pass
        stage = "MariaDB KV/fulltext"
        check_database(
            "DBS_MARIADB_DSN",
            "SELECT 1 FROM agent_memory_kv LIMIT 1",
            "SELECT 1 FROM agent_memory_fulltext "
            "WHERE MATCH(tokens_text) AGAINST ('dbsreadiness' IN BOOLEAN MODE) LIMIT 1",
        )
        stage = "MariaDB vector"
        check_database(
            "DBS_MARIADB_VECTOR_DSN",
            "SELECT VEC_DISTANCE_COSINE(embedding, embedding) FROM agent_memory_vectors LIMIT 1",
        )
        stage = "Embedding"
        check_embedding(os.environ["DBS_EMBEDDING_BASE_URL"])
    except (OSError, ValueError, KeyError, pymysql.MySQLError) as error:
        print(f"{stage} not ready: {type(error).__name__}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
