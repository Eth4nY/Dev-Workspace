import math
import networkx as nx


# Simulated aerospace standard & historical document snippets (local RAG corpus)
AEROSPACE_STANDARDS = [
    {
        "doc_id": "GJB 2505A-2018",
        "title": "航空航天用钛及钛合金板材、带材规范",
        "tags": ["TC4", "TA15", "钛合金", "涂覆", "热成形", "下料"],
        "clause": "第 4.6 条 / 车间热加工细则",
        "content": "TC4/TA15 钛合金激光下料必须使用纯度 ≥99.99% 高纯氩气保护，严禁氧气切割以防形成 α 脆层；热成形/热校形温度 700–750℃ 前必须涂覆 K-3 高温抗氧化涂料（湿膜 0.08–0.12mm，定额约 180 g/m²），防止表面吸氧脆化。"
    },
    {
        "doc_id": "GJB 1952A-2019",
        "title": "航空用高温合金冷轧薄板规范",
        "tags": ["GH4169", "GH3030", "高温合金", "卷筒", "固溶", "焊接"],
        "clause": "第 5.3 条 / 热处理与成形控制",
        "content": "GH4169 加工硬化率高，卷圆或大变形后需在 960–980℃ 执行真空固溶退火消除残余应力；严禁使用碳钢工具直接敲击或修磨，防止表面渗铁引发高温晶间腐蚀。"
    },
    {
        "doc_id": "HB/Z 5094-2016",
        "title": "航空金属零件化学除油与表面清洗工艺",
        "tags": ["除油", "清洗", "TC4", "GH4169", "ZL101A", "表面积"],
        "clause": "第 3.2 条 / 槽液与定额要求",
        "content": "钛合金及高温合金严禁使用含氯离子或硅酸盐除油剂，按零件全表面积约 120 g/m² 核算无硅碱性除油剂消耗；清洗后水膜连续保持 30s 不破裂方为合格。"
    },
    {
        "doc_id": "HB 5435-2015",
        "title": "航空钣金件通用制造与检验技术条件",
        "tags": ["量具", "千分尺", "卡尺", "通止规", "尖角", "去毛刺", "探伤"],
        "clause": "第 6.1 条 / 检验量具选型与去毛刺规范",
        "content": "板厚检测优先选用 0.01mm 分度外径/壁厚千分尺（0–25mm）；外形长度 L≤150mm 选用 0–150mm 数显卡尺，150<L≤300mm 升级为 0–300mm 数显卡尺，L>300mm 选用 0–500mm 游标卡尺或三坐标；孔径 ≤12mm 须配光面通止规逐孔检验；外轮廓尖角（<110°）与内直角槽必须钳工倒钝 R0.2–R0.4 消除应力集中。"
    },
    {
        "doc_id": "GJB 2896A-2017",
        "title": "航空铝合金压铸件与壳体验收及探伤规范",
        "tags": ["ZL101A", "2A12", "压铸", "加强肋", "X光", "荧光"],
        "clause": "第 4.4 条 / 压铸壳体检验与防错",
        "content": "ZL101A 压铸薄壁加强肋壳体需重点对内腔加强肋交角及凸台根部执行 X 射线/荧光渗透探伤，排查缩松、气孔与热裂纹，壁厚处采用球头壁厚千分尺（0–25mm）抽检。"
    }
]


def build_sheet_metal_kg() -> nx.DiGraph:
    """Builds a real, queryable NetworkX aerospace sheet-metal Knowledge Graph."""
    G = nx.DiGraph()

    # 1. Material Nodes
    materials = [
        ("MAT:TC4", {"label": "TC4 钛合金", "type": "material", "density": 4.43, "need_coating": True, "need_hot_form": True, "std": "GJB 2505A-2018"}),
        ("MAT:GH4169", {"label": "GH4169 高温合金", "type": "material", "density": 8.24, "need_coating": False, "need_anneal": True, "std": "GJB 1952A-2019"}),
        ("MAT:1Cr18Ni9Ti", {"label": "1Cr18Ni9Ti 不锈钢", "type": "material", "density": 7.93, "need_coating": False, "std": "HB 5435-2015"}),
        ("MAT:ZL101A", {"label": "ZL101A 铸造铝合金", "type": "material", "density": 2.68, "need_coating": False, "is_cast": True, "std": "GJB 2896A-2017"}),
    ]
    G.add_nodes_from(materials)

    # 2. Geometric Feature Nodes
    features = [
        ("FEAT:FLAT_CONTOUR", {"label": "平面外轮廓与内孔", "type": "feature"}),
        ("FEAT:SHARP_CORNER", {"label": "尖角/内直角槽 (<110°)", "type": "feature"}),
        ("FEAT:SMALL_HOLES", {"label": "小孔群 (Φ≤12mm)", "type": "feature"}),
        ("FEAT:BEND_FLANGE", {"label": "折弯加强边", "type": "feature"}),
        ("FEAT:FAN_RING", {"label": "非矩形锥形扇环展开", "type": "feature"}),
        ("FEAT:ROLLED_CYL", {"label": "三维卷筒薄壁壳", "type": "feature"}),
        ("FEAT:DIECAST_RIB", {"label": "三维压铸加强肋腔体", "type": "feature"}),
    ]
    G.add_nodes_from(features)

    # 3. Process Operation Nodes
    ops = [
        ("OP:LASER_CUT", {"label": "激光下料", "type": "operation", "stage": "laser", "center": "钣金下料工段", "equip": "3kW 光纤激光切割机 (EQ-LS-03)"}),
        ("OP:DEBURR", {"label": "钳工修整与去毛刺", "type": "operation", "stage": "deburr", "center": "钣金钳工班", "equip": "专用非铁钳工台 / 气动微打磨机"}),
        ("OP:DEGREASE", {"label": "化学除油清洗", "type": "operation", "stage": "coat", "center": "表面处理车间", "equip": "超声波无硅碱洗槽 (EQ-QX-02)"}),
        ("OP:COAT_ANTIOX", {"label": "涂高温抗氧化涂料", "type": "operation", "stage": "coat", "center": "涂覆工位", "equip": "防爆无气喷涂柜 (EQ-PT-01)"}),
        ("OP:HOT_FORM", {"label": "热成形与热校形", "type": "operation", "stage": "form", "center": "热成形工段", "equip": "200T 热成形液压机 (EQ-RC-04)"}),
        ("OP:CONE_ROLL", {"label": "三辊锥面滚弯与纵缝焊", "type": "operation", "stage": "form", "center": "锥筒成形与焊接工段", "equip": "数控三辊锥面卷板机 / 自动 TIG 焊机"}),
        ("OP:ROLL_WELD", {"label": "四辊卷圆与纵缝氩弧焊", "type": "operation", "stage": "form", "center": "筒体成形与焊接工段", "equip": "数控四辊卷板机 / 自动 TIG 纵缝焊机"}),
        ("OP:VAC_ANNEAL", {"label": "真空固溶退火与胀形校圆", "type": "operation", "stage": "form", "center": "热处理与精整车间", "equip": "立式真空炉 / 300T 机械胀形机"}),
        ("OP:DIECAST_TRIM", {"label": "压铸毛坯切边与CNC精铣", "type": "operation", "stage": "laser", "center": "压铸精整与机加车间", "equip": "液压切边机 / 立式五轴加工中心"}),
        ("OP:NDT_FLUOR", {"label": "荧光渗透/X光无损探伤", "type": "operation", "stage": "inspect", "center": "无损检测中心", "equip": "自动荧光渗透线 / X射线探伤室"}),
        ("OP:FINAL_INSPECT", {"label": "最终全尺寸检验与包装入库", "type": "operation", "stage": "inspect", "center": "计量与理化中心", "equip": "三坐标测量机 (EQ-CMM-02)"}),
    ]
    G.add_nodes_from(ops)

    # 4. Tool / Gauge / Risk Nodes
    tools_risks = [
        ("GAUGE:MICROMETER_25", {"label": "0–25mm 外径/壁厚千分尺 (0.01mm)", "type": "gauge"}),
        ("GAUGE:CALIPER_150", {"label": "0–150mm 数显卡尺 (0.01mm)", "type": "gauge"}),
        ("GAUGE:CALIPER_300", {"label": "0–300mm 数显卡尺 (0.01mm)", "type": "gauge"}),
        ("GAUGE:CALIPER_500", {"label": "0–500mm 游标卡尺 (0.02mm)", "type": "gauge"}),
        ("GAUGE:PLUG_GAUGE", {"label": "光面孔用通止规 (H8级)", "type": "gauge"}),
        ("GAUGE:CMM", {"label": "三坐标测量机 (1.8+L/350 μm)", "type": "gauge"}),
        ("RISK:TI_FIRE", {"label": "钛屑燃爆与吸氧脆层风险", "type": "risk"}),
        ("RISK:IRON_CONTAM", {"label": "碳钢工具渗铁腐蚀风险", "type": "risk"}),
        ("RISK:HOT_BURN", {"label": "高温模面烫伤与回弹超差风险", "type": "risk"}),
        ("RISK:SHARP_CRACK", {"label": "尖角/内直角应力集中开裂与划伤风险", "type": "risk"}),
        ("RISK:CAST_PORE", {"label": "压铸加强肋根部缩松气孔与热裂风险", "type": "risk"}),
    ]
    G.add_nodes_from(tools_risks)

    # 5. Semantic Relations (Edges)
    edges = [
        ("MAT:TC4", "OP:COAT_ANTIOX", "需前置工序"),
        ("MAT:TC4", "OP:HOT_FORM", "推荐成形"),
        ("MAT:TC4", "RISK:TI_FIRE", "固有风险"),
        ("MAT:GH4169", "OP:VAC_ANNEAL", "需消除应力"),
        ("MAT:GH4169", "RISK:IRON_CONTAM", "禁用碳钢污染"),
        ("MAT:ZL101A", "OP:DIECAST_TRIM", "成形路线"),
        ("MAT:ZL101A", "OP:NDT_FLUOR", "强制探伤"),
        ("MAT:ZL101A", "RISK:CAST_PORE", "固有风险"),

        ("FEAT:FLAT_CONTOUR", "OP:LASER_CUT", "首选下料"),
        ("FEAT:SHARP_CORNER", "OP:DEBURR", "触发修整"),
        ("FEAT:SHARP_CORNER", "RISK:SHARP_CRACK", "引发风险"),
        ("FEAT:SMALL_HOLES", "GAUGE:PLUG_GAUGE", "需配量具"),
        ("FEAT:BEND_FLANGE", "OP:HOT_FORM", "需校形"),
        ("FEAT:FAN_RING", "OP:CONE_ROLL", "核心滚弯"),
        ("FEAT:ROLLED_CYL", "OP:ROLL_WELD", "核心成形"),
        ("FEAT:ROLLED_CYL", "OP:VAC_ANNEAL", "需精校圆"),
        ("FEAT:DIECAST_RIB", "OP:DIECAST_TRIM", "核心加工"),
        ("FEAT:DIECAST_RIB", "OP:NDT_FLUOR", "强制无损"),

        ("OP:LASER_CUT", "OP:DEBURR", "后序"),
        ("OP:DEBURR", "OP:DEGREASE", "后序"),
        ("OP:DEGREASE", "OP:COAT_ANTIOX", "后序"),
        ("OP:COAT_ANTIOX", "OP:HOT_FORM", "后序"),
        ("OP:HOT_FORM", "RISK:HOT_BURN", "操作风险"),
        ("OP:HOT_FORM", "OP:FINAL_INSPECT", "后序"),
        ("OP:CONE_ROLL", "OP:VAC_ANNEAL", "后序"),
        ("OP:ROLL_WELD", "OP:VAC_ANNEAL", "后序"),
        ("OP:VAC_ANNEAL", "OP:NDT_FLUOR", "后序"),
        ("OP:NDT_FLUOR", "OP:FINAL_INSPECT", "后序"),
        ("OP:FINAL_INSPECT", "GAUGE:CMM", "使用量具"),
        ("OP:FINAL_INSPECT", "GAUGE:MICROMETER_25", "板厚必检"),
    ]
    for u, v, rel in edges:
        G.add_edge(u, v, relation=rel)
    return G


def export_kg_visualization_data(G: nx.DiGraph, highlighted_nodes=None):
    """Returns clean node/edge JSON with deterministic layered coordinates for interactive frontend KG canvas."""
    highlighted = set(highlighted_nodes or [])
    type_order = {"material": 0, "feature": 1, "operation": 2, "gauge": 3, "risk": 4}
    grouped = {k: [] for k in type_order}
    for n, attrs in G.nodes(data=True):
        grouped[attrs.get("type", "operation")].append((n, attrs))

    nodes_out = []
    for t_name, col_idx in type_order.items():
        items = grouped[t_name]
        cnt = max(len(items), 1)
        for i, (nid, attrs) in enumerate(items):
            nodes_out.append({
                "id": nid,
                "label": attrs.get("label", nid),
                "type": t_name,
                "x_norm": round((col_idx + 0.5) / 5.0, 3),
                "y_norm": round((i + 0.5) / cnt, 3),
                "active": nid in highlighted,
            })

    edges_out = []
    for u, v, d in G.edges(data=True):
        edges_out.append({
            "source": u,
            "target": v,
            "relation": d.get("relation", ""),
            "active": (u in highlighted and v in highlighted),
        })
    return {"nodes": nodes_out, "edges": edges_out}


def search_standards(keywords: list):
    """Lightweight keyword-scored local RAG over aerospace standards."""
    scored = []
    kw_upper = [str(k).upper() for k in keywords if k]
    for doc in AEROSPACE_STANDARDS:
        blob = (doc["title"] + " " + " ".join(doc["tags"]) + " " + doc["content"]).upper()
        score = sum(2 if k in [t.upper() for t in doc["tags"]] else (1 if k in blob else 0) for k in kw_upper)
        if score > 0:
            scored.append((score, doc))
    scored.sort(key=lambda x: -x[0])
    return [d for _, d in scored[:4]]


def select_gauges_from_cad(parsed: dict, force_small_caliper_bug: bool = False):
    """
    Infers EXACT micrometer, caliper, and plug-gauge specifications directly from real parsed CAD dimensions!
    `force_small_caliper_bug` can optionally simulate an initial range-overflow error for the Agent Audit-Repair demo.
    """
    m = parsed["metrics"]
    t = parsed["thickness_mm"]
    max_span = max(m.get("bbox_w_mm", 0), m.get("bbox_h_mm", 0), m.get("bbox_z_mm", 0))
    gauges = []

    # 1. Exact Micrometer selection based on parsed thickness!
    if t <= 25.0:
        mic_spec = "0–25 mm 外径/壁厚千分尺（分度值 0.01 mm）"
        mic_code = "LJ-QFC-025"
        mic_reason = f"实测板厚/壁厚 δ={t:.2f} mm ∈ [0, 25] mm，按 HB 5435 配 0–25mm 千分尺"
    else:
        mic_spec = "25–50 mm 外径千分尺（分度值 0.01 mm）"
        mic_code = "LJ-QFC-050"
        mic_reason = f"实测厚度 {t:.2f} mm > 25 mm，升级 25–50mm 千分尺"
    gauges.append({"type": "千分尺", "spec": mic_spec, "code": mic_code, "max_range_mm": 25.0 if t <= 25 else 50.0, "reason": mic_reason, "kg_node": "GAUGE:MICROMETER_25"})

    # 2. Exact Caliper selection based on parsed outer envelope!
    if force_small_caliper_bug:
        cal_spec, cal_code, cal_max, cal_node = "0–150 mm 数显卡尺（分度 0.01 mm）", "LJ-KC-150", 150.0, "GAUGE:CALIPER_150"
        cal_reason = "初稿默认模板匹配 0–150mm 数显卡尺"
    elif max_span <= 145.0:
        cal_spec, cal_code, cal_max, cal_node = "0–150 mm 数显卡尺（分度 0.01 mm）", "LJ-KC-150", 150.0, "GAUGE:CALIPER_150"
        cal_reason = f"最大外形尺寸 {max_span:.1f} mm ≤ 145 mm，选用 0–150mm 数显卡尺"
    elif max_span <= 290.0:
        cal_spec, cal_code, cal_max, cal_node = "0–300 mm 数显卡尺（分度 0.01 mm）", "LJ-KC-300", 300.0, "GAUGE:CALIPER_300"
        cal_reason = f"最大外形尺寸 {max_span:.1f} mm ∈ (145, 290] mm，按 HB 5435 升级 0–300mm 数显卡尺"
    elif max_span <= 490.0:
        cal_spec, cal_code, cal_max, cal_node = "0–500 mm 游标卡尺（分度 0.02 mm）", "LJ-KC-500", 500.0, "GAUGE:CALIPER_500"
        cal_reason = f"最大展开/外廓尺寸 {max_span:.1f} mm ∈ (290, 490] mm，选用 0–500mm 长量程卡尺"
    else:
        cal_spec, cal_code, cal_max, cal_node = "0–1000 mm 长量程游标卡尺（分度 0.02 mm）", "LJ-KC-1000", 1000.0, "GAUGE:CALIPER_500"
        cal_reason = f"最大展开/外廓尺寸 {max_span:.1f} mm > 490 mm，升级 0–1000mm 长量程卡尺并配三坐标复检"
    gauges.append({"type": "游标/数显卡尺", "spec": cal_spec, "code": cal_code, "max_range_mm": cal_max, "reason": cal_reason, "kg_node": cal_node})

    # 3. Plug gauges for real extracted small holes
    small_holes = [h for h in parsed["features"].get("circle_holes", []) if h.get("is_small")]
    if small_holes:
        dias = sorted(set(round(h["diameter_mm"], 1) for h in small_holes))
        dia_txt = " / ".join(f"Φ{d}" for d in dias[:3])
        gauges.append({
            "type": "孔用通止规", "spec": f"{dia_txt} 光面通止规（H8 级）", "code": f"LJ-TG-{int(dias[0]*10):03d}",
            "max_range_mm": max(dias), "reason": f"图纸实测含 {len(small_holes)} 个小孔 ({dia_txt})，需配专用通止规逐孔检验",
            "kg_node": "GAUGE:PLUG_GAUGE"
        })

    # 4. CMM for complex features or 3D parts
    gauges.append({
        "type": "精密三坐标", "spec": "桥式三坐标测量机（空间精度 1.8+L/350 μm）", "code": "EQ-CMM-02",
        "max_range_mm": 1200.0, "reason": "用于最终气泡全尺寸及形位公差/轮廓度复验", "kg_node": "GAUGE:CMM"
    })
    return gauges


def infer_process_spec(parsed: dict, nest_result: dict, extra_directives: dict = None):
    """
    Combines real NetworkX KG traversal + real CAD parsed metrics (surface area, volume, corners, holes, bends) +
    local aerospace standard RAG + dynamic agent directives to generate a complete Book-Style Process Specification!
    """
    extra = extra_directives or {}
    G = build_sheet_metal_kg()
    mat = parsed["material"]
    m = parsed["metrics"]
    f = parsed["features"]
    t = parsed["thickness_mm"]
    surf_m2 = m["total_surface_area_m2"]
    cut_m = m["total_cut_perimeter_mm"] / 1000.0

    active_nodes = set()
    mat_node = f"MAT:{mat}" if f"MAT:{mat}" in G else "MAT:TC4"
    active_nodes.add(mat_node)

    # Identify active feature nodes from parsed CAD
    is_cyl = bool(f.get("is_cylinder"))
    is_cast = bool(f.get("is_cast"))
    is_fan_ring = bool(f.get("is_fan_ring"))
    has_bend = bool(f.get("has_bend")) and not is_cyl
    has_small_holes = any(h.get("is_small") for h in f.get("circle_holes", []))
    has_sharp = f.get("sharp_corner_count", 0) > 0

    if parsed["mode"] == "2d":
        active_nodes.add("FEAT:FLAT_CONTOUR")
    if has_sharp:
        active_nodes.add("FEAT:SHARP_CORNER")
    if has_small_holes:
        active_nodes.add("FEAT:SMALL_HOLES")
    if has_bend:
        active_nodes.add("FEAT:BEND_FLANGE")
    if is_fan_ring:
        active_nodes.add("FEAT:FAN_RING")
    if is_cyl:
        active_nodes.add("FEAT:ROLLED_CYL")
    if is_cast:
        active_nodes.add("FEAT:DIECAST_RIB")

    gauges = select_gauges_from_cad(parsed, force_small_caliper_bug=bool(extra.get("simulate_caliper_bug")))
    for g in gauges:
        active_nodes.add(g["kg_node"])

    # Surface-area-driven auxiliary material quotas (REAL calculation from parsed CAD!)
    degrease_g = round(max(surf_m2 * 120.0, 4.0), 1)
    coating_g = round(max(surf_m2 * 180.0, 6.0), 1)
    argon_m3 = round(max(cut_m * 0.28, 0.12), 2)
    cut_min = round(max(cut_m / 2.6 + 0.8, 1.2), 1)

    mic_txt = gauges[0]["spec"]
    cal_txt = gauges[1]["spec"]
    plug_txt = next((g["spec"] for g in gauges if g["type"] == "孔用通止规"), "专用孔径样板")

    # Build operation sequence dynamically from KG + geometry + user/agent directives
    operations = []
    op_no = 5

    def add_op(kg_id, name, stage, center, equip, tools_str, aux_str, prep, steps, risks, std_ref, maturity="computed", sub_note=""):
        nonlocal op_no
        if kg_id in G:
            active_nodes.add(kg_id)
        operations.append({
            "op_no": f"{op_no:02d}",
            "kg_id": kg_id,
            "name": name,
            "stage": stage,
            "center": center,
            "equip": equip,
            "tools": tools_str,
            "aux": aux_str,
            "prep": prep,
            "steps": steps,
            "risks": risks,
            "std_ref": std_ref,
            "maturity": maturity,
            "maturity_label": "原型替代示意·后续补足" if maturity == "prototype_sub" else "已实算渲染",
            "sub_note": sub_note,
        })
        op_no += 5

    if is_cast:
        add_op(
            "OP:DIECAST_TRIM", "压铸毛坯切边与基准面 CNC 精铣", "laser", "压铸精整与机加车间",
            "液压切边机 / 立式加工中心", f"专用铣削夹具 · {cal_txt} · {mic_txt}", "乳化切削液 45 mL/件",
            [f"核对 {mat} 压铸毛坯炉批号与浇冒口位置，确认外形包络 {m['bbox_x_mm']:.1f}×{m['bbox_y_mm']:.1f}×{m['bbox_z_mm']:.1f} mm 完整。",
             f"准备计量有效期内的 {mic_txt} 与 {cal_txt}，检查立铣刀刃口无崩刃。"],
            ["切边模去除分型面飞边与浇冒口，留精修余量 0.3 mm。",
             "以底面及四角安装凸台定位，精铣安装端面及加强肋顶面至图纸总高。",
             f"人工使用 {mic_txt} 抽检壳体壁厚 δ={t:.1f} mm，使用 {cal_txt} 复核长宽外形尺寸。"],
            ["铝镁压铸切屑与粉尘遇明火易燃爆，禁止使用压缩空气猛吹工位，须湿式收集。",
             "装夹薄壁腔体时严禁夹紧力过大导致壳体弹塑性变形。"],
            "GJB 2896A-2017 第 4.4 条"
        )
        add_op(
            "OP:DEBURR", "钳工清根去毛刺与内腔修整", "deburr", "精整钳工班",
            "气动微打磨机 / 钳工台", f"硬质合金旋转锉 · R0.3 倒角刀 · {cal_txt}", "无水乙醇 10 mL/件",
            [f"根据图纸解析检出的 {f['sharp_corner_count']} 条高二面角棱边定位加强肋交角与凸台毛刺区。"],
            ["均匀去除分型面与凸台边缘飞刺，所有尖锐棱边倒钝 R0.2–R0.4。",
             "重点清理内腔十字加强肋根部毛刺与残留铸砂，目视检查无冷隔拉伤。"],
            ["打磨作业必须佩戴护目镜与防尘口罩，严禁过磨损伤加强肋根部圆角引发疲劳裂纹。"],
            "HB 5435-2015 第 6.1 条"
        )
    else:
        # 2D sheet-metal OR 3D rolled cylinder starts with laser blank cutting!
        gas_name = "高纯氩气 (≥99.99%)" if mat in ("TC4", "TA15") else "高纯氮气 (≥99.95%)"
        add_op(
            "OP:LASER_CUT", "激光下料（展开毛料精切）", "laser", "钣金下料工段",
            "3kW 光纤激光切割机 (EQ-LS-03)", f"真空吸附夹具 · {cal_txt} · {mic_txt}",
            f"{gas_name} {argon_m3} m³/件",
            [f"核对 {mat} 板材炉批号，使用 {mic_txt} 实测板厚 δ={t:.2f} mm 符合要求。",
             f"按排料方案（{nest_result['sheet_w_mm']:.0f}×{nest_result['sheet_h_mm']:.0f} mm，单板排 {nest_result['placed_count']} 件，{nest_result['rolling_note']}）装夹板料。",
             f"调入切割路径（总切长 {m['total_cut_perimeter_mm']:.1f} mm，预估单件工时 {cut_min} min），检查 {gas_name} 压力 0.9 MPa。"],
            [f"执行激光下料切出外轮廓（包络 {m['bbox_w_mm']:.1f}×{m['bbox_h_mm']:.1f} mm）" + (f"及 {f['circle_hole_count']} 个圆孔/{f['slot_cutout_count']} 个内槽。" if f['circle_hole_count'] or f['slot_cutout_count'] else "。"),
             f"人工使用 {cal_txt} 复核外轮廓总长、总宽，目视切口光洁无挂渣过烧。"],
            ["严禁直视激光束，排风除尘系统须先于激光器开启。",
             f"{'钛合金严禁使用氧气切割，防止切口增氧形成脆性 α 层引发后续折弯开裂。' if mat in ('TC4', 'TA15') else '严防高能熔渣反溅烧伤板材表面。'}"],
            "GJB 2505A-2018 / HB 5435-2015"
        )
        add_op(
            "OP:DEBURR", "钳工修整、去毛刺与孔群初检", "deburr", "钣金钳工班",
            "专用非铁钳工台 / 气动修磨机", f"专用非碳钢锉刀 · 孔口倒角刀 · {plug_txt} · {cal_txt}",
            "氧化铝百洁布 / 无水乙醇 8 mL/件",
            [f"核对前序流转卡，备齐专用非铁质修磨工具（{'严禁碳钢工具接触防铁污染' if mat in ('TC4','GH4169') else '保持工具清洁'}）。",
             f"核验 {cal_txt} 与 {plug_txt} 计量标签有效。"],
            [f"针对图纸解析标记的 {f['sharp_corner_count']} 处转角/尖角及切口熔渣，均匀修磨倒钝 R0.2–R0.4。",
             (f"使用 {plug_txt} 逐孔检验全部小孔，并用 {cal_txt} 抽检孔距与边壁厚度。" if has_small_holes else f"使用 {cal_txt} 复核轮廓关键边角与切口垂直度。"),
             "无水乙醇擦净金属碎屑后转入清洗工序。"],
            [f"{'修磨钛合金易产生高温火花，严禁明火并及时湿式清理钛屑防燃爆。' if mat in ('TC4','TA15') else '严格禁止与碳钢件混用锉刀，防止表面渗铁诱发高温腐蚀。'}",
             "禁止在尖角与孔口局部过磨导致尺寸超差。"],
            "HB 5435-2015 第 6.1 条"
        )

    # Degreasing (universal, driven by REAL parsed total surface area!)
    add_op(
        "OP:DEGREASE", "化学除油污与表面清洗", "coat", "表面处理车间",
        "超声波无硅碱洗槽 (EQ-QX-02)", "防酸碱专用吊篮 · pH 试纸 · 洁净棉手套",
        f"无硅碱性除油剂 {degrease_g} g/件（按全表面积 {surf_m2:.4f} m² × 120 g/m² 核算）",
        ["检查碱洗槽液浓度、温度（60±5℃）及去离子漂洗水槽电导率合格。",
         "操作员全程佩戴耐碱防护手套与洁净棉手套，禁止徒手触摸工件表面。"],
        ["工件错位上架装入吊篮，防止平面贴合产生清洗死角，超声波除油 8 min。",
         "两级流动去离子水漂洗 3 min，人工目视检验水膜连续保持 ≥30 s 不破裂。",
         "热风 60℃ 吹干表面水分后立即转序防护。"],
        ["严禁使用含氯离子清洗剂，避免航发钛/高温合金产生应力腐蚀裂纹。",
         "槽液高温具强碱性，上下料须佩戴防飞溅护目镜与耐酸碱围裙。"],
        "HB/Z 5094-2016 第 3.2 条"
    )

    # Material / Geometry driven thermal & forming ops
    if mat in ("TC4", "TA15") and (has_bend or extra.get("force_coating")):
        add_op(
            "OP:COAT_ANTIOX", "涂覆高温抗氧化保护涂料", "coat", "涂覆工位",
            "防爆无气喷涂柜 (EQ-PT-01)", "精密喷枪 · 湿膜测厚仪 (0–500 μm)",
            f"K-3 钛合金高温抗氧化涂料 {coating_g} g/件（按全表面积 {surf_m2:.4f} m² × 180 g/m² 核算）",
            ["确认除油件表面无油污、水渍与手印，K-3 涂料机械搅拌 15 min 至均匀无沉淀。",
             "检查防爆排风系统正常运转，校准湿膜测厚仪零点。"],
            ["双面交叉均匀喷涂 K-3 抗氧化涂料，重点覆盖折弯变形线与孔口棱边。",
             "人工用湿膜测厚仪多点抽测膜厚控制在 0.08–0.12 mm，确认无流挂、针孔、漏涂。",
             "无尘区 40℃ 烘干或晾干 ≥2 h 至涂层牢固不掉粉。"],
            ["喷涂区严禁烟火与静电火花，操作员必须佩戴有机防毒呼吸器。",
             "任何微小漏涂点在 720℃ 热校形时都会生成脆性吸氧层，必须逐件人工目视复检后放行。"],
            "GJB 2505A-2018 第 4.6 条"
        )
        add_op(
            "OP:HOT_FORM", "热成形与热校形（回弹控制）", "form", "热成形工段",
            "200T 热成形液压机 (EQ-RC-04)", f"热校形专用模 · 红外测温仪 · 角度样板 · {mic_txt}",
            "高温氮化硼脱模剂 5 g/件",
            ["安装热校形模并升温至 720±10℃ 均温保温 30 min，清理模面氧化渣。",
             "校核红外测温仪及液压机保压时间（12 min）参数设定。"],
            ["将涂覆件精确定位入模，接触预热 5 min 后平稳合模完成折弯成形。",
             "720℃ 保压校形 12 min 充分释放内应力，控制卸载回弹角 ≤0.5°。",
             f"出模空冷至室温，使用角度样板检查贴合间隙 ≤0.15 mm，{mic_txt} 抽检折弯处减薄。"],
            ["模具与出炉热件处于 720℃ 高温，严禁徒手接触，必须穿戴耐高温隔热手套与面罩。",
             "低于 680℃ 易回弹超差，高于 760℃ 易导致晶粒粗化力学性能下降。"],
            "GJB 2505A-2018 第 4.6 条",
            maturity="prototype_sub",
            sub_note="当前图右侧模具间隙与回弹补偿图为参数化原型示意，后续接入 V5 规划的凹凸模自动偏置与 CadQuery 模架装配模块补足。",
        )

    if is_fan_ring:
        add_op(
            "OP:CONE_ROLL", "三辊锥面滚弯与纵缝自动氩弧焊", "form", "锥筒成形与焊接工段",
            "数控三辊锥面卷板机 / 自动 TIG 焊机", f"锥度样板 · 焊接铜衬垫夹具 · 焊缝规 · {cal_txt}",
            "高纯氩气 1.1 m³/件 · GH4169 焊丝 Φ1.2 (28 g/件)",
            ["核对扇环展开毛料弧边圆滑度与两侧径向直边坡口，丙酮擦拭对接边 25 mm 范围。",
             "安装锥形防滑导向挡轮，核查自动 TIG 焊机背面充氩保护气密性。"],
            ["三辊锥面卷板机分 3 道次渐进滚弯成锥筒，大端/小端同步配速防母线扭斜。",
             "装夹至锥筒纵缝焊接工装，背面充氩完成纵缝单面焊双面成形，焊缝余高 ≤0.3 mm。",
             f"使用锥度样板与 {cal_txt} 复检上下口直径、母线直线度及 6×Φ6.5 定位孔相对位置。"],
            ["严禁碳钢压辊直接接触 GH4169 板面防渗铁；锥面卷弯端头预弯不足易产生直边棱角。"],
            "GJB 1952A-2019 第 5.3 条",
            maturity="prototype_sub",
            sub_note="当前图右侧锥筒半剖侧视图为参数化原型示意，后续接入 V5 规划的 OpenCASCADE HLR 隐线投影与自动剖切模块补足。",
        )
        add_op(
            "OP:VAC_ANNEAL", "真空固溶退火与锥面胀形精校形", "form", "热处理与精整车间",
            "立式真空热处理炉 / 锥形胀形校形机", f"防变形烧结工装 · 锥面校形模 · {mic_txt}",
            "高纯氩气冷却介质",
            ["确认真空炉空载漏率合格，装入防变形支撑胎具防止薄壁锥筒高温塌陷。"],
            ["执行 980℃ × 30 min 真空固溶退火后快速气冷，消除滚弯与焊接加工硬化。",
             "上锥形胀形模按 0.8% 胀形率两步转角精校圆，控制轮廓度误差 ≤0.20 mm。",
             f"人工用 {mic_txt} 抽检壁厚减薄量并记录实测圆度。"],
            ["胀形率严禁超过 1.5% 避免焊缝热影响区拉裂；出炉温度须降至 80℃ 以下。"],
            "GJB 1952A-2019 第 5.3 条",
            maturity="prototype_sub",
            sub_note="当前图右侧多道次校形侧视图为参数化原型示意，后续接入 V5 规划的一步法逆向成形模块补足中间态几何。",
        )

    if is_cyl:
        add_op(
            "OP:ROLL_WELD", "四辊卷圆与纵缝自动氩弧焊", "form", "筒体成形与焊接工段",
            "数控四辊卷板机 / 自动 TIG 纵缝焊机", f"弧度样板 · 焊接铜衬垫夹具 · 焊缝规 · {cal_txt}",
            "高纯氩气 1.2 m³/件 · GH4169 焊丝 Φ1.2 (35 g/件)",
            ["核对展开毛料直边平行度与坡口洁净度，丙酮擦拭焊丝与对接边 25 mm 范围。",
             "检查自动 TIG 焊机背面充氩保护装置气密良好（露点 ≤-55℃）。"],
            [f"四辊卷板机分 3 道次渐进卷圆至目标直径 Φ{m['bbox_x_mm']:.1f} mm，端头预弯防直边。",
             "装夹至纵缝焊接卡具，背面通纯氩保护完成单面焊双面成形纵缝焊，焊缝余高 ≤0.3 mm。",
             f"人工使用焊缝规与 {cal_txt} 复核焊缝成型及筒体高度 H={m['bbox_z_mm']:.1f} mm。"],
            ["严禁碳钢压辊或手锤接触高温合金板面防渗铁污染；焊接须佩戴自动变光面罩防弧光灼伤。"],
            "GJB 1952A-2019 第 5.3 条",
            maturity="prototype_sub",
            sub_note="当前图右侧多道次滚弯半剖图为参数化原型示意，后续接入 V5 规划的 OpenCASCADE HLR 自动剖视模块补足。",
        )
        add_op(
            "OP:VAC_ANNEAL", "真空固溶退火与机械胀形精校圆", "form", "热处理与精整车间",
            "立式真空热处理炉 / 300T 机械胀形机", f"防变形烧结工装 · 胀形校圆模 · {mic_txt}",
            "高纯氩气冷却介质",
            ["确认真空炉空载漏率合格，装入防变形工装防止薄壁筒体高温塌陷。"],
            ["执行 980℃ × 30 min 真空固溶退火后快速气冷，消除卷圆与焊接加工硬化。",
             "上 300T 胀形机按 0.8% 胀形率两步转角精校圆，控制圆度误差 ≤0.12 mm。",
             f"人工用 {mic_txt} 抽检筒壁减薄量并记录实测圆度。"],
            ["胀形率严禁超过 1.5%，避免焊缝热影响区拉裂；真空炉出炉须待炉温降至 80℃ 以下。"],
            "GJB 1952A-2019 第 5.3 条",
            maturity="prototype_sub",
            sub_note="当前图右侧胀形中间态示意图为原型替代，后续接入 V5 规划的一步法逆向成形求解模块补足。",
        )

    # Optional or mandatory NDT (cast parts, cylinders, fan rings, OR requested via natural language agent directive!)
    if is_cast or is_cyl or is_fan_ring or extra.get("add_ndt"):
        ndt_reason = (
            "压铸加强肋与凸台根部强制排裂纹/缩松" if is_cast
            else ("卷筒/锥筒纵缝焊缝强制荧光/X光复验" if (is_cyl or is_fan_ring)
            else "按工艺员指令增补防裂纹无损探伤")
        )
        add_op(
            "OP:NDT_FLUOR", "荧光渗透 / 无损探伤检验", "inspect", "无损检测中心",
            "自动荧光渗透探伤线 / 暗室紫外灯", "B 型对比试块 · 紫外辐照度计",
            "航发专用荧光渗透液 15 mL/件 · 显像剂",
            [f"核对探伤标准与试块灵敏度校验记录（原因：{ndt_reason}）。",
             "确认零件表面洁净干燥无油污与残留涂料。"],
            ["浸涂/喷涂荧光渗透液并渗透保持 15 min，温水温和清洗多余渗透液并低温烘干。",
             "施加干粉显像剂 10 min，在暗室紫外灯（≥1000 μW/cm²）下逐区检查尖角、孔周与焊缝/肋根。",
             "确认无任何线性裂纹显示后彻底清洗显像剂并出具无损检验报告。"],
            ["操作员须佩戴防紫外线护目镜，严禁紫外灯直射人眼与裸露皮肤。",
             "探伤废液须专桶收集环保处置，严禁直排。"],
            "GJB 2896A-2017 / HB 5435-2015"
        )

    # Final Inspection & Packaging (always last!)
    add_op(
        "OP:FINAL_INSPECT", "最终全尺寸检验与防锈包装入库", "inspect", "计量与理化中心",
        "三坐标测量机 (EQ-CMM-02)", f"{mic_txt} · {cal_txt} · {plug_txt} · 气相防锈袋",
        "中性气相防锈袋 1 套/件 + 干燥剂",
        ["零件在 20±2℃ 恒温计量室静置 ≥2 h，核对全部前序流转签章与无损/热处理报告。",
         f"备齐并校验 {mic_txt}、{cal_txt} 及三坐标测针标定状态。"],
        [f"对照左侧图纸全部 {len(parsed['annotations'])} 处人工检查标注气泡，逐项复检外轮廓、尖角倒钝、孔径与关键位置度。",
         f"使用 {mic_txt} 复测最终壁厚/板厚 δ={t:.2f} mm，自动回填电子检验计划表。",
         "合格件打标唯一批次追溯码，单件独立装入气相防锈袋隔离防护后办理入库。"],
        ["薄壁精密航发件严禁叠压堆放或裸露磕碰，搬运须使用专用防划伤周转托盘。"],
        "HB 5435-2015 第 6.1 条"
    )

    # Highlight KG risk nodes connected to active material/features/ops
    for u, v in list(G.edges()):
        if u in active_nodes and G.nodes[v].get("type") == "risk":
            active_nodes.add(v)

    # Retrieve supporting standards via RAG
    rag_keywords = [mat, parsed["part_type"], "千分尺", "卡尺", "除油"]
    if has_sharp:
        rag_keywords.append("尖角")
    if is_cast:
        rag_keywords.append("压铸")
    if is_cyl:
        rag_keywords.append("卷筒")
    matched_stds = search_standards(rag_keywords)

    # Build Five Summary Tables
    tooling_table = []
    for g in gauges:
        tooling_table.append({
            "category": g["type"],
            "name": g["spec"],
            "code": g["code"],
            "ops": "下料 / 钳工 / 终检",
            "basis": g["reason"],
            "max_range_mm": g["max_range_mm"],
        })
    for op in operations:
        tooling_table.append({
            "category": "主加工设备",
            "name": op["equip"],
            "code": f"OP-{op['op_no']}",
            "ops": f"工序 {op['op_no']} {op['name']}",
            "basis": f"匹配 {op['center']}",
            "max_range_mm": None,
        })

    gross_ratio = 0.72 if nest_result.get("not_applicable") else max(nest_result["net_utilization_pct"] / 100.0, 0.25)
    spec_desc = (
        f"δ={t:.2f} mm（压铸件包络 {m['bbox_x_mm']:.1f}×{m['bbox_y_mm']:.1f}×{m['bbox_z_mm']:.1f} mm，按 72% 工艺出品率核算毛重）"
        if nest_result.get("not_applicable")
        else f"δ={t:.2f} mm（单件展开外框 {m['bbox_w_mm']:.1f}×{m['bbox_h_mm']:.1f} mm）"
    )
    materials_table = [{
        "grade": mat,
        "spec": spec_desc,
        "std": G.nodes[mat_node].get("std", "GJB 2505A"),
        "net_mass_g": m["mass_g"],
        "gross_mass_g": round(m["mass_g"] / gross_ratio, 1),
        "density": parsed["density_g_cm3"],
    }]

    aux_table = [
        {"name": "航发无硅碱性除油剂", "op": "化学除油清洗", "quota": f"{degrease_g} g/件", "calc_basis": f"实测全表面积 {surf_m2:.4f} m² × 120 g/m² (HB/Z 5094)"},
    ]
    if any(op["kg_id"] == "OP:COAT_ANTIOX" for op in operations):
        aux_table.append({"name": "K-3 高温抗氧化保护涂料", "op": "涂覆抗氧化涂料", "quota": f"{coating_g} g/件", "calc_basis": f"实测全表面积 {surf_m2:.4f} m² × 180 g/m² (GJB 2505A)"})
    if not is_cast:
        aux_table.append({"name": "高纯氩气/氮气辅助切割气", "op": "激光下料", "quota": f"{argon_m3} m³/件", "calc_basis": f"实测总切割周长 {m['total_cut_perimeter_mm']:.1f} mm 换算"})
    aux_table.append({"name": "中性气相防锈袋 + 干燥剂", "op": "终检包装入库", "quota": "1 套/件", "calc_basis": "单件隔离防护规范"})

    return {
        "spec_no": f"GY-410-{parsed['part_no']}",
        "part_no": parsed["part_no"],
        "part_type": parsed["part_type"],
        "material": mat,
        "thickness_mm": t,
        "gauges": gauges,
        "operations": operations,
        "tooling_table": tooling_table,
        "materials_table": materials_table,
        "aux_table": aux_table,
        "standards_cited": matched_stds,
        "kg_view": export_kg_visualization_data(G, highlighted_nodes=active_nodes),
    }


def audit_process_spec(parsed: dict, nest_result: dict, spec: dict):
    """
    Deterministic 4-stage audit engine!
    Actively catches real mismatches (e.g., caliper range < part max dimension, missing Ti coating, low nesting util)
    so the ReAct Agent can inspect errors and self-repair!
    """
    m = parsed["metrics"]
    max_span = max(m.get("bbox_w_mm", 0), m.get("bbox_h_mm", 0), m.get("bbox_z_mm", 0))
    issues = []

    # Gate 1: Caliper range check against REAL CAD dimension!
    cal = next((g for g in spec["gauges"] if "卡尺" in g["type"]), None)
    if cal and cal["max_range_mm"] < max_span:
        issues.append({
            "gate": "③ 资源量程校验",
            "severity": "ERROR",
            "code": "GAUGE_RANGE_OVERFLOW",
            "msg": f"拦截异常：初稿选配 {cal['spec']} 最大量程 {cal['max_range_mm']:.0f}mm 小于图纸实测最大外形 {max_span:.1f}mm，须升级卡尺量程！"
        })

    # Gate 2: Titanium hot-forming coating interlock
    op_ids = [op["kg_id"] for op in spec["operations"]]
    if "OP:HOT_FORM" in op_ids and parsed["material"] in ("TC4", "TA15") and "OP:COAT_ANTIOX" not in op_ids:
        issues.append({
            "gate": "② 标准合规校验",
            "severity": "ERROR",
            "code": "MISSING_TI_COATING",
            "msg": "拦截异常：TC4 热成形前缺少抗氧化涂覆工序，违反 GJB 2505A 第 4.6 条！"
        })

    # Gate 3: Nesting utilization advisory (skip for die-cast parts)
    if not nest_result.get("not_applicable") and nest_result["bbox_utilization_pct"] < 55.0 and not nest_result["allow_rotation"]:
        issues.append({
            "gate": "④ 排料经济性提示",
            "severity": "WARN",
            "code": "LOW_NEST_UTIL",
            "msg": f"提示：锁定轧制方向下外框利用率 {nest_result['bbox_utilization_pct']}% 偏低，工艺员可核查是否允许 90° 旋转提升利用率。"
        })

    passed = not any(i["severity"] == "ERROR" for i in issues)
    return {"passed": passed, "issues": issues}
