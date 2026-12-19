"""W3-0A: isolation, document release policy and P4 public contracts."""

from hashlib import sha256
import json
import subprocess
import sys
from zipfile import ZipFile

from docx import Document
import pytest
from jsonschema import Draft202012Validator
from test_mcp_c3_parity import PROJECT_ROOT, SRC_ROOT, handshake, offline_env, request, rpc
from test_wave2c_platform import mounted
from test_p0_regressions import _make_base_plan
from test_wave2a_e2e import bracket
from test_wave2b_e2e import pilot, sample

import aerosheet as sdk
from aerosheet.contracts import tool_json
from aerosheet.sample_registry import output_path, read_only_assets

TEMPLATE = "templates/航空发动机钣金工艺规程书_标准模板.docx"
ARCHIVE = PROJECT_ROOT / "legacy_demo"


def test_template_isolation():
    manifest = json.loads((PROJECT_ROOT / "data/read_only_assets.json").read_text("utf-8"))
    assert manifest == {"legacy_root": ARCHIVE.name, "spec_template": TEMPLATE}
    archive, template = read_only_assets()
    assert (archive, template) == (ARCHIVE, PROJECT_ROOT / TEMPLATE)
    raw = template.read_bytes()
    assert len(raw) == 133059
    assert sha256(raw).hexdigest() == "edf4620821aa3aa22abeabe473ed35de7f2287d0a22cf79441b112635664db59"
    for module in SRC_ROOT.rglob("*.py"):
        assert ARCHIVE.name not in module.read_text("utf-8").lower()
    for root in (archive, template.parent):
        with pytest.raises(ValueError):
            output_path(root / "new.docx", ".docx")


def test_forbidden_inputs(tmp_path):
    plan = _make_base_plan()
    with pytest.raises(sdk.ExportBlockedError):
        sdk.export_gated_docx(plan, sdk.audit_process_plan(plan), tmp_path / "blocked.docx",
                              template_path=ARCHIVE / TEMPLATE)
    for parse in (sdk.parse_dxf_2d, sdk.parse_step_3d):
        with pytest.raises(ValueError, match="forbidden"):
            parse(ARCHIVE / "missing")
    assert not list(tmp_path.iterdir())


def production_plan():
    return dict(_make_base_plan(), run_mode="production", source="measured", part_no="B-01")


def assert_blocked(plan, folder, status="needs_review", **kwargs):
    report = sdk.audit_process_plan(plan)
    assert report["status"] == status and not report["export_eligible"]
    assert not sdk.authorize_spec_export(plan, report)["authorized"]
    with pytest.raises(sdk.ExportBlockedError):
        sdk.export_gated_docx(plan, report, folder / "rejected.docx", **kwargs)
    assert not list(folder.glob("*.docx"))
    return report


@pytest.mark.parametrize("scope", ["plan", "geometry", "developed_blank", "nesting_layout", "aux"])
def test_production_estimated(tmp_path, scope):
    plan = production_plan()
    targets = dict(plan=plan, geometry=plan["geometry"], nesting_layout=plan["nesting_layout"],
                   developed_blank=plan["geometry"].setdefault("developed_blank", {}),
                   aux=plan.setdefault("auxiliaries", [{"quota": "2 g"}])[0])
    targets[scope]["is_estimated"] = True
    report = assert_blocked(plan, tmp_path)
    assert report["is_estimated"]
    assert any(f["code"] == "PRODUCTION_ESTIMATED_VALUE_REQUIRES_REVIEW" for f in report["findings"])


@pytest.mark.parametrize("field,value", [
    ("source", "Synthetic_fixture"), ("geometry", {"source": "合成"}),
    ("knowledge_source", "synthetic_process_graph"), ("auxiliaries", [{"calc_basis": "合成定额"}]),
    ("standards", [{"id": "SYN-05"}]), ("std_ref", "synthetic"), ("operations", {"std_ref": "SYN-03"}),
])
def test_production_synthetic(tmp_path, field, value):
    plan = production_plan()
    if field == "geometry":
        plan[field].update(value)
    elif field == "operations":
        plan[field][0].update(value)
    else:
        plan[field] = value
    report = assert_blocked(plan, tmp_path)
    assert any(f["code"] == "PRODUCTION_SYNTHETIC_DATA_BLOCKED" for f in report["findings"])
    plan["material"] = "?"
    assert_blocked(plan, tmp_path, "unknown")
    plan["gauges"] = []
    assert_blocked(plan, tmp_path, "fail")


@pytest.mark.parametrize("mode", [None, "Production", []])
def test_unknown_mode(tmp_path, mode):
    report = assert_blocked(dict(production_plan(), run_mode=mode), tmp_path, "unknown")
    assert report["findings"][0]["level"] == 1


def test_kg_production(sample, tmp_path):
    result = sdk.plan_process_from_kg(sdk.parse_step_3d(**sample, material="GH4169"),
                                      run_mode="production")
    plan = result["plan"]
    assert plan["run_mode"] == "production"
    report = assert_blocked(plan, tmp_path)
    assert report["is_estimated"]
    assert {f["code"] for f in report["findings"]} == {
        "PRODUCTION_SYNTHETIC_DATA_BLOCKED", "PRODUCTION_ESTIMATED_VALUE_REQUIRES_REVIEW"}


WATERMARK = "合成验证数据·非生产签发"


def rendered(plan, tmp_path, marked=True):
    path = tmp_path / "test.docx"
    report = sdk.audit_process_plan(plan)
    assert report["status"] == "pass"
    receipt = sdk.export_gated_docx(plan, report, path)
    assert sdk.export_gated_docx(plan, report, path) == receipt
    doc = Document(path)
    for text in (doc.paragraphs[0].text, doc.sections[0].header.paragraphs[0].text,
                 doc.core_properties.subject, doc.core_properties.comments):
        assert (WATERMARK in text) is marked
    with ZipFile(path) as z:
        for name in z.namelist():
            if name.endswith(".xml"):
                xml = z.read(name).decode()
                assert "{{" not in xml and "{%" not in xml
                if not marked:
                    assert WATERMARK not in xml
        return z.read("word/document.xml").decode()


def test_measured_production(tmp_path):
    assert "（估算）" not in rendered(production_plan(), tmp_path, False)


def test_cylinder_marking(pilot, tmp_path):
    plan = pilot["plan"]
    assert plan["run_mode"] == "synthetic"
    xml = rendered(plan, tmp_path)
    for value in ("496.371639 mm", "140 mm", "69492.029497 mm²", "1272.743279 mm", "77.83%"):
        assert value + "（估算）" in xml
    for quota in ("10 g", "5 L", "3 g"):
        assert quota + "（合成估算）" in xml


def test_bracket_marking(bracket, tmp_path):
    from test_wave2a_e2e import make_plan, register
    register(bracket)
    part = sdk.parse_dxf_2d(**bracket)
    plan = make_plan(part, sdk.optimize_sheet_nesting(part["outer"]))
    xml = rendered(plan, tmp_path)
    assert "1 g（合成估算）" in xml and "2 g（合成估算）" in xml
    assert "%（估算）" in xml


def test_arc_estimates(tmp_path):
    import ezdxf
    doc = ezdxf.new(units=ezdxf.units.MM)
    doc.modelspace().add_lwpolyline([(0, 0, 1), (20, 0, 1)], format="xyb", close=True)
    path = tmp_path / "arc.dxf"
    doc.saveas(path)
    part = sdk.parse_dxf_2d(path, material="TC4", thickness_mm=1.5)
    assert part["is_estimated"]
    plan = dict(production_plan(), geometry=part)
    assert_blocked(plan, tmp_path)
    xml = rendered(dict(plan, run_mode="synthetic"), tmp_path)
    for field, unit in (("net_area_mm2", "mm²"), ("total_cut_perimeter_mm", "mm"),
                        ("total_surface_area_mm2", "mm²"), ("volume_mm3", "mm³"), ("mass_g", "g")):
        value = f"{part[field]:.6f}".rstrip("0").rstrip(".")
        assert value + " " + unit + "（估算）" in xml


def test_hash_bound_estimates_not_omitted_in_production(tmp_path):
    from aerosheet.contracts import compute_payload_hash
    plan = production_plan()
    part = dict(plan["geometry"], is_estimated=True)
    plan["parsed_hash"] = compute_payload_hash(part)
    with pytest.raises(sdk.ExportBlockedError):
        sdk.export_gated_docx(plan, sdk.audit_process_plan(plan), tmp_path / "blocked.docx", parsed=part)
    assert not list(tmp_path.iterdir())


def test_append_redact_replay_and_tamper(tmp_path):
    from aerosheet_platform.session_replay import record_session_event, replay_session
    opts = dict(session_id="review-1", log_dir=tmp_path)
    path = tmp_path / "review-1.jsonl"
    secret = "sensitive-fixture"
    details = {"api_key": secret, "nested": [{"token": secret, "Password": secret}],
               "authorization": "Bearer " + secret, "cookie": secret, "credential": secret,
               "clientSecret": secret, "HTTPS_PROXY": "http://proxy.internal:8080",
               "paths": ["/Users/person/work", "file=/home/person/test",
                         r"C:\person\sheet", r"\\person\share\data", "127.0.0.1:10808"],
               "message": "token=" + secret, "safe": "支架"}
    before = b""
    prev = "0" * 64
    for i, (kind, fields) in enumerate([
        ("tool_call", dict(revision_id="R1", tool_name="parse_dxf_2d", details=details)),
        ("audit", dict(audit_status="pass", payload_hash="a" * 64, revision_id="R2")),
        ("export_gate", dict(authorized=False, run_mode="production")),
        ("export_docx", dict(tool_name="/home/person/tool", details={"result": "blocked"})),
    ], 1):
        event = record_session_event(**opts, event_type=kind, **fields)
        raw = path.read_bytes()
        assert raw.startswith(before) and len(raw.splitlines()) == i
        assert event == json.loads(raw.splitlines()[-1])
        assert event["seq"] == i and event["prev_event_hash"] == prev
        prev, before = event["event_hash"], raw
    result = replay_session(**opts)
    assert result == replay_session(**opts)
    assert result["chain_valid"] and not result["integrity_errors"] and result["event_count"] == 4
    assert result["latest_revision_id"] == "R2" and result["latest_audit_status"] == "pass"
    assert result["latest_export_authorized"] is False and len(result["replay_digest"]) == 64
    assert result["event_type_counts"] == dict(tool_call=1, audit=1, export_gate=1, export_docx=1)
    for text in (raw.decode(), json.dumps(result, ensure_ascii=False)):
        for sensitive in (secret, "/Users/", "/home/", "person", "proxy.internal", "127.0.0.1", "10808"):
            assert sensitive not in text
        for marker in ("[REDACTED]", "[REDACTED_PATH]", "[REDACTED_PROXY]", "支架"):
            assert marker in text
    tampered = raw.replace(b'"pass"', b'"fail"').replace(b'"R2"', b'"/home/person/secret"')
    path.write_bytes(tampered)
    bad = replay_session(**opts)
    assert not bad["chain_valid"] and bad["integrity_errors"] and "person" not in str(bad)
    assert bad["replay_digest"] != result["replay_digest"]
    with pytest.raises(ValueError):
        record_session_event(**opts, event_type="session_note")
    assert path.read_bytes() == tampered
    for corrupt in (raw.split(b"\n", 1)[1], raw[:-1], b"invalid\n", b"\xff\n"):
        path.write_bytes(corrupt)
        assert not replay_session(**opts)["chain_valid"]


def test_log_boundary(tmp_path):
    from aerosheet_platform.session_replay import record_session_event, replay_session
    for sid in ("../x", "", "x/y", "x" * 65, "x\n"):
        with pytest.raises(ValueError):
            record_session_event(sid, "audit", log_dir=tmp_path)
    with pytest.raises(ValueError):
        record_session_event("a", "unexpected", log_dir=tmp_path)
    for folder in (tmp_path / "..", ARCHIVE, PROJECT_ROOT / "src", PROJECT_ROOT / "templates"):
        with pytest.raises(ValueError):
            record_session_event("a", "audit", log_dir=folder)
    assert not list(tmp_path.iterdir())
    link = tmp_path / "x.jsonl"
    link.symlink_to(tmp_path / "other.jsonl")
    with pytest.raises(ValueError):
        record_session_event("x", "audit", log_dir=tmp_path)
    with pytest.raises(ValueError):
        replay_session("x", log_dir=tmp_path)
    assert not link.exists()


def test_concurrent_appends(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    from aerosheet_platform.session_replay import record_session_event, replay_session

    def append(n):
        return record_session_event("s", "session_note", details={"n": n}, log_dir=tmp_path)
    with ThreadPoolExecutor(max_workers=4) as pool:
        events = list(pool.map(append, range(12)))
    assert sorted(e["seq"] for e in events) == list(range(1, 13))
    assert replay_session("s", log_dir=tmp_path)["chain_valid"]


def test_replay_stdio_bytes(mounted, rpc, offline_env, tmp_path):
    import aerosheet_platform as platform

    tools = {t["name"]: t for t in handshake(rpc)}
    assert len(tools) == (20 if mounted else 14)
    names = ("record_session_event", "replay_session")
    if not mounted:
        assert set(tools).isdisjoint(names)
        return
    registry = platform.get_tool_skill_registry()["tools"]
    assert {t["name"] for t in registry if t["category"] == "P4_session_replay"} == set(names)
    args_file = tmp_path / "args.json"
    for name in names:
        tool = tools[name]
        for key in ("inputSchema", "outputSchema"):
            Draft202012Validator.check_schema(tool[key])
        outputs = []
        # Each transport owns an independent log with the same initial contents.
        for mode in ("sdk", "cli", "mcp"):
            args = dict(session_id="pilot", log_dir=str(tmp_path / mode))
            if name == "record_session_event":
                args.update(event_type="tool_call", tool_name="parse_step_3d",
                            details={"nested": {"token": "fixture-secret"}, "ref": "筒体"})
            Draft202012Validator(tool["inputSchema"]).validate(args)
            if mode == "sdk":
                payload = tool_json(getattr(platform, name)(**args)).encode()
            elif mode == "cli":
                args_file.write_bytes(tool_json(args).encode())
                cmd = [sys.executable, "-m", "aerosheet", name.replace("_", "-"), "--input", args_file]
                raw = subprocess.check_output(cmd, cwd=PROJECT_ROOT, env=offline_env, timeout=15)
                payload = raw.removesuffix(b"\n")
            else:
                msg = request("tools/call", {"name": name, "arguments": args})
                result = rpc(msg)["result"]
                payload = result["content"][0]["text"].encode()
                assert not result["isError"] and tool_json(result["structuredContent"]).encode() == payload
            assert str(tmp_path).encode() not in payload and b"fixture-secret" not in payload
            Draft202012Validator(tool["outputSchema"]).validate(json.loads(payload))
            outputs.append(payload)
        assert outputs[0] == outputs[1] == outputs[2]


def test_p4_safe_identifiers_and_recursive_redaction(tmp_path):
    from aerosheet_platform import record_session_event, replay_session
    args = dict(session_id="task-01", log_dir=tmp_path)
    event = record_session_event(**args, event_type="session_note", revision_id="task-02",
                                 details={"HTTP_PROXY": "http://relay.internal:80",
                                          "safe": ["task-03", {"apiKey": "private-value"}],
                                          "text": "Bearer private-value"})
    assert event["revision_id"] == "task-02"
    assert event["details"] == {"HTTP_PROXY": "[REDACTED_PROXY]",
                                "safe": ["task-03", {"apiKey": "[REDACTED]"}],
                                "text": "[REDACTED]"}
    assert replay_session(**args)["events"] == [event]


def test_p4_hash_and_sequence_checks(tmp_path):
    from aerosheet_platform import record_session_event, replay_session
    args = dict(session_id="trial", log_dir=tmp_path)
    event = record_session_event(**args, event_type="audit", audit_status="pass")
    path = tmp_path / "trial.jsonl"
    raw = path.read_bytes()
    digest = event.pop("event_hash")
    data = json.dumps(event, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    assert sha256(data).hexdigest() == digest
    for key, old, new in (("event hash", b'"pass"', b'"fail"'), ("sequence", b'"seq":1', b'"seq":2'),
                          ("previous hash", b"0" * 64, b"1" * 64)):
        path.write_bytes(raw.replace(old, new))
        result = replay_session(**args)
        assert not result["chain_valid"] and key in result["integrity_errors"][0]
