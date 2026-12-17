"""Synthetic solids only. Exercise the same public entrypoints as an offline client."""

from hashlib import sha256
from io import BytesIO
import json
from math import pi
from pathlib import Path
import subprocess
import sys
from zipfile import ZipFile

from jsonschema import Draft202012Validator
from PIL import Image
import pytest
from test_wave2a_e2e import bracket
from test_mcp_c3_parity import PROJECT_ROOT, handshake, offline_env, request, rpc

import aerosheet as sdk


def make_step(path, flange=True, hollow=True):
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut, BRepAlgoAPI_Fuse
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder
    from OCP.IFSelect import IFSelect_RetDone
    from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer
    from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt

    def cylinder(r, h):
        return BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(7, -3, 11), gp_Dir(0, 0, 1)), r, h).Shape()

    solid = cylinder(80, 140)
    if flange:
        solid = BRepAlgoAPI_Fuse(solid, cylinder(88, 2)).Shape()
    if hollow:
        solid = BRepAlgoAPI_Cut(solid, cylinder(78, 140)).Shape()
    writer = STEPControl_Writer()
    assert writer.Transfer(solid, STEPControl_AsIs) == IFSelect_RetDone
    assert writer.Write(str(path)) == IFSelect_RetDone


@pytest.fixture
def sample(tmp_path):
    path = tmp_path / "pilot.step"
    make_step(path)
    registry = tmp_path / "registry.json"
    sdk.register_sample(path, registry, name="合成筒体", category="筒体",
                        source="pytest/OCCT", desensitization="纯合成")
    return dict(step_path=str(path), sample_registry_path=str(registry), strict_registry=True)


def test_step_measurements(sample):
    p = sdk.parse_step_3d(**sample, material="GH4169")
    assert p["part_family"] == "flanged_cylinder"
    assert p["axis_direction"] == [0, 0, 1]
    assert [p[f"bbox_{k}_mm"] for k in "whz"] == pytest.approx([176, 176, 140])
    assert [p[k + "_mm"] for k in ("outer_diameter", "barrel_outer_diameter", "inner_diameter",
                                   "flange_outer_diameter", "height", "thickness")] == [176, 160, 156, 176, 140, 2]
    volume = pi * ((80**2 - 78**2) * 140 + (88**2 - 80**2) * 2)
    area = 2 * pi * (80 * 138 + 78 * 140 + 88 * 2 + 88**2 - 78**2)
    assert [p["volume_mm3"], p["volume_cm3"], p["total_surface_area_mm2"],
            p["total_surface_area_m2"], p["mass_g"]] == pytest.approx(
        [volume, volume / 1000, area, area / 1e6, volume * 0.00824], rel=1e-10)
    blank = p["developed_blank"]
    assert blank["mean_diameter_mm"] == 158
    assert blank["unfolded_length_mm"] == pytest.approx(pi * 158, rel=1e-10)
    assert blank["outer"] == [[0, 0], [158 * pi, 0], [158 * pi, 140], [0, 140]]
    assert blank["holes"] == []


def test_section(sample, tmp_path):
    target = tmp_path / "section.png"
    h = sdk.project_hlr_section(**sample, out_png_path=target)
    assert h["bbox_2d"] == [-88, 0, 88, 140]
    for kind in ("visible", "hidden", "section"):
        assert h[kind + "_edge_count"] == len(h[kind + "_polylines"]) > 0
    assert h["hatch_polylines"]
    for line in h["hatch_polylines"]:
        (x, y), (u, v) = line
        assert min(x, u) >= 78 and max(x, u) <= 88
        assert u - x == pytest.approx(v - y)
        assert (u + x) / 2 <= 80 or (y + v) / 2 <= 2
    assert h["png_bytes"] == target.stat().st_size > 0
    assert h["png_sha256"] == sha256(target.read_bytes()).hexdigest()
    with Image.open(target) as img:
        assert img.format == "PNG" and img.width > 1000
        img.verify()
    stream = BytesIO()
    sdk.render_hlr_section_png(h, stream)
    assert stream.getvalue() == target.read_bytes()
    with pytest.raises(ValueError):
        sdk.project_hlr_section(**sample, view_direction=[0, 0, 1])


def test_graph(sample):
    from aerosheet.process_kg import build_process_graph
    import networkx as nx

    db = sdk.load_seed_db()
    g = build_process_graph(db)
    assert isinstance(g, nx.DiGraph)
    assert {d["type"] for _, d in g.nodes(data=True)} >= {
        "feature", "material", "equipment", "operation", "risk", "gauge", "auxiliary", "standard"}
    p = sdk.parse_step_3d(**sample, material="GH4169")
    result = sdk.plan_process_from_kg(p, material="GH4169", db_bundle=db)
    assert result["graph_node_count"] == len(g)
    assert result["graph_edge_count"] == g.number_of_edges()
    assert set(result["activated_node_ids"]) <= set(g)
    assert {e["type"] for e in result["activated_edges"]} >= {
        "NEXT_OPERATION", "REQUIRES_FEATURE", "HAS_MATERIAL", "USES_EQUIPMENT",
        "MITIGATES_RISK", "VERIFIED_BY_GAUGE", "CONSUMES_AUX", "FOLLOWS_STANDARD"}
    path = result["route_path_ids"]
    assert len(path) == 7 and nx.is_path(g, path)
    ops = result["plan"]["operations"]
    assert [op["op_no"] for op in ops] == ["05", "10", "15", "20", "25", "30", "35"]
    assert [op["name"] for op in ops] == ["激光下料", "钳工去毛刺", "化学除油清洗",
        "卷圆与纵缝 TIG 焊", "真空固溶退火校圆", "荧光渗透探伤", "终检入库"]
    assert "三辊卷板机" in ops[3]["equip"] and "TIG" in ops[3]["equip"]
    assert sdk.audit_process_plan(result["plan"])["status"] == "pass"
    db["equipment_tooling"][0]["spec"] = "合成定制卡尺"
    other = sdk.plan_process_from_kg(p, material="GH4169", db_bundle=db)
    assert any(gauge["spec"] == "合成定制卡尺" for gauge in other["plan"]["gauges"])
    with pytest.raises(ValueError):
        sdk.plan_process_from_kg(p, db_bundle={})


def test_bracket_kg(bracket):
    from test_wave2a_e2e import register
    register(bracket)
    p = sdk.parse_dxf_2d(**bracket)
    plan = sdk.plan_process_from_kg(p, material="TC4", part_no="P01", part_name="合成支架")["plan"]
    assert sdk.audit_process_plan(plan)["status"] == "pass"
    codes = [op["code"] for op in plan["operations"]]
    assert codes.index("anti_oxidation_coating") < codes.index("hot_forming")


@pytest.fixture
def pilot(sample):
    part = sdk.parse_step_3d(**sample, material="GH4169")
    section = sdk.project_hlr_section(**sample)
    blank = part["developed_blank"]
    layout = sdk.optimize_sheet_nesting(part_polygon=blank["outer"], holes=blank["holes"],
                                        sheet_w_mm=1250, sheet_h_mm=1000)
    return sdk.plan_process_from_kg(part, nesting_layout=layout, hlr_projection=section)


def test_step_to_word(pilot, tmp_path):
    plan = pilot["plan"]
    p, h, layout = plan["geometry"], plan["hlr_projection"], plan["nesting_layout"]
    assert layout["validation"]["valid"] and layout["placed_count"] > 0
    assert h["png_sha256"] is None and h["png_bytes"] == 0
    report = sdk.audit_process_plan(plan)
    assert report["status"] == "pass"
    target = tmp_path / "pilot.docx"
    receipt = sdk.export_gated_docx(plan, report, target, parsed=p, hlr=h, nesting=layout)
    assert receipt["output_bytes"] == target.stat().st_size > 0
    assert receipt["operation_card_count"] == 7 and receipt["embedded_image_count"] == 8
    assert receipt["residual_placeholder_count"] == 0
    sheet = BytesIO()
    sdk.render_layout_png(layout, sheet)
    expected = {sheet.getvalue()}
    for op in plan["operations"]:
        buf = BytesIO()
        sdk.render_hlr_section_png(h, buf, op_label="OP " + op["op_no"])
        expected.add(buf.getvalue())
    with ZipFile(target) as z:
        media = [z.read(k) for k in z.namelist() if k.startswith("word/media/")]
        assert len(media) == len(expected) == 8 and set(media) == expected
        for png in media:
            with Image.open(BytesIO(png)) as img:
                assert img.format == "PNG"
                img.verify()
        for k in z.namelist():
            if k.endswith(".xml"):
                assert b"{{" not in z.read(k) and b"{%" not in z.read(k)
    assert sdk.export_gated_docx(plan, report, target) == receipt
    print({k: v for k, v in p.items() if k.endswith(("_mm", "_mm2", "_mm3", "_g"))},
          p["developed_blank"], [h[k + "_edge_count"] for k in ("visible", "hidden", "section")],
          pilot["graph_node_count"], pilot["graph_edge_count"], len(pilot["activated_node_ids"]),
          len(pilot["activated_edges"]), layout["strategy"], layout["placed_count"],
          layout["net_utilization_pct"], receipt)


@pytest.mark.parametrize("fault", ["bbox_w_mm", "outer_diameter_mm", "material", "hlr",
                                   "parsed", "nesting", "stale", "marker", "wrong_step"])
def test_no_issue_on_failure(pilot, tmp_path, fault):
    plan = pilot["plan"]
    options = {}
    status = "pass"
    if fault.endswith("_mm"):
        plan["geometry"][fault] = 1001
        status = "fail"
    elif fault == "material":
        plan["material"] = "UNLISTED"
        status = "unknown"
    elif fault == "hlr":
        options["hlr"] = {**plan["hlr_projection"], "section_polylines": []}
    elif fault == "parsed":
        options["parsed"] = {**plan["geometry"], "mass_g": 1}
    elif fault == "nesting":
        options["nesting"] = {**plan["nesting_layout"], "placed_count": 1}
    elif fault == "marker":
        plan["operations"][0]["prep"] = ["{% invalid %}"]
    elif fault == "wrong_step":
        status = "unknown"
        plan["hlr_projection"]["revision_id"] = "a" * 64
    report = sdk.audit_process_plan(plan)
    assert report["status"] == status
    if fault == "stale":
        plan["hlr_projection"]["annotations"]["outer"] = "Φ999"
    with pytest.raises(sdk.ExportBlockedError):
        sdk.export_gated_docx(plan, report, tmp_path / "issue.docx", **options)
    assert not list(tmp_path.rglob("*.docx"))


@pytest.mark.parametrize("material", [None, "", "UNKNOWN"])
def test_ring_unknown(tmp_path, material):
    path = tmp_path / "ring.step"
    make_step(path, flange=False)
    p = sdk.parse_step_3d(path, material=material)
    assert p["part_family"] == "cylinder_ring" and p["flange_outer_diameter_mm"] is None
    assert p["error_code"] == "UNKNOWN_MATERIAL_GRADE" and p["material_status"] == "unknown"
    assert p["mass_g"] is p["density_g_cm3"] is None
    result = sdk.plan_process_from_kg(p, material=material)
    plan = result["plan"]
    assert plan["material"] == (material or "") and plan["material_status"] == "unknown"
    assert not result["route_path_ids"]
    report = sdk.audit_process_plan(plan)
    assert report["status"] == "unknown"
    with pytest.raises(sdk.ExportBlockedError):
        sdk.export_gated_docx(plan, report, tmp_path / "blocked.docx")
    assert not list(tmp_path.glob("*.docx"))


@pytest.mark.parametrize("tool", [sdk.parse_step_3d, sdk.project_hlr_section])
def test_provenance_and_invalid_step(sample, tmp_path, tool):
    with pytest.raises(sdk.UnregisteredSampleError):
        tool(step_path=sample["step_path"], strict_registry=True)
    path = Path(sample["step_path"])
    path.write_bytes(b"not STEP")
    with pytest.raises(sdk.UnregisteredSampleError):
        tool(**sample)
    with pytest.raises(ValueError):
        tool(path)
    make_step(path, hollow=False)
    with pytest.raises(ValueError):
        tool(path)


def test_wave2b_parity(sample, tmp_path, offline_env, rpc):
    descriptors = {d["name"]: d for d in handshake(rpc)}

    def compare(fn, **args):
        name = fn.__name__
        descriptor = descriptors[name]
        Draft202012Validator(descriptor["inputSchema"]).validate(args)
        value = fn(**args)
        expected = json.dumps(value, ensure_ascii=False, allow_nan=False).encode()
        path = tmp_path / "args.json"
        path.write_text(json.dumps(args, ensure_ascii=False), encoding="utf-8")
        cmd = [sys.executable, "-m", "aerosheet", name.replace("_", "-"), "--input", str(path)]
        cli = subprocess.check_output(cmd, cwd=PROJECT_ROOT, env=offline_env, timeout=15)
        result = rpc(request("tools/call", dict(name=name, arguments=args)))["result"]
        assert not result["isError"]
        assert cli == expected + b"\n"
        assert result["content"][0]["text"].encode() == expected
        for returned in (value, json.loads(cli), result["structuredContent"]):
            Draft202012Validator(descriptor["outputSchema"]).validate(returned)
            assert json.dumps(returned, ensure_ascii=False).encode() == expected
        return value

    part = compare(sdk.parse_step_3d, **sample, material="GH4169")
    h = compare(sdk.project_hlr_section, **sample, out_png_path=str(tmp_path / "section.png"))
    layout = sdk.optimize_sheet_nesting(part["developed_blank"]["outer"])
    compare(sdk.plan_process_from_kg, geometry=part, material="GH4169", hlr_projection=h,
            nesting_layout=layout, db_bundle=sdk.load_seed_db())


def test_bad_step_does_not_break_stdio(tmp_path, rpc):
    handshake(rpc)
    path = tmp_path / "corrupt.step"
    path.write_text("ISO-10303-21;\nHEADER;\nBROKEN")
    msg = dict(name="parse_step_3d", arguments=dict(step_path=str(path)))
    assert rpc(request("tools/call", msg))["error"]["code"] == -32602
    assert rpc(request("ping"))["result"] == {}


def test_ring_custom_side_view(tmp_path):
    path = tmp_path / "plain.step"
    make_step(path, flange=False)
    h = sdk.project_hlr_section(path, view_direction=[1, 0, 0], section_plane_normal=[-1, 0, 0])
    assert h["bbox_2d"] == [-80, 0, 80, 140]
    assert h["section_edge_count"] == 8
    sdk.validate_contract(h, "hlr_section")
    with pytest.raises(ValueError):
        sdk.project_hlr_section(path, section_plane_normal=[1, 0, 0])


def test_detached_projection(pilot, tmp_path):
    plan = pilot["plan"]
    h = plan.pop("hlr_projection")
    plan["hlr_hash"] = sdk.compute_payload_hash(h)
    report = sdk.audit_process_plan(plan)
    target = tmp_path / "bound.docx"
    for bad in (None, {**h, "hidden_polylines": []}):
        with pytest.raises(sdk.ExportBlockedError):
            sdk.export_gated_docx(plan, report, target, hlr=bad)
        assert not target.exists()
    assert sdk.export_gated_docx(plan, report, target, hlr=h)["embedded_image_count"] == 8


def test_invalid_embedded_projection(pilot, tmp_path):
    plan = pilot["plan"]
    plan["hlr_projection"]["visible_polylines"] = []
    target = tmp_path / "empty.docx"
    with pytest.raises(sdk.ExportBlockedError):
        sdk.export_gated_docx(plan, sdk.audit_process_plan(plan), target)
    assert not target.exists()


def test_blank_object_nesting(sample):
    from aerosheet.mcp_tools import call_tool

    blank = sdk.parse_step_3d(**sample, material="GH4169")["developed_blank"]
    expected = sdk.optimize_sheet_nesting(blank["outer"], holes=blank["holes"])
    assert call_tool("optimize_sheet_nesting", {"part_polygon": blank}) == expected
    with pytest.raises(ValueError):
        sdk.optimize_sheet_nesting(blank, holes=[[[1, 1], [2, 1], [2, 2]]])
