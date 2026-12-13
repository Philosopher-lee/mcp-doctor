"""mcp-doctor: Validate, lint, and probe Model Context Protocol (MCP) configurations."""

from .checks import diagnose_config, diagnose_file
from .discovery import DiscoveredConfig, discover_configs
from .models import DiagnosticReport, Finding, ProbeResult, ProbeTool, ServerReport, Severity
from .probe import probe_stdio_server

__version__ = "0.1.0"

__all__ = [
    "DiagnosticReport",
    "DiscoveredConfig",
    "Finding",
    "ProbeResult",
    "ProbeTool",
    "ServerReport",
    "Severity",
    "__version__",
    "diagnose_config",
    "diagnose_file",
    "discover_configs",
    "probe_stdio_server",
]
