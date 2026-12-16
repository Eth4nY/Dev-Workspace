"""Single flat part in explicit millimetres. Curves are tessellated for topology."""

from hashlib import sha256
from io import StringIO
import math
from pathlib import Path

from shapely.geometry import LineString, Polygon
from shapely.ops import polygonize_full

from aerosheet.contracts import make_meta
from aerosheet.materials import resolve_material
from aerosheet.sample_registry import UnregisteredSampleError, verify_sample_registered


def _edges(entity):
    # Entity families and ring classification: legacy_demo/engine/cad_parser.py:128-205.
    kind = entity.dxftype()
    d = entity.dxf
    if d.is_supported("extrusion") and d.get("extrusion", (0, 0, 1)) != (0, 0, 1):
        raise ValueError("Unsupported DXF plane")
    if kind in ("LWPOLYLINE", "POLYLINE"):
        if kind == "POLYLINE" and not entity.is_2d_polyline:
            raise ValueError("Expected a planar 2D polyline")
        segments = list(entity.virtual_entities())  # Includes bulges as arcs.
        if not segments:
            raise ValueError("Empty polyline")
        for segment in segments:
            yield from _edges(segment)
        return
    if kind == "LINE":
        points = [d.start, d.end]
    elif kind in ("ARC", "CIRCLE"):
        if not math.isfinite(d.radius) or d.radius <= 0:
            raise ValueError("Invalid radius")
        start, end = (0, 360) if kind == "CIRCLE" else (d.start_angle, d.end_angle)
        span = (end - start) % 360 or 360
        if kind == "ARC" and start == end:
            raise ValueError("Degenerate arc")
        start %= 360
        # Include quadrant extrema so the bounding box does not shrink.
        angles = [start + i * span / math.ceil(span) for i in range(math.ceil(span))]
        angles += [start + span] + [a for a in range(0, 721, 90) if start < a < start + span]
        points = entity.vertices(sorted(set(angles)))
    else:
        raise ValueError(f"Unsupported DXF geometry: {kind}")
    coords = []
    for p in points:
        if not all(map(math.isfinite, p)) or p.z != 0:
            raise ValueError("Expected finite XY geometry at z=0")
        point = (round(p.x, 9), round(p.y, 9))
        if not coords or coords[-1] != point:
            coords.append(point)
    line = LineString(coords)
    if not line.length or not line.is_simple:
        raise ValueError("Invalid DXF segment")
    yield kind, line


def _corners(coords, ring):
    # Angular threshold from legacy_demo/engine/cad_parser.py:244-263.
    for i, (x, y) in enumerate(coords):
        a, b = coords[i - 1], coords[(i + 1) % len(coords)]
        angle = abs(math.remainder(math.atan2(a[1] - y, a[0] - x)
                                   - math.atan2(b[1] - y, b[0] - x), math.tau))
        if math.degrees(angle) < 162:
            yield dict(x=x, y=y, angle_deg=round(math.degrees(angle), 6), ring=ring)


def _contours(doc):
    lines, circles = [], {}
    curved = False
    for entity in doc.modelspace():
        if entity.dxftype() in {"TEXT", "MTEXT", "DIMENSION", "POINT"}:
            continue
        for kind, line in _edges(entity):
            curved |= kind in ("ARC", "CIRCLE")
            if kind == "CIRCLE":
                d = entity.dxf
                circles[Polygon(line).normalize().wkb] = dict(cx=d.center.x, cy=d.center.y, r=d.radius)
            lines.append(line)
    faces, cuts, dangles, invalid = polygonize_full(lines)
    if faces.is_empty or any(not g.is_empty for g in (cuts, dangles, invalid)):
        raise ValueError("Open, repeated or invalid DXF contours")
    rings = sorted((Polygon(f.exterior) for f in faces.geoms), key=lambda p: -p.area)
    part = Polygon(rings[0].exterior, [p.exterior for p in rings[1:]])
    if not part.is_valid or any(not p.is_valid or p.area <= 0 for p in rings):
        raise ValueError("Require one outer boundary and disjoint internal cuts")
    # GEOS permits point contact between rings. Such a cut has no remaining web.
    if any(not p.boundary.disjoint(q.boundary) for i, p in enumerate(rings) for q in rings[:i]):
        raise ValueError("Touching contours")
    return rings, circles, curved


def parse_dxf_2d(dxf_path, *, material=None, thickness_mm=None,
                 sample_registry_path=None, strict_registry=False):
    path = Path(dxf_path)
    record = verify_sample_registered(path, sample_registry_path) if strict_registry else None
    raw = path.read_bytes()
    digest = sha256(raw).hexdigest()
    if record and record["sha256"] != digest:
        raise UnregisteredSampleError("Sample changed after verification")
    if (type(thickness_mm) not in (float, int) or not math.isfinite(thickness_mm)
            or thickness_mm <= 0):
        raise ValueError("Positive thickness_mm required")

    import ezdxf
    from ezdxf.filemanagement import dxf_stream_info

    info = dxf_stream_info(StringIO(raw.decode("ascii", errors="ignore")))
    doc = ezdxf.read(StringIO(raw.decode(info.encoding), newline=None))
    if doc.header.get("$INSUNITS") != ezdxf.units.MM:
        raise ValueError("Explicit DXF millimetres required")
    rings, circles, curved = _contours(doc)
    holes, slots, corners = [], [], []
    removed = inner = 0.0
    for i, poly in enumerate(rings):
        coords = [list(p) for p in poly.exterior.coords[:-1]]
        circle = circles.get(poly.normalize().wkb)
        if circle:
            area, length = math.pi * circle["r"]**2, math.tau * circle["r"]
        else:
            area, length = poly.area, poly.length
            corners.extend(_corners(coords, i))
        if not i:
            gross, perimeter, outer = area, length, coords
        else:
            removed += area
            inner += length
            if circle:
                holes.append(circle)
            else:
                slots.append(coords)
    x, y, xmax, ymax = rings[0].bounds
    net, cut = gross - removed, perimeter + inner
    if net <= 0:
        raise ValueError("Non-positive net area")
    surface = 2 * net + cut * thickness_mm
    volume = net * thickness_mm
    alloy = resolve_material(material)
    return {
        **make_meta(tool_name="parse_dxf_2d", source="registered_dxf" if record else "dxf",
                    is_estimated=curved),
        "revision_id": digest, "filename": path.name, "parse_mode": "2D DXF",
        "thickness_mm": thickness_mm, "thickness_source": "输入参数",
        "outer": outer, "circle_holes": holes, "slot_cutouts": slots,
        "sharp_corners": corners, "sharp_corner_count": len(corners),
        "bbox_w_mm": xmax - x, "bbox_h_mm": ymax - y, "bbox_z_mm": thickness_mm,
        "gross_area_mm2": gross, "hole_area_mm2": removed, "net_area_mm2": net,
        "outer_perimeter_mm": perimeter, "inner_perimeter_mm": inner,
        "total_cut_perimeter_mm": cut, "total_surface_area_mm2": surface,
        "total_surface_area_m2": surface / 1e6, "volume_mm3": volume, "volume_cm3": volume / 1000,
        "material": alloy["material"], "material_status": alloy["status"],
        "error_code": alloy["error_code"], "density_g_cm3": alloy["density_g_cm3"],
        "mass_g": volume / 1000 * alloy["density_g_cm3"] if alloy["known"] else None,
    }
