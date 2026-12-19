"""Deterministic lookup over six offline collections and their process relationships."""

from collections import Counter, defaultdict
from statistics import mean

from aerosheet.audit import synthetic_label
from aerosheet.contracts import make_meta
from aerosheet.knowledge_db import load_seed_db, validate_knowledge_db
from aerosheet.process_kg import build_process_graph


def _open(bundle, tool):
    db = load_seed_db() if bundle is None else bundle
    check = validate_knowledge_db(db)
    if not check["valid"]:
        raise ValueError(check["errors"])
    meta = dict(**make_meta(tool_name=tool, unit="records", source=db["source"],
                            is_estimated=synthetic_label(db["source"])),
                revision_id=check["revision_id"], knowledge_hash=check["revision_id"],
                db_revision_id=db["revision_id"], db_source=db["source"])
    return db, {k: db[k] for k in check["counts"]}, meta


def _equals(value, wanted):
    return wanted is None or value.strip().casefold() == wanted.strip().casefold()


def _scope(rows, graph, *, material=None, family=None, part_id=None, equipment_type=None):
    """Select whole historical routes, then restrict resources to their direct references."""
    if all(x is None for x in (material, family, part_id, equipment_type)):
        return rows, graph
    materials = [m for m in rows["materials"] if _equals(m["grade"], material)
                 and _equals(m["family"], family)]
    grades = {m["grade"] for m in materials}
    parts = [p for p in rows["parts"] if p["material"] in grades and _equals(p["id"], part_id)]
    ids = {p["id"] for p in parts}
    histories = [h for h in rows["historical_processes"] if h["part_id"] in ids]
    tools = [r for r in rows["equipment_tooling"] if _equals(r["type"], equipment_type)]
    tool_ids = {r["id"] for r in tools}
    tool_nodes = {n for n, d in graph.nodes(data=True) if d["type"] in ("equipment", "gauge")
                  and d["record"]["id"] in tool_ids}
    operations = {}
    for node, kind in graph.nodes(data="type"):
        if kind == "operation":
            history = node.removeprefix("operation:").rsplit(":", 1)[0]
            operations.setdefault(history, []).append(node)
    if equipment_type is not None:
        users = {op for n in tool_nodes for op in graph.predecessors(n)}
        histories = [h for h in histories if users.intersection(operations[h["id"]])]
        ids = {h["part_id"] for h in histories}
        parts = [p for p in parts if p["id"] in ids]
    if part_id is not None or equipment_type is not None:
        grades = {p["material"] for p in parts}
        materials = [m for m in materials if m["grade"] in grades]
    active = {"material:" + grade for grade in grades}
    for h in histories:
        for op in operations[h["id"]]:
            active.add(op)
            active.update(graph[op])
    if any(v is not None for v in (part_id, material, family)):
        tool_nodes &= active
    active = {n for n in active if graph.nodes[n]["type"] not in ("gauge", "equipment")} | tool_nodes
    selected = dict(parts=parts, materials=materials, historical_processes=histories,
                    equipment_tooling=[r for r in tools if "equipment:" + r["id"] in active
                                       or "gauge:" + r["id"] in active],
                    quality_defects=[r for r in rows["quality_defects"] if "risk:" + r["id"] in active],
                    standards_tests=[r for r in rows["standards_tests"] if "standard:" + r["id"] in active])
    return selected, graph.subgraph(active)


def _records(rows, graph):
    for table, records in rows.items():
        key = "grade" if table == "materials" else "id"
        for row in records:
            yield table, key, row
    if graph is not None:
        for node, data in sorted(graph.nodes(data=True)):
            yield "process_graph", "node_id", dict(node_id=node, **data)
        for u, v, data in sorted(graph.edges(data=True)):
            yield "process_graph", "edge_id", dict(edge_id=f"{u}->{v}", source=u, target=v, **data)


def _values(value):
    if isinstance(value, (list, dict)):
        for item in value.values() if isinstance(value, dict) else value:
            yield from _values(item)
    else:
        yield str(value).casefold()


def query_process_knowledge(query=None, *, collection="all", material=None, part_id=None,
                            equipment_type=None, db_bundle=None):
    db, rows, meta = _open(db_bundle, "query_process_knowledge")
    include_graph = collection in ("all", "process_graph")
    graph = None
    if include_graph or any(v is not None for v in (material, part_id, equipment_type)):
        rows, graph = _scope(rows, build_process_graph(db), material=material,
                             part_id=part_id, equipment_type=equipment_type)
    terms = (query or "").casefold().split()
    matches = []
    for table, key, row in _records(rows, graph if include_graph else None):
        if collection not in ("all", table):
            continue
        text = " ".join(_values(row))
        if all(word in text for word in terms):
            citation = dict(collection=table, record_key=key, record_id=row[key],
                            db_revision_id=db["revision_id"], db_source=db["source"])
            matches.append(dict(citation=citation, record=row))
    return dict(**meta, status="pass" if matches else "unknown", known=bool(matches),
                match_count=len(matches), matches=matches, citations=[m["citation"] for m in matches],
                error_code=None if matches else "UNKNOWN_KNOWLEDGE_QUERY")


def _coverage(rows, column):
    groups = defaultdict(set)
    for alloy in rows["materials"]:
        groups[alloy[column]].add(alloy["grade"])
    result = {}
    for key, grades in sorted(groups.items()):
        parts = {r["id"] for r in rows["parts"] if r["material"] in grades}
        histories = [r for r in rows["historical_processes"] if r["part_id"] in parts]
        average = mean(len(r["operations"]) for r in histories) if histories else None
        result[key] = dict(part_count=len(parts), part_ids=sorted(parts), process_count=len(histories),
                           process_ids=sorted(h["id"] for h in histories), average_operation_count=average)
    return result


def _references(records):
    return dict(count=len(records), record_ids=sorted(r["id"] for r in records))


def summarize_knowledge_stats(*, material=None, family=None, equipment_type=None, db_bundle=None):
    """Aggregate the selected records. Range extrema use the registered maximum capacities."""
    db, rows, meta = _open(db_bundle, "summarize_knowledge_stats")
    rows, graph = _scope(rows, build_process_graph(db), material=material, family=family,
                         equipment_type=equipment_type)
    counts = {k: len(v) for k, v in rows.items()}
    total = sum(counts.values())
    network = dict(node_count=len(graph), edge_count=graph.number_of_edges(),
                   node_types=dict(sorted(Counter(t for _, t in graph.nodes(data="type")).items())),
                   edge_types=dict(sorted(Counter(t for _, _, t in graph.edges(data="type")).items())))
    groups = defaultdict(list)
    for tool in rows["equipment_tooling"]:
        groups[tool["type"]].append(tool)
    equipment = {}
    for key, group in sorted(groups.items()):
        ranges = [r["max_range_mm"] for r in group]
        equipment[key] = dict(**_references(group), min_range_mm=min(ranges), max_range_mm=max(ranges))
    return dict(**meta, status="pass" if total else "unknown", known=bool(total), matched_total=total,
                counts=counts, process_graph=network, by_family=_coverage(rows, "family"),
                by_grade=_coverage(rows, "grade"), by_equipment_type=equipment,
                quality_defects=_references(rows["quality_defects"]),
                standards_tests=_references(rows["standards_tests"]))
