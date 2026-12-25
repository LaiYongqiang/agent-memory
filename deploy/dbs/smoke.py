# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Exercise the deployed HTTP API before and after restarting Agent-Memory."""

import argparse
import json
import os
import sys
from contextlib import closing
from math import isfinite
from time import monotonic, sleep
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import UUID

from jiuwen_memory.api import Scope
from jiuwen_memory.common.type_def.raw import MESSAGES_KEY_PREFIX
from jiuwen_memory.storage.kv_impl.mysql_kv import MySQLKVStore
from jiuwen_memory.storage.vector_impl import mariadb_vector

BASE_URL = "http://127.0.0.1:8137/v1"
SEED_CONTENT = "会议必须先预订安静的小房间"
UPDATED_CONTENT = "下周的会议仍然要先预约安静的小会议室"
PEER_CONTENT = "合规归档完成后，把核对表存进联合审计目录。"
WORKING_CONTENT = "暂存一条待整理的审批材料提醒。"
BATCH_RECORDS = (
    ("treasury", "财务组每天核对汇率表。"),
    ("risk", "风险组每周归档汇率变动。"),
)
SESSIONS = ("a", "b", "working", "batch")


def post(verb, payload, *, authenticate=True, expected=200):
    headers = {"Content-Type": "application/json"}
    if authenticate:
        headers["X-API-Key"] = os.environ["AGENT_MEMORY_ROOT_API_KEY"]
    request = Request(f"{BASE_URL}/{verb}", data=json.dumps(payload).encode(), headers=headers)
    for attempt in range(3):
        try:
            with urlopen(request, timeout=10) as response:
                status, body = response.status, json.load(response)
        except HTTPError as error:
            status, body = error.code, json.load(error)
            retry_after = error.headers.get("Retry-After")
            rate_limited = status == 429 and body.get("error") == "RateLimitedError"
            if rate_limited and retry_after and attempt < 2:
                print(f"{verb}: HTTP 429, retrying after {retry_after}s", file=sys.stderr)
                sleep(int(retry_after))
                continue
        break
    if status != expected:
        raise RuntimeError(f"{verb}: expected HTTP {expected}, received {status}: {body}")
    return body


def check_content(record, expected):
    content = "\n".join(segment["content"] for segment in record["segments"])
    if content != expected:
        raise RuntimeError(f"Expected {expected!r}, received {content!r}")


def check_embeddings():
    base_url = os.environ["DBS_EMBEDDING_BASE_URL"].rstrip("/")
    body = {"model": "BAAI/bge-m3", "input": [SEED_CONTENT, "联调使用独立的数据库"]}
    request = Request(
        f"{base_url}/embeddings",
        data=json.dumps(body).encode(),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {os.environ['DBS_EMBEDDING_API_KEY']}",
        },
    )
    with urlopen(request, timeout=30) as response:
        embeddings = json.load(response)["data"]
    if sorted(item["index"] for item in embeddings) != [0, 1] or any(
        len(item["embedding"]) != 1024 or not all(isfinite(v) for v in item["embedding"])
        for item in embeddings
    ):
        raise RuntimeError("Embedding service did not return two finite 1024-dimensional vectors")


def check_search(scope, query, unit_ids, expected_candidates, *, filters=None):
    hits = post("search", {
        "query": query,
        "context": {"scope": scope},
        "filters": filters,
        "with_trajectory": True,
    })
    recall_steps = [
        step
        for step in hits["trajectory"]
        if step["stage"] == "recall" and step["channel"] in expected_candidates
    ]
    if any(step["detail"].get("degraded") for step in recall_steps):
        raise RuntimeError(f"Search {query!r} degraded: {recall_steps}")
    candidate_counts = {step["channel"]: step["candidate_count"] for step in recall_steps}
    hit_ids = [item["unit_id"] for item in hits["items"]]
    if sorted(hit_ids) != sorted(unit_ids) or candidate_counts != expected_candidates:
        raise RuntimeError(
            f"Search {query!r} with filters {filters!r}: expected {unit_ids} and "
            f"{expected_candidates}, received {hit_ids} and {candidate_counts}"
        )


def smoke_scope(run_id, session):
    return {
        "org": "system",
        "space": "",
        "user": "root",
        "agent": "",
        "session": f"dbs-smoke-{run_id}-{session}",
    }


def add_record(scope, content, metadata):
    (record,) = post("add", {"scope": scope, "content": content, "system_metadata": metadata})
    return {"scope": scope, "unit_id": record["id"]}


def check_personal_memory(primary, peer, source):
    personal = {"personal": {"source": source}}
    page = post("list", {"extensions": personal})
    expected_scopes = {target["unit_id"]: target["scope"] for target in (primary, peer)}
    if {item["id"]: item["scope"] for item in page["items"]} != expected_scopes:
        raise RuntimeError("Personal list did not return both test sessions")

    for current, other, content in ((primary, peer, PEER_CONTENT), (peer, primary, SEED_CONTENT)):
        page = post("list", {"scope": current["scope"]})
        if [item["id"] for item in page["items"]] != [current["unit_id"]]:
            raise RuntimeError("Scoped list did not isolate the current session")
        post("get", {**other, "scope": current["scope"]}, expected=404)
        scoped = post("search", {"query": content, "context": {"scope": current["scope"]}})
        if other["unit_id"] in {item["unit_id"] for item in scoped["items"]}:
            raise RuntimeError("Scoped search returned a record from another session")

        results = post("search", {"query": content, "context": {"extensions": personal}})
        matches = [hit for hit in results["items"] if hit["item"]["unit_id"] == other["unit_id"]]
        if len(matches) != 1 or matches[0]["scope"] != other["scope"]:
            raise RuntimeError("Personal search did not return the memory with its original scope")
        check_content(post("get", {**other, "scope": matches[0]["scope"]}), content)
    print("PASS: session isolation, personal list and bidirectional recall", file=sys.stderr)


def check_working_memory(scope):
    metadata = {"infer": True, "middle": True, "middle_interval": 10}
    target = add_record(scope, WORKING_CONTENT, metadata)
    record = post("get", target)
    check_content(record, WORKING_CONTENT)
    if record["tier"] != "working" or record["lifecycle"] != "active":
        raise RuntimeError("Working memory was not active after write")
    deadline = monotonic() + 40
    while monotonic() < deadline:
        if post("get", target)["lifecycle"] == "archived":
            print("PASS: active working memory archived by the scheduler", file=sys.stderr)
            return
        sleep(1)
    raise RuntimeError("Working memory did not archive within 40 seconds")


def write_batch(scope):
    items = [
        {"content": content, "user_metadata": {"project": project}}
        for project, content in BATCH_RECORDS
    ]
    outcomes = post("batch_add_async", {"scope": scope, "items": items})["outcomes"]
    if [outcome["index"] for outcome in outcomes] != list(range(len(items))):
        raise RuntimeError(f"Unexpected async batch outcome indices: {outcomes}")
    unit_ids = []
    for outcome in outcomes:
        if outcome["error"] or outcome["error_type"] or len(outcome["units"]) != 1:
            raise RuntimeError(f"Unexpected async batch outcome: {outcome}")
        unit_ids.append(outcome["units"][0]["id"])
    return unit_ids


def check_batch_after_restart(scope, unit_ids):
    for (project, content), unit_id in zip(BATCH_RECORDS, unit_ids, strict=True):
        record = post("get", {"scope": scope, "unit_id": unit_id})
        check_content(record, content)
        if record["user_metadata"].get("project") != project:
            raise RuntimeError(f"Async batch metadata was not persisted for {unit_id}")
    check_search(scope, "汇率", unit_ids, {"vector": 2, "keyword": 2})
    for (project, _), unit_id in zip(BATCH_RECORDS, unit_ids, strict=True):
        check_search(
            scope, "汇率", [unit_id], {"vector": 1, "keyword": 1},
            filters={"user_metadata.project": project},
        )
    check_search(
        scope, "汇率", [], {"vector": 0, "keyword": 0},
        filters={"user_metadata.project": "missing"},
    )
    print("PASS: async batch persists; hybrid recall deduplicates and filters both channels")


def check_supersede(target):
    scope, old_id = target["scope"], target["unit_id"]
    content = "原定现场会议改为线上会议。"
    latest = post("update", {**target, "patch": {"content": content}})
    if latest["id"] == old_id or latest["supersedes"] != old_id:
        raise RuntimeError("Update did not create a new version linked to the prior record")
    conflict = post("update", {**target, "patch": {"content": "冲突分支"}}, expected=409)
    if conflict["error"] != "ConflictError":
        raise RuntimeError(f"Unexpected update error: {conflict}")
    prior = post("get", target)
    if prior["lifecycle"] != "superseded":
        raise RuntimeError("Prior version was not marked superseded")
    check_content(prior, UPDATED_CONTENT)
    page = post("list", {"scope": scope, "filters": {"lifecycle": "active"}})
    if [unit["id"] for unit in page["items"]] != [latest["id"]]:
        raise RuntimeError("Superseding a memory did not preserve exactly one active version")
    check_content(post("get", {"scope": scope, "unit_id": latest["id"]}), content)
    check_search(scope, "线上", [latest["id"]], {"vector": 1, "keyword": 1})
    print("PASS: supersede creates a new version; stale update returns 409 without a fork")


def cleanup(run_id):
    for session in SESSIONS:
        scope = smoke_scope(run_id, session)
        page = post("list", {"scope": scope})
        unit_ids = [record["id"] for record in page["items"]]
        if not unit_ids:
            continue
        deleted = post("delete", {
            "selector": {"scope": scope, "unit_ids": unit_ids, "mode": "purge"},
        })
        if set(deleted) != set(unit_ids):
            raise RuntimeError(f"Unexpected deletion receipt: {deleted}")
        for unit_id in unit_ids:
            post("get", {"scope": scope, "unit_id": unit_id}, expected=404)

    # HTTP purge handles indexed memories. The scheduler also caches the raw message
    # in MariaDB under this run's working-memory scope.
    scope = Scope(**smoke_scope(run_id, "working"))
    options = {"auto_create_schema": False, "pool_max_size": 1}
    sessions = tuple(smoke_scope(run_id, session)["session"] for session in SESSIONS)
    placeholders = ", ".join(["%s"] * len(sessions))
    with (
        closing(MySQLKVStore(
            dsn=os.environ["DBS_MARIADB_DSN"], dialect="mariadb", **options,
        )) as kv,
        closing(mariadb_vector.MariaDBVectorStore(
            dsn=os.environ["DBS_MARIADB_VECTOR_DSN"], dim=1024, **options,
        )) as vectors,
    ):
        for key, _ in kv.scan(scope, prefix=MESSAGES_KEY_PREFIX):
            kv.delete(scope, key)
        for store, tables in (
            (kv, ("agent_memory_kv", "agent_memory_fulltext")),
            (vectors, ("agent_memory_vectors",)),
        ):
            with store.transaction() as cursor:
                for table in tables:
                    cursor.execute(
                        f"SELECT 1 FROM {table} WHERE scope_org = %s AND scope_space = %s "
                        f"AND scope_user = %s AND scope_agent = %s "
                        f"AND scope_session IN ({placeholders}) LIMIT 1",
                        (scope.org, scope.space, scope.user, scope.agent, *sessions),
                    )
                    if cursor.fetchone() is not None:
                        raise RuntimeError(f"Test records remain in {table} for run {run_id}")
    print("PASS: purge returns HTTP 404 and leaves no test rows in KV, vector or fulltext tables")


def seed(run_id):
    check_embeddings()
    source = f"dbs-smoke-{run_id}"
    metadata = {"source_app": source}
    target = add_record(smoke_scope(run_id, "a"), SEED_CONTENT, metadata)
    post("get", target, authenticate=False, expected=401)
    check_content(post("get", target), SEED_CONTENT)
    check_search(target["scope"], "开会前要提前安排僻静的场地", [target["unit_id"]], {"vector": 1})
    check_search(target["scope"], "预订", [target["unit_id"]], {"keyword": 1})
    print("PASS: BGE-M3 batch, vector and Chinese fulltext recall", file=sys.stderr)

    peer = add_record(smoke_scope(run_id, "b"), PEER_CONTENT, metadata)
    check_personal_memory(target, peer, source)
    batch_scope = smoke_scope(run_id, "batch")
    batch_ids = write_batch(batch_scope)
    check_working_memory(smoke_scope(run_id, "working"))
    patch = {"content": UPDATED_CONTENT, "mode": "overwrite"}
    check_content(post("update", {**target, "patch": patch}), UPDATED_CONTENT)
    print(json.dumps({"target": target, "batch_scope": batch_scope, "batch_ids": batch_ids}))


def verify(record):
    target = record["target"]
    check_content(post("get", target), UPDATED_CONTENT)
    print("PASS: authorization, add, get, update and KV restart persistence")
    scope, unit_ids = target["scope"], [target["unit_id"]]
    check_search(scope, "开会前要提前安排僻静的场地", unit_ids, {"vector": 1})
    check_search(scope, "预约", unit_ids, {"keyword": 1})
    check_search(scope, "预订", unit_ids, {"vector": 1, "keyword": 0})
    print("PASS: vector and new keyword recall after restart; old keyword has no candidates")
    check_batch_after_restart(record["batch_scope"], record["batch_ids"])
    check_supersede(target)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("seed").add_argument("run_id", type=UUID)
    commands.add_parser("verify").add_argument("record", type=json.loads)
    commands.add_parser("cleanup").add_argument("run_id", type=UUID)
    args = parser.parse_args()

    if args.command == "cleanup":
        cleanup(args.run_id.hex)
    elif args.command == "verify":
        verify(args.record)
    else:
        seed(args.run_id.hex)


if __name__ == "__main__":
    main()
