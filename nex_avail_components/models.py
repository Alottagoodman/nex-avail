"""
nex_avail_components/models.py - DPv2-IS Tool Specifications and Multi-Provider Contracts.
Supports OpenAI Strict (with KV-array dict rehydration), Anthropic input_schema, and Gemini declarations.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional


@dataclass
class ToolParameter:
    name: str
    type_str: str
    json_type: str
    description: str
    required: bool = True
    enum_values: Optional[List[str]] = None
    items_type: Optional[str] = None
    is_kv_dict: bool = False


def _kv_array_schema(description: str) -> Dict[str, Any]:
    return {
        "type": "array",
        "description": f"{description} (Encoded as key-value pairs for strict schema compliance)",
        "items": {
            "type": "object",
            "properties": {
                "key": {"type": "string", "description": "Dictionary key"},
                "value": {"type": "string", "description": "Dictionary value"},
            },
            "required": ["key", "value"],
            "additionalProperties": False,
        },
    }


@dataclass
class ProjectedTool:
    name: str
    description: str
    handler: Callable[..., Any]
    parameters: List[ToolParameter] = field(default_factory=list)

    def _build_properties(self) -> tuple[Dict[str, Any], List[str]]:
        properties: Dict[str, Any] = {}
        required_keys: List[str] = []

        for p in self.parameters:
            if p.is_kv_dict or p.json_type == "object":
                properties[p.name] = _kv_array_schema(p.description or f"Parameter {p.name}")
            else:
                prop: Dict[str, Any] = {
                    "type": p.json_type,
                    "description": p.description or f"Parameter {p.name}",
                }
                if p.enum_values:
                    prop["enum"] = p.enum_values
                if p.json_type == "array":
                    prop["items"] = {"type": p.items_type or "string"}
                properties[p.name] = prop
            required_keys.append(p.name)

        return properties, required_keys

    def to_openai_spec(self) -> Dict[str, Any]:
        """Compiles strict DPv2-IS OpenAI Structured Outputs tool definition."""
        properties, required_keys = self._build_properties()
        return {
            "type": "function",
            "name": self.name,
            "description": self.description or f"Executes {self.name}",
            "strict": True,
            "parameters": {
                "type": "object",
                "properties": properties,
                "required": required_keys,
                "additionalProperties": False,
            },
        }

    def to_anthropic_spec(self) -> Dict[str, Any]:
        """Compiles Anthropic Messages API tool definition."""
        properties, required_keys = self._build_properties()
        return {
            "name": self.name,
            "description": self.description or f"Executes {self.name}",
            "input_schema": {
                "type": "object",
                "properties": properties,
                "required": required_keys,
            },
        }

    def to_gemini_spec(self) -> Dict[str, Any]:
        """Compiles Google Gemini FunctionDeclaration-compatible tool definition."""
        properties, required_keys = self._build_properties()
        return {
            "name": self.name,
            "description": self.description or f"Executes {self.name}",
            "parameters": {
                "type": "object",
                "properties": properties,
                "required": required_keys,
            },
        }


@dataclass
class ProjectedToolRegistry:
    target_name: str
    tools: Dict[str, ProjectedTool] = field(default_factory=dict)
    has_nex_heal: bool = False
    sandbox_enabled: bool = False

    def to_openai_specs(self) -> List[Dict[str, Any]]:
        return [t.to_openai_spec() for t in self.tools.values()]

    def to_anthropic_specs(self) -> List[Dict[str, Any]]:
        return [t.to_anthropic_spec() for t in self.tools.values()]

    def to_gemini_specs(self) -> List[Dict[str, Any]]:
        return [t.to_gemini_spec() for t in self.tools.values()]

    def execute(self, tool_name: str, arguments: Any) -> Any:
        if tool_name not in self.tools:
            raise KeyError(f"Tool '{tool_name}' not found in projected registry.")
        tool = self.tools[tool_name]

        if isinstance(arguments, str):
            try:
                kwargs = json.loads(arguments) if arguments.strip() else {}
            except Exception:
                kwargs = {"input": arguments}
        elif isinstance(arguments, dict):
            kwargs = dict(arguments)
        else:
            kwargs = {}

        # Rehydrate strict-mode KV-pair arrays back into native Python dicts
        kv_params = {p.name for p in tool.parameters if p.is_kv_dict or p.json_type == "object"}
        for k in kv_params:
            if k in kwargs and isinstance(kwargs[k], list):
                rehydrated: Dict[str, Any] = {}
                for item in kwargs[k]:
                    if isinstance(item, dict) and "key" in item:
                        rehydrated[item["key"]] = item.get("value")
                kwargs[k] = rehydrated

        try:
            return tool.handler(**kwargs)
        except TypeError as err:
            err_msg = str(err).lower()
            if "takes no keyword arguments" in err_msg or "positional-only" in err_msg:
                return tool.handler(*kwargs.values())
            raise

    def to_dict(self) -> Dict[str, Any]:
        return {
            "target": self.target_name,
            "tool_count": len(self.tools),
            "shields": {
                "nex_heal": self.has_nex_heal,
                "nex_box": self.sandbox_enabled,
            },
            "tools": [t.to_openai_spec() for t in self.tools.values()],
        }