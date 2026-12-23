"""Gemini function declarations and executor for an existing MARK plugin loader.

This does NOT create a second agent or make Gemini calls. Import the declarations
into MARK's existing Gemini request and dispatch only the matching tool names.
Standard library only. The actual execution delegates to the lab's validated
LocalLabClient / MCP tool contract.
"""
from __future__ import annotations

from copy import deepcopy

from mark_science_mcp import LocalLabClient, TOOLS, ToolFailure


def _to_gemini_declaration(spec):
    schema = spec["inputSchema"]
    # The Gemini FunctionDeclaration 'parameters' schema is a supported subset
    # of JSON Schema. Intentionally omit additionalProperties and regex pattern.
    properties = {}
    for key, value in schema["properties"].items():
        properties[key] = {k: deepcopy(v) for k, v in value.items()
                           if k in {"type", "enum", "description", "minimum", "maximum", "minLength", "maxLength"}}
    return {
        "name": spec["name"],
        "description": spec["description"],
        "parameters": {"type": "object", "properties": properties,
                       "required": list(schema.get("required", []))},
    }


# Register these with MARK's CURRENT Gemini request; do not make a new AI agent.
SCIENCE_FUNCTION_DECLARATIONS = tuple(_to_gemini_declaration(spec) for spec in TOOLS)
SCIENCE_FUNCTION_NAMES = frozenset(d["name"] for d in SCIENCE_FUNCTION_DECLARATIONS)


def dispatch_science_function(name: str, args: dict | None = None, *, client=None) -> dict:
    """Call a whitelisted Science Lab function, returning Gemini-safe JSON.

    Caller should pass the returned object as the function response, including
    Gemini's original function-call ID in the outer response part.
    """
    if name not in SCIENCE_FUNCTION_NAMES:
        return {"ok": False, "error": "Tool is not a MARK Science Lab function."}
    if not isinstance(args, (dict, type(None))):
        return {"ok": False, "error": "Tool arguments must be an object."}
    try:
        result = (client or LocalLabClient()).call(name, args or {})
        return {"ok": True, "result": result}
    except (ValueError, ToolFailure, TypeError, OverflowError, KeyError) as error:
        return {"ok": False, "error": str(error)}


def is_science_tool(name: str) -> bool:
    return name in SCIENCE_FUNCTION_NAMES
