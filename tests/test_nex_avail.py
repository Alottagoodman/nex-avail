"""
tests/test_nex_avail.py - Full Verification Matrix for nex-avail.
Validates:
1. Dynamic reflection over standard libraries and custom callables.
2. C-extension positional-only argument tolerance (math.factorial, math.sqrt).
3. DPv2-IS strict JSON schema emission.
4. Execution dispatch and parameter unpacking.
5. CLI subprocess execution across summary, json, and openai formats.
6. Module-scoped sympification isolation (strings stay strings unless sympy).
7. Optional kwarg pruning when mandatory positionals are present.
"""
from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

import nex_avail
import nex_avail_components as _comp


def sample_calculator(a: int, b: int, operation: str = "add") -> int:
    """Executes arithmetic operations on two numbers."""
    if operation == "add":
        return a + b
    if operation == "multiply":
        return a * b
    return a - b


def dummy_sequence_matcher(s1: str, s2: str, weights: tuple = (1, 1, 1), processor: str = None) -> int:
    """Simulates C-extension like Levenshtein.distance with optional flags."""
    assert isinstance(s1, str), f"s1 must be str, got {type(s1)}"
    assert isinstance(s2, str), f"s2 must be str, got {type(s2)}"
    return len(s1) + len(s2)


class TestNexAvailCore(unittest.TestCase):
    def test_project_callable(self) -> None:
        tool = _comp.compile_callable("calculator", sample_calculator)
        self.assertIsNotNone(tool)
        self.assertEqual(tool.name, "calculator")
        self.assertEqual(len(tool.parameters), 3)

        spec = tool.to_openai_spec()
        self.assertEqual(spec["type"], "function")
        self.assertEqual(spec["name"], "calculator")
        self.assertTrue(spec["strict"])

        schema = spec["parameters"]
        self.assertFalse(schema["additionalProperties"])
        self.assertIn("a", schema["properties"])
        self.assertIn("b", schema["properties"])
        self.assertIn("operation", schema["properties"])
        self.assertEqual(set(schema["required"]), {"a", "b", "operation"})

    def test_optional_kwarg_pruning(self) -> None:
        """Verifies optional kwargs with defaults are pruned when positionals are present."""
        tool = _comp.compile_callable("distance", dummy_sequence_matcher)
        self.assertIsNotNone(tool)
        self.assertEqual(tool.name, "distance")
        param_names = [p.name for p in tool.parameters]
        # Only s1 and s2 should be exposed; weights and processor pruned
        self.assertEqual(param_names, ["s1", "s2"])

        # Execute call with native str; proves no SymPy Symbol conversion
        res = tool.handler(s1="ATCG", s2="ATGG")
        self.assertEqual(res, 8)

    def test_project_module_math(self) -> None:
        registry = nex_avail.project("math", include=["sqrt", "sin", "cos", "factorial"])
        self.assertEqual(len(registry.tools), 4)
        self.assertIn("sqrt", registry.tools)
        self.assertIn("factorial", registry.tools)

        specs = registry.to_openai_specs()
        self.assertEqual(len(specs), 4)

        res = registry.execute("factorial", {"x": 5})
        self.assertEqual(res, 120)

        res_sqrt = registry.execute("sqrt", {"x": 256})
        self.assertEqual(res_sqrt, 16.0)

    def test_parent_proxy_exports(self) -> None:
        self.assertTrue(hasattr(nex_avail, "project_target"))
        self.assertTrue(hasattr(nex_avail, "compile_callable"))
        self.assertTrue(hasattr(_comp, "ProjectedToolRegistry"))


class TestNexAvailCLI(unittest.TestCase):
    def setUp(self) -> None:
        self.cli_path = Path(__file__).resolve().parent.parent / "nex_avail.py"

    def test_cli_summary(self) -> None:
        proc = subprocess.run(
            [sys.executable, str(self.cli_path), "math", "--include", "sqrt", "sin"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc.returncode, 0, f"CLI stderr: {proc.stderr}")
        self.assertIn("PROJECTED TOOLS", proc.stdout)
        self.assertIn("sqrt", proc.stdout)

    def test_cli_openai_format(self) -> None:
        proc = subprocess.run(
            [sys.executable, str(self.cli_path), "math", "--include", "sqrt", "--format", "openai"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc.returncode, 0, f"CLI stderr: {proc.stderr}")
        specs = json.loads(proc.stdout)
        self.assertIsInstance(specs, list)
        self.assertEqual(specs[0]["name"], "sqrt")
        self.assertTrue(specs[0]["strict"])

    def test_cli_json_format(self) -> None:
        proc = subprocess.run(
            [sys.executable, str(self.cli_path), "math", "--include", "factorial", "--format", "json"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc.returncode, 0, f"CLI stderr: {proc.stderr}")
        data = json.loads(proc.stdout)
        self.assertEqual(data["target"], "math")
        self.assertEqual(data["tool_count"], 1)


if __name__ == "__main__":
    unittest.main()