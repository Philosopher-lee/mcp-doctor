from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

from mcp_doctor.checks import diagnose_config, diagnose_file
from mcp_doctor.models import Severity


class TestChecks(unittest.TestCase):
    def test_valid_stdio_and_http_config(self) -> None:
        config = {
            "mcpServers": {
                "py-tool": {
                    "command": sys.executable,
                    "args": ["-m", "http.server"],
                    "env": {"OPENAI_API_KEY": "${OPENAI_API_KEY}"},
                },
                "remote": {
                    "url": "https://example.com/mcp",
                },
            }
        }
        report = diagnose_config(config)
        self.assertTrue(report.ok)
        self.assertEqual(report.error_count, 0)
        self.assertEqual(report.warning_count, 0)
        self.assertEqual(len(report.servers), 2)

    def test_missing_command_binary_reports_error(self) -> None:
        config = {
            "mcpServers": {
                "broken": {
                    "command": "definitely-not-a-real-binary-xyz-123",
                    "args": [],
                }
            }
        }
        report = diagnose_config(config)
        self.assertFalse(report.ok)
        self.assertEqual(report.error_count, 1)
        self.assertEqual(report.servers[0].findings[0].code, "COMMAND_NOT_FOUND")

    def test_hardcoded_secret_reports_warning(self) -> None:
        config = {
            "mcpServers": {
                "leaky": {
                    "command": sys.executable,
                    "env": {
                        "OPENAI_API_KEY": "sk-proj-1234567890abcdef1234567890abcdef"
                    },
                }
            }
        }
        report = diagnose_config(config)
        self.assertTrue(report.ok)
        self.assertEqual(report.warning_count, 1)
        self.assertEqual(report.servers[0].findings[0].code, "HARDCODED_SECRET")
        self.assertEqual(report.servers[0].findings[0].severity, Severity.WARNING)

    def test_vscode_servers_schema_supported(self) -> None:
        config = {
            "servers": {
                "local": {
                    "command": sys.executable,
                    "args": ["-V"],
                }
            }
        }
        report = diagnose_config(config)
        self.assertTrue(report.ok)
        self.assertEqual(len(report.servers), 1)

    def test_invalid_json_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bad_file = Path(tmp) / "mcp.json"
            bad_file.write_text("{broken json", encoding="utf-8")
            report = diagnose_file(bad_file)
            self.assertFalse(report.ok)
            self.assertEqual(report.findings[0].code, "INVALID_JSON")

    def test_invalid_url_reports_error(self) -> None:
        config = {
            "mcpServers": {
                "bad-http": {
                    "url": "ftp://invalid.local/mcp",
                }
            }
        }
        report = diagnose_config(config)
        self.assertFalse(report.ok)
        self.assertEqual(report.servers[0].findings[0].code, "INVALID_URL")
        payload = json.loads(json.dumps(report.to_dict()))
        self.assertFalse(payload["ok"])

    def test_check_env_warns_on_unset_placeholder(self) -> None:
        config = {
            "mcpServers": {
                "needs-env": {
                    "command": sys.executable,
                    "env": {
                        "API_TOKEN": "${MCP_DOCTOR_UNSET_TEST_VAR_XYZ}"
                    },
                }
            }
        }
        report = diagnose_config(config, check_env=True)
        self.assertTrue(report.ok)
        self.assertEqual(report.warning_count, 1)
        self.assertEqual(report.servers[0].findings[0].code, "UNSET_ENV_VAR")


if __name__ == "__main__":
    unittest.main()
