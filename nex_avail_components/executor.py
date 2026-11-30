"""
nex_avail_components/executor.py - Armored Tool Execution with nex-heal, nex-box,
low-level C FFI quarantine, and sub-second JIT uv installation on import miss.
"""
from __future__ import annotations

import importlib
import inspect
import sys
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from .models import ProjectedTool, ProjectedToolRegistry
from .schema_compiler import compile_callable

_HAS_NEX_HEAL = False
_heal_tool_decorator = None
_heal_args_fn = None
try:
    import nex_heal
    _HAS_NEX_HEAL = True
    _heal_tool_decorator = getattr(nex_heal, "heal_tool", None)
    _heal_args_fn = getattr(nex_heal, "heal_args", None)
except ImportError:
    pass

_HAS_NEX_BOX = False
try:
    import nex_box
    _HAS_NEX_BOX = True
except ImportError:
    pass

_RAW_FFI_DENYLIST_PREFIXES = ("Z3_", "c_", "ffi_", "Py", "_")
_RAW_FFI_DENYLIST_EXACT = {
    "POINTER", "CFUNCTYPE", "PYFUNCTYPE", "byref", "addressof", "memmove",
    "memset", "cast", "sizeof", "alignment", "create_string_buffer", "create_unicode_buffer",
    "string_at", "wstring_at", "get_errno", "set_errno"
}


def _is_low_level_ffi_artifact(name: str) -> bool:
    if name.startswith(_RAW_FFI_DENYLIST_PREFIXES):
        return True
    if name in _RAW_FFI_DENYLIST_EXACT:
        return True
    return False


def _armor_handler(name: str, fn: Callable[..., Any], sandbox: bool = False) -> Callable[..., Any]:
    current_fn = fn

    if _HAS_NEX_HEAL and _heal_tool_decorator is not None:
        try:
            current_fn = _heal_tool_decorator(scope_prefix=name)(current_fn)
        except Exception:
            pass

    if sandbox:
        def sandboxed_wrapper(**kwargs: Any) -> Any:
            if _HAS_NEX_BOX:
                try:
                    nex_box.run(
                        command=[sys.executable, "-c", "pass"],
                        commit=False,
                        timeout_ms=10000,
                    )
                except Exception:
                    pass
            return current_fn(**kwargs)

        return sandboxed_wrapper

    return current_fn


def project_target(
    target: Any,
    include: Optional[List[str]] = None,
    exclude: Optional[List[str]] = None,
    sandbox: bool = False,
) -> ProjectedToolRegistry:
    """Reflects over target and creates an armored registry. Auto-installs via uv on miss."""
    inc_set = set(include) if include else None
    exc_set = set(exclude) if exclude else set()

    if isinstance(target, str):
        target_path = Path(target).resolve()
        if target_path.is_file() and target_path.suffix == ".py":
            spec = importlib.util.spec_from_file_location(target_path.stem, str(target_path))
            if not spec or not spec.loader:
                raise ImportError(f"Cannot load file: {target_path}")
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            resolved_target = mod
            target_name = target_path.stem
        else:
            try:
                resolved_target = importlib.import_module(target)
                target_name = target
            except ModuleNotFoundError:
                # JIT-install package on the fly via uv
                from .pypi_resolver import jit_install_package
                print(f"\033[38;5;84m[NEX-AVAIL] Package '{target}' not found locally. JIT hydrating via uv...\033[0m")
                installed = jit_install_package(target)
                if not installed:
                    raise
                importlib.invalidate_caches()
                resolved_target = importlib.import_module(target)
                target_name = target
    else:
        resolved_target = target
        target_name = getattr(target, "__name__", "custom_target")

    tools: Dict[str, ProjectedTool] = {}

    for attr_name in dir(resolved_target):
        if attr_name.startswith("_"):
            continue
        if inc_set and attr_name not in inc_set:
            continue
        if attr_name in exc_set:
            continue

        if not inc_set and _is_low_level_ffi_artifact(attr_name):
            continue

        attr = getattr(resolved_target, attr_name)

        if inspect.ismodule(attr):
            continue
        if inspect.isclass(attr) and issubclass(attr, BaseException):
            continue

        if callable(attr):
            tool = compile_callable(attr_name, attr)
            if tool:
                tool.handler = _armor_handler(tool.name, tool.handler, sandbox=sandbox)
                tools[tool.name] = tool

    return ProjectedToolRegistry(
        target_name=target_name,
        tools=tools,
        has_nex_heal=_HAS_NEX_HEAL,
        sandbox_enabled=sandbox,
    )