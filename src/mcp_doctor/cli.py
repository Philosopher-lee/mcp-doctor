from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Sequence

from . import __version__
from .checks import _extract_servers_map, diagnose_file
from .discovery import discover_configs
from .models import DiagnosticReport, ProbeResult, Severity
from .probe import probe_http_server, probe_stdio_server


def _print_report(report: DiagnosticReport) -> None:
    status = "OK" if report.ok else "FAIL"
    print(f"[{status}] {report.source} (errors={report.error_count}, warnings={report.warning_count})")
    for finding in report.findings:
        _print_finding(finding)
    for srv in report.servers:
        srv_status = "OK" if srv.ok else "FAIL"
        print(f"  - {srv.name} ({srv.transport}): {srv_status}")
        for finding in srv.findings:
            _print_finding(finding, indent="      ")


def _print_finding(finding: object, indent: str = "  ") -> None:
    from .models import Finding

    assert isinstance(finding, Finding)
    tag = finding.severity.value.upper()
    print(f"{indent}[{tag}] {finding.code}: {finding.message}")
    if finding.hint:
        print(f"{indent}  hint: {finding.hint}")


def _cmd_discover(args: argparse.Namespace) -> int:
    found = discover_configs(include_missing=args.all)
    if args.json:
        payload = [
            {"client": item.client, "path": str(item.path), "exists": item.exists}
            for item in found
        ]
        print(json.dumps(payload, indent=2))
        return 0

    if not found:
        print("No MCP configuration files found in standard locations.")
        return 0

    for item in found:
        mark = "FOUND" if item.exists else "MISSING"
        print(f"[{mark}] {item.client}: {item.path}")
    return 0


def _cmd_check(args: argparse.Namespace) -> int:
    targets: list[Path] = []
    if args.files:
        targets = [Path(p) for p in args.files]
    else:
        discovered = discover_configs(include_missing=False)
        targets = [d.path for d in discovered]

    if not targets:
        if args.json:
            print(json.dumps({"reports": [], "ok": True}, indent=2))
        else:
            print("No MCP configuration files found to check. Pass a file path explicitly.")
        return 0

    reports = [diagnose_file(path, check_env=args.check_env) for path in targets]
    has_errors = any(not r.ok for r in reports)
    has_warnings = any(r.warning_count > 0 for r in reports)

    if args.json:
        payload = {
            "ok": not has_errors and (not args.strict or not has_warnings),
            "reports": [r.to_dict() for r in reports],
        }
        print(json.dumps(payload, indent=2))
    else:
        for report in reports:
            _print_report(report)

    if has_errors:
        return 1
    if args.strict and has_warnings:
        return 1
    return 0


def _resolve_server_from_config(
    config_path: Path,
    server_name: str,
) -> tuple[str, list[str] | str, dict[str, str] | None, str | None]:
    raw = json.loads(config_path.read_text(encoding="utf-8"))
    servers_map, err = _extract_servers_map(raw)
    if err or servers_map is None:
        raise ValueError(err or "Invalid config")
    if server_name not in servers_map:
        raise ValueError(f"Server '{server_name}' not found in '{config_path}'.")
    cfg = servers_map[server_name]
    if not isinstance(cfg, dict):
        raise ValueError(f"Server '{server_name}' configuration must be a JSON object.")
    if "url" in cfg:
        headers = (
            {str(k): str(v) for k, v in cfg.get("headers", {}).items()}
            if isinstance(cfg.get("headers"), dict)
            else None
        )
        return "http", str(cfg["url"]), headers, None
    if "command" not in cfg:
        raise ValueError(f"Server '{server_name}' must define 'command' or 'url'.")
    cmd = [str(cfg["command"])] + [str(a) for a in cfg.get("args", [])]
    env = {str(k): str(v) for k, v in cfg.get("env", {}).items()} if isinstance(cfg.get("env"), dict) else None
    cwd = str(cfg["cwd"]) if isinstance(cfg["cwd"], str) else None
    return "stdio", cmd, env, cwd


def _cmd_probe(args: argparse.Namespace) -> int:
    result: ProbeResult

    if args.url:
        result = probe_http_server(url=args.url, timeout_sec=args.timeout)
    elif args.config and args.server:
        try:
            kind, target, env_or_headers, cwd = _resolve_server_from_config(
                Path(args.config).expanduser(), args.server
            )
        except Exception as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 2
        if kind == "http":
            assert isinstance(target, str)
            result = probe_http_server(url=target, headers=env_or_headers, timeout_sec=args.timeout)
        else:
            assert isinstance(target, list)
            result = probe_stdio_server(command=target, env=env_or_headers, cwd=cwd, timeout_sec=args.timeout)
    elif args.command:
        command = list(args.command)
        if command and command[0] == "--":
            command = command[1:]
        result = probe_stdio_server(command=command, timeout_sec=args.timeout)
    else:
        print("Error: Provide --url, --config + --server, or a command after '--'.", file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps(result.to_dict(), indent=2))
        return 0 if result.ok else 1

    if not result.ok:
        print(f"[FAIL] Probe failed in {result.latency_ms:.1f}ms: {result.error}")
        if result.stderr_excerpt:
            print(f"  stderr: {result.stderr_excerpt}")
        return 1

    server_label = result.server_name or "unknown"
    version_label = f" v{result.server_version}" if result.server_version else ""
    print(f"[OK] {server_label}{version_label} responded in {result.latency_ms:.1f}ms (protocol={result.protocol_version})")
    print(f"  Discovered {len(result.tools)} tool(s):")
    for tool in result.tools:
        desc = f" — {tool.description}" if tool.description else ""
        print(f"    * {tool.name}{desc}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="mcp-doctor",
        description="Validate, lint, and probe Model Context Protocol (MCP) server configurations.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")

    subparsers = parser.add_subparsers(dest="subcommand", required=True)

    discover_p = subparsers.add_parser("discover", help="Locate standard MCP configuration files on this machine.")
    discover_p.add_argument("--all", action="store_true", help="Include missing standard paths.")
    discover_p.add_argument("--json", action="store_true", help="Output JSON.")
    discover_p.set_defaults(func=_cmd_discover)

    check_p = subparsers.add_parser("check", help="Validate MCP config files for schema, binary, and secret issues.")
    check_p.add_argument("files", nargs="*", help="Config file path(s). Defaults to auto-discovered configs.")
    check_p.add_argument("--check-env", action="store_true", help="Warn when ${VAR} placeholders are unset in current environment.")
    check_p.add_argument("--strict", action="store_true", help="Treat warnings as non-zero exit status.")
    check_p.add_argument("--json", action="store_true", help="Output JSON.")
    check_p.set_defaults(func=_cmd_check)

    probe_p = subparsers.add_parser("probe", help="Run a live stdio or Streamable HTTP MCP initialize + tools/list handshake.")
    probe_p.add_argument("--url", help="Remote Streamable HTTP MCP endpoint URL to probe.")
    probe_p.add_argument("--config", help="Path to an MCP config file.")
    probe_p.add_argument("--server", help="Server name inside --config to probe.")
    probe_p.add_argument("--timeout", type=float, default=10.0, help="Handshake timeout in seconds (default: 10).")
    probe_p.add_argument("--json", action="store_true", help="Output JSON.")
    probe_p.add_argument("command", nargs=argparse.REMAINDER, help="Command to run (e.g. -- npx -y @modelcontextprotocol/server-memory).")
    probe_p.set_defaults(func=_cmd_probe)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
