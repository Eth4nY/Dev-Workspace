"""Closed, versioned result contracts for the opt-in platform."""

from aerosheet.contracts import make_meta

DRAFT = "https://json-schema.org/draft/2020-12/schema"
GUARD = {
    "model_role": "orchestration_and_commentary_only",
    "frozen_weights_only": True,
    "can_override_deterministic_values": False,
    "can_override_audit_status": False,
    "requires_l1_gate_for_export": True,
}
TEXT = {"type": "string", "minLength": 1}
BOOL = {"type": "boolean"}
POSITIVE = {"type": "integer", "minimum": 1}


def record(**fields):
    return {"type": "object", "additionalProperties": False,
            "properties": fields, "required": list(fields)}


def array(items, minimum=0):
    return {"type": "array", "items": items, "minItems": minimum}


def metadata(name):
    meta = make_meta(tool_name=name, unit="unitless", source="offline_platform")
    return dict(meta, ruleset_version="2026.12-wave2c", governance_guard=GUARD.copy())


def result_schema(name, **fields):
    fixed = {k: {"const": v} for k, v in metadata(name).items()}
    return {"$schema": DRAFT, **record(**fixed, **fields)}
