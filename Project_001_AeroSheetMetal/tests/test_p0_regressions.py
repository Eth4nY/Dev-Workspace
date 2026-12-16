"""C2 P0 regression suite, export gate, SDK/CLI/MCP parity, and R1-R8 static guards."""

from __future__ import annotations

import ast
import copy
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from aerosheet.audit import (
    ExportBlockedError,
    audit_process_plan,
    authorize_spec_export,
    export_process_spec,
)
from aerosheet.contracts import (
    AUDIT_STATUS_C2_MAP,
    AuditStatus,
    compute_payload_hash,
    validate_contract,
)
from aerosheet.materials import UnknownMaterialError, resolve_material, resolve_material_strict
from aerosheet.mcp_tools import call_tool, list_tools
from aerosheet.nesting import validate_sheet_layout

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = PROJECT_ROOT / "src"


def _make_rect(x: float, y: float, w: float, h: float) -> list[list[float]]:
    return [[x, y], [x + w, y], [x + w, y + h], [x, y + h]]


def _make_base_plan() -> dict[str, Any]:
    return {
        "revision_id": "rev-001",
        "part_no": "SYN-BRACKET-01",
        "part_type": "支架/加强件",
        "material": "TC4",
        "unit": "mm",
        "source": "synthetic_test_fixture",
        "is_estimated": False,
        "geometry": {
            "bbox_w_mm": 180.0,
            "bbox_h_mm": 90.0,
            "bbox_z_mm": 1.5,
            "thickness_mm": 1.5,
        },
        "gauges": [
            {"id": "G-01", "type": "caliper", "spec": "0-300mm", "max_range_mm": 300.0},
            {"id": "G-02", "type": "caliper", "spec": "0-1000mm", "max_range_mm": 1000.0},
        ],
        "operations": [
            {"op_no": "05", "code": "blanking", "name": "激光下料"},
            {"op_no": "10", "code": "anti_oxidation_coating", "name": "涂防氧化涂料"},
            {"op_no": "15", "code": "hot_forming", "name": "热成形"},
            {"op_no": "20", "code": "final_inspection", "name": "终检"},
        ],
        "nesting_layout": {
            "sheet_w_mm": 500.0,
            "sheet_h_mm": 300.0,
            "margin_mm": 10.0,
            "kerf_mm": 2.0,
            "placements": [
                {"id": "P1", "polygon": _make_rect(10.0, 10.0, 180.0, 90.0)},
                {"id": "P2", "polygon": _make_rect(192.0, 10.0, 180.0, 90.0)},
            ],
        },
    }


# ---------------------------------------------------------------------------
# P0-1: 跨度 1001 mm 超最大卡尺量程 (1000 mm) -> fail 并阻断导出
# ---------------------------------------------------------------------------
def test_p0_1_span_1001mm_exceeds_caliper_range_fails_and_blocks_export() -> None:
    plan = _make_base_plan()
    plan["geometry"]["bbox_w_mm"] = 1001.0
    plan["nesting_layout"] = None

    report = audit_process_plan(plan)
    validate_contract(report, "audit_report")

    assert report["status"] == AuditStatus.FAIL.value
    codes = {f["code"] for f in report["findings"]}
    assert "GAUGE_RANGE_OVERFLOW" in codes

    gate = authorize_spec_export(plan, report)
    assert gate["authorized"] is False
    with pytest.raises(ExportBlockedError):
        export_process_spec(plan, report)


# ---------------------------------------------------------------------------
# P0-2: 装备台账无可用卡尺 -> fail 并阻断导出（不得静默放行）
# ---------------------------------------------------------------------------
def test_p0_2_no_available_caliper_fails_and_blocks_export() -> None:
    plan = _make_base_plan()
    plan["gauges"] = [
        {"id": "M-01", "type": "micrometer", "spec": "0-25mm", "max_range_mm": 25.0}
    ]

    report = audit_process_plan(plan)
    validate_contract(report, "audit_report")

    assert report["status"] == AuditStatus.FAIL.value
    codes = {f["code"] for f in report["findings"]}
    assert "NO_AVAILABLE_CALIPER" in codes

    gate = authorize_spec_export(plan, report)
    assert gate["authorized"] is False
    with pytest.raises(ExportBlockedError):
        export_process_spec(plan, report)


# ---------------------------------------------------------------------------
# P0-3: 先热成形后涂防氧化涂料 -> fail 并阻断导出
# ---------------------------------------------------------------------------
def test_p0_3_hot_forming_before_coating_fails_and_blocks_export() -> None:
    plan = _make_base_plan()
    plan["operations"] = [
        {"op_no": "05", "code": "blanking", "name": "激光下料"},
        {"op_no": "10", "code": "hot_forming", "name": "热成形"},
        {"op_no": "15", "code": "anti_oxidation_coating", "name": "涂防氧化涂料"},
        {"op_no": "20", "code": "final_inspection", "name": "终检"},
    ]

    report = audit_process_plan(plan)
    validate_contract(report, "audit_report")

    assert report["status"] == AuditStatus.FAIL.value
    codes = {f["code"] for f in report["findings"]}
    assert "PROCESS_SEQUENCE_VIOLATION" in codes

    gate = authorize_spec_export(plan, report)
    assert gate["authorized"] is False
    with pytest.raises(ExportBlockedError):
        export_process_spec(plan, report)


# ---------------------------------------------------------------------------
# P0-4: 割缝边界 0 / 0.15 / 0.16 mm 排料碰撞检测 -> 不得在 <=0.15 mm 漏判重叠
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("kerf_mm", [0.0, 0.15, 0.16])
def test_p0_4_overlapping_placements_rejected_across_kerf_boundaries(kerf_mm: float) -> None:
    layout = {
        "sheet_w_mm": 100.0,
        "sheet_h_mm": 100.0,
        "margin_mm": 0.0,
        "kerf_mm": kerf_mm,
        "placements": [
            {"id": "A", "polygon": _make_rect(10.0, 10.0, 30.0, 20.0)},
            {"id": "B", "polygon": _make_rect(10.0, 10.0, 30.0, 20.0)},
        ],
    }

    result = validate_sheet_layout(layout)
    validate_contract(result, "nesting_validation")

    assert result["valid"] is False
    assert result["status"] == AuditStatus.FAIL.value
    codes = {v["code"] for v in result["violations"]}
    assert "OVERLAP_DETECTED" in codes


def test_p0_4_kerf_spacing_exact_boundaries_0_015_016() -> None:
    # Touching edges (distance == 0.0, zero overlap area)
    touching = {
        "sheet_w_mm": 100.0,
        "sheet_h_mm": 100.0,
        "margin_mm": 0.0,
        "kerf_mm": 0.0,
        "placements": [
            {"id": "A", "polygon": _make_rect(10.0, 10.0, 30.0, 20.0)},
            {"id": "B", "polygon": _make_rect(40.0, 10.0, 30.0, 20.0)},
        ],
    }
    assert validate_sheet_layout(touching)["valid"] is True

    touching_015 = copy.deepcopy(touching)
    touching_015["kerf_mm"] = 0.15
    res_015 = validate_sheet_layout(touching_015)
    assert res_015["valid"] is False
    assert "KERF_VIOLATION" in {v["code"] for v in res_015["violations"]}

    # Spaced by exactly 0.15 mm: valid for kerf=0.15, rejected for kerf=0.16
    spaced_015 = {
        "sheet_w_mm": 100.0,
        "sheet_h_mm": 100.0,
        "margin_mm": 0.0,
        "kerf_mm": 0.15,
        "placements": [
            {"id": "A", "polygon": _make_rect(10.0, 10.0, 30.0, 20.0)},
            {"id": "B", "polygon": _make_rect(40.15, 10.0, 30.0, 20.0)},
        ],
    }
    assert validate_sheet_layout(spaced_015)["valid"] is True

    spaced_015_for_016 = copy.deepcopy(spaced_015)
    spaced_015_for_016["kerf_mm"] = 0.16
    res_016 = validate_sheet_layout(spaced_015_for_016)
    assert res_016["valid"] is False
    assert "KERF_VIOLATION" in {v["code"] for v in res_016["violations"]}


# ---------------------------------------------------------------------------
# P0-5: 未知材料牌号 -> 返回 unknown/needs_review 或显式报错，严禁回退 TC4
# ---------------------------------------------------------------------------
def test_p0_5_unknown_material_never_falls_back_to_tc4() -> None:
    resolved = resolve_material("MYSTERY-ALLOY-X99")
    validate_contract(resolved, "material_resolution")

    assert resolved["known"] is False
    assert resolved["status"] in {AuditStatus.UNKNOWN.value, AuditStatus.NEEDS_REVIEW.value}
    assert resolved["material"] != "TC4"
    assert resolved["density_g_cm3"] is None
    assert resolved["error_code"] == "UNKNOWN_MATERIAL_GRADE"

    with pytest.raises(UnknownMaterialError):
        resolve_material_strict("MYSTERY-ALLOY-X99")

    plan = _make_base_plan()
    plan["material"] = "MYSTERY-ALLOY-X99"
    report = audit_process_plan(plan)
    assert report["status"] in {AuditStatus.UNKNOWN.value, AuditStatus.NEEDS_REVIEW.value}
    assert report["status"] != AuditStatus.PASS.value
    assert authorize_spec_export(plan, report)["authorized"] is False
    with pytest.raises(ExportBlockedError):
        export_process_spec(plan, report)


# ---------------------------------------------------------------------------
# Export gate: 四态严格门禁 + 版本哈希篡改拦截 + 正常通过放行
# ---------------------------------------------------------------------------
def test_export_gate_passes_valid_plan_and_blocks_hash_mismatch() -> None:
    plan = _make_base_plan()
    report = audit_process_plan(plan)

    assert report["status"] == AuditStatus.PASS.value
    assert report["target_payload_hash"] == compute_payload_hash(plan)
    assert AUDIT_STATUS_C2_MAP[report["status"]] == "passed"

    exported = export_process_spec(plan, report)
    assert exported["authorized"] is True
    assert exported["payload_hash"] == report["target_payload_hash"]

    # Mutate plan after audit -> hash mismatch must block export
    tampered = copy.deepcopy(plan)
    tampered["geometry"]["bbox_w_mm"] = 185.0
    gate = authorize_spec_export(tampered, report)
    assert gate["authorized"] is False
    assert "PAYLOAD_HASH_MISMATCH" in gate["block_reasons"]
    with pytest.raises(ExportBlockedError):
        export_process_spec(tampered, report)


    # All non-pass states must block formal export
    for blocked_state in (AuditStatus.FAIL.value, AuditStatus.UNKNOWN.value, AuditStatus.NEEDS_REVIEW.value):
        fake_report = copy.deepcopy(report)
        fake_report["status"] = blocked_state
        blocked_gate = authorize_spec_export(plan, fake_report)
        assert blocked_gate["authorized"] is False
        assert "AUDIT_STATUS_NOT_PASS" in blocked_gate["block_reasons"]


# ---------------------------------------------------------------------------
# R8 / C3: SDK、CLI、MCP 同输入同输出（无 DSH 依赖）
# ---------------------------------------------------------------------------
def test_sdk_cli_mcp_parity_without_dsh(tmp_path: Path) -> None:
    plan = _make_base_plan()
    plan_file = tmp_path / "plan.json"
    plan_file.write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")

    sdk_res = audit_process_plan(plan)
    mcp_tools = {t["name"] for t in list_tools()}
    assert {"audit_process_plan", "validate_sheet_layout", "resolve_material", "authorize_spec_export"} <= mcp_tools
    mcp_res = call_tool("audit_process_plan", {"plan": plan})

    cli_env = {**os.environ, "PYTHONPATH": str(SRC_ROOT)}
    cli_proc = subprocess.run(
        [sys.executable, "-m", "aerosheet", "audit", "--input", str(plan_file)],
        capture_output=True,
        text=True,
        check=True,
        env=cli_env,
    )
    cli_res = json.loads(cli_proc.stdout)

    assert sdk_res == mcp_res == cli_res


# ---------------------------------------------------------------------------
# R1 / R5 / R7 / R8: 静态红线守卫（src/ 禁引用 legacy_demo / DSH / 绝对路径）
# ---------------------------------------------------------------------------
def test_architecture_red_lines_r1_r5_r7_static_guard() -> None:
    forbidden_modules = {"legacy_demo", "flask", "dsh", "cordis"}
    abs_path_re = re.compile(r"(?:^|[\s\"'])/(?:Users|home)/|[A-Za-z]:\\")

    py_files = sorted(SRC_ROOT.rglob("*.py"))
    assert py_files, "src/ must contain Python modules"

    for py_file in py_files:
        content = py_file.read_text(encoding="utf-8")
        assert "\r" not in content, f"CRLF detected in {py_file}"
        assert not abs_path_re.search(content), f"Hardcoded absolute path in {py_file}"
        assert "127.0.0.1:10808" not in content, f"Forbidden default proxy in {py_file}"

        tree = ast.parse(content, filename=str(py_file))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    top = alias.name.split(".")[0]
                    assert top not in forbidden_modules, f"Forbidden import {alias.name} in {py_file}"
            elif isinstance(node, ast.ImportFrom) and node.module:
                top = node.module.split(".")[0]
                assert top not in forbidden_modules, f"Forbidden import {node.module} in {py_file}"
