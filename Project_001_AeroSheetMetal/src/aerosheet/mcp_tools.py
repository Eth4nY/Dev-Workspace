"""One catalog for CLI, SDK dispatch and the stdio transport."""

import importlib
import os
from copy import deepcopy

from jsonschema import Draft202012Validator

from aerosheet.audit import audit_process_plan, authorize_spec_export
from aerosheet.blank_allowance import compute_blank_allowance
from aerosheet.contracts import ALLOWANCE_BLANK, ALLOWANCE_INPUTS, ALLOWANCE_PROFILES, SCHEMAS
from aerosheet.docx_exporter import export_gated_docx
from aerosheet.dxf_parser import parse_dxf_2d
from aerosheet.step_parser import parse_step_3d
from aerosheet.hlr_projection import project_hlr_section
from aerosheet.process_kg import plan_process_from_kg
from aerosheet.knowledge_db import validate_knowledge_db
from aerosheet.knowledge_query import query_process_knowledge, summarize_knowledge_stats
from aerosheet.materials import resolve_material
from aerosheet.nesting import optimize_sheet_nesting, validate_sheet_layout

_VECTOR = {"type": ["array", "null"], "items": {"type": "number"}, "minItems": 3, "maxItems": 3}
_NULLABLE_STRING = ["string", "null"]


def describe_tool(function, output_schema, description, required, **optional):
    schema = {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "type": "object", "additionalProperties": False, "required": list(required),
        "properties": {k: v if isinstance(v, dict) else {"type": v} for k, v in {**required, **optional}.items()},
    }
    descriptor = dict(name=function.__name__, description=description,
                      inputSchema=schema, outputSchema=output_schema)
    return descriptor


def _tool(function, output, description, required, **optional):
    return function, describe_tool(function, SCHEMAS[output], description, required, **optional)


_TOOLS = dict([
    _tool(compute_blank_allowance, "blank_allowance", "Develop tangent bends or a cylindrical STEP profile.",
          {}, **ALLOWANCE_INPUTS),
    _tool(resolve_material, "material_resolution", "Resolve alloy grade without fallback.",
          dict(grade=_NULLABLE_STRING)),
    _tool(validate_sheet_layout, "nesting_validation", "Validate bounds, overlaps and kerf.",
          dict(layout="object")),
    _tool(audit_process_plan, "audit_report", "Audit a process plan and bind its revision and hash.",
          dict(plan="object")),
    _tool(authorize_spec_export, "export_gate", "Check audit result, revision and hash.",
          dict(plan="object", audit_report="object")),
    _tool(query_process_knowledge, "knowledge_query", "Find cited records in offline collections or the graph.",
          {}, query=_NULLABLE_STRING, collection={"type": "string", "default": "all"},
          material=_NULLABLE_STRING, part_id=_NULLABLE_STRING, equipment_type=_NULLABLE_STRING,
          db_bundle=["object", "null"]),
    _tool(summarize_knowledge_stats, "knowledge_stats", "Aggregate offline records and process graph coverage.",
          {}, material=_NULLABLE_STRING, family=_NULLABLE_STRING, equipment_type=_NULLABLE_STRING,
          db_bundle=["object", "null"]),
    _tool(validate_knowledge_db, "knowledge_validation", "Validate six offline record collections.",
          dict(db_bundle="object")),
    _tool(parse_dxf_2d, "dxf_2d", "Measure a flat DXF in mm, optionally checking provenance.",
          dict(dxf_path="string"), material=_NULLABLE_STRING, thickness_mm=["number", "null"],
          sample_registry_path=_NULLABLE_STRING, strict_registry="boolean"),
    _tool(parse_step_3d, "step_3d", "Measure a single hollow cylindrical STEP solid.",
          dict(step_path="string"), material=_NULLABLE_STRING,
          sample_registry_path=_NULLABLE_STRING, strict_registry="boolean"),
    _tool(project_hlr_section, "hlr_section", "Project side HLR and a true axial section.",
          dict(step_path="string"), view_direction=_VECTOR, section_plane_normal=_VECTOR,
          out_png_path=_NULLABLE_STRING, sample_registry_path=_NULLABLE_STRING, strict_registry="boolean"),
    _tool(plan_process_from_kg, "process_kg", "Trace a synthetic process route through the offline graph.",
          dict(geometry="object"), material=_NULLABLE_STRING, part_no="string", part_name="string",
          revision_id="string", nesting_layout=["object", "null"], hlr_projection=["object", "null"],
          db_bundle=["object", "null"], run_mode={"enum": ["synthetic", "production"]}),
    _tool(optimize_sheet_nesting, "sheet_nesting", "Optimize and validate a repeatable sheet pattern.",
          dict(part_polygon={"anyOf": [{"type": "array"},
                                       SCHEMAS["step_3d"]["properties"]["developed_blank"], ALLOWANCE_BLANK]}),
          holes=["array", "null"], sheet_w_mm="number",
          sheet_h_mm="number", margin_mm="number", kerf_mm="number", allow_rotation="boolean",
          target_quantity="integer", response_mode={"enum": ["full", "compact"], "default": "full"}),
    _tool(export_gated_docx, "docx_receipt", "Fill a registered Word template after authorization.",
          dict(plan="object", audit_report="object", out_docx_path="string"),
          parsed=["object", "null"], nesting=["object", "null"], hlr=["object", "null"],
          template_path=_NULLABLE_STRING, work_dir=_NULLABLE_STRING),
])
_TOOLS[compute_blank_allowance]["inputSchema"]["anyOf"] = ALLOWANCE_PROFILES
_BY_NAME = {fn.__name__: fn for fn in _TOOLS}


BUILTIN_NAMES = frozenset(_BY_NAME)
_LOADED = set()


def register_tool(function, output_schema, description, required, **optional):
    """Register a trusted Python tool at startup. Never replace an existing name."""
    name = function.__name__
    if name in _BY_NAME or function in _TOOLS:
        raise ValueError(f"Duplicate tool: {name}")
    descriptor = describe_tool(function, output_schema, description, required, **optional)
    for key in ("inputSchema", "outputSchema"):
        Draft202012Validator.check_schema(descriptor[key])
    _TOOLS[function] = deepcopy(descriptor)
    _BY_NAME[name] = function


def load_tool_providers(module_names=None):
    """Load explicitly trusted modules once, rolling back partial registrations."""
    if module_names is None:
        module_names = os.environ.get("AEROSHEET_TOOL_PROVIDERS", "")
    if isinstance(module_names, str):
        module_names = module_names.split(",")
    for item in module_names:
        module = item.strip()
        if not module or module in _LOADED:
            continue
        before = set(_BY_NAME)
        try:
            importlib.import_module(module).register_tools(register_tool)
        except Exception:
            for name in _BY_NAME.keys() - before:
                del _TOOLS[_BY_NAME.pop(name)]
            raise
        _LOADED.add(module)


def list_tools():
    return deepcopy(list(_TOOLS.values()))


def call_tool(name, arguments):
    function = _BY_NAME[name]
    schema = _TOOLS[function]["inputSchema"]
    if not Draft202012Validator(schema).is_valid(arguments):
        raise ValueError("Invalid tool arguments")
    return function(**arguments)
