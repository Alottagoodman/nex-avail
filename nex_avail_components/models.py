"""
nex_avail_components/models.py - DPv2-IS Tool Specifications and Contracts.
Guarantees full compatibility with OpenAI Structured Outputs and Responses streaming.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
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


@dataclass
class ProjectedTool:
    name: str
    description: str
    handler: Callable[..., Any]
    parameters: List[ToolParameter] = field(default_factory=list)

    def to_openai_spec(self) -> Dict[str, Any]:
        """Compiles strict DPv2-IS OpenAI Structured Outputs tool definition."""
        properties: Dict[str, Any] = {}
        required_keys: List[str] = []

        for p in self.parameters:
            prop: Dict[str, Any] = {
                "type": p.json_type,
                "description": p.description or f"Parameter {p.name}",
            }
            if p.enum_values:
                prop["enum"] = p.enum_values
            if p.json_type == "array" and p.items_type:
                prop["items"] = {"type": p.items_type}

            properties[p.name] = prop
            required_keys.append(p.name)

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


@dataclass
class ProjectedToolRegistry:
    target_name: str
    tools: Dict[str, ProjectedTool] = field(default_factory=dict)
    has_nex_heal: bool = False
    sandbox_enabled: bool = False

    def to_openai_specs(self) -> List[Dict[str, Any]]:
        return [t.to_openai_spec() for t in self.tools.values()]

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
            kwargs = arguments
        else:
            kwargs = {}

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
