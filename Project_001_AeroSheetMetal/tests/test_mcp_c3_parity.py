"""C3: exercise the public SDK, CLI and live MCP pipes without a DSH host."""

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from threading import Timer

import pytest
from jsonschema import Draft202012Validator
from test_p0_regressions import _make_base_plan, _make_rect

from aerosheet import (
    TOOL_VERSION,
    audit_process_plan,
    authorize_spec_export,
    resolve_material,
    validate_sheet_layout,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = PROJECT_ROOT / "src"
CONFIG = PROJECT_ROOT / "config"
VERSIONS = ("2024-11-05", "2025-03-26", "2025-06-18", "2025-11-25", "2026-07-28")


@pytest.fixture
def offline_env():
    # Only the absolute Python executable is needed. No host binaries or Node modules.
    env = {key: value for key, value in os.environ.items() if not key.startswith("DSH_")}
    env.update(PYTHONPATH=str(SRC_ROOT), PYTHONUTF8="1", PYTHONNOUSERSITE="1",
               PATH="", NODE_PATH="")
    for command in ("dsh", "node", "npx"):
        assert shutil.which(command, path=env["PATH"]) is None
    return env


@pytest.fixture
def rpc(offline_env):
    with subprocess.Popen(
        [sys.executable, "-m", "aerosheet.mcp_server"],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        cwd=PROJECT_ROOT, text=True, encoding="utf-8", env=offline_env,
    ) as proc:
        # Bound blocking readline even on platforms where select cannot poll pipes.
        watchdog = Timer(30, proc.kill)
        watchdog.start()

        def exchange(message):
            raw = isinstance(message, str)
            line = message if raw else json.dumps(message, ensure_ascii=False)
            proc.stdin.write(line + "\n")
            proc.stdin.flush()
            if not raw and "id" not in message:
                return  # The next response ID and the EOF check detect stray output.
            response = proc.stdout.readline()
            assert response, "Server closed stdout before replying"
            reply = json.loads(response)
            assert reply["jsonrpc"] == "2.0"
            assert reply["id"] == (None if raw else message["id"])
            assert ("result" in reply) != ("error" in reply)
            return reply

        try:
            yield exchange
            stdout, stderr = proc.communicate(timeout=5)
            assert proc.returncode == 0, stderr
            assert stdout == stderr == ""
        finally:
            watchdog.cancel()
            if proc.poll() is None:
                proc.kill()


def request(method, params=None, request_id=1):
    msg = {"jsonrpc": "2.0", "method": method, "id": request_id}
    if params is not None:
        msg["params"] = params
    return msg


def handshake(rpc, version=VERSIONS[-1]):
    params = {
        "protocolVersion": version,
        "capabilities": {},
        "clientInfo": {"name": "c3-test", "version": "1"},
    }
    info = rpc(request("initialize", params, 0))["result"]
    assert info["protocolVersion"] == (version if version in VERSIONS else VERSIONS[-1])
    assert info["serverInfo"] == {"name": "aerosheet-l1-mcp", "version": TOOL_VERSION}
    assert info["capabilities"] == {"tools": {"listChanged": False}}
    assert info["instructions"].strip()
    rpc({"jsonrpc": "2.0", "method": "notifications/initialized"})
    assert rpc(request("ping", request_id="ping"))["result"] == {}
    return rpc(request("tools/list", request_id=2))["result"]["tools"]


@pytest.mark.parametrize("version", [*VERSIONS, "2099-01-01"])
def test_handshake_and_tool_schemas_without_dsh(rpc, version):
    tools = handshake(rpc, version)
    expected = {
        "resolve_material": ["grade"],
        "validate_sheet_layout": ["layout"],
        "audit_process_plan": ["plan"],
        "authorize_spec_export": ["plan", "audit_report"],
        "validate_knowledge_db": ["db_bundle"],
        "compute_blank_allowance": [],
        "query_process_knowledge": [],
        "summarize_knowledge_stats": [],
        "parse_dxf_2d": ["dxf_path"],
        "parse_step_3d": ["step_path"],
        "project_hlr_section": ["step_path"],
        "plan_process_from_kg": ["geometry"],
        "optimize_sheet_nesting": ["part_polygon"],
        "export_gated_docx": ["plan", "audit_report", "out_docx_path"],
    }
    assert len(tools) == len(expected)
    assert {tool["name"] for tool in tools} == set(expected)
    for tool in tools:
        schema = tool["inputSchema"]
        Draft202012Validator.check_schema(schema)
        Draft202012Validator.check_schema(tool["outputSchema"])
        assert schema["type"] == "object"
        assert schema["required"] == expected[tool["name"]]
        assert set(schema["required"]) <= schema["properties"].keys()


@pytest.fixture
def parity(rpc, offline_env, tmp_path):
    handshake(rpc)
    request_id = 2

    def check(tool, **arguments):
        nonlocal request_id
        request_id += 1
        sdk = tool(**arguments)

        def write_input(key):
            path = tmp_path / f"{key}.json"
            path.write_text(json.dumps(arguments[key], ensure_ascii=False), encoding="utf-8")
            return str(path)

        if tool is resolve_material:
            args = ["resolve-material", "--grade", arguments["grade"]]
        elif tool is validate_sheet_layout:
            args = ["validate-nesting", "--input", write_input("layout")]
        elif tool is audit_process_plan:
            args = ["audit", "--input", write_input("plan")]
        else:
            assert tool is authorize_spec_export
            args = ["check-export-gate", "--plan", write_input("plan"),
                    "--audit", write_input("audit_report")]
        cli = subprocess.run(
            [sys.executable, "-m", "aerosheet", *args],
            capture_output=True, text=True, encoding="utf-8", check=True,
            cwd=PROJECT_ROOT, env=offline_env, timeout=15,
        )
        params = {"name": tool.__name__, "arguments": arguments}
        mcp = rpc(request("tools/call", params, request_id))["result"]
        assert mcp["isError"] is False
        block, = mcp["content"]
        assert block["type"] == "text"
        assert sdk == json.loads(cli.stdout) == mcp["structuredContent"] == json.loads(block["text"])
        return sdk

    return check


def test_pass_and_revision_hash_gate(parity):
    plan = _make_base_plan()
    assert parity(resolve_material, grade=plan["material"])["known"] is True
    report = parity(audit_process_plan, plan=plan)
    assert report["status"] == "pass"
    assert parity(authorize_spec_export, plan=plan, audit_report=report)["authorized"] is True

    plan["geometry"]["bbox_w_mm"] = 185.0
    gate = parity(authorize_spec_export, plan=plan, audit_report=report)
    assert gate["authorized"] is False
    assert "PAYLOAD_HASH_MISMATCH" in gate["block_reasons"]


@pytest.mark.parametrize("code", [
    "GAUGE_RANGE_OVERFLOW",
    "NO_AVAILABLE_CALIPER",
    "PROCESS_SEQUENCE_VIOLATION",
    "UNKNOWN_MATERIAL_GRADE",
])
def test_p0_audit_and_export_block(parity, code):
    plan = _make_base_plan()
    expected_status = "fail"
    if code == "GAUGE_RANGE_OVERFLOW":
        plan["geometry"]["bbox_w_mm"] = 1001.0
        plan["nesting_layout"] = None
    elif code == "NO_AVAILABLE_CALIPER":
        plan["gauges"] = [{"id": "M-01", "type": "micrometer", "max_range_mm": 25.0}]
    elif code == "PROCESS_SEQUENCE_VIOLATION":
        plan["operations"][1:3] = [
            {"op_no": "10", "code": "hot_forming", "name": "热成形"},
            {"op_no": "15", "code": "anti_oxidation_coating", "name": "涂防氧化涂料"},
        ]
    else:
        plan["material"] = "MYSTERY-ALLOY-X99"
        material = parity(resolve_material, grade=plan["material"])
        assert material["error_code"] == code
        assert material["density_g_cm3"] is None
        expected_status = "unknown"

    report = parity(audit_process_plan, plan=plan)
    assert report["status"] == expected_status
    assert code in {finding["code"] for finding in report["findings"]}
    gate = parity(authorize_spec_export, plan=plan, audit_report=report)
    assert gate["authorized"] is False
    assert "AUDIT_STATUS_NOT_PASS" in gate["block_reasons"]


@pytest.mark.parametrize(("kerf", "second_x", "violation"), [
    (0.0, 10.0, "OVERLAP_DETECTED"),
    (0.15, 10.0, "OVERLAP_DETECTED"),
    (0.16, 10.0, "OVERLAP_DETECTED"),
    (0.0, 40.0, None),
    (0.15, 40.0, "KERF_VIOLATION"),
    (0.15, 40.15, None),
    (0.16, 40.15, "KERF_VIOLATION"),
    (0.16, 40.16, None),
])
def test_p0_overlap_and_kerf_spacing(parity, kerf, second_x, violation):
    layout = {
        "sheet_w_mm": 100.0,
        "sheet_h_mm": 100.0,
        "margin_mm": 0.0,
        "kerf_mm": kerf,
        "placements": [
            {"id": "A", "polygon": _make_rect(10.0, 10.0, 30.0, 20.0)},
            {"id": "B", "polygon": _make_rect(second_x, 10.0, 30.0, 20.0)},
        ],
    }
    result = parity(validate_sheet_layout, layout=layout)
    assert result["valid"] is (violation is None)
    assert [v["code"] for v in result["violations"]] == ([] if violation is None else [violation])


def test_discovery_probe_uses_initialize_fallback_and_exits(rpc):
    # The locked client's negotiation-lifecycle fixture starts a separate probe.
    assert rpc(request("server/discover"))["error"]["code"] == -32601


def test_jsonrpc_errors_and_recovery(rpc):
    handshake(rpc)
    rpc({"jsonrpc": "2.0", "method": "notifications/custom"})
    rpc({"jsonrpc": "2.0", "method": "ping"})
    for line in ("{", "NaN", '{"jsonrpc":"2.0","id":1,}'):
        assert rpc(line)["error"]["code"] == -32700
    for line in ("[]", "null", "{}", '{"method":"ping","id":1}'):
        assert rpc(line)["error"]["code"] == -32600
    assert rpc(request("unknown", request_id="absent"))["error"]["code"] == -32601
    for params in (
        [], {}, {"name": "unknown", "arguments": {}},
        {"name": "resolve_material", "arguments": []},
        {"name": "resolve_material", "arguments": {}},
        {"name": "resolve_material", "arguments": {"grade": 0}},
        {"name": "audit_process_plan", "arguments": {"plan": None}},
        {"name": "validate_sheet_layout", "arguments": {"layout": {"sheet_w_mm": "bad"}}},
        {"name": "authorize_spec_export", "arguments": {"plan": {}}},
    ):
        error = rpc(request("tools/call", params, "bad-params"))["error"]
        assert error["code"] == -32602
        assert error["message"]
    assert rpc(request("ping", request_id="alive"))["result"] == {}
    rpc({"jsonrpc": "2.0", "method": "notifications/initialized"})


def test_offline_lock_and_client_templates():
    def read_config(name):
        data = (CONFIG / name).read_bytes()
        text = data.decode("utf-8")
        assert text.endswith("\n") and "\r" not in text
        assert all(line == line.rstrip() for line in text.splitlines())
        assert not re.search(r"""(?:^|[\s"'=])(?:/|~[/\\]|[A-Za-z]:[/\\]|\\\\)""", text)
        assert "proxy" not in text.lower()
        return text

    lock = json.loads(read_config("dsh_lock.json"))
    assert lock["commit_sha"] == "d87fa15ef2c744cab21b4684eb7bd3d882c36a39"
    assert lock["license"]["spdx_id"] == "MIT"
    bridge = lock["mcp_client_bridge"]
    assert bridge["supported_protocol_versions"] == list(VERSIONS)
    assert bridge["sdk_dependency"] == "@modelcontextprotocol/client@2.2.0"

    example = json.loads(read_config("dsh_mcp_client.example.json"))
    assert example["name"] == bridge["package_name"] == "@deepseek-ai/dsh-mcp-client"
    root = "${WORKSPACE_ROOT}/Project_001_AeroSheetMetal"
    launch = {
        "command": "${AEROSHEET_PYTHON_BIN}",
        "args": ["-m", "aerosheet.mcp_server"],
        "cwd": root,
        "env": {"PYTHONPATH": root + "/src", "PYTHONUTF8": "1"},
    }
    assert example["mcpServers"] == {"aerosheet": launch}
    assert example["config"] == {
        "serverName": "aerosheet", "transport": "stdio", **launch, "toolCallTimeoutMs": 60000,
    }

    # Check the Cordis entry as text without adding a YAML dependency.
    patch = read_config("cordis.patch.example.yml")
    assert "://" not in patch
    lines = [line for line in patch.splitlines() if line and not line.startswith("#")]
    assert lines[:3] == ["- id: mcp-aerosheet", f"  name: '{example['name']}'", "  config:"]
    for key, value in example["config"].items():
        if key == "env":
            assert "    env:" in lines
            for var, setting in value.items():
                assert f"      {var}: '{setting}'" in lines
        else:
            scalar = json.dumps(value) if isinstance(value, list) else str(value)
            assert f"    {key}: {scalar}" in lines
