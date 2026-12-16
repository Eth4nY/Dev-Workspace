"""Deterministic nesting collision, boundary, and kerf validator (C2 P0-4).

Replaces flawed `distance < kerf_mm - 0.15` predicate observed in legacy_demo/engine/nester.py:203-258.
"""

from __future__ import annotations

from typing import Any

from shapely.geometry import Polygon, box

from aerosheet.contracts import AUDIT_STATUS_C2_MAP, AuditStatus, make_meta

_AREA_EPS_MM2 = 1e-6
_DIST_EPS_MM = 1e-6


def validate_sheet_layout(layout: dict[str, Any]) -> dict[str, Any]:
    """Independently verify sheet bounds, positive-area overlap, and exact kerf spacing."""
    sheet_w = float(layout.get("sheet_w_mm", 0.0))
    sheet_h = float(layout.get("sheet_h_mm", 0.0))
    margin_mm = float(layout.get("margin_mm", 0.0))
    kerf_mm = float(layout.get("kerf_mm", 0.0))
    placements = list(layout.get("placements") or [])

    violations: list[dict[str, Any]] = []
    rejected_ids: set[str] = set()

    if sheet_w <= 0.0 or sheet_h <= 0.0:
        violations.append(
            {
                "code": "INVALID_PARAMETER",
                "severity": "error",
                "placement_ids": [],
                "message": f"Sheet dimensions must be positive (got {sheet_w} x {sheet_h} mm).",
            }
        )
    if margin_mm < 0.0 or kerf_mm < 0.0:
        violations.append(
            {
                "code": "INVALID_PARAMETER",
                "severity": "error",
                "placement_ids": [],
                "message": f"margin_mm ({margin_mm}) and kerf_mm ({kerf_mm}) must be >= 0.",
            }
        )
    if margin_mm * 2.0 >= sheet_w or margin_mm * 2.0 >= sheet_h:
        violations.append(
            {
                "code": "INVALID_PARAMETER",
                "severity": "error",
                "placement_ids": [],
                "message": "Usable sheet area after margins is non-positive.",
            }
        )

    usable_box = (
        box(margin_mm, margin_mm, sheet_w - margin_mm, sheet_h - margin_mm)
        if not violations
        else None
    )

    parsed_polys: list[tuple[str, Polygon]] = []
    for idx, item in enumerate(placements):
        pid = str(item.get("id") or f"P{idx + 1}")
        coords = item.get("polygon")
        if not coords or len(coords) < 3:
            rejected_ids.add(pid)
            violations.append(
                {
                    "code": "INVALID_GEOMETRY",
                    "severity": "error",
                    "placement_ids": [pid],
                    "message": f"Placement {pid} has fewer than 3 vertices.",
                }
            )
            continue

        poly = Polygon(coords)
        if not poly.is_valid or poly.area <= _AREA_EPS_MM2:
            rejected_ids.add(pid)
            violations.append(
                {
                    "code": "INVALID_GEOMETRY",
                    "severity": "error",
                    "placement_ids": [pid],
                    "message": f"Placement {pid} polygon is invalid or zero-area.",
                }
            )
            continue

        if usable_box is not None:
            minx, miny, maxx, maxy = poly.bounds
            if (
                minx < margin_mm - _DIST_EPS_MM
                or miny < margin_mm - _DIST_EPS_MM
                or maxx > sheet_w - margin_mm + _DIST_EPS_MM
                or maxy > sheet_h - margin_mm + _DIST_EPS_MM
            ):
                rejected_ids.add(pid)
                violations.append(
                    {
                        "code": "OUT_OF_SHEET_BOUNDS",
                        "severity": "error",
                        "placement_ids": [pid],
                        "message": f"Placement {pid} exceeds usable sheet bounds.",
                    }
                )

        parsed_polys.append((pid, poly))

    for i in range(len(parsed_polys)):
        id_a, poly_a = parsed_polys[i]
        for j in range(i + 1, len(parsed_polys)):
            id_b, poly_b = parsed_polys[j]
            overlap_area = float(poly_a.intersection(poly_b).area)
            if overlap_area > _AREA_EPS_MM2:
                rejected_ids.add(id_a)
                rejected_ids.add(id_b)
                violations.append(
                    {
                        "code": "OVERLAP_DETECTED",
                        "severity": "error",
                        "placement_ids": [id_a, id_b],
                        "overlap_area_mm2": round(overlap_area, 6),
                        "message": (
                            f"Placements {id_a} and {id_b} overlap by "
                            f"{overlap_area:.4f} mm^2 (kerf={kerf_mm} mm)."
                        ),
                    }
                )
                continue

            if kerf_mm > 0.0:
                dist = float(poly_a.distance(poly_b))
                if dist + _DIST_EPS_MM < kerf_mm:
                    rejected_ids.add(id_a)
                    rejected_ids.add(id_b)
                    violations.append(
                        {
                            "code": "KERF_VIOLATION",
                            "severity": "error",
                            "placement_ids": [id_a, id_b],
                            "measured_distance_mm": round(dist, 6),
                            "required_kerf_mm": kerf_mm,
                            "message": (
                                f"Placements {id_a} and {id_b} gap {dist:.4f} mm "
                                f"is below required kerf {kerf_mm:.4f} mm."
                            ),
                        }
                    )

    all_ids = [str(item.get("id") or f"P{idx + 1}") for idx, item in enumerate(placements)]
    valid_ids = [pid for pid in all_ids if pid not in rejected_ids]
    is_valid = len(violations) == 0
    status = AuditStatus.PASS.value if is_valid else AuditStatus.FAIL.value

    return {
        **make_meta(tool_name="validate_sheet_layout", unit="mm"),
        "valid": is_valid,
        "status": status,
        "c2_status": AUDIT_STATUS_C2_MAP[status],
        "kerf_mm": kerf_mm,
        "margin_mm": margin_mm,
        "checked_count": len(placements),
        "valid_placement_ids": valid_ids,
        "rejected_placement_ids": sorted(rejected_ids),
        "violations": violations,
    }
