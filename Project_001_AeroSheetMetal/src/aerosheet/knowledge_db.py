"""C4 schema-only ingestion checks. The synthetic records are not production standards."""

import json
from pathlib import Path

from jsonschema import Draft202012Validator

from aerosheet.contracts import SCHEMA_VERSION, compute_payload_hash, make_meta

_TEXT = {"type": "string", "pattern": r"\S"}
_POSITIVE = {"type": "number", "exclusiveMinimum": 0}
_COLUMNS = {
    "parts": dict(id=_TEXT, name=_TEXT, material=_TEXT, thickness_mm=_POSITIVE),
    "materials": dict(grade=_TEXT, family=_TEXT, density_g_cm3=_POSITIVE),
    "historical_processes": dict(id=_TEXT, part_id=_TEXT,
                                 operations={"type": "array", "items": _TEXT, "minItems": 1}),
    "equipment_tooling": dict(id=_TEXT, type=_TEXT, spec=_TEXT, max_range_mm=_POSITIVE),
    "quality_defects": dict(id=_TEXT, name=_TEXT, inspection=_TEXT),
    "standards_tests": dict(id=_TEXT, name=_TEXT, test=_TEXT),
}
KNOWLEDGE_DB_SCHEMA = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "type": "object", "additionalProperties": False,
    "required": ["schema_version", "source", "revision_id", *_COLUMNS],
    "properties": {
        "schema_version": {"const": SCHEMA_VERSION}, "source": _TEXT, "revision_id": _TEXT,
        **{key: {"type": "array", "items": {
            "type": "object", "required": list(fields), "properties": fields,
            "additionalProperties": False,
        }} for key, fields in _COLUMNS.items()},
    },
}


def validate_knowledge_db(db_bundle):
    errors = sorted(f"{e.json_path}: {e.validator}"
                    for e in Draft202012Validator(KNOWLEDGE_DB_SCHEMA).iter_errors(db_bundle))
    return {
        **make_meta(tool_name="validate_knowledge_db", unit="records", source="knowledge_bundle"),
        "revision_id": compute_payload_hash(db_bundle), "valid": not errors,
        "errors": errors, "status": "fail" if errors else "pass",
        "counts": {} if errors else {k: len(db_bundle[k]) for k in _COLUMNS},
    }


def load_seed_db():
    path = Path(__file__).resolve().parents[2] / "data" / "seeds" / "wave2a_seed_db.json"
    bundle = json.loads(path.read_text(encoding="utf-8"))
    Draft202012Validator(KNOWLEDGE_DB_SCHEMA).validate(bundle)
    return bundle
