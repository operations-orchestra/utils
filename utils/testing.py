"""Test helpers shared by the Orchestra repositories. Synthetic data only; nothing leaves the machine.

``StubLlama`` stands in for ``llama-server`` (moved from ``anonymizer/tests/test_referee.py``,
summarizer-text dev-plan step 0): the anonymizer's Pass 2 tests and the summarizer's tests use it
with ``utils.llama.LlamaClient``.
"""
from __future__ import annotations

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

__all__ = ["StubLlama"]


class StubLlama:
    """A stub ``llama-server`` on 127.0.0.1: answers each chat completion with ``answer`` (or
    ``answer(body)`` when it is callable) and keeps every request body."""

    def __init__(self, answer="person", status=200, health=200, fail_first=0, delay=0.0):
        self.answer, self.status, self.health, self.requests = answer, status, health, []
        self.fail_first, self.delay, self.health_checks = fail_first, delay, 0
        stub = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                stub.health_checks += 1
                ok = self.path == "/health" and stub.health == 200
                self.send_response(stub.health if self.path == "/health" else 404)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps({"status": "ok" if ok else "loading model"}).encode())

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                stub.requests.append((self.path, body))
                if stub.delay:
                    time.sleep(stub.delay)
                failing = len(stub.requests) <= stub.fail_first
                content = stub.answer(body) if callable(stub.answer) else stub.answer
                payload = json.dumps({"choices": [{"message": {"role": "assistant", "content": content}}]})
                self.send_response(500 if failing else stub.status)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(payload.encode())

            def log_message(self, *args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()
