"""Exercise the deployed AM Anthropic client without starting the AM server."""

import json
import logging
import os
from contextlib import closing
from urllib.parse import urlsplit


def check():
    from jiuwen_memory.common.llm.llm_impl import LlmProducer
    from jiuwen_memory.config import AssemblyContext
    from jiuwen_memory_entry.core.config_loader import load_layer

    path = os.getenv("AM_SMOKE_CONFIG", "/config/agent-memory.yaml")
    config = load_layer(path)["memory_api"]
    # Only assemble this check's ports. Other services may be absent in a test Pod.
    sections = ("globals", "llm")
    ctx = AssemblyContext.from_dict(
        {key: config[key] for key in sections if key in config}
    )
    spec = ctx.lookup("llm", "default")
    if spec.target != "agent_core":
        return "expected llm.default.target=agent_core"
    provider = spec.params.get("client_provider", "Anthropic")
    if not isinstance(provider, str) or provider.lower() != "anthropic":
        return "expected Anthropic client_provider"
    url = urlsplit(
        spec.params.get("llm_base_url", ctx.globals.get("llm_base_url")) or ""
    )
    if url.scheme != "https" or not url.hostname or url.username is not None:
        return "explicit HTTPS llm_base_url required"
    header_env = spec.params.get("llm_headers_env")
    headers = json.loads(os.getenv(header_env) or "{}") if header_env else {}
    if not isinstance(headers, dict) or not headers:
        return "missing gateway headers in llm_headers_env"
    with closing(LlmProducer.build_named("default", ctx)) as model:
        reply = model.generate("Reply with only AM_OK", max_tokens=128)
    if not isinstance(reply, str) or reply.strip() != "AM_OK":
        return "unexpected response, expected AM_OK"


def run():
    from jiuwen_memory.common.errors import AgentMemoryError

    # Test runners can enable DEBUG output for the SDK, including request headers.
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
        status = getattr(exc, "upstream_status", None)
        if isinstance(status, int) and 100 <= status <= 599:
            return f"HTTP {status}"
        return type(exc).__name__
    finally:
        logging.disable(previous)


if __name__ == "__main__":
    error = run()
    if error:
        raise SystemExit(f"FAIL Claude: {error}")
    print("PASS Claude AM_OK")
