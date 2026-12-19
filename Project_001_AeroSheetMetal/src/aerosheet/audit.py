"""Deterministic 4-level process audit engine and formal export gate (R2/R3/R4/C2).

Eliminates production fault injection and unconditional pass-logging observed in
baseline engine/agent_orchestrator.py:474-527 and baseline engine/knowledge_graph.py:606-635.
"""

from __future__ import annotations

import math
from typing import Any

from aerosheet.contracts import (
    AUDIT_STATUS_C2_MAP,
    AuditStatus,
    compute_payload_hash,
    make_meta,
)
from aerosheet.hlr_projection import projection_matches
from aerosheet.materials import resolve_material
from aerosheet.nesting import validate_sheet_layout


class ExportBlockedError(RuntimeError):
    """Raised when formal specification export is blocked by the audit gate."""


def _is_caliper(gauge: dict[str, Any]) -> bool:
    gtype = str(gauge.get("type") or "").strip().lower()
    spec = str(gauge.get("spec") or "").strip().lower()
    return gtype == "caliper" or "caliper" in gtype or "卡尺" in gtype or "卡尺" in spec


def _is_hot_forming(op: dict[str, Any]) -> bool:
    code = str(op.get("code") or "").strip().lower()
    name = str(op.get("name") or "").strip()
    return code == "hot_forming" or "热成形" in name


def _is_antioxidation_coating(op: dict[str, Any]) -> bool:
    code = str(op.get("code") or "").strip().lower()
    name = str(op.get("name") or "").strip()
    return (
        code == "anti_oxidation_coating"
        or "防氧化" in name
        or "涂覆" in name
        or "涂层" in name
    )


def has_estimate(value):
    """Include derived quantities, even when the enclosing geometry is exact."""
    if isinstance(value, dict):
        return bool(value.get("is_estimated")) or any(map(has_estimate, value.values()))
    return isinstance(value, (list, tuple)) and any(map(has_estimate, value))


def synthetic_label(value):
    text = str(value).casefold()
    return any(marker in text for marker in ("synthetic", "syn-", "合成"))


def has_synthetic_source(value):
    if isinstance(value, dict):
        for key, item in value.items():
            if key in ("source", "knowledge_source", "auxiliaries", "aux_materials",
                       "standards", "standards_cited", "standards_tests", "std_ref", "standard_ref", "basis_type", "db_source"):
                if synthetic_label(item):
                    return True
            elif has_synthetic_source(item):
                return True
    return isinstance(value, (list, tuple)) and any(map(has_synthetic_source, value))


def audit_process_plan(plan: dict[str, Any]) -> dict[str, Any]:
    """Run deterministic 4-level audit and return a hash-bound AuditReport."""
    findings: list[dict[str, Any]] = []
    revision_id = str(plan.get("revision_id") or "").strip()
    payload_hash = compute_payload_hash(plan)

    mode = plan.get("run_mode", "synthetic")
    estimated = has_estimate(plan)
    if mode not in ("synthetic", "production"):
        findings.append(dict(level=1, severity="unknown", code="INVALID_RUN_MODE",
                             message="Expected synthetic or production run mode."))
    elif mode == "production":
        if estimated:
            findings.append(dict(level=1, severity="needs_review",
                                 code="PRODUCTION_ESTIMATED_VALUE_REQUIRES_REVIEW",
                                 message="Verify estimated quantities before production."))
        if has_synthetic_source(plan):
            findings.append(dict(level=1, severity="needs_review",
                                 code="PRODUCTION_SYNTHETIC_DATA_BLOCKED",
                                 message="Replace synthetic sources before production."))

    # Level 1: Unit & Material resolution (R4: no silent TC4 fallback)
    unit = str(plan.get("unit") or "").strip().lower()
    if unit != "mm":
        findings.append(
            {
                "level": 1,
                "severity": "unknown",
                "code": "MISSING_OR_UNSUPPORTED_UNIT",
                "message": f"Expected explicit length unit 'mm', got '{unit}'.",
                "evidence": {"unit": unit},
            }
        )

    mat_res = resolve_material(plan.get("material"))
    if not mat_res["known"]:
        findings.append(
            {
                "level": 1,
                "severity": "unknown",
                "code": "UNKNOWN_MATERIAL_GRADE",
                "message": mat_res["message"],
                "evidence": {"material": mat_res["material"]},
            }
        )

    geom = plan.get("geometry") or {}
    thickness = geom.get("thickness_mm", plan.get("thickness_mm"))
    if (type(thickness) not in (int, float) or not math.isfinite(thickness) or thickness <= 0
            or plan.get("thickness_mm", thickness) != thickness):
        findings.append(dict(level=1, severity="unknown", code="INVALID_THICKNESS",
                             message="Explicit positive sheet thickness in mm required."))
    if not revision_id:
        findings.append(dict(level=1, severity="unknown", code="MISSING_REVISION",
                             message="Revision required for export."))
    if ("material" in geom and geom["material"] != mat_res["material"]
            or geom.get("material_status") == "unknown" or geom.get("unit", unit) != "mm"):
        findings.append(dict(level=1, severity="unknown", code="GEOMETRY_METADATA_MISMATCH",
                             message="Check geometry material and units."))
    projection = plan.get("hlr_projection")
    if projection is not None and not projection_matches(projection, geom):
        findings.append(dict(level=1, severity="unknown", code="HLR_SOURCE_MISMATCH",
                             message="Check section vectors, dimensions and STEP digest."))
    # Level 2: Metrology / Caliper availability & span range check (P0-1 & P0-2)
    span_candidates = [
        float(geom[k])
        for k in ("bbox_w_mm", "bbox_h_mm", "bbox_z_mm", "outer_diameter_mm",
                  "barrel_outer_diameter_mm", "flange_outer_diameter_mm", "inner_diameter_mm", "height_mm")
        if k in geom and geom[k] is not None
    ]
    max_span_mm = max(span_candidates) if span_candidates else 0.0
    if (not all(geom.get(k) is not None for k in ("bbox_w_mm", "bbox_h_mm"))
            or any(not math.isfinite(n) or n <= 0 for n in span_candidates)):
        findings.append(
            {
                "level": 2,
                "severity": "unknown",
                "code": "INVALID_GEOMETRY_SPAN",
                "message": "Geometry bounding span is missing or non-positive.",
                "evidence": {"geometry": geom},
            }
        )

    gauges = list(plan.get("gauges") or [])
    usable_calipers = [
        g
        for g in gauges
        if _is_caliper(g) and type(g.get("max_range_mm")) in (int, float)
        and math.isfinite(g["max_range_mm"]) and g["max_range_mm"] > 0
    ]

    if not usable_calipers:
        findings.append(
            {
                "level": 2,
                "severity": "error",
                "code": "NO_AVAILABLE_CALIPER",
                "message": "Equipment ledger contains no usable length caliper; silent pass is forbidden.",
                "evidence": {"gauge_count": len(gauges)},
            }
        )
    elif max_span_mm > 0.0:
        max_caliper_range = max(float(g["max_range_mm"]) for g in usable_calipers)
        if max_span_mm > max_caliper_range:
            findings.append(
                {
                    "level": 2,
                    "severity": "error",
                    "code": "GAUGE_RANGE_OVERFLOW",
                    "message": (
                        f"Part max span {max_span_mm:.2f} mm exceeds maximum available "
                        f"caliper range {max_caliper_range:.2f} mm; formal export blocked."
                    ),
                    "evidence": {
                        "max_span_mm": max_span_mm,
                        "max_caliper_range_mm": max_caliper_range,
                    },
                }
            )

    # Level 3: Process sequence check (P0-3: coating MUST precede hot forming for titanium)
    operations = list(plan.get("operations") or [])
    if not operations:
        findings.append(dict(level=3, severity="needs_review", code="NO_OPERATIONS",
                             message="No process operations supplied."))
    hot_indices = [idx for idx, op in enumerate(operations) if _is_hot_forming(op)]
    coat_indices = [idx for idx, op in enumerate(operations) if _is_antioxidation_coating(op)]

    requires_coating = bool(mat_res.get("requires_antioxidation_before_hot_forming"))
    if requires_coating and hot_indices:
        first_hot = min(hot_indices)
        if not coat_indices:
            findings.append(
                {
                    "level": 3,
                    "severity": "error",
                    "code": "PROCESS_SEQUENCE_VIOLATION",
                    "message": (
                        f"Alloy {mat_res['material']} requires anti-oxidation coating "
                        "before hot forming, but no coating operation was found."
                    ),
                    "evidence": {"first_hot_forming_index": first_hot, "coating_indices": []},
                }
            )
        elif min(coat_indices) >= first_hot:
            findings.append(
                {
                    "level": 3,
                    "severity": "error",
                    "code": "PROCESS_SEQUENCE_VIOLATION",
                    "message": (
                        f"Inverted sequence for {mat_res['material']}: hot forming (index {first_hot}) "
                        f"precedes anti-oxidation coating (index {min(coat_indices)})."
                    ),
                    "evidence": {
                        "first_hot_forming_index": first_hot,
                        "first_coating_index": min(coat_indices),
                    },
                }
            )

    # Level 4: Nesting collision & kerf boundary check (P0-4)
    nesting_layout = plan.get("nesting_layout")
    if nesting_layout is not None:
        nest_res = validate_sheet_layout(nesting_layout)
        if not nest_res["valid"]:
            findings.append(
                {
                    "level": 4,
                    "severity": "error",
                    "code": "NESTING_LAYOUT_VIOLATION",
                    "message": f"Nesting layout failed validation with {len(nest_res['violations'])} violation(s).",
                    "evidence": {
                        "violation_codes": sorted({v["code"] for v in nest_res["violations"]}),
                        "violation_count": len(nest_res["violations"]),
                    },
                }
            )

    # Strict 4-state precedence: fail > unknown > needs_review > pass
    severities = {f["severity"] for f in findings}
    if "error" in severities:
        status = AuditStatus.FAIL.value
    elif "unknown" in severities:
        status = AuditStatus.UNKNOWN.value
    elif "needs_review" in severities:
        status = AuditStatus.NEEDS_REVIEW.value
    else:
        status = AuditStatus.PASS.value

    return {
        **make_meta(
            tool_name="audit_process_plan",
            unit=unit or "unknown",
            source=str(plan.get("source") or "deterministic_l1_engine"),
            is_estimated=estimated,
        ),
        "status": status,
        "c2_status": AUDIT_STATUS_C2_MAP[status],
        "export_eligible": status == AuditStatus.PASS.value,
        "target_revision_id": revision_id,
        "target_payload_hash": payload_hash,
        "findings": findings,
    }


def authorize_spec_export(plan: dict[str, Any], audit_report: dict[str, Any]) -> dict[str, Any]:
    """Enforce R3 export gate: status == 'pass' AND exact revision/payload hash match."""
    actual_hash = compute_payload_hash(plan)
    expected_hash = audit_report.get("target_payload_hash")
    audit_status = audit_report.get("status")
    plan_rev = str(plan.get("revision_id") or "").strip()
    audit_rev = str(audit_report.get("target_revision_id") or "").strip()

    block_reasons: list[str] = []
    if audit_status != AuditStatus.PASS.value:
        block_reasons.append("AUDIT_STATUS_NOT_PASS")
    if not expected_hash or expected_hash != actual_hash:
        block_reasons.append("PAYLOAD_HASH_MISMATCH")
    if not plan_rev or plan_rev != audit_rev or plan.get("revision_id") != audit_report.get("target_revision_id"):
        block_reasons.append("REVISION_ID_MISMATCH")

    # An untrusted client can compute a hash or relabel a failed report.
    if not block_reasons and audit_report != audit_process_plan(plan):
        block_reasons.append("AUDIT_REPORT_MISMATCH")
    authorized = len(block_reasons) == 0
    return {
        **make_meta(tool_name="authorize_spec_export", unit="mm"),
        "authorized": authorized,
        "audit_status": audit_status,
        "expected_payload_hash": expected_hash,
        "actual_payload_hash": actual_hash,
        "target_revision_id": plan_rev,
        "block_reasons": block_reasons,
    }


def export_process_spec(plan: dict[str, Any], audit_report: dict[str, Any]) -> dict[str, Any]:
    """Export formal process specification payload only if export gate authorizes it."""
    gate = authorize_spec_export(plan, audit_report)
    if not gate["authorized"]:
        reasons = ", ".join(gate["block_reasons"])
        raise ExportBlockedError(
            f"Formal process specification export blocked ({reasons}); "
            f"audit_status={gate['audit_status']}."
        )

    return {
        **make_meta(tool_name="export_process_spec", unit="mm"),
        "authorized": True,
        "revision_id": gate["target_revision_id"],
        "payload_hash": gate["actual_payload_hash"],
        "audit_status": gate["audit_status"],
        "part_no": str(plan.get("part_no") or ""),
        "material": str(plan.get("material") or ""),
        "operation_count": len(plan.get("operations") or []),
    }
