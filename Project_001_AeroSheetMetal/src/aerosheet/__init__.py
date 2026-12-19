"""AeroSheetMetal L1 deterministic engineering core."""

from aerosheet.audit import (
    ExportBlockedError,
    audit_process_plan,
    authorize_spec_export,
    export_process_spec,
)
from aerosheet.contracts import (
    AUDIT_STATUS_C2_MAP,
    RULESET_VERSION,
    SCHEMA_VERSION,
    SIMULATION_JOB_SCHEMA,
    TOOL_VERSION,
    AuditStatus,
    compute_payload_hash,
    validate_contract,
)
from aerosheet.blank_allowance import compute_blank_allowance
from aerosheet.materials import UnknownMaterialError, resolve_material, resolve_material_strict
from aerosheet.docx_exporter import export_gated_docx
from aerosheet.dxf_parser import parse_dxf_2d
from aerosheet.step_parser import parse_step_3d
from aerosheet.process_kg import plan_process_from_kg
from aerosheet.hlr_projection import project_hlr_section, render_hlr_section_png
from aerosheet.knowledge_query import query_process_knowledge, summarize_knowledge_stats
from aerosheet.knowledge_db import load_seed_db, validate_knowledge_db
from aerosheet.nesting import (
    optimize_sheet_nesting,
    render_layout_png,
    render_part_sketch_png,
    validate_sheet_layout,
)
from aerosheet.sample_registry import (
    UnregisteredSampleError,
    load_registry,
    register_sample,
    verify_sample_registered,
)

__version__ = TOOL_VERSION

__all__ = [
    "AUDIT_STATUS_C2_MAP",
    "AuditStatus",
    "ExportBlockedError",
    "RULESET_VERSION",
    "SCHEMA_VERSION",
    "SIMULATION_JOB_SCHEMA",
    "TOOL_VERSION",
    "UnknownMaterialError",
    "__version__",
    "audit_process_plan",
    "authorize_spec_export",
    "compute_payload_hash",
    "compute_blank_allowance",
    "export_process_spec",
    "resolve_material",
    "resolve_material_strict",
    "validate_contract",
    "validate_sheet_layout",
    "UnregisteredSampleError",
    "export_gated_docx",
    "load_registry",
    "load_seed_db",
    "query_process_knowledge",
    "summarize_knowledge_stats",
    "optimize_sheet_nesting",
    "parse_dxf_2d",
    "parse_step_3d",
    "plan_process_from_kg",
    "project_hlr_section",
    "render_hlr_section_png",
    "register_sample",
    "render_layout_png",
    "render_part_sketch_png",
    "validate_knowledge_db",
    "verify_sample_registered",
]
