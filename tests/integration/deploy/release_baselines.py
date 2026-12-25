# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Exercise the six deployment probes in the candidate image without external services."""

import json
import os
import ssl
import subprocess
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from claude_gateway_smoke import check_claude
from embedding_gateway_smoke import check_embedding
from mariadb_smoke import check_mariadb


class Gateway(BaseHTTPRequestHandler):
    """Validate the wire format before returning synthetic model responses."""

    def log_message(self, *args):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.path == "/claude/v1/messages":
            text = body["messages"][0]["content"]
            if isinstance(text, list):
                text = text[0]["text"]
            if self.headers.get("X-Smoke") != "baseline":
                return self.send_error(400)
            if (
                (self.headers.get("X-Api-Key"), self.headers.get("Authorization"))
                not in (("fixture", None), (None, "Bearer fixture"))
                or body["model"] != "smoke-claude"
                or text != "Reply with only AM_OK"
            ):
                return self.send_error(400)
            data = {
                "id": "msg_check",
                "type": "message",
                "role": "assistant",
                "content": [{"type": "text", "text": "AM_OK"}],
                "model": body["model"],
                "stop_reason": "end_turn",
                "stop_sequence": None,
                "usage": {"input_tokens": 4, "output_tokens": 2},
            }
        elif self.path == "/encode":
            if self.headers.get("X-API-Key") != "fixture" or body != {
                "prompt": "hi",
                "model": "text-embedding-005-gcp",
            }:
                return self.send_error(400)
            data = {"result": {"values": [0.5, -0.25] * 384}}
        else:
            return self.send_error(404)
        payload = json.dumps(data).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


def configure(directory, port):
    # Trust only the temporary loopback certificate for these two model instances.
    cert, key = directory / "cert.pem", directory / "key.pem"
    subprocess.run(
        [
            "openssl",
            "req",
            "-x509",
            "-newkey",
            "rsa:2048",
            "-nodes",
            "-days",
            "1",
            "-subj",
            "/CN=127.0.0.1",
            "-addext",
            "subjectAltName=IP:127.0.0.1",
            "-keyout",
            str(key),
            "-out",
            str(cert),
        ],
        check=True,
        stderr=subprocess.DEVNULL,
    )
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(cert, key)
    url = f"https://127.0.0.1:{port}"
    config = {
        "globals": {
            "llm_base_url": url + "/claude/",
            "llm_api_key": "fixture",
            "llm_model": "smoke-claude",
            "llm_max_retries": 0,
            "llm_timeout": 15,
            "llm_ssl_verify": True,
            "llm_ssl_ca_cert": str(cert),
            "embedder_base_url": url + "/encode",
            "embedder_api_key": "fixture",
            "embedder_model": "text-embedding-005-gcp",
            "embedder_dim": 768,
            "embedder_ssl_verify": True,
            "embedder_ssl_ca_cert": str(cert),
        },
        "llm": {
            "default": {
                "target": "agent_core",
                "params": {
                    "client_provider": "Anthropic",
                    "llm_headers_env": "AM_SMOKE_HEADERS",
                },
            }
        },
        "embedder": {
            "default": {
                "target": "http_json",
                "params": {
                    "request_template": {
                        "prompt": {"$var": "text"},
                        "model": {"$var": "model"},
                    },
                    "response": {"path": ["result", "values"]},
                },
            }
        },
        "tokenizer": {"default": {"target": "whitespace"}},
    }
    password = os.environ.pop("AM_BASELINE_DB_PASSWORD")
    for store in ("kv_store", "fulltext_store", "vector_store"):
        params = {"dsn": f"mariadb://probe:{password}@127.0.0.1:3306/baseline"}
        if store == "vector_store":
            params.update(dim=768, metric_type="COSINE")
        config[store] = {"default": {"target": "mariadb", "params": params}}
    path = directory / "baseline.json"
    path.write_text(json.dumps({"memory_api": config}), encoding="utf-8")
    os.environ.update(
        AM_SMOKE_CONFIG=str(path),
        AM_SMOKE_HEADERS='{"X-Smoke":"baseline"}',
        AM_MARIADB_WRITE="1",
        NO_PROXY="127.0.0.1",
    )
    return context


def main():
    with (
        tempfile.TemporaryDirectory() as tmp,
        ThreadingHTTPServer(("127.0.0.1", 0), Gateway) as server,
    ):
        tls = configure(Path(tmp), server.server_port)
        server.socket = tls.wrap_socket(server.socket, server_side=True)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            for i, check in enumerate(("read", "kv", "fulltext", "vector"), start=1):
                result = check_mariadb.run(check)
                if result is not True:
                    raise SystemExit(f"FAIL mariadb_smoke_00{i} {check}: {result}")
                print(f"PASS mariadb_smoke_00{i} {check}")
            for name, probe in (
                ("claude_gateway_001", check_claude),
                ("embedding_gateway_001", check_embedding),
            ):
                error = probe.run()
                if error:
                    raise SystemExit(f"FAIL {name} (local HTTPS): {error}")
                print(f"PASS {name} (local HTTPS)")
        finally:
            server.shutdown()


if __name__ == "__main__":
    main()
