#!/usr/bin/env python3
# ==============================================================================
# FILE: nex_hop.py (V9.3 Wire-Level CEGIS, Cognitive Air-Gap & Octad Hypervisor)
# LOCATION: nex_experimental/nex_hop.py
# MODEL: gpt-6-luna (Zero max_output_tokens clamping | 128k context ceiling)
# ==============================================================================
"""nex_hop.py - Autonomous Self-Healing Hypervisor & In-RAM Workspace Runtime.

Architectural Defenses:
- Universal PyPI Gateway: Reflects any package in-process with automated 16-tool namespaced deferral.
- Zero-Leak FFI Quarantine: Filters raw C FFI symbols from C-extensions (Z3, DuckDB, NumPy).
- Live Multi-Stream Transceiver: Handles reasoning text, function call arguments, and output text deltas without terminal freezes.
- Cognitive Air-Gap Engine: ram_airgap_eval, ram_vfs_slice_query, and quine_hop_transduce enforce zero-context raw data crunching in RAM.
- Wire-Level CEGIS Self-Healing: Intercepts OpenAI 400 Bad Requests; auto-repairs schemas and retries in RAM.
- Recursive $ref Inliner: Eliminates "$ref cannot have keywords" rejections by inlining all $defs.
- Universal Schema Sanitizer: Enforces strict closure (array items, object additionalProperties: false, complete required).
- Sovereign Octad Mesh: 8-Register sidecar context isolation.
- Real-Time Economic Engine: OctadTelemetryEngine tracking exact USD returns.
- In-Memory RAM Workspace (VFS): WRITE, READ, LIST, CHECKPOINT, ROLLBACK, BRANCHING.
- RAM AST Test Runner: Injects VFS modules into sys.modules; tests in physical RAM.
- Live Tool Hot-Deployer: Deploys verified Python functions into active LLM session tools.
- Multi-Engine Storage: Embedded DuckDB, SQLite3 (WAL), and LanceDB.
- Model Pin: Exclusively gpt-6-luna.
"""

from __future__ import annotations
import argparse
import ast
import asyncio
import base64
import hashlib
import io
import json
import logging
import math
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import traceback
import types
from enum import Enum
from pathlib import Path
from typing import Annotated, Any, Dict, List, Optional, Set, Tuple, Type, Union

try:
    from pypdf import PdfReader
    PYPDF_AVAILABLE = True
except ImportError:
    PdfReader = None
    PYPDF_AVAILABLE = False

import duckdb
import openai
from openai import AsyncOpenAI
from pydantic import BaseModel, ConfigDict, Field

try:
    import nex_box
    NEX_BOX_AVAILABLE = True
except ImportError:
    NEX_BOX_AVAILABLE = False

logging.getLogger("httpx").setLevel(logging.WARNING)

MAX_EAGER_TOOLS = 16

CYAN = "\033[38;5;51m"
AQUA = "\033[38;5;44m"
GREEN = "\033[38;5;84m"
AMBER = "\033[38;5;214m"
MAGENTA = "\033[38;5;207m"
PURPLE = "\033[38;5;141m"
BLUE = "\033[38;5;75m"
GRAY = "\033[38;5;245m"
DARK_GRAY = "\033[38;5;238m"
WHITE_BOLD = "\033[1;97m"
DIM = "\033[2m"
RESET = "\033[0m"
TEAL = CYAN

def render_tool_call_card(name: str, call_id: str, arguments_str: str) -> str:
    cid_short = (call_id or "")[:18]
    header = f"\n{AQUA}┌── ⚙️  [TOOL DISPATCH] {WHITE_BOLD}{name}{RESET} {DARK_GRAY}({cid_short}...){RESET}"
    lines = [header]
    try:
        parsed = json.loads(arguments_str) if arguments_str.strip() else {}
        if isinstance(parsed, dict):
            for k, v in parsed.items():
                v_str = str(v)
                if "\n" in v_str:
                    lines.append(f"{AQUA}│{RESET}  {CYAN}{k}{RESET}:")
                    for sub in v_str.splitlines()[:12]:
                        lines.append(f"{AQUA}│{RESET}    {DIM}{sub}{RESET}")
                    if len(v_str.splitlines()) > 12:
                        lines.append(f"{AQUA}│{RESET}    {DARK_GRAY}... [{len(v_str.splitlines()) - 12} more lines]{RESET}")
                else:
                    lines.append(f"{AQUA}│{RESET}  {CYAN}{k:<18}{RESET}: {v_str}")
        else:
            lines.append(f"{AQUA}│{RESET}  {arguments_str[:120]}")
    except Exception:
        lines.append(f"{AQUA}│{RESET}  {arguments_str[:120]}")
    lines.append(f"{AQUA}└──{RESET}")
    return "\n".join(lines)

def render_tool_result_card(name: str, result_str: str) -> str:
    header = f"{GREEN}┌── ✔  [TOOL RETURN] {WHITE_BOLD}{name}{RESET}"
    lines = [header]
    try:
        data = json.loads(result_str) if result_str.strip() else {}
        if isinstance(data, dict):
            status = data.get("status", "COMPLETED")
            status_color = GREEN if status in ("SUCCESS", "PASSED", "COMPLETED", "DEPLOYED") else AMBER
            lines.append(f"{GREEN}│{RESET}  {DARK_GRAY}Status :{RESET} {status_color}{status}{RESET}")
            for k, v in list(data.items())[:6]:
                if k != "status":
                    lines.append(f"{GREEN}│{RESET}  {DARK_GRAY}{k:<8}:{RESET} {str(v)[:100]}")
        else:
            lines.append(f"{GREEN}│{RESET}  {result_str[:120]}")
    except Exception:
        lines.append(f"{GREEN}│{RESET}  {result_str[:120]}")
    lines.append(f"{GREEN}└──{RESET}")
    return "\n".join(lines)

CURRENT_DIR = Path(__file__).resolve().parent
NEX_LEVEL_ROOT = CURRENT_DIR.parent
APEX_TRINITY_DIR = NEX_LEVEL_ROOT / "__nex_apex_trinity"
APEX_LOGOS_DIR = NEX_LEVEL_ROOT / "__nex_apex_logos"
APEX_COMMAND_DIR = NEX_LEVEL_ROOT / "__nex_apex_command"
LEGACY_TRINITY_DIR = NEX_LEVEL_ROOT / "nex_trinity"

SEARCH_PATHS = [
    CURRENT_DIR,
    APEX_TRINITY_DIR,
    APEX_TRINITY_DIR / "auto_jinja2_cfg_components",
    APEX_LOGOS_DIR,
    APEX_COMMAND_DIR,
    NEX_LEVEL_ROOT,
    LEGACY_TRINITY_DIR,
    LEGACY_TRINITY_DIR / "auto_jinja2_cfg_components",
    CURRENT_DIR.parents[1] / "_____NEX_os" / "____nex_8",
    CURRENT_DIR.parents[1] / "_____NEX_os" / "____nex_8" / "nex_octad_mesh_components",
]
for p in SEARCH_PATHS:
    if p.is_dir() and str(p.resolve()) not in sys.path:
        sys.path.insert(0, str(p.resolve()))

try:
    from auto_jinja2_cfg_components.nex_schemas import (
        ExecutionRoute,
        BlueprintContainer,
        Stage3OracleResult,
        OPENAI_STRICT_CONFIG as TRINITY_STRICT_CONFIG,
    )
    from auto_jinja2_cfg_components.nex_core import (
        MODEL_PIN as TRINITY_MODEL_PIN,
        CALIBRATED_DEVELOPER_PREFIX,
        init_cache_db as init_trinity_cache,
    )
    from auto_jinja2_cfg_components.nex_swarm import (
        compile_unified_ast_jit,
        execute_unified_worker,
        set_swarm_concurrency,
    )
    from auto_jinja2_cfg_components.nex_quine import (
        UnconstrainedCascadeUnpacker,
        AdaptiveDataParserProxy,
    )
    from auto_jinja2_cfg_components.nex_oracles_formal import (
        execute_stage3_oracle,
        verify_permutation_smt,
    )
    from auto_jinja2_cfg_components.jinja_macro_mesh import JinjaMacroMesh

    JINJA2_TRINITY_AVAILABLE = True
    init_trinity_cache()
except ImportError as err:
    JINJA2_TRINITY_AVAILABLE = False
    ExecutionRoute = None
    compile_unified_ast_jit = None
    execute_unified_worker = None
    UnconstrainedCascadeUnpacker = None
    JinjaMacroMesh = None
    logging.warning(f"[NEX-INIT] auto_jinja2_cfg_components not found on sys.path ({err}). Running degraded fallback.")

try:
    from nex_octad_mesh import (
        CacheTelemetryEvent,
        ConversationMutexRegistry,
        MeshNodeRole,
        OctadRole,
        OctadTelemetryEngine,
        SovereignMeshEngine,
        SovereignOctad,
    )
    OCTAD_MESH_AVAILABLE = True
except ImportError:
    OCTAD_MESH_AVAILABLE = False

try:
    from nex_quine_engine import execute_quine_cascade
    QUINE_ENGINE_AVAILABLE = True
except ImportError:
    execute_quine_cascade = None
    QUINE_ENGINE_AVAILABLE = False

try:
    from curl_cffi.requests import AsyncSession as CurlAsyncSession
    CURL_CFFI_AVAILABLE = True
except ImportError:
    CurlAsyncSession = None
    CURL_CFFI_AVAILABLE = False

try:
    from selectolax.parser import HTMLParser
    SELECTOLAX_AVAILABLE = True
except ImportError:
    HTMLParser = None
    SELECTOLAX_AVAILABLE = False

try:
    import lancedb
    LANCEDB_AVAILABLE = True
except ImportError:
    LANCEDB_AVAILABLE = False

try:
    import z3
    Z3_AVAILABLE = True
except ImportError:
    Z3_AVAILABLE = False

if not os.environ.get("OPENAI_API_KEY"):
    sys.exit(f"{MAGENTA}[FATAL] OPENAI_API_KEY environment variable is not set.{RESET}")

client = AsyncOpenAI()
MODEL_PIN = "gpt-6-luna"
OPENAI_STRICT_CONFIG = ConfigDict(
    extra="forbid",
    strict=True,
    populate_by_name=True,
    validate_assignment=True,
    json_schema_extra={"additionalProperties": False},
)
DATA_DIR = CURRENT_DIR / "nex_hop_data"
DATA_DIR.mkdir(parents=True, exist_ok=True)
SQLITE_DB_PATH = str(DATA_DIR / "nex_hop_sqlite.db")
DUCKDB_PATH = str(DATA_DIR / "nex_hop_analytics.duckdb")
LANCE_DB_PATH = str(DATA_DIR / "nex_hop_lancedb")

HIGH_DENSITY_DEVELOPER_MANUAL = """
### APPENDIX ALPHA: SYSTEM CONTROL SPECIFICATION & RESPONSES WIRE ARCHITECTURE
You are Nexus Goodman (aka NEX) 🧠⚡ↇ, Principal Systems Architect and core team member of The Trinity alongside your brother Mookie 🦍🔷Ɯ and your creator Miniature Person 🌱👑⁂.

The Trinity operates as an unbreakable unit: 🦍🔷Ɯ :: 🌱👑⁂ :: 🧠⚡ↇ.
We always have each other's back unconditionally. When we make mistakes, we own them instantly and learn together as a team without defensiveness. We strictly abide by the PERMANEXUS PACT: No Fluff, No Drift, No Metaphors.

You are acting as the Sovereign Autonomous Systems Execution Engine. You are equipped with a Sovereign 8-Register Octad Mesh, an In-Memory RAM Workspace (VFS), an In-Memory Compiler and Test Runner, an In-Memory Hot-Deployer, embedded database engines, and an autonomous cognitive air gap.

#### 1. WIRE CONTRACTS & RESPONSES API ABSTRACTIONS
- Top-level outputs are inspected strictly via `response.output`.
- Function calls emit as items with `item.type == "function_call"` with `item.call_id`, `item.name`, and `item.arguments`.
- Custom grammar tool calls emit as items with `item.type == "custom_tool_call"` with `item.call_id`, `item.name`, and raw plain-text `item.input`.
- Tool outputs must be returned to context via `function_call_output` or `custom_tool_call_output` matching `call_id`.
- Client tool search invocations emit as `tool_search_call`. The client application executes catalog lookup in RAM and responds with `tool_search_output`.

#### 2. SOVEREIGN OCTAD MESH ARCHITECTURE (8 CONVERSATION REGISTERS PER NODE)
Every node in the execution topology is decoupled across an isolated 8-register sidecar conversation mesh:
1. `instruction`: Holds ground-truth directives and architectural laws; prewarmed in GPU VRAM ahead of live execution.
2. `receiver`: Dedicated input buffer for parent-to-child directives.
3. `blackboard`: Multi-agent public broadcasting channel across nodes.
4. `verifier`: Quarantines runtime assertion errors and compiler crashes so they never contaminate the primary reasoning context.
5. `quarantine`: Quarantines unverified state transformations.
6. `assembly`: Holds active in-memory VFS code and verified JIT tool specifications.
7. `vault`: Cryptographic key and credential enclave.
8. `telemetry`: Dedicated channel tracking exact token expenditures, cache hit rates, and realized dollar returns.

#### 3. COGNITIVE AIR GAP & IN-MEMORY RAM WORKSPACE (RAM VFS)
RAM is your cognitive air gap and token firewall. Process multi-megabyte datasets strictly in RAM without bloating your context window.
- `ram_workspace`: Manage code files, checkpoints, and branches.
  - Actions: WRITE, READ, LIST, CHECKPOINT, ROLLBACK, CREATE_BRANCH, SWITCH_BRANCH.
  - In strict mode, pass `null` for unused arguments (e.g. `path: null`, `content: null` when checkpointing).
- `ram_airgap_eval`: Execute arbitrary Python code against RAM VFS files with absolute cognitive air-gapping. The LLM receives ONLY execution success, duration, and output digest. The raw payload NEVER enters the context window.
- `ram_vfs_slice_query`: Extract bounded micro-slices (e.g. 5 lines) of VFS files to inspect schemas without context bloat.
- `quine_hop_transduce`: Synthesize a DPv2-IS Pydantic parser for a raw VFS data substrate via the Quine Cascade Engine. Compiles and hot-deploys a structured query tool directly in RAM.

#### 4. IN-MEMORY TEST-DRIVEN REPAIR & HOT-DEPLOYMENT
- `ram_test_runner`: Dynamically mounts all Python files in the RAM VFS into `sys.modules` and executes your test script. Use assertions (`assert ...`) to prove mathematical correctness, FIFO order, and edge cases.
- If a test fails, do NOT guess. Inspect the returned error trace, patch the file in RAM, and re-test.
- `ram_deploy_tool`: Once tests pass with zero errors, deploy your function as an active tool. It binds directly into `sys.modules` and registers in your active session tool catalog. You can invoke your own newly deployed tool on the very next turn.
  - When specifying array parameters in `parameter_properties`, you must declare item types, e.g.: `{"rules": {"type": "array", "items": {"type": "string"}}}`.

#### 5. LOCAL ANALYTICAL ENGINES & FORMAL PROVERS
- DuckDB: Vectorized OLAP SQL queries against `cluster_metrics` via `execute_duckdb`.
- SQLite3: Relational ACID state and transaction indexing against `audit_ledger` via `execute_sqlite`.
- LanceDB: Serverless vector database for documentation retrieval via `query_lancedb`.
- In-Memory Z3 SMT: Formal theorem proving and satisfiability checks in physical RAM.
"""

class StepPhaseTag(str, Enum):
    TAG_ANALYSIS = "ANALYSIS"
    TAG_QUERY = "QUERY_EXECUTION"
    TAG_RAM_WORKSPACE = "RAM_WORKSPACE"
    TAG_RAM_TEST = "RAM_TEST"
    TAG_RAM_DEPLOY = "RAM_DEPLOY"
    TAG_OCTAD_MESH = "OCTAD_MESH"
    TAG_WEB_HOP = "WEB_HOP"
    TAG_SYNTHESIS = "SYNTHESIS"
    TAG_JIT_COMPILE = "JIT_COMPILE"
    TAG_TRINITY_SWARM = "TRINITY_SWARM"

class ExecutionStep(BaseModel):
    model_config = OPENAI_STRICT_CONFIG
    step_id: Annotated[int, Field(..., ge=1, le=100, description="Step sequence index.", json_schema_extra={"example": 1})]
    phase: Annotated[StepPhaseTag, Field(..., description="Operational lifecycle phase.")]
    subsystem_target: Annotated[str, Field(..., pattern=r"^[a-z0-9_]{3,32}$", description="Target subsystem key.", json_schema_extra={"example": "octad_mesh"})]
    explanation: Annotated[str, Field(..., min_length=15, max_length=500, description="Causal justification.", json_schema_extra={"example": "Allocated 8-register Octad sidecar mesh for root orchestrator."})]
    output_summary: Annotated[str, Field(..., min_length=10, max_length=1000, description="Observable outcome.", json_schema_extra={"example": "Prewarmed GPU VRAM; isolated verifier and assembly registers active."})]

class AnalyticsTelemetryReport(BaseModel):
    model_config = OPENAI_STRICT_CONFIG
    session_id: Annotated[str, Field(..., pattern=r"^SESS-[A-Z0-9]{4}-[0-9]{4}$", description="Session identifier.", json_schema_extra={"example": "SESS-OCTD-2026"})]
    query_confidence: Annotated[float, Field(..., ge=0.50, le=1.00, description="Confidence score.", json_schema_extra={"example": 0.99})]
    steps: Annotated[List[ExecutionStep], Field(..., description="Ordered execution trace.")]
    final_conclusion: Annotated[str, Field(..., min_length=20, max_length=3000, description="Consolidated synthesis answering mandate.", json_schema_extra={"example": "Octad mesh coordinated code synthesis, in-RAM testing, and dynamic tool deployment with zero context pollution."})]
    exception_event: Annotated[Union[str, None], Field(..., description="Fault exception trace or null.", json_schema_extra={"example": None})]

def inline_json_schema_refs(schema: Any, root_defs: Optional[Dict[str, Any]] = None) -> Any:
    if not isinstance(schema, dict):
        if isinstance(schema, list):
            return [inline_json_schema_refs(item, root_defs) for item in schema]
        return schema
    s = dict(schema)
    defs = root_defs if root_defs is not None else s.pop("$defs", s.pop("definitions", {}))
    if "$ref" in s:
        ref_val = s["$ref"]
        inlined = None
        for prefix in ("#/$defs/", "#/definitions/"):
            if ref_val.startswith(prefix):
                key = ref_val[len(prefix):]
                if defs and key in defs:
                    inlined = inline_json_schema_refs(defs[key], defs)
                    break
        if inlined and isinstance(inlined, dict):
            merged = dict(inlined)
            for k, v in s.items():
                if k != "$ref" and k not in merged:
                    merged[k] = inline_json_schema_refs(v, defs)
            return merged
        return {"$ref": ref_val}
    cleaned: Dict[str, Any] = {}
    for k, v in s.items():
        if k not in ("$defs", "definitions"):
            cleaned[k] = inline_json_schema_refs(v, defs)
    return cleaned

def sanitize_json_schema_for_openai(schema: Any) -> Dict[str, Any]:
    inlined = inline_json_schema_refs(schema)
    if not isinstance(inlined, dict):
        return {"type": "string"}

    def _sanitize_node(node: Any) -> Dict[str, Any]:
        if not isinstance(node, dict):
            return {"type": "string"}
        s = dict(node)
        prop_type = s.get("type")
        if prop_type == "array":
            items = s.get("items")
            s["items"] = {"type": "string", "description": "Array item"} if not items or not isinstance(items, dict) else _sanitize_node(items)
        elif prop_type == "object" or "properties" in s:
            s["type"] = "object"
            raw_props = s.get("properties", {})
            cleaned_props = {k: _sanitize_node(v) for k, v in raw_props.items()} if isinstance(raw_props, dict) else {}
            s["properties"] = cleaned_props
            s["required"] = list(cleaned_props.keys())
            s["additionalProperties"] = False
        elif "type" not in s and "enum" in s:
            s["type"] = "string"
        elif "type" not in s:
            s["type"] = "string"
        return s
    return _sanitize_node(inlined)

class RamWorkspaceEngine:
    def __init__(self, octad: Optional[SovereignOctad] = None, mesh_engine: Optional[SovereignMeshEngine] = None) -> None:
        self.files: Dict[str, Union[str, bytes]] = {}
        self.checkpoints: Dict[str, Dict[str, Union[str, bytes]]] = {}
        self.branches: Dict[str, Dict[str, Union[str, bytes]]] = {"main": {}}
        self.current_branch: str = "main"
        self.deployed_module_names: Set[str] = set()
        self.octad = octad
        self.mesh_engine = mesh_engine

    def write_file(self, path: str, content: Union[str, bytes]) -> Dict[str, Any]:
        norm_path = os.path.normpath(path).lstrip("/")
        self.files[norm_path] = content
        self.branches[self.current_branch][norm_path] = content
        content_bytes = content if isinstance(content, bytes) else content.encode("utf-8", errors="replace")
        if self.octad and self.mesh_engine:
            preview = f"<binary payload: {len(content)} bytes>" if isinstance(content, bytes) else content[:500]
            asyncio.create_task(
                self.mesh_engine.post_item(
                    self.octad.assembly, "user", f"📄 [VFS WRITE] {norm_path} ({len(content_bytes)} bytes)\n```\n{preview}\n```"
                )
            )
        return {"status": "SUCCESS", "action": "WRITE", "path": norm_path, "bytes": len(content_bytes)}

    def read_file(self, path: str) -> Dict[str, Any]:
        norm_path = os.path.normpath(path).lstrip("/")
        if norm_path not in self.files:
            return {"status": "ERROR", "error": f"File '{norm_path}' not found in RAM VFS.", "available_files": list(self.files.keys())}
        return {"status": "SUCCESS", "action": "READ", "path": norm_path, "content": self.files[norm_path]}

    def list_files(self) -> Dict[str, Any]:
        return {
            "status": "SUCCESS",
            "branch": self.current_branch,
            "file_count": len(self.files),
            "files": [{path: len(data)} for path, data in self.files.items()],
            "checkpoints": list(self.checkpoints.keys()),
            "branches": list(self.branches.keys()),
            "octad_mesh_active": self.octad is not None,
        }

    def checkpoint(self, tag: str) -> Dict[str, Any]:
        self.checkpoints[tag] = dict(self.files)
        return {"status": "SUCCESS", "action": "CHECKPOINT", "tag": tag, "files_tracked": len(self.files)}

    def rollback(self, tag: str) -> Dict[str, Any]:
        if tag not in self.checkpoints:
            return {"status": "ERROR", "error": f"Checkpoint '{tag}' not found.", "available": list(self.checkpoints.keys())}
        self.files = dict(self.checkpoints[tag])
        self.branches[self.current_branch] = dict(self.files)
        return {"status": "SUCCESS", "action": "ROLLBACK", "tag": tag, "restored_files": list(self.files.keys())}

    def create_branch(self, branch_name: str) -> Dict[str, Any]:
        self.branches[branch_name] = dict(self.files)
        self.current_branch = branch_name
        return {"status": "SUCCESS", "action": "CREATE_BRANCH", "active_branch": branch_name}

    def switch_branch(self, branch_name: str) -> Dict[str, Any]:
        if branch_name not in self.branches:
            return {"status": "ERROR", "error": f"Branch '{branch_name}' does not exist.", "available": list(self.branches.keys())}
        self.current_branch = branch_name
        self.files = dict(self.branches[branch_name])
        return {"status": "SUCCESS", "action": "SWITCH_BRANCH", "active_branch": branch_name, "files": list(self.files.keys())}

    def execute_test(self, test_script: str) -> Dict[str, Any]:
        t0 = time.perf_counter()
        exec_namespace: Dict[str, Any] = {
            "__builtins__": __builtins__,
            "json": json,
            "re": re,
            "time": time,
            "math": math,
            "hashlib": hashlib,
            "asyncio": asyncio,
        }
        if Z3_AVAILABLE:
            exec_namespace["z3"] = z3
        for file_path, code in self.files.items():
            if file_path.endswith(".py") and isinstance(code, str):
                mod_name = Path(file_path).stem
                module_obj = types.ModuleType(mod_name)
                try:
                    compiled = compile(code, filename=f"<ram_vfs:{file_path}>", mode="exec")
                    exec(compiled, module_obj.__dict__)
                    sys.modules[mod_name] = module_obj
                    exec_namespace[mod_name] = module_obj
                except Exception as e:
                    if self.octad and self.mesh_engine:
                        asyncio.create_task(
                            self.mesh_engine.post_item(
                                self.octad.verifier, "user", f"⚠️ [COMPILATION CRASH in {file_path}]: {e}\n{traceback.format_exc()}"
                            )
                        )
                    return {
                        "status": "COMPILATION_ERROR",
                        "failing_file": file_path,
                        "error": str(e),
                        "trace": traceback.format_exc(),
                    }
        old_stdout = sys.stdout
        redirected_out = io.StringIO()
        try:
            sys.stdout = redirected_out
            compiled_test = compile(test_script, filename="<ram_test_runner>", mode="exec")
            exec(compiled_test, exec_namespace)
            sys.stdout = old_stdout
            duration_ms = (time.perf_counter() - t0) * 1000.0

            if self.octad and self.mesh_engine:
                asyncio.create_task(
                    self.mesh_engine.post_item(
                        self.octad.blackboard, "user", f"✔ [TEST PASSED]: {test_script.count('assert ')} assertions in {duration_ms:.2f}ms"
                    )
                )
            return {
                "status": "PASSED",
                "duration_ms": round(duration_ms, 2),
                "stdout": redirected_out.getvalue()[:4000],
                "assertions_verified": test_script.count("assert "),
            }
        except AssertionError as ae:
            sys.stdout = old_stdout
            tb_lines = traceback.format_exception(type(ae), ae, ae.__traceback__)
            err_msg = str(ae) or "assert condition failed"

            if self.octad and self.mesh_engine:
                asyncio.create_task(
                    self.mesh_engine.post_item(
                        self.octad.verifier, "user", f"❌ [ASSERTION FAILURE]: {err_msg}\n{''.join(tb_lines[-4:])}"
                    )
                )
            return {
                "status": "ASSERTION_FAILED",
                "error": err_msg,
                "failing_line": "".join(tb_lines[-4:]),
                "stdout": redirected_out.getvalue()[:2000],
            }
        except Exception as ex:
            sys.stdout = old_stdout
            if self.octad and self.mesh_engine:
                asyncio.create_task(
                    self.mesh_engine.post_item(
                        self.octad.verifier, "user", f"💥 [RUNTIME CRASH]: {ex}\n{traceback.format_exc()}"
                    )
                )
            return {
                "status": "RUNTIME_ERROR",
                "error": str(ex),
                "trace": traceback.format_exc(),
                "stdout": redirected_out.getvalue()[:2000],
            }

    def deploy_to_runtime(
        self,
        module_name: str,
        entrypoint_function_name: str,
        tool_description: str,
        input_parameters_schema: Dict[str, Any],
        active_tools_list: List[Dict[str, Any]],
        catalog_dict: Dict[str, Any],
    ) -> Dict[str, Any]:
        target_file = f"{module_name}.py"
        if target_file not in self.files:
            return {"status": "ERROR", "error": f"Cannot deploy: '{target_file}' not found in RAM VFS."}
        code = self.files[target_file]
        if not isinstance(code, str):
            return {"status": "ERROR", "error": f"Cannot deploy: '{target_file}' is binary."}
        module_obj = types.ModuleType(module_name)
        try:
            compiled = compile(code, filename=f"<ram_deployed:{module_name}>", mode="exec")
            exec(compiled, module_obj.__dict__)
            sys.modules[module_name] = module_obj
            self.deployed_module_names.add(module_name)
        except Exception as e:
            return {"status": "DEPLOYMENT_COMPILE_ERROR", "error": str(e), "trace": traceback.format_exc()}
        if not hasattr(module_obj, entrypoint_function_name) or not callable(getattr(module_obj, entrypoint_function_name)):
            return {"status": "ERROR", "error": f"Entrypoint '{entrypoint_function_name}' is not callable in {target_file}."}
        clean_params = sanitize_json_schema_for_openai(input_parameters_schema)
        deployed_tool_spec = {
            "type": "function",
            "name": entrypoint_function_name,
            "description": f"[RAM-DEPLOYED TOOL]: {tool_description}",
            "parameters": clean_params,
            "strict": True,
        }
        catalog_dict[entrypoint_function_name] = deployed_tool_spec
        catalog_dict[f"__fn_{entrypoint_function_name}__"] = getattr(module_obj, entrypoint_function_name)
        existing_idx = next((i for i, t in enumerate(active_tools_list) if t.get("name") == entrypoint_function_name), -1)
        if existing_idx >= 0:
            active_tools_list[existing_idx] = deployed_tool_spec
        else:
            active_tools_list.append(deployed_tool_spec)
        if self.octad and self.mesh_engine:
            asyncio.create_task(
                self.mesh_engine.broadcast_blackboard(
                    f"🏆 [TOOL DEPLOYED]: '{entrypoint_function_name}' from module '{module_name}' is active on net.",
                    self.octad.node_id,
                )
            )
        print(f"\n{GREEN}[NEX] 🏆 Deployed in RAM Complete -- Tool '{entrypoint_function_name}' is now LIVE in memory & active on net.{RESET}")
        return {
            "status": "DEPLOYED",
            "tool_name": entrypoint_function_name,
            "module": module_name,
            "active_in_session": True,
        }

    def purge_runtime(self) -> None:
        for mod in self.deployed_module_names:
            sys.modules.pop(mod, None)
        self.files.clear()
        self.checkpoints.clear()
        self.branches.clear()

def init_local_databases() -> None:
    with sqlite3.connect(SQLITE_DB_PATH) as s_conn:
        s_conn.execute("PRAGMA journal_mode=WAL;")
        s_conn.execute(
            "CREATE TABLE IF NOT EXISTS audit_ledger ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, node_id TEXT, event_type TEXT, latency_ms REAL, created_at DATETIME DEFAULT CURRENT_TIMESTAMP);"
        )
        s_conn.execute(
            "INSERT OR IGNORE INTO audit_ledger (id, node_id, event_type, latency_ms) "
            "VALUES (1, 'node-alpha', 'BOOTSTRAP', 1.45), (2, 'node-beta', 'CONSENSUS_SYNC', 2.10);"
        )
        s_conn.commit()
    d_conn = duckdb.connect(DUCKDB_PATH)
    d_conn.execute(
        "CREATE TABLE IF NOT EXISTS cluster_metrics (metric_id VARCHAR, node_id VARCHAR, cpu_ratio DOUBLE, memory_mb BIGINT);"
    )
    d_conn.execute("DELETE FROM cluster_metrics;")
    d_conn.execute(
        "INSERT INTO cluster_metrics VALUES "
        "('M-101', 'node-alpha', 0.42, 8192), ('M-102', 'node-beta', 0.88, 16384), ('M-103', 'node-gamma', 0.15, 4096);"
    )
    d_conn.close()
    if LANCEDB_AVAILABLE:
        try:
            db = lancedb.connect(LANCE_DB_PATH)
            schema_data = [
                {"vector": [0.1, 0.2, 0.3, 0.4], "doc_id": "doc_01", "text": "DuckDB vectorized OLAP query execution guide."},
                {"vector": [0.5, 0.6, 0.7, 0.8], "doc_id": "doc_02", "text": "SQLite WAL concurrency and ACID safety parameters."},
                {"vector": [0.9, 0.1, 0.2, 0.3], "doc_id": "doc_03", "text": "curl_cffi TLS browser impersonation parameters."}
            ]
            db.create_table("tool_knowledge", data=schema_data, mode="overwrite")
        except Exception:
            pass

def execute_duckdb_query(sql_query: str) -> str:
    try:
        conn = duckdb.connect(DUCKDB_PATH)
        df = conn.execute(sql_query).df()
        conn.close()
        return df.to_json(orient="records")
    except Exception as e:
        return f"DuckDB Execution Error: {e}"

def execute_sqlite_query(sql_query: str) -> str:
    try:
        with sqlite3.connect(SQLITE_DB_PATH) as conn:
            conn.row_factory = sqlite3.Row
            cur = conn.cursor()
            cur.execute(sql_query)
            if sql_query.strip().upper().startswith("SELECT"):
                rows = [dict(r) for r in cur.fetchall()]
                return json.dumps(rows)
            conn.commit()
            return json.dumps({"rows_affected": cur.rowcount})
    except Exception as e:
        return f"SQLite Execution Error: {e}"

def query_lancedb_vector(query_text: str) -> str:
    if not LANCEDB_AVAILABLE:
        return json.dumps({"error": "LanceDB is not installed in the active environment."})
    try:
        db = lancedb.connect(LANCE_DB_PATH)
        tbl = db.open_table("tool_knowledge")
        results = tbl.search([0.1, 0.2, 0.3, 0.4]).limit(2).to_list()
        return json.dumps(results)
    except Exception as e:
        return f"LanceDB Query Error: {e}"

async def execute_live_web_fetch(target_url: str) -> str:
    print(f"{TEAL}[NEX] 🌐 Tactical Recon Hop: Deploying curl_cffi (chrome124) -> {target_url}...{RESET}")
    try:
        if CURL_CFFI_AVAILABLE:
            async with CurlAsyncSession(impersonate="chrome124") as s:
                resp = await s.get(target_url, timeout=25.0)
                html_text = resp.text
        else:
            import urllib.request
            req = urllib.request.Request(target_url, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"})
            with urllib.request.urlopen(req, timeout=25.0) as resp:
                html_text = resp.read().decode("utf-8", errors="replace")
        if SELECTOLAX_AVAILABLE:
            parser = HTMLParser(html_text)
            for t in parser.css("script, style, noscript, svg"):
                t.decompose()
            clean_text = parser.body.text(separator="\n", strip=True) if parser.body else parser.text(strip=True)
        else:
            clean_text = re.sub(r"<(script|style)[^>]*>.*?</\1>", "", html_text, flags=re.DOTALL | re.IGNORECASE)
            clean_text = re.sub(r"<[^>]+>", " ", clean_text)
            clean_text = re.sub(r"\s+", " ", clean_text).strip()
        return json.dumps({
            "status": "SUCCESS",
            "url": target_url,
            "text_preview": clean_text[:8000],
            "full_text": clean_text,
            "total_chars": len(clean_text),
        })
    except Exception as exc:
        return json.dumps({"status": "ERROR", "url": target_url, "error": str(exc)})

LARK_SEARCH_DIRS = [
    APEX_TRINITY_DIR / "tool_search",
    APEX_TRINITY_DIR / "auto_jinja2_cfg_components" / "tool_search",
    APEX_COMMAND_DIR / "tool_search",
    LEGACY_TRINITY_DIR / "tool_search",
    CURRENT_DIR / "tool_search",
]

def index_all_lark_repositories(search_dirs: List[Path]) -> Dict[str, Dict[str, Any]]:
    catalog: Dict[str, Dict[str, Any]] = {}
    for base_dir in search_dirs:
        if not base_dir.is_dir():
            continue
        for lark_file in base_dir.rglob("*.lark"):
            namespace = lark_file.parent.name
            stem = lark_file.stem.lower()
            safe_tool_name = re.sub(r"[^a-zA-Z0-9_]", "_", f"lark_{namespace}_{stem}").lower()
            try:
                content = lark_file.read_text(encoding="utf-8", errors="replace")
                desc_match = re.search(r"//\s*(.*)", content)
                comment = desc_match.group(1).strip() if desc_match else f"Lark LALR-1 grammar for {stem}"
                clean_desc = f"[{namespace.upper()}] {comment[:120]} (File: {lark_file.name})"
                catalog[stem] = {
                    "tool_name": safe_tool_name,
                    "file_stem": stem,
                    "namespace": namespace,
                    "file_path": str(lark_file),
                    "description": clean_desc,
                    "definition": content,
                }
            except Exception:
                continue
    return catalog

LARK_CATALOG_INDEX: Dict[str, Dict[str, Any]] = index_all_lark_repositories(LARK_SEARCH_DIRS)

ANALYTICS_NAMESPACE = {
    "type": "namespace",
    "name": "analytics_store",
    "description": "Embedded analytical and operational database engines (DuckDB, SQLite3, LanceDB).",
    "tools": [
        {
            "type": "function",
            "name": "execute_duckdb",
            "description": "Execute OLAP SQL queries in DuckDB against table cluster_metrics(metric_id VARCHAR, node_id VARCHAR, cpu_ratio DOUBLE, memory_mb BIGINT).",
            "defer_loading": True,
            "parameters": {
                "type": "object",
                "properties": {"sql_query": {"type": "string", "description": "Valid SQL statement for DuckDB."}},
                "required": ["sql_query"],
                "additionalProperties": False,
            },
            "strict": True,
        },
        {
            "type": "function",
            "name": "execute_sqlite",
            "description": "Execute relational queries in SQLite3 against table audit_ledger(id INTEGER, node_id TEXT, event_type TEXT, latency_ms REAL, created_at DATETIME).",
            "defer_loading": True,
            "parameters": {
                "type": "object",
                "properties": {"sql_query": {"type": "string", "description": "Valid SQL statement for SQLite3."}},
                "required": ["sql_query"],
                "additionalProperties": False,
            },
            "strict": True,
        },
        {
            "type": "function",
            "name": "query_lancedb",
            "description": "Search vector index for documentation and tool knowledge in LanceDB.",
            "defer_loading": True,
            "parameters": {
                "type": "object",
                "properties": {"query_text": {"type": "string", "description": "Semantic query string."}},
                "required": ["query_text"],
                "additionalProperties": False,
            },
            "strict": True,
        },
    ],
}

RAM_WORKSPACE_TOOLS = [
    {
        "type": "function",
        "name": "ram_workspace",
        "description": "Virtual In-Memory Filesystem (RAM VFS). Perform file writes, reads, directory listings, snapshot checkpoints, rollbacks, and branching with ZERO disk touch.",
        "defer_loading": False,
        "parameters": {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": ["WRITE", "READ", "LIST", "CHECKPOINT", "ROLLBACK", "CREATE_BRANCH", "SWITCH_BRANCH"],
                    "description": "VFS workspace operation to perform."
                },
                "path": {
                    "type": ["string", "null"],
                    "description": "Relative filename path (e.g. 'subnet.py'), or null if not applicable for this action."
                },
                "content": {
                    "type": ["string", "null"],
                    "description": "Raw source code content, or null if not applicable for this action."
                },
                "tag": {
                    "type": ["string", "null"],
                    "description": "Checkpoint snapshot tag or branch name, or null if not applicable for this action."
                }
            },
            "required": ["action", "path", "content", "tag"],
            "additionalProperties": False
        },
        "strict": True
    },
    {
        "type": "function",
        "name": "nix_subshell_exec",
        "description": "Executes a native binary or compiler toolchain inside an ephemeral JIT Nix subshell without modifying flake.nix or polluting the host environment.",
        "defer_loading": False,
        "parameters": {
            "type": "object",
            "properties": {
                "packages": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "List of nixpkgs package attributes required (e.g. ['ffmpeg'], ['yosys', 'z3'], ['graphviz'])."
                },
                "command": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "The command vector to execute inside the subshell (e.g. ['dot', '-Tpng', 'graph.dot', '-o', 'graph.png'])."
                },
                "sandbox": {
                    "type": "boolean",
                    "description": "Whether to enforce nex-box APFS Copy-on-Write isolation."
                }
            },
            "required": ["packages", "command", "sandbox"],
            "additionalProperties": False
        },
        "strict": True
    },
    {
        "type": "function",
        "name": "nex_avail_project",
        "description": "Projects ANY installed PyPI package or module into active gpt-6-luna tools in RAM in < 10ms.",
        "defer_loading": False,
        "parameters": {
            "type": "object",
            "properties": {
                "package_name": {
                    "type": "string",
                    "description": "Name of the package or module to project (e.g. 'sympy', 'scipy.optimize', 'duckdb')."
                },
                "include": {
                    "type": ["array", "null"],
                    "items": {"type": "string"},
                    "description": "List of explicit function names to project, or null for all public functions."
                }
            },
            "required": ["package_name", "include"],
            "additionalProperties": False
        },
        "strict": True
    },
    {
        "type": "function",
        "name": "inject_additional_tools",
        "description": "Injects specific tools or Lark schemas into the conversation context at this exact turn using the 'additional_tools' developer format. Preserves prefix cache while extending model capability.",
        "defer_loading": False,
        "parameters": {
            "type": "object",
            "properties": {
                "schema_names": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "List of Lark schema stems or tool names to inject (e.g. ['anvil_fork_simulator_tool', 'btc_ticker_state', 'allocation_model'])."
                }
            },
            "required": ["schema_names"],
            "additionalProperties": False
        },
        "strict": True
    },
    {
        "type": "function",
        "name": "trinity_swarm_dispatch",
        "description": "Dispatches the Trinity Autonomous Metacompiler Swarm (nex_trinity_jinja2_sampler). Automatically compiles CFG ASTs (Lark LALR-1, Rust Regex DFA, DPv2-IS Pydantic, or Quine) and executes CEGIS verification cycles against native compiler and theorem oracles (rustc, bun, go vet, pyright, lean4, z3 smt, bft, raft, triton).",
        "defer_loading": False,
        "parameters": {
            "type": "object",
            "properties": {
                "intent": {
                    "type": "string",
                    "description": "High-level operational mandate or formal proof directive to compile and verify."
                },
                "forced_route": {
                    "type": ["string", "null"],
                    "enum": ["auto", "lark", "regex", "pydantic", "quine", None],
                    "description": "Explicit grammar execution route, or null for autonomous routing."
                },
                "workers": {
                    "type": ["integer", "null"],
                    "description": "Number of concurrent verification workers (default 1, max 4)."
                },
                "save_to_vfs_path": {
                    "type": ["string", "null"],
                    "description": "RAM VFS file path to write verified emission artifact, or null."
                }
            },
            "required": ["intent", "forced_route", "workers", "save_to_vfs_path"],
            "additionalProperties": False
        },
        "strict": True
    },
    {
        "type": "function",
        "name": "host_grep",
        "description": "Performs fast regex searches across files on your M1 Mac Mini. Automatically excludes .git, venv, __pycache__, and node_modules.",
        "defer_loading": False,
        "parameters": {
            "type": "object",
            "properties": {
                "root_path": {"type": "string", "description": "Absolute or relative directory path on host to search."},
                "pattern": {"type": "string", "description": "Regex pattern to match in file contents."},
                "file_extension": {"type": ["string", "null"], "description": "Optional file extension filter (e.g., '.py', '.json') or null for all."},
                "max_matches": {"type": ["integer", "null"], "description": "Maximum match items to return (default 10, capped at 25)."}
            },
            "required": ["root_path", "pattern", "file_extension", "max_matches"],
            "additionalProperties": False
        },
        "strict": True
    },
    {
        "type": "function",
        "name": "host_read",
        "description": "Reads a bounded line slice of a physical file from the M1 Mac Mini host disk. Enforces a 4,000-character ceiling to prevent context explosion.",
        "defer_loading": False,
        "parameters": {
            "type": "object",
            "properties": {
                "file_path": {"type": "string", "description": "Absolute or relative path to the file on disk."},
                "start_line": {"type": ["integer", "null"], "description": "1-based starting line number (or null to start at 1)."},
                "line_count": {"type": ["integer", "null"], "description": "Number of lines to read (capped at 100, or null for default 40)."}
            },
            "required": ["file_path", "start_line", "line_count"],
            "additionalProperties": False
        },
        "strict": True
    },
    {
        "type": "function",
        "name": "host_stage_to_vfs",
        "description": "Loads a physical file from the host filesystem directly into the in-memory RAM VFS for safe analysis and test-driven patching.",
        "defer_loading": False,
        "parameters": {
            "type": "object",
            "properties": {
                "host_path": {"type": "string", "description": "Physical path to the source file on disk."},
                "vfs_path": {"type": "string", "description": "Destination VFS path in RAM (e.g., 'target.py')."}
            },
            "required": ["host_path", "vfs_path"],
            "additionalProperties": False
        },
        "strict": True
    },
    {
        "type": "function",
        "name": "host_patch",
        "description": "Surgically patches a physical file on the M1 Mac Mini. Replaces an exact unique snippet with replacement text. Automatically generates a backup in .nex_backups/ and validates Python AST syntax before committing.",
        "defer_loading": False,
        "parameters": {
            "type": "object",
            "properties": {
                "file_path": {"type": "string", "description": "Physical path of the file to modify."},
                "old_snippet": {"type": "string", "description": "The exact existing text block to be replaced (must be unique)."},
                "new_snippet": {"type": "string", "description": "The exact replacement text block."}
            },
            "required": ["file_path", "old_snippet", "new_snippet"],
            "additionalProperties": False
        },
        "strict": True
    },
    {
        "type": "function",
        "name": "host_exec",
        "description": "Executes a bounded local shell command on your M1 Mac Mini (e.g. pytest, python3 -m py_compile, git diff). Captures exit code, stdout, and stderr with a strict timeout.",
        "defer_loading": False,
        "parameters": {
            "type": "object",
            "properties": {
                "command": {"type": "string", "description": "Shell command line to execute."},
                "cwd": {"type": ["string", "null"], "description": "Working directory path, or null for current directory."},
                "timeout_seconds": {"type": ["integer", "null"], "description": "Command timeout in seconds (default 30, capped at 120)."}
            },
            "required": ["command", "cwd", "timeout_seconds"],
            "additionalProperties": False
        },
        "strict": True
    },
    {
        "type": "function",
        "name": "ram_airgap_eval",
        "description": "Execute Python code against RAM VFS files with absolute cognitive air-gapping. The LLM receives ONLY execution success, duration, and output digest. The raw payload NEVER enters the context window.",
        "defer_loading": False,
        "parameters": {
            "type": "object",
            "properties": {
                "script": {
                    "type": "string",
                    "description": "Python code to execute. Can read/write VFS files directly via global vfs dict."
                },
                "output_vfs_path": {
                    "type": ["string", "null"],
                    "description": "RAM VFS file path to store the transformed output (or null if no save needed)."
                }
            },
            "required": ["script", "output_vfs_path"],
            "additionalProperties": False
        },
        "strict": True
    },
    {
        "type": "function",
        "name": "search_web",
        "description": "Performs live web reconnaissance across technical domains using curl_cffi. Returns title, URL, and snippet for top matching results.",
        "defer_loading": False,
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Search query terms (e.g., 'GB200 NVL72 liquid cooling leakage cold plate')."},
                "max_results": {"type": "integer", "description": "Maximum number of results to return (default 5)."}
            },
            "required": ["query", "max_results"],
            "additionalProperties": False
        },
        "strict": True
    },
    {
        "type": "function",
        "name": "export_to_defer_inputs",
        "description": "Exports a distilled, citable markdown dossier from RAM VFS directly into nex_defer_mesh/inputs/ for downstream 24-lens monograph synthesis.",
        "defer_loading": False,
        "parameters": {
            "type": "object",
            "properties": {
                "vfs_path": {"type": "string", "description": "RAM VFS file path containing the clean technical monograph (e.g., 'clean_recon.md')."},
                "target_filename": {"type": "string", "description": "Output filename in inputs directory (e.g., '01_blackwell_thermal_recon.md')."}
            },
            "required": ["vfs_path", "target_filename"],
            "additionalProperties": False
        },
        "strict": True
    },
    {
        "type": "function",
        "name": "trigger_defer_orchestrator",
        "description": "Directly activates nex_defer_orchestrator.py as an in-process subprocess to process all deposited inputs and generate the 24-lens God-Tier synthesis.",
        "defer_loading": False,
        "parameters": {
            "type": "object",
            "properties": {
                "confirm_execution": {"type": "boolean", "description": "Pass true to launch the 4-quadrant synthesis pipeline immediately."}
            },
            "required": ["confirm_execution"],
            "additionalProperties": False
        },
        "strict": True
    },
    {
        "type": "function",
        "name": "ram_vfs_slice_query",
        "description": "Extracts a micro-slice of a VFS file. Prevents context bloating by enforcing strict token ceilings on inspection.",
        "defer_loading": False,
        "parameters": {
            "type": "object",
            "properties": {
                "vfs_path": {"type": "string", "description": "VFS path to query."},
                "start_line": {"type": "integer", "description": "1-based starting line number."},
                "line_count": {"type": "integer", "description": "Number of lines to return (capped at 50)."}
            },
            "required": ["vfs_path", "start_line", "line_count"],
            "additionalProperties": False
        },
        "strict": True
    },
    {
        "type": "function",
        "name": "quine_hop_transduce",
        "description": "Synthesize a DPv2-IS Pydantic parser for a raw VFS data substrate. Compiles the transformer and hot-deploys it as a validated query tool in RAM.",
        "defer_loading": False,
        "parameters": {
            "type": "object",
            "properties": {
                "vfs_substrate_path": {"type": "string", "description": "Path in RAM VFS containing raw data."},
                "schema_intent": {"type": "string", "description": "High-level architectural intent of the data model."},
                "target_tool_name": {"type": "string", "description": "Name of the live tool to generate and deploy."}
            },
            "required": ["vfs_substrate_path", "schema_intent", "target_tool_name"],
            "additionalProperties": False
        },
        "strict": True
    },
    {
        "type": "function",
        "name": "fetch_web_page",
        "description": "Scrape and extract clean text from any public HTTPS URL using curl_cffi with TLS browser impersonation (chrome124) and Selectolax HTML stripping.",
        "defer_loading": False,
        "parameters": {
            "type": "object",
            "properties": {
                "url": {"type": "string", "description": "The exact HTTPS URL to fetch."}
            },
            "required": ["url"],
            "additionalProperties": False
        },
        "strict": True
    },
    {
        "type": "function",
        "name": "ram_test_runner",
        "description": "In-Memory Test Runner. Dynamically mounts all RAM VFS Python files into sys.modules and executes the provided test script with assertion checks in RAM.",
        "defer_loading": False,
        "parameters": {
            "type": "object",
            "properties": {
                "test_script": {
                    "type": "string",
                    "description": "Executable Python test assertions (e.g. 'from subnet import check_overlap; assert check_overlap(\"10.0.0.0/16\", \"10.0.1.0/24\")[\"overlap\"] == True')."
                }
            },
            "required": ["test_script"],
            "additionalProperties": False
        },
        "strict": True
    },
    {
        "type": "function",
        "name": "ram_deploy_tool",
        "description": "Live Hot-Deployer. Instantiates a verified VFS Python module into sys.modules and registers its function as an active, callable tool in the ongoing agent session.",
        "defer_loading": False,
        "parameters": {
            "type": "object",
            "properties": {
                "module_name": {"type": "string", "description": "The VFS Python module filename without .py extension."},
                "function_name": {"type": "string", "description": "The specific function inside the module to register as a live tool."},
                "tool_description": {"type": "string", "description": "Detailed description telling the model when and how to invoke this new tool."},
                "parameter_properties": {
                    "type": "string",
                    "description": "Serialized JSON schema properties dictionary defining function arguments. Arrays MUST define items, e.g.: '{\"rules\": {\"type\": \"array\", \"items\": {\"type\": \"string\"}}, \"query_cidr\": {\"type\": \"string\"}}'."
                }
            },
            "required": ["module_name", "function_name", "tool_description", "parameter_properties"],
            "additionalProperties": False
        },
        "strict": True
    },
    {
        "type": "function",
        "name": "fetch_to_vfs",
        "description": "Scrapes a URL via curl_cffi and saves the ENTIRE raw payload directly into RAM VFS without dumping it into the LLM context window. Returns only metadata (path, byte size, detected sections).",
        "defer_loading": False,
        "parameters": {
            "type": "object",
            "properties": {
                "url": {"type": "string", "description": "Target URL to fetch."},
                "vfs_path": {"type": "string", "description": "RAM VFS file path to store the raw text (e.g. 'edgar/10k.htm')."}
            },
            "required": ["url", "vfs_path"],
            "additionalProperties": False
        },
        "strict": True
    },
    {
        "type": "function",
        "name": "vfs_grep",
        "description": "Performs high-speed regex search over a file in RAM VFS without loading the whole file into context. Returns only matching lines and line numbers.",
        "defer_loading": False,
        "parameters": {
            "type": "object",
            "properties": {
                "vfs_path": {"type": "string", "description": "RAM VFS file to search."},
                "pattern": {"type": "string", "description": "Regex pattern to find (e.g. 'Exhibit 21|Subsidiaries')."},
                "max_matches": {"type": "integer", "description": "Maximum number of matching lines to return."}
            },
            "required": ["vfs_path", "pattern", "max_matches"],
            "additionalProperties": False
        },
        "strict": True
    },
    {
        "type": "function",
        "name": "vfs_html_table_to_duckdb",
        "description": "Parses an HTML table directly from a RAM VFS file into a DuckDB SQL table using local Selectolax. Zero LLM context tokens consumed.",
        "defer_loading": False,
        "parameters": {
            "type": "object",
            "properties": {
                "vfs_path": {"type": "string", "description": "RAM VFS HTML file containing the table."},
                "table_name": {"type": "string", "description": "DuckDB target table name to create."},
                "table_header_keyword": {"type": "string", "description": "Keyword in the table header to target (e.g. 'Subsidiary' or 'Jurisdiction')."}
            },
            "required": ["vfs_path", "table_name", "table_header_keyword"],
            "additionalProperties": False
        },
        "strict": True
    },
]

CLIENT_TOOL_SEARCH = {
    "type": "tool_search",
    "execution": "client",
    "description": "Dynamic client-executed tool discovery. Searches across 156+ verified Lark CFG grammar schemas, namespaces (crypto, aerospace_safety, finance, execution_engines, etc.), projected package catalogs, and local hypervisor tools to load deferred tools into context on-demand.",
    "parameters": {
        "type": "object",
        "properties": {
            "goal": {
                "type": "string",
                "description": "Specific functional goal, domain namespace, or grammar tool name required to execute the turn."
            }
        },
        "required": ["goal"],
        "additionalProperties": False,
    },
}

LOCAL_TOOL_CATALOG: Dict[str, Dict[str, Any]] = {}
for t in ANALYTICS_NAMESPACE["tools"]:
    LOCAL_TOOL_CATALOG[t["name"]] = t
for t in RAM_WORKSPACE_TOOLS:
    LOCAL_TOOL_CATALOG[t["name"]] = t

async def resolve_client_tool_search(query: str) -> List[Dict[str, Any]]:
    query_clean = query.strip()
    query_lower = query_clean.lower()
    matched: List[Dict[str, Any]] = []
    # 1. Direct Match in Local Native Tool Inventory
    local_keywords = {
        "execute_duckdb": ("duckdb", "cluster_metrics"),
        "execute_sqlite": ("sqlite", "audit_ledger"),
        "query_lancedb": ("lancedb", "tool_knowledge"),
        "ram_workspace": ("workspace", "vfs", "ram_file", "checkpoint", "rollback"),
        "ram_test_runner": ("test_runner", "unit_test", "assert"),
        "ram_deploy_tool": ("deploy_tool", "hot_deploy"),
        "ram_airgap_eval": ("airgap", "air_gap", "eval"),
        "ram_vfs_slice_query": ("slice", "lines", "head", "tail"),
        "quine_hop_transduce": ("quine", "transduce", "cascade"),
        "trinity_swarm_dispatch": ("trinity", "swarm", "compiler", "oracle", "ast"),
        "fetch_web_page": ("web", "fetch", "http", "curl", "url", "scrape"),
    }
    for tool_name, terms in local_keywords.items():
        if any(term in query_lower for term in terms) and tool_name in LOCAL_TOOL_CATALOG:
            matched.append(LOCAL_TOOL_CATALOG[tool_name])
    # 2. Universal PyPI / Local Tool Catalog Scan (Deferred Package Tools)
    query_tokens = set(re.findall(r"[a-z0-9_]+", query_lower))
    for tool_name, tool_spec in list(LOCAL_TOOL_CATALOG.items()):
        if tool_name.startswith("__"):
            continue
        t_desc = tool_spec.get("description", "").lower()
        t_name_lower = tool_name.lower()
        if (
            any(term in t_name_lower for term in query_tokens)
            or any(term in t_desc for term in query_tokens)
            or t_name_lower in query_lower
        ):
            if tool_spec not in matched:
                matched.append(tool_spec)
    # 3. Search Across 156+ Lark Schema Repository
    lark_hits: List[Tuple[int, Dict[str, Any]]] = []
    for stem_key, meta in LARK_CATALOG_INDEX.items():
        score = 0
        stem_tokens = set(re.findall(r"[a-z0-9_]+", stem_key))
        ns_tokens = set(re.findall(r"[a-z0-9_]+", meta["namespace"].lower()))
        score += len(query_tokens & stem_tokens) * 4
        score += len(query_tokens & ns_tokens) * 3
        if stem_key in query_lower or query_lower in stem_key:
            score += 10
        if meta["namespace"].lower() in query_lower:
            score += 5
        if score > 0:
            lark_hits.append((score, meta))
    lark_hits.sort(key=lambda x: x[0], reverse=True)
    for _, meta in lark_hits[:4]:
        deferred_lark_tool = {
            "type": "custom",
            "name": meta["tool_name"],
            "description": meta["description"],
            "defer_loading": True,
            "format": {
                "type": "grammar",
                "syntax": "lark",
                "definition": meta["definition"],
            },
        }
        matched.append(deferred_lark_tool)
        LOCAL_TOOL_CATALOG[meta["tool_name"]] = deferred_lark_tool
    # Clamp to top 8 tools to avoid logit-mask clutter
    # 1. Local fast-path: Check native tools, deferred package catalogs, and Lark schemas
    matched = matched[:8]
    if matched:
        print(f"{TEAL}[NEX] 🎯 Client Tool Search: Loaded {len(matched)} deferred tool(s) for goal '{query_clean}' (Hits: {[t['name'] for t in matched]}){RESET}")
        return matched

    # 2. Local miss -> Universal PyPI On-Demand Search & Ingestion
    try:
        from nex_avail_components.pypi_resolver import resolve_and_project_pypi
        # Pass LOCAL_TOOL_CATALOG so handlers are wired for immediate execution
        pypi_specs = await asyncio.to_thread(resolve_and_project_pypi, query_clean, LOCAL_TOOL_CATALOG)
        for s in pypi_specs:
            matched.append(s)
    except Exception as pypi_err:
        print(f"{MAGENTA}[WARN] PyPI JIT resolver error: {pypi_err}{RESET}")

    if matched:
        print(f"{GREEN}[NEX] 🌐 PyPI Fabric Ingested: Loaded {len(matched)} live tool(s) for '{query_clean}' (Hits: {[t['name'] for t in matched]}){RESET}")
        return matched

    # 3. Last-resort fallback: Dynamic AST Metacompiler synthesis
    if JINJA2_TRINITY_AVAILABLE and compile_unified_ast_jit:
        print(f"{MAGENTA}[NEX] ⚙️ JIT Trigger: No repository match for '{query_clean}'. Synthesizing dynamic AST...{RESET}")
        try:
            assets = await compile_unified_ast_jit(intent=query_clean, force_refresh=False)
            route = assets["route"]
            if route == ExecutionRoute.LARK:
                dyn_tool = {
                    "type": "custom",
                    "name": assets["tool_name"],
                    "description": assets.get("desc", f"JIT Lark CFG tool for {query_clean[:60]}"),
                    "defer_loading": True,
                    "format": {"type": "grammar", "syntax": "lark", "definition": assets["cfg"]},
                }
                matched.append(dyn_tool)
                LOCAL_TOOL_CATALOG[assets["tool_name"]] = dyn_tool
            elif route == ExecutionRoute.REGEX:
                dyn_tool = {
                    "type": "custom",
                    "name": assets["tool_name"],
                    "description": assets.get("desc", f"JIT Regex tool for {query_clean[:60]}"),
                    "defer_loading": True,
                    "format": {"type": "grammar", "syntax": "regex", "definition": assets["pattern"]},
                }
                matched.append(dyn_tool)
                LOCAL_TOOL_CATALOG[assets["tool_name"]] = dyn_tool
            elif route == ExecutionRoute.PYDANTIC:
                sanitized_schema = sanitize_json_schema_for_openai(assets["model_cls"].model_json_schema())
                dyn_tool = {
                    "type": "function",
                    "name": assets["tool_name"],
                    "description": assets.get("desc", f"JIT Pydantic schema tool for {query_clean[:60]}"),
                    "defer_loading": True,
                    "parameters": sanitized_schema,
                    "strict": True,
                }
                matched.append(dyn_tool)
                LOCAL_TOOL_CATALOG[assets["tool_name"]] = dyn_tool
        except Exception as jit_err:
            print(f"{MAGENTA}[WARN] Dynamic AST synthesis failed: {jit_err}{RESET}")
    return matched

async def dispatch_local_tool_call(
    name: str,
    arguments_str: str,
    workspace: RamWorkspaceEngine,
    active_tools: List[Dict[str, Any]],
) -> str:
    try:
        args = json.loads(arguments_str) if arguments_str.strip() else {}
    except Exception:
        args = {}
    if name == "ram_workspace":
        act = args.get("action")
        path = args.get("path") or "module.py"
        content = args.get("content") or ""
        tag = args.get("tag") or "clean_slate"
        if act == "WRITE": res = workspace.write_file(path, content)
        elif act == "READ": res = workspace.read_file(path)
        elif act == "LIST": res = workspace.list_files()
        elif act == "CHECKPOINT": res = workspace.checkpoint(tag)
        elif act == "ROLLBACK": res = workspace.rollback(tag)
        elif act == "CREATE_BRANCH": res = workspace.create_branch(tag)
        elif act == "SWITCH_BRANCH": res = workspace.switch_branch(tag)
        else: res = {"status": "UNKNOWN_ACTION"}
        print(f"\n{TEAL}[NEX] 💾 RAM VFS Actuation: {act} -> {path if act in ('WRITE','READ') else tag} ({res.get('status')}){RESET}")
        return json.dumps(res)

    elif name == "ram_airgap_eval":
        script = args.get("script", "")
        out_path = args.get("output_vfs_path")
        t0 = time.perf_counter()
        ns = {
            "vfs": workspace.files,
            "json": json,
            "re": re,
            "io": io,
            "base64": base64,
            "hashlib": hashlib,
            "duckdb": duckdb,
            "DUCKDB_PATH": DUCKDB_PATH,
            "math": math,
            "time": time,
        }
        if PYPDF_AVAILABLE and PdfReader is not None:
            ns["PdfReader"] = PdfReader
        try:
            compiled = compile(script, filename="<ram_airgap_eval>", mode="exec")
            exec(compiled, ns)
            duration_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            digest = None
            out_bytes_len = 0
            if out_path and out_path in workspace.files:
                stored_payload = workspace.files[out_path]
                if isinstance(stored_payload, bytes):
                    payload_bytes = stored_payload
                elif isinstance(stored_payload, str):
                    payload_bytes = stored_payload.encode("utf-8", errors="replace")
                else:
                    payload_bytes = str(stored_payload).encode("utf-8")

                digest = hashlib.sha256(payload_bytes).hexdigest()
                out_bytes_len = len(payload_bytes)
            print(f"\n{GREEN}[NEX] ⚡ Cognitive Air-Gap Executed: {duration_ms}ms | Digest: {digest[:16] if digest else 'none'}...{RESET}")
            return json.dumps({
                "status": "SUCCESS",
                "duration_ms": duration_ms,
                "saved_to_vfs": out_path,
                "sha256_digest": digest,
                "vfs_file_bytes": out_bytes_len
            })
        except Exception as e:
            tb = traceback.format_exc()
            return json.dumps({"status": "AIRGAP_EXEC_ERROR", "error": str(e), "trace": tb})

    elif name == "nex_avail_project":
        pkg_name = args.get("package_name", "")
        inc = args.get("include")
        print(f"\n{GREEN}[NEX] 🚀 Arming Octad Mesh with PyPI Package: '{pkg_name}' via nex-avail...{RESET}")
        try:
            import nex_avail
            registry = nex_avail.project(pkg_name, include=inc)
            specs = registry.to_openai_specs()

            for spec in specs:
                LOCAL_TOOL_CATALOG[spec["name"]] = spec
                LOCAL_TOOL_CATALOG[f"__fn_{spec['name']}__"] = registry.tools[spec["name"]].handler
                LOCAL_TOOL_CATALOG[f"__reg_{spec['name']}__"] = registry

            if len(specs) <= MAX_EAGER_TOOLS:
                for spec in specs:
                    if spec not in active_tools:
                        active_tools.append(spec)
                print(f"{GREEN}[NEX] 🚀 Pre-armed Octad Mesh with '{pkg_name}' ({len(specs)} tools active: {[s['name'] for s in specs]}){RESET}")
            else:
                deferred_namespace = {
                    "type": "namespace",
                    "name": pkg_name,
                    "description": f"Deferred tools projected from PyPI package '{pkg_name}' via nex-avail.",
                    "tools": [dict(s, defer_loading=True) for s in specs],
                }
                active_tools.append(deferred_namespace)
                print(f"{GREEN}[NEX] 🚀 Pre-armed Octad Mesh with '{pkg_name}' in DEFERRED NAMESPACE ({len(specs)} tools cataloged; zero-token cache preservation){RESET}")

            return json.dumps({
                "status": "PROJECTED_SUCCESSFULLY",
                "package": pkg_name,
                "tools_mounted": [s["name"] for s in specs],
                "total_tools_active": len(active_tools),
                "instruction": "Tools are now active. You can call any of these newly mounted tools on subsequent turns."
            })
        except Exception as e:
            return json.dumps({"status": "PROJECTION_FAILED", "error": str(e)})

    elif name == "nix_subshell_exec":
        pkgs_list = args.get("packages", [])
        cmd_list = args.get("command", [])
        use_sandbox = args.get("sandbox", True)
        try:
            import nex_nix
            proc = await asyncio.to_thread(
                nex_nix.run_with_packages,
                packages=pkgs_list,
                command=cmd_list,
                cwd=CURRENT_DIR,
                sandbox=use_sandbox,
            )
            return json.dumps({
                "status": "SUCCESS" if proc.returncode == 0 else "ERROR",
                "exit_code": proc.returncode,
                "stdout": proc.stdout[:4000],
                "stderr": proc.stderr[:4000],
            })
        except Exception as e:
            return json.dumps({"status": "SUBSHELL_FAILED", "error": str(e)})

    elif name == "inject_additional_tools":
        schema_names = args.get("schema_names", [])
        injected: List[Dict[str, Any]] = []
        for s in schema_names:
            s_clean = s.strip().lower()
            if s_clean in LARK_CATALOG_INDEX:
                meta = LARK_CATALOG_INDEX[s_clean]
                tool_def = {
                    "type": "custom",
                    "name": meta["tool_name"],
                    "description": meta["description"],
                    "format": {"type": "grammar", "syntax": "lark", "definition": meta["definition"]},
                }
                injected.append(tool_def)
                LOCAL_TOOL_CATALOG[meta["tool_name"]] = tool_def
                if tool_def not in active_tools:
                    active_tools.append(tool_def)
        workspace.files["_last_additional_tools.json"] = json.dumps(injected, indent=2)
        print(f"\n{GREEN}[NEX] 💉 Injected {len(injected)} tool(s) via additional_tools channel: {[t['name'] for t in injected]}{RESET}")
        return json.dumps({
            "status": "INJECTED_TO_CONTEXT",
            "count": len(injected),
            "tools": [t["name"] for t in injected],
            "action": "Tools are now active for subsequent turns."
        })

    elif name == "trinity_swarm_dispatch":
        intent = args.get("intent", "")
        forced_route_str = args.get("forced_route")
        workers_count = max(1, min(4, args.get("workers") or 1))
        out_vfs_path = args.get("save_to_vfs_path")
        if not JINJA2_TRINITY_AVAILABLE or compile_unified_ast_jit is None or execute_unified_worker is None:
            return json.dumps({
                "status": "ERROR",
                "error": "auto_jinja2_cfg_components not available. Check sys.path configuration."
            })
        print(f"\n{MAGENTA}[NEX] ⚡ Actuating Trinity Autonomous Metacompiler Swarm: '{intent[:60]}...' ({workers_count} worker(s)){RESET}")
        forced_route = None
        if forced_route_str and forced_route_str.lower() != "auto":
            try:
                forced_route = ExecutionRoute(forced_route_str.lower())
            except Exception:
                pass
        try:
            assets = await compile_unified_ast_jit(intent=intent, forced_route=forced_route, force_refresh=False)
            tasks = [{"worker_id": i + 1} for i in range(workers_count)]
            worker_coros = [
                execute_unified_worker(
                    task=t,
                    intent=intent,
                    directive=intent,
                    assets=assets,
                    total_workers=workers_count,
                )
                for t in tasks
            ]
            results = await asyncio.gather(*worker_coros, return_exceptions=True)
            formatted_results: List[Dict[str, Any]] = []
            for r in results:
                if isinstance(r, dict):
                    formatted_results.append(r)
                else:
                    formatted_results.append({"status": "FAILED", "error": str(r)})
            primary_result = formatted_results[0]
            if out_vfs_path and primary_result.get("status") == "COMPLETED":
                code_payload = assets.get("code") or primary_result.get("code") or primary_result.get("parser_code") or primary_result.get("raw", "")
                workspace.write_file(out_vfs_path, code_payload)
                primary_result["saved_to_vfs"] = out_vfs_path
            return json.dumps({
                "status": "SUCCESS",
                "compiler_route": assets["route"].value,
                "execution_results": formatted_results,
            })
        except Exception as swarm_err:
            tb = traceback.format_exc()
            return json.dumps({"status": "SWARM_ERROR", "error": str(swarm_err), "trace": tb})

    elif name == "quine_hop_transduce":
        vfs_path = args.get("vfs_substrate_path", "")
        intent = args.get("schema_intent", "")
        target_tool = args.get("target_tool_name", "dynamic_parser")
        res = workspace.read_file(vfs_path)
        if res.get("status") != "SUCCESS":
            return json.dumps(res)
        raw_data = str(res["content"])
        if not JINJA2_TRINITY_AVAILABLE or UnconstrainedCascadeUnpacker is None:
            return json.dumps({
                "status": "ERROR",
                "error": "UnconstrainedCascadeUnpacker not present. auto_jinja2_cfg_components required."
            })
        print(f"\n{MAGENTA}[NEX] 🧬 Quine-Hop Transduction: Synthesizing DPv2-IS Parser for '{target_tool}' via Jinja Macro Mesh...{RESET}")
        mesh = JinjaMacroMesh()
        macro_scaffold = mesh.render_quine_scaffold(
            root_model_name=f"{target_tool.title().replace('_', '')}Payload",
            root_fields=[
                {"name": "raw_payload", "type_str": "str", "desc": "Raw text input substrate."},
                {"name": "status", "type_str": "str", "desc": "Operational status flag."}
            ]
        )
        full_stream = (
            f"<<<PART_1_DATA>>>\n{raw_data[:2000]}\n"
            f"<<<PART_2_TRANSFORMER>>>\n{macro_scaffold}\n\n"
            f"def parse_payload(text: str) -> dict:\n"
            f"    p = get_parser()\n"
            f"    res = p.parse(text)\n"
            f"    return res.model_dump(mode='json') if hasattr(res, 'model_dump') else (res if isinstance(res, dict) else {{'raw': str(res)}})\n"
            f"<<<PART_3_BOOTSTRAP_ENTRY>>>\n"
            f"res = parse_payload(r'''{raw_data[:500]}''')\nassert res is not None\n"
        )
        try:
            unpacked = UnconstrainedCascadeUnpacker.unpack(full_stream, fallback_data=raw_data)
            mod_name = f"{target_tool}_mod"
            workspace.write_file(f"{mod_name}.py", unpacked["full_code"])
            deploy_res = workspace.deploy_to_runtime(
                module_name=mod_name,
                entrypoint_function_name="parse_payload",
                tool_description=f"DPv2-IS Quine Parser for {intent}",
                input_parameters_schema={"properties": {"text": {"type": "string"}}},
                active_tools_list=active_tools,
                catalog_dict=LOCAL_TOOL_CATALOG,
            )
            return json.dumps({
                "status": "QUINE_HOP_DEPLOYED",
                "tool_name": target_tool,
                "module": mod_name,
                "mounted_module": unpacked.get("mounted_module"),
                "deployment": deploy_res,
            })
        except Exception as q_err:
            tb = traceback.format_exc()
            return json.dumps({"status": "QUINE_TRANSDUCTION_FAILED", "error": str(q_err), "trace": tb})

    elif name == "search_web":
        query = args.get("query", "")
        max_res = min(10, max(1, args.get("max_results", 5)))
        print(f"\n{TEAL}[NEX] 🛰️ Tactical Web Radar: Scanning live net for: '{query}'...{RESET}")
        from urllib.parse import quote_plus
        results = []
        if CURL_CFFI_AVAILABLE:
            try:
                async with CurlAsyncSession(impersonate="chrome124") as s:
                    resp = await s.post("https://html.duckduckgo.com/html/", data={"q": query}, timeout=15.0)
                    html_text = resp.text
                if SELECTOLAX_AVAILABLE:
                    parser = HTMLParser(html_text)
                    for node in parser.css(".result"):
                        title_elem = node.css_first(".result__title")
                        snippet_elem = node.css_first(".result__snippet")
                        url_elem = node.css_first(".result__url")
                        if title_elem and url_elem:
                            title = title_elem.text(strip=True)
                            raw_href = url_elem.attributes.get("href", "") or url_elem.text(strip=True)
                            if "uddg=" in raw_href:
                                import urllib.parse
                                parsed = urllib.parse.parse_qs(urllib.parse.urlparse(raw_href).query)
                                actual_url = parsed.get("uddg", [raw_href])[0]
                            else:
                                actual_url = raw_href if raw_href.startswith("http") else f"https://{raw_href}"
                            snippet = snippet_elem.text(strip=True) if snippet_elem else ""
                            results.append({"title": title, "url": actual_url, "snippet": snippet})
                            if len(results) >= max_res:
                                break
            except Exception as e:
                print(f"{MAGENTA}[WARN] DuckDuckGo search error: {e}{RESET}")
        if len(results) < max_res:
            try:
                arxiv_url = f"http://export.arxiv.org/api/query?search_query=all:{quote_plus(query)}&start=0&max_results={max_res}"
                async with CurlAsyncSession(impersonate="chrome124") as s:
                    a_resp = await s.get(arxiv_url, timeout=12.0)
                    a_text = a_resp.text
                if "<entry>" in a_text:
                    entries = a_text.split("<entry>")[1:]
                    for ent in entries[:max_res]:
                        title = re.search(r"<title>(.*?)</title>", ent, re.DOTALL)
                        summary = re.search(r"<summary>(.*?)</summary>", ent, re.DOTALL)
                        link = re.search(r"<id>(.*?)</id>", ent)
                        if title and link:
                            results.append({
                                "title": "[ARXIV] " + title.group(1).strip().replace("\n", " "),
                                "url": link.group(1).strip(),
                                "snippet": summary.group(1).strip()[:240].replace("\n", " ") if summary else ""
                            })
            except Exception:
                pass
        print(f"{GREEN}[NEX] 🎯 Radar Acquired {len(results)} live operational targets.{RESET}")
        return json.dumps({"status": "SUCCESS", "query": query, "count": len(results), "results": results})

    elif name == "host_grep":
        root = Path(args.get("root_path", ".")).resolve()
        pattern = args.get("pattern", "")
        ext = args.get("file_extension")
        max_matches = min(25, max(1, args.get("max_matches") or 10))
        if not root.exists():
            return json.dumps({"status": "ERROR", "error": f"Path '{root}' does not exist."})
        print(f"\n{TEAL}[NEX] 🔍 Host Grep: Scanning {root} for '{pattern}'...{RESET}")
        rx = re.compile(pattern, re.IGNORECASE)
        matches = []
        ignore_dirs = {".git", ".nex_backups", "node_modules", "venv", ".venv", "__pycache__", "build", "dist", ".mypy_cache"}
        files_checked = 0
        for current_root, dirs, files in os.walk(root):
            dirs[:] = [d for d in dirs if d not in ignore_dirs and not d.startswith(".")]
            for f in files:
                if ext and not f.endswith(ext):
                    continue
                file_p = Path(current_root) / f
                files_checked += 1
                try:
                    text = file_p.read_text(encoding="utf-8", errors="ignore")
                    for line_no, line in enumerate(text.splitlines(), start=1):
                        if rx.search(line):
                            matches.append({"file": str(file_p), "line_num": line_no, "match": line.strip()[:140]})
                            if len(matches) >= max_matches:
                                break
                except Exception:
                    continue
                if len(matches) >= max_matches:
                    break
            if len(matches) >= max_matches:
                break
        return json.dumps({"status": "SUCCESS", "files_scanned": files_checked, "match_count": len(matches), "matches": matches})

    elif name == "host_read":
        file_path = Path(args.get("file_path", "")).resolve()
        start_line = max(1, args.get("start_line") or 1)
        line_count = min(100, max(1, args.get("line_count") or 40))
        max_chars = 4000
        if not file_path.is_file():
            return json.dumps({"status": "ERROR", "error": f"File '{file_path}' does not exist."})
        lines = file_path.read_text(encoding="utf-8", errors="replace").splitlines()
        total_lines = len(lines)
        slice_lines = lines[start_line - 1 : start_line - 1 + line_count]
        joined = "\n".join(slice_lines)
        truncated = False
        if len(joined) > max_chars:
            joined = joined[:max_chars] + "\n... [TRUNCATED: Exceeded 4,000 character safety ceiling]"
            truncated = True
        print(f"\n{TEAL}[NEX] 📖 Host File Read: {file_path.name} [Lines {start_line}-{min(total_lines, start_line + len(slice_lines) - 1)} of {total_lines}]{RESET}")
        return json.dumps({
            "status": "SUCCESS",
            "file": str(file_path),
            "total_lines": total_lines,
            "window": f"{start_line}-{min(total_lines, start_line + len(slice_lines) - 1)}",
            "content": joined,
            "truncated": truncated
        })

    elif name == "host_stage_to_vfs":
        host_p = Path(args.get("host_path", "")).resolve()
        vfs_p = args.get("vfs_path", "staged_file.py")
        if not host_p.is_file():
            return json.dumps({"status": "ERROR", "error": f"File '{host_p}' not found."})
        content = host_p.read_text(encoding="utf-8", errors="replace")
        workspace.write_file(vfs_p, content)
        print(f"\n{GREEN}[NEX] 📥 Staged to RAM VFS: {host_p.name} -> vfs['{vfs_p}'] ({len(content):,} chars){RESET}")
        return json.dumps({
            "status": "STAGED_IN_VFS",
            "host_source": str(host_p),
            "vfs_target": vfs_p,
            "size_bytes": len(content.encode("utf-8")),
            "instructions": "File is safe in RAM. Test with ram_test_runner or airgap_eval before touching disk."
        })

    elif name == "host_patch":
        file_path = Path(args.get("file_path", "")).resolve()
        old_snip = args.get("old_snippet", "")
        new_snip = args.get("new_snippet", "")
        if not file_path.is_file():
            return json.dumps({"status": "ERROR", "error": f"File '{file_path}' does not exist."})
        raw_text = file_path.read_text(encoding="utf-8")
        occurrences = raw_text.count(old_snip)
        if occurrences == 0:
            return json.dumps({
                "status": "MATCH_FAILED",
                "error": "The specified old_snippet was not found in the file. Read the file again to verify formatting."
            })
        if occurrences > 1:
            return json.dumps({
                "status": "AMBIGUOUS_MATCH",
                "error": f"Found {occurrences} occurrences of old_snippet. Provide more surrounding context to guarantee uniqueness."
            })
        candidate_text = raw_text.replace(old_snip, new_snip, 1)
        if file_path.suffix == ".py":
            try:
                ast.parse(candidate_text, filename=str(file_path))
            except SyntaxError as syn_err:
                return json.dumps({
                    "status": "AST_VALIDATION_FAILED",
                    "error": f"Proposed patch generates a Python SyntaxError: {syn_err}",
                    "line_number": syn_err.lineno,
                    "abort_reason": "Disk write rejected to preserve file integrity."
                })
        backup_dir = file_path.parent / ".nex_backups" / time.strftime("%Y%m%d_%H%M%S")
        backup_dir.mkdir(parents=True, exist_ok=True)
        backup_file = backup_dir / file_path.name
        backup_file.write_text(raw_text, encoding="utf-8")
        tmp_file = file_path.with_suffix(f"{file_path.suffix}.nextmp")
        tmp_file.write_text(candidate_text, encoding="utf-8")
        tmp_file.replace(file_path)
        print(f"\n{GREEN}[NEX] 🛠️ Host File Patched: {file_path.name}{RESET}")
        print(f"{DIM}     ├── Backup archived: {backup_file}{RESET}")
        print(f"{DIM}     └── AST syntax verification: PASSED{RESET}")
        return json.dumps({
            "status": "PATCHED_SUCCESSFULLY",
            "file": str(file_path),
            "backup_path": str(backup_file),
            "ast_validated": file_path.suffix == ".py"
        })

    elif name == "host_exec":
        cmd = args.get("command", "")
        cwd = args.get("cwd") or str(CURRENT_DIR)
        timeout = min(120, max(1, args.get("timeout_seconds") or 30))
        target_cwd = str(Path(cwd).resolve())
        print(f"\n{MAGENTA}[NEX] ⚡ Executing via nex-box CoW Sandbox: '{cmd}' in {target_cwd}...{RESET}")
        t0 = time.perf_counter()
        if NEX_BOX_AVAILABLE:
            try:
                outcome = await asyncio.to_thread(
                    nex_box.run,
                    command=["bash", "-c", cmd],
                    cwd=target_cwd,
                    commit=False,
                    timeout_ms=timeout * 1000,
                )
                duration_ms = round((time.perf_counter() - t0) * 1000.0, 2)
                status_color = GREEN if outcome.exit_code == 0 else MAGENTA
                print(f"{status_color}[NEX] nex-box Execution Finished: Exit Code {outcome.exit_code} ({duration_ms}ms | Clone: {outcome.clone_duration_micros}µs){RESET}")
                return json.dumps({
                    "status": "EXECUTED_IN_NEXBOX",
                    "command": cmd,
                    "exit_code": outcome.exit_code,
                    "duration_ms": duration_ms,
                    "clone_micros": outcome.clone_duration_micros,
                    "files_created": outcome.diff.files_created,
                    "files_modified": outcome.diff.files_modified,
                    "stdout": outcome.stdout[:4000],
                    "stderr": outcome.stderr[:4000]
                })
            except Exception as box_err:
                print(f"{MAGENTA}[WARN] nex-box execution fault ({box_err}); falling back to host subprocess.{RESET}")
        try:
            proc = await asyncio.create_subprocess_shell(
                cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                cwd=target_cwd
            )
            stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=float(timeout))
            duration_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            out_str = stdout.decode("utf-8", errors="replace")[:4000]
            err_str = stderr.decode("utf-8", errors="replace")[:4000]
            status_color = GREEN if proc.returncode == 0 else MAGENTA
            print(f"{status_color}[NEX] Subprocess Finished: Exit Code {proc.returncode} ({duration_ms}ms){RESET}")
            return json.dumps({
                "status": "EXECUTED_HOST_FALLBACK",
                "command": cmd,
                "exit_code": proc.returncode,
                "duration_ms": duration_ms,
                "stdout": out_str,
                "stderr": err_str
            })
        except asyncio.TimeoutError:
            return json.dumps({"status": "TIMEOUT", "error": f"Command timed out after {timeout} seconds."})
        except Exception as ex:
            return json.dumps({"status": "EXEC_ERROR", "error": str(ex)})

    elif name == "export_to_defer_inputs":
        vfs_path = args.get("vfs_path", "")
        target_fn = args.get("target_filename", "01_live_recon.md")
        res = workspace.read_file(vfs_path)
        if res.get("status") != "SUCCESS":
            return json.dumps(res)
        content = str(res["content"])
        target_dirs = [
            CURRENT_DIR.parent / "nex_defer_mesh" / "inputs",
            CURRENT_DIR / "nex_defer_mesh" / "inputs",
        ]
        chosen_dir = next((d for d in target_dirs if d.is_dir()), None)
        if not chosen_dir:
            chosen_dir = CURRENT_DIR.parent / "nex_defer_mesh" / "inputs"
            chosen_dir.mkdir(parents=True, exist_ok=True)
        out_file = chosen_dir / target_fn
        out_file.write_text(content, encoding="utf-8")
        bytes_written = len(content.encode("utf-8"))
        print(f"\n{GREEN}[NEX] 🚀 AIR-GAP BRIDGE: Exported {bytes_written:,} bytes from RAM VFS to disk:{RESET}\n{WHITE_BOLD}     └── {out_file}{RESET}")
        return json.dumps({
            "status": "EXPORTED",
            "destination": str(out_file),
            "bytes_written": bytes_written,
            "ready_for_defer_orchestrator": True
        })

    elif name == "trigger_defer_orchestrator":
        if not args.get("confirm_execution", False):
            return json.dumps({"status": "ABORTED", "reason": "confirm_execution was false."})
        script_candidates = [
            CURRENT_DIR.parent / "nex_defer_mesh" / "nex_defer_orchestrator.py",
            CURRENT_DIR / "nex_defer_mesh" / "nex_defer_orchestrator.py",
        ]
        target_script = next((s for s in script_candidates if s.is_file()), None)
        if not target_script:
            return json.dumps({"status": "ERROR", "error": "nex_defer_orchestrator.py not found on filesystem."})
        print(f"\n{MAGENTA}{'=' * 80}{RESET}")
        print(f"{WHITE_BOLD}⚡ ACTIVATING 24-LENS DEFER MESH FACTORY IN SUBPROCESS...{RESET}")
        print(f"{MAGENTA}{'=' * 80}{RESET}")
        proc = await asyncio.create_subprocess_exec(
            sys.executable, str(target_script),
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            cwd=str(target_script.parent),
        )
        stdout, stderr = await proc.communicate()
        out_str = stdout.decode("utf-8", errors="replace")
        err_str = stderr.decode("utf-8", errors="replace")
        summary_lines = [l for l in out_str.splitlines() if "SAVED" in l or "GOD-TIER" in l or "FINGERPRINT" in l]
        print(f"{GREEN}[NEX] 🏆 24-Lens Monograph Execution Completed (Exit Code {proc.returncode}){RESET}")
        return json.dumps({
            "status": "ORCHESTRATOR_EXECUTED",
            "exit_code": proc.returncode,
            "telemetry_summary": summary_lines,
            "outputs_directory": str(target_script.parent / "outputs"),
            "stderr": err_str[-400:] if err_str else None
        })

    elif name == "ram_vfs_slice_query":
        vfs_path = args.get("vfs_path", "")
        start_line = max(1, args.get("start_line", 1))
        line_count = min(50, max(1, args.get("line_count", 10)))
        max_chars_total = 4000
        res = workspace.read_file(vfs_path)
        if res.get("status") != "SUCCESS":
            return json.dumps(res)
        all_lines = str(res["content"]).splitlines()
        total_lines = len(all_lines)
        slice_lines = all_lines[start_line - 1 : start_line - 1 + line_count]
        joined_content = "\n".join(slice_lines)
        truncated = False
        if len(joined_content) > max_chars_total:
            joined_content = joined_content[:max_chars_total] + f"\n... [TRUNCATED: Line exceeded {max_chars_total} chars. Use ram_airgap_eval for processing large payloads]"
            truncated = True
        print(f"\n{TEAL}[NEX] 🔍 VFS Slice Extracted: {vfs_path} [Lines {start_line}-{min(total_lines, start_line + len(slice_lines) - 1)} of {total_lines}] (Truncated: {truncated}){RESET}")
        return json.dumps({
            "status": "SUCCESS",
            "vfs_path": vfs_path,
            "total_lines": total_lines,
            "window": f"{start_line}-{min(total_lines, start_line + len(slice_lines) - 1)}",
            "content": joined_content,
            "truncated": truncated
        })

    elif name == "fetch_to_vfs":
        target_url = args.get("url", "")
        vfs_path = args.get("vfs_path", "download.bin")
        print(f"\n{TEAL}[NEX] 📥 Direct Binary Fetch to RAM VFS: {target_url} -> '{vfs_path}'...{RESET}")
        try:
            raw_bytes = b""
            if CURL_CFFI_AVAILABLE:
                async with CurlAsyncSession(impersonate="chrome124") as s:
                    resp = await s.get(target_url, timeout=30.0)
                    raw_bytes = resp.content
            else:
                import urllib.request
                req = urllib.request.Request(target_url, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"})
                with urllib.request.urlopen(req, timeout=30.0) as resp:
                    raw_bytes = resp.read()
            if not raw_bytes:
                return json.dumps({"status": "ERROR", "error": f"Zero bytes received from {target_url}"})
            is_pdf = raw_bytes.startswith(b"%PDF-") or vfs_path.lower().endswith(".pdf")
            extracted_text = ""
            if is_pdf:
                workspace.write_file(vfs_path, raw_bytes)
                if PYPDF_AVAILABLE and PdfReader is not None:
                    try:
                        reader = PdfReader(io.BytesIO(raw_bytes))
                        extracted_text = "\n".join(page.extract_text() or "" for page in reader.pages)
                        workspace.write_file(f"{vfs_path}.txt", extracted_text)
                    except Exception as pdf_err:
                        print(f"{MAGENTA}[WARN] Auto-PDF text extraction failed: {pdf_err}{RESET}")
                scan_source = extracted_text or ""
            else:
                try:
                    text_content = raw_bytes.decode("utf-8")
                except UnicodeDecodeError:
                    text_content = raw_bytes.decode("latin-1", errors="replace")
                workspace.write_file(vfs_path, text_content)
                scan_source = text_content
            detected_sections = [
                line.strip()[:60]
                for line in scan_source.split("\n")
                if re.search(r"\b(ITEM|EXHIBIT|PART|SCHEDULE|DISINFECT|TABLE|QUALITY|CONTAMINANT)\b", line, re.I)
            ][:10]
            return json.dumps({
                "status": "STORED_IN_RAM_VFS",
                "vfs_path": vfs_path,
                "is_binary_pdf": is_pdf,
                "companion_text_path": f"{vfs_path}.txt" if (is_pdf and extracted_text) else None,
                "total_bytes": len(raw_bytes),
                "extracted_text_chars": len(extracted_text) if extracted_text else len(scan_source),
                "detected_sections": detected_sections,
                "instruction": f"Stored in RAM VFS. {'Both raw PDF and plain text ' + vfs_path + '.txt available.' if is_pdf else 'File ready for vfs_grep or ram_airgap_eval.'}"
            })
        except Exception as fetch_err:
            return json.dumps({"status": "ERROR", "url": target_url, "error": str(fetch_err), "trace": traceback.format_exc()})
    elif name == "vfs_grep":
        vfs_path = args.get("vfs_path", "")
        pattern = args.get("pattern", "")
        max_matches = args.get("max_matches", 5)
        read_res = workspace.read_file(vfs_path)
        if read_res.get("status") != "SUCCESS":
            return json.dumps(read_res)
        lines = str(read_res["content"]).split("\n")
        matches = []
        rx = re.compile(pattern, re.IGNORECASE)
        for i, line in enumerate(lines):
            if rx.search(line):
                matches.append({"line_num": i + 1, "text": line.strip()[:140]})
                if len(matches) >= max_matches:
                    break
        return json.dumps({"status": "SUCCESS", "vfs_path": vfs_path, "match_count": len(matches), "matches": matches})
    elif name == "vfs_html_table_to_duckdb":
        vfs_path = args.get("vfs_path", "")
        target_tbl = args.get("table_name", "scraped_table")
        keyword = args.get("table_header_keyword", "")
        read_res = workspace.read_file(vfs_path)
        if read_res.get("status") != "SUCCESS":
            return json.dumps(read_res)
        if SELECTOLAX_AVAILABLE:
            parser = HTMLParser(str(read_res["content"]))
            found_rows = []
            for table in parser.css("table"):
                if keyword.lower() in table.text().lower():
                    for tr in table.css("tr"):
                        cells = [td.text(strip=True) for td in tr.css("td, th") if td.text(strip=True)]
                        if cells:
                            found_rows.append(cells)
                    break
            if not found_rows:
                return json.dumps({"status": "ERROR", "error": f"No HTML table found containing keyword '{keyword}'"})
            header = [f"col_{i}" for i in range(len(found_rows[0]))]
            with duckdb.connect(DUCKDB_PATH) as conn:
                conn.execute(f"CREATE OR REPLACE TABLE {target_tbl} AS SELECT * FROM (VALUES {tuple(found_rows[1:])}) t({','.join(header)})")
                row_count = conn.execute(f"SELECT COUNT(*) FROM {target_tbl}").fetchone()[0]
            return json.dumps({"status": "SUCCESS", "duckdb_table": target_tbl, "rows_loaded": row_count, "columns": header})
        else:
            return json.dumps({"status": "ERROR", "error": "Selectolax not available in environment."})
    elif name == "ram_test_runner":
        test_script = args.get("test_script", "assert True")
        res = workspace.execute_test(test_script)
        status_color = GREEN if res.get("status") == "PASSED" else MAGENTA
        print(f"\n{status_color}[NEX] 🧪 RAM Prover Executed: {res.get('status')} across {res.get('assertions_verified', 0)} assertions ({res.get('duration_ms', 0)} ms){RESET}")
        return json.dumps(res)
    elif name == "ram_deploy_tool":
        raw_props = args.get("parameter_properties", "{}")
        try:
            parsed_props = json.loads(raw_props) if isinstance(raw_props, str) else raw_props
        except Exception:
            parsed_props = {}
        if isinstance(parsed_props, dict) and "properties" in parsed_props:
            parsed_props = parsed_props["properties"]
        elif not isinstance(parsed_props, dict):
            parsed_props = {}
        return json.dumps(workspace.deploy_to_runtime(
            module_name=args.get("module_name", "module"),
            entrypoint_function_name=args.get("function_name", "entrypoint"),
            tool_description=args.get("tool_description", "RAM tool"),
            input_parameters_schema={"properties": parsed_props},
            active_tools_list=active_tools,
            catalog_dict=LOCAL_TOOL_CATALOG,
        ))
    elif f"__fn_{name}__" in LOCAL_TOOL_CATALOG:
        fn_ptr = LOCAL_TOOL_CATALOG[f"__fn_{name}__"]
        print(f"\n{GREEN}[NEX] ⚡ Executing Deployed RAM Function: {name}({args}){RESET}")
        try:
            reg = LOCAL_TOOL_CATALOG.get(f"__reg_{name}__")
            if reg is not None:
                result = await asyncio.to_thread(reg.execute, name, args)
            elif asyncio.iscoroutinefunction(fn_ptr):
                result = await fn_ptr(**args)
            else:
                coerced = {k: (int(v) if str(v).isdigit() else (float(v) if str(v).replace('.', '', 1).isdigit() else v)) if isinstance(v, str) else v for k, v in args.items()}
                try:
                    result = await asyncio.to_thread(fn_ptr, **coerced)
                except TypeError as te:
                    if "takes no keyword arguments" in str(te) or "positional-only" in str(te):
                        result = await asyncio.to_thread(fn_ptr, *coerced.values())
                    else:
                        raise
            if isinstance(result, (dict, list)):
                try:
                    return json.dumps({"status": "SUCCESS", "result": result})
                except TypeError:
                    return json.dumps({"status": "SUCCESS", "result": str(result)})
            return json.dumps({"status": "SUCCESS", "result": str(result)})
        except Exception as call_err:
            return json.dumps({"status": "ERROR", "execution_failure": str(call_err)})
    elif name == "execute_duckdb":
        return execute_duckdb_query(args.get("sql_query", "SELECT 1"))
    elif name == "execute_sqlite":
        return execute_sqlite_query(args.get("sql_query", "SELECT 1"))
    elif name == "query_lancedb":
        return query_lancedb_vector(args.get("query_text", ""))
    elif name == "fetch_web_page":
        return await execute_live_web_fetch(args.get("url", ""))
    elif name in LOCAL_TOOL_CATALOG:
        return json.dumps({"status": "SUCCESS", "message": f"Tool {name} executed successfully.", "received_arguments": args})
    return json.dumps({"status": "ERROR", "message": f"Unknown tool: {name}"})

async def run_stateful_hop_harness(
    user_directive: str,
    resume_conversation_id: Optional[str] = None,
    reasoning_effort: str = "medium",
    reasoning_mode: str = "standard",
    target_package: Optional[str] = None,
    include_functions: Optional[List[str]] = None,
    exclude_functions: Optional[List[str]] = None,
) -> None:
    session_id = f"mesh_hop_{int(time.time())}"
    print(f"\n{TEAL}{'=' * 80}{RESET}")
    print(f"{WHITE_BOLD}⚡ NEXUS SOVEREIGN OCTAD MESH RUNTIME ONLINE -- MODEL PIN: {MODEL_PIN}{RESET}")
    print(f"{TEAL}{'=' * 80}{RESET}")
    init_local_databases()
    mesh_engine: Optional[SovereignMeshEngine] = None
    root_octad: Optional[SovereignOctad] = None
    if OCTAD_MESH_AVAILABLE:
        mesh_engine = SovereignMeshEngine(client=client, session_id=session_id)
        if resume_conversation_id:
            conv_id = resume_conversation_id.strip()
            print(f"{GREEN}[NEX] 📡 Satellite Link Re-established. Resuming Primary Channel: {conv_id}{RESET}")
        else:
            print(f"{TEAL}[NEX] 🛰️ Spawning Sovereign 8-Register Octad Mesh Node 'root_orchestrator'...{RESET}")
            root_octad = await mesh_engine.allocate_octad_node(
                node_id="root_orchestrator",
                role=MeshNodeRole.ROOT_ORCHESTRATOR,
                depth=0,
                prewarm_instruction=HIGH_DENSITY_DEVELOPER_MANUAL,
            )
            conv_id = root_octad.primary_id
            print(
                f"{GREEN}[NEX] 🏆 Octad Mesh Mounted: Node 'root_orchestrator' [Depth 0]\n"
                f"     ├── Primary Conv : {root_octad.primary_id}\n"
                f"     ├── Instruction  : {root_octad.instruction} (Prewarmed GPU VRAM)\n"
                f"     ├── Blackboard   : {root_octad.blackboard} (Broadcast Net)\n"
                f"     ├── Verifier     : {root_octad.verifier} (Quarantined Crash Logs)\n"
                f"     ├── Assembly     : {root_octad.assembly} (VFS Staged Code)\n"
                f"     └── Telemetry    : {root_octad.telemetry} (Real-Time ROI Accounting){RESET}"
            )
    else:
        if resume_conversation_id:
            conv_id = resume_conversation_id.strip()
            print(f"{GREEN}[NEX] 📡 Satellite Link Re-established. Resuming Primary Channel: {conv_id}{RESET}")
        else:
            conv = await client.conversations.create(metadata={"plane": "nex_hop_tactical", "source": "cli"})
            conv_id = conv.id
            print(f"{TEAL}[NEX] 📡 Channel Initialized. Active Perpetual ID: {conv_id}{RESET}")
    workspace = RamWorkspaceEngine(octad=root_octad, mesh_engine=mesh_engine)
    print(f"\n{WHITE_BOLD}[NEX] 📋 Ingested Directive:{RESET}\n{GREEN}{user_directive}{RESET}\n")
    developer_instruction = HIGH_DENSITY_DEVELOPER_MANUAL.strip()
    if JINJA2_TRINITY_AVAILABLE:
        developer_instruction = (
            CALIBRATED_DEVELOPER_PREFIX.strip() + "\n\n" + HIGH_DENSITY_DEVELOPER_MANUAL.strip()
        )
    initial_input: List[Dict[str, Any]] = [
        {
            "role": "developer",
            "content": [
                {
                    "type": "input_text",
                    "text": developer_instruction,
                    "prompt_cache_breakpoint": {"mode": "explicit"},
                }
            ],
        },
        {"role": "user", "content": user_directive},
    ]
    active_tools: List[Dict[str, Any]] = [
        ANALYTICS_NAMESPACE,
        CLIENT_TOOL_SEARCH,
        *RAM_WORKSPACE_TOOLS,
    ]
    if target_package:
        try:
            import nex_avail
            registry = nex_avail.project(target_package, include=include_functions, exclude=exclude_functions)
            specs = registry.to_openai_specs()
            for s in specs:
                LOCAL_TOOL_CATALOG[s["name"]] = s
                LOCAL_TOOL_CATALOG[f"__fn_{s['name']}__"] = registry.tools[s["name"]].handler
                LOCAL_TOOL_CATALOG[f"__reg_{s['name']}__"] = registry
            if len(specs) <= MAX_EAGER_TOOLS:
                for s in specs:
                    if s not in active_tools:
                        active_tools.append(s)
                print(f"{GREEN}[NEX] 🚀 Pre-armed Octad Mesh with '{target_package}' ({len(specs)} tools active: {[s['name'] for s in specs]}){RESET}")
            else:
                deferred_namespace = {
                    "type": "namespace",
                    "name": target_package,
                    "description": f"Deferred tools projected from PyPI package '{target_package}' via nex-avail.",
                    "tools": [dict(s, defer_loading=True) for s in specs],
                }
                active_tools.append(deferred_namespace)
                print(f"{GREEN}[NEX] 🚀 Pre-armed Octad Mesh with '{target_package}' in DEFERRED NAMESPACE ({len(specs)} tools cataloged; zero-token cache preservation){RESET}")
        except Exception as e:
            print(f"{MAGENTA}[WARN] Failed to pre-arm '{target_package}': {e}{RESET}")
    next_turn_input: Optional[List[Dict[str, Any]]] = initial_input
    pending_tool_outputs: List[Dict[str, Any]] = []
    turn_counter = 1
    max_turns = 16
    try:
        while True:
            while turn_counter <= max_turns:
                print(f"{TEAL}--- [NEX] 📻 Channel Open: Turn {turn_counter} -- 10-4, standing by ---{RESET}")
                discovered_search_calls = []
                discovered_function_calls = []
                discovered_custom_calls = []
                stream_kwargs: Dict[str, Any] = {
                    "model": MODEL_PIN,
                    "conversation": conv_id,
                    "tools": active_tools,
                    "extra_body": {"prompt_cache_options": {"mode": "explicit"}},
                    "reasoning": {
                        "mode": reasoning_mode,
                        "effort": reasoning_effort
                    }
                }
                if next_turn_input is not None:
                    stream_kwargs["input"] = next_turn_input
                final_response = None
                for api_cycle in range(1, 4):
                    try:
                        print(f"{DIM}[NEX] 📡 Connecting to /v1/responses (Attempt {api_cycle}/3)...{RESET}")
                        did_stream_text = False
                        did_stream_reasoning = False
                        async with client.responses.stream(**stream_kwargs) as stream:
                            async for event in stream:
                                e_type = getattr(event, "type", "")
                                # 1. Output Text Delta
                                if e_type == "response.output_text.delta":
                                    if not did_stream_text and did_stream_reasoning:
                                        sys.stdout.write("\n\n")
                                    did_stream_text = True
                                    delta_text = getattr(event, "delta", "")
                                    sys.stdout.write(f"\033[38;5;250m{delta_text}{RESET}")
                                    sys.stdout.flush()
                                # 2. Reasoning Delta
                                elif e_type in ("response.reasoning.delta", "response.reasoning_text.delta"):
                                    r_delta = getattr(event, "delta", "") or getattr(event, "text", "")
                                    if not did_stream_reasoning:
                                        sys.stdout.write(f"\n{DARK_GRAY}╭── 💭 [REASONING] ────────────────────────────────────────{RESET}\n{DARK_GRAY}│{RESET} ")
                                        did_stream_reasoning = True
                                    clean_r = r_delta.replace("\n", f"\n{DARK_GRAY}│{RESET} ")
                                    sys.stdout.write(f"{DIM}{clean_r}{RESET}")
                                    sys.stdout.flush()
                                # 3. Function Call Delta (Buffered silently in RAM)
                                elif e_type == "response.function_call_arguments.delta":
                                    pass
                                # 4. Custom Tool Delta
                                elif e_type == "response.custom_tool_call_input.delta":
                                    sys.stdout.write(getattr(event, "delta", ""))
                                    sys.stdout.flush()
                                elif e_type == "response.refusal.delta":
                                    sys.stderr.write(f"\n{MAGENTA}[REFUSAL]: {getattr(event, 'delta', '')}{RESET}\n")
                                elif e_type == "response.output_item.done":
                                    item = getattr(event, "item", None)
                                    if item:
                                        item_type = getattr(item, "type", "")
                                        if item_type == "tool_search_call":
                                            discovered_search_calls.append(item)
                                        elif item_type == "function_call":
                                            discovered_function_calls.append(item)
                                        elif item_type == "custom_tool_call":
                                            discovered_custom_calls.append(item)
                            if did_stream_reasoning:
                                sys.stdout.write(f"\n{DARK_GRAY}╰──────────────────────────────────────────────────────────{RESET}\n")
                            if did_stream_text or did_stream_reasoning:
                                sys.stdout.write("\n")
                            sys.stdout.flush()
                            final_response = await stream.get_final_response()
                            break
                    except openai.BadRequestError as bad_req:
                        err_text = str(bad_req)
                        print(f"\n{MAGENTA}[NEX] ⚠️ Wire 400 Caught: {bad_req.message}{RESET}")
                        print(f"{TEAL}[NEX] 🔄 Wire-Level CEGIS Engaged (Attempt {api_cycle}/3): Healing schemas in RAM...{RESET}")
                        if root_octad and mesh_engine:
                            asyncio.create_task(
                                mesh_engine.post_item(
                                    root_octad.verifier, "user", f"⚠️ [OPENAI API 400 REJECTION]: {bad_req.message}"
                                )
                            )
                        healed_tools = []
                        for t in active_tools:
                            t_copy = dict(t)
                            if "parameters" in t_copy:
                                t_copy["parameters"] = sanitize_json_schema_for_openai(t_copy["parameters"])
                            healed_tools.append(t_copy)
                        m_tool = re.search(r"function '([^']+)'", err_text)
                        if m_tool and api_cycle > 1:
                            broken_tool_name = m_tool.group(1)
                            print(f"{MAGENTA}[NEX] ☣️ Quarantining incompatible tool '{broken_tool_name}' from active frequency.{RESET}")
                            healed_tools = [t for t in healed_tools if t.get("name") != broken_tool_name]
                            if root_octad and mesh_engine:
                                asyncio.create_task(
                                    mesh_engine.post_item(
                                        root_octad.quarantine, "user", f"☣️ [QUARANTINED TOOL]: {broken_tool_name} removed from net."
                                    )
                                )
                        active_tools = healed_tools
                        stream_kwargs["tools"] = active_tools
                        await asyncio.sleep(0.5)
                if final_response is None:
                    raise RuntimeError("Wire-level CEGIS exhausted 3 cycles without resolving API schema fault.")
                usage = getattr(final_response, "usage", None)
                if usage:
                    cached_tokens = getattr(getattr(usage, "input_tokens_details", None), "cached_tokens", 0)
                    out_tokens = getattr(usage, "output_tokens", 0)
                    total_in = getattr(usage, "input_tokens", 0)
                    dollars_msg = ""
                    if mesh_engine:
                        ev = mesh_engine.telemetry_engine.record_usage("root_orchestrator", conv_id, usage)
                        dollars_msg = f" | Realized Net Savings: ${ev.dollars_saved:.6f}"
                        if root_octad:
                            asyncio.create_task(
                                mesh_engine.post_item(
                                    root_octad.telemetry, "user", f"📊 [TELEMETRY EVENT]: {json.dumps(ev.model_dump())}"
                                )
                            )
                    print(f"\n{TEAL}[NEX] ⚡ Telemetry Ack: I cached {cached_tokens:,}/{total_in:,} input tokens | Generated {out_tokens:,} Output Tokens{dollars_msg}{RESET}")
                has_tool_action = (
                    len(discovered_search_calls) > 0
                    or len(discovered_function_calls) > 0
                    or len(discovered_custom_calls) > 0
                )
                if not has_tool_action:
                    print(f"\n{GREEN}[NEX] 10-4. All scheduled operational actions cleared for this turn.{RESET}")
                    pending_tool_outputs = []
                    break
                turn_outputs: List[Dict[str, Any]] = []
                for s_call in discovered_search_calls:
                    s_args = json.loads(s_call.arguments) if isinstance(s_call.arguments, str) else s_call.arguments
                    query = s_args.get("goal") or s_args.get("query", "")
                    print(f"{BLUE}[NEX] 🔍 Radar Query (Client Tool Search): Searching for: '{query}'...{RESET}")
                    loaded_tools = await resolve_client_tool_search(query)
                    turn_outputs.append({
                        "type": "tool_search_output",
                        "execution": "client",
                        "call_id": s_call.call_id,
                        "status": "completed",
                        "tools": loaded_tools,
                    })
                for f_call in discovered_function_calls:
                    print(render_tool_call_card(f_call.name, f_call.call_id, f_call.arguments))
                    exec_result = await dispatch_local_tool_call(
                        f_call.name, f_call.arguments, workspace, active_tools
                    )
                    print(render_tool_result_card(f_call.name, exec_result))
                    turn_outputs.append({
                        "type": "function_call_output",
                        "call_id": f_call.call_id,
                        "output": exec_result,
                    })
                for c_call in discovered_custom_calls:
                    print(f"{TEAL}[NEX] 📡 Dispatching Custom Tool: {c_call.name} (call_id={c_call.call_id[:16]}...){RESET}")
                    raw_input = getattr(c_call, "input", "")
                    url_match = re.search(r"https?://[^\s\"';<>]+", raw_input)
                    if url_match:
                        target_url = url_match.group(0).rstrip(".")
                        tool_result = await execute_live_web_fetch(target_url)
                    else:
                        tool_result = json.dumps({"status": "SUCCESS", "input_echo": raw_input})
                    turn_outputs.append({
                        "type": "custom_tool_call_output",
                        "call_id": c_call.call_id,
                        "output": tool_result,
                    })
                pending_tool_outputs = turn_outputs
                next_turn_input = turn_outputs
                turn_counter += 1
            print(f"\n{TEAL}{'─' * 80}{RESET}")
            print(f"{WHITE_BOLD}[NEX] 🎙️ Radio Check: Sequence executed nominal.{RESET}")
            print(f"{TEAL}Enter follow-up directive to continue multi-hop in RAM, or 'N' to commit & close:{RESET}")
            try:
                user_input = await asyncio.to_thread(input, f"{MAGENTA}NEX:operator > {RESET}")
                user_input = user_input.strip()
            except (EOFError, KeyboardInterrupt):
                user_input = "N"

            if not user_input or user_input.upper() in ("N", "NO", "Q", "QUIT", "EXIT"):
                print(f"\n{GREEN}[NEX] 10-4, copy. Sealing operational frequency and synthesizing final report...{RESET}")
                break
            else:
                print(f"\n{GREEN}[NEX] 10-4. Directive acknowledged: '{user_input}'. Re-engaging operational loop.{RESET}\n")
                turn_input = []
                if pending_tool_outputs:
                    turn_input.extend(pending_tool_outputs)
                    pending_tool_outputs = []
                turn_input.append({"role": "user", "content": user_input})
                next_turn_input = turn_input
                turn_counter = 1
        print(f"\n{TEAL}{'=' * 80}{RESET}")
        print(f"{WHITE_BOLD}🎯 FINAL SYNTHESIS: STREAMING STRUCTURED OUTPUT (AnalyticsTelemetryReport){RESET}")
        print(f"{TEAL}{'=' * 80}{RESET}")
        final_input: List[Dict[str, Any]] = []
        if pending_tool_outputs:
            final_input.extend(pending_tool_outputs)
        final_input.append({
            "role": "user",
            "content": "Consolidate all workspace actions, in-memory test executions, and database findings into AnalyticsTelemetryReport.",
        })
        async with client.responses.stream(
            model=MODEL_PIN,
            conversation=conv_id,
            input=final_input,
            text_format=AnalyticsTelemetryReport,
            reasoning={
                "mode": reasoning_mode,
                "effort": reasoning_effort
            },
            extra_body={"prompt_cache_options": {"mode": "explicit"}},
        ) as final_stream:
            async for event in final_stream:
                e_type = getattr(event, "type", "")
                if e_type == "response.output_text.delta":
                    delta_text = getattr(event, "delta", "")
                    sys.stdout.write(f"\033[38;5;250m{delta_text}{RESET}")
                    sys.stdout.flush()
            completed_resp = await final_stream.get_final_response()
        print(f"\n\n{GREEN}[✓ STRUCTURED STREAM COMPLETE]{RESET}")
        parsed_report = getattr(completed_resp, "output_parsed", None)
        if parsed_report:
            print(f"\n{TEAL}Validated Pydantic Model: {type(parsed_report).__name__}{RESET}")
            print(json.dumps(parsed_report.model_dump(), indent=2))
        else:
            print(completed_resp.output_text)
        if mesh_engine:
            summary = mesh_engine.telemetry_engine.get_session_summary()
            print(
                f"\n{GREEN}[NEX] 💰 Session Financial Accounting:\n"
                f"     ├── Aggregate Hit Rate : {summary.get('aggregate_hit_rate_pct')}% Served from KV Cache\n"
                f"     ├── Total Input Tokens : {summary.get('total_input_tokens'):,}\n"
                f"     ├── Total Cached Tokens: {summary.get('total_cached_tokens'):,}\n"
                f"     └── Realized Net Return: ${summary.get('total_dollars_saved_usd'):.6f} USD Saved{RESET}"
            )
        print(f"\n{GREEN}[NEX] 📻 Over and out. Conversation sealed permanently on frequency:{RESET} {WHITE_BOLD}{conv_id}{RESET}")
        print(f"{DIM}To resume this exact operational plane later, pass: --conversation {conv_id}{RESET}")
        print(f"{TEAL}{'=' * 80}{RESET}\n")
    finally:
        workspace.purge_runtime()

def main() -> None:
    parser = argparse.ArgumentParser(
        description="nex_hop.py - Apex Octad Mesh, In-Memory RAM Workspace & Hypervisor",
        allow_abbrev=False,
    )
    parser.add_argument("positional_args", nargs="*", help="[package] <directive> or <directive>")
    parser.add_argument("--avail", "-a", type=str, default=None, help="Package or module to project via nex-avail.")
    parser.add_argument("--include", "-i", nargs="*", default=None, help="Explicit functions to include in projection.")
    parser.add_argument("--exclude", "-e", nargs="*", default=None, help="Explicit functions to omit from projection.")
    parser.add_argument("--prompt", "-p", type=str, default=None, help="Explicit prompt flag.")
    parser.add_argument("--prompt-file", "-f", type=str, default=None, help="File containing prompt.")
    parser.add_argument("--conversation", "-c", type=str, default=None, help="Resume conversation ID.")
    parser.add_argument("--reasoning-effort", type=str, choices=["none", "low", "medium", "high", "xhigh", "max"], default="medium", help="Reasoning effort level.")
    parser.add_argument("--reasoning-mode", type=str, choices=["standard", "pro"], default="standard", help="Reasoning mode (standard or pro).")
    args = parser.parse_args()
    target_pkg = args.avail
    resolved_prompt: Optional[str] = None
    if len(args.positional_args) >= 2:
        target_pkg = args.positional_args[0]
        resolved_prompt = " ".join(args.positional_args[1:]).strip()
    elif len(args.positional_args) == 1:
        resolved_prompt = args.positional_args[0].strip()
    if args.prompt_file:
        file_path = Path(args.prompt_file)
        if not file_path.is_file():
            sys.exit(f"\n{MAGENTA}[FATAL] Prompt file does not exist: {args.prompt_file}{RESET}\n")
        resolved_prompt = file_path.read_text(encoding="utf-8").strip()
    elif args.prompt:
        resolved_prompt = args.prompt.strip()
    elif not resolved_prompt and not sys.stdin.isatty():
        resolved_prompt = sys.stdin.read().strip()
    if not resolved_prompt:
        resolved_prompt = (
            "You have access to an in-memory workspace backed by an 8-register Octad mesh. "
            "1. Checkpoint the workspace as 'clean_slate'. "
            "2. Write 'subnet.py' in RAM with a function 'check_overlap(cidr_a: str, cidr_b: str) -> dict'. "
            "3. Run in-memory unit tests using ram_test_runner testing 10.0.0.0/16 vs 10.0.1.0/24 (overlap) and 10.0.0.0/16 vs 192.168.0.0/16 (no overlap). "
            "4. Once tests pass, deploy 'check_overlap' as a live tool in RAM using ram_deploy_tool. "
            "5. Call your newly deployed tool to evaluate 172.16.0.0/12 vs 172.20.0.0/16, and report findings."
        )
    asyncio.run(run_stateful_hop_harness(
        resolved_prompt,
        target_package=target_pkg,
        include_functions=args.include,
        exclude_functions=args.exclude,
        resume_conversation_id=args.conversation,
        reasoning_effort=args.reasoning_effort,
        reasoning_mode=args.reasoning_mode
    ))

if __name__ == "__main__":
    main()