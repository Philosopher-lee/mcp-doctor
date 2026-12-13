from __future__ import annotations

import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from mcp_doctor.cli import main


class TestCLI(unittest.TestCase):
    def test_check_json_and_strict_mode(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = Path(tmp) / "mcp.json"
            cfg_path.write_text(
                json.dumps(
                    {
                        "mcpServers": {
                            "leaky": {
                                "command": sys.executable,
                                "env": {
                                    "GITHUB_TOKEN": "ghp_1234567890abcdef1234567890abcdef1234"
                                },
                            }
                        }
                    }
                ),
                encoding="utf-8",
            )

            buf = io.StringIO()
            with redirect_stdout(buf):
                exit_normal = main(["check", str(cfg_path), "--json"])
            self.assertEqual(exit_normal, 0)
            parsed = json.loads(buf.getvalue())
            self.assertTrue(parsed["ok"])
            self.assertEqual(parsed["reports"][0]["warning_count"], 1)

            buf_strict = io.StringIO()
            with redirect_stdout(buf_strict):
                exit_strict = main(["check", str(cfg_path), "--strict", "--json"])
            self.assertEqual(exit_strict, 1)

    def test_discover_json(self) -> None:
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = main(["discover", "--all", "--json"])
        self.assertEqual(code, 0)
        items = json.loads(buf.getvalue())
        self.assertIsInstance(items, list)
        self.assertGreater(len(items), 0)


if __name__ == "__main__":
    unittest.main()
