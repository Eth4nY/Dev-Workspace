"""CLI entrypoint calling the exact same L1 Python functions as SDK and MCP (R8)."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Sequence

from aerosheet.audit import audit_process_plan, authorize_spec_export
from aerosheet.contracts import tool_json
from aerosheet.materials import resolve_material
from aerosheet.mcp_tools import call_tool, list_tools
from aerosheet.nesting import validate_sheet_layout


def _read_json(path_str: str) -> dict[str, Any]:
    return json.loads(Path(path_str).read_text(encoding="utf-8"))


def _emit_json(data: Any) -> None:
    print(json.dumps(data, ensure_ascii=False, indent=2))


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="aerosheet", description="AeroSheetMetal L1 CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    p_mat = sub.add_parser("resolve-material", help="Resolve aerospace alloy grade")
    p_mat.add_argument("--grade", required=True)

    p_nest = sub.add_parser("validate-nesting", help="Validate nesting collision and kerf")
    p_nest.add_argument("--input", required=True)

    p_audit = sub.add_parser("audit", help="Run 4-level deterministic process audit")
    p_audit.add_argument("--input", required=True)

    p_gate = sub.add_parser("check-export-gate", help="Verify formal export authorization")
    p_gate.add_argument("--plan", required=True)
    p_gate.add_argument("--audit", required=True)

    sub.add_parser("list-tools", help="List available MCP tool schemas")

    commands = ("validate_knowledge_db", "parse_dxf_2d", "optimize_sheet_nesting", "export_gated_docx")
    wave2b = ("parse_step_3d", "project_hlr_section", "plan_process_from_kg")
    for tool in commands + wave2b:
        command = sub.add_parser(tool.replace("_", "-"))
        command.add_argument("--input", required=True, help="JSON file containing tool arguments")
        command.set_defaults(tool=tool)

    args = parser.parse_args(argv)
    if args.command == "resolve-material":
        _emit_json(resolve_material(args.grade))
    elif args.command == "validate-nesting":
        _emit_json(validate_sheet_layout(_read_json(args.input)))
    elif args.command == "audit":
        _emit_json(audit_process_plan(_read_json(args.input)))
    elif args.command == "check-export-gate":
        _emit_json(authorize_spec_export(_read_json(args.plan), _read_json(args.audit)))
    elif args.command == "list-tools":
        _emit_json(list_tools())
    else:
        value = call_tool(args.tool, _read_json(args.input))
        if args.tool in wave2b:
            print(tool_json(value))
        else:
            _emit_json(value)
    return 0
