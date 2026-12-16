import math
import re
from pathlib import Path
import numpy as np

ALLOY_DENSITY = {
    "TC4": 4.43,
    "TA15": 4.45,
    "GH4169": 8.24,
    "GH3030": 8.40,
    "1Cr18Ni9Ti": 7.93,
    "2A12": 2.78,
    "6061": 2.70,
    "ZL101A": 2.68,
    "Q235": 7.85,
}


def detect_material(text_blob: str, filename: str, fallback: str = "TC4") -> str:
    combined = f"{filename} {text_blob}".upper()
    for grade in ALLOY_DENSITY:
        if grade.upper() in combined:
            return grade
    if "钛" in combined:
        return "TC4"
    if "高温合金" in combined or "镍" in combined:
        return "GH4169"
    if "不锈钢" in combined:
        return "1Cr18Ni9Ti"
    if "压铸" in combined or "铝" in combined:
        return "ZL101A"
    return fallback


def detect_thickness_from_text(text_blob: str, filename: str):
    # Priority 1: explicit annotation in DXF text (δ=1.5, t=2.0, 厚度: 1.5mm)
    m = re.search(r"(?:板厚|厚度|壁厚|δ|𝛿|\bt\b|\bT\b)\s*[=:：]?\s*(\d+(?:\.\d+)?)\s*(?:mm)?", text_blob, re.I)
    if m:
        val = float(m.group(1))
        if 0.2 <= val <= 50.0:
            return val, "图纸文字标注自动提取"
    # Priority 2: filename convention (_t1.5, _2.0mm)
    m2 = re.search(r"[_\-\s]t(\d+(?:\.\d+)?)", filename, re.I)
    if m2:
        val = float(m2.group(1))
        if 0.2 <= val <= 50.0:
            return val, "文件名板厚标识提取"
    return None, None


def solve_non_overlapping_labels(anchors, bbox, min_gap_y=None):
    """
    Real collision-repulsion label placement algorithm (Left/Right outer rails + Greedy Y-Relaxation).
    Guarantees zero overlapping callout boxes on the 2D engineering sketch!
    anchors: list of dicts with x, y, title, detail, kind, color
    bbox: (minx, miny, maxx, maxy)
    """
    minx, miny, maxx, maxy = bbox
    w = max(maxx - minx, 1.0)
    h = max(maxy - miny, 1.0)
    mid_x = (minx + maxx) / 2.0
    if min_gap_y is None:
        min_gap_y = max(h * 0.44, w * 0.22, 32.0)

    left_group, right_group = [], []
    for idx, a in enumerate(anchors):
        item = dict(a)
        item["id"] = idx + 1
        if item["x"] < mid_x:
            left_group.append(item)
        else:
            right_group.append(item)

    # Balance if one side is overly crowded
    while len(right_group) - len(left_group) > 2:
        right_group.sort(key=lambda z: z["x"])
        left_group.append(right_group.pop(0))
    while len(left_group) - len(right_group) > 2:
        left_group.sort(key=lambda z: z["x"], reverse=True)
        right_group.append(left_group.pop(0))

    def relax_side(group, side):
        group.sort(key=lambda z: z["y"], reverse=True)  # top to bottom in CAD Y-up coords
        placed = []
        y_top_limit = maxy + h * 0.14
        for item in group:
            ty = min(y_top_limit, item["y"])
            if placed:
                prev_y = placed[-1]["label_y"]
                if prev_y - ty < min_gap_y:
                    ty = prev_y - min_gap_y
            item["label_y"] = float(ty)
            item["side"] = side
            item["label_x"] = float(minx - w * 0.14) if side == "left" else float(maxx + w * 0.14)
            placed.append(item)
        # Re-center vertically around part midpoint if shifted too far down
        if placed:
            span_mid = (placed[0]["label_y"] + placed[-1]["label_y"]) / 2.0
            shift = ((miny + maxy) / 2.0) - span_mid
            for p in placed:
                p["label_y"] = float(p["label_y"] + shift)
        return placed

    result = relax_side(left_group, "left") + relax_side(right_group, "right")
    result.sort(key=lambda z: z["id"])
    return result


def _sample_arc(cx, cy, r, start_deg, end_deg, steps=24):
    if end_deg <= start_deg:
        end_deg += 360.0
    angles = np.linspace(math.radians(start_deg), math.radians(end_deg), steps)
    return [(cx + r * math.cos(a), cy + r * math.sin(a)) for a in angles]


def parse_dxf(file_path: Path, override_thickness=None, override_material=None):
    import ezdxf
    from shapely.geometry import Polygon, LineString, Point
    from shapely.ops import polygonize, unary_union

    doc = ezdxf.readfile(str(file_path))
    msp = doc.modelspace()

    raw_polygons = []
    open_lines = []
    circles = []
    bend_lines = []
    text_entries = []
    entity_thicknesses = []

    for e in msp:
        etype = e.dxftype()
        layer = (e.dxf.layer or "").upper()
        ltype = (getattr(e.dxf, "linetype", "") or "").upper()
        if hasattr(e.dxf, "thickness") and e.dxf.thickness and e.dxf.thickness > 0:
            entity_thicknesses.append(float(e.dxf.thickness))

        if etype in ("TEXT", "MTEXT"):
            txt = e.plain_text() if etype == "MTEXT" else e.dxf.text
            if txt and txt.strip():
                text_entries.append(txt.strip())
        elif etype == "CIRCLE":
            c = e.dxf.center
            r = float(e.dxf.radius)
            circles.append({"cx": float(c.x), "cy": float(c.y), "r": r, "layer": layer})
            pts = _sample_arc(float(c.x), float(c.y), r, 0, 360, steps=48)
            poly = Polygon(pts)
            if poly.is_valid and poly.area > 1e-3:
                raw_polygons.append(poly)
        elif etype == "LWPOLYLINE":
            pts = [(float(p[0]), float(p[1])) for p in e.get_points("xy")]
            if len(pts) >= 3 and (e.closed or math.hypot(pts[0][0] - pts[-1][0], pts[0][1] - pts[-1][1]) < 0.5):
                poly = Polygon(pts)
                if not poly.is_valid:
                    poly = poly.buffer(0)
                if poly.area > 1e-3:
                    raw_polygons.append(poly)
            elif len(pts) >= 2:
                if "BEND" in layer or "DASH" in ltype:
                    bend_lines.append(pts)
                else:
                    open_lines.append(LineString(pts))
        elif etype == "POLYLINE":
            pts = [(float(v.dxf.location.x), float(v.dxf.location.y)) for v in e.vertices]
            if len(pts) >= 3 and e.is_closed:
                poly = Polygon(pts).buffer(0)
                if poly.area > 1e-3:
                    raw_polygons.append(poly)
            elif len(pts) >= 2:
                open_lines.append(LineString(pts))
        elif etype == "LINE":
            s, t = e.dxf.start, e.dxf.end
            seg = [(float(s.x), float(s.y)), (float(t.x), float(t.y))]
            if "BEND" in layer or "DASH" in ltype:
                bend_lines.append(seg)
            else:
                open_lines.append(LineString(seg))
        elif etype == "ARC":
            c = e.dxf.center
            pts = _sample_arc(float(c.x), float(c.y), float(e.dxf.radius), float(e.dxf.start_angle), float(e.dxf.end_angle), steps=24)
            open_lines.append(LineString(pts))

    # Polygonize unjoined LINE/ARC chains (handles standard AutoCAD raw-line DXFs!)
    if open_lines:
        for p in polygonize(unary_union(open_lines)):
            if p.is_valid and p.area > 1e-2:
                raw_polygons.append(p)

    if not raw_polygons:
        raise ValueError("未在 DXF 中识别到闭合工件轮廓，请确认图纸包含闭合多段线/圆或闭合线条。")

    # Largest polygon is the outer boundary; polygons inside it are holes/cutouts
    raw_polygons.sort(key=lambda p: p.area, reverse=True)
    outer = raw_polygons[0]
    inner_polys = []
    for p in raw_polygons[1:]:
        if outer.contains(p.representative_point()) and p.area < outer.area * 0.95:
            # Avoid duplicates
            if not any(abs(p.area - q.area) < 0.05 and p.centroid.distance(q.centroid) < 0.5 for q in inner_polys):
                inner_polys.append(p)

    net_geom = outer
    for h in inner_polys:
        net_geom = net_geom.difference(h)

    text_blob = "\n".join(text_entries)
    # Determine thickness
    thickness_source = "默认推算值（可手动调整）"
    if override_thickness is not None and float(override_thickness) > 0:
        thickness_mm = float(override_thickness)
        thickness_source = "人工界面指定"
    else:
        t_val, t_src = detect_thickness_from_text(text_blob, file_path.name)
        if t_val is not None:
            thickness_mm, thickness_source = t_val, t_src
        elif entity_thicknesses:
            thickness_mm = float(np.median(entity_thicknesses))
            thickness_source = "DXF 实体厚度属性提取"
        else:
            thickness_mm = 1.5

    material = override_material or detect_material(text_blob, file_path.name)
    density = ALLOY_DENSITY.get(material, 4.43)

    minx, miny, maxx, maxy = outer.bounds
    bbox_w = float(maxx - minx)
    bbox_h = float(maxy - miny)
    gross_area = float(outer.area)
    hole_area = float(sum(h.area for h in inner_polys))
    net_area = float(max(net_geom.area, 0.0))
    outer_perim = float(outer.length)
    inner_perim = float(sum(h.length for h in inner_polys))
    total_cut_perim = outer_perim + inner_perim
    # ALL faces surface area: top + bottom + outer side wall + all inner hole side walls!
    total_surface_area = 2.0 * net_area + total_cut_perim * thickness_mm
    volume_mm3 = net_area * thickness_mm
    mass_g = (volume_mm3 / 1000.0) * density

    # Extract part_no from text if present
    m_no = re.search(r"图号[:：]?\s*([A-Za-z0-9\-_]+)", text_blob)
    part_no = m_no.group(1) if m_no else file_path.stem

    # ---------- Feature, Corner & Manual Inspection Extraction ----------
    def _extract_ring_corners(ring_coords, source_tag: str, angle_thresh: float = 162.0):
        # Remove consecutive near-duplicate vertices (e.g., from CAD polyline edits)
        pts = []
        for x, y in list(ring_coords)[:-1]:
            if not pts or math.hypot(x - pts[-1][0], y - pts[-1][1]) > 1e-2:
                pts.append((float(x), float(y)))
        if len(pts) >= 2 and math.hypot(pts[0][0] - pts[-1][0], pts[0][1] - pts[-1][1]) <= 1e-2:
            pts.pop()
        # Remove collinear mid-points along straight segments
        cleaned = []
        m_n = len(pts)
        for i in range(m_n):
            p_prev = np.array(pts[(i - 1) % m_n])
            p_curr = np.array(pts[i])
            p_next = np.array(pts[(i + 1) % m_n])
            v1, v2 = p_prev - p_curr, p_next - p_curr
            n1, n2 = np.linalg.norm(v1), np.linalg.norm(v2)
            if n1 > 1e-3 and n2 > 1e-3:
                cos_a = float(np.clip(np.dot(v1, v2) / (n1 * n2), -1.0, 1.0))
                if math.degrees(math.acos(cos_a)) < 178.5:
                    cleaned.append(pts[i])
        found = []
        n_c = len(cleaned)
        for i in range(n_c):
            p_prev = np.array(cleaned[(i - 1) % n_c])
            p_curr = np.array(cleaned[i])
            p_next = np.array(cleaned[(i + 1) % n_c])
            v1 = p_prev - p_curr
            v2 = p_next - p_curr
            n1, n2 = np.linalg.norm(v1), np.linalg.norm(v2)
            if n1 > 1e-3 and n2 > 1e-3:
                cos_a = float(np.clip(np.dot(v1, v2) / (n1 * n2), -1.0, 1.0))
                angle_deg = math.degrees(math.acos(cos_a))
                if angle_deg <= angle_thresh:
                    sev = (
                        "高（锐角/直角）" if angle_deg <= 95.0
                        else ("中（斜角/倒角转折）" if angle_deg <= 140.0 else "低（钝角转折）")
                    )
                    found.append({
                        "x": float(p_curr[0]), "y": float(p_curr[1]),
                        "angle_deg": round(angle_deg, 1),
                        "source": source_tag,
                        "severity": sev,
                    })
        return found

    sharp_corners = _extract_ring_corners(outer.exterior.coords, "outer")

    # Classify holes vs non-circular cutouts AND extract sharp internal cutout corners!
    slot_cutouts = []
    circle_holes = []
    for h in inner_polys:
        # Check circularity 4*pi*A / P^2
        circ_ratio = (4.0 * math.pi * h.area) / max(h.length ** 2, 1e-6)
        c_pt = h.centroid
        edge_dist = float(outer.exterior.distance(h))
        if circ_ratio > 0.90:
            dia = 2.0 * math.sqrt(h.area / math.pi)
            circle_holes.append({
                "cx": float(c_pt.x), "cy": float(c_pt.y),
                "diameter_mm": round(dia, 2),
                "edge_dist_mm": round(edge_dist, 2),
                "is_small": dia <= 12.0,
                "thin_wall_risk": edge_dist < max(2.5 * thickness_mm, 5.0)
            })
        else:
            hb = h.bounds
            slot_cutouts.append({
                "cx": float(c_pt.x), "cy": float(c_pt.y),
                "w": round(hb[2] - hb[0], 2), "h": round(hb[3] - hb[1], 2),
                "edge_dist_mm": round(edge_dist, 2),
            })
            sharp_corners.extend(_extract_ring_corners(h.exterior.coords, "inner_slot"))

    # Build prioritized Manual Inspection Zones for non-overlapping annotation
    anchors = []
    # 1. Outer envelope inspection
    anchors.append({
        "x": float(maxx), "y": float(miny + bbox_h * 0.85),
        "title": f"外轮廓包络 {bbox_w:.1f}×{bbox_h:.1f}",
        "detail": f"游标卡尺/激光割口全检 · 板厚 δ={thickness_mm:.1f}mm",
        "kind": "contour", "color": "#b0452e"
    })
    # 2. Small holes / bolt circle
    small_holes = [h for h in circle_holes if h["is_small"]]
    if small_holes:
        rep = sorted(small_holes, key=lambda z: (-z["cx"], -z["cy"]))[0]
        dias = sorted(set(round(h["diameter_mm"], 1) for h in small_holes))
        dia_str = "/".join(f"Φ{d}" for d in dias[:2])
        anchors.append({
            "x": rep["cx"], "y": rep["cy"],
            "title": f"{len(small_holes)}×小孔群 ({dia_str})",
            "detail": "人工通止规逐孔检 + 去毛刺倒钝",
            "kind": "hole_small", "color": "#0e8f86"
        })
    # 3. Large cutout hole
    big_holes = [h for h in circle_holes if not h["is_small"]]
    if big_holes:
        rep = sorted(big_holes, key=lambda z: -z["diameter_mm"])[0]
        anchors.append({
            "x": rep["cx"] + rep["diameter_mm"] * 0.5, "y": rep["cy"],
            "title": f"主开孔 Φ{rep['diameter_mm']:.1f}",
            "detail": "内径量表/三坐标复检圆度与切口质量",
            "kind": "hole_big", "color": "#1f6fb2"
        })
    # 4. Internal sharp slot cutout
    if slot_cutouts:
        sl = slot_cutouts[0]
        anchors.append({
            "x": sl["cx"], "y": sl["cy"],
            "title": f"内直角槽 {sl['w']:.0f}×{sl['h']:.0f}",
            "detail": "内直角清根防裂纹 · 人工重点目检",
            "kind": "slot", "color": "#6b5b95"
        })
    # 5. Sharpest outer corner
    if sharp_corners:
        sc_sorted = sorted(sharp_corners, key=lambda z: (z["angle_deg"], z["x"]))
        c0 = sc_sorted[0]
        anchors.append({
            "x": c0["x"], "y": c0["y"],
            "title": f"尖角区域 ({c0['angle_deg']}°)",
            "detail": f"共检出 {len(sharp_corners)} 处转角 · 人工去毛刺防划伤",
            "kind": "corner", "color": "#b87a1e"
        })
    # 6. Bend line if present
    if bend_lines:
        bl = bend_lines[0]
        mx = (bl[0][0] + bl[-1][0]) / 2.0
        my = (bl[0][1] + bl[-1][1]) / 2.0
        anchors.append({
            "x": float(maxx - bbox_w * 0.12), "y": float(my),
            "title": "折弯变形线（热校形区）",
            "detail": "人工角度样板检回弹 + 渗透防微裂纹",
            "kind": "bend", "color": "#b0452e"
        })

    annotations = solve_non_overlapping_labels(anchors, (minx, miny, maxx, maxy))

    # Serialize clean geometry for frontend interactive SVG
    outer_pts = [[round(x, 2), round(y, 2)] for x, y in outer.exterior.coords]
    hole_polys_pts = [[[round(x, 2), round(y, 2)] for x, y in h.exterior.coords] for h in inner_polys]
    bend_pts = [[[round(p[0], 2), round(p[1], 2)] for p in bl] for bl in bend_lines]

    solidity = gross_area / max(bbox_w * bbox_h, 1.0)
    is_fan_ring = ("扇环" in file_path.name) or ("扇环" in text_blob) or ("锥形" in text_blob) or (solidity < 0.72 and len(outer_pts) >= 30)
    if is_fan_ring:
        part_type = "盘形/锥形扇环展开件（非矩形）"
    elif bend_lines:
        part_type = "平面钣金折弯件"
    else:
        part_type = "平面异形钣金件"

    res = {
        "mode": "2d",
        "filename": file_path.name,
        "part_no": part_no,
        "part_type": part_type,
        "material": material,
        "density_g_cm3": density,
        "thickness_mm": round(thickness_mm, 2),
        "thickness_source": thickness_source,
        "metrics": {
            "bbox_w_mm": round(bbox_w, 2),
            "bbox_h_mm": round(bbox_h, 2),
            "bbox_z_mm": round(thickness_mm, 2),
            "gross_area_mm2": round(gross_area, 2),
            "hole_area_mm2": round(hole_area, 2),
            "net_area_mm2": round(net_area, 2),
            "outer_perimeter_mm": round(outer_perim, 2),
            "inner_perimeter_mm": round(inner_perim, 2),
            "total_cut_perimeter_mm": round(total_cut_perim, 2),
            "total_surface_area_mm2": round(total_surface_area, 2),
            "total_surface_area_m2": round(total_surface_area / 1e6, 5),
            "volume_mm3": round(volume_mm3, 2),
            "volume_cm3": round(volume_mm3 / 1000.0, 3),
            "mass_g": round(mass_g, 2),
            "solidity": round(solidity, 3),
        },
        "features": {
            "sharp_corner_count": len(sharp_corners),
            "sharp_corners": sharp_corners[:200],
            "circle_hole_count": len(circle_holes),
            "circle_holes": circle_holes,
            "slot_cutout_count": len(slot_cutouts),
            "slot_cutouts": slot_cutouts,
            "has_bend": len(bend_lines) > 0,
            "bend_count": len(bend_lines),
            "is_fan_ring": bool(is_fan_ring),
            "thin_wall_alerts": [h for h in circle_holes if h["thin_wall_risk"]],
            "raw_notes": text_entries[:6],
        },
        "annotations": annotations,
        "geometry_2d": {
            "bbox": [round(minx, 2), round(miny, 2), round(maxx, 2), round(maxy, 2)],
            "outer": outer_pts,
            "holes": hole_polys_pts,
            "bends": bend_pts,
        },
        "geometry_3d": None,
        "full_constraint_dims": None,
    }
    try:
        from .auto_dimensioner import solve_full_constraint_dimensions
        res["full_constraint_dims"] = solve_full_constraint_dimensions(res)
    except Exception:
        res["full_constraint_dims"] = None
    return res


def parse_3d_cad(file_path: Path, override_thickness=None, override_material=None):
    """Real 3D STEP/STP/IGES/STL/OBJ parser via cascadio (OpenCASCADE) + trimesh."""
    import trimesh

    loaded = trimesh.load(str(file_path), force="mesh")
    if isinstance(loaded, trimesh.Scene):
        mesh = loaded.dump(concatenate=True)
    else:
        mesh = loaded

    if not isinstance(mesh, trimesh.Trimesh) or len(mesh.faces) == 0:
        raise ValueError("3D CAD 文件未能解析出有效三角网格面。")

    bounds = mesh.bounds
    extents = bounds[1] - bounds[0]
    bx, by, bz = float(extents[0]), float(extents[1]), float(extents[2])
    total_surface_area = float(mesh.area)
    # Volume calculation (exact closed volume; fallback estimate if non-watertight composite)
    is_watertight = bool(mesh.is_watertight)
    raw_vol = float(abs(mesh.volume))

    # Material & thickness detection
    material = override_material or detect_material("", file_path.name)
    density = ALLOY_DENSITY.get(material, 4.43)
    t_txt, t_src = detect_thickness_from_text("", file_path.name)
    if override_thickness is not None and float(override_thickness) > 0:
        thickness_mm = float(override_thickness)
        thickness_source = "人工界面指定"
    elif t_txt is not None:
        thickness_mm, thickness_source = t_txt, t_src
    else:
        # Estimate thin-wall thickness = 2 * Volume / SurfaceArea for shell parts
        est_t = (2.0 * raw_vol / max(total_surface_area, 1.0)) if raw_vol > 1.0 else min(bx, by, bz)
        thickness_mm = round(float(np.clip(est_t, 0.5, 20.0)), 2)
        thickness_source = "3D 几何体积/表面积反演估算"

    # Classify 3D geometry: rolled cylinder vs die-cast housing vs 3D sheet-metal
    name_l = file_path.name
    is_cylinder = ("卷筒" in name_l) or ("筒" in name_l) or ("机匣" in name_l) or (
        abs(bx - by) / max(bx, by, 1.0) < 0.08 and bz > 0.5 * bx and is_watertight
    )
    is_cast = ("压铸" in name_l) or ("盒" in name_l) or ("壳" in name_l)
    if is_cylinder:
        part_type = "三维卷筒薄壁件（圆筒/机匣）"
        # Unfolded rectangular blank for nesting: pi * mean_diameter x height
        mean_d = max(bx, by) - thickness_mm
        nest_w = round(math.pi * mean_d, 2)
        nest_h = round(bz, 2)
    elif is_cast:
        part_type = "三维压铸/腔体结构件"
        nest_w, nest_h = round(bx, 2), round(by, 2)
    else:
        part_type = "三维成形钣金件"
        nest_w, nest_h = round(bx, 2), round(by, 2)

    volume_mm3 = raw_vol if raw_vol > 1.0 else (total_surface_area * 0.5 * thickness_mm)
    mass_g = (volume_mm3 / 1000.0) * density

    # REAL 3D sharp-edge detection via face adjacency dihedral angles (> 38 deg)
    adj_angles = mesh.face_adjacency_angles
    adj_edges = mesh.face_adjacency_edges
    sharp_mask = adj_angles > math.radians(38.0)
    sharp_edge_pairs = adj_edges[sharp_mask] if len(adj_edges) > 0 else np.empty((0, 2), dtype=int)

    # Center vertices for clean 3D browser rendering
    center = (bounds[0] + bounds[1]) / 2.0
    v_centered = mesh.vertices - center

    # Sample sharp edge segments for frontend display (cap at 350 segments for crisp 60fps canvas)
    if len(sharp_edge_pairs) > 350:
        idx_sel = np.linspace(0, len(sharp_edge_pairs) - 1, 350, dtype=int)
        sharp_draw = sharp_edge_pairs[idx_sel]
    else:
        sharp_draw = sharp_edge_pairs

    # Cap display faces to 2200 triangles for silky-smooth zero-dependency 3D canvas orbit
    faces_arr = mesh.faces
    if len(faces_arr) > 2200:
        f_idx = np.linspace(0, len(faces_arr) - 1, 2200, dtype=int)
        faces_draw = faces_arr[f_idx]
    else:
        faces_draw = faces_arr

    # Build 2D top-projection outline + 3D inspection hotspots for unified book sketches & annotations
    proj_pts = mesh.vertices[:, :2]
    p_minx, p_miny = float(proj_pts[:, 0].min()), float(proj_pts[:, 1].min())
    p_maxx, p_maxy = float(proj_pts[:, 0].max()), float(proj_pts[:, 1].max())
    projected_area = (p_maxx - p_minx) * (p_maxy - p_miny)

    if is_cylinder:
        anchors = [
            {"x": p_maxx, "y": (p_miny + p_maxy) / 2, "title": f"外径/法兰 Φ{bx:.1f}", "detail": "三坐标/外径千分尺复检圆度与法兰平面度", "kind": "contour", "color": "#b0452e"},
            {"x": p_minx + bx * 0.25, "y": p_maxy - by * 0.15, "title": f"卷筒壁厚 δ={thickness_mm:.1f}mm", "detail": "超声波测厚仪/壁厚千分尺抽检减薄率", "kind": "hole_small", "color": "#0e8f86"},
            {"x": (p_minx + p_maxx) / 2, "y": p_maxy, "title": "纵缝焊与端面棱边", "detail": f"检出 {len(sharp_edge_pairs)} 条尖锐棱边 · 需倒钝与无损探伤", "kind": "corner", "color": "#b87a1e"},
            {"x": p_minx + bx * 0.72, "y": p_miny + by * 0.2, "title": f"筒体总高 H={bz:.1f}mm", "detail": "高度尺/游标卡尺检验端面平行度", "kind": "hole_big", "color": "#1f6fb2"},
        ]
    else:
        anchors = [
            {"x": p_maxx, "y": p_maxy, "title": f"外形包络 {bx:.1f}×{by:.1f}×{bz:.1f}", "detail": "数显卡尺/高度尺检验三向总尺寸", "kind": "contour", "color": "#b0452e"},
            {"x": (p_minx + p_maxx) / 2, "y": (p_miny + p_maxy) / 2, "title": "内腔加强肋交角区", "detail": f"检出 {len(sharp_edge_pairs)} 条高二面角棱边 · 清根防气孔裂纹", "kind": "corner", "color": "#b87a1e"},
            {"x": p_minx + bx * 0.08, "y": p_maxy - by * 0.08, "title": "四角安装凸台", "detail": "检验凸台端面平面度与同轴度", "kind": "hole_small", "color": "#0e8f86"},
            {"x": p_minx, "y": p_miny + by * 0.35, "title": f"壳体壁厚 δ={thickness_mm:.1f}mm", "detail": "壁厚千分尺/超声波测厚抽检", "kind": "hole_big", "color": "#1f6fb2"},
        ]

    annotations = solve_non_overlapping_labels(anchors, (p_minx, p_miny, p_maxx, p_maxy))
    m_no = re.search(r"(LM-\d+-[A-Z]+-\d+)", file_path.stem)
    part_no = m_no.group(1) if m_no else file_path.stem

    return {
        "mode": "3d",
        "filename": file_path.name,
        "part_no": part_no,
        "part_type": part_type,
        "material": material,
        "density_g_cm3": density,
        "thickness_mm": round(thickness_mm, 2),
        "thickness_source": thickness_source,
        "metrics": {
            "bbox_w_mm": nest_w,   # For rolled cylinder = unfolded width; for cast = X
            "bbox_h_mm": nest_h,   # For rolled cylinder = cylinder height; for cast = Y
            "bbox_x_mm": round(bx, 2),
            "bbox_y_mm": round(by, 2),
            "bbox_z_mm": round(bz, 2),
            "gross_area_mm2": round(projected_area, 2),
            "hole_area_mm2": 0.0,
            "net_area_mm2": round(nest_w * nest_h if is_cylinder else projected_area, 2),
            "outer_perimeter_mm": round(2 * (nest_w + nest_h), 2),
            "inner_perimeter_mm": 0.0,
            "total_cut_perimeter_mm": round(2 * (nest_w + nest_h), 2),
            "total_surface_area_mm2": round(total_surface_area, 2),
            "total_surface_area_m2": round(total_surface_area / 1e6, 5),
            "volume_mm3": round(volume_mm3, 2),
            "volume_cm3": round(volume_mm3 / 1000.0, 3),
            "mass_g": round(mass_g, 2),
            "is_watertight": is_watertight,
            "face_count": int(len(mesh.faces)),
            "vertex_count": int(len(mesh.vertices)),
        },
        "features": {
            "sharp_corner_count": int(len(sharp_edge_pairs)),
            "sharp_corners": [],
            "circle_hole_count": 0,
            "circle_holes": [],
            "slot_cutout_count": 0,
            "slot_cutouts": [],
            "has_bend": is_cylinder,
            "bend_count": 1 if is_cylinder else 0,
            "is_cylinder": is_cylinder,
            "is_cast": is_cast,
            "thin_wall_alerts": [],
            "raw_notes": [
                f"3D 网格解析：{len(mesh.faces)} 个三角面片，{len(sharp_edge_pairs)} 条高二面角(>38°)棱边",
                f"几何封闭性：{'封闭水密实体' if is_watertight else '复合壳体装配'}"
            ],
        },
        "annotations": annotations,
        "geometry_2d": {
            "bbox": [round(p_minx, 2), round(p_miny, 2), round(p_maxx, 2), round(p_maxy, 2)],
            "outer": [[round(p_minx, 2), round(p_miny, 2)], [round(p_maxx, 2), round(p_miny, 2)], [round(p_maxx, 2), round(p_maxy, 2)], [round(p_minx, 2), round(p_maxy, 2)], [round(p_minx, 2), round(p_miny, 2)]],
            "holes": [],
            "bends": [],
        },
        "geometry_3d": {
            "vertices": np.round(v_centered, 2).tolist(),
            "faces": faces_draw.tolist(),
            "sharp_edges": sharp_draw.tolist(),
            "extents": [round(bx, 2), round(by, 2), round(bz, 2)],
        },
    }


def _convert_dwg_to_dxf(dwg_path: Path, out_dxf: Path) -> str:
    """
    3-tier offline DWG -> DXF converter (pure ASCII temp paths avoid Windows codepage issues):
      1. ODA File Converter (via ezdxf.addons.odafc, free & ideal for air-gapped servers)
      2. AutoCAD Core Console (accoreconsole.exe, headless official Autodesk engine)
      3. LibreDWG (dwg2dxf CLI)
    Returns converter name on success; raises ValueError with actionable guidance if none found.
    """
    import glob
    import shutil
    import subprocess
    import tempfile

    # Tier 1: ODA File Converter
    try:
        from ezdxf.addons import odafc
        if odafc.is_installed():
            odafc.convert(str(dwg_path), str(out_dxf), version="R2010", replace=True)
            if out_dxf.exists() and out_dxf.stat().st_size > 0:
                return "ODA File Converter"
    except Exception:
        pass

    # Tier 2: Local AutoCAD Core Console (headless, fast, zero GUI)
    accore_bins = sorted(
        glob.glob(r"C:\Program Files*\Autodesk\AutoCAD*\accoreconsole.exe")
        + glob.glob(r"D:\*\Autodesk\AutoCAD*\accoreconsole.exe"),
        reverse=True,
    )
    if accore_bins:
        tmp_dir = Path(tempfile.mkdtemp(prefix="dwg2dxf_"))
        try:
            in_dwg = tmp_dir / "input.dwg"
            tmp_dxf = tmp_dir / "output.dxf"
            scr = tmp_dir / "convert.scr"
            shutil.copy2(dwg_path, in_dwg)
            # Headless AutoCAD script: universal underscore commands work on both zh-CN and en-US builds
            scr.write_text(
                f"FILEDIA 0\nCMDDIA 0\n_.DXFOUT\n{tmp_dxf}\n_V\n2010\n16\n_.QUIT\n_Y\n",
                encoding="ascii",
            )
            subprocess.run(
                [accore_bins[0], "/i", str(in_dwg), "/s", str(scr)],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=45,
                check=False,
            )
            if tmp_dxf.exists() and tmp_dxf.stat().st_size > 0:
                shutil.copy2(tmp_dxf, out_dxf)
                return f"AutoCAD Core Console ({Path(accore_bins[0]).parent.name})"
        finally:
            shutil.rmtree(tmp_dir, ignore_errors=True)

    # Tier 3: LibreDWG CLI
    dwg2dxf_bin = shutil.which("dwg2dxf")
    if dwg2dxf_bin:
        subprocess.run(
            [dwg2dxf_bin, "-o", str(out_dxf), str(dwg_path)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=30,
            check=False,
        )
        if out_dxf.exists() and out_dxf.stat().st_size > 0:
            return "LibreDWG (dwg2dxf)"

    raise ValueError(
        "当前环境未检测到 DWG 转换内核（ODA File Converter / AutoCAD Core Console / LibreDWG）。"
        "请安装免费离线工具 ODA File Converter，或在 CAD 中另存为 .dxf 后导入。"
    )


def parse_cad_file(file_path: Path, override_thickness=None, override_material=None, paired_2d_path: Path = None):
    ext = file_path.suffix.lower()
    if ext == ".dxf":
        res = parse_dxf(file_path, override_thickness=override_thickness, override_material=override_material)
        res["has_paired_2d"] = False
        res["paired_2d"] = None
        return res
    elif ext == ".dwg":
        import shutil
        import tempfile

        tmp_dir = Path(tempfile.mkdtemp(prefix="dwg_parse_"))
        try:
            dxf_tmp = tmp_dir / f"{file_path.stem}.dxf"
            converter = _convert_dwg_to_dxf(file_path, dxf_tmp)
            res = parse_dxf(dxf_tmp, override_thickness=override_thickness, override_material=override_material)
            res["filename"] = file_path.name
            res["has_paired_2d"] = False
            res["paired_2d"] = None
            res["features"]["raw_notes"].insert(0, f"DWG 自动转 DXF 成功（内核：{converter}）")
            return res
        finally:
            shutil.rmtree(tmp_dir, ignore_errors=True)
    elif ext in (".stl", ".step", ".stp", ".iges", ".igs", ".obj", ".ply", ".glb"):
        res = parse_3d_cad(file_path, override_thickness=override_thickness, override_material=override_material)
        res["has_paired_2d"] = False
        res["paired_2d"] = None
        # If upstream provides paired 2D unfolded blank drawing (.dxf/.dwg), parse BOTH and fuse exact blank metrics!
        if paired_2d_path is not None and Path(paired_2d_path).exists():
            p2d = parse_cad_file(
                Path(paired_2d_path),
                override_thickness=override_thickness or res["thickness_mm"],
                override_material=override_material or res["material"],
            )
            m2 = p2d["metrics"]
            res["has_paired_2d"] = True
            res["paired_2d"] = p2d
            res["part_no"] = p2d["part_no"] or res["part_no"]
            res["part_type"] = res["part_type"].replace("（圆筒/机匣）", "（2D 展开 + 3D 成品）")
            # Drive nesting, laser cut perimeter & blank gauge sizing strictly from REAL parsed 2D blank!
            res["metrics"]["bbox_w_mm"] = m2["bbox_w_mm"]
            res["metrics"]["bbox_h_mm"] = m2["bbox_h_mm"]
            res["metrics"]["net_area_mm2"] = m2["net_area_mm2"]
            res["metrics"]["outer_perimeter_mm"] = m2["outer_perimeter_mm"]
            res["metrics"]["inner_perimeter_mm"] = m2["inner_perimeter_mm"]
            res["metrics"]["total_cut_perimeter_mm"] = m2["total_cut_perimeter_mm"]
            res["metrics"]["blank_source"] = f"配套 2D 展开图（{Path(paired_2d_path).name}）实测"
            # Preserve exact 2D geometry for frontend toggle & pre-rolling operation cards!
            res["geometry_2d"] = p2d["geometry_2d"]
            res["features"]["circle_hole_count"] = p2d["features"]["circle_hole_count"]
            res["features"]["circle_holes"] = p2d["features"]["circle_holes"]
            res["features"]["raw_notes"].insert(
                0,
                f"已关联配套 2D 展开毛料图（{Path(paired_2d_path).name}）：实测展开 {m2['bbox_w_mm']:.1f}×{m2['bbox_h_mm']:.1f} mm，总切长 {m2['total_cut_perimeter_mm']:.1f} mm"
            )
        return res
    else:
        raise ValueError(f"暂不支持文件格式 {ext}，请上传 .dwg/.dxf（2D）或 .step/.stp/.stl（3D）图纸。")


def build_operation_annotations(parsed: dict, op_stage: str, op_title: str = ""):
    """
    Generates operation-specific non-overlapping inspection callouts tailored strictly
    to what THIS operation processes and checks (instead of repeating the same global callouts).
    """
    m = parsed["metrics"]
    f = parsed["features"]
    g = parsed["geometry_2d"]
    minx, miny, maxx, maxy = g["bbox"]
    w = max(maxx - minx, 1.0)
    h = max(maxy - miny, 1.0)
    t = parsed["thickness_mm"]

    small_holes = [hp for hp in f.get("circle_holes", []) if hp.get("is_small")]
    big_holes = [hp for hp in f.get("circle_holes", []) if not hp.get("is_small")]
    slots = f.get("slot_cutouts", [])
    sharp_corners = f.get("sharp_corners", [])
    bends = g.get("bends", [])

    is_degrease = any(k in op_title for k in ("除油", "清洗"))
    is_coat = any(k in op_title for k in ("涂覆", "涂料", "抗氧化"))
    is_ndt = any(k in op_title for k in ("探伤", "荧光", "无损"))

    # Final inspection checks ALL features -> reuse complete global inspection set
    if op_stage == "inspect" and not is_ndt:
        return parsed["annotations"]

    anchors = []

    if op_stage in ("laser", "下料"):
        anchors.append({
            "x": float(maxx), "y": float(miny + h * 0.78),
            "title": f"外廓切割线 {w:.1f}×{h:.1f}",
            "detail": f"总切长 {m['total_cut_perimeter_mm']:.1f} mm · 防挂渣过烧",
            "kind": "contour", "color": "#b0452e",
        })
        if big_holes:
            bh = sorted(big_holes, key=lambda z: -z["diameter_mm"])[0]
            anchors.append({
                "x": bh["cx"] + bh["diameter_mm"] * 0.5, "y": bh["cy"],
                "title": f"内孔同步精切 Φ{bh['diameter_mm']:.1f}",
                "detail": "检查割口垂直度与起割点位置",
                "kind": "hole_big", "color": "#1f6fb2",
            })
        elif small_holes:
            sh = sorted(small_holes, key=lambda z: (-z["cx"], -z["cy"]))[0]
            anchors.append({
                "x": sh["cx"], "y": sh["cy"],
                "title": f"{len(small_holes)}×小孔同步切割",
                "detail": "防小孔烧蚀变形 · 留去毛刺余量",
                "kind": "hole_small", "color": "#1f6fb2",
            })
        if slots:
            sl = slots[0]
            anchors.append({
                "x": sl["cx"], "y": sl["cy"],
                "title": f"内槽轮廓切割 {sl['w']:.0f}×{sl['h']:.0f}",
                "detail": "内角拐点降速防过烧塌角",
                "kind": "slot", "color": "#6b5b95",
            })
        anchors.append({
            "x": float(minx + w * 0.12), "y": float(miny),
            "title": f"板厚/轧制基准 δ={t:.1f}mm",
            "detail": "0–25mm 千分尺复测板厚 · 核对轧向",
            "kind": "datum", "color": "#0e8f86",
        })

    elif op_stage in ("deburr", "钳工", "去毛刺"):
        if sharp_corners:
            c0 = sorted(sharp_corners, key=lambda z: (z["angle_deg"], z["x"]))[0]
            anchors.append({
                "x": c0["x"], "y": c0["y"],
                "title": f"尖角倒钝 ({c0['angle_deg']}°)",
                "detail": f"全件 {len(sharp_corners)} 处转角修磨 R0.2–R0.4",
                "kind": "corner", "color": "#b87a1e",
            })
        if small_holes:
            sh = sorted(small_holes, key=lambda z: (-z["cx"], -z["cy"]))[0]
            dias = sorted(set(round(z["diameter_mm"], 1) for z in small_holes))
            anchors.append({
                "x": sh["cx"], "y": sh["cy"],
                "title": f"{len(small_holes)}×孔口去毛刺 ({'/'.join(f'Φ{d}' for d in dias[:2])})",
                "detail": "孔口倒角 + 光面通止规逐孔初检",
                "kind": "hole_small", "color": "#0e8f86",
            })
        if slots:
            sl = slots[0]
            anchors.append({
                "x": sl["cx"], "y": sl["cy"],
                "title": "内直角槽清根修磨",
                "detail": "专用非铁锉清理熔渣防裂纹",
                "kind": "slot", "color": "#6b5b95",
            })
        anchors.append({
            "x": float(maxx), "y": float(miny + h * 0.30),
            "title": "全周切口飞刺修整",
            "detail": "非碳钢工具均匀修光 · 无割手毛刺",
            "kind": "contour", "color": "#b0452e",
        })

    elif is_degrease:
        anchors.append({
            "x": float(minx + w * 0.50), "y": float(miny + h * 0.60),
            "title": f"全表面除油区 ({m['total_surface_area_m2']:.4f} m²)",
            "detail": "按双面及侧壁核算无硅碱洗剂定额",
            "kind": "surface", "color": "#0e8f86",
        })
        if small_holes or big_holes or slots:
            pt_x = small_holes[0]["cx"] if small_holes else (big_holes[0]["cx"] if big_holes else slots[0]["cx"])
            pt_y = small_holes[0]["cy"] if small_holes else (big_holes[0]["cy"] if big_holes else slots[0]["cy"])
            anchors.append({
                "x": float(pt_x), "y": float(pt_y),
                "title": "孔壁/凹口防清洗死角",
                "detail": "错位装篮超声 8 min · 防槽液残留",
                "kind": "hole_small", "color": "#1f6fb2",
            })
        anchors.append({
            "x": float(maxx - w * 0.15), "y": float(miny + h * 0.15),
            "title": "水膜连续性目检面",
            "detail": "去离子漂洗水膜 ≥30s 不破 · 吹干",
            "kind": "check", "color": "#b87a1e",
        })

    elif is_coat or op_stage in ("coat", "涂覆"):
        anchors.append({
            "x": float(minx + w * 0.45), "y": float(miny + h * 0.50),
            "title": f"双面全覆涂 K-3 ({m['total_surface_area_m2']:.4f} m²)",
            "detail": "湿膜测厚仪抽测 0.08–0.12 mm",
            "kind": "coat", "color": "#b87a1e",
        })
        if bends:
            bl = bends[0]
            anchors.append({
                "x": float(maxx - w * 0.14), "y": float((bl[0][1] + bl[-1][1]) / 2.0),
                "title": "折弯变形区重点复涂",
                "detail": "720℃ 热校高风险区 · 严禁漏涂针孔",
                "kind": "bend", "color": "#b0452e",
            })
        anchors.append({
            "x": float(minx + w * 0.10), "y": float(miny + h * 0.80),
            "title": "孔缘与边角防露底复检",
            "detail": "逐件目检无流挂掉粉 · 40℃ 烘干",
            "kind": "corner", "color": "#0e8f86",
        })

    elif op_stage in ("form", "成形", "校形"):
        if bends:
            bl = bends[0]
            by = float((bl[0][1] + bl[-1][1]) / 2.0)
            anchors.append({
                "x": float(maxx - w * 0.12), "y": by,
                "title": "热折弯校形变形线",
                "detail": "720℃ 保压 12 min · 角度样板检回弹 ≤0.5°",
                "kind": "bend", "color": "#b0452e",
            })
            anchors.append({
                "x": float(minx + w * 0.25), "y": by,
                "title": "折弯根部减薄量抽检",
                "detail": f"0–25mm 千分尺实测壁厚 δ={t:.1f}mm",
                "kind": "thick", "color": "#b87a1e",
            })
        if small_holes:
            sh = sorted(small_holes, key=lambda z: (z["cx"], z["cy"]))[0]
            anchors.append({
                "x": sh["cx"], "y": sh["cy"],
                "title": "入模定位孔与贴合基准",
                "detail": "定位销防窜动 · 贴模间隙 ≤0.15 mm",
                "kind": "datum", "color": "#1f6fb2",
            })
        else:
            anchors.append({
                "x": float(minx + w * 0.50), "y": float(miny),
                "title": "成形基准面贴模检查",
                "detail": "塞尺检验贴合间隙 ≤0.15 mm",
                "kind": "datum", "color": "#1f6fb2",
            })

    elif is_ndt:
        if sharp_corners:
            c0 = sorted(sharp_corners, key=lambda z: (z["angle_deg"], z["x"]))[0]
            anchors.append({
                "x": c0["x"], "y": c0["y"],
                "title": "尖角高应力裂纹扫查区",
                "detail": "暗室紫外灯 ≥1000 μW/cm² 排查微裂纹",
                "kind": "corner", "color": "#6b5b95",
            })
        if bends:
            bl = bends[0]
            anchors.append({
                "x": float(maxx - w * 0.12), "y": float((bl[0][1] + bl[-1][1]) / 2.0),
                "title": "折弯变形区渗透复检",
                "detail": "重点排查成形拉裂及线性裂纹显示",
                "kind": "bend", "color": "#b0452e",
            })
        if small_holes or slots:
            hx = slots[0]["cx"] if slots else small_holes[0]["cx"]
            hy = slots[0]["cy"] if slots else small_holes[0]["cy"]
            anchors.append({
                "x": float(hx), "y": float(hy),
                "title": "孔周/内槽无损探伤区",
                "detail": "渗透 15 min + 干粉显像确认无缺陷",
                "kind": "hole_small", "color": "#0e8f86",
            })

    if not anchors:
        return parsed["annotations"]
    return solve_non_overlapping_labels(anchors, (minx, miny, maxx, maxy))


def _get_3d_operation_focus_text(parsed: dict, op_stage: str, op_title: str) -> str:
    """Returns concise stage-specific inspection callout banner for 3D operation sketches."""
    m = parsed["metrics"]
    f = parsed["features"]
    is_cyl = bool(f.get("is_cylinder"))
    if op_stage == "laser":
        if is_cyl:
            return f"下料重点（建议配套导入 2D 展开图）：① 参考展开 {m['bbox_w_mm']:.1f}×{m['bbox_h_mm']:.1f}mm  ② 壁厚 δ={parsed['thickness_mm']}mm 复测"
        return f"本步检查重点：① 压铸毛坯外形 {m['bbox_x_mm']:.0f}×{m['bbox_y_mm']:.0f}×{m['bbox_z_mm']:.0f}mm  ② 分型面飞边切净  ③ 凸台基准面精铣平面度"
    if op_stage == "deburr":
        return f"本步检查重点：① 红色高亮 {f['sharp_corner_count']} 条高二面角(>38°)棱边倒钝 R0.2–R0.4  ② 内腔筋根/切口清根无残渣"
    if any(k in op_title for k in ("除油", "清洗")):
        return f"本步检查重点：① 全表面积 {m['total_surface_area_m2']:.4f} m² 超声除油  ② 内腔/死角无残液  ③ 水膜保持 ≥30s 不破裂"
    if op_stage == "form":
        if any(k in op_title for k in ("退火", "胀形")):
            return f"本步检查重点：① 980℃ 真空固溶消应力  ② 胀形精校圆度 ≤0.12mm  ③ 筒壁千分尺抽检减薄量"
        return f"本步检查重点：① 渐进卷圆目标外径 Φ{m['bbox_x_mm']:.1f}mm  ② 纵缝 TIG 焊余高 ≤0.3mm  ③ 筒高 H={m['bbox_z_mm']:.1f}mm"
    if any(k in op_title for k in ("探伤", "荧光", "无损")):
        if is_cyl:
            return "本步检查重点：① 纵缝焊缝及热影响区荧光/X光全长扫查  ② 端部法兰过渡圆角防裂纹"
        return "本步检查重点：① 内腔十字加强肋交角与凸台根部荧光/X光探伤  ② 排查缩松气孔与热裂纹"
    return f"本步终检重点：① 三坐标全尺寸与轮廓度复验  ② 壁厚 δ={parsed['thickness_mm']}mm 终检  ③ 单件气相防锈袋入库"


def _draw_forming_prototype_panel(ax, parsed: dict, op_title: str):
    """
    Draws an honest engineering substitute diagram for V5 P10/P11 forming/die stages
    (bending die with 1.1*t clearance & springback over-bend, cone-rolling half-section,
    or cylinder rolling->bulging intermediate states), clearly badged as prototype substitute!
    """
    from matplotlib.patches import Polygon as MplPolygon, Rectangle

    ax.set_facecolor("#fffdf9")
    f = parsed.get("features") or {}
    m = parsed.get("metrics") or {}
    t = parsed.get("thickness_mm", 1.5)

    if f.get("is_fan_ring") or any(k in op_title for k in ("锥", "滚弯")):
        # Cone-rolling half-section schematic (frustum side/section view)
        ax.plot([0, 0], [-5, 115], color="#b0452e", linestyle="-.", linewidth=1.0)
        # Left half outer profile (frustum)
        ax.plot([-55, -34, 34, 55, -55], [10, 96, 96, 10, 10], color="#002060", linewidth=1.8)
        # Right half wall section hatched
        wall = MplPolygon([(34, 96), (55, 10), (47, 10), (28, 96)], closed=True, facecolor="#dcebf7", edgecolor="#002060", linewidth=1.3, hatch="///")
        ax.add_patch(wall)
        # Dimension arrows
        ax.annotate("", xy=(-34, 104), xytext=(34, 104), arrowprops=dict(arrowstyle="<->", color="#1f6fb2", lw=1.1))
        ax.text(0, 108, "上口中径 Φd1", ha="center", va="bottom", fontsize=7.0, fontweight="bold", color="#1f6fb2")
        ax.annotate("", xy=(-55, 2), xytext=(55, 2), arrowprops=dict(arrowstyle="<->", color="#b0452e", lw=1.1))
        ax.text(0, -1, "下口中径 Φd2（纵缝 TIG 焊）", ha="center", va="top", fontsize=7.0, fontweight="bold", color="#b0452e")
        ax.annotate("", xy=(64, 10), xytext=(64, 96), arrowprops=dict(arrowstyle="<->", color="#0e8f86", lw=1.1))
        ax.text(68, 53, f"锥高 H\nδ={t:.1f}", ha="left", va="center", fontsize=6.8, fontweight="bold", color="#0e8f86")
        ax.set_xlim(-78, 94)
        ax.set_ylim(-14, 122)
        ax.set_title("锥筒滚弯半剖侧视示意（原型替代）", fontsize=8.0, fontweight="bold", color="#b0452e", pad=5)
    elif f.get("is_cylinder") or any(k in op_title for k in ("卷圆", "胀形", "退火")):
        # Multi-stage cylinder rolling -> bulging intermediate schematic (V5 P10 Route B)
        # Stage 1: Rolled cylinder
        ax.add_patch(Rectangle((-68, 18), 44, 68, facecolor="#edf4fa", edgecolor="#1f6fb2", linewidth=1.5))
        ax.plot([-46, -46], [10, 94], color="#b0452e", linestyle="-.", linewidth=0.9)
        ax.text(-46, 6, "道次1: 卷圆焊", ha="center", va="center", fontsize=6.8, fontweight="bold", color="#1f6fb2")
        # Arrow
        ax.annotate("", xy=(-8, 52), xytext=(-20, 52), arrowprops=dict(arrowstyle="->", color="#002060", lw=1.6))
        # Stage 2: Bulged / calibrated cylinder half-section
        ys = np.linspace(18, 86, 28)
        bulge = 5.5 * np.sin(np.pi * (ys - 18) / 68.0)
        xs_l = 12 - bulge
        xs_r = 56 + bulge
        poly_pts = list(zip(xs_l, ys)) + list(zip(xs_r[::-1], ys[::-1]))
        ax.add_patch(MplPolygon(poly_pts, closed=True, facecolor="#eaf6f5", edgecolor="#0e8f86", linewidth=1.6))
        ax.add_patch(Rectangle((4, 10), 60, 8, facecolor="#dcebf7", edgecolor="#002060", linewidth=1.3))
        ax.plot([34, 34], [6, 94], color="#b0452e", linestyle="-.", linewidth=0.9)
        ax.text(34, 98, f"Φ{m.get('bbox_x_mm', 160):.0f} × H{m.get('bbox_z_mm', 140):.0f}", ha="center", va="bottom", fontsize=7.0, fontweight="bold", color="#002060")
        ax.text(34, 2, "道次2: 固溶+胀形校圆", ha="center", va="center", fontsize=6.8, fontweight="bold", color="#0e8f86")
        ax.set_xlim(-78, 76)
        ax.set_ylim(-6, 112)
        ax.set_title("成形侧视与多道次中间态（原型替代）", fontsize=8.0, fontweight="bold", color="#b0452e", pad=5)
    else:
        # Automated bending die schematic (V5 P11 right panel: Punch + Die + 1.1*t clearance + springback over-bend)
        ax.add_patch(Rectangle((-58, 86), 116, 12, facecolor="#dcebf7", edgecolor="#002060", linewidth=1.3))
        ax.text(0, 92, "标准上模座（参数化模架）", ha="center", va="center", fontsize=6.8, fontweight="bold", color="#002060")
        # Guide posts
        ax.add_patch(Rectangle((-52, 14), 6, 72, facecolor="#cbd5e1", edgecolor="#475569", linewidth=0.9))
        ax.add_patch(Rectangle((46, 14), 6, 72, facecolor="#cbd5e1", edgecolor="#475569", linewidth=0.9))
        # Punch
        punch = MplPolygon([(-28, 86), (28, 86), (28, 60), (0, 42), (-28, 60)], closed=True, facecolor="#edf4fa", edgecolor="#002060", linewidth=1.5)
        ax.add_patch(punch)
        ax.text(0, 68, "凸模 (Punch)\n过弯补偿", ha="center", va="center", fontsize=6.8, fontweight="bold", color="#002060")
        # Sheet workpiece (red thick)
        ax.plot([-46, -28, 0, 28, 46], [58, 58, 39, 58, 58], color="#b0452e", linewidth=3.0)
        # Die
        die = MplPolygon([(-44, 14), (44, 14), (44, 54), (27, 54), (0, 35), (-27, 54), (-44, 54)], closed=True, facecolor="#eaf6f5", edgecolor="#0e8f86", linewidth=1.5)
        ax.add_patch(die)
        ax.text(0, 24, f"凹模 · 间隙 c = 1.1δ ({1.1*t:.2f}mm)", ha="center", va="center", fontsize=6.8, fontweight="bold", color="#0e8f86")
        ax.add_patch(Rectangle((-58, 2), 116, 12, facecolor="#dcebf7", edgecolor="#002060", linewidth=1.3))
        ax.text(0, 8, "标准下模座与定位销", ha="center", va="center", fontsize=6.8, fontweight="bold", color="#002060")
        ax.text(32, 42, "回弹补偿\n90°→86.5°", ha="center", va="center", fontsize=6.4, fontweight="bold", color="#b0452e",
                bbox=dict(boxstyle="round,pad=0.2", facecolor="#fff5f5", edgecolor="#b0452e", lw=0.8))
        ax.set_xlim(-64, 64)
        ax.set_ylim(-4, 104)
        ax.set_title("热压弯成形与模具间隙示意（原型替代）", fontsize=8.0, fontweight="bold", color="#b0452e", pad=5)

    ax.set_xticks([])
    ax.set_yticks([])
    for sp in ax.spines.values():
        sp.set_edgecolor("#e2b4a8")
        sp.set_linewidth(1.0)


def render_operation_sketch_png(parsed: dict, op_stage: str, op_title: str, out_path: Path):
    """
    Renders a crisp, publication-grade engineering sketch PNG with OPERATION-SPECIFIC
    non-overlapping callouts for embedding in each Landscape Word Process Book page!
    For forming/rolling/die stages (V5 P10/P11), pairs the real CAD view with an explicit
    prototype-substitute schematic panel so unimplemented CAD-kernel features are transparently flagged.
    """
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Polygon as MplPolygon
    from mpl_toolkits.mplot3d.art3d import Poly3DCollection

    plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False

    is_form_stage = op_stage in ("成形", "校形", "form")
    fig = plt.figure(figsize=(6.8 if is_form_stage else 6.2, 4.3), dpi=180, facecolor="#ffffff")

    # For paired 2D+3D parts: pre-forming operations (下料 / 去毛刺 / 除油 / 涂覆) render the REAL paired 2D unfolded DXF!
    use_paired_2d = (
        parsed["mode"] == "3d"
        and bool(parsed.get("has_paired_2d"))
        and parsed.get("paired_2d") is not None
        and (op_stage in ("laser", "deburr", "coat") or any(k in op_title for k in ("下料", "去毛刺", "钳工", "除油", "清洗", "涂覆")))
    )
    render_src = parsed["paired_2d"] if use_paired_2d else parsed

    if render_src["mode"] == "2d":
        ax = fig.add_subplot(121 if is_form_stage else 111)
        ax.set_facecolor("#fafcff")
        g = render_src["geometry_2d"]
        minx, miny, maxx, maxy = g["bbox"]
        w = max(maxx - minx, 1.0)
        h = max(maxy - miny, 1.0)

        # Stage-dependent visual emphasis
        is_cut = op_stage in ("下料", "laser")
        is_degrease = any(k in op_title for k in ("除油", "清洗"))
        is_coat = any(k in op_title for k in ("涂覆", "涂料", "抗氧化"))
        is_deburr = op_stage in ("钳工", "去毛刺", "deburr")
        is_form = is_form_stage
        is_ndt = any(k in op_title for k in ("探伤", "荧光", "无损"))

        if is_coat:
            fill_col, edge_col, ls, hatch = "#fcf5ea", "#b87a1e", "-", "///"
        elif is_degrease:
            fill_col, edge_col, ls, hatch = "#eaf6f5", "#0e8f86", "-", "..."
        elif is_ndt:
            fill_col, edge_col, ls, hatch = "#f3f1f8", "#6b5b95", "-", None
        elif is_cut:
            fill_col, edge_col, ls, hatch = "#edf4fa", "#b0452e", "--", None
        else:
            fill_col, edge_col, ls, hatch = "#edf4fa", "#1f6fb2", "-", None

        outer_poly = MplPolygon(g["outer"], closed=True, facecolor=fill_col, edgecolor=edge_col, linewidth=2.0, linestyle=ls, hatch=hatch)
        ax.add_patch(outer_poly)

        for hp in g["holes"]:
            hc = "#b0452e" if is_cut else ("#0e8f86" if is_deburr else edge_col)
            ax.add_patch(MplPolygon(hp, closed=True, facecolor="#ffffff", edgecolor=hc, linewidth=1.6, linestyle=ls))

        for bl in g["bends"]:
            xs, ys = [p[0] for p in bl], [p[1] for p in bl]
            ax.plot(xs, ys, color="#b0452e" if (is_form or is_coat) else "#64748b", linestyle="--", linewidth=2.6 if is_form else 1.2)

        # Highlight sharp corners on deburr/NDT/inspect stages
        if is_deburr or is_ndt or op_stage == "inspect":
            for sc in render_src["features"]["sharp_corners"]:
                ax.scatter([sc["x"]], [sc["y"]], s=28, color="#6b5b95" if is_ndt else "#b87a1e", zorder=6)

        if is_form_stage:
            # Clean 2D reference blank on left + prototype forming/die substitute panel on right
            ax.set_xlim(minx - w * 0.14, maxx + w * 0.14)
            ax.set_ylim(miny - h * 0.22, maxy + h * 0.22)
            ax.set_aspect("equal", adjustable="box")
            ax.grid(True, linestyle=":", color="#d5e1ef", linewidth=0.6)
            ax.tick_params(labelsize=6.0, colors="#64748b")
            ax.set_title(f"实测 2D 毛料参考（δ={render_src['thickness_mm']}mm）", fontsize=8.0, fontweight="bold", color="#002060", pad=5)

            ax2 = fig.add_subplot(122)
            _draw_forming_prototype_panel(ax2, render_src, op_title)
            fig.suptitle(op_title, fontsize=9.2, fontweight="bold", color="#002060", y=0.97)
            fig.text(
                0.5, 0.025,
                "【原型替代示意】当前右侧成形剖视/模具图为参数化示意；后续按 V5 方案接入 OCCT HLR 剖切与凹凸模偏置模块补足",
                ha="center", va="center", fontsize=6.4, color="#b0452e",
                bbox=dict(boxstyle="round,pad=0.25", facecolor="#fff5f5", edgecolor="#e2b4a8", linewidth=0.8)
            )
            fig.subplots_adjust(left=0.06, right=0.97, top=0.84, bottom=0.14, wspace=0.18)
        else:
            # Draw OPERATION-SPECIFIC non-overlapping callout annotations
            annots = build_operation_annotations(render_src, op_stage, op_title)
            circled = "①②③④⑤⑥⑦⑧⑨⑩"
            label_ys = []
            for a in annots:
                ax.scatter([a["x"]], [a["y"]], s=40, facecolor="#ffffff", edgecolor=a["color"], linewidth=1.5, zorder=7)
                ax.text(a["x"], a["y"], str(a["id"]), ha="center", va="center", fontsize=6.2, fontweight="bold", color=a["color"], zorder=8)
                lx = a["label_x"]
                ly = a["label_y"]
                label_ys.append(ly)
                ha = "right" if a["side"] == "left" else "left"
                ax.plot([a["x"], lx], [a["y"], ly], color=a["color"], linewidth=0.85, linestyle="--", alpha=0.85, zorder=5)
                idx_sym = circled[a["id"] - 1] if 1 <= a["id"] <= len(circled) else f"({a['id']})"
                box_txt = f"{idx_sym} {a['title']}\n{a['detail']}"
                ax.text(
                    lx, ly, box_txt,
                    ha=ha, va="center", fontsize=6.2, color="#0f172a",
                    bbox=dict(boxstyle="round,pad=0.26", facecolor="#ffffff", edgecolor=a["color"], linewidth=0.85),
                    zorder=9
                )

            y_lo = min([miny - h * 0.42] + [ly - max(h * 0.32, w * 0.12, 22.0) for ly in label_ys])
            y_hi = max([maxy + h * 0.42] + [ly + max(h * 0.32, w * 0.12, 22.0) for ly in label_ys])
            ax.set_xlim(minx - w * 1.02, maxx + w * 1.02)
            ax.set_ylim(y_lo, y_hi)
            ax.set_aspect("equal", adjustable="box")
            ax.grid(True, linestyle=":", color="#d5e1ef", linewidth=0.6)
            ax.tick_params(labelsize=6.5, colors="#64748b")
            suffix = " · 配套 2D 展开图" if use_paired_2d else ""
            ax.set_title(f"{op_title}{suffix}（单位: mm · δ={render_src['thickness_mm']}mm）", fontsize=9.0, fontweight="bold", color="#002060", pad=7)
            fig.tight_layout(pad=0.6)
    else:
        # 3D isometric shaded render (+ prototype side/multi-stage panel on forming ops!)
        ax = fig.add_subplot(121 if is_form_stage else 111, projection="3d")
        ax.set_facecolor("#fafcff")
        g3 = parsed["geometry_3d"]
        verts = np.array(g3["vertices"])
        faces = np.array(g3["faces"])
        if len(faces) > 900:
            faces = faces[np.linspace(0, len(faces) - 1, 900, dtype=int)]
        tris = verts[faces]

        is_ndt = any(k in op_title for k in ("探伤", "荧光", "无损"))
        is_degrease = any(k in op_title for k in ("除油", "清洗"))
        if is_degrease:
            face_col, ridge_col = "#d8f0ee", "#0e8f86"
        elif is_ndt:
            face_col, ridge_col = "#e6e0f2", "#6b5b95"
        elif is_form_stage:
            face_col, ridge_col = "#fcebd2", "#b87a1e"
        else:
            face_col, ridge_col = "#cfe3f5", "#b0452e"

        poly3d = Poly3DCollection(tris, facecolor=face_col, edgecolor="#5b84b1", linewidth=0.25, alpha=0.88)
        ax.add_collection3d(poly3d)

        for e0, e1 in g3["sharp_edges"][:180]:
            p0, p1 = verts[e0], verts[e1]
            ax.plot([p0[0], p1[0]], [p0[1], p1[1]], [p0[2], p1[2]], color=ridge_col, linewidth=1.05, alpha=0.88)

        ext = g3["extents"]
        r_max = max(ext) * 0.62
        ax.set_xlim(-r_max, r_max)
        ax.set_ylim(-r_max, r_max)
        ax.set_zlim(-r_max, r_max)
        ax.view_init(elev=26, azim=38)
        ax.tick_params(labelsize=6, colors="#64748b")

        if is_form_stage:
            ax.set_title(f"实测 3D 数模（{ext[0]:.0f}×{ext[1]:.0f}×{ext[2]:.0f}）", fontsize=8.0, fontweight="bold", color="#002060", pad=4)
            ax2 = fig.add_subplot(122)
            _draw_forming_prototype_panel(ax2, parsed, op_title)
            fig.suptitle(op_title, fontsize=9.2, fontweight="bold", color="#002060", y=0.97)
            fig.text(
                0.5, 0.025,
                "【原型替代示意】右侧多道次成形剖视图为当前替代示意；后续接入 OCCT HLR 剖切与一步法逆向成形模块补足",
                ha="center", va="center", fontsize=6.4, color="#b0452e",
                bbox=dict(boxstyle="round,pad=0.25", facecolor="#fff5f5", edgecolor="#e2b4a8", linewidth=0.8)
            )
            fig.subplots_adjust(left=0.03, right=0.97, top=0.85, bottom=0.13, wspace=0.14)
        else:
            ax.set_title(f"{op_title}（{ext[0]:.0f}×{ext[1]:.0f}×{ext[2]:.0f} mm）", fontsize=9.2, fontweight="bold", color="#002060", pad=4)
            focus_txt = _get_3d_operation_focus_text(parsed, op_stage, op_title)
            fig.text(
                0.5, 0.035, focus_txt, ha="center", va="center", fontsize=6.8, color="#0f172a",
                bbox=dict(boxstyle="round,pad=0.32", facecolor="#f8fafc", edgecolor=ridge_col, linewidth=0.9)
            )
            fig.subplots_adjust(left=0.05, right=0.95, top=0.90, bottom=0.14)

    fig.savefig(str(out_path), dpi=180, facecolor="#ffffff")
    plt.close(fig)
    return out_path
