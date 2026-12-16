"""WAVE2A offline regression with a freshly constructed, non-production bracket."""

from hashlib import sha256
from math import pi

import ezdxf
import pytest
from test_mcp_c3_parity import PROJECT_ROOT, handshake, offline_env, request, rpc
from test_p0_regressions import _make_base_plan

import aerosheet as sdk


@pytest.fixture
def bracket(tmp_path):
    drawing = tmp_path / "bracket.dxf"
    doc = ezdxf.new(units=ezdxf.units.MM)
    space = doc.modelspace()
    space.add_lwpolyline([(0, 0), (160, 0), (160, 70), (144, 86), (0, 86)], close=True)
    for x in (20, 80, 140):
        for y in (16, 60):
            space.add_circle((x, y), 4)
    space.add_polyline2d([(50, 35), (110, 35), (110, 43), (50, 43)], close=True)
    doc.saveas(drawing)
    return dict(dxf_path=str(drawing), material="TC4", thickness_mm=1.5,
                sample_registry_path=str(tmp_path / "registry.json"), strict_registry=True)


def register(args):
    from aerosheet.sample_registry import register_sample
    return register_sample(args["dxf_path"], args["sample_registry_path"], name="合成支架",
                           category="支架", source="pytest/ezdxf", desensitization="纯合成，无厂内数据")


def test_strict_provenance_and_geometry(bracket, tmp_path):
    from aerosheet.sample_registry import UnregisteredSampleError
    with pytest.raises(UnregisteredSampleError):
        sdk.parse_dxf_2d(**bracket)
    record = register(bracket)
    drawing = tmp_path / "bracket.dxf"
    assert record["sha256"] == sha256(drawing.read_bytes()).hexdigest()
    part = sdk.parse_dxf_2d(**bracket)
    assert [part[f"bbox_{k}_mm"] for k in "whz"] == [160, 86, 1.5]
    assert len(part["circle_holes"]) == 6 and len(part["slot_cutouts"]) == 1
    assert part["sharp_corner_count"] == len(part["sharp_corners"]) == 9
    area = 13152 - 96 * pi
    length = 160 + 70 + 16 * 2**0.5 + 144 + 86 + 136 + 48 * pi
    assert part["net_area_mm2"] == pytest.approx(area)
    assert part["total_cut_perimeter_mm"] == pytest.approx(length)
    assert part["total_surface_area_m2"] == pytest.approx((2 * area + 1.5 * length) / 1e6)
    assert part["mass_g"] == pytest.approx(area * 0.0015 * 4.43)
    drawing.write_bytes(b"invalid replacement")
    with pytest.raises(UnregisteredSampleError):
        sdk.parse_dxf_2d(**bracket)


def test_seed_validation():
    bundle = sdk.load_seed_db()
    assert sdk.validate_knowledge_db(bundle)["valid"]
    assert {m["grade"] for m in bundle["materials"]} == {"TC4", "GH4169", "1Cr18Ni9Ti", "2A12"}
    for key in ("parts", "materials", "historical_processes", "equipment_tooling",
                "quality_defects", "standards_tests"):
        assert not sdk.validate_knowledge_db({**bundle, key: [{}]})["valid"]


def test_real_interlock_and_target():
    shape = [[0, 0], [10, 0], [10, 3], [3, 3], [3, 10], [0, 10]]
    opts = dict(sheet_w_mm=16, sheet_h_mm=12, kerf_mm=1, margin_mm=1)
    result = sdk.optimize_sheet_nesting(shape, **opts, target_quantity=5)
    assert (result["placed_count"], result["sheet_count"]) == (2, 3)
    assert {p["angle_deg"] for p in result["placements"]} == {0, 180}
    assert result["validation"] == sdk.validate_sheet_layout(result)
    assert result["validation"]["valid"]
    assert sdk.optimize_sheet_nesting(shape, **opts, allow_rotation=False)["placed_count"] == 1


def test_two_zones_and_rotation():
    shape = [[0, 0], [6, 0], [6, 4], [0, 4]]
    opts = dict(sheet_h_mm=8, margin_mm=0, kerf_mm=0)
    mixed = sdk.optimize_sheet_nesting(shape, sheet_w_mm=10, **opts)
    assert mixed["placed_count"] == 3
    assert {p["angle_deg"] for p in mixed["placements"]} == {0, 90}
    assert sdk.optimize_sheet_nesting(shape, sheet_w_mm=4, **opts)["placed_count"] == 1


@pytest.mark.parametrize("fault", ["overflow", "unknown", "sequence", "hash", "revision",
                                   "needs_review", "forged_pass", "thickness"])
def test_rejected_export_writes_nothing(tmp_path, fault):
    plan = _make_base_plan()
    if fault in ("overflow", "forged_pass"):
        plan["geometry"]["bbox_w_mm"] = 1001
    elif fault == "unknown":
        plan["material"] = "?"
    elif fault == "sequence":
        plan["operations"].reverse()
    elif fault == "needs_review":
        plan["operations"] = []
    elif fault == "thickness":
        plan["geometry"].pop("thickness_mm")
    report = sdk.audit_process_plan(plan)
    if fault == "hash":
        plan["part_no"] = "altered"
    elif fault == "revision":
        report["target_revision_id"] = "altered"
    elif fault == "needs_review":
        assert report["status"] == fault
    elif fault == "forged_pass":
        report.update(status="pass", export_eligible=True)
    with pytest.raises(sdk.ExportBlockedError):
        sdk.export_gated_docx(plan, report, tmp_path / "blocked.docx",
                              template_path="missing.docx", work_dir=tmp_path / "work")
    assert not list(tmp_path.iterdir())


def make_plan(part, layout):
    plan = _make_base_plan()
    plan.update(geometry=part, nesting_layout=layout, auxiliaries=[
        dict(name="合成辅料甲", quota="1 g", calc_basis="合成示例 A"),
        dict(name="合成辅料乙", quota="2 g", calc_basis="合成示例 B"),
    ])
    plan["operations"][0].update(steps=["核对图号", "复查尺寸"], risks=["检查孔缘"])
    return plan


def inspect_docx(path, report, receipt):
    from zipfile import ZipFile
    from docx import Document
    from PIL import Image
    from io import BytesIO

    assert receipt["output_bytes"] == path.stat().st_size > 0
    assert receipt["output_sha256"] == sha256(path.read_bytes()).hexdigest()
    assert receipt["payload_hash"] == report["target_payload_hash"]
    assert receipt["operation_card_count"] == 4
    assert receipt["residual_placeholder_count"] == 0
    doc = Document(path)
    assert len(doc.inline_shapes) == receipt["embedded_image_count"] == 5
    assert len(doc.tables) == 12 and len(doc.tables[2].rows) == 5
    assert [len(t.rows) for t in doc.tables[3].cell(0, 0).tables] == [3, 3]
    with ZipFile(path) as z:
        for item in z.namelist():
            if item.endswith(".xml"):
                xml = z.read(item).decode()
                assert "{{" not in xml and "{%" not in xml
            if item.startswith("word/media/"):
                Image.open(BytesIO(z.read(item))).verify()
        body = z.read("word/document.xml").decode()
        for value in ("核对图号", "检查孔缘", "合成辅料乙", "0-1000mm", "终检", "rev-001"):
            assert value in body
        assert "模板使用提示" not in body and "示例：激光下料" not in body


def test_bracket_to_word(bracket, tmp_path):
    register(bracket)
    part = sdk.parse_dxf_2d(**bracket)
    layout = sdk.optimize_sheet_nesting(part["outer"], holes=part["circle_holes"] + part["slot_cutouts"])
    assert layout["validation"]["valid"] and layout["placed_count"] >= 30
    assert layout["net_utilization_pct"] == pytest.approx(
        part["net_area_mm2"] * layout["placed_count"] / 5000)
    plan = make_plan(part, layout)
    report = sdk.audit_process_plan(plan)
    assert report["status"] == "pass"
    path = tmp_path / "spec.docx"
    receipt = sdk.export_gated_docx(plan, report, path, parsed=part, nesting=layout)
    inspect_docx(path, report, receipt)
    path.unlink()
    print(layout["strategy"], layout["placed_count"], layout["bbox_utilization_pct"],
          layout["net_utilization_pct"], report["status"], receipt)


def test_wave2a_parity(bracket, tmp_path, offline_env, rpc):
    import json
    import subprocess
    import sys
    from jsonschema import Draft202012Validator

    descriptors = {item["name"]: item for item in handshake(rpc)}

    def compare(tool, **args):
        name = tool.__name__
        path = tmp_path / "arguments.json"
        path.write_text(json.dumps(args, ensure_ascii=False), encoding="utf-8")
        results = []
        for mode in ("sdk", "cli", "mcp"):
            target = tmp_path / "parity.docx"
            if mode == "sdk":
                value = tool(**args)
            elif mode == "cli":
                cmd = [sys.executable, "-m", "aerosheet", name.replace("_", "-"), "--input", str(path)]
                value = json.loads(subprocess.check_output(cmd, cwd=PROJECT_ROOT, env=offline_env, timeout=15))
            else:
                reply = rpc(request("tools/call", {"name": name, "arguments": args}))
                result = reply["result"]
                value = result["structuredContent"]
                assert not result["isError"] and json.loads(result["content"][0]["text"]) == value
            Draft202012Validator(descriptors[name]["outputSchema"]).validate(value)
            if tool is sdk.export_gated_docx:
                inspect_docx(target, args["audit_report"], value)
                target.unlink()
            results.append(value)
        assert results[0] == results[1] == results[2]
        return results[0]

    assert compare(sdk.validate_knowledge_db, db_bundle=sdk.load_seed_db())["valid"]
    register(bracket)
    part = compare(sdk.parse_dxf_2d, **bracket)
    layout = compare(sdk.optimize_sheet_nesting, part_polygon=part["outer"], allow_rotation=True,
                     holes=part["circle_holes"] + part["slot_cutouts"], target_quantity=10)
    plan = make_plan(part, layout)
    compare(sdk.export_gated_docx, plan=plan, audit_report=sdk.audit_process_plan(plan),
            out_docx_path=str(tmp_path / "parity.docx"), work_dir=None)
    for option in ({"allow_rotation": 1}, {"kerf_mm": False}, {"target_quantity": 1.5},
                   {"holes": {}}, {"unexpected": None}):
        msg = {"name": "optimize_sheet_nesting", "arguments": {"part_polygon": part["outer"], **option}}
        assert rpc(request("tools/call", msg))["error"]["code"] == -32602


@pytest.mark.parametrize("material", [None, "", "UNLISTED"])
def test_arc_and_line_unknown_material(tmp_path, material):
    doc = ezdxf.new(units=ezdxf.units.MM)
    space = doc.modelspace()
    space.add_line((0, -10), (30, -10))
    space.add_arc((30, 0), 10, 270, 90)
    space.add_line((30, 10), (0, 10))
    space.add_arc((0, 0), 10, 90, 270)
    path = tmp_path / "capsule.dxf"
    doc.saveas(path)
    part = sdk.parse_dxf_2d(path, material=material, thickness_mm=1)
    assert part["material_status"] == "unknown"
    assert part["mass_g"] is part["density_g_cm3"] is None
    assert part["error_code"] == "UNKNOWN_MATERIAL_GRADE"
    assert part["net_area_mm2"] == pytest.approx(600 + 100 * pi, rel=0.0001)
    assert (part["bbox_w_mm"], part["bbox_h_mm"]) == (50, 20)
    assert part["is_estimated"] and not part["sharp_corners"]


@pytest.mark.parametrize("fault", ["units", "open", "thickness", "negative", "outside", "two_parts"])
def test_invalid_geometry_or_inputs(tmp_path, fault):
    doc = ezdxf.new(units=ezdxf.units.MM)
    space = doc.modelspace()
    space.add_circle((0, 0), 10)
    if fault == "units":
        doc.header["$INSUNITS"] = 0
    elif fault == "open":
        space.add_line((0, 0), (3, 2))
    elif fault in ("outside", "two_parts"):
        space.add_circle((10 if fault == "outside" else 30, 0), 2)
    path = tmp_path / "invalid.dxf"
    doc.saveas(path)
    thickness = {"negative": -1, "thickness": None}.get(fault, 1.5)
    with pytest.raises(ValueError):
        sdk.parse_dxf_2d(path, material="TC4", thickness_mm=thickness)


def test_export_rejects_incomplete_or_replaced_attachments(bracket, tmp_path):
    register(bracket)
    part = sdk.parse_dxf_2d(**bracket)
    layout = sdk.optimize_sheet_nesting(part["outer"], target_quantity=1)
    plan = make_plan(part, layout)
    report = sdk.audit_process_plan(plan)
    for change in (dict(parsed={}), dict(parsed={**part, "mass_g": 123}), dict(nesting={}),
                   dict(nesting={**layout, "placed_count": 99})):
        with pytest.raises(sdk.ExportBlockedError):
            sdk.export_gated_docx(plan, report, tmp_path / "blocked.docx", **change)
        assert not list(tmp_path.glob("*.docx"))


def test_short_plan_images_and_integrity(bracket, tmp_path):
    from docx import Document
    from PIL import Image

    register(bracket)
    part = sdk.parse_dxf_2d(**bracket)
    layout = sdk.optimize_sheet_nesting(part["outer"], holes=part["circle_holes"] + part["slot_cutouts"],
                                        target_quantity=1)
    for render, data in ((sdk.render_part_sketch_png, part), (sdk.render_layout_png, layout)):
        output = tmp_path / (render.__name__ + ".png")
        render(data, output)
        with Image.open(output) as image:
            assert image.format == "PNG" and image.width > 1000
            image.verify()

    plan = make_plan(part, layout)
    plan["operations"] = plan["operations"][:1]
    path = tmp_path / "short.docx"
    result = sdk.export_gated_docx(plan, sdk.audit_process_plan(plan), path)
    doc = Document(path)
    assert result["operation_card_count"] == 1 and len(doc.tables) == 6
    assert len(doc.inline_shapes) == 2
    assert doc.sections[0].page_width.mm == pytest.approx(297, abs=0.02)
    assert doc.sections[0].page_height.mm == pytest.approx(210, abs=0.02)
    path.unlink()
    plan["operations"][0]["risks"] = ["{{unresolved}}"]
    with pytest.raises(sdk.ExportBlockedError):
        sdk.export_gated_docx(plan, sdk.audit_process_plan(plan), path)
    assert not path.exists()


def test_mcp_gate_rejection_and_recovery(tmp_path, rpc):
    handshake(rpc)
    plan = _make_base_plan()
    report = sdk.audit_process_plan(plan)
    report["target_payload_hash"] = "0" * 64
    args = dict(plan=plan, audit_report=report, out_docx_path=str(tmp_path / "blocked.docx"))
    msg = {"name": "export_gated_docx", "arguments": args}
    assert rpc(request("tools/call", msg))["error"]["code"] == -32001
    assert rpc(request("ping"))["result"] == {}
    assert not list(tmp_path.iterdir())


def test_non_finite_layout_and_wrong_thickness_block(tmp_path):
    plan = _make_base_plan()
    plan["thickness_mm"] = -1
    report = sdk.audit_process_plan(plan)
    assert report["status"] != "pass"
    with pytest.raises(sdk.ExportBlockedError):
        sdk.export_gated_docx(plan, report, tmp_path / "invalid.docx")
    layout = plan["nesting_layout"]
    layout["kerf_mm"] = float("nan")
    assert not sdk.validate_sheet_layout(layout)["valid"]
    assert not list(tmp_path.iterdir())
