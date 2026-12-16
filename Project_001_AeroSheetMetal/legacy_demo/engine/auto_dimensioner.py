import math
import numpy as np


def _clean_ring_vertices(coords, dup_tol=1e-2, col_deg=179.0):
    """Deduplicates and removes collinear mid-points from a closed 2D ring."""
    pts = []
    raw = list(coords)
    if len(raw) >= 2 and math.hypot(raw[0][0] - raw[-1][0], raw[0][1] - raw[-1][1]) < dup_tol:
        raw = raw[:-1]
    for x, y in raw:
        if not pts or math.hypot(x - pts[-1][0], y - pts[-1][1]) > dup_tol:
            pts.append((float(x), float(y)))
    if len(pts) >= 2 and math.hypot(pts[0][0] - pts[-1][0], pts[0][1] - pts[-1][1]) <= dup_tol:
        pts.pop()

    n = len(pts)
    if n < 3:
        return pts
    cleaned = []
    for i in range(n):
        p0 = np.array(pts[(i - 1) % n])
        p1 = np.array(pts[i])
        p2 = np.array(pts[(i + 1) % n])
        v1, v2 = p0 - p1, p2 - p1
        n1, n2 = float(np.linalg.norm(v1)), float(np.linalg.norm(v2))
        if n1 > 1e-3 and n2 > 1e-3:
            ang = math.degrees(math.acos(float(np.clip(np.dot(v1, v2) / (n1 * n2), -1.0, 1.0))))
            if ang < col_deg:
                cleaned.append(pts[i])
    return cleaned if len(cleaned) >= 3 else pts


def _fit_circle_lsq(pts):
    """Algebraic Kasa least-squares circle fit. Returns (cx, cy, r, max_radial_err)."""
    arr = np.asarray(pts, dtype=np.float64)
    if len(arr) < 3:
        return None
    x, y = arr[:, 0], arr[:, 1]
    A = np.column_stack([2.0 * x, 2.0 * y, np.ones(len(x))])
    b = x * x + y * y
    try:
        sol, _, _, _ = np.linalg.lstsq(A, b, rcond=None)
    except Exception:
        return None
    cx, cy = float(sol[0]), float(sol[1])
    val = sol[2] + cx * cx + cy * cy
    if val <= 1e-6:
        return None
    r = math.sqrt(float(val))
    dists = np.hypot(x - cx, y - cy)
    max_err = float(np.max(np.abs(dists - r)))
    return cx, cy, r, max_err


def _detect_fan_ring_arcs(outer_coords):
    """
    Detects whether a dense polyline outer contour is an exact concentric circular sector (扇环件):
    4 sharp corners (~90 deg) joined by 2 straight radial edges and 2 concentric circular arcs.
    Returns dict with exact (cx, cy, r_in, r_out, a0_deg, a1_deg, corners) or None.
    """
    pts = _clean_ring_vertices(outer_coords, dup_tol=1e-2, col_deg=179.5)
    n = len(pts)
    if n < 16:
        return None

    sharp_idxs = []
    for i in range(n):
        p0 = np.array(pts[(i - 1) % n])
        p1 = np.array(pts[i])
        p2 = np.array(pts[(i + 1) % n])
        v1, v2 = p0 - p1, p2 - p1
        n1, n2 = float(np.linalg.norm(v1)), float(np.linalg.norm(v2))
        if n1 > 1e-3 and n2 > 1e-3:
            ang = math.degrees(math.acos(float(np.clip(np.dot(v1, v2) / (n1 * n2), -1.0, 1.0))))
            if ang < 155.0:
                sharp_idxs.append(i)

    if len(sharp_idxs) != 4:
        return None

    # Split ring into 4 chains between consecutive sharp corners
    chains = []
    for k in range(4):
        i0 = sharp_idxs[k]
        i1 = sharp_idxs[(k + 1) % 4]
        chain = []
        idx = i0
        while True:
            chain.append(pts[idx])
            if idx == i1:
                break
            idx = (idx + 1) % n
        chains.append(chain)

    arc_chains = [c for c in chains if len(c) >= 6]
    line_chains = [c for c in chains if len(c) < 6]
    if len(arc_chains) != 2 or len(line_chains) != 2:
        return None

    fit1 = _fit_circle_lsq(arc_chains[0])
    fit2 = _fit_circle_lsq(arc_chains[1])
    if not fit1 or not fit2:
        return None
    if fit1[3] > 0.35 or fit2[3] > 0.35:
        return None
    if math.hypot(fit1[0] - fit2[0], fit1[1] - fit2[1]) > 0.6:
        return None

    cx = 0.5 * (fit1[0] + fit2[0])
    cy = 0.5 * (fit1[1] + fit2[1])
    if fit1[2] > fit2[2]:
        outer_c, inner_c = arc_chains[0], arc_chains[1]
        r_out, r_in = fit1[2], fit2[2]
    else:
        outer_c, inner_c = arc_chains[1], arc_chains[0]
        r_out, r_in = fit2[2], fit1[2]

    # Determine CCW start & end angles of the sector
    o_angs = [math.degrees(math.atan2(p[1] - cy, p[0] - cx)) for p in outer_c]
    # Unwrap angles continuously along the outer arc
    o_unwrapped = np.degrees(np.unwrap(np.radians(o_angs)))
    a_start = float(min(o_unwrapped[0], o_unwrapped[-1]))
    a_end = float(max(o_unwrapped[0], o_unwrapped[-1]))
    sweep = a_end - a_start
    if sweep < 10.0 or sweep > 350.0:
        return None

    def pt_at(r, deg):
        rad = math.radians(deg)
        return (cx + r * math.cos(rad), cy + r * math.sin(rad))

    return {
        "cx": cx,
        "cy": cy,
        "r_in": r_in,
        "r_out": r_out,
        "a_start_deg": a_start,
        "a_end_deg": a_end,
        "sweep_deg": sweep,
        "p_out_start": pt_at(r_out, a_start),
        "p_out_end": pt_at(r_out, a_end),
        "p_in_start": pt_at(r_in, a_start),
        "p_in_end": pt_at(r_in, a_end),
    }


def _detect_bolt_circles(holes, special_centers=None):
    """
    Finds equal-diameter circular hole patterns (n >= 3) lying on a common pitch circle (PCD)
    with uniform angular step (either full 360° bolt circle or concentric arc array).
    Returns list of dicts describing each detected PCD pattern and set of hole indices used.
    """
    patterns = []
    used = set()
    by_dia = {}
    for idx, h in enumerate(holes):
        d_key = round(h["diameter_mm"], 1)
        by_dia.setdefault(d_key, []).append(idx)

    for d_key, idxs in by_dia.items():
        if len(idxs) < 3:
            continue
        pts = [(holes[i]["cx"], holes[i]["cy"]) for i in idxs]
        # Prefer exact concentricity with special center (main hole or fan-ring arc center)
        best_fit = None
        for scx, scy, tag in (special_centers or []):
            rs = [math.hypot(px - scx, py - scy) for px, py in pts]
            rmean = float(np.mean(rs))
            if rmean > 2.0 and max(abs(r - rmean) for r in rs) < 0.25:
                best_fit = (scx, scy, rmean, tag)
                break
        if best_fit is None:
            fit = _fit_circle_lsq(pts)
            if fit and fit[2] > 2.0 and fit[3] < 0.25:
                best_fit = (fit[0], fit[1], fit[2], "free_pcd")
        if best_fit is None:
            continue

        pcx, pcy, rpcd, center_tag = best_fit
        # Sort holes CCW by angle around (pcx, pcy)
        ang_pairs = []
        for i in idxs:
            ang = math.degrees(math.atan2(holes[i]["cy"] - pcy, holes[i]["cx"] - pcx))
            if ang < 0:
                ang += 360.0
            ang_pairs.append((ang, i))
        ang_pairs.sort(key=lambda z: z[0])
        angs = [a for a, _ in ang_pairs]
        ordered_idxs = [i for _, i in ang_pairs]

        # Check full-circle uniform pitch vs arc uniform pitch
        diffs = [angs[k + 1] - angs[k] for k in range(len(angs) - 1)]
        wrap_diff = (angs[0] + 360.0) - angs[-1]
        is_full_circle = all(abs(d - wrap_diff) < 0.6 for d in diffs)
        is_arc_array = (not is_full_circle) and all(abs(d - diffs[0]) < 0.6 for d in diffs)
        if not (is_full_circle or is_arc_array):
            continue

        step_deg = round(360.0 / len(idxs), 2) if is_full_circle else round(float(np.mean(diffs)), 2)
        patterns.append({
            "hole_idxs": ordered_idxs,
            "dia_mm": d_key,
            "count": len(ordered_idxs),
            "cx": pcx,
            "cy": pcy,
            "r_pcd": rpcd,
            "pcd_dia_mm": round(2.0 * rpcd, 2),
            "is_full_circle": is_full_circle,
            "start_deg": round(angs[0], 2),
            "end_deg": round(angs[-1], 2),
            "step_deg": step_deg,
            "center_tag": center_tag,
        })
        used.update(ordered_idxs)
    return patterns, used


def _pack_interval_tiers(dims):
    """
    Assigns clean non-overlapping tiers (0 = closest to part, 1, 2...) to linear dimensions on the same side.
    Shorter spans sit inside, longer spans (like overall W/H) automatically sit outermost!
    """
    if not dims:
        return
    # Sort by span ascending so short feature dims go inner and overall W/H goes outer
    dims.sort(key=lambda d: (abs(d["span_end"] - d["span_start"]), d["span_start"]))
    tiers = []  # each tier holds list of (lo, hi) intervals
    pad = 4.0
    for d in dims:
        lo = min(d["span_start"], d["span_end"])
        hi = max(d["span_start"], d["span_end"])
        if d.get("force_outer"):
            continue
        placed_tier = None
        for t_idx, intervals in enumerate(tiers):
            if all(hi + pad <= ilo or lo - pad >= ihi for ilo, ihi in intervals):
                intervals.append((lo, hi))
                placed_tier = t_idx
                break
        if placed_tier is None:
            placed_tier = len(tiers)
            tiers.append([(lo, hi)])
        d["tier"] = placed_tier

    # Place force_outer dimensions (overall W / H) cleanly on the outermost tier
    outer_tier = len(tiers)
    for d in dims:
        if d.get("force_outer"):
            d["tier"] = outer_tier


def solve_full_constraint_dimensions(parsed_2d: dict):
    """
    REAL SolveSpace C++ (py-slvs) Full-Feature Uniquely Constrained Auto-Dimensioning Engine!
      1. Decomposes 2D CAD geometry into true parametric primitives (vertices/segments OR concentric
         circular sector arcs, inner slots, circular holes + automatic PCD bolt-circle patterns, bend lines).
      2. Instantiates a live `py_slvs.slvs.System` C++ constraint graph.
      3. Applies standard GB implicit drafting constraints (Datum A anchor, H/V edges, equal hole radii,
         coincident PCD centers, aligned hole rows/cols) — strictly checking `rc == 0 and Dof < prev_dof`.
      4. Greedily proposes prioritized aerospace engineering dimensions (overall W/H or R_in/R_out/angle,
         primary holes & PCD, slots, bends, step/chamfer edges, datum baseline coordinates), verifying EVERY
         single candidate against SolveSpace C++ `.solve()` & `.Dof`:
           - Strictly lowers DOF -> KEEP!
           - Redundant (code 5) or non-reducing -> AUTOMATICALLY ROLLBACK & REJECT!
      5. Runs a live numerical perturbation reconstruction proof inside SolveSpace C++: perturbs all free
         parameters by ±0.5 mm, solves with ONLY the kept constraints, and measures max reconstruction error!
      6. Packs all kept linear dimensions into non-overlapping GB/T 4458.4 multi-tier rails for SVG/PDF rendering.
    """
    from py_slvs import slvs

    g2d = parsed_2d.get("geometry_2d") or {}
    feats = parsed_2d.get("features") or {}
    outer_raw = g2d.get("outer") or []
    if len(outer_raw) < 3:
        return None

    minx, miny, maxx, maxy = g2d["bbox"]
    w_all = max(maxx - minx, 1.0)
    h_all = max(maxy - miny, 1.0)
    holes_info = list(feats.get("circle_holes") or [])
    hole_polys = list(g2d.get("holes") or [])
    bends_raw = list(g2d.get("bends") or [])

    # Extract non-circular internal slot polygons
    slot_rings = []
    for hp in hole_polys:
        if len(hp) < 3:
            continue
        pts_c = _clean_ring_vertices(hp, dup_tol=1e-2, col_deg=178.5)
        # Skip sampled circles (many short equal chords)
        if len(pts_c) <= 12:
            slot_rings.append(pts_c)

    fan_ring = _detect_fan_ring_arcs(outer_raw)

    # Identify special centers (large holes or fan-ring center) for concentric PCD detection
    special_centers = []
    if fan_ring:
        special_centers.append((fan_ring["cx"], fan_ring["cy"], "fan_center"))
    big_holes = [(i, h) for i, h in enumerate(holes_info) if not h.get("is_small")]
    for i, bh in big_holes:
        special_centers.append((bh["cx"], bh["cy"], f"hole_{i}"))

    pcd_patterns, pcd_hole_idxs = _detect_bolt_circles(holes_info, special_centers)

    # ==================== BUILD REAL SOLVESPACE C++ SYSTEM ====================
    sys = slvs.System()
    G_BASE = 1
    G_SKETCH = 2

    origin_3d = sys.addPoint3dV(0.0, 0.0, 0.0, G_BASE)
    norm_3d = sys.addNormal3dV(1.0, 0.0, 0.0, 0.0, G_BASE)
    wp = sys.addWorkplane(origin_3d, norm_3d, G_BASE)
    n2d = sys.addNormal2d(wp, G_BASE)

    # Fixed orthogonal X and Y reference axes + Virtual Datum Origin (minx, miny) in Group 1
    ax_o = sys.addPoint2dV(wp, 0.0, 0.0, G_BASE)
    ax_x = sys.addPoint2dV(wp, 100.0, 0.0, G_BASE)
    ax_y = sys.addPoint2dV(wp, 0.0, 100.0, G_BASE)
    line_x = sys.addLineSegment(ax_o, ax_x, G_BASE)
    line_y = sys.addLineSegment(ax_o, ax_y, G_BASE)
    virt_origin = sys.addPoint2dV(wp, float(minx), float(miny), G_BASE)

    # Track SolveSpace handles & exact original parameter values for drift-free rollback & perturbation proof
    point_coords = {}       # pt_handle -> (x, y)
    dragged_pts = set()     # pt handles locked with addWhereDragged
    implicit_log = []
    explicit_dims = []
    rejected_redundant = 0

    def add_pt(x, y):
        h = sys.addPoint2dV(wp, float(x), float(y), G_SKETCH)
        point_coords[h] = (float(x), float(y))
        return h

    # --- 1. Outer Contour Entities ---
    outer_pts_h = []
    outer_pts_xy = []
    outer_lines_h = []
    fan_handles = None
    i_xmin = 0
    i_ymin = 0

    if fan_ring:
        hc = add_pt(fan_ring["cx"], fan_ring["cy"])
        h_os = add_pt(*fan_ring["p_out_start"])
        h_oe = add_pt(*fan_ring["p_out_end"])
        h_is = add_pt(*fan_ring["p_in_start"])
        h_ie = add_pt(*fan_ring["p_in_end"])
        arc_out = sys.addArcOfCircle(wp, hc, h_os, h_oe, G_SKETCH)
        arc_in = sys.addArcOfCircle(wp, hc, h_is, h_ie, G_SKETCH)
        rad_s = sys.addLineSegment(h_is, h_os, G_SKETCH)
        rad_e = sys.addLineSegment(h_ie, h_oe, G_SKETCH)
        rad_cs = sys.addLineSegment(hc, h_is, G_SKETCH)
        rad_ce = sys.addLineSegment(hc, h_ie, G_SKETCH)
        fan_handles = {
            "c": hc, "os": h_os, "oe": h_oe, "is": h_is, "ie": h_ie,
            "arc_out": arc_out, "arc_in": arc_in,
            "rad_s": rad_s, "rad_e": rad_e, "rad_cs": rad_cs, "rad_ce": rad_ce,
        }
        outer_pts_h = [h_os, h_oe, h_ie, h_is]
        outer_pts_xy = [fan_ring["p_out_start"], fan_ring["p_out_end"], fan_ring["p_in_end"], fan_ring["p_in_start"]]
        datum_pt_h = hc
        datum_x_h = hc
        datum_y_h = hc
        datum_xy = (fan_ring["cx"], fan_ring["cy"])
        datum_label = "基准 O（同心圆弧中心）"
    else:
        outer_pts_xy = _clean_ring_vertices(outer_raw, dup_tol=1e-2, col_deg=178.5)
        for x, y in outer_pts_xy:
            outer_pts_h.append(add_pt(x, y))
        n_o = len(outer_pts_h)
        for i in range(n_o):
            outer_lines_h.append(sys.addLineSegment(outer_pts_h[i], outer_pts_h[(i + 1) % n_o], G_SKETCH))
        # GB Drafting Dual-Face Datum: Datum A = bottommost face (Y=miny), Datum B = leftmost face (X=minx)
        i_xmin = min(range(n_o), key=lambda i: (round(outer_pts_xy[i][0], 2), round(outer_pts_xy[i][1], 2)))
        i_ymin = min(range(n_o), key=lambda i: (round(outer_pts_xy[i][1], 2), round(outer_pts_xy[i][0], 2)))
        datum_pt_h = virt_origin
        datum_x_h = outer_pts_h[i_xmin]
        datum_y_h = outer_pts_h[i_ymin]
        datum_xy = (float(minx), float(miny))
        datum_label = f"基准 A/B ({minx:.1f}, {miny:.1f})"

    # --- 2. Inner Slot Entities ---
    slots_handles = []
    for s_pts in slot_rings:
        s_hs = [add_pt(x, y) for x, y in s_pts]
        s_ls = [sys.addLineSegment(s_hs[i], s_hs[(i + 1) % len(s_hs)], G_SKETCH) for i in range(len(s_hs))]
        slots_handles.append({"pts_xy": s_pts, "pts_h": s_hs, "lines_h": s_ls})

    # --- 3. Circular Hole Entities ---
    hole_handles = []
    for h in holes_info:
        hc_h = add_pt(h["cx"], h["cy"])
        circ_h = sys.addCircleV(hc_h, n2d, h["diameter_mm"] * 0.5, G_SKETCH)
        hole_handles.append({"pt_h": hc_h, "circ_h": circ_h, "info": h})

    # --- 4. PCD Construction Circle Entities ---
    pcd_handles = []
    for pat in pcd_patterns:
        pc_h = add_pt(pat["cx"], pat["cy"])
        pcd_circ_h = sys.addCircleV(pc_h, n2d, pat["r_pcd"], G_SKETCH)
        rad_lines = [sys.addLineSegment(pc_h, hole_handles[hi]["pt_h"], G_SKETCH) for hi in pat["hole_idxs"]]
        pcd_handles.append({"pat": pat, "center_h": pc_h, "circ_h": pcd_circ_h, "rad_lines": rad_lines})

    # --- 5. Bend / Weld Reference Lines ---
    bend_handles = []
    for bl in bends_raw:
        if len(bl) >= 2:
            p0, p1 = bl[0], bl[-1]
            h0, h1 = add_pt(p0[0], p0[1]), add_pt(p1[0], p1[1])
            lh = sys.addLineSegment(h0, h1, G_SKETCH)
            bend_handles.append({"p0": p0, "p1": p1, "h0": h0, "h1": h1, "line_h": lh})

    # Snapshot exact initial Group-2 parameter values so no failed/wrong-sign trial EVER mutates CAD coords!
    orig_param_vals = {}
    for p_h in range(1, sys.ParamHandle + 1):
        try:
            po = sys.getParam(p_h)
            if po.group == G_SKETCH:
                orig_param_vals[p_h] = float(po.val)
        except Exception:
            pass

    def _restore_exact_params():
        for p_h, ov in orig_param_vals.items():
            po = sys.getParam(p_h)
            po.val = ov
            sys.addParam(po, True)

    def _max_coord_drift():
        md = 0.0
        for p_h, ov in orig_param_vals.items():
            d = abs(float(sys.getParam(p_h).val) - ov)
            if d > md:
                md = d
        return md

    # Initial SolveSpace DOF before any constraints
    rc0 = sys.solve(G_SKETCH)
    initial_dof = int(sys.Dof)
    state = {"dof": initial_dof}

    def try_constraint(add_fn, is_explicit=False, dim_meta=None, implicit_tag=None):
        nonlocal rejected_redundant
        if state["dof"] <= 0:
            if is_explicit:
                rejected_redundant += 1
            return False
        h_c = add_fn()
        rc = sys.solve(G_SKETCH)
        new_dof = int(sys.Dof)
        drift = _max_coord_drift() if rc == 0 else 999.0
        if rc == 0 and new_dof < state["dof"] and drift < 0.05:
            delta = state["dof"] - new_dof
            state["dof"] = new_dof
            if is_explicit and dim_meta is not None:
                dim_meta["dof_reduced"] = delta
                dim_meta["remaining_dof"] = new_dof
                explicit_dims.append(dim_meta)
            elif implicit_tag:
                implicit_log.append(implicit_tag)
            return True
        else:
            sys.removeConstraint(h_c)
            _restore_exact_params()
            sys.solve(G_SKETCH)
            if is_explicit:
                rejected_redundant += 1
            return False

    def try_proj_x(p1_h, p2_h, x1, x2, is_explicit=True, dim_meta=None):
        """SolveSpace SLVS_C_PROJ_PT_DISTANCE enforces (p_first - p_second) · u = d."""
        dx = abs(x2 - x1)
        if dx < 0.05:
            return False
        # Put the larger-X point FIRST so (p_hi - p_lo) · (+x) = +dx > 0 with zero drift!
        p_hi, p_lo = (p2_h, p1_h) if x2 > x1 else (p1_h, p2_h)
        return try_constraint(
            lambda: sys.addPointsProjectDistance(dx, p_hi, p_lo, line_x, G_SKETCH),
            is_explicit=is_explicit,
            dim_meta=dim_meta,
        )

    def try_proj_y(p1_h, p2_h, y1, y2, is_explicit=True, dim_meta=None):
        """SolveSpace SLVS_C_PROJ_PT_DISTANCE enforces (p_first - p_second) · u = d."""
        dy = abs(y2 - y1)
        if dy < 0.05:
            return False
        # Put the larger-Y point FIRST so (p_hi - p_lo) · (+y) = +dy > 0 with zero drift!
        p_hi, p_lo = (p2_h, p1_h) if y2 > y1 else (p1_h, p2_h)
        return try_constraint(
            lambda: sys.addPointsProjectDistance(dy, p_hi, p_lo, line_y, G_SKETCH),
            is_explicit=is_explicit,
            dim_meta=dim_meta,
        )

    # Union-Find spanning-tree guards for exact H/V equivalence classes (prevents transitive loops like a=b, b=c, a=c
    # which SolveSpace's symbolic substitution pass counts as extra equations without throwing rc=5 until later!)
    uf_x_parent = {}
    uf_y_parent = {}

    def _uf_find(parent, k):
        while parent.get(k, k) != k:
            parent[k] = parent.get(parent[k], parent[k])
            k = parent[k]
        return k

    def _uf_same(parent, a, b):
        return _uf_find(parent, a) == _uf_find(parent, b)

    def _uf_union(parent, a, b):
        ra, rb = _uf_find(parent, a), _uf_find(parent, b)
        if ra != rb:
            parent[ra] = rb

    def try_horiz_pts(pa, pb, tag):
        if _uf_same(uf_y_parent, pa, pb):
            return False
        if try_constraint(lambda: sys.addPointsHorizontal(pa, pb, wp, G_SKETCH), implicit_tag=tag):
            _uf_union(uf_y_parent, pa, pb)
            return True
        return False

    def try_vert_pts(pa, pb, tag):
        if _uf_same(uf_x_parent, pa, pb):
            return False
        if try_constraint(lambda: sys.addPointsVertical(pa, pb, wp, G_SKETCH), implicit_tag=tag):
            _uf_union(uf_x_parent, pa, pb)
            return True
        return False

    def try_horiz_line(lh, pa, pb, tag):
        if _uf_same(uf_y_parent, pa, pb):
            return False
        if try_constraint(lambda: sys.addLineHorizontal(lh, wp, G_SKETCH), implicit_tag=tag):
            _uf_union(uf_y_parent, pa, pb)
            return True
        return False

    def try_vert_line(lh, pa, pb, tag):
        if _uf_same(uf_x_parent, pa, pb):
            return False
        if try_constraint(lambda: sys.addLineVertical(lh, wp, G_SKETCH), implicit_tag=tag):
            _uf_union(uf_x_parent, pa, pb)
            return True
        return False

    # ==================== STEP A: IMPLICIT GB GEOMETRIC CONSTRAINTS ====================
    # A1. Lock Datum Origin / Dual-Face Datum A (bottom) & Datum B (left)
    if fan_ring and fan_handles:
        if try_constraint(lambda: sys.addWhereDragged(datum_pt_h, wp, G_SKETCH), implicit_tag=f"固定基准点 {datum_label}"):
            dragged_pts.add(datum_pt_h)
    else:
        try_horiz_pts(datum_y_h, virt_origin, "固定底面基准 A (Y=0)")
        try_vert_pts(datum_x_h, virt_origin, "固定左面基准 B (X=0)")

    if fan_ring and fan_handles:
        # Collinearity of radial edges through center (r_in -> r_out aligned radially)
        try_constraint(lambda: sys.addPointOnLine(fan_handles["is"], sys.addLineSegment(fan_handles["c"], fan_handles["os"], G_SKETCH), wp, G_SKETCH), implicit_tag="扇环始边径向共线")
        try_constraint(lambda: sys.addPointOnLine(fan_handles["ie"], sys.addLineSegment(fan_handles["c"], fan_handles["oe"], G_SKETCH), wp, G_SKETCH), implicit_tag="扇环终边径向共线")
        # Horizontal symmetry of fan-ring endpoints (locks global rotation on standard vertical-symmetric fan-ring)
        if abs(fan_ring["p_out_start"][1] - fan_ring["p_out_end"][1]) < 0.2:
            try_horiz_pts(fan_handles["os"], fan_handles["oe"], "扇环外弧两端水平对称")
    else:
        # A2. Horizontal & Vertical outer edges (standard GB drafting implicit constraints)
        n_o = len(outer_pts_xy)
        for i in range(n_o):
            j = (i + 1) % n_o
            x0, y0 = outer_pts_xy[i]
            x1, y1 = outer_pts_xy[j]
            if abs(y1 - y0) < 0.08:
                try_horiz_line(outer_lines_h[i], outer_pts_h[i], outer_pts_h[j], f"外廓边 E{i+1} 水平")
            elif abs(x1 - x0) < 0.08:
                try_vert_line(outer_lines_h[i], outer_pts_h[i], outer_pts_h[j], f"外廓边 E{i+1} 竖直")

        # A3. Collinear horizontal/vertical vertex pairs (spanning-tree protected!)
        for i in range(n_o):
            for j in range(i + 1, n_o):
                if j == (i + 1) % n_o or i == (j + 1) % n_o:
                    continue
                if abs(outer_pts_xy[i][1] - outer_pts_xy[j][1]) < 0.08:
                    try_horiz_pts(outer_pts_h[i], outer_pts_h[j], f"顶点 V{i+1}-V{j+1} 等高共线")
                if abs(outer_pts_xy[i][0] - outer_pts_xy[j][0]) < 0.08:
                    try_vert_pts(outer_pts_h[i], outer_pts_h[j], f"顶点 V{i+1}-V{j+1} 竖直对齐")

    # A4. Inner slot H/V edges
    for si, sl in enumerate(slots_handles):
        ns = len(sl["pts_xy"])
        for i in range(ns):
            j = (i + 1) % ns
            x0, y0 = sl["pts_xy"][i]
            x1, y1 = sl["pts_xy"][j]
            if abs(y1 - y0) < 0.08:
                try_horiz_line(sl["lines_h"][i], sl["pts_h"][i], sl["pts_h"][j], f"内槽 S{si+1} 边水平")
            elif abs(x1 - x0) < 0.08:
                try_vert_line(sl["lines_h"][i], sl["pts_h"][i], sl["pts_h"][j], f"内槽 S{si+1} 边竖直")

    # A5. Equal-diameter hole groups (lock radii together so n×Φ is dimensioned ONCE!)
    dia_groups = {}
    for idx, hh in enumerate(hole_handles):
        d_key = round(hh["info"]["diameter_mm"], 1)
        dia_groups.setdefault(d_key, []).append(idx)
    for d_key, idxs in dia_groups.items():
        if len(idxs) > 1:
            base_c = hole_handles[idxs[0]]["circ_h"]
            for other_i in idxs[1:]:
                try_constraint(lambda c2=hole_handles[other_i]["circ_h"]: sys.addEqualRadius(base_c, c2, G_SKETCH), implicit_tag=f"{len(idxs)}×Φ{d_key} 等径孔群")

    # A6. PCD bolt-circle topological constraints (concentricity + point-on-circle + equal angular spacing!)
    for ph in pcd_handles:
        pat = ph["pat"]
        pc_h = ph["center_h"]
        if pat["center_tag"] == "fan_center" and fan_handles:
            try_constraint(lambda: sys.addPointsCoincident(pc_h, fan_handles["c"], wp, G_SKETCH), implicit_tag="孔群分度圆与扇环同心")
        elif pat["center_tag"].startswith("hole_"):
            h_ref = int(pat["center_tag"].split("_")[1])
            try_constraint(lambda: sys.addPointsCoincident(pc_h, hole_handles[h_ref]["pt_h"], wp, G_SKETCH), implicit_tag="均布孔分度圆与主孔同心")
        for hi in pat["hole_idxs"]:
            try_constraint(lambda hpt=hole_handles[hi]["pt_h"], cc=ph["circ_h"]: sys.addPointOnCircle(hpt, cc, G_SKETCH), implicit_tag="均布孔心位于分度圆")
        rls = ph["rad_lines"]
        if len(rls) >= 3:
            for k in range(1, len(rls) - 1):
                try_constraint(lambda l1=rls[0], l2=rls[1], l3=rls[k], l4=rls[k + 1]: sys.addEqualAngle(False, l1, l2, l3, l4, wp, G_SKETCH), implicit_tag="孔群等角均布")
            if pat["is_full_circle"]:
                try_constraint(lambda l1=rls[0], l2=rls[1], l3=rls[-1], l4=rls[0]: sys.addEqualAngle(False, l1, l2, l3, l4, wp, G_SKETCH), implicit_tag="圆周闭合均布")

    # A7. Non-PCD hole center alignments (shared X or Y rows/cols — spanning-tree protected!)
    non_pcd_idxs = [i for i in range(len(hole_handles)) if i not in pcd_hole_idxs]
    for ii in range(len(non_pcd_idxs)):
        for jj in range(ii + 1, len(non_pcd_idxs)):
            a_i, b_i = non_pcd_idxs[ii], non_pcd_idxs[jj]
            ha, hb = hole_handles[a_i]["info"], hole_handles[b_i]["info"]
            if abs(ha["cy"] - hb["cy"]) < 0.08:
                try_horiz_pts(hole_handles[a_i]["pt_h"], hole_handles[b_i]["pt_h"], "孔心水平对齐")
            if abs(ha["cx"] - hb["cx"]) < 0.08:
                try_vert_pts(hole_handles[a_i]["pt_h"], hole_handles[b_i]["pt_h"], "孔心竖直对齐")

    # A8. Bend / weld lines H/V + boundary endpoints locked to outer X/Y bounds
    for bi, bh in enumerate(bend_handles):
        x0, y0 = bh["p0"]
        x1, y1 = bh["p1"]
        if abs(y1 - y0) < 0.08:
            try_horiz_line(bh["line_h"], bh["h0"], bh["h1"], f"折弯线 B{bi+1} 水平")
            for end_xy, end_h in [(bh["p0"], bh["h0"]), (bh["p1"], bh["h1"])]:
                match_v = next((outer_pts_h[k] for k, (vx, _) in enumerate(outer_pts_xy) if abs(vx - end_xy[0]) < 0.2), None)
                if match_v is not None:
                    try_vert_pts(end_h, match_v, "折弯线端点贴边")
        elif abs(x1 - x0) < 0.08:
            try_vert_line(bh["line_h"], bh["h0"], bh["h1"], f"参考线 B{bi+1} 竖直")
            for end_xy, end_h in [(bh["p0"], bh["h0"]), (bh["p1"], bh["h1"])]:
                match_v = next((outer_pts_h[k] for k, (_, vy) in enumerate(outer_pts_xy) if abs(vy - end_xy[1]) < 0.2), None)
                if match_v is not None:
                    try_horiz_pts(end_h, match_v, "参考线端点贴边")

    dof_after_implicit = state["dof"]

    # ==================== STEP B: PRIORITIZED EXPLICIT ENGINEERING DIMENSIONS ====================
    # Priority 1: Overall Envelope (Fan-Ring R_out/R_in/Sweep OR Polygon W & H)
    if fan_ring and fan_handles:
        cx, cy = fan_ring["cx"], fan_ring["cy"]
        r_out, r_in = fan_ring["r_out"], fan_ring["r_in"]
        sweep = fan_ring["sweep_deg"]
        # R_out (as diameter constraint on outer arc in SolveSpace = 2*R_out)
        try_constraint(
            lambda: sys.addDiameter(2.0 * r_out, fan_handles["arc_out"], G_SKETCH),
            is_explicit=True,
            dim_meta={
                "kind": "radius", "label": f"R{r_out:.1f}", "value": round(r_out, 2),
                "cx": round(cx, 2), "cy": round(cy, 2), "r": round(r_out, 2),
                "angle_deg": round(fan_ring["a_start_deg"] + sweep * 0.28, 1),
                "category": "外廓半径",
            },
        )
        # R_in
        try_constraint(
            lambda: sys.addDiameter(2.0 * r_in, fan_handles["arc_in"], G_SKETCH),
            is_explicit=True,
            dim_meta={
                "kind": "radius", "label": f"R{r_in:.1f}", "value": round(r_in, 2),
                "cx": round(cx, 2), "cy": round(cy, 2), "r": round(r_in, 2),
                "angle_deg": round(fan_ring["a_start_deg"] + sweep * 0.72, 1),
                "category": "内廓半径",
            },
        )
        # Sector sweep angle (between radial start & end lines)
        l_rad_s = sys.addLineSegment(fan_handles["c"], fan_handles["os"], G_SKETCH)
        l_rad_e = sys.addLineSegment(fan_handles["c"], fan_handles["oe"], G_SKETCH)
        if not try_constraint(
            lambda: sys.addAngle(sweep, False, l_rad_s, l_rad_e, wp, G_SKETCH),
            is_explicit=True,
            dim_meta={
                "kind": "angle", "label": f"{sweep:.1f}°", "value": round(sweep, 2),
                "cx": round(cx, 2), "cy": round(cy, 2), "r_arc": round(r_out + 18.0, 2),
                "a0_deg": round(fan_ring["a_start_deg"], 1), "a1_deg": round(fan_ring["a_end_deg"], 1),
                "category": "扇红包角",
            },
        ):
            try_constraint(
                lambda: sys.addAngle(sweep, True, l_rad_s, l_rad_e, wp, G_SKETCH),
                is_explicit=True,
                dim_meta={
                    "kind": "angle", "label": f"{sweep:.1f}°", "value": round(sweep, 2),
                    "cx": round(cx, 2), "cy": round(cy, 2), "r_arc": round(r_out + 18.0, 2),
                    "a0_deg": round(fan_ring["a_start_deg"], 1), "a1_deg": round(fan_ring["a_end_deg"], 1),
                    "category": "扇红包角",
                },
            )
    else:
        # Overall W (leftmost vertex -> rightmost vertex)
        i_xmin = min(range(len(outer_pts_xy)), key=lambda i: (outer_pts_xy[i][0], outer_pts_xy[i][1]))
        i_xmax = max(range(len(outer_pts_xy)), key=lambda i: (outer_pts_xy[i][0], -outer_pts_xy[i][1]))
        try_proj_x(
            outer_pts_h[i_xmin], outer_pts_h[i_xmax],
            outer_pts_xy[i_xmin][0], outer_pts_xy[i_xmax][0],
            is_explicit=True,
            dim_meta={
                "kind": "linear_x", "side": "bottom", "force_outer": True,
                "x1": round(outer_pts_xy[i_xmin][0], 2), "y1": round(outer_pts_xy[i_xmin][1], 2),
                "x2": round(outer_pts_xy[i_xmax][0], 2), "y2": round(outer_pts_xy[i_xmax][1], 2),
                "span_start": outer_pts_xy[i_xmin][0], "span_end": outer_pts_xy[i_xmax][0],
                "value": round(w_all, 2), "label": f"W={w_all:.1f}", "category": "总体外形",
            },
        )
        # Overall H (bottommost vertex -> topmost vertex)
        i_ymin = min(range(len(outer_pts_xy)), key=lambda i: (outer_pts_xy[i][1], outer_pts_xy[i][0]))
        i_ymax = max(range(len(outer_pts_xy)), key=lambda i: (outer_pts_xy[i][1], outer_pts_xy[i][0]))
        try_proj_y(
            outer_pts_h[i_ymin], outer_pts_h[i_ymax],
            outer_pts_xy[i_ymin][1], outer_pts_xy[i_ymax][1],
            is_explicit=True,
            dim_meta={
                "kind": "linear_y", "side": "right", "force_outer": True,
                "x1": round(outer_pts_xy[i_ymin][0], 2), "y1": round(outer_pts_xy[i_ymin][1], 2),
                "x2": round(outer_pts_xy[i_ymax][0], 2), "y2": round(outer_pts_xy[i_ymax][1], 2),
                "span_start": outer_pts_xy[i_ymin][1], "span_end": outer_pts_xy[i_ymax][1],
                "value": round(h_all, 2), "label": f"H={h_all:.1f}", "category": "总体外形",
            },
        )

    # Priority 2: Hole Diameters (one per equal-diameter group) & PCD Bolt Circles
    for d_key, idxs in sorted(dia_groups.items(), key=lambda kv: -kv[0]):
        rep_i = idxs[0]
        h_info = hole_handles[rep_i]["info"]
        lbl = f"{len(idxs)}×Φ{d_key:.1f}" if len(idxs) > 1 else f"Φ{d_key:.1f}"
        try_constraint(
            lambda ch=hole_handles[rep_i]["circ_h"], dv=h_info["diameter_mm"]: sys.addDiameter(dv, ch, G_SKETCH),
            is_explicit=True,
            dim_meta={
                "kind": "diameter", "label": lbl, "value": round(h_info["diameter_mm"], 2),
                "cx": round(h_info["cx"], 2), "cy": round(h_info["cy"], 2),
                "r": round(h_info["diameter_mm"] * 0.5, 2),
                "count": len(idxs), "category": "孔径特征",
            },
        )

    # Large primary hole center (X, Y) from Datum A
    for i, bh in big_holes:
        h_pt = hole_handles[i]["pt_h"]
        try_proj_x(
            datum_pt_h, h_pt, datum_xy[0], bh["cx"], is_explicit=True,
            dim_meta={
                "kind": "linear_x", "side": "bottom",
                "x1": round(datum_xy[0], 2), "y1": round(datum_xy[1], 2),
                "x2": round(bh["cx"], 2), "y2": round(bh["cy"], 2),
                "span_start": min(datum_xy[0], bh["cx"]), "span_end": max(datum_xy[0], bh["cx"]),
                "value": round(abs(bh["cx"] - datum_xy[0]), 2), "label": f"{abs(bh['cx'] - datum_xy[0]):.1f}", "category": "主孔定位",
            },
        )
        try_proj_y(
            datum_pt_h, h_pt, datum_xy[1], bh["cy"], is_explicit=True,
            dim_meta={
                "kind": "linear_y", "side": "left",
                "x1": round(datum_xy[0], 2), "y1": round(datum_xy[1], 2),
                "x2": round(bh["cx"], 2), "y2": round(bh["cy"], 2),
                "span_start": min(datum_xy[1], bh["cy"]), "span_end": max(datum_xy[1], bh["cy"]),
                "value": round(abs(bh["cy"] - datum_xy[1]), 2), "label": f"{abs(bh['cy'] - datum_xy[1]):.1f}", "category": "主孔定位",
            },
        )

    # PCD Bolt Circles: PCD diameter/radius + angular anchor + step angle (for arc arrays)
    for ph in pcd_handles:
        pat = ph["pat"]
        pcd_lbl = f"PCD Φ{pat['pcd_dia_mm']:.1f} ({pat['count']}孔均布)" if pat["is_full_circle"] else f"孔心弧 R{pat['r_pcd']:.1f} ({pat['count']}×均布)"
        try_constraint(
            lambda cc=ph["circ_h"], pd=pat["pcd_dia_mm"]: sys.addDiameter(pd, cc, G_SKETCH),
            is_explicit=True,
            dim_meta={
                "kind": "pcd", "label": pcd_lbl, "value": round(pat["pcd_dia_mm"] if pat["is_full_circle"] else pat["r_pcd"], 2),
                "cx": round(pat["cx"], 2), "cy": round(pat["cy"], 2), "r": round(pat["r_pcd"], 2),
                "is_full_circle": pat["is_full_circle"], "category": "分度圆阵列",
            },
        )
        # If PCD center wasn't coincident with datum/main hole, locate it
        if pat["center_tag"] == "free_pcd":
            try_proj_x(datum_pt_h, ph["center_h"], datum_xy[0], pat["cx"], is_explicit=True, dim_meta={
                "kind": "linear_x", "side": "bottom",
                "x1": round(datum_xy[0], 2), "y1": round(datum_xy[1], 2), "x2": round(pat["cx"], 2), "y2": round(pat["cy"], 2),
                "span_start": min(datum_xy[0], pat["cx"]), "span_end": max(datum_xy[0], pat["cx"]),
                "value": round(abs(pat["cx"] - datum_xy[0]), 2), "label": f"{abs(pat['cx'] - datum_xy[0]):.1f}", "category": "分度圆定位",
            })
            try_proj_y(datum_pt_h, ph["center_h"], datum_xy[1], pat["cy"], is_explicit=True, dim_meta={
                "kind": "linear_y", "side": "left",
                "x1": round(datum_xy[0], 2), "y1": round(datum_xy[1], 2), "x2": round(pat["cx"], 2), "y2": round(pat["cy"], 2),
                "span_start": min(datum_xy[1], pat["cy"]), "span_end": max(datum_xy[1], pat["cy"]),
                "value": round(abs(pat["cy"] - datum_xy[1]), 2), "label": f"{abs(pat['cy'] - datum_xy[1]):.1f}", "category": "分度圆定位",
            })
        # Lock rotational phase of first bolt hole on PCD via start angle from X-axis
        h0_line = ph["rad_lines"][0]
        a0 = pat["start_deg"]
        # Use acute/obtuse angle relative to line_x
        ang_val = a0 if a0 <= 180.0 else (360.0 - a0)
        if not try_constraint(
            lambda l1=line_x, l2=h0_line, av=ang_val: sys.addAngle(av, False, l1, l2, wp, G_SKETCH),
            is_explicit=True,
            dim_meta={
                "kind": "angle_phase", "label": f"始角 {a0:.1f}°", "value": round(a0, 1),
                "cx": round(pat["cx"], 2), "cy": round(pat["cy"], 2), "r_arc": round(pat["r_pcd"] * 0.55, 2),
                "a0_deg": 0.0, "a1_deg": round(a0, 1), "category": "阵列相位角",
            },
        ):
            try_constraint(
                lambda l1=line_x, l2=h0_line, av=ang_val: sys.addAngle(av, True, l1, l2, wp, G_SKETCH),
                is_explicit=True,
                dim_meta={
                    "kind": "angle_phase", "label": f"始角 {a0:.1f}°", "value": round(a0, 1),
                    "cx": round(pat["cx"], 2), "cy": round(pat["cy"], 2), "r_arc": round(pat["r_pcd"] * 0.55, 2),
                    "a0_deg": 0.0, "a1_deg": round(a0, 1), "category": "阵列相位角",
                },
            )
        # For non-full-circle arc arrays (e.g. Sample 05 fan-ring 6 holes), specify step angle Δθ
        if not pat["is_full_circle"] and len(ph["rad_lines"]) >= 2:
            step_v = pat["step_deg"]
            if not try_constraint(
                lambda l1=ph["rad_lines"][0], l2=ph["rad_lines"][1], sv=step_v: sys.addAngle(sv, False, l1, l2, wp, G_SKETCH),
                is_explicit=True,
                dim_meta={
                    "kind": "angle_step", "label": f"{pat['count']-1}×{step_v:.1f}°", "value": round(step_v, 2),
                    "cx": round(pat["cx"], 2), "cy": round(pat["cy"], 2), "r_arc": round(pat["r_pcd"], 2),
                    "a0_deg": round(pat["start_deg"], 1), "a1_deg": round(pat["start_deg"] + step_v, 1),
                    "category": "阵列步距角",
                },
            ):
                try_constraint(
                    lambda l1=ph["rad_lines"][0], l2=ph["rad_lines"][1], sv=step_v: sys.addAngle(sv, True, l1, l2, wp, G_SKETCH),
                    is_explicit=True,
                    dim_meta={
                        "kind": "angle_step", "label": f"{pat['count']-1}×{step_v:.1f}°", "value": round(step_v, 2),
                        "cx": round(pat["cx"], 2), "cy": round(pat["cy"], 2), "r_arc": round(pat["r_pcd"], 2),
                        "a0_deg": round(pat["start_deg"], 1), "a1_deg": round(pat["start_deg"] + step_v, 1),
                        "category": "阵列步距角",
                    },
                )

    # Priority 3: Inner Slots (width, height, and offset from Datum A)
    for sl in slots_handles:
        xs = [p[0] for p in sl["pts_xy"]]
        ys = [p[1] for p in sl["pts_xy"]]
        i_bl = min(range(len(sl["pts_xy"])), key=lambda k: (sl["pts_xy"][k][1], sl["pts_xy"][k][0]))
        i_tr = max(range(len(sl["pts_xy"])), key=lambda k: (sl["pts_xy"][k][0], sl["pts_xy"][k][1]))
        sw_s = max(xs) - min(xs)
        sh_s = max(ys) - min(ys)
        # Slot width & height
        try_proj_x(sl["pts_h"][i_bl], sl["pts_h"][i_tr], sl["pts_xy"][i_bl][0], sl["pts_xy"][i_tr][0], is_explicit=True, dim_meta={
            "kind": "linear_x", "side": "top",
            "x1": round(sl["pts_xy"][i_bl][0], 2), "y1": round(sl["pts_xy"][i_bl][1], 2),
            "x2": round(sl["pts_xy"][i_tr][0], 2), "y2": round(sl["pts_xy"][i_tr][1], 2),
            "span_start": min(xs), "span_end": max(xs), "value": round(sw_s, 2), "label": f"槽宽 {sw_s:.1f}", "category": "内槽尺寸",
        })
        try_proj_y(sl["pts_h"][i_bl], sl["pts_h"][i_tr], sl["pts_xy"][i_bl][1], sl["pts_xy"][i_tr][1], is_explicit=True, dim_meta={
            "kind": "linear_y", "side": "left",
            "x1": round(sl["pts_xy"][i_bl][0], 2), "y1": round(sl["pts_xy"][i_bl][1], 2),
            "x2": round(sl["pts_xy"][i_tr][0], 2), "y2": round(sl["pts_xy"][i_tr][1], 2),
            "span_start": min(ys), "span_end": max(ys), "value": round(sh_s, 2), "label": f"槽高 {sh_s:.1f}", "category": "内槽尺寸",
        })
        # Slot anchor offset from datum
        try_proj_x(datum_pt_h, sl["pts_h"][i_bl], datum_xy[0], sl["pts_xy"][i_bl][0], is_explicit=True, dim_meta={
            "kind": "linear_x", "side": "bottom",
            "x1": round(datum_xy[0], 2), "y1": round(datum_xy[1], 2),
            "x2": round(sl["pts_xy"][i_bl][0], 2), "y2": round(sl["pts_xy"][i_bl][1], 2),
            "span_start": min(datum_xy[0], sl["pts_xy"][i_bl][0]), "span_end": max(datum_xy[0], sl["pts_xy"][i_bl][0]),
            "value": round(abs(sl["pts_xy"][i_bl][0] - datum_xy[0]), 2), "label": f"{abs(sl['pts_xy'][i_bl][0] - datum_xy[0]):.1f}", "category": "内槽定位",
        })
        try_proj_y(datum_pt_h, sl["pts_h"][i_bl], datum_xy[1], sl["pts_xy"][i_bl][1], is_explicit=True, dim_meta={
            "kind": "linear_y", "side": "left",
            "x1": round(datum_xy[0], 2), "y1": round(datum_xy[1], 2),
            "x2": round(sl["pts_xy"][i_bl][0], 2), "y2": round(sl["pts_xy"][i_bl][1], 2),
            "span_start": min(datum_xy[1], sl["pts_xy"][i_bl][1]), "span_end": max(datum_xy[1], sl["pts_xy"][i_bl][1]),
            "value": round(abs(sl["pts_xy"][i_bl][1] - datum_xy[1]), 2), "label": f"{abs(sl['pts_xy'][i_bl][1] - datum_xy[1]):.1f}", "category": "内槽定位",
        })

    # Priority 4: Bend / Weld Reference Lines
    for bh in bend_handles:
        x0, y0 = bh["p0"]
        x1, y1 = bh["p1"]
        if abs(y1 - y0) < 0.08:
            try_proj_y(datum_pt_h, bh["h0"], datum_xy[1], y0, is_explicit=True, dim_meta={
                "kind": "linear_y", "side": "right",
                "x1": round(datum_xy[0], 2), "y1": round(datum_xy[1], 2), "x2": round(x1, 2), "y2": round(y1, 2),
                "span_start": min(datum_xy[1], y0), "span_end": max(datum_xy[1], y0),
                "value": round(abs(y0 - datum_xy[1]), 2), "label": f"折弯 {abs(y0 - datum_xy[1]):.1f}", "category": "折弯基准",
            })
        elif abs(x1 - x0) < 0.08:
            try_proj_x(datum_pt_h, bh["h0"], datum_xy[0], x0, is_explicit=True, dim_meta={
                "kind": "linear_x", "side": "top",
                "x1": round(datum_xy[0], 2), "y1": round(datum_xy[1], 2), "x2": round(x0, 2), "y2": round(y0, 2),
                "span_start": min(datum_xy[0], x0), "span_end": max(datum_xy[0], x0),
                "value": round(abs(x0 - datum_xy[0]), 2), "label": f"{abs(x0 - datum_xy[0]):.1f}", "category": "参考线定位",
            })

    # Priority 5: Outer Contour Feature Steps, Chamfers & Non-Overall Edges (polygon mode)
    if not fan_ring:
        n_o = len(outer_pts_xy)
        mid_x = 0.5 * (minx + maxx)
        mid_y = 0.5 * (miny + maxy)
        # 5a. Axis-aligned edges first (clean engineering step lengths like notch width/height/ledge!)
        for i in range(n_o):
            j = (i + 1) % n_o
            x0, y0 = outer_pts_xy[i]
            x1, y1 = outer_pts_xy[j]
            if abs(y1 - y0) < 0.08 and abs(x1 - x0) < w_all - 0.1:
                side = "top" if y0 >= mid_y else "bottom"
                try_proj_x(outer_pts_h[i], outer_pts_h[j], x0, x1, is_explicit=True, dim_meta={
                    "kind": "linear_x", "side": side,
                    "x1": round(x0, 2), "y1": round(y0, 2), "x2": round(x1, 2), "y2": round(y1, 2),
                    "span_start": min(x0, x1), "span_end": max(x0, x1),
                    "value": round(abs(x1 - x0), 2), "label": f"{abs(x1 - x0):.1f}", "category": "外廓边长",
                })
            elif abs(x1 - x0) < 0.08 and abs(y1 - y0) < h_all - 0.1:
                side = "right" if x0 >= mid_x else "left"
                try_proj_y(outer_pts_h[i], outer_pts_h[j], y0, y1, is_explicit=True, dim_meta={
                    "kind": "linear_y", "side": side,
                    "x1": round(x0, 2), "y1": round(y0, 2), "x2": round(x1, 2), "y2": round(y1, 2),
                    "span_start": min(y0, y1), "span_end": max(y0, y1),
                    "value": round(abs(y1 - y0), 2), "label": f"{abs(y1 - y0):.1f}", "category": "外廓边长",
                })

        # 5b. Slanted / chamfered edges (dx & dy projections so every chamfer/bevel is uniquely locked!)
        for i in range(n_o):
            j = (i + 1) % n_o
            x0, y0 = outer_pts_xy[i]
            x1, y1 = outer_pts_xy[j]
            if abs(x1 - x0) >= 0.08 and abs(y1 - y0) >= 0.08:
                sx = "top" if 0.5 * (y0 + y1) >= mid_y else "bottom"
                sy = "right" if 0.5 * (x0 + x1) >= mid_x else "left"
                try_proj_x(outer_pts_h[i], outer_pts_h[j], x0, x1, is_explicit=True, dim_meta={
                    "kind": "linear_x", "side": sx,
                    "x1": round(x0, 2), "y1": round(y0, 2), "x2": round(x1, 2), "y2": round(y1, 2),
                    "span_start": min(x0, x1), "span_end": max(x0, x1),
                    "value": round(abs(x1 - x0), 2), "label": f"{abs(x1 - x0):.1f}", "category": "倒角/斜边",
                })
                try_proj_y(outer_pts_h[i], outer_pts_h[j], y0, y1, is_explicit=True, dim_meta={
                    "kind": "linear_y", "side": sy,
                    "x1": round(x0, 2), "y1": round(y0, 2), "x2": round(x1, 2), "y2": round(y1, 2),
                    "span_start": min(y0, y1), "span_end": max(y0, y1),
                    "value": round(abs(y1 - y0), 2), "label": f"{abs(y1 - y0):.1f}", "category": "倒角/斜边",
                })

    # Priority 6: Remaining Individual (non-PCD) Hole Centers from Datum A
    for idx in non_pcd_idxs:
        h = hole_handles[idx]["info"]
        hpt = hole_handles[idx]["pt_h"]
        side_x = "top" if h["cy"] > 0.5 * (miny + maxy) else "bottom"
        side_y = "right" if h["cx"] > 0.5 * (minx + maxx) else "left"
        try_proj_x(datum_pt_h, hpt, datum_xy[0], h["cx"], is_explicit=True, dim_meta={
            "kind": "linear_x", "side": side_x,
            "x1": round(datum_xy[0], 2), "y1": round(datum_xy[1], 2), "x2": round(h["cx"], 2), "y2": round(h["cy"], 2),
            "span_start": min(datum_xy[0], h["cx"]), "span_end": max(datum_xy[0], h["cx"]),
            "value": round(abs(h["cx"] - datum_xy[0]), 2), "label": f"{abs(h['cx'] - datum_xy[0]):.1f}", "category": "孔位基准",
        })
        try_proj_y(datum_pt_h, hpt, datum_xy[1], h["cy"], is_explicit=True, dim_meta={
            "kind": "linear_y", "side": side_y,
            "x1": round(datum_xy[0], 2), "y1": round(datum_xy[1], 2), "x2": round(h["cx"], 2), "y2": round(h["cy"], 2),
            "span_start": min(datum_xy[1], h["cy"]), "span_end": max(datum_xy[1], h["cy"]),
            "value": round(abs(h["cy"] - datum_xy[1]), 2), "label": f"{abs(h['cy'] - datum_xy[1]):.1f}", "category": "孔位基准",
        })

    # Priority 7 (Guaranteed Completeness Fallback): Baseline X/Y from Datum A for ANY remaining free point!
    if state["dof"] > 0:
        all_check_pts = [(outer_pts_h[i], outer_pts_xy[i], "轮廓补全") for i in range(len(outer_pts_xy))]
        for sl in slots_handles:
            for k in range(len(sl["pts_xy"])):
                all_check_pts.append((sl["pts_h"][k], sl["pts_xy"][k], "内槽补全"))
        for hh in hole_handles:
            all_check_pts.append((hh["pt_h"], (hh["info"]["cx"], hh["info"]["cy"]), "孔心补全"))
        for bh in bend_handles:
            all_check_pts.append((bh["h0"], bh["p0"], "折弯线补全"))
            all_check_pts.append((bh["h1"], bh["p1"], "折弯线补全"))

        for pt_h, (px, py), cat in all_check_pts:
            if state["dof"] <= 0:
                break
            if pt_h == datum_pt_h:
                continue
            sx = "top" if py >= 0.5 * (miny + maxy) else "bottom"
            sy = "right" if px >= 0.5 * (minx + maxx) else "left"
            try_proj_x(datum_pt_h, pt_h, datum_xy[0], px, is_explicit=True, dim_meta={
                "kind": "linear_x", "side": sx,
                "x1": round(datum_xy[0], 2), "y1": round(datum_xy[1], 2), "x2": round(px, 2), "y2": round(py, 2),
                "span_start": min(datum_xy[0], px), "span_end": max(datum_xy[0], px),
                "value": round(abs(px - datum_xy[0]), 2), "label": f"{abs(px - datum_xy[0]):.1f}", "category": cat,
            })
            if state["dof"] <= 0:
                break
            try_proj_y(datum_pt_h, pt_h, datum_xy[1], py, is_explicit=True, dim_meta={
                "kind": "linear_y", "side": sy,
                "x1": round(datum_xy[0], 2), "y1": round(datum_xy[1], 2), "x2": round(px, 2), "y2": round(py, 2),
                "span_start": min(datum_xy[1], py), "span_end": max(datum_xy[1], py),
                "value": round(abs(py - datum_xy[1]), 2), "label": f"{abs(py - datum_xy[1]):.1f}", "category": cat,
            })

    final_dof = int(state["dof"])

    # ==================== STEP C: LIVE PERTURBATION RECONSTRUCTION PROOF ====================
    reconstruct_max_err = None
    perturbation_verified = False
    if final_dof == 0:
        # Collect all free Group 2 parameter handles (excluding dragged datum point parameters)
        dragged_param_hs = set()
        for dph in dragged_pts:
            dragged_param_hs.add(sys.getEntityParam(dph, 0))
            dragged_param_hs.add(sys.getEntityParam(dph, 1))

        free_params = []
        for p_h in range(1, sys.ParamHandle + 1):
            try:
                p_obj = sys.getParam(p_h)
            except Exception:
                continue
            if p_obj.group == G_SKETCH and p_h not in dragged_param_hs:
                free_params.append((p_h, float(p_obj.val)))

        # Apply deterministic ±0.35 mm noise to every free variable and solve back using ONLY kept constraints!
        rng = np.random.default_rng(42)
        for p_h, orig_v in free_params:
            p_obj = sys.getParam(p_h)
            p_obj.val = orig_v + float(rng.uniform(-0.35, 0.35))
            sys.addParam(p_obj, True)

        rc_pf = sys.solve(G_SKETCH)
        if rc_pf == 0 and free_params:
            errs = [abs(float(sys.getParam(p_h).val) - orig_v) for p_h, orig_v in free_params]
            reconstruct_max_err = round(float(max(errs)), 6)
            perturbation_verified = reconstruct_max_err < 1e-3

        # Restore exact original values
        for p_h, orig_v in free_params:
            p_obj = sys.getParam(p_h)
            p_obj.val = orig_v
            sys.addParam(p_obj, True)

    # ==================== STEP D: GB/T 4458.4 NON-OVERLAPPING TIER PACKING ====================
    for side in ("bottom", "top"):
        _pack_interval_tiers([d for d in explicit_dims if d["kind"] == "linear_x" and d.get("side") == side])
    for side in ("left", "right"):
        _pack_interval_tiers([d for d in explicit_dims if d["kind"] == "linear_y" and d.get("side") == side])

    # Assign clean sequence IDs
    for idx, d in enumerate(explicit_dims, start=1):
        d["id"] = idx

    return {
        "solver": "SolveSpace C++ (py-slvs)",
        "is_fully_constrained": final_dof == 0,
        "initial_dof": initial_dof,
        "dof_after_implicit": dof_after_implicit,
        "final_dof": final_dof,
        "implicit_count": len(implicit_log),
        "explicit_dim_count": len(explicit_dims),
        "rejected_redundant_count": rejected_redundant,
        "perturbation_verified": perturbation_verified,
        "reconstruct_max_err_mm": reconstruct_max_err,
        "is_fan_ring_arcs": bool(fan_ring is not None),
        "pcd_count": len(pcd_patterns),
        "datum": {
            "x": round(datum_xy[0], 2),
            "y": round(datum_xy[1], 2),
            "label": datum_label,
        },
        "implicit_summary": implicit_log[:24],
        "dimensions": explicit_dims,
    }
