"""Deterministic nesting collision, boundary, and kerf validator (C2 P0-4).

Replaces flawed `distance < kerf_mm - 0.15` predicate observed in baseline engine/nester.py:203-258.
"""

from __future__ import annotations

from hashlib import sha256
import json
import math
import os
from pathlib import Path
import re
from typing import Any

from shapely import STRtree
from shapely.affinity import rotate, translate
from shapely.geometry import Point, Polygon, box

from aerosheet.contracts import (AUDIT_STATUS_C2_MAP, AuditStatus, canonical_bytes,
                                 compute_payload_hash, make_meta)
from aerosheet.sample_registry import ROOT, atomic_write, output_path

_AREA_EPS_MM2 = 1e-6
_DIST_EPS_MM = 1e-6


def _cache_file(digest):
    root = Path(os.getenv("AEROSHEET_NESTING_CACHE_DIR") or ROOT / "tmp" / "nesting_cache")
    target = output_path(root / (digest + ".json"), ".json")
    if target.parent != root.resolve() or target.name != digest + ".json":
        raise ValueError("Invalid geometry cache location")
    return target


def _compact(full, digest):
    summaries = []
    for item in full["placements"]:
        x, y = zip(*item["polygon"])
        summaries.append(dict(id=item["id"], x_mm=item["x_mm"], y_mm=item["y_mm"],
                              angle_deg=item["angle_deg"], outer_vertex_count=len(x),
                              hole_count=len(item["holes"]), bbox_mm=[min(x), min(y), max(x), max(y)]))
    return dict(full, placements=[], placement_summaries=summaries, response_mode="compact",
                geometry_ref="nesting:" + digest, layout_sha256=digest)


def restore_layout(layout):
    """Resolve only a digest, never a supplied path. Bind all summaries to the same payload."""
    if not {"response_mode", "placement_summaries", "geometry_ref", "layout_sha256"} & layout.keys():
        if "placed_count" in layout and layout["placed_count"] != len(layout.get("placements") or []):
            raise ValueError("Placement count mismatch")
        return layout
    digest = layout.get("layout_sha256")
    if (not isinstance(digest, str) or not re.fullmatch("[0-9a-f]{64}", digest)
            or layout.get("geometry_ref") != "nesting:" + digest):
        raise ValueError("Invalid geometry reference")
    try:
        raw = _cache_file(digest).read_bytes()
        if sha256(raw).hexdigest() != digest:
            raise ValueError("Geometry digest mismatch")
        full = json.loads(raw)
        if (not full["placements"] or len(full["placements"]) != full["placed_count"]
                or canonical_bytes(_compact(full, digest)) != canonical_bytes(layout)):
            raise ValueError("Layout summary mismatch")
        return full
    except (OSError, ValueError, TypeError, KeyError, RecursionError) as exc:
        raise ValueError("Geometry cache missing or inconsistent") from exc


def validate_sheet_layout(layout: dict[str, Any]) -> dict[str, Any]:
    """Independently verify sheet bounds, positive-area overlap, and exact kerf spacing."""
    try:
        layout = restore_layout(layout)
    except ValueError:
        return dict(**make_meta(tool_name="validate_sheet_layout"), valid=False, status="fail",
                    c2_status="failed", kerf_mm=layout.get("kerf_mm", 0), margin_mm=layout.get("margin_mm", 0),
                    checked_count=0, valid_placement_ids=[], rejected_placement_ids=[],
                    violations=[dict(code="INVALID_GEOMETRY_REFERENCE", severity="error",
                                     placement_ids=[], message="Geometry cache verification failed.")])
    sheet_w = float(layout.get("sheet_w_mm", 0.0))
    sheet_h = float(layout.get("sheet_h_mm", 0.0))
    margin_mm = float(layout.get("margin_mm", 0.0))
    kerf_mm = float(layout.get("kerf_mm", 0.0))
    placements = list(layout.get("placements") or [])

    violations: list[dict[str, Any]] = []
    rejected_ids: set[str] = set()

    if not all(map(math.isfinite, (sheet_w, sheet_h, margin_mm, kerf_mm))):
        violations.append(dict(code="INVALID_PARAMETER", severity="error", placement_ids=[],
                               message="Sheet dimensions and clearances must be finite."))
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

    tree = STRtree([p for _, p in parsed_polys])
    for i in range(len(parsed_polys)):
        id_a, poly_a = parsed_polys[i]
        x, y, right, top = poly_a.bounds
        gap = max(0.0, kerf_mm) if math.isfinite(kerf_mm) else 0.0
        nearby = tree.query(box(x - gap, y - gap, right + gap, top + gap))
        for j in sorted(idx for idx in nearby if idx > i):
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


def _part_geometry(outer, holes):
    shell = Polygon(outer)
    if shell.is_empty or not shell.is_valid or shell.has_z:
        raise ValueError("Invalid outer contour")
    rings = list(shell.interiors)
    area = shell.area
    for hole in holes or []:
        if isinstance(hole, dict) and "r" in hole:
            center, radius = Point(hole["cx"], hole["cy"]), hole["r"]
            if radius <= 0 or not shell.contains(center) or shell.boundary.distance(center) <= radius:
                raise ValueError("Invalid circular hole")
            rings.append(center.buffer(radius, quad_segs=48).exterior)
            area -= math.pi * radius**2
        else:
            cut = Polygon(hole["polygon"] if isinstance(hole, dict) else hole)
            rings.append(cut.exterior)
            area -= cut.area
    part = Polygon(shell.exterior, rings)
    if not part.is_valid or not math.isfinite(area) or area <= 0:
        raise ValueError("Invalid part or hole geometry")
    return part, area


def _orient(part, angle):
    rotated = rotate(part, angle, origin=(0, 0))
    x, y, _, _ = rotated.bounds
    return translate(rotated, -x, -y)


def _grid_candidates(w, h, width, height, gap, rotate_ok):
    # Two-strip search adapted from baseline engine/nester.py:129-186.
    def grid(angle, x, y, zone_w, zone_h):
        dx, dy = (h, w) if angle else (w, h)
        cols = int((zone_w + gap + 1e-9) / (dx + gap))
        rows = int((zone_h + gap + 1e-9) / (dy + gap))
        return [(x + i * (dx + gap), y + j * (dy + gap), angle)
                for j in range(rows) for i in range(cols)]

    yield "grid_0", grid(0, 0, 0, width, height)
    if not rotate_ok or w == h:
        return
    yield "grid_90", grid(90, 0, 0, width, height)
    # Reversing the order of the two zones preserves capacity.
    for axis, extent, size in (("x", width, w), ("y", height, h)):
        for i in range(1, int((extent + gap) / (size + gap)) + 1):
            split = i * (size + gap)
            if axis == "x":
                a = grid(0, 0, 0, split - gap, height)
                b = grid(90, split, 0, width - split, height)
            else:
                a = grid(0, 0, 0, width, split - gap)
                b = grid(90, 0, split, width, height - split)
            if a and b:
                yield "mixed_" + axis, a + b


def _interlock_candidates(shapes, width, height, gap):
    # Alternating pitch concept: baseline engine/nester.py:203-220,261-279.
    # Use solid exteriors. Even zero kerf may never permit positive-area overlap.
    first = Polygon(shapes[0].exterior)
    second = Polygon(shapes[180].exterior)
    _, _, w, h = first.bounds
    for axis in ("x", "y"):
        lo, hi = 0.0, (w if axis == "x" else h) + gap
        for _ in range(45):
            mid = (lo + hi) / 2
            offset = (mid, 0) if axis == "x" else (0, mid)
            other = translate(second, *offset)
            if first.distance(other) < gap or first.intersection(other).area > 0:
                lo = mid
            else:
                hi = mid
        dx, dy = (hi, 0) if axis == "x" else (0, hi)
        cells = _grid_candidates(w + dx, h + dy, width, height, gap, False)
        _, grid = next(cells)
        yield "interlock_0_180_" + axis, [
            pos for x, y, _ in grid for pos in ((x, y, 0), (x + dx, y + dy, 180))
        ]


def _placement(i, shape, x, y, angle):
    def coords(ring):
        return [[px + x, py + y] for px, py in ring.coords[:-1]]

    return dict(id=f"P{i}", x_mm=x, y_mm=y, angle_deg=angle,
                polygon=coords(shape.exterior), holes=[coords(r) for r in shape.interiors])


def optimize_sheet_nesting(part_polygon, *, holes=None, sheet_w_mm=1000.0, sheet_h_mm=500.0,
                           margin_mm=10.0, kerf_mm=4.0, allow_rotation=True, target_quantity=0,
                           response_mode="full"):
    """Optimize one sheet, repeating its validated pattern for larger orders."""
    if response_mode not in ("full", "compact"):
        raise ValueError("Invalid response_mode")
    sheet = dict(sheet_w_mm=sheet_w_mm, sheet_h_mm=sheet_h_mm, margin_mm=margin_mm, kerf_mm=kerf_mm)
    if (not all(type(n) in (float, int) and math.isfinite(n) for n in sheet.values())
            or type(target_quantity) is not int or target_quantity < 0
            or type(allow_rotation) is not bool or not validate_sheet_layout(sheet)["valid"]):
        raise ValueError("Invalid sheet dimensions, gap or order parameters")
    if isinstance(part_polygon, dict):
        if not {"outer", "holes", "unfolded_length_mm", "unfolded_width_mm"} <= part_polygon.keys():
            raise ValueError("Expected a developed blank")
        if holes is not None and holes != part_polygon["holes"]:
            raise ValueError("Conflicting developed blank holes")
        part_polygon, holes = part_polygon["outer"], part_polygon["holes"]
    part, area = _part_geometry(part_polygon, holes)
    shapes = {a: _orient(part, a) for a in (0, 90, 180)}
    _, _, w, h = shapes[0].bounds
    width, height = sheet_w_mm - margin_mm * 2, sheet_h_mm - margin_mm * 2

    def candidates():
        yield from _grid_candidates(w, h, width, height, kerf_mm, allow_rotation)
        if allow_rotation and Polygon(part.exterior).area < w * h:
            yield from _interlock_candidates(shapes, width, height, kerf_mm)

    best = []
    for strategy, pattern in candidates():
        pattern = pattern[:target_quantity or None]
        if target_quantity and len(best) == target_quantity:
            break
        if len(pattern) <= len(best):
            continue
        items = [_placement(i, shapes[a], x + margin_mm, y + margin_mm, a)
                 for i, (x, y, a) in enumerate(pattern, 1)]
        validation = validate_sheet_layout({**sheet, "placements": items})
        if validation["valid"]:
            best, chosen, check = items, strategy, validation
    if not best:
        raise ValueError("No valid placement fits the sheet")
    count = len(best)
    scale = count * 100 / (sheet_w_mm * sheet_h_mm)
    result = dict(**sheet, strategy=chosen, placed_count=count, target_quantity=target_quantity,
                  sheet_count=math.ceil((target_quantity or count) / count),
                  bbox_utilization_pct=round(w * h * scale, 6),
                  net_utilization_pct=round(area * scale, 6), placements=best, validation=check)
    full = {**make_meta(tool_name="optimize_sheet_nesting", source="polygon", is_estimated=True),
            "revision_id": compute_payload_hash(result), **result}
    if response_mode == "full":
        return full
    raw = canonical_bytes(full)
    digest = sha256(raw).hexdigest()
    try:
        atomic_write(_cache_file(digest), raw)
    except OSError as exc:
        raise ValueError("Cannot store layout geometry") from exc
    return _compact(full, digest)


def _render(path, shapes, bounds, title, *, sheet=False):
    from PIL import Image, ImageDraw, ImageFont

    canvas = Image.new("RGB", (1800, 960), "white")
    draw = ImageDraw.Draw(canvas)
    navy, teal = "#163953", "#086f74"
    font = ImageFont.load_default(size=38)
    draw.text((55, 22), title, fill=navy, font=font)
    draw.line((55, 83, 1745, 83), fill=teal, width=4)
    x, y, right, top = bounds
    scale = min(1680 / (right - x), 800 / (top - y))

    def xy(px, py):
        return (900 + (px - (x + right) / 2) * scale,
                520 - (py - (y + top) / 2) * scale)

    if sheet:
        draw.rectangle([xy(x, top), xy(right, y)], fill="#f2f6fa", outline=navy, width=4)
    for shape, angle in shapes:
        draw.polygon([xy(*p) for p in shape.exterior.coords],
                     fill="#bae3dd" if angle == 0 else "#c7d9f1", outline=navy, width=3 if sheet else 6)
        for ring in shape.interiors:
            draw.polygon([xy(*p) for p in ring.coords], fill="white", outline=teal,
                         width=2 if sheet else 5)
    if not hasattr(path, "write"):
        path = output_path(path, ".png")
        path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(path, format="PNG")


def render_layout_png(nesting_result, out_png_path):
    result = restore_layout(nesting_result)
    w, h = result["sheet_w_mm"], result["sheet_h_mm"]
    shapes = ((Polygon(p["polygon"], p.get("holes")), p.get("angle_deg", 0))
              for p in result["placements"])
    label = f"SHEET   {w:g} x {h:g} mm     /     {len(result['placements'])} PCS"
    _render(out_png_path, shapes, (0, 0, w, h), label, sheet=True)


def render_part_sketch_png(parsed_result, out_png_path, *, op_label=""):
    p = parsed_result
    part, _ = _part_geometry(p["outer"], p["circle_holes"] + p["slot_cutouts"])
    label = f"{op_label}    {p['bbox_w_mm']:g} x {p['bbox_h_mm']:g} mm    /    t = {p['thickness_mm']:g} mm"
    _render(out_png_path, [(part, 0)], part.bounds, label)
