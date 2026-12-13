from __future__ import annotations

import sys
import unittest

from mcp_doctor.probe import probe_stdio_server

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


if __name__ == "__main__":
    unittest.main()
