from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class DiscoveredConfig:
    """Represents a known MCP configuration file location."""

    client: str
    path: Path
    exists: bool


def default_config_locations(cwd: Path | None = None) -> list[tuple[str, Path]]:
    """Return standard MCP client configuration file paths for the current OS."""
    work_dir = cwd or Path.cwd()
    home = Path.home()

    locations: list[tuple[str, Path]] = [
        ("Project (.mcp.json)", work_dir / ".mcp.json"),
        ("Project (.vscode/mcp.json)", work_dir / ".vscode" / "mcp.json"),
        ("Project (.cursor/mcp.json)", work_dir / ".cursor" / "mcp.json"),
        ("Cursor (Global)", home / ".cursor" / "mcp.json"),
        ("Windsurf (Global)", home / ".codeium" / "windsurf" / "mcp_config.json"),
        ("Claude Code (User)", home / ".claude.json"),
    ]

    if sys.platform == "darwin":
        locations.append(
            (
                "Claude Desktop",
                home / "Library" / "Application Support" / "Claude" / "claude_desktop_config.json",
            )
        )
    elif sys.platform == "win32":
        appdata = Path(os.environ.get("APPDATA", home / "AppData" / "Roaming"))
        locations.append(("Claude Desktop", appdata / "Claude" / "claude_desktop_config.json"))
    else:
        xdg_config = Path(os.environ.get("XDG_CONFIG_HOME", home / ".config"))
        locations.append(("Claude Desktop", xdg_config / "Claude" / "claude_desktop_config.json"))

    return locations


def discover_configs(cwd: Path | None = None, include_missing: bool = False) -> list[DiscoveredConfig]:
    """Discover MCP configuration files on the local machine."""
    results: list[DiscoveredConfig] = []
    for client, path in default_config_locations(cwd=cwd):
        try:
            exists = path.is_file()
        except OSError:
            exists = False
        if exists or include_missing:
            results.append(DiscoveredConfig(client=client, path=path, exists=exists))
    return results
