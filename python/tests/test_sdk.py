# SPDX-License-Identifier: MIT
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from lagoon.sdk import LagoonClient, LagoonError


@pytest.fixture
def api():
    state = {"replies": [], "seen": []}

    class Handler(BaseHTTPRequestHandler):
        def answer(self):
            self.rfile.read(int(self.headers.get("Content-Length") or 0))
            state["seen"].append((self.command, self.path, dict(self.headers)))
            status, body = state["replies"].pop(0)
            self.send_response(status)
            self.end_headers()
            self.wfile.write(json.dumps(body).encode())

        do_GET = do_PUT = answer

        def log_message(self, *_):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    state["client"] = LagoonClient(f"http://127.0.0.1:{server.server_port}", token=lambda: "t")
    yield state
    server.shutdown()


def test_pages_are_joined(api):
    api["replies"] = [(200, {"items": [1, 2], "next": "b"}), (200, {"items": [3], "next": ""})]
    assert list(api["client"].records("sources")) == [1, 2, 3]
    assert "after=b" in api["seen"][1][1]


def test_server_errors_are_retried(api):
    api["replies"] = [(500, {}), (200, {"version": 4})]
    assert api["client"].put("terms", "Person Name", {}, version=3) == 4
    method, path, headers = api["seen"][1]
    assert (method, path, headers["If-Match"]) == ("PUT", "/v1/terms/Person%20Name", '"3"')


def test_refusals_are_not_retried(api):
    api["replies"] = [(403, {"error": "no"})]
    with pytest.raises(LagoonError) as caught:
        api["client"].get("sources", "x")
    assert caught.value.status == 403 and len(api["seen"]) == 1
