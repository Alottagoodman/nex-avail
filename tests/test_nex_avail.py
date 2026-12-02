"""
tests/test_nex_avail.py - Full Verification Matrix for nex-avail.
"""
from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path
from typing import Dict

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


def sum_kv_values(mapping: Dict[str, str]) -> int:
    """Consumes a dynamic dict projected as KV-pair array in strict mode."""
    return sum(int(v) for v in mapping.values())


class TestNexAvailCore(unittest.TestCase):
    def test_project_callable_and_multi_provider(self) -> None:
        tool = _comp.compile_callable("calculator", sample_calculator)
        self.assertIsNotNone(tool)
        self.assertEqual(tool.name, "calculator")
        self.assertEqual(len(tool.parameters), 3)

        spec = tool.to_openai_spec()
        self.assertEqual(spec["type"], "function")
        self.assertTrue(spec["strict"])
        self.assertFalse(spec["parameters"]["additionalProperties"])

        anth = tool.to_anthropic_spec()
        self.assertIn("input_schema", anth)
        gem = tool.to_gemini_spec()
        self.assertIn("parameters", gem)

    def test_strict_dict_kv_rehydration(self) -> None:
        tool = _comp.compile_callable("sum_kv_values", sum_kv_values)
        spec = tool.to_openai_spec()
        prop = spec["parameters"]["properties"]["mapping"]
        self.assertEqual(prop["type"], "array")
        self.assertEqual(prop["items"]["required"], ["key", "value"])

        reg = _comp.ProjectedToolRegistry(target_name="kv_test", tools={"sum_kv_values": tool})
        res = reg.execute("sum_kv_values", {"mapping": [{"key": "a", "value": "10"}, {"key": "b", "value": "25"}]})
        self.assertEqual(res, 35)

    def test_optional_kwarg_pruning(self) -> None:
        tool = _comp.compile_callable("distance", dummy_sequence_matcher)
        self.assertEqual([p.name for p in tool.parameters], ["s1", "s2"])
        self.assertEqual(tool.handler(s1="ATCG", s2="ATGG"), 8)

    def test_project_module_math(self) -> None:
        registry = nex_avail.project("math", include=["sqrt", "sin", "cos", "factorial"])
        self.assertEqual(len(registry.tools), 4)
        self.assertEqual(registry.execute("factorial", {"x": 5}), 120)
        self.assertEqual(registry.execute("sqrt", {"x": 256}), 16.0)

    def test_parent_proxy_exports(self) -> None:
        self.assertTrue(hasattr(nex_avail, "project_target"))
        self.assertTrue(hasattr(nex_avail, "compile_callable"))
        self.assertTrue(hasattr(_comp, "ProjectedToolRegistry"))


class TestNexAvailCLI(unittest.TestCase):
    def setUp(self) -> None:
        self.cli_path = Path(__file__).resolve().parent.parent / "nex_avail.py"

    def test_cli_summary(self) -> None:
        proc = subprocess.run([sys.executable, str(self.cli_path), "math", "--include", "sqrt", "sin"], capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("PROJECTED TOOLS", proc.stdout)

    def test_cli_openai_format(self) -> None:
        proc = subprocess.run([sys.executable, str(self.cli_path), "math", "--include", "sqrt", "--format", "openai"], capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        specs = json.loads(proc.stdout)
        self.assertTrue(specs[0]["strict"])

    def test_cli_json_format(self) -> None:
        proc = subprocess.run([sys.executable, str(self.cli_path), "math", "--include", "factorial", "--format", "json"], capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(json.loads(proc.stdout)["tool_count"], 1)


if __name__ == "__main__":
    unittest.main()