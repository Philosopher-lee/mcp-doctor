from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any


class Severity(str, Enum):
    """Diagnostic severity levels."""

    ERROR = "error"
    WARNING = "warning"
    INFO = "info"


@dataclass(frozen=True)
class Finding:
    """Single diagnostic issue or observation for an MCP server or config."""

    code: str
    severity: Severity
    message: str
    server: str | None = None
    hint: str | None = None

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["severity"] = self.severity.value
        return data


@dataclass
class ServerReport:
    """Diagnostic summary for a single MCP server entry."""

    name: str
    transport: str
    findings: list[Finding] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not any(f.severity == Severity.ERROR for f in self.findings)


@dataclass
class DiagnosticReport:
    """Aggregated diagnostic report for an MCP configuration file or dict."""

    source: str
    servers: list[ServerReport] = field(default_factory=list)
    findings: list[Finding] = field(default_factory=list)

    @property
    def all_findings(self) -> list[Finding]:
        combined = list(self.findings)
        for srv in self.servers:
            combined.extend(srv.findings)
        return combined

    @property
    def error_count(self) -> int:
        return sum(1 for f in self.all_findings if f.severity == Severity.ERROR)

    @property
    def warning_count(self) -> int:
        return sum(1 for f in self.all_findings if f.severity == Severity.WARNING)

    @property
    def ok(self) -> bool:
        return self.error_count == 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "source": self.source,
            "ok": self.ok,
            "error_count": self.error_count,
            "warning_count": self.warning_count,
            "findings": [f.to_dict() for f in self.findings],
            "servers": [
                {
                    "name": s.name,
                    "transport": s.transport,
                    "ok": s.ok,
                    "findings": [f.to_dict() for f in s.findings],
                }
                for s in self.servers
            ],
        }


@dataclass
class ProbeTool:
    """Tool metadata returned by an MCP server's tools/list response."""

    name: str
    description: str = ""


@dataclass
class ProbeResult:
    """Result of probing a live stdio MCP server."""

    command: list[str]
    ok: bool
    latency_ms: float
    server_name: str | None = None
    server_version: str | None = None
    protocol_version: str | None = None
    tools: list[ProbeTool] = field(default_factory=list)
    error: str | None = None
    stderr_excerpt: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "command": self.command,
            "ok": self.ok,
            "latency_ms": round(self.latency_ms, 2),
            "server_name": self.server_name,
            "server_version": self.server_version,
            "protocol_version": self.protocol_version,
            "tools": [asdict(t) for t in self.tools],
            "error": self.error,
            "stderr_excerpt": self.stderr_excerpt,
        }
