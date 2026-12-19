"""Synthetic route rules join the six validated collections by stable record IDs."""

from copy import deepcopy

from aerosheet.contracts import make_meta
from aerosheet.knowledge_db import load_seed_db, validate_knowledge_db
from aerosheet.materials import resolve_material

_FEATURES = {"P01": ("sheet_bracket",), "SYN-CYL-01": ("cylinder_ring", "flanged_cylinder")}
# Operation name -> code, center, equipment, gauges, risks, test, auxiliary.
_RULES = {
    "激光下料": ("laser_cut", "下料", "E01", "G01 G02 G03", "Q06", "SYN-01", None),
    "钳工去毛刺": ("deburr", "钳工", "E02", "G03", "Q06", "SYN-05", None),
    "化学除油清洗": ("degrease", "清洗", "E03", "", "Q05", "SYN-05", "除油剂"),
    "卷圆与纵缝 TIG 焊": ("roll_tig", "焊接", "E04 E05", "G04", "Q02 Q03", "SYN-02", "保护气"),
    "真空固溶退火校圆": ("solution", "热处理", "E06", "G04", "Q04 Q03", "SYN-03", None),
    "荧光渗透探伤": ("penetrant", "无损检测", "E07", "", "Q02", "SYN-04", "渗透剂"),
    "终检入库": ("final", "检验", "E02", "G01 G02 G03 G04", "Q03", "SYN-01", None),
    "涂防氧化涂料": ("anti_oxidation_coating", "表面", "E08", "", "Q04", "SYN-05", "防氧化涂料"),
    "热成形": ("hot_forming", "成形", "E09", "G01 G02", "Q04", "SYN-03", None),
    "终检": ("final", "检验", "E02", "G01 G02 G03", "Q01", "SYN-01", None),
}
_RULES["下料"] = _RULES["激光下料"]
_AUX = {"除油剂": "10 g", "保护气": "5 L", "渗透剂": "3 g", "防氧化涂料": "6 g"}


def build_process_graph(db_bundle=None):
    import networkx as nx

    db = load_seed_db() if db_bundle is None else db_bundle
    check = validate_knowledge_db(db)
    if not check["valid"]:
        raise ValueError(check["errors"])
    g = nx.DiGraph(revision_id=check["revision_id"])

    def node(kind, key, **attrs):
        uid = f"{kind}:{key}"
        if uid in g:
            raise ValueError(f"Duplicate graph node {uid}")
        g.add_node(uid, type=kind, **attrs)
        return uid

    def link(op, target, relation):
        if target not in g:
            raise ValueError(f"Missing graph reference {target}")
        g.add_edge(op, target, type=relation)

    for family in ("sheet_bracket", "thin_wall", "cylinder_ring", "flanged_cylinder"):
        node("feature", family)
    for record in db["materials"]:
        node("material", record["grade"], record=record)
    for record in db["equipment_tooling"]:
        kind = "gauge" if record["type"] in ("caliper", "micrometer", "bore_gauge") else "equipment"
        node(kind, record["id"], record=record)
    for kind, key in (("risk", "quality_defects"), ("standard", "standards_tests")):
        for record in db[key]:
            node(kind, record["id"], record=record)
    for name, quota in _AUX.items():
        node("auxiliary", name, record=dict(name=name, quota=quota, calc_basis="合成单件定额"))
    parts = {p["id"]: p for p in db["parts"]}
    for history in sorted(db["historical_processes"], key=lambda h: h["id"]):
        pid = history["part_id"]
        if pid not in parts or pid not in _FEATURES:
            raise ValueError("Unmapped historical part")
        previous = None
        for index, name in enumerate(history["operations"], 1):
            if name not in _RULES:
                raise ValueError(f"No resource rule for {name}")
            code, center, equip, gauges, risks, standard, aux = _RULES[name]
            no = f"{5 * index:02d}"
            op = node("operation", f"{history['id']}:{no}", name=name, code=code, center=center, op_no=no)
            if previous:
                link(previous, op, "NEXT_OPERATION")
            else:
                link(op, "material:" + parts[pid]["material"], "HAS_MATERIAL")
                for feature in _FEATURES[pid]:
                    link(op, "feature:" + feature, "REQUIRES_FEATURE")
                if parts[pid]["thickness_mm"] <= 3:
                    link(op, "feature:thin_wall", "REQUIRES_FEATURE")
            previous = op
            for kind, keys, relation in (
                ("equipment", equip, "USES_EQUIPMENT"), ("gauge", gauges, "VERIFIED_BY_GAUGE"),
                ("risk", risks, "MITIGATES_RISK"), ("standard", standard, "FOLLOWS_STANDARD"),
                ("auxiliary", aux or "", "CONSUMES_AUX"),
            ):
                for key in keys.split():
                    link(op, f"{kind}:{key}", relation)
    return g


def _route(g, grade, family, thickness):
    import networkx as nx

    if "material:" + grade not in g or "feature:" + family not in g:
        return []
    starts = set(g.predecessors("material:" + grade)) & set(g.predecessors("feature:" + family))
    sequence = nx.DiGraph()
    sequence.add_nodes_from(starts)
    sequence.add_edges_from((u, v) for u, v, rel in g.edges(data="type") if rel == "NEXT_OPERATION")
    for start in sorted(starts):
        if g.has_edge(start, "feature:thin_wall") and thickness > 3:
            continue
        reachable = sequence.subgraph({start, *nx.descendants(sequence, start)})
        return list(nx.lexicographical_topological_sort(reachable))
    return []


def _card(graph, key, active):
    def records(kind):
        return [graph.nodes[n]["record"] for n in sorted(graph[key]) if n in active
                and graph.nodes[n]["type"] == kind]

    op = graph.nodes[key]
    std, = records("standard")
    return dict(op_no=op["op_no"], code=op["code"], center=op["center"], name=op["name"],
                equip="、".join(r["spec"] for r in records("equipment")),
                tools="、".join(r["spec"] for r in records("gauge")) or "目视复核",
                aux="、".join(r["name"] for r in records("auxiliary")) or "无",
                std_ref=std["id"] + " " + std["name"],
                prep=["核对图号与版本", "核对材料及批次", "确认设备与量具状态"],
                steps=[op["name"], std["test"], "登记结果并交接"],
                risks=[r["name"] + "，" + r["inspection"] for r in records("risk")])


def plan_process_from_kg(geometry, *, material=None, part_no="SYN-CYL-01", part_name="合成筒体件",
                         revision_id="wave2b-rev-01", nesting_layout=None, hlr_projection=None,
                         db_bundle=None, run_mode="synthetic"):
    graph = build_process_graph(db_bundle)
    alloy = resolve_material(geometry.get("material") if material is None else material)
    grade = alloy["material"]
    family = geometry.get("part_family", "sheet_bracket" if "outer" in geometry else "")
    path = _route(graph, grade, family, geometry["thickness_mm"]) if alloy["known"] else []
    if alloy["known"] and not path:
        raise ValueError("No qualified synthetic route for this material and geometry")
    active = set(path)
    for op in path:
        active.update(n for n in graph[op] if graph.nodes[n]["type"] != "feature"
                      or n in ("feature:" + family, "feature:thin_wall"))
    # Unknown material carries only the metrology ledger so level 1 remains auditable.
    if not path:
        active.update(n for n, kind in graph.nodes(data="type") if kind == "gauge")
    ids = sorted(active)
    gauges = [dict(graph.nodes[n]["record"], reason="复核包络、壁厚或内径")
              for n in ids if graph.nodes[n]["type"] == "gauge"]
    aux = [graph.nodes[n]["record"] for n in ids if graph.nodes[n]["type"] == "auxiliary"]
    plan = dict(run_mode=run_mode, knowledge_source="synthetic_process_graph",
                revision_id=revision_id, part_no=part_no, part_name=part_name, part_type=family,
                material=grade, material_status=alloy["status"], unit="mm", geometry=deepcopy(geometry),
                gauges=gauges, auxiliaries=aux, operations=[_card(graph, op, active) for op in path],
                knowledge_hash=graph.graph["revision_id"], route_path_ids=path)
    if nesting_layout is not None:
        plan["nesting_layout"] = deepcopy(nesting_layout)
    if hlr_projection is not None:
        plan["hlr_projection"] = deepcopy(hlr_projection)
    edges = [dict(source=u, target=v, type=graph[u][v]["type"])
             for u, v in sorted(graph.subgraph(active).edges)]
    return dict(**make_meta(tool_name="plan_process_from_kg", source="synthetic_process_graph"),
                revision_id=revision_id, material_status=alloy["status"], error_code=alloy["error_code"],
                plan=plan, activated_node_ids=ids, activated_edges=edges, route_path_ids=path,
                graph_node_count=len(graph), graph_edge_count=graph.number_of_edges())
