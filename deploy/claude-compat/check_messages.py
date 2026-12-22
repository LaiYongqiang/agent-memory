# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Check the built image's Messages request without credentials or network access."""

import json
import logging
import os
from contextlib import closing
from importlib.metadata import version
from unittest.mock import patch

import httpx

from jiuwen_memory.common.llm.llm_impl import LlmProducer
from jiuwen_memory.config import AssemblyContext


async def check_request(_transport, request):
    headers = request.headers
    if (
        request.method != "POST"
        or request.url.path != "/gateway/v1/messages"
        or headers.get_list("x-api-key") != ["fixture"]
        or "authorization" in headers
        or headers.get_list("anthropic-version") != ["2023-06-01"]
        or headers.get("x-tenant") != "example"
    ):
        raise RuntimeError("Unexpected Messages endpoint, credentials or API version")
    return httpx.Response(
        200,
        json={
            "id": "msg_test",
            "type": "message",
            "role": "assistant",
            "model": "example",
            "content": [{"type": "text", "text": "OK"}],
            "stop_reason": "end_turn",
            "stop_sequence": None,
            "usage": {"input_tokens": 1, "output_tokens": 1},
        },
    )


def main():
    logging.disable(logging.CRITICAL)
    if version("anthropic") != "0.125.0" or version("openjiuwen") != "0.1.23":
        raise SystemExit("Unexpected SDK or Core version")
    params = {
        "client_provider": "Anthropic",
        "llm_base_url": "https://gateway.example/gateway/v1",
        "llm_api_key": "fixture",
        "llm_headers_env": "TEST_GATEWAY_HEADERS",
        "llm_model": "example",
        "llm_max_retries": 0,
    }
    os.environ["TEST_GATEWAY_HEADERS"] = json.dumps({"X-Tenant": "example"})
    with (
        patch.object(httpx.AsyncHTTPTransport, "handle_async_request", check_request),
        closing(LlmProducer.build("agent_core", params, AssemblyContext())) as model,
    ):
        if model.generate("Reply OK", max_tokens=32).strip() != "OK":
            raise SystemExit("Unexpected Messages response")
    print("PASS Messages: x-api-key, 2023-06-01, custom header, no Bearer")


if __name__ == "__main__":
    main()
