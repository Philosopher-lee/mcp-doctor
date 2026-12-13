from __future__ import annotations

import json
import os
import re
import shutil
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from .models import DiagnosticReport, Finding, ServerReport, Severity

SECRET_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("OpenAI API key", re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b")),
    ("GitHub token", re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}\b")),
    ("GitHub fine-grained PAT", re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b")),
    ("Anthropic API key", re.compile(r"\bsk-ant-[A-Za-z0-9_-]{20,}\b")),
    ("Slack token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b")),
    ("Google API key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b")),
    ("AWS access key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
]

PLACEHOLDER_PATTERN = re.compile(r"^\$\{?[A-Za-z_][A-Za-z0-9_]*\}?$")
SENSITIVE_ENV_NAME = re.compile(r"(?:KEY|TOKEN|SECRET|PASSWORD|PASS|AUTH)", re.IGNORECASE)


def _extract_servers_map(data: Any) -> tuple[dict[str, Any] | None, str | None]:
    """Extract the server map from common MCP config schemas."""
    if not isinstance(data, dict):
        return None, "Root JSON value must be an object."

    if "mcpServers" in data:
        servers = data["mcpServers"]
        if not isinstance(servers, dict):
            return None, "'mcpServers' must be a JSON object mapping server names to configs."
        return servers, None

    if "servers" in data:
        servers = data["servers"]
        if not isinstance(servers, dict):
            return None, "'servers' must be a JSON object mapping server names to configs."
        return servers, None

    return None, "Missing 'mcpServers' (or VS Code 'servers') object in config."


def _check_command_available(command: str, base_dir: Path | None) -> tuple[bool, str | None]:
    """Verify whether an executable exists on PATH or as a file path."""
    if not command or not command.strip():
        return False, "Empty command string."

    if os.path.sep in command or (os.path.altsep and os.path.altsep in command):
        candidate = Path(command).expanduser()
        if not candidate.is_absolute() and base_dir is not None:
            candidate = (base_dir / candidate).resolve()
        if candidate.is_file():
            if os.access(candidate, os.X_OK):
                return True, None
            return False, f"File exists at '{candidate}' but is not executable."
        return False, f"Executable path '{candidate}' does not exist."

    resolved = shutil.which(command)
    if resolved is None:
        return False, f"Command '{command}' not found on PATH."
    return True, None


def _looks_like_secret(key: str, value: str) -> str | None:
    """Return a description if an env var value appears to contain a hardcoded secret."""
    stripped = value.strip()
    if not stripped or PLACEHOLDER_PATTERN.match(stripped):
        return None

    for label, pattern in SECRET_PATTERNS:
        if pattern.search(stripped):
            return f"Detected hardcoded {label} in env var '{key}'."

    if SENSITIVE_ENV_NAME.search(key) and len(stripped) >= 16 and not stripped.startswith("<"):
        return f"Env var '{key}' looks like a hardcoded credential."

    return None


def _extract_env_placeholder(value: str) -> str | None:
    """Return referenced environment variable name if value is a ${VAR} or $VAR placeholder."""
    stripped = value.strip()
    if not PLACEHOLDER_PATTERN.match(stripped):
        return None
    return stripped.lstrip("$").strip("{}")


def _diagnose_server(
    name: str,
    cfg: Any,
    base_dir: Path | None,
    check_env: bool = False,
) -> ServerReport:
    if not isinstance(cfg, dict):
        report = ServerReport(name=name, transport="unknown")
        report.findings.append(
            Finding(
                code="INVALID_SERVER_CONFIG",
                severity=Severity.ERROR,
                server=name,
                message=f"Server '{name}' configuration must be a JSON object.",
            )
        )
        return report

    if "url" in cfg:
        transport = str(cfg.get("type") or "http")
        report = ServerReport(name=name, transport=transport)
        url = cfg.get("url")
        if not isinstance(url, str) or not url.strip():
            report.findings.append(
                Finding(
                    code="INVALID_URL",
                    severity=Severity.ERROR,
                    server=name,
                    message=f"Server '{name}' has an empty or non-string 'url'.",
                )
            )
        else:
            parsed = urlparse(url)
            if parsed.scheme not in {"http", "https"} or not parsed.netloc:
                report.findings.append(
                    Finding(
                        code="INVALID_URL",
                        severity=Severity.ERROR,
                        server=name,
                        message=f"Server '{name}' URL '{url}' must be a valid http(s) URL.",
                    )
                )
        headers = cfg.get("headers")
        if headers is not None:
            if not isinstance(headers, dict):
                report.findings.append(
                    Finding(
                        code="INVALID_HEADERS",
                        severity=Severity.ERROR,
                        server=name,
                        message=f"Server '{name}' field 'headers' must be an object.",
                    )
                )
            else:
                for hk, hv in headers.items():
                    if isinstance(hv, str):
                        secret_msg = _looks_like_secret(str(hk), hv)
                        if secret_msg:
                            report.findings.append(
                                Finding(
                                    code="HARDCODED_SECRET",
                                    severity=Severity.WARNING,
                                    server=name,
                                    message=secret_msg,
                                    hint="Use an environment variable reference instead of committing secrets.",
                                )
                            )
        return report

    transport = str(cfg.get("type") or "stdio")
    report = ServerReport(name=name, transport=transport)

    if cfg.get("disabled") is True:
        report.findings.append(
            Finding(
                code="SERVER_DISABLED",
                severity=Severity.INFO,
                server=name,
                message=f"Server '{name}' is marked as disabled.",
            )
        )

    command = cfg.get("command")
    if not isinstance(command, str) or not command.strip():
        report.findings.append(
            Finding(
                code="MISSING_COMMAND",
                severity=Severity.ERROR,
                server=name,
                message=f"Stdio server '{name}' is missing a valid string 'command'.",
                hint="Provide 'command' (e.g. 'npx', 'uvx', 'python3') or 'url' for remote servers.",
            )
        )
    else:
        ok, err_msg = _check_command_available(command, base_dir)
        if not ok and err_msg:
            report.findings.append(
                Finding(
                    code="COMMAND_NOT_FOUND",
                    severity=Severity.ERROR,
                    server=name,
                    message=err_msg,
                    hint=f"Ensure '{command}' is installed and available on PATH.",
                )
            )

    args = cfg.get("args")
    if args is not None:
        if not isinstance(args, list) or not all(isinstance(a, str) for a in args):
            report.findings.append(
                Finding(
                    code="INVALID_ARGS",
                    severity=Severity.ERROR,
                    server=name,
                    message=f"Server '{name}' field 'args' must be a list of strings.",
                )
            )
        elif command in {"npx", "uvx"} and "-y" not in args and "--yes" not in args:
            report.findings.append(
                Finding(
                    code="MISSING_NON_INTERACTIVE_FLAG",
                    severity=Severity.WARNING,
                    server=name,
                    message=f"Server '{name}' uses '{command}' without '-y' / '--yes'.",
                    hint="Interactive confirmation prompts can hang stdio MCP clients.",
                )
            )

    cwd = cfg.get("cwd")
    if cwd is not None:
        if not isinstance(cwd, str) or not cwd.strip():
            report.findings.append(
                Finding(
                    code="INVALID_CWD",
                    severity=Severity.ERROR,
                    server=name,
                    message=f"Server '{name}' field 'cwd' must be a non-empty string.",
                )
            )
        else:
            cwd_path = Path(cwd).expanduser()
            if not cwd_path.is_dir():
                report.findings.append(
                    Finding(
                        code="MISSING_CWD",
                        severity=Severity.ERROR,
                        server=name,
                        message=f"Working directory '{cwd}' for server '{name}' does not exist.",
                    )
                )

    env = cfg.get("env")
    if env is not None:
        if not isinstance(env, dict):
            report.findings.append(
                Finding(
                    code="INVALID_ENV",
                    severity=Severity.ERROR,
                    server=name,
                    message=f"Server '{name}' field 'env' must be a JSON object.",
                )
            )
        else:
            for k, v in env.items():
                if not isinstance(v, str):
                    report.findings.append(
                        Finding(
                            code="NON_STRING_ENV",
                            severity=Severity.WARNING,
                            server=name,
                            message=f"Env var '{k}' in server '{name}' should be a string.",
                        )
                    )
                    continue
                secret_msg = _looks_like_secret(str(k), v)
                if secret_msg:
                    report.findings.append(
                        Finding(
                            code="HARDCODED_SECRET",
                            severity=Severity.WARNING,
                            server=name,
                            message=secret_msg,
                            hint="Prefer ${ENV_VAR} references or client secret storage.",
                        )
                    )
                elif check_env:
                    env_ref = _extract_env_placeholder(v)
                    if env_ref and env_ref not in os.environ:
                        report.findings.append(
                            Finding(
                                code="UNSET_ENV_VAR",
                                severity=Severity.WARNING,
                                server=name,
                                message=f"Referenced environment variable '{env_ref}' is not set.",
                                hint=f"Export {env_ref} in your shell or .env before starting this server.",
                            )
                        )

    return report


def diagnose_config(
    data: Any,
    source: str = "<memory>",
    base_dir: Path | None = None,
    check_env: bool = False,
) -> DiagnosticReport:
    """Validate an already-parsed MCP configuration dictionary."""
    report = DiagnosticReport(source=source)
    servers_map, root_err = _extract_servers_map(data)
    if root_err is not None or servers_map is None:
        report.findings.append(
            Finding(
                code="INVALID_CONFIG_SCHEMA",
                severity=Severity.ERROR,
                message=root_err or "Invalid MCP configuration.",
            )
        )
        return report

    if not servers_map:
        report.findings.append(
            Finding(
                code="EMPTY_SERVERS",
                severity=Severity.INFO,
                message="No MCP servers are configured in this file.",
            )
        )
        return report

    for name, cfg in servers_map.items():
        report.servers.append(_diagnose_server(str(name), cfg, base_dir=base_dir, check_env=check_env))

    return report


def diagnose_file(path: str | Path, check_env: bool = False) -> DiagnosticReport:
    """Load and validate an MCP configuration JSON file."""
    file_path = Path(path).expanduser()
    if not file_path.is_file():
        report = DiagnosticReport(source=str(file_path))
        report.findings.append(
            Finding(
                code="FILE_NOT_FOUND",
                severity=Severity.ERROR,
                message=f"Configuration file '{file_path}' does not exist.",
            )
        )
        return report

    try:
        raw_text = file_path.read_text(encoding="utf-8")
        data = json.loads(raw_text)
    except (OSError, UnicodeDecodeError) as exc:
        report = DiagnosticReport(source=str(file_path))
        report.findings.append(
            Finding(
                code="READ_ERROR",
                severity=Severity.ERROR,
                message=f"Failed to read '{file_path}': {exc}",
            )
        )
        return report
    except json.JSONDecodeError as exc:
        report = DiagnosticReport(source=str(file_path))
        report.findings.append(
            Finding(
                code="INVALID_JSON",
                severity=Severity.ERROR,
                message=f"Invalid JSON at line {exc.lineno}, column {exc.colno}: {exc.msg}",
            )
        )
        return report

    return diagnose_config(data, source=str(file_path), base_dir=file_path.parent, check_env=check_env)
