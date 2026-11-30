"""
nex_avail.py - Pure CLI & Orchestrator Shell (<= 150 LOC Ceiling).
Adheres strictly to RCTI v3.0 hierarchical decomposition and parent proxy resolution.
Powered by nex-init.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional
from rich.console import Console
from rich.table import Table

import nex_avail_components as _comp
from nex_init.router import install_parent_proxy


def project(
    target: Any,
    include: Optional[List[str]] = None,
    exclude: Optional[List[str]] = None,
    sandbox: bool = False,
) -> _comp.ProjectedToolRegistry:
    """Public facade to project any module, package, class, or callable into an armored tool suite."""
    return _comp.project_target(target, include=include, exclude=exclude, sandbox=sandbox)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="nex-avail",
        description="Autonomous Tool Projection & SMT-Armored Bridge Engine (The Trinity)",
    )
    parser.add_argument("target", help="Module, package, or script path to project (e.g. 'math', 'duckdb', './my_script.py')")
    parser.add_argument("--include", nargs="*", default=None, help="Explicit functions or classes to project")
    parser.add_argument("--exclude", nargs="*", default=None, help="Functions or classes to omit")
    parser.add_argument("--format", choices=["openai", "json", "summary"], default="summary", help="Output format for projected tools")
    parser.add_argument("--serve", action="store_true", help="Launch standalone FastMCP server")
    parser.add_argument("--port", type=int, default=8000, help="Port for FastMCP server")
    parser.add_argument("--sandbox", action="store_true", help="Enforce nex-box CoW sandboxing for tool execution")
    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    console = Console()

    try:
        registry = project(args.target, include=args.include, exclude=args.exclude, sandbox=args.sandbox)
    except Exception as exc:
        console.print(f"[bold red]Projection Error:[/bold red] {exc}")
        sys.exit(1)

    if args.serve:
        console.print(f"[bold green]Starting FastMCP Server for '{args.target}' on port {args.port}...[/bold green]")
        _comp.serve_mcp(registry, port=args.port)
        return

    if args.format == "json":
        print(json.dumps(registry.to_dict(), indent=2))
        return

    if args.format == "openai":
        print(json.dumps(registry.to_openai_specs(), indent=2))
        return

    # Default: Rich Terminal Summary
    console.print(f"\n[bold cyan]⚡ NEX-AVAIL: Projected Target '{args.target}'[/bold cyan]")
    table = Table(title=f"🛠️ PROJECTED TOOLS ({len(registry.tools)} active)", header_style="bold magenta")
    table.add_column("Tool Name", style="bold green")
    table.add_column("Parameters", style="cyan")
    table.add_column("Description", style="dim")
    table.add_column("Shields", style="yellow")

    for t in registry.tools.values():
        param_list = ", ".join(f"{p.name}: {p.type_str}" for p in t.parameters) or "None"
        shields = []
        if registry.has_nex_heal:
            shields.append("nex-heal SMT")
        if registry.sandbox_enabled:
            shields.append("nex-box CoW")
        table.add_row(t.name, param_list, t.description[:60] + ("..." if len(t.description) > 60 else ""), " + ".join(shields) or "Standard")

    console.print(table)
    console.print(f"[dim]Run with `--format openai` to export OpenAI Responses API tool specs.[/dim]\n")


__getattr__, __dir__, __all__ = install_parent_proxy(globals(), __file__, __name__)

if __name__ == "__main__":
    main()
