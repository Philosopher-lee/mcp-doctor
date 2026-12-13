# mcp-doctor

Zero-dependency Python CLI and library to validate, lint, and probe **Model Context Protocol (MCP)** server configurations.

## Why mcp-doctor?

MCP configurations across Cursor, Claude Desktop, Claude Code, Windsurf, and VS Code break silently due to:
- Invalid JSON or wrong schema (`mcpServers` vs `servers`)
- Missing executables (`npx`, `uvx`, `python3`, or relative paths) not on `PATH`
- Missing `-y` / `--yes` flags causing `npx`/`uvx` to hang on interactive prompts
- Hardcoded API keys (`sk-...`, `ghp_...`, `AIza...`) accidentally committed in `.mcp.json`
- Stdio servers that fail to complete the `initialize` + `tools/list` JSON-RPC handshake

`mcp-doctor` catches all of these in seconds using **only the Python 3.9+ standard library**.

## Installation

```bash
pip install mcp-doctor
```

Or install from source for local development:

```bash
git clone https://github.com/Philosopher-lee/mcp-doctor.git
cd mcp-doctor
pip install -e ".[dev]"
```

## Quick Start

### 1. Discover local MCP configs

```bash
mcp-doctor discover
```

### 2. Validate & lint configs

```bash
# Auto-discover and check all local MCP configs
mcp-doctor check

# Check a specific file with strict mode, env-var verification, and JSON output
mcp-doctor check .mcp.json --check-env --strict --json
```

### 3. Probe a live stdio or Streamable HTTP MCP server

Runs a real `initialize` -> `tools/list` JSON-RPC 2.0 handshake:

```bash
# Probe a stdio command directly
mcp-doctor probe -- npx -y @modelcontextprotocol/server-everything

# Probe a remote Streamable HTTP MCP server
mcp-doctor probe --url https://example.com/mcp

# Or probe a named server (stdio or HTTP) from an existing config file
mcp-doctor probe --config .mcp.json --server memory
```

## Python Library Usage

```python
from mcp_doctor import diagnose_file, probe_stdio_server

report = diagnose_file(".mcp.json")
if not report.ok:
    for finding in report.all_findings:
        print(finding.severity.value, finding.code, finding.message)

probe = probe_stdio_server(["python3", "my_mcp_server.py"], timeout_sec=5.0)
print(probe.ok, [tool.name for tool in probe.tools])
```

## License

MIT — see [LICENSE](LICENSE).
