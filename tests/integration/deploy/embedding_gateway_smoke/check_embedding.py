"""Exercise the deployed AM HTTP JSON embedder with a synthetic query."""

import logging
import math
import os
import re


def check():
    from jiuwen_memory.common.embedder.embedder_impl import EmbedderProducer
    from jiuwen_memory.config import AssemblyContext
    from jiuwen_memory_entry.core.config_loader import load_layer

    path = os.getenv("AM_SMOKE_CONFIG", "/config/agent-memory.yaml")
    config = load_layer(path)["memory_api"]
    # Only assemble this check's ports. Other services may be absent in a test Pod.
    sections = ("globals", "embedder")
    ctx = AssemblyContext.from_dict(
        {key: config[key] for key in sections if key in config}
    )
    spec = ctx.lookup("embedder", "default")
    if spec.target != "http_json":
        return "expected embedder.default.target=http_json"
    model = spec.params.get("embedder_model", ctx.globals.get("embedder_model"))
    expected = os.getenv("AM_SMOKE_EMBEDDING_MODEL", "text-embedding-005-gcp")
    if not expected.strip() or model != expected:
        return "unexpected embedding model"
    client = EmbedderProducer.build_named("default", ctx)
    if client.dimension() != 768:
        return "expected 768 configured dimensions"
    vector = client.embed_query("hi")
    if len(vector) != 768:
        return "expected 768 returned dimensions"
    if not all(
        isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)
        for x in vector
    ):
        return "expected finite numeric values"
    if not any(vector):
        return "all-zero vector"


def run():
    from jiuwen_memory.common.errors import AgentMemoryError

    previous = logging.root.manager.disable
    try:
        logging.disable(logging.CRITICAL)
        return check()
    except (
        AgentMemoryError,
        ImportError,
        OSError,
        ValueError,
        TypeError,
        KeyError,
    ) as exc:
        # Do not forward upstream payloads or configuration errors to test reports.
        status = re.fullmatch(r"HTTP JSON embedding HTTP ([1-5][0-9]{2})", str(exc))
        return f"HTTP {status[1]}" if status else type(exc).__name__
    finally:
        logging.disable(previous)


if __name__ == "__main__":
    error = run()
    if error:
        raise SystemExit(f"FAIL Embedding: {error}")
    print("PASS Embedding 768")
