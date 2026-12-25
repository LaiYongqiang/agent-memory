# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Check the AgentServer HTTP contract through the running DBS image."""

import json
import os
import sys
from pathlib import Path
from time import sleep
from urllib.error import HTTPError
from urllib.request import Request, urlopen

_HOST = "http://127.0.0.1:8137"
_CONTENT = "My preferred compiler is DBS-EE42."


def _wait_for_service() -> None:
    for _ in range(60):
        try:
            with urlopen(f"{_HOST}/healthz", timeout=2) as response:
                assert response.status == 200
            return
        except OSError:
            sleep(1)
    raise RuntimeError("Agent Memory did not become healthy")


def _post(
    method: str, payload: dict, key: str, *, user: str = "sample", space: str = "main"
) -> str:
    headers = {"Content-Type": "application/json"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    if user:
        headers.update(
            {
                "X-Org-Id": "test",
                "X-Space-Id": space,
                "X-Principal-Type": "user",
                "X-Principal-Id": user,
            }
        )
    request = Request(f"{_HOST}/v1/{method}", json.dumps(payload).encode(), headers)
    with urlopen(request, timeout=15) as response:
        assert response.status == 200
        return response.read().decode()


def main(phase: str) -> None:
    _wait_for_service()
    key = os.environ["JIUWEN_MEMORY_API_KEY"]
    config = Path("/app/agent-memory/config/config.yml").read_text(encoding="utf-8")
    assert key not in config
    assert not Path("/run/memory-keys").exists()

    scope = {
        "org": "test",
        "user": "sample",
        "agent": "main_agent",
        "session": "one",
        "space": "main",
    }
    context = {"scope": scope, "extensions": {"coords": {"project": "default"}}}
    document = {"md_filename": "MEMORY.md", "context": context}

    if phase == "write":
        # The first successful write has no prior user registration.
        payload = {
            "scope": scope,
            "items": [{"content": _CONTENT}],
            "system_metadata": {"project": "default"},
        }
        result = json.loads(_post("batch_add", payload, key))
        assert not result["outcomes"][0]["error"]

    assert _CONTENT in _post("read_md_file", document, key)
    for user, space, token, status in (
        ("sample", "main", "", 401),
        ("sample", "main", "wrong", 401),
        ("", "main", key, 401),
        ("other", "main", key, 403),
        ("sample", "other", key, 403),
    ):
        try:
            _post("read_md_file", document, token, user=user, space=space)
        except HTTPError as exc:
            assert exc.code == status, (exc.code, status)
        else:
            raise AssertionError("Missing or mismatched identity was accepted")

    scope["session"] = "two"
    search = {"context": context, "query": "preferred compiler", "top_k": 3}
    assert _CONTENT in _post("search", search, key)


if __name__ == "__main__":
    main(sys.argv[1])
