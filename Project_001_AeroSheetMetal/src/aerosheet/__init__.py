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
from aerosheet.materials import UnknownMaterialError, resolve_material, resolve_material_strict
from aerosheet.nesting import validate_sheet_layout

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
    "export_process_spec",
    "resolve_material",
    "resolve_material_strict",
    "validate_contract",
    "validate_sheet_layout",
]
