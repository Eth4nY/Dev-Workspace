from pathlib import Path
from shapely.geometry import Polygon, box as shapely_box
from shapely.affinity import rotate as shp_rotate, translate as shp_translate


def _normalize_part_geom(outer_coords, hole_coords_list, part_w: float, part_h: float):
    """
    Normalizes part outer polygon and inner hole polygons to local origin [0, w] x [0, h].
    Returns (poly_norm, holes_norm, w_norm, h_norm, has_real_contour).
    """
    if outer_coords and len(outer_coords) >= 3:
        try:
            poly = Polygon(outer_coords)
            if not poly.is_valid:
                poly = poly.buffer(0)
            if poly.geom_type == "MultiPolygon":
                poly = max(poly.geoms, key=lambda g: g.area)
            if poly.area > 1e-2:
                minx, miny, maxx, maxy = poly.bounds
                poly_n = shp_translate(poly, xoff=-minx, yoff=-miny)
                # Keep display smooth while keeping JSON lightweight
                if len(poly_n.exterior.coords) > 72:
                    poly_n = poly_n.simplify(0.35, preserve_topology=True)
                holes_n = []
                for hc in (hole_coords_list or []):
                    if len(hc) >= 3:
                        hp = Polygon(hc)
                        if not hp.is_valid:
                            hp = hp.buffer(0)
                        if hp.area > 1e-2:
                            hp_n = shp_translate(hp, xoff=-minx, yoff=-miny)
                            if len(hp_n.exterior.coords) > 28:
                                hp_n = hp_n.simplify(0.25, preserve_topology=True)
                            holes_n.append(hp_n)
                return poly_n, holes_n, float(maxx - minx), float(maxy - miny), True
        except Exception:
            pass

    rect = shapely_box(0.0, 0.0, max(part_w, 1.0), max(part_h, 1.0))
    return rect, [], float(part_w), float(part_h), False


def _oriented_part(poly_norm: Polygon, holes_norm: list, angle_deg: int):
    """Rotates normalized part by angle_deg (0/90/180/270) and re-anchors its bbox min corner to (0, 0)."""
    ang = int(angle_deg) % 360
    if ang == 0:
        return poly_norm, holes_norm, poly_norm.bounds[2], poly_norm.bounds[3]
    p_rot = shp_rotate(poly_norm, ang, origin=(0.0, 0.0))
    minx, miny, maxx, maxy = p_rot.bounds
    p_anc = shp_translate(p_rot, xoff=-minx, yoff=-miny)
    h_anc = [shp_translate(shp_rotate(h, ang, origin=(0.0, 0.0)), xoff=-minx, yoff=-miny) for h in holes_norm]
    return p_anc, h_anc, float(maxx - minx), float(maxy - miny)


def _coords_list(poly: Polygon):
    return [[round(float(x), 1), round(float(y), 1)] for x, y in poly.exterior.coords]


def _make_placement_dict(b_idx, rid, poly_placed, holes_placed, angle_deg, part_label):
    minx, miny, maxx, maxy = poly_placed.bounds
    rep = poly_placed.representative_point()
    ang = int(angle_deg) % 360
    return {
        "bin": int(b_idx),
        "id": int(rid),
        "x": round(float(minx), 2),
        "y": round(float(miny), 2),
        "w": round(float(maxx - minx), 2),
        "h": round(float(maxy - miny), 2),
        "cx": round(float(rep.x), 2),
        "cy": round(float(rep.y), 2),
        "angle_deg": ang,
        "rotated": ang in (90, 270),
        "flipped": ang == 180,
        "label": f"{part_label} #{rid}",
        "polygon": _coords_list(poly_placed),
        "holes": [_coords_list(h) for h in holes_placed],
    }


def _pack_with_rectpack(
    part_w: float,
    part_h: float,
    usable_w: float,
    usable_h: float,
    kerf_mm: float,
    margin_mm: float,
    target_qty: int,
    num_bins: int,
    allow_rotation: bool,
    pack_algo,
    auto_fill: bool,
):
    from rectpack import newPacker, PackingMode

    SCALE = 10
    eff_w = int(round((part_w + kerf_mm) * SCALE))
    eff_h = int(round((part_h + kerf_mm) * SCALE))
    bin_w = int(round((usable_w + kerf_mm) * SCALE))
    bin_h = int(round((usable_h + kerf_mm) * SCALE))

    packer = newPacker(mode=PackingMode.Offline, pack_algo=pack_algo, rotation=bool(allow_rotation))
    for idx in range(target_qty):
        packer.add_rect(eff_w, eff_h, rid=idx + 1)
    for _ in range(num_bins):
        packer.add_bin(bin_w, bin_h)
    packer.pack()

    placements = []
    for b_idx, x, y, w, h, rid in packer.rect_list():
        if auto_fill and b_idx != 0:
            continue
        actual_w = (w / SCALE) - kerf_mm
        actual_h = (h / SCALE) - kerf_mm
        rotated = abs(actual_w - part_h) < abs(actual_w - part_w) and abs(part_w - part_h) > 0.1
        placements.append({
            "bin": int(b_idx),
            "id": int(rid),
            "x": round(margin_mm + x / SCALE, 2),
            "y": round(margin_mm + y / SCALE, 2),
            "w": round(actual_w, 2),
            "h": round(actual_h, 2),
            "rotated": bool(rotated),
            "angle_deg": 90 if rotated else 0,
        })
    return placements


def _grid_pack_zone(x0, y0, zw, zh, pw, ph, kerf, rotated):
    if zw + 1e-6 < pw or zh + 1e-6 < ph:
        return []
    cols = int((zw + kerf + 1e-6) // (pw + kerf))
    rows = int((zh + kerf + 1e-6) // (ph + kerf))
    out = []
    for c in range(cols):
        for r in range(rows):
            out.append({
                "x": round(x0 + c * (pw + kerf), 2),
                "y": round(y0 + r * (ph + kerf), 2),
                "w": round(pw, 2),
                "h": round(ph, 2),
                "rotated": rotated,
                "angle_deg": 90 if rotated else 0,
            })
    return out


def _best_single_sheet_guillotine(part_w, part_h, usable_w, usable_h, kerf, margin, allow_rotation):
    best = _grid_pack_zone(margin, margin, usable_w, usable_h, part_w, part_h, kerf, rotated=False)
    best_name = "规则阵列（0°）"

    if not allow_rotation or abs(part_w - part_h) < 0.1:
        return best, best_name

    cand90 = _grid_pack_zone(margin, margin, usable_w, usable_h, part_h, part_w, kerf, rotated=True)
    if len(cand90) > len(best):
        best, best_name = cand90, "规则阵列（90°）"

    orient_pairs = [
        (part_w, part_h, False, part_h, part_w, True),
        (part_h, part_w, True, part_w, part_h, False),
    ]
    for w1, h1, rot1, w2, h2, rot2 in orient_pairs:
        max_c1 = int((usable_w + kerf + 1e-6) // (w1 + kerf))
        for c1 in range(1, max_c1 + 1):
            used_x = c1 * w1 + (c1 - 1) * kerf
            rem_x = usable_w - used_x - kerf
            z1 = _grid_pack_zone(margin, margin, used_x, usable_h, w1, h1, kerf, rot1)
            z2 = _grid_pack_zone(margin + used_x + kerf, margin, rem_x, usable_h, w2, h2, kerf, rot2) if rem_x >= w2 - 1e-6 else []
            if len(z1) + len(z2) > len(best):
                best = z1 + z2
                best_name = "两区混合条带寻优（0°+90°）"

        max_r1 = int((usable_h + kerf + 1e-6) // (h1 + kerf))
        for r1 in range(1, max_r1 + 1):
            used_y = r1 * h1 + (r1 - 1) * kerf
            rem_y = usable_h - used_y - kerf
            z1 = _grid_pack_zone(margin, margin, usable_w, used_y, w1, h1, kerf, rot1)
            z2 = _grid_pack_zone(margin, margin + used_y + kerf, usable_w, rem_y, w2, h2, kerf, rot2) if rem_y >= h2 - 1e-6 else []
            if len(z1) + len(z2) > len(best):
                best = z1 + z2
                best_name = "两区混合条带寻优（0°+90°）"

    return best, best_name


def _tile_pattern_multi_sheet(single_sheet_items, target_qty, max_sheets=10):
    if not single_sheet_items:
        return []
    out = []
    rid = 1
    for b_idx in range(max_sheets):
        for item in single_sheet_items:
            if rid > target_qty:
                return out
            out.append({"bin": b_idx, "id": rid, **item})
            rid += 1
        if rid > target_qty:
            break
    return out


def _binary_search_pitch(poly_a: Polygon, poly_b: Polygon, axis: str, kerf_mm: float, offset_perp: float = 0.0):
    """
    Finds the minimum positive translation pitch along 'x' or 'y' so that
    poly_a and translated poly_b maintain exact Shapely distance >= kerf_mm.
    """
    b_a = poly_a.bounds
    b_b = poly_b.bounds
    hi = (b_a[2] - b_b[0] + kerf_mm + 2.0) if axis == "x" else (b_a[3] - b_b[1] + kerf_mm + 2.0)
    lo = 0.0
    for _ in range(15):
        mid = 0.5 * (lo + hi)
        cand = shp_translate(poly_b, xoff=mid, yoff=offset_perp) if axis == "x" else shp_translate(poly_b, xoff=offset_perp, yoff=mid)
        if poly_a.distance(cand) >= kerf_mm:
            hi = mid
        else:
            lo = mid
    return hi + 0.08


def _binary_search_group_pitch(group_a: list, group_b: list, axis: str, kerf_mm: float, lo_init: float, hi_init: float):
    """Finds minimum translation along axis so every polygon in group_b is >= kerf_mm from every polygon in group_a."""
    lo, hi = lo_init, hi_init
    for _ in range(15):
        mid = 0.5 * (lo + hi)
        ok = True
        for pb in group_b:
            cand = shp_translate(pb, xoff=mid, yoff=0.0) if axis == "x" else shp_translate(pb, xoff=0.0, yoff=mid)
            for pa in group_a:
                if pa.distance(cand) < kerf_mm:
                    ok = False
                    break
            if not ok:
                break
        if ok:
            hi = mid
        else:
            lo = mid
    return hi + 0.08


def _validate_single_sheet_layout(raw_items, orient_cache, usable_box: Polygon, kerf_mm: float):
    """Strictly verifies every placed polygon is within usable_box and pairwise distance >= kerf_mm - 0.15."""
    valid = []
    placed_polys = []
    for tx, ty, ang in raw_items:
        p_base, _, _, _ = orient_cache[ang]
        p_cur = shp_translate(p_base, xoff=tx, yoff=ty)
        b = p_cur.bounds
        ub = usable_box.bounds
        if b[0] < ub[0] - 0.15 or b[1] < ub[1] - 0.15 or b[2] > ub[2] + 0.15 or b[3] > ub[3] + 0.15:
            continue
        if any(p_cur.distance(prev) < kerf_mm - 0.15 for prev in placed_polys):
            continue
        placed_polys.append(p_cur)
        valid.append((round(tx, 2), round(ty, 2), ang))
    return valid


def _generate_true_shape_candidates(
    poly_norm: Polygon,
    holes_norm: list,
    sheet_w: float,
    sheet_h: float,
    kerf_mm: float,
    margin_mm: float,
    allow_rotation: bool,
):
    """
    Evaluates multiple exact Shapely collision-verified true-shape layouts for a single sheet:
      1. 0° vertical nested stack (同向套叠，严格保持 0° 轧向)
      2. 0° / 180° alternating column interlocking (双向锯齿互锁，保持轧向轴)
      3. 0° / 180° alternating row interlocking (水平反转互锁，保持轧向轴)
      4. 90° horizontal nested stack + 0° residual fill (when allow_rotation=True)
      5. 90° / 270° alternating row interlocking (when allow_rotation=True)
    Returns list of (validated_items[(tx, ty, ang)], algo_label).
    """
    usable_w = max(sheet_w - 2.0 * margin_mm, 1.0)
    usable_h = max(sheet_h - 2.0 * margin_mm, 1.0)
    usable_box = shapely_box(margin_mm, margin_mm, sheet_w - margin_mm, sheet_h - margin_mm)

    orient_cache = {ang: _oriented_part(poly_norm, holes_norm, ang) for ang in (0, 90, 180, 270)}
    p0, _, w0, h0 = orient_cache[0]
    p180, _, w180, h180 = orient_cache[180]
    p90, _, w90, h90 = orient_cache[90]
    p270, _, w270, h270 = orient_cache[270]

    candidates = []

    # ---- Strategy T1: 0° Vertical Nested Stack (Same-orientation rainbow stack, strictly 0°!) ----
    dy_0 = _binary_search_pitch(p0, p0, "y", kerf_mm)
    dx_0 = _binary_search_pitch(p0, p0, "x", kerf_mm)
    if usable_w >= w0 - 0.1 and usable_h >= h0 - 0.1:
        rows_0 = 1 + int(max(0.0, usable_h - h0) // dy_0)
        cols_0 = 1 + int(max(0.0, usable_w - w0) // dx_0)
        t1 = []
        for c in range(cols_0):
            for r in range(rows_0):
                t1.append((margin_mm + c * dx_0, margin_mm + r * dy_0, 0))
        candidates.append((_validate_single_sheet_layout(t1, orient_cache, usable_box, kerf_mm), "实形套叠排样（0° 同向嵌套·保轧向）"))

    # ---- Strategy T2: 0° / 180° Alternating Column Interlocking (Strictly preserves rolling fiber axis!) ----
    if usable_w >= w0 - 0.1 and usable_h >= h0 - 0.1:
        rows_0 = 1 + int(max(0.0, usable_h - h0) // dy_0)
        col0_polys = [shp_translate(p0, xoff=0.0, yoff=r * dy_0) for r in range(rows_0)]
        best_t2 = []
        for y_frac in (0.0, 0.35, 0.50, 0.65):
            y_off = y_frac * dy_0
            rows_1 = 0
            col1_polys = []
            while y_off + rows_1 * dy_0 + h180 <= usable_h + 0.05:
                col1_polys.append(shp_translate(p180, xoff=0.0, yoff=y_off + rows_1 * dy_0))
                rows_1 += 1
            if not col1_polys:
                continue
            step_01 = _binary_search_group_pitch(col0_polys, col1_polys, "x", kerf_mm, w0 * 0.25, w0 + kerf_mm + 2.0)
            step_10 = _binary_search_group_pitch(col1_polys, col0_polys, "x", kerf_mm, w0 * 0.25, w0 + kerf_mm + 2.0)

            layout = []
            cur_x = margin_mm
            col_idx = 0
            while True:
                if col_idx % 2 == 0:
                    if cur_x + w0 > sheet_w - margin_mm + 0.05:
                        break
                    for r in range(rows_0):
                        layout.append((cur_x, margin_mm + r * dy_0, 0))
                    cur_x += step_01
                else:
                    if cur_x + w180 > sheet_w - margin_mm + 0.05:
                        break
                    for r in range(rows_1):
                        layout.append((cur_x, margin_mm + y_off + r * dy_0, 180))
                    cur_x += step_10
                col_idx += 1
            val = _validate_single_sheet_layout(layout, orient_cache, usable_box, kerf_mm)
            if len(val) > len(best_t2):
                best_t2 = val
        if best_t2:
            candidates.append((best_t2, "非矩形实形互锁排样（0°/180° 交替列互锁·保轧向）"))

    # ---- Strategy T3: 0° / 180° Alternating Row Interlocking ----
    if usable_w >= w0 - 0.1 and usable_h >= h0 - 0.1:
        cols_0 = 1 + int(max(0.0, usable_w - w0) // dx_0)
        row0_polys = [shp_translate(p0, xoff=c * dx_0, yoff=0.0) for c in range(cols_0)]
        best_t3 = []
        for x_frac in (0.0, 0.40, 0.50):
            x_off = x_frac * dx_0
            cols_1 = 0
            row1_polys = []
            while x_off + cols_1 * dx_0 + w180 <= usable_w + 0.05:
                row1_polys.append(shp_translate(p180, xoff=x_off + cols_1 * dx_0, yoff=0.0))
                cols_1 += 1
            if not row1_polys:
                continue
            step_01 = _binary_search_group_pitch(row0_polys, row1_polys, "y", kerf_mm, h0 * 0.25, h0 + kerf_mm + 2.0)
            step_10 = _binary_search_group_pitch(row1_polys, row0_polys, "y", kerf_mm, h0 * 0.25, h0 + kerf_mm + 2.0)
            layout = []
            cur_y = margin_mm
            r_idx = 0
            while True:
                if r_idx % 2 == 0:
                    if cur_y + h0 > sheet_h - margin_mm + 0.05:
                        break
                    for c in range(cols_0):
                        layout.append((margin_mm + c * dx_0, cur_y, 0))
                    cur_y += step_01
                else:
                    if cur_y + h180 > sheet_h - margin_mm + 0.05:
                        break
                    for c in range(cols_1):
                        layout.append((margin_mm + x_off + c * dx_0, cur_y, 180))
                    cur_y += step_10
                r_idx += 1
            val = _validate_single_sheet_layout(layout, orient_cache, usable_box, kerf_mm)
            if len(val) > len(best_t3):
                best_t3 = val
        if best_t3:
            candidates.append((best_t3, "非矩形实形互锁排样（0°/180° 交替行互锁·保轧向）"))

    # ---- Strategies T4 & T5: 90° / 270° Rotation + Residual Mixed Stacking (when allow_rotation=True) ----
    if allow_rotation:
        dx_90 = _binary_search_pitch(p90, p90, "x", kerf_mm)
        dy_90 = _binary_search_pitch(p90, p90, "y", kerf_mm)

        # T4: 90° horizontal nested rows + 0° nested stack in top residual zone!
        if usable_w >= w90 - 0.1 and usable_h >= h90 - 0.1:
            cols_90 = 1 + int(max(0.0, usable_w - w90) // dx_90)
            max_r90 = 1 + int(max(0.0, usable_h - h90) // dy_90)
            best_t4 = []
            for r90 in range(1, max_r90 + 1):
                layout = []
                for r in range(r90):
                    for c in range(cols_90):
                        layout.append((margin_mm + c * dx_90, margin_mm + r * dy_90, 90))
                used_h = (r90 - 1) * dy_90 + h90
                rem_y0 = margin_mm + used_h + kerf_mm
                rem_h = (sheet_h - margin_mm) - rem_y0
                if rem_h >= h0 - 0.05 and usable_w >= w0 - 0.05:
                    extra_rows = 1 + int(max(0.0, rem_h - h0) // dy_0)
                    extra_cols = 1 + int(max(0.0, usable_w - w0) // dx_0)
                    for c in range(extra_cols):
                        for r in range(extra_rows):
                            layout.append((margin_mm + c * dx_0, rem_y0 + r * dy_0, 0))
                val = _validate_single_sheet_layout(layout, orient_cache, usable_box, kerf_mm)
                if len(val) > len(best_t4):
                    best_t4 = val
            if best_t4:
                candidates.append((best_t4, "非矩形混合套叠排样（90° 横向嵌套 + 余料 0° 补排）"))

        # T5: 90° / 270° alternating row interlocking!
        if usable_w >= w90 - 0.1 and usable_h >= h90 - 0.1:
            cols_90 = 1 + int(max(0.0, usable_w - w90) // dx_90)
            row0_90 = [shp_translate(p90, xoff=c * dx_90, yoff=0.0) for c in range(cols_90)]
            best_t5 = []
            for x_frac in (0.0, 0.35, 0.50):
                x_off = x_frac * dx_90
                cols_270 = 0
                row1_270 = []
                while x_off + cols_270 * dx_90 + w270 <= usable_w + 0.05:
                    row1_270.append(shp_translate(p270, xoff=x_off + cols_270 * dx_90, yoff=0.0))
                    cols_270 += 1
                if not row1_270:
                    continue
                step_a = _binary_search_group_pitch(row0_90, row1_270, "y", kerf_mm, h90 * 0.25, h90 + kerf_mm + 2.0)
                step_b = _binary_search_group_pitch(row1_270, row0_90, "y", kerf_mm, h90 * 0.25, h90 + kerf_mm + 2.0)
                layout = []
                cur_y = margin_mm
                r_idx = 0
                while True:
                    if r_idx % 2 == 0:
                        if cur_y + h90 > sheet_h - margin_mm + 0.05:
                            break
                        for c in range(cols_90):
                            layout.append((margin_mm + c * dx_90, cur_y, 90))
                        cur_y += step_a
                    else:
                        if cur_y + h270 > sheet_h - margin_mm + 0.05:
                            break
                        for c in range(cols_270):
                            layout.append((margin_mm + x_off + c * dx_90, cur_y, 270))
                        cur_y += step_b
                    r_idx += 1
                val = _validate_single_sheet_layout(layout, orient_cache, usable_box, kerf_mm)
                if len(val) > len(best_t5):
                    best_t5 = val
            if best_t5:
                candidates.append((best_t5, "非矩形实形互锁排样（90°/270° 交替行互锁）"))

    return candidates, orient_cache


def run_rectangular_nesting(
    part_w: float,
    part_h: float,
    part_net_area: float,
    part_label: str = "工件",
    sheet_w: float = 1000.0,
    sheet_h: float = 500.0,
    kerf_mm: float = 4.0,
    margin_mm: float = 10.0,
    quantity: int = 0,
    allow_rotation: bool = False,
    outer_coords=None,
    hole_coords_list=None,
    nest_mode: str = "true_shape",
):
    """
    Unified Aerospace 2D Sheet-Metal Nesting Engine:
      - Always computes the portfolio Rectangular BBox Baseline (rectpack MaxRects + 2-zone guillotine).
      - When `nest_mode == "true_shape"` AND real CAD polygon contour is available, also runs exact
        Shapely collision-verified Non-Rectangular True-Shape Nesting (0° nested stack, 0°/180° alternating
        interlocking preserving rolling grain, and 90°/270° mixed interlocking when rotation is enabled),
        strictly choosing the highest-yield layout (never worse than rectangular!).
      - Attaches real transformed part silhouettes (`polygon` + `holes`) to EVERY placement so Web SVG and
        Word Process Book render actual part contours instead of empty rectangles!
    """
    from rectpack import MaxRectsBssf, MaxRectsBlsf, MaxRectsBaf, MaxRectsBl

    usable_w = max(sheet_w - 2.0 * margin_mm, 1.0)
    usable_h = max(sheet_h - 2.0 * margin_mm, 1.0)
    eff_w = max(part_w + kerf_mm, 1.0)
    eff_h = max(part_h + kerf_mm, 1.0)
    auto_fill = quantity <= 0

    if auto_fill:
        max_est = int(((usable_w + kerf_mm) * (usable_h + kerf_mm)) // max(eff_w * eff_h, 1.0)) + 4
        target_qty = max(1, min(max_est, 180))
        num_bins = 1
    else:
        target_qty = min(int(quantity), 200)
        per_bin_est = max(1, int(((usable_w + kerf_mm) * (usable_h + kerf_mm)) // max(eff_w * eff_h, 1.0)))
        num_bins = max(1, min(10, (target_qty // per_bin_est) + 2))

    poly_norm, holes_norm, w_norm, h_norm, has_real_contour = _normalize_part_geom(
        outer_coords, hole_coords_list, part_w, part_h
    )
    orient_cache = {ang: _oriented_part(poly_norm, holes_norm, ang) for ang in (0, 90, 180, 270)}

    # ---- 1. Portfolio Rectangular Baseline ----
    rect_candidates = []
    g_base, g_base_name = _best_single_sheet_guillotine(part_w, part_h, usable_w, usable_h, kerf_mm, margin_mm, allow_rotation=False)
    if auto_fill:
        rect_candidates.append(([{"bin": 0, "id": i + 1, **p} for i, p in enumerate(g_base)], f"矩形实形排布 · {g_base_name}"))
    else:
        rect_candidates.append((_tile_pattern_multi_sheet(g_base, target_qty, max_sheets=num_bins), f"矩形实形排布 · {g_base_name}"))

    if allow_rotation:
        g_rot, g_rot_name = _best_single_sheet_guillotine(part_w, part_h, usable_w, usable_h, kerf_mm, margin_mm, allow_rotation=True)
        if auto_fill:
            rect_candidates.append(([{"bin": 0, "id": i + 1, **p} for i, p in enumerate(g_rot)], f"矩形实形排布 · {g_rot_name}"))
        else:
            rect_candidates.append((_tile_pattern_multi_sheet(g_rot, target_qty, max_sheets=num_bins), f"矩形实形排布 · {g_rot_name}"))

    algos = [
        (MaxRectsBssf, "rectpack · MaxRectsBssf"),
        (MaxRectsBlsf, "rectpack · MaxRectsBlsf"),
        (MaxRectsBaf, "rectpack · MaxRectsBaf"),
        (MaxRectsBl, "rectpack · MaxRectsBl"),
    ]
    rot_modes = [False, True] if allow_rotation else [False]
    for rot_flag in rot_modes:
        for algo_cls, algo_label in algos:
            pl = _pack_with_rectpack(
                part_w, part_h, usable_w, usable_h, kerf_mm, margin_mm,
                target_qty, num_bins, rot_flag, algo_cls, auto_fill,
            )
            rect_candidates.append((pl, f"{algo_label}（{'允许旋转' if rot_flag else '0°方向'}）"))

    def score_rect(item):
        pl, _ = item
        cnt = len(pl)
        bins_used = len(set(p["bin"] for p in pl)) if pl else 999
        rot_cnt = sum(1 for p in pl if p["rotated"])
        return (cnt, -bins_used, -rot_cnt)

    best_rect_raw, best_rect_algo = max(rect_candidates, key=score_rect)
    rect_baseline_count = len(best_rect_raw)
    rect_baseline_sheets = len(set(p["bin"] for p in best_rect_raw)) if best_rect_raw else 1
    rect_baseline_net_util = round((rect_baseline_count * part_net_area) / max(rect_baseline_sheets * sheet_w * sheet_h, 1.0) * 100.0, 2)

    # Convert rectangular winner into geometry-rich placements
    best_placements = []
    for idx, p in enumerate(best_rect_raw, start=1):
        ang = 90 if p["rotated"] else 0
        p_base, h_base, _, _ = orient_cache[ang]
        p_pl = shp_translate(p_base, xoff=p["x"], yoff=p["y"])
        h_pl = [shp_translate(h, xoff=p["x"], yoff=p["y"]) for h in h_base]
        best_placements.append(_make_placement_dict(p["bin"], idx, p_pl, h_pl, ang, part_label))
    best_algo = best_rect_algo
    used_true_shape = False

    # ---- 2. Non-Rectangular True-Shape Interlocking Portfolio (when enabled & contour is non-rectangular) ----
    solidity = poly_norm.area / max(w_norm * h_norm, 1.0)
    if nest_mode != "rectangular" and has_real_contour and solidity < 0.96:
        ts_cands, _ = _generate_true_shape_candidates(
            poly_norm, holes_norm, sheet_w, sheet_h, kerf_mm, margin_mm, allow_rotation
        )
        best_ts_items = None
        best_ts_algo = None
        best_ts_score = (len(best_placements), -len(set(p["bin"] for p in best_placements)) if best_placements else -999)

        for single_items, ts_algo in ts_cands:
            if not single_items:
                continue
            if auto_fill:
                tiled = [(0, tx, ty, ang) for (tx, ty, ang) in single_items]
            else:
                tiled = []
                rid = 0
                for b_idx in range(num_bins):
                    for tx, ty, ang in single_items:
                        if rid >= target_qty:
                            break
                        tiled.append((b_idx, tx, ty, ang))
                        rid += 1
                    if rid >= target_qty:
                        break
            bins_used = len(set(t[0] for t in tiled)) if tiled else 999
            sc = (len(tiled), -bins_used)
            if sc > best_ts_score:
                best_ts_score = sc
                best_ts_items = tiled
                best_ts_algo = ts_algo

        if best_ts_items is not None:
            used_true_shape = True
            best_algo = best_ts_algo
            best_placements = []
            for idx, (b_idx, tx, ty, ang) in enumerate(best_ts_items, start=1):
                p_base, h_base, _, _ = orient_cache[ang]
                p_pl = shp_translate(p_base, xoff=tx, yoff=ty)
                h_pl = [shp_translate(h, xoff=tx, yoff=ty) for h in h_base]
                best_placements.append(_make_placement_dict(b_idx, idx, p_pl, h_pl, ang, part_label))

    used_bins = set(p["bin"] for p in best_placements)
    sheet_count = len(used_bins) if best_placements else 0
    placed_count = len(best_placements)
    total_sheet_area = max(sheet_count, 1) * sheet_w * sheet_h
    bbox_util_pct = round(min((placed_count * part_w * part_h) / total_sheet_area * 100.0, 99.9), 2)
    net_util_pct = round((placed_count * part_net_area) / total_sheet_area * 100.0, 2)
    gain_pcs = placed_count - rect_baseline_count
    gain_pct = round((gain_pcs / max(rect_baseline_count, 1)) * 100.0, 1) if rect_baseline_count > 0 else 0.0

    if used_true_shape:
        rolling_note = (
            "允许 90°/270° 旋转与非矩形互锁套叠（多策略择优）"
            if allow_rotation
            else "锁定轧制纤维轴（允许 0°/180° 反向互锁与同向套叠，禁止 90° 跨轧向）"
        )
    else:
        rolling_note = (
            "允许 90° 旋转（多策略择优，不低于 0° 方向）"
            if allow_rotation
            else "锁定轧制纤维方向 0°（禁止旋转，符合航发板材规范）"
        )

    return {
        "algorithm": best_algo,
        "nest_mode": "rectangular" if nest_mode == "rectangular" else "true_shape",
        "is_true_shape": bool(used_true_shape),
        "has_real_contour": bool(has_real_contour),
        "part_solidity": round(float(solidity), 3),
        "sheet_w_mm": round(sheet_w, 1),
        "sheet_h_mm": round(sheet_h, 1),
        "margin_mm": round(margin_mm, 1),
        "kerf_mm": round(kerf_mm, 1),
        "allow_rotation": bool(allow_rotation),
        "rolling_note": rolling_note,
        "part_w_mm": round(part_w, 2),
        "part_h_mm": round(part_h, 2),
        "placed_count": placed_count,
        "sheet_count": sheet_count,
        "bbox_utilization_pct": bbox_util_pct,
        "net_utilization_pct": net_util_pct,
        "bbox_baseline_count": rect_baseline_count,
        "bbox_baseline_net_util_pct": rect_baseline_net_util,
        "gain_pcs": int(gain_pcs),
        "gain_pct": gain_pct,
        "placements": best_placements,
    }


def render_nesting_png(nest_result: dict, out_path: Path):
    """Renders crisp REAL-SHAPE nesting sheet PNG (including non-rectangular interlocking) for Word Process Book."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Rectangle, Polygon as MplPolygon

    plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False

    sw = nest_result["sheet_w_mm"]
    sh = nest_result["sheet_h_mm"]
    m = nest_result["margin_mm"]

    fig, ax = plt.subplots(figsize=(6.8, 3.4), dpi=170, facecolor="#ffffff")
    ax.set_facecolor("#f8fafc")

    # Outer raw sheet
    ax.add_patch(Rectangle((0, 0), sw, sh, facecolor="#eef3f8", edgecolor="#002060", linewidth=1.6))
    # Usable region inside margin
    ax.add_patch(Rectangle((m, m), sw - 2 * m, sh - 2 * m, facecolor="none", edgecolor="#94a3b8", linewidth=0.8, linestyle="--"))

    sheet0 = [p for p in nest_result["placements"] if p["bin"] == 0]
    for p in sheet0:
        ang = p.get("angle_deg", 90 if p.get("rotated") else 0)
        if ang in (180, 270):
            fc, ec = "#dcfce7", "#0f766e"
        elif ang == 90:
            fc, ec = "#eaf6f5", "#0e8f86"
        else:
            fc, ec = "#dcebf7", "#1f6fb2"

        poly_pts = p.get("polygon")
        if poly_pts and len(poly_pts) >= 3:
            ax.add_patch(MplPolygon(poly_pts, closed=True, facecolor=fc, edgecolor=ec, linewidth=1.0))
            for hpts in (p.get("holes") or []):
                if len(hpts) >= 3:
                    ax.add_patch(MplPolygon(hpts, closed=True, facecolor="#ffffff", edgecolor=ec, linewidth=0.65))
        else:
            ax.add_patch(Rectangle((p["x"], p["y"]), p["w"], p["h"], facecolor=fc, edgecolor=ec, linewidth=1.0))

        cx = p.get("cx", p["x"] + p["w"] / 2)
        cy = p.get("cy", p["y"] + p["h"] / 2)
        if p["w"] > 45 and p["h"] > 28:
            ax.text(cx, cy, f"#{p['id']}", ha="center", va="center", fontsize=7.0, fontweight="bold", color="#002060")

    ax.set_xlim(-sw * 0.03, sw * 1.03)
    ax.set_ylim(-sh * 0.06, sh * 1.08)
    ax.set_aspect("equal", adjustable="box")
    ax.tick_params(labelsize=6.5, colors="#64748b")

    mode_lbl = "非矩形实形互锁排布图" if nest_result.get("is_true_shape") else "毛料实形排布图"
    gain_str = f" · 较矩形多排+{nest_result['gain_pcs']}件" if nest_result.get("gain_pcs", 0) > 0 else ""
    ax.set_title(
        f"{mode_lbl}（{sw:.0f}×{sh:.0f}mm · 排入 {len(sheet0)} 件{gain_str} · 净材利用率 {nest_result['net_utilization_pct']}%）",
        fontsize=8.2, fontweight="bold", color="#002060", pad=6
    )
    fig.tight_layout(pad=0.5)
    fig.savefig(str(out_path), dpi=170, facecolor="#ffffff")
    plt.close(fig)
    return out_path
