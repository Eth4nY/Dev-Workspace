"""DSH-independent MCP tool registry & dispatcher sharing exact L1 Python functions (R1/R8)."""

from __future__ import annotations

from typing import Any

from aerosheet.audit import audit_process_plan, authorize_spec_export
from aerosheet.materials import resolve_material
from aerosheet.nesting import validate_sheet_layout

_TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "name": "resolve_material",
        "description": "Deterministically resolve aerospace sheet-metal alloy without TC4 fallback.",
        "inputSchema": {
            "type": "object",
            "required": ["grade"],
            "properties": {"grade": {"type": ["string", "null"]}},
        },
    },
    {
        "name": "validate_sheet_layout",
        "description": "Validate sheet boundaries, positive-area overlap, and exact kerf spacing.",
        "inputSchema": {
            "type": "object",
            "required": ["layout"],
            "properties": {"layout": {"type": "object"}},
        },
    },
    {
        "name": "audit_process_plan",
        "description": "Run deterministic 4-level audit returning 4-state hash-bound report.",
        "inputSchema": {
            "type": "object",
            "required": ["plan"],
            "properties": {"plan": {"type": "object"}},
        },
    },
    {
        "name": "authorize_spec_export",
        "description": "Verify status=='pass' and canonical payload hash match before export.",
        "inputSchema": {
            "type": "object",
            "required": ["plan", "audit_report"],
            "properties": {
                "plan": {"type": "object"},
                "audit_report": {"type": "object"},
            },
        },
    },
]


def list_tools() -> list[dict[str, Any]]:
    """Return MCP-compatible tool descriptors without requiring DSH or Node."""
    return list(_TOOL_DEFINITIONS)


def call_tool(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    """Dispatch an MCP tool invocation directly to the underlying L1 Python function."""
    if name == "resolve_material":
        return resolve_material(arguments.get("grade"))
    if name == "validate_sheet_layout":
        return validate_sheet_layout(arguments["layout"])
    if name == "audit_process_plan":
        return audit_process_plan(arguments["plan"])
    if name == "authorize_spec_export":
        return authorize_spec_export(arguments["plan"], arguments["audit_report"])
    raise KeyError(f"Unknown MCP tool: {name}")
