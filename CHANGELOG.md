# Changelog

All notable changes to `mcp-doctor` will be documented in this file.

## [0.2.0] - 2026-12-14

### Added
- `probe_http_server` and `mcp-doctor probe --url <endpoint>` for probing remote Streamable HTTP MCP servers (JSON & SSE responses).
- `mcp-doctor probe --config ... --server ...` now supports both stdio and remote HTTP server entries.
- `mcp-doctor check --check-env` to warn when `${ENV_VAR}` placeholders are unset in the current shell environment.

## [0.1.0] - 2026-12-14

### Added
- `mcp-doctor discover`: Locate standard MCP configuration files across Cursor, Claude Desktop, Claude Code, Windsurf, VS Code, and project `.mcp.json`.
- `mcp-doctor check`: Validate JSON schema (`mcpServers` and `servers`), verify executable availability on `PATH`, check working directories, warn on missing `-y`/`--yes` for `npx`/`uvx`, and detect hardcoded API keys/tokens.
- `mcp-doctor probe`: Perform live stdio MCP JSON-RPC 2.0 `initialize` and `tools/list` handshakes with latency measurement.
- `--strict` and `--json` flags for CI/CD integration.
