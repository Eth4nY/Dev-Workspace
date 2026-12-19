"""Versioned JSON Schema contracts, 4-state audit enum, and canonical hashing (R8)."""

from __future__ import annotations

import hashlib
import json
from enum import Enum
from typing import Any

from jsonschema import Draft202012Validator

SCHEMA_VERSION = "1.0.0"
TOOL_VERSION = "0.1.0"
RULESET_VERSION = "2026.12-wave2b"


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


def canonical_bytes(payload):
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def compute_payload_hash(payload: dict[str, Any]) -> str:
    """Return canonical deterministic SHA-256 hex digest of a JSON-serializable dict."""
    return hashlib.sha256(canonical_bytes(payload)).hexdigest()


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


def _object(**properties):
    return {"type": "object", "properties": properties, "required": list(properties),
            "additionalProperties": False}


def _array(items, minimum=0, **limits):
    return {"type": "array", "items": items, "minItems": minimum, **limits}


_SHEET = SCHEMAS["sheet_nesting"]
_COMPACT_FIELDS = dict(
    response_mode={"const": "compact"}, geometry_ref={"type": "string", "pattern": "^nesting:[a-f0-9]{64}$"},
    layout_sha256=_HASH, placement_summaries=_array(_object(
        id=_TEXT, x_mm=_NUMBER, y_mm=_NUMBER, angle_deg={"enum": [0, 90, 180]},
        outer_vertex_count=_COUNT, hole_count=_COUNT, bbox_mm=_array(_NUMBER, 4, maxItems=4)), 1))
_SHEET["properties"].update(_COMPACT_FIELDS)
_SHEET["oneOf"] = [
    {"required": list(_COMPACT_FIELDS), "properties": {"placements": {"maxItems": 0}}},
    {"properties": {**dict.fromkeys(_COMPACT_FIELDS, False), "placements": {"minItems": 1}}},
]

_DIRECTION = _array(_NUMBER, 3, maxItems=3)
_POSITIVE = {"type": "number", "exclusiveMinimum": 0}
_LINES = _array(_array(_RING["items"], 2), 1)
_MATERIAL_STATUS = {"enum": ["pass", "unknown"]}
_MATERIAL_ERROR = {"enum": [None, "UNKNOWN_MATERIAL_GRADE"]}
_STEP_DIMS = ("bbox_w_mm", "bbox_h_mm", "bbox_z_mm", "outer_diameter_mm", "barrel_outer_diameter_mm",
              "inner_diameter_mm", "height_mm", "thickness_mm", "volume_mm3", "volume_cm3",
              "total_surface_area_mm2", "total_surface_area_m2")

STEP_3D_SCHEMA = _result_schema(
    tool_name={"const": "parse_step_3d"}, revision_id=_HASH, filename=_TEXT, unit={"const": "mm"},
    part_family={"enum": ["cylinder_ring", "flanged_cylinder"]},
    axis_direction=_DIRECTION, axis_origin_mm=_DIRECTION, flange_outer_diameter_mm={"type": ["number", "null"]},
    material=_TEXT, material_status=_MATERIAL_STATUS, error_code=_MATERIAL_ERROR,
    density_g_cm3={"type": ["number", "null"]}, mass_g={"type": ["number", "null"]},
    developed_blank=_object(mean_diameter_mm=_POSITIVE, unfolded_length_mm=_POSITIVE,
                            unfolded_width_mm=_POSITIVE, outer=_array(_RING["items"], 4, maxItems=4),
                            holes=_array(_RING), is_estimated={"const": True}),
    **dict.fromkeys(_STEP_DIMS, _POSITIVE))
HLR_SECTION_SCHEMA = _result_schema(
    tool_name={"const": "project_hlr_section"}, revision_id=_HASH, unit={"const": "mm"},
    view_direction=_DIRECTION, section_plane_normal=_DIRECTION, bbox_2d=_array(_NUMBER, 4, maxItems=4),
    annotations=_object(section={"const": "A-A"}, inner=_TEXT, outer=_TEXT, barrel=_TEXT,
                        height=_TEXT, thickness=_TEXT),
    visible_polylines=_LINES, hidden_polylines=_LINES, section_polylines=_LINES, hatch_polylines=_LINES,
    png_sha256={"anyOf": [_HASH, {"type": "null"}]}, png_bytes=_COUNT,
    **dict.fromkeys(("visible_edge_count", "hidden_edge_count", "section_edge_count"),
                    {"type": "integer", "minimum": 1}))
_OPERATION = _object(op_no=_TEXT, code=_TEXT, name=_TEXT, center=_TEXT, equip=_TEXT, tools=_TEXT,
                     aux=_TEXT, std_ref=_TEXT, prep=_array(_TEXT), steps=_array(_TEXT), risks=_array(_TEXT))
_PLAN = _object(run_mode={"enum": ["synthetic", "production"]},
                knowledge_source={"const": "synthetic_process_graph"},
                revision_id=_TEXT, part_no=_TEXT, part_name=_TEXT, part_type=_TEXT, material=_TEXT,
                material_status=_MATERIAL_STATUS, unit={"const": "mm"}, geometry={"type": "object"},
                gauges=_array(_object(id=_TEXT, type=_TEXT, spec=_TEXT, max_range_mm=_POSITIVE, reason=_TEXT)),
                auxiliaries=_array(_object(name=_TEXT, quota=_TEXT, calc_basis=_TEXT)),
                operations=_array(_OPERATION), knowledge_hash=_HASH, route_path_ids=_array(_TEXT))
_PLAN["properties"].update(nesting_layout=SCHEMAS["sheet_nesting"], hlr_projection=HLR_SECTION_SCHEMA)
PROCESS_KG_SCHEMA = _result_schema(
    tool_name={"const": "plan_process_from_kg"}, plan=_PLAN, material_status=_MATERIAL_STATUS,
    error_code=_MATERIAL_ERROR, graph_node_count=_COUNT, graph_edge_count=_COUNT,
    route_path_ids=_array(_TEXT), activated_node_ids=_array(_TEXT),
    activated_edges=_array(_object(source=_TEXT, target=_TEXT, type=_TEXT)))
SCHEMAS.update(step_3d=STEP_3D_SCHEMA, hlr_section=HLR_SECTION_SCHEMA, process_kg=PROCESS_KG_SCHEMA)


_BOOL = {"type": "boolean"}
_BASIS = {"enum": ["fallback_default", "synthetic_reference", "certified_standard"]}
_FACTOR = {"type": "number", "minimum": 0, "maximum": 1}
_NONNEGATIVE = {"type": "number", "minimum": 0}
_BEND = _object(bend_angle_deg={**_POSITIVE, "maximum": 180}, inner_radius_mm=_NONNEGATIVE,
                k_factor=_FACTOR)
_BEND["required"].remove("k_factor")
_MODE = {"enum": ["bracket_bend", "cylinder_ring", "flanged_cylinder"]}
ALLOWANCE_INPUTS = dict(
    mode=_MODE, geometry={"type": "object"}, material=_TEXT,
    flat_segments_mm=_array(_POSITIVE, 2), bends=_array(_BEND, 1),
    k_factor=_FACTOR, flange_k_factor=_FACTOR, flange_bend_radius_mm=_NONNEGATIVE,
    weld_allowance_mm=_NONNEGATIVE, forming_allowance_mm=_NONNEGATIVE,
    parameter_basis=_object(basis_type=_BASIS, standard_ref=_TEXT),
    **dict.fromkeys(("width_mm", "thickness_mm", "inner_diameter_mm", "barrel_outer_diameter_mm",
                     "height_mm", "flange_outer_diameter_mm"), _POSITIVE))
_CYLINDER_DIMS = ["inner_diameter_mm", "barrel_outer_diameter_mm", "height_mm", "thickness_mm"]
ALLOWANCE_PROFILES = [
    {"required": ["geometry"], "properties": {"mode": {"enum": ["cylinder_ring", "flanged_cylinder"]}}},
    {"required": ["flat_segments_mm", "bends", "thickness_mm"],
     "properties": {"mode": {"const": "bracket_bend"}}},
    {"required": _CYLINDER_DIMS, "properties": {"mode": {"const": "cylinder_ring"},
                                               "flange_outer_diameter_mm": False}},
    {"required": [*_CYLINDER_DIMS, "flange_outer_diameter_mm"],
     "properties": {"mode": {"const": "flanged_cylinder"}}},
]
_SUMMARY = {"type": "object", "required": ["forming_allowance_mm"], "additionalProperties": _NONNEGATIVE}
ALLOWANCE_BLANK = _object(mean_diameter_mm={"anyOf": [_POSITIVE, {"type": "null"}]},
                          unfolded_length_mm=_POSITIVE, unfolded_width_mm=_POSITIVE,
                          outer=_array(_RING["items"], 4, maxItems=4), holes=_array(_RING),
                          is_estimated=_BOOL, allowance_summary=_SUMMARY)
SCHEMAS["blank_allowance"] = _result_schema(
    mode=_MODE, material=_TEXT, material_status=_MATERIAL_STATUS, status=_MATERIAL_STATUS,
    error_code=_MATERIAL_ERROR, unfolded_length_mm=_POSITIVE,
    unfolded_width_mm={"anyOf": [_POSITIVE, {"type": "null"}]}, formula=_TEXT,
    allowance_summary=_SUMMARY, bend_details=_array(_object(**_BEND["properties"], bend_allowance_mm=_NONNEGATIVE)),
    parameter_provenance={"type": "object", "additionalProperties": _object(
        value=_NUMBER, basis_type=_BASIS, standard_ref=_TEXT, source=_TEXT, is_estimated=_BOOL)},
    developed_blank={"anyOf": [ALLOWANCE_BLANK, {"type": "null"}]})


def _mapping(values):
    return {"type": "object", "additionalProperties": values}


_KNOWLEDGE = dict(db_revision_id=_TEXT, db_source=_TEXT, knowledge_hash=_HASH,
                  status={"enum": ["pass", "unknown"]}, known=_BOOL)
_CITATION = _object(collection=_TEXT, record_key=_TEXT, record_id=_TEXT,
                    db_revision_id=_TEXT, db_source=_TEXT)
_COVERAGE = _mapping(_object(part_count=_COUNT, part_ids=_array(_TEXT),
                             process_count=_COUNT, process_ids=_array(_TEXT),
                             average_operation_count={"type": ["number", "null"]}))
_REFS = _object(count=_COUNT, record_ids=_array(_TEXT))
SCHEMAS.update(
    knowledge_query=_result_schema(
        **_KNOWLEDGE, error_code={"enum": [None, "UNKNOWN_KNOWLEDGE_QUERY"]},
        match_count=_COUNT, citations=_array(_CITATION),
        matches=_array(_object(citation=_CITATION, record={"type": "object"}))),
    knowledge_stats=_result_schema(
        **_KNOWLEDGE, matched_total=_COUNT, counts=_mapping(_COUNT),
        process_graph=_object(node_count=_COUNT, edge_count=_COUNT,
                              node_types=_mapping(_COUNT), edge_types=_mapping(_COUNT)),
        by_family=_COVERAGE, by_grade=_COVERAGE,
        by_equipment_type=_mapping(_object(**_REFS["properties"], min_range_mm=_POSITIVE, max_range_mm=_POSITIVE)),
        quality_defects=_REFS, standards_tests=_REFS))


def tool_json(value):
    """Identical UTF-8 JSON payload for CLI and the MCP text block."""
    return json.dumps(value, ensure_ascii=False, allow_nan=False)
