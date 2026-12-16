"""Versioned JSON Schema contracts, 4-state audit enum, and canonical hashing (R8)."""

from __future__ import annotations

import hashlib
import json
from enum import Enum
from typing import Any

from jsonschema import Draft202012Validator

SCHEMA_VERSION = "1.0.0"
TOOL_VERSION = "0.1.0"
RULESET_VERSION = "2026.12-wave2a"


class AuditStatus(str, Enum):
    """Strict 4-state audit outcome; only PASS permits formal export (R3/C2)."""

    PASS = "pass"
    FAIL = "fail"
    UNKNOWN = "unknown"
    NEEDS_REVIEW = "needs_review"


# Canonical 1:1 mapping with PROG-001-002 final review C2 terminology
AUDIT_STATUS_C2_MAP: dict[str, str] = {
    AuditStatus.PASS.value: "passed",
    AuditStatus.FAIL.value: "failed",
    AuditStatus.UNKNOWN.value: "unknown",
    AuditStatus.NEEDS_REVIEW.value: "pending_review",
}

_COMMON_META_PROPS: dict[str, Any] = {
    "schema_version": {"type": "string", "minLength": 1},
    "tool_name": {"type": "string", "minLength": 1},
    "tool_version": {"type": "string", "minLength": 1},
    "ruleset_version": {"type": "string", "minLength": 1},
    "unit": {"type": "string", "minLength": 1},
    "source": {"type": "string", "minLength": 1},
    "is_estimated": {"type": "boolean"},
}

_COMMON_META_REQUIRED = list(_COMMON_META_PROPS.keys())

MATERIAL_RESOLUTION_SCHEMA: dict[str, Any] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "type": "object",
    "required": _COMMON_META_REQUIRED
    + [
        "status",
        "c2_status",
        "known",
        "material",
        "density_g_cm3",
        "family",
        "requires_antioxidation_before_hot_forming",
        "requires_manual_review",
        "error_code",
    ],
    "properties": {
        **_COMMON_META_PROPS,
        "status": {"type": "string", "enum": [s.value for s in AuditStatus]},
        "c2_status": {"type": "string", "enum": list(AUDIT_STATUS_C2_MAP.values())},
        "known": {"type": "boolean"},
        "material": {"type": "string"},
        "density_g_cm3": {"type": ["number", "null"]},
        "family": {"type": ["string", "null"]},
        "requires_antioxidation_before_hot_forming": {"type": ["boolean", "null"]},
        "requires_manual_review": {"type": "boolean"},
        "error_code": {"type": ["string", "null"]},
        "message": {"type": "string"},
    },
    "additionalProperties": False,
}

NESTING_VALIDATION_SCHEMA: dict[str, Any] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "type": "object",
    "required": _COMMON_META_REQUIRED
    + [
        "valid",
        "status",
        "c2_status",
        "kerf_mm",
        "margin_mm",
        "checked_count",
        "valid_placement_ids",
        "rejected_placement_ids",
        "violations",
    ],
    "properties": {
        **_COMMON_META_PROPS,
        "valid": {"type": "boolean"},
        "status": {"type": "string", "enum": [AuditStatus.PASS.value, AuditStatus.FAIL.value]},
        "c2_status": {"type": "string", "enum": ["passed", "failed"]},
        "kerf_mm": {"type": "number"},
        "margin_mm": {"type": "number"},
        "checked_count": {"type": "integer", "minimum": 0},
        "valid_placement_ids": {"type": "array", "items": {"type": "string"}},
        "rejected_placement_ids": {"type": "array", "items": {"type": "string"}},
        "violations": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["code", "severity", "placement_ids", "message"],
                "properties": {
                    "code": {"type": "string"},
                    "severity": {"type": "string", "enum": ["error"]},
                    "placement_ids": {"type": "array", "items": {"type": "string"}},
                    "message": {"type": "string"},
                    "overlap_area_mm2": {"type": "number"},
                    "measured_distance_mm": {"type": "number"},
                    "required_kerf_mm": {"type": "number"},
                },
                "additionalProperties": True,
            },
        },
    },
    "additionalProperties": False,
}

AUDIT_REPORT_SCHEMA: dict[str, Any] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "type": "object",
    "required": _COMMON_META_REQUIRED
    + [
        "status",
        "c2_status",
        "export_eligible",
        "target_revision_id",
        "target_payload_hash",
        "findings",
    ],
    "properties": {
        **_COMMON_META_PROPS,
        "status": {"type": "string", "enum": [s.value for s in AuditStatus]},
        "c2_status": {"type": "string", "enum": list(AUDIT_STATUS_C2_MAP.values())},
        "export_eligible": {"type": "boolean"},
        "target_revision_id": {"type": "string"},
        "target_payload_hash": {"type": "string", "pattern": "^[0-9a-f]{64}$"},
        "findings": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["level", "severity", "code", "message"],
                "properties": {
                    "level": {"type": "integer", "minimum": 1, "maximum": 4},
                    "severity": {
                        "type": "string",
                        "enum": ["error", "unknown", "needs_review", "info"],
                    },
                    "code": {"type": "string"},
                    "message": {"type": "string"},
                    "evidence": {"type": "object"},
                },
                "additionalProperties": False,
            },
        },
    },
    "additionalProperties": False,
}

EXPORT_GATE_SCHEMA: dict[str, Any] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "type": "object",
    "required": _COMMON_META_REQUIRED
    + [
        "authorized",
        "audit_status",
        "expected_payload_hash",
        "actual_payload_hash",
        "target_revision_id",
        "block_reasons",
    ],
    "properties": {
        **_COMMON_META_PROPS,
        "authorized": {"type": "boolean"},
        "audit_status": {"type": ["string", "null"]},
        "expected_payload_hash": {"type": ["string", "null"]},
        "actual_payload_hash": {"type": "string", "pattern": "^[0-9a-f]{64}$"},
        "target_revision_id": {"type": "string"},
        "block_reasons": {"type": "array", "items": {"type": "string"}},
    },
    "additionalProperties": False,
}

# Phase 1 reserved async simulation contract (A5 non-blocking interface)
SIMULATION_JOB_SCHEMA: dict[str, Any] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "type": "object",
    "required": [
        "schema_version",
        "job_id",
        "idempotency_key",
        "solver_adapter",
        "status",
        "timeout_sec",
        "artifact_ref",
    ],
    "properties": {
        "schema_version": {"type": "string"},
        "job_id": {"type": "string", "minLength": 1},
        "idempotency_key": {"type": "string", "minLength": 1},
        "solver_adapter": {"type": "string", "minLength": 1},
        "status": {
            "type": "string",
            "enum": ["queued", "running", "succeeded", "failed", "cancelled", "timed_out"],
        },
        "timeout_sec": {"type": "integer", "minimum": 1},
        "artifact_ref": {"type": ["string", "null"]},
    },
    "additionalProperties": False,
}

SCHEMAS: dict[str, dict[str, Any]] = {
    "material_resolution": MATERIAL_RESOLUTION_SCHEMA,
    "nesting_validation": NESTING_VALIDATION_SCHEMA,
    "audit_report": AUDIT_REPORT_SCHEMA,
    "export_gate": EXPORT_GATE_SCHEMA,
    "simulation_job": SIMULATION_JOB_SCHEMA,
}


def make_meta(
    *,
    tool_name: str,
    unit: str = "mm",
    source: str = "deterministic_l1_engine",
    is_estimated: bool = False,
) -> dict[str, Any]:
    """Build standard R8 provenance metadata for L1 outputs."""
    return {
        "schema_version": SCHEMA_VERSION,
        "tool_name": tool_name,
        "tool_version": TOOL_VERSION,
        "ruleset_version": RULESET_VERSION,
        "unit": unit,
        "source": source,
        "is_estimated": is_estimated,
    }


def compute_payload_hash(payload: dict[str, Any]) -> str:
    """Return canonical deterministic SHA-256 hex digest of a JSON-serializable dict."""
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def validate_contract(data: dict[str, Any], schema_name: str) -> None:
    """Validate an L1 output dictionary against its versioned Draft 2020-12 JSON Schema."""
    if schema_name not in SCHEMAS:
        raise KeyError(f"Unknown contract schema: {schema_name}")
    validator = Draft202012Validator(SCHEMAS[schema_name])
    validator.validate(data)


def _result_schema(**fields):
    props = {**_COMMON_META_PROPS, "revision_id": {"type": "string", "minLength": 1}, **fields}
    return {"$schema": "https://json-schema.org/draft/2020-12/schema", "type": "object",
            "properties": props, "required": list(props), "additionalProperties": False}


_NUMBER = {"type": "number"}
_COUNT = {"type": "integer", "minimum": 0}
_TEXT = {"type": "string"}
_HASH = {"type": "string", "pattern": "^[0-9a-f]{64}$"}
_RING = {"type": "array", "minItems": 3,
         "items": {"type": "array", "minItems": 2, "maxItems": 2, "items": _NUMBER}}
_CIRCLE = {"type": "object", "required": ["cx", "cy", "r"],
           "properties": {"cx": _NUMBER, "cy": _NUMBER, "r": {"type": "number", "exclusiveMinimum": 0}}}
SCHEMAS.update(
    knowledge_validation=_result_schema(
        status={"enum": ["pass", "fail"]}, valid={"type": "boolean"},
        errors={"type": "array", "items": _TEXT},
        counts={"type": "object", "additionalProperties": _COUNT}),
    dxf_2d=_result_schema(
        filename=_TEXT, parse_mode=_TEXT, thickness_source=_TEXT,
        outer=_RING, circle_holes={"type": "array", "items": _CIRCLE},
        slot_cutouts={"type": "array", "items": _RING},
        sharp_corners={"type": "array", "items": {"type": "object",
                                                 "required": ["x", "y", "angle_deg", "ring"]}},
        sharp_corner_count=_COUNT, material=_TEXT, material_status={"enum": ["pass", "unknown"]},
        error_code={"enum": [None, "UNKNOWN_MATERIAL_GRADE"]},
        density_g_cm3={"type": ["number", "null"]}, mass_g={"type": ["number", "null"]},
        **dict.fromkeys(("bbox_w_mm", "bbox_h_mm", "bbox_z_mm", "thickness_mm", "gross_area_mm2",
                         "hole_area_mm2", "net_area_mm2", "outer_perimeter_mm", "inner_perimeter_mm",
                         "total_cut_perimeter_mm", "total_surface_area_mm2", "total_surface_area_m2",
                         "volume_mm3", "volume_cm3"), _NUMBER)),
    sheet_nesting=_result_schema(
        strategy=_TEXT, sheet_w_mm=_NUMBER, sheet_h_mm=_NUMBER, margin_mm=_NUMBER, kerf_mm=_NUMBER,
        placed_count=_COUNT, sheet_count=_COUNT, target_quantity=_COUNT, bbox_utilization_pct=_NUMBER,
        net_utilization_pct=_NUMBER, validation=NESTING_VALIDATION_SCHEMA,
        placements={"type": "array", "items": {
            "type": "object", "required": ["id", "polygon", "holes", "angle_deg", "x_mm", "y_mm"],
            "properties": {"id": _TEXT, "polygon": _RING, "angle_deg": {"enum": [0, 90, 180]},
                           "x_mm": _NUMBER, "y_mm": _NUMBER, "holes": {"type": "array", "items": _RING}}}}),
    docx_receipt=_result_schema(
        exported={"const": True}, output_sha256=_HASH, output_bytes={"type": "integer", "minimum": 1},
        residual_placeholder_count={"const": 0}, embedded_image_count=_COUNT, operation_card_count=_COUNT,
        audit_status={"const": "pass"}, payload_hash=_HASH),
)
