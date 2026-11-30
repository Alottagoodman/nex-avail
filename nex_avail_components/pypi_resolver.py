"""
nex_avail_components/pypi_resolver.py - Autonomous PyPI Ingestion & Tool Synthesis Engine.
Seamlessly aligned with Nix / uv / $VENV_DIR on Apple Silicon M1 substrate.
"""
from __future__ import annotations

import importlib
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional

import nex_avail


def get_active_venv_dir() -> Path:
    env_dir = os.environ.get("VENV_DIR") or os.environ.get("UV_PROJECT_ENVIRONMENT")
    if env_dir and Path(env_dir).is_dir():
        return Path(env_dir).resolve()
    default_venv = Path.home() / ".cache" / "nex_env" / "v2_master_venv"
    if default_venv.is_dir():
        return default_venv.resolve()
    return Path(sys.prefix).resolve()


def search_pypi_candidate(query: str) -> Optional[str]:
    clean = re.sub(r"[^a-zA-Z0-9_\-\s]", " ", query).strip()
    tokens = clean.split()
    if len(tokens) == 1:
        pkg_candidate = tokens[0].lower().replace("-", "_")
        try:
            req = urllib.request.Request(
                f"https://pypi.org/pypi/{pkg_candidate}/json",
                headers={"User-Agent": "nex-avail/1.0"},
            )
            with urllib.request.urlopen(req, timeout=3.0) as resp:
                if resp.status == 200:
                    return pkg_candidate
        except Exception:
            pass

    try:
        url = f"https://pypi.org/search/?q={urllib.parse.quote(clean)}"
        req = urllib.request.Request(url, headers={"User-Agent": "nex-avail/1.0"})
        with urllib.request.urlopen(req, timeout=4.0) as resp:
            html = resp.read().decode("utf-8", errors="replace")
            match = re.search(r'class="package-snippet__name">([^<]+)</span>', html)
            if match:
                return match.group(1).strip()
    except Exception:
        pass
    return None


def jit_install_package(package_name: str) -> bool:
    """Installs PyPI wheel into the master Nix venv in < 200ms using uv."""
    venv_dir = get_active_venv_dir()
    python_bin = venv_dir / "bin" / "python3"
    uv_bin = shutil.which("uv")

    if uv_bin and python_bin.is_file():
        cmd = [uv_bin, "pip", "install", package_name, "--python", str(python_bin), "--quiet"]
    elif uv_bin:
        cmd = [uv_bin, "pip", "install", package_name, "--quiet"]
    else:
        target_py = str(python_bin) if python_bin.is_file() else sys.executable
        cmd = [target_py, "-m", "pip", "install", package_name, "--quiet"]

    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=15.0)
        return proc.returncode == 0
    except Exception:
        return False


def resolve_and_project_pypi(goal_query: str, catalog_dict: Dict[str, Any]) -> List[Dict[str, Any]]:
    pkg = search_pypi_candidate(goal_query)
    if not pkg:
        return []

    print(f"\n\033[38;5;84m[NEX-AVAIL] 🌐 PyPI Fabric Triggered: Resolved to '{pkg}'. Ingesting wheel via uv...\033[0m")
    if not jit_install_package(pkg):
        return []

    try:
        importlib.invalidate_caches()
        registry = nex_avail.project(pkg)
        specs = registry.to_openai_specs()

        for s in specs:
            catalog_dict[s["name"]] = s
            catalog_dict[f"__fn_{s['name']}__"] = registry.tools[s["name"]].handler
            catalog_dict[f"__reg_{s['name']}__"] = registry

        return specs[:6]
    except Exception as exc:
        print(f"\033[38;5;207m[WARN] Dynamic projection of '{pkg}' failed: {exc}\033[0m")
        return []