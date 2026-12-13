from __future__ import annotations

import json
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

from mcp_doctor.probe import probe_http_server, probe_stdio_server

MOCK_MCP_SERVER = """
import json
import sys

for line in sys.stdin:
    line = line.strip()
    if not line:
        continue
    msg = json.loads(line)
    method = msg.get("method")
    msg_id = msg.get("id")
    if method == "initialize":
        resp = {
            "jsonrpc": "2.0",
            "id": msg_id,
            "result": {
                "protocolVersion": "2024-11-05",
                "serverInfo": {"name": "mock-mcp", "version": "1.2.3"},
                "capabilities": {"tools": {}},
            },
        }
        print(json.dumps(resp), flush=True)
    elif method == "tools/list":
        resp = {
            "jsonrpc": "2.0",
            "id": msg_id,
            "result": {
                "tools": [
                    {"name": "echo", "description": "Echo back input"},
                    {"name": "ping", "description": "Health check"},
                ]
            },
        }
        print(json.dumps(resp), flush=True)
"""


class TestProbe(unittest.TestCase):
    def test_probe_mock_stdio_server_succeeds(self) -> None:
        result = probe_stdio_server(
            [sys.executable, "-c", MOCK_MCP_SERVER],
            timeout_sec=5.0,
        )
        self.assertTrue(result.ok, msg=result.error)
        self.assertEqual(result.server_name, "mock-mcp")
        self.assertEqual(result.server_version, "1.2.3")
        self.assertEqual([t.name for t in result.tools], ["echo", "ping"])

    def test_probe_missing_command_fails_gracefully(self) -> None:
        result = probe_stdio_server(["definitely-missing-mcp-bin-xyz"], timeout_sec=2.0)
        self.assertFalse(result.ok)
        self.assertIsNotNone(result.error)

    def test_probe_http_server_succeeds(self) -> None:
        class Handler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:
                length = int(self.headers.get("Content-Length", "0"))
                req = json.loads(self.rfile.read(length).decode("utf-8"))
                method = req.get("method")
                if method == "initialize":
                    body = json.dumps(
                        {
                            "jsonrpc": "2.0",
                            "id": req["id"],
                            "result": {
                                "protocolVersion": "2024-11-05",
                                "serverInfo": {"name": "mock-http-mcp", "version": "0.2.0"},
                            },
                        }
                    ).encode("utf-8")
                else:
                    body = json.dumps(
                        {
                            "jsonrpc": "2.0",
                            "id": req["id"],
                            "result": {"tools": [{"name": "search", "description": "Search docs"}]},
                        }
                    ).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Mcp-Session-Id", "sess-123")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, format: str, *args: object) -> None:
                return

        server = HTTPServer(("127.0.0.1", 0), Handler)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            result = probe_http_server(f"http://127.0.0.1:{port}/mcp", timeout_sec=5.0)
            self.assertTrue(result.ok, msg=result.error)
            self.assertEqual(result.server_name, "mock-http-mcp")
            self.assertEqual([t.name for t in result.tools], ["search"])
        finally:
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    unittest.main()
