from __future__ import annotations

import json
import os
import subprocess
import time
from pathlib import Path
from typing import Any

from .models import ProbeResult, ProbeTool

MCP_PROTOCOL_VERSION = "2024-11-05"


def _send_jsonrpc(proc: subprocess.Popen[str], payload: dict[str, Any]) -> None:
    assert proc.stdin is not None
    proc.stdin.write(json.dumps(payload) + "\n")
    proc.stdin.flush()


def _read_jsonrpc_response(
    proc: subprocess.Popen[str],
    expected_id: int,
    deadline: float,
) -> dict[str, Any]:
    """Read newline-delimited JSON-RPC messages until matching response id arrives."""
    assert proc.stdout is not None
    while time.monotonic() < deadline:
        line = proc.stdout.readline()
        if not line:
            if proc.poll() is not None:
                raise RuntimeError(f"Server exited unexpectedly with code {proc.returncode}.")
            time.sleep(0.01)
            continue

        stripped = line.strip()
        if not stripped:
            continue

        try:
            msg = json.loads(stripped)
        except json.JSONDecodeError:
            # Ignore stray non-JSON stdout lines if server logs before handshake
            continue

        if isinstance(msg, dict) and msg.get("id") == expected_id:
            return msg

    raise TimeoutError(f"Timed out waiting for JSON-RPC response id={expected_id}.")


def probe_stdio_server(
    command: list[str],
    env: dict[str, str] | None = None,
    cwd: str | Path | None = None,
    timeout_sec: float = 10.0,
) -> ProbeResult:
    """Spawn a stdio MCP server, run initialize + tools/list, and return diagnostics."""
    if not command:
        return ProbeResult(command=command, ok=False, latency_ms=0.0, error="Empty command.")

    merged_env = os.environ.copy()
    if env:
        merged_env.update(env)

    start = time.monotonic()
    deadline = start + timeout_sec

    try:
        proc = subprocess.Popen(
            command,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            cwd=str(cwd) if cwd else None,
            env=merged_env,
        )
    except OSError as exc:
        return ProbeResult(
            command=command,
            ok=False,
            latency_ms=(time.monotonic() - start) * 1000.0,
            error=f"Failed to start process: {exc}",
        )

    try:
        _send_jsonrpc(
            proc,
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": MCP_PROTOCOL_VERSION,
                    "capabilities": {},
                    "clientInfo": {"name": "mcp-doctor", "version": "0.1.0"},
                },
            },
        )
        init_resp = _read_jsonrpc_response(proc, expected_id=1, deadline=deadline)
        if "error" in init_resp:
            raise RuntimeError(f"Initialize error: {init_resp['error']}")

        init_result = init_resp.get("result", {})
        server_info = init_result.get("serverInfo", {})

        _send_jsonrpc(
            proc,
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
        )

        _send_jsonrpc(
            proc,
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
        )
        tools_resp = _read_jsonrpc_response(proc, expected_id=2, deadline=deadline)
        if "error" in tools_resp:
            raise RuntimeError(f"tools/list error: {tools_resp['error']}")

        raw_tools = tools_resp.get("result", {}).get("tools", [])
        tools = [
            ProbeTool(
                name=str(t.get("name", "")),
                description=str(t.get("description", "")),
            )
            for t in raw_tools
            if isinstance(t, dict) and t.get("name")
        ]

        elapsed_ms = (time.monotonic() - start) * 1000.0
        return ProbeResult(
            command=command,
            ok=True,
            latency_ms=elapsed_ms,
            server_name=server_info.get("name"),
            server_version=server_info.get("version"),
            protocol_version=init_result.get("protocolVersion"),
            tools=tools,
        )
    except Exception as exc:
        stderr_text = ""
        if proc.stderr is not None and proc.poll() is not None:
            stderr_text = proc.stderr.read().strip()[:500]
        return ProbeResult(
            command=command,
            ok=False,
            latency_ms=(time.monotonic() - start) * 1000.0,
            error=str(exc),
            stderr_excerpt=stderr_text or None,
        )
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=2.0)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=2.0)
        for stream in (proc.stdin, proc.stdout, proc.stderr):
            if stream is not None:
                try:
                    stream.close()
                except OSError:
                    pass
