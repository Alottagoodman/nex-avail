"""
nex_avail_components/mcp_server.py - FastMCP Server Projection Bridge.
Exposes any ProjectedToolRegistry as a Model Context Protocol server.
"""
from __future__ import annotations

import sys
from typing import Any
from .models import ProjectedToolRegistry


def serve_mcp(registry: ProjectedToolRegistry, port: int = 8000) -> None:
    """Spins up a FastMCP server exposing all projected tools."""
    try:
        from fastmcp import FastMCP
    except ImportError:
        print("[FATAL] FastMCP not installed. Install with `pip install fastmcp` or `pip install 'nex-avail[mcp]'`.")
        sys.exit(1)

    mcp = FastMCP(f"nex-avail-{registry.target_name}")

    for tool in registry.tools.values():
        mcp.add_tool(
            fn=tool.handler,
            name=tool.name,
            description=tool.description,
        )

    print(f"[+] fastmcp bridge serving {len(registry.tools)} tools for '{registry.target_name}'...")
    mcp.run()
