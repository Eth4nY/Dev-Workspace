"""One catalog for CLI, SDK dispatch and the stdio transport."""

from copy import deepcopy

from jsonschema import Draft202012Validator

from aerosheet.audit import audit_process_plan, authorize_spec_export
from aerosheet.contracts import SCHEMAS
from aerosheet.docx_exporter import export_gated_docx
from aerosheet.dxf_parser import parse_dxf_2d
from aerosheet.knowledge_db import validate_knowledge_db
from aerosheet.materials import resolve_material
from aerosheet.nesting import optimize_sheet_nesting, validate_sheet_layout

_NULLABLE_STRING = ["string", "null"]


def _tool(function, output, description, required, **optional):
    schema = {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "type": "object", "additionalProperties": False, "required": list(required),
        "properties": {k: {"type": v} for k, v in {**required, **optional}.items()},
    }
    descriptor = dict(name=function.__name__, description=description,
                      inputSchema=schema, outputSchema=SCHEMAS[output])
    return function, descriptor


_TOOLS = dict([
    _tool(resolve_material, "material_resolution", "Resolve alloy grade without fallback.",
          dict(grade=_NULLABLE_STRING)),
    _tool(validate_sheet_layout, "nesting_validation", "Validate bounds, overlaps and kerf.",
          dict(layout="object")),
    _tool(audit_process_plan, "audit_report", "Audit a process plan and bind its revision and hash.",
          dict(plan="object")),
    _tool(authorize_spec_export, "export_gate", "Check audit result, revision and hash.",
          dict(plan="object", audit_report="object")),
    _tool(validate_knowledge_db, "knowledge_validation", "Validate six offline record collections.",
          dict(db_bundle="object")),
    _tool(parse_dxf_2d, "dxf_2d", "Measure a flat DXF in mm, optionally checking provenance.",
          dict(dxf_path="string"), material=_NULLABLE_STRING, thickness_mm=["number", "null"],
          sample_registry_path=_NULLABLE_STRING, strict_registry="boolean"),
    _tool(optimize_sheet_nesting, "sheet_nesting", "Optimize and validate a repeatable sheet pattern.",
          dict(part_polygon="array"), holes=["array", "null"], sheet_w_mm="number",
          sheet_h_mm="number", margin_mm="number", kerf_mm="number", allow_rotation="boolean",
          target_quantity="integer"),
    _tool(export_gated_docx, "docx_receipt", "Fill a registered Word template after authorization.",
          dict(plan="object", audit_report="object", out_docx_path="string"),
          parsed=["object", "null"], nesting=["object", "null"],
          template_path=_NULLABLE_STRING, work_dir=_NULLABLE_STRING),
])
_BY_NAME = {fn.__name__: fn for fn in _TOOLS}


def list_tools():
    return deepcopy(list(_TOOLS.values()))


def call_tool(name, arguments):
    function = _BY_NAME[name]
    schema = _TOOLS[function]["inputSchema"]
    if not Draft202012Validator(schema).is_valid(arguments):
        raise ValueError("Invalid tool arguments")
    return function(**arguments)
