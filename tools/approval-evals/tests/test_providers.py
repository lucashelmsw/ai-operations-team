import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from approval_evals.providers import OpenAICompatible, ProviderError


def test_xai_requires_key():
    with pytest.raises(ProviderError):
        OpenAICompatible(environ={})


def test_defaults_and_overrides():
    p = OpenAICompatible(environ={"XAI_API_KEY": "k"})
    assert p.model == "grok-4" and p.base_url == "https://api.x.ai/v1"
    p = OpenAICompatible(environ={"XAI_API_KEY": "k", "EVAL_MODEL": "other"})
    assert p.model == "other"
    p = OpenAICompatible(model="cli-model", environ={"XAI_API_KEY": "k", "EVAL_MODEL": "other"})
    assert p.model == "cli-model"


def test_describe_never_contains_the_key():
    p = OpenAICompatible(environ={"XAI_API_KEY": "secret-value-123"})
    assert "secret-value-123" not in json.dumps(p.describe())


def test_local_server_roundtrip():
    seen = {}

    class H(BaseHTTPRequestHandler):
        def do_POST(self):
            seen["path"] = self.path
            seen["auth"] = self.headers.get("Authorization")
            seen["body"] = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            out = json.dumps({"choices": [{"message": {"content": "{\"ok\": 1}"}}]}).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(out)))
            self.end_headers()
            self.wfile.write(out)

        def log_message(self, *a):
            pass

    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        p = OpenAICompatible(base_url="http://127.0.0.1:%d/v1" % srv.server_port,
                             model="local-model", environ={})
        assert p.complete([{"role": "user", "content": "hi"}]) == '{"ok": 1}'
    finally:
        srv.shutdown()
    assert seen["path"] == "/v1/chat/completions"
    assert seen["body"]["model"] == "local-model" and seen["body"]["temperature"] == 0
    assert not p.is_xai
