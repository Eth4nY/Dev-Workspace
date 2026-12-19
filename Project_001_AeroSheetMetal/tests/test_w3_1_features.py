"""Offline W3-1A public acceptance tests. Absolute numeric tolerance is in mm."""
from collections import Counter
from io import BytesIO
import json
from math import pi
import subprocess
import sys
from zipfile import ZipFile

import pytest
from jsonschema import Draft202012Validator
from test_mcp_c3_parity import PROJECT_ROOT, SRC_ROOT, handshake, offline_env, request, rpc
from test_w3_0_gates import assert_blocked, production_plan
from test_wave2a_e2e import bracket, register
from test_wave2b_e2e import pilot, sample

import aerosheet as sdk
from aerosheet.contracts import tool_json
from aerosheet.process_kg import build_process_graph

TOL = 1e-9
# Test declaration only. No production standard is asserted by these fixtures.
BASIS = dict(basis_type="certified_standard", standard_ref="TEST-REF-01")
BRACKET = dict(mode="bracket_bend", thickness_mm=2, width_mm=40, flat_segments_mm=[20, 40, 10],
               bends=[dict(bend_angle_deg=90, inner_radius_mm=3, k_factor=0.5),
                      dict(bend_angle_deg=60, inner_radius_mm=2, k_factor=0.5)],
               forming_allowance_mm=1, material="TC4", parameter_basis=BASIS)


def test_bracket_arc_lengths_and_nesting():
    result = sdk.compute_blank_allowance(**BRACKET)
    blank = result["developed_blank"]
    assert not result["is_estimated"] and not blank["is_estimated"]
    assert [b["bend_allowance_mm"] for b in result["bend_details"]] == pytest.approx([2*pi, pi], abs=TOL)
    assert blank["unfolded_length_mm"] == pytest.approx(71 + 3*pi, abs=TOL)
    assert blank["outer"][2] == [blank["unfolded_length_mm"], 40]
    assert sdk.optimize_sheet_nesting(blank)["validation"]["valid"]
    assert sdk.compute_blank_allowance(**dict(BRACKET, width_mm=None))["developed_blank"] is None


RING = dict(mode="cylinder_ring", inner_diameter_mm=156, barrel_outer_diameter_mm=160,
            thickness_mm=2, height_mm=140, k_factor=0.5, forming_allowance_mm=3,
            weld_allowance_mm=2, material="GH4169", parameter_basis=BASIS)
FLANGE = dict(RING, mode="flanged_cylinder", flange_outer_diameter_mm=176,
              flange_bend_radius_mm=4, flange_k_factor=0.42)


def test_ring_and_flange_against_tangent_dimensions(sample):
    for args, width in [(RING, 143), (FLANGE, 134 + 2.42*pi + 4 + 3)]:
        result = sdk.compute_blank_allowance(**args)
        blank = result["developed_blank"]
        assert not result["is_estimated"] and not blank["is_estimated"]
        assert blank["mean_diameter_mm"] == 158
        assert blank["unfolded_length_mm"] == pytest.approx(158*pi + 2, abs=TOL)
        assert blank["unfolded_width_mm"] == pytest.approx(width, abs=TOL)
        assert all(p["standard_ref"] == BASIS["standard_ref"] for p in result["parameter_provenance"].values())
    step = sdk.parse_step_3d(**sample, material="GH4169")
    auto = sdk.compute_blank_allowance(step)
    assert auto["unfolded_width_mm"] == pytest.approx(138 + 2.42*pi, abs=TOL)
    assert auto["parameter_provenance"]["flange_bend_radius_mm"]["source"] == "default"
    assert auto["is_estimated"] and auto["developed_blank"]["is_estimated"]


@pytest.mark.parametrize("patch", [dict(height_mm=5), dict(flange_outer_diameter_mm=167),
                                   dict(k_factor=1.01), dict(thickness_mm=3)])
def test_invalid_flange(patch):
    with pytest.raises(ValueError):
        sdk.compute_blank_allowance(**{**FLANGE, **patch})


@pytest.mark.parametrize("patch", [dict(parameter_basis=None), dict(k_factor=None),
                                   dict(forming_allowance_mm=None), dict(weld_allowance_mm=None),
                                   dict(parameter_basis=dict(basis_type="synthetic_reference", standard_ref="T")),
                                   *[dict(parameter_basis=dict(BASIS, standard_ref=ref))
                                     for ref in ["", "SYN-01", "SynThetic", "合成"]]])
def test_estimated_production_block(tmp_path, patch):
    result = sdk.compute_blank_allowance(**{**FLANGE, **patch})
    assert result["is_estimated"] and result["developed_blank"]["is_estimated"]
    plan = production_plan()
    plan["geometry"]["developed_blank"] = result["developed_blank"]
    assert_blocked(plan, tmp_path)


def test_unknown_material_and_missing_bend_factor():
    result = sdk.compute_blank_allowance(**dict(BRACKET, material="???"))
    assert result["material_status"] == result["status"] == "unknown"
    assert result["error_code"] == "UNKNOWN_MATERIAL_GRADE" and result["material"] == "???"
    bends = [dict(b, k_factor=None) for b in BRACKET["bends"]]
    assert sdk.compute_blank_allowance(**dict(BRACKET, bends=bends))["is_estimated"]


def test_flange_word_note(pilot, tmp_path):
    plan = pilot["plan"]
    part = plan["geometry"]
    part["developed_blank"] = sdk.compute_blank_allowance(
        part, weld_allowance_mm=2, forming_allowance_mm=3)["developed_blank"]
    plan["nesting_layout"] = sdk.optimize_sheet_nesting(part["developed_blank"])
    target = tmp_path / "flange.docx"
    sdk.export_gated_docx(plan, sdk.audit_process_plan(plan), target)
    with ZipFile(target) as z:
        doc = z.read("word/document.xml").decode()
        assert "未计翻边" not in doc and "合成验证数据·非生产签发" in doc
        assert "翻边" in doc and "焊缝 2 mm（估算）" in doc and "成形 3 mm（估算）" in doc


def check_transport(rpc, offline_env, tmp_path, name, arguments):
    catalog = {t["name"]: t for t in handshake(rpc)}
    value = getattr(sdk, name)(**arguments)
    descriptor = catalog[name]
    Draft202012Validator(descriptor["inputSchema"]).validate(arguments)
    Draft202012Validator(descriptor["outputSchema"]).validate(value)
    path = tmp_path / "args.json"
    path.write_text(tool_json(arguments), encoding="utf-8")
    cmd = [sys.executable, "-m", "aerosheet", name.replace("_", "-"), "--input", str(path)]
    cli = subprocess.check_output(cmd, env=offline_env, cwd=PROJECT_ROOT, timeout=30)
    result = rpc(request("tools/call", dict(name=name, arguments=arguments)))["result"]
    assert value == result["structuredContent"]
    assert cli == tool_json(value).encode() + b"\n"
    assert result["content"][0]["text"].encode() == tool_json(value).encode()


@pytest.mark.parametrize("name,args", [("compute_blank_allowance", BRACKET),
                                       ("compute_blank_allowance", FLANGE),
                                       ("optimize_sheet_nesting", dict(part_polygon={
                                           "outer": [[0, 0], [20, 0], [20, 10], [0, 10]],
                                           "holes": [], "unfolded_length_mm": 20,
                                           "unfolded_width_mm": 10, "mean_diameter_mm": None,
                                           "allowance_summary": {"forming_allowance_mm": 1},
                                           "is_estimated": False}, response_mode="compact", target_quantity=2))])
def test_transport(name, args, rpc, offline_env, tmp_path):
    check_transport(rpc, offline_env, tmp_path, name, args)


def test_compact_holed_sheet_and_signed_picture(bracket, tmp_path, monkeypatch):
    cache = tmp_path / "cache"
    monkeypatch.setenv("AEROSHEET_NESTING_CACHE_DIR", str(cache))
    register(bracket)
    part = sdk.parse_dxf_2d(**bracket)
    args = dict(part_polygon=part["outer"], holes=part["circle_holes"] + part["slot_cutouts"],
                sheet_w_mm=1010, target_quantity=30)
    full = sdk.optimize_sheet_nesting(**args)
    assert full == sdk.optimize_sheet_nesting(**args, response_mode="full")
    compact = sdk.optimize_sheet_nesting(**args, response_mode="compact")
    sizes = [len(tool_json(v).encode()) for v in (full, compact)]
    print("full, compact, reduction", *sizes, 1 - sizes[1]/sizes[0])
    assert sizes[1] <= min(7000, 0.15*sizes[0])
    assert str(tmp_path) not in tool_json(compact) and compact["placements"] == []
    assert compact["placed_count"] == full["placed_count"] == len(compact["placement_summaries"]) == 30
    assert all(p["hole_count"] == 7 for p in compact["placement_summaries"])
    assert compact["net_utilization_pct"] == full["net_utilization_pct"]
    assert compact["geometry_ref"] == "nesting:" + sdk.compute_payload_hash(full)
    assert sdk.validate_sheet_layout(compact) == full["validation"]
    original, restored = BytesIO(), BytesIO()
    sdk.render_layout_png(full, original)
    sdk.render_layout_png(compact, restored)
    assert original.getvalue() == restored.getvalue()
    kg = sdk.plan_process_from_kg(part, nesting_layout=compact)
    sdk.validate_contract(kg, "process_kg")
    plan = kg["plan"]
    report = sdk.audit_process_plan(plan)
    assert report["status"] == "pass"
    target = tmp_path / "ok.docx"
    sdk.export_gated_docx(plan, report, target, nesting=compact)
    with ZipFile(target) as z:
        assert original.getvalue() in [z.read(n) for n in z.namelist() if n.startswith("word/media/")]


@pytest.mark.parametrize("fault", ["hash", "ref", "missing", "invalid", "changed", "summary", "mode"])
def test_compact_fail_closed(tmp_path, monkeypatch, fault):
    monkeypatch.setenv("AEROSHEET_NESTING_CACHE_DIR", str(tmp_path))
    layout = sdk.optimize_sheet_nesting(part_polygon=[[0, 0], [10, 0], [10, 10], [0, 10]],
                                        target_quantity=3, response_mode="compact")
    file, = tmp_path.glob("*.json")
    plan = production_plan()
    plan.update(run_mode="synthetic", nesting_layout=layout)
    report = sdk.audit_process_plan(plan)
    assert report["status"] == "pass"
    if fault == "hash":
        layout["layout_sha256"] = "0"*64
    elif fault == "ref":
        layout["geometry_ref"] = "nesting:../other"
    elif fault == "missing":
        file.unlink()
    elif fault == "invalid":
        file.write_bytes(b"bad")
    elif fault == "changed":
        payload = json.loads(file.read_bytes())
        payload["placements"][0]["polygon"][0][0] += 1
        file.write_text(tool_json(payload))
    elif fault == "mode":
        del layout["response_mode"]
    else:
        layout["placement_summaries"][0]["hole_count"] = 99
    check = sdk.validate_sheet_layout(layout)
    assert not check["valid"]
    sdk.validate_contract(check, "nesting_validation")
    assert sdk.audit_process_plan(plan)["status"] == "fail"
    with pytest.raises(ValueError):
        sdk.render_layout_png(layout, tmp_path / "bad.png")
    with pytest.raises(sdk.ExportBlockedError):
        sdk.export_gated_docx(plan, report, tmp_path / "bad.docx")
    assert not list(tmp_path.glob("*.docx")) and not list(tmp_path.glob("*.png"))


@pytest.mark.parametrize("table,query,key", [
    ("parts", "支架", "P01"), ("materials", "tc4", "TC4"),
    ("historical_processes", "热成形", "H01"), ("equipment_tooling", "长卡尺", "G02"),
    ("quality_defects", "气孔", "Q02"), ("standards_tests", "合成焊接", "SYN-02"),
    ("process_graph", "roll_tig", "operation:H02:20"),
])
def test_cited_lookup(table, query, key):
    db = sdk.load_seed_db()
    result = sdk.query_process_knowledge(query=query, collection=table)
    assert result["known"] and result["match_count"] == 1
    match, = result["matches"]
    column = {"materials": "grade", "process_graph": "node_id"}.get(table, "id")
    assert match["citation"] == dict(collection=table, record_key=column, record_id=key,
                                      db_revision_id=db["revision_id"], db_source=db["source"])
    assert result["citations"] == [match["citation"]]
    if table == "process_graph":
        assert match["record"]["name"] == "卷圆与纵缝 TIG 焊"
    else:
        assert match["record"] == next(r for r in db[table] if r[column] == key)


@pytest.mark.parametrize("args", [dict(collection="missing"), dict(query="不存在"),
                                  dict(material="不存在"), dict(part_id="??"), dict(equipment_type="??")])
def test_unknown_lookup(args):
    result = sdk.query_process_knowledge(**args)
    assert result["status"] == "unknown" and not result["known"] and result["match_count"] == 0
    assert result["error_code"] == "UNKNOWN_KNOWLEDGE_QUERY"
    assert result["matches"] == result["citations"] == []


def test_structured_lookup_custom_revision():
    db = sdk.load_seed_db()
    db["revision_id"] = "other-r2"
    result = sdk.query_process_knowledge(collection="historical_processes", material="tc4",
                                         part_id="P01", db_bundle=db)
    assert result["citations"][0]["db_revision_id"] == "other-r2"
    assert result["matches"][0]["record"]["id"] == "H01"
    assert sdk.query_process_knowledge(collection="equipment_tooling", equipment_type="caliper")["match_count"] == 2
    with pytest.raises(ValueError):
        sdk.query_process_knowledge(db_bundle={})


def test_independent_stats():
    db = json.loads((PROJECT_ROOT / "data/seeds/wave2a_seed_db.json").read_text(encoding="utf-8"))
    graph = build_process_graph(db)
    stats = sdk.summarize_knowledge_stats()
    tables = {k: len(v) for k, v in db.items() if isinstance(v, list)}
    assert stats["counts"] == tables and stats["matched_total"] == sum(tables.values())
    assert stats["db_revision_id"] == db["revision_id"]
    assert stats["knowledge_hash"] == sdk.compute_payload_hash(db)
    assert stats["process_graph"] == dict(node_count=len(graph), edge_count=graph.number_of_edges(),
                                          node_types=Counter(d for _, d in graph.nodes(data="type")),
                                          edge_types=Counter(d for _, _, d in graph.edges(data="type")))
    for column in ("family", "grade"):
        groups = stats["by_" + column]
        assert set(groups) == {m[column] for m in db["materials"]}
        for key, result in groups.items():
            grades = {m["grade"] for m in db["materials"] if m[column] == key}
            ids = sorted(p["id"] for p in db["parts"] if p["material"] in grades)
            histories = [h for h in db["historical_processes"] if h["part_id"] in ids]
            average = sum(len(h["operations"]) for h in histories)/len(histories) if histories else None
            assert result == dict(part_count=len(ids), part_ids=ids, process_count=len(histories),
                                  process_ids=sorted(h["id"] for h in histories), average_operation_count=average)
    tools = db["equipment_tooling"]
    assert set(stats["by_equipment_type"]) == {e["type"] for e in tools}
    for key, result in stats["by_equipment_type"].items():
        subset = [e for e in tools if e["type"] == key]
        ranges = [e["max_range_mm"] for e in subset]
        assert result == dict(count=len(subset), record_ids=sorted(e["id"] for e in subset),
                              min_range_mm=min(ranges), max_range_mm=max(ranges))
    for key in ("quality_defects", "standards_tests"):
        assert stats[key] == dict(count=len(db[key]), record_ids=sorted(r["id"] for r in db[key]))


def test_filtered_stats():
    for args in [dict(material="?"), dict(family="?"), dict(equipment_type="?"),
                 dict(family="titanium", equipment_type="weld")]:
        result = sdk.summarize_knowledge_stats(**args)
        assert not result["known"] and result["matched_total"] == 0 and result["status"] == "unknown"
    result = sdk.summarize_knowledge_stats(material="gh4169", equipment_type="weld")
    assert result["by_grade"]["GH4169"]["process_ids"] == ["H02"]
    assert set(result["by_equipment_type"]) == {"weld"}
    assert result["counts"]["parts"] == 1
    assert sdk.summarize_knowledge_stats(family="aluminum")["by_grade"]["2A12"]["part_count"] == 0
    with pytest.raises(ValueError):
        sdk.summarize_knowledge_stats(db_bundle={})


@pytest.mark.parametrize("name,args", [
    ("query_process_knowledge", dict(query="焊缝", collection="all")),
    ("query_process_knowledge", dict(collection="missing")),
    ("summarize_knowledge_stats", {}), ("summarize_knowledge_stats", {"material": "TC4"}),
])
def test_knowledge_transport(name, args, rpc, offline_env, tmp_path):
    check_transport(rpc, offline_env, tmp_path, name, args)


def test_a3_offline_skill():
    import aerosheet_platform as platform

    registry = platform.get_tool_skill_registry()
    assert len(platform.get_tool_skill_registry(include_platform_tools=False)["tools"]) == 14
    assert len(registry["tools"]) == 20 and len(registry["skills"]) == 3
    categories = {t["name"]: t["category"] for t in registry["tools"]}
    assert categories["compute_blank_allowance"] == "T2_measurement"
    skill, = [s for s in registry["skills"] if s["skill_id"] == "skill_a3_knowledge_qa_analytics"]
    assert skill["target_component"] == "6大专业库与工艺知识图谱"
    assert skill["mandatory_audit"] and skill["requires_l1_gate_for_export"]
    assert skill["steps"] == ["validate_knowledge_db", "query_process_knowledge", "summarize_knowledge_stats"]
    assert all(categories[name] == "T9_knowledge_kg" for name in skill["steps"])
    text = (PROJECT_ROOT / "skills" / skill["skill_id"] / "SKILL.md").read_text(encoding="utf-8")
    prefix, header, body = text.split("---\n")
    fields = dict(line.split(": ", 1) for line in header.splitlines())
    assert not prefix and fields["name"] == skill["skill_id"] and fields["description"]
    assert all(word in body for word in (*skill["steps"], "citation", "db_revision_id", "unknown",
                                         "dsh_public_name", "L1"))
    assert platform.validate_dsh_offline_config(platform.export_dsh_offline_bundle())["valid"]


def test_no_reverse_references():
    for path in (SRC_ROOT / "aerosheet").rglob("*.py"):
        source = path.read_text(encoding="utf-8").casefold()
        assert all(token not in source for token in ("aerosheet_platform", "legacy_demo", "flask", "dsh", "cordis"))


def test_no_empty_placement_bypass():
    full = sdk.optimize_sheet_nesting([[0, 0], [10, 0], [10, 10], [0, 10]], target_quantity=1)
    stripped = dict(full, placements=[])
    assert not sdk.validate_sheet_layout(stripped)["valid"]
    with pytest.raises(ValueError):
        sdk.render_layout_png(stripped, BytesIO())


def test_inconsistent_modes_rejected():
    for args in [dict(BRACKET, weld_allowance_mm=5), dict(RING, flange_bend_radius_mm=3),
                 dict(FLANGE, bends=BRACKET["bends"]), dict(RING, geometry={"material": "?"})]:
        with pytest.raises(ValueError):
            sdk.compute_blank_allowance(**args)


def test_synthetic_geometry_provenance():
    result = sdk.compute_blank_allowance(**dict(RING, thickness_mm=None),
                                         geometry=dict(thickness_mm=2, source="SYN-02"))
    assert result["is_estimated"] and result["developed_blank"]["is_estimated"]
    assert result["parameter_provenance"]["thickness_mm"]["is_estimated"]


def test_dense_compact_transport(rpc, offline_env, tmp_path):
    args = dict(part_polygon=[[0, 0], [150, 0], [150, 80], [0, 80]],
                holes=[dict(cx=x, cy=y, r=4) for x in (10, 70, 130) for y in (15, 55)],
                target_quantity=30, response_mode="compact")
    check_transport(rpc, offline_env, tmp_path, "optimize_sheet_nesting", args)



def test_allowance_input_schema_rejects_incomplete_profiles():
    from aerosheet.mcp_tools import list_tools

    descriptor = next(t for t in list_tools() if t["name"] == "compute_blank_allowance")
    schema = Draft202012Validator(descriptor["inputSchema"])
    for incomplete in [{}, {"mode": "bracket_bend", "thickness_mm": 2},
                       dict(RING, mode="flanged_cylinder"), dict(BRACKET, mode="cylinder_ring")]:
        assert not schema.is_valid(incomplete)
    for args in (BRACKET, RING, FLANGE, {"geometry": FLANGE}):
        schema.validate(args)


def test_step_transport(rpc, offline_env, tmp_path, sample):
    args = dict(geometry=sdk.parse_step_3d(**sample, material="GH4169"))
    check_transport(rpc, offline_env, tmp_path, "compute_blank_allowance", args)
