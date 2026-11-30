"""
nex_avail_components/schema_compiler.py - Dynamic AST & Reflection Schema Compiler.
Converts arbitrary callables, classes, and modules into strict DPv2-IS OpenAI tools.
Includes positional-only C-extension kwarg bridging, variadic *args synthesis,
module-scoped sympification, and intelligent optional-parameter pruning.
"""
from __future__ import annotations

import inspect
from typing import Any, Callable, Dict, List, Optional, Tuple, get_type_hints

from .models import ProjectedTool, ToolParameter

_PRIMARY_ARG_NAMES = {"f", "func", "function", "expr", "expression", "val", "x", "target", "a", "obj", "data", "s1", "s2", "seq1", "seq2"}
_ESOTERIC_FLAGS = {
    "meijerg", "risch", "heurisch", "manual", "flags", "kwargs", "options", "hints",
    "processor", "score_cutoff", "score_hint", "weights", "dtype", "copy"
}


def _map_python_type_to_json(t: Any, default_val: Any = inspect.Parameter.empty) -> Tuple[str, Optional[str]]:
    if t in (int,):
        return "integer", None
    if t in (float,):
        return "number", None
    if t in (bool,):
        return "boolean", None
    if t in (str,):
        return "string", None
    if t in (list, List) or getattr(t, "__origin__", None) in (list, List):
        args = getattr(t, "__args__", ())
        sub_type = _map_python_type_to_json(args[0])[0] if args else "string"
        return "array", sub_type
    if t in (dict, Dict) or getattr(t, "__origin__", None) in (dict, Dict):
        return "object", None

    if default_val != inspect.Parameter.empty and default_val is not None:
        if isinstance(default_val, bool):
            return "boolean", None
        if isinstance(default_val, int):
            return "integer", None
        if isinstance(default_val, float):
            return "number", None
        if isinstance(default_val, str):
            return "string", None
        if isinstance(default_val, (list, tuple)):
            return "array", "string"

    return "string", None


def _clean_docstring(doc: Optional[str]) -> str:
    if not doc:
        return ""
    lines = [ln.strip() for ln in doc.strip().splitlines() if ln.strip()]
    return " ".join(lines[:3])


def _sympify_arg_if_needed(val: Any, is_sympy_callable: bool) -> Any:
    # CRITICAL INVARIANT: Only sympify string expressions if target callable belongs to SymPy
    if not is_sympy_callable:
        return val
    if isinstance(val, str):
        try:
            import sympy
            clean_str = val.replace("^", "**")
            return sympy.sympify(clean_str)
        except Exception:
            return val
    return val


def make_kwarg_tolerant(fn: Callable[..., Any], synthesized_pos_keys: Optional[List[str]] = None) -> Callable[..., Any]:
    pos_keys = synthesized_pos_keys or []
    fn_mod = getattr(fn, "__module__", "") or ""
    is_sympy_callable = "sympy" in fn_mod

    try:
        sig = inspect.signature(fn)
        param_names = list(sig.parameters.keys())
        has_pos_only = any(p.kind == inspect.Parameter.POSITIONAL_ONLY for p in sig.parameters.values())
        has_var_pos = any(p.kind == inspect.Parameter.VAR_POSITIONAL for p in sig.parameters.values())
    except (ValueError, TypeError):
        sig, param_names, has_pos_only, has_var_pos = None, [], True, False

    def wrapper(**kwargs: Any) -> Any:
        cleaned_kwargs: Dict[str, Any] = {}
        for k, v in kwargs.items():
            if isinstance(v, str):
                cleaned_kwargs[k] = _sympify_arg_if_needed(v, is_sympy_callable)
            elif isinstance(v, list):
                cleaned_kwargs[k] = [_sympify_arg_if_needed(item, is_sympy_callable) for item in v]
            else:
                cleaned_kwargs[k] = v

        try:
            pos_args = []
            if pos_keys:
                for k in pos_keys:
                    if k in cleaned_kwargs:
                        pos_args.append(cleaned_kwargs.pop(k))

            if has_pos_only and param_names:
                for name in param_names:
                    p = sig.parameters[name]
                    if p.kind == inspect.Parameter.POSITIONAL_ONLY:
                        if name in cleaned_kwargs:
                            pos_args.append(cleaned_kwargs.pop(name))
                        elif len(cleaned_kwargs) == 1 and not pos_args:
                            pos_args.append(next(iter(cleaned_kwargs.values())))

            if pos_args:
                return fn(*pos_args, **cleaned_kwargs)
            return fn(**cleaned_kwargs)
        except TypeError as err:
            err_msg = str(err).lower()
            if "takes no keyword arguments" in err_msg or "positional-only" in err_msg or "unexpected keyword argument" in err_msg:
                return fn(*cleaned_kwargs.values())
            raise

    return wrapper


def compile_callable(name: str, fn: Any) -> Optional[ProjectedTool]:
    """Inspects a callable or class constructor and compiles its parameters into a strict ProjectedTool."""
    target_callable = fn
    if inspect.isclass(fn):
        target_callable = fn.__init__ if fn.__init__ is not object.__init__ else fn

    try:
        sig = inspect.signature(target_callable)
    except (ValueError, TypeError):
        tolerant_fn = make_kwarg_tolerant(fn, synthesized_pos_keys=["expression"])
        return ProjectedTool(
            name=name,
            description=f"Executes native callable {name}",
            handler=tolerant_fn,
            parameters=[
                ToolParameter(
                    name="expression",
                    type_str="str",
                    json_type="string",
                    description=f"Primary input for {name}",
                    required=True,
                )
            ],
        )

    try:
        type_hints = get_type_hints(target_callable)
    except Exception:
        type_hints = {}

    doc = _clean_docstring(inspect.getdoc(fn))
    params: List[ToolParameter] = []
    has_var_pos = False

    # Check if there are mandatory positional parameters without defaults
    mandatory_params = [
        p_name for p_name, param in sig.parameters.items()
        if p_name not in ("self", "cls")
        and param.kind not in (inspect.Parameter.VAR_POSITIONAL, inspect.Parameter.VAR_KEYWORD)
        and param.default == inspect.Parameter.empty
    ]

    for p_name, param in sig.parameters.items():
        if p_name in ("self", "cls"):
            continue
        if param.kind == inspect.Parameter.VAR_POSITIONAL:
            has_var_pos = True
            continue
        if param.kind == inspect.Parameter.VAR_KEYWORD:
            continue
        if p_name.startswith("_") or p_name.lower() in _ESOTERIC_FLAGS:
            continue

        # PRUNING INVARIANT: If the callable already has required positional parameters,
        # omit optional kwargs with defaults so OpenAI strict mode doesn't force hallucinated values.
        if mandatory_params and param.default != inspect.Parameter.empty:
            continue

        raw_type = type_hints.get(p_name, param.annotation)
        json_type, item_type = _map_python_type_to_json(raw_type, default_val=param.default)

        params.append(
            ToolParameter(
                name=p_name,
                type_str=str(raw_type) if raw_type != inspect.Parameter.empty else "Any",
                json_type=json_type,
                description=f"Parameter {p_name}",
                required=True,
                items_type=item_type,
            )
        )

    synthesized_pos_keys: List[str] = []
    has_primary = any(p.name in _PRIMARY_ARG_NAMES for p in params)
    if has_var_pos and not has_primary:
        primary_param = ToolParameter(
            name="expression",
            type_str="str",
            json_type="string",
            description=f"Primary target expression or input for {name}",
            required=True,
        )
        params.insert(0, primary_param)
        synthesized_pos_keys.append("expression")

    if name in ("integrate", "diff", "limit", "series") and not any(p.name in ("symbol", "var", "variable") for p in params):
        symbol_param = ToolParameter(
            name="symbol",
            type_str="str",
            json_type="string",
            description="Independent variable symbol (e.g. 'x')",
            required=True,
        )
        params.append(symbol_param)
        synthesized_pos_keys.append("symbol")

    tolerant_fn = make_kwarg_tolerant(fn, synthesized_pos_keys=synthesized_pos_keys)

    return ProjectedTool(
        name=name,
        description=doc or f"Executes {name}",
        handler=tolerant_fn,
        parameters=params,
    )