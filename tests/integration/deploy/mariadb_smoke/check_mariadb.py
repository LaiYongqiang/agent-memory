"""Check pre-provisioned AM MariaDB stores without calling a model."""

import argparse
import logging
import os
from contextlib import ExitStack, closing
from importlib import import_module
from uuid import uuid4


class SmokeError(Exception):
    """Only fixed, non-sensitive diagnostic messages."""


def require(ok, reason):
    if not ok:
        raise SmokeError(reason)


def open_stores(stack):
    from jiuwen_memory.config import AssemblyContext
    from jiuwen_memory.storage.fulltext_impl import FulltextProducer
    from jiuwen_memory.storage.kv_impl import KvProducer
    from jiuwen_memory.storage.vector_impl import VectorProducer
    from jiuwen_memory_entry.core.config_loader import load_layer

    # Standalone probes do not run the server's plugin bootstrap.
    import_module("jiuwen_memory.common.tokenizer.tokenizer_impl")
    path = os.getenv("AM_SMOKE_CONFIG", "/config/agent-memory.yaml")
    config = load_layer(path)["memory_api"]
    # Only assemble this check's ports. Other services may be absent in a test Pod.
    sections = ("globals", "kv_store", "fulltext_store", "vector_store", "tokenizer")
    ctx = AssemblyContext.from_dict(
        {key: config[key] for key in sections if key in config}
    )
    factories = {
        "kv_store": KvProducer,
        "fulltext_store": FulltextProducer,
        "vector_store": VectorProducer,
    }
    for name in factories:
        spec = ctx.lookup(name, "default")
        require(spec.target == "mariadb", f"{name} target must be mariadb")
        require(spec.params.get("dsn"), f"missing {name} DSN")
        # A missing schema must fail the smoke check, never create tables.
        spec.params["auto_create_schema"] = False

    vector = ctx.lookup("vector_store", "default").params
    dim = ctx.globals.get("embedder_dim")
    require(
        str(dim) == "768" and str(vector.get("dim", dim)) == "768",
        "expected 768 dimensions",
    )
    require(vector.get("metric_type", "COSINE").upper() == "COSINE", "expected COSINE")
    stores = {}
    for name, factory in factories.items():
        store = stack.enter_context(closing(factory.build_named("default", ctx)))
        store.health()
        stores[name] = store
    return stores


def precheck(stores):
    for name, store in stores.items():
        with store.transaction() as cursor:
            cursor.execute("SELECT VERSION()")
            require(
                "mariadb" in cursor.fetchone()[0].lower(),
                f"{name} server is not MariaDB",
            )
    with stores["vector_store"].transaction() as cursor:
        cursor.execute(
            "SELECT OCTET_LENGTH(v), VEC_DISTANCE_COSINE(v,v), VEC_DISTANCE_COSINE(v,w) "
            "FROM (SELECT VEC_FromText(CONCAT('[2',REPEAT(',0',767),']')) AS v, "
            "VEC_FromText(CONCAT('[0,3',REPEAT(',0',766),']')) AS w) AS sample"
        )
        size, distance, orthogonal = cursor.fetchone()
        require(size == 3072, "invalid vector length")
        require(
            distance is not None and abs(distance) < 1e-6,
            "invalid cosine distance to self",
        )
        require(
            orthogonal is not None and abs(orthogonal - 1) < 1e-6,
            "invalid cosine distance for orthogonal vectors",
        )
    return True


def new_scope():
    from jiuwen_memory.common.type_def import Scope

    return Scope(org="am-smoke", user="fixture", session=uuid4().hex)


def check_kv(stores):
    kv = stores["kv_store"]
    scope = new_scope()

    def remove(key):
        kv.delete(scope, key)
        require(not kv.exists(scope, key), "KV cleanup failed")

    with ExitStack() as cleanup:
        for key, value in [("Key", b"v1"), ("key", b"other")]:
            kv.insert(scope, key, value)
            cleanup.callback(remove, key)
        require(kv.compare_and_swap(scope, "Key", b"v1", b"v2"), "CAS failed")
        require(
            not kv.compare_and_swap(scope, "Key", b"v1", b"stale"),
            "stale CAS succeeded",
        )
        require(
            kv.get(scope, "Key") == b"v2" and kv.get(scope, "key") == b"other",
            "KV isolation failed",
        )
    return True


def remove_records(store, scope, ids):
    store.delete(scope, ids)
    require(not store.get(scope, ids), "test row cleanup failed")


def check_fulltext(stores):
    from jiuwen_memory.storage.types import Document, TextQuery

    store = stores["fulltext_store"]
    scope = new_scope()
    doc_id = uuid4().hex

    def hits(word):
        return [hit.id for hit in store.search(scope, TextQuery(word, top_k=2))]

    store.insert(scope, [Document(doc_id, "northgate")])
    try:
        require(hits("northgate") == [doc_id], "fulltext miss")
        store.update(scope, [Document(doc_id, "southgate")])
        require(
            hits("southgate") == [doc_id] and not hits("northgate"),
            "stale fulltext result",
        )
    finally:
        remove_records(store, scope, [doc_id])
    return True


def check_vector(stores):
    from jiuwen_memory.storage.types import VectorQuery, VectorRecord

    store = stores["vector_store"]
    a, b = new_scope(), new_scope()

    def record(key, x, y):
        return VectorRecord(key, [float(x), float(y)] + [0.0] * 766)

    def rank(scope):
        query = VectorQuery([1.0] + [0.0] * 767, top_k=2)
        return [hit.id for hit in store.search(scope, query)]

    with ExitStack() as cleanup:
        store.insert(a, [record("A", 1, 0), record("B", 4, 3), record("C", 3, 4)])
        cleanup.callback(remove_records, store, a, ["A", "B", "C"])
        store.insert(b, [record("X", 1, 0)])
        cleanup.callback(remove_records, store, b, ["X"])
        require(
            rank(a) == ["A", "B"] and rank(b) == ["X"],
            "vector order or isolation failed",
        )
        store.update(a, [record("A", 0, 1)])
        require(rank(a) == ["B", "C"], "vector update failed")
        store.delete(a, ["B"])
        require(
            not store.get(a, ["B"]) and rank(a) == ["C", "A"], "vector delete failed"
        )
    return True


CHECKS = {
    "read": precheck,
    "kv": check_kv,
    "fulltext": check_fulltext,
    "vector": check_vector,
}


def run(name):
    """Return True after the selected check and cleanup, otherwise a safe diagnostic."""
    if name not in CHECKS:
        return "unknown check"
    from jiuwen_memory.common.errors import AgentMemoryError

    if name != "read" and os.getenv("AM_MARIADB_WRITE") != "1":
        return "test writes require AM_MARIADB_WRITE=1"
    try:
        from pymysql import MySQLError
    except ImportError:
        return "PyMySQL required"

    previous = logging.root.manager.disable
    try:
        logging.disable(logging.CRITICAL)
        with ExitStack() as stack:
            stores = open_stores(stack)
            require(CHECKS[name](stores) is True, "check did not complete")
        return True
    except SmokeError as exc:
        return str(exc)
    except (
        AgentMemoryError,
        ImportError,
        OSError,
        ValueError,
        KeyError,
        TypeError,
        MySQLError,
    ) as exc:
        return type(exc).__name__
    finally:
        logging.disable(previous)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("check", nargs="?", choices=CHECKS, default="read")
    choice = parser.parse_args().check
    result = run(choice)
    if result is not True:
        raise SystemExit(f"FAIL MariaDB {choice}: {result}")
    print(f"PASS MariaDB {choice}")
