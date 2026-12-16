import json
import time
import uuid
from pathlib import Path
from flask import Flask, jsonify, request, send_file, send_from_directory

from engine.sample_generator import ensure_samples
from engine.agent_orchestrator import run_dual_agent_pipeline, test_frozen_llm_connection, AGENT_TOOL_SCHEMAS
from engine.nester import run_rectangular_nesting
from engine.knowledge_graph import infer_process_spec, audit_process_spec
from engine.doc_exporter import export_landscape_word_book
from engine.cad_parser import render_operation_sketch_png

ROOT = Path(__file__).resolve().parent
SAMPLES_DIR = ROOT / "samples"
UPLOADS_DIR = ROOT / "uploads"
EXPORTS_DIR = ROOT / "exports"
STATIC_DIR = ROOT / "static"
LOCAL_LLM_CFG_PATH = ROOT / ".local_llm_config.json"

for d in (SAMPLES_DIR, UPLOADS_DIR, EXPORTS_DIR):
    d.mkdir(parents=True, exist_ok=True)

app = Flask(__name__, static_folder=str(STATIC_DIR), static_url_path="")

# In-memory cache of the latest run per session/id for instant Word export & sketch preview
RUN_CACHE = {}


def _load_server_llm_cfg() -> dict:
    if LOCAL_LLM_CFG_PATH.exists():
        try:
            data = json.loads(LOCAL_LLM_CFG_PATH.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except Exception:
            pass
    return {"api_base": "", "api_key": "", "model": "", "proxy": "127.0.0.1:10808"}


def _merge_llm_cfg(client_cfg: dict) -> dict:
    base = _load_server_llm_cfg()
    c = client_cfg or {}
    if c.get("disabled"):
        return {"api_base": "", "api_key": "", "model": "", "proxy": c.get("proxy", "127.0.0.1:10808")}
    merged = {
        "api_base": (c.get("api_base") or base.get("api_base") or "").strip(),
        "api_key": (c.get("api_key") or base.get("api_key") or "").strip(),
        "model": (c.get("model") or base.get("model") or "").strip(),
        "proxy": c["proxy"] if "proxy" in c and c["proxy"] is not None else base.get("proxy", "127.0.0.1:10808"),
    }
    return merged


def _mask_key(k: str) -> str:
    k = (k or "").strip()
    if len(k) <= 10:
        return "****" if k else ""
    return f"{k[:7]}...{k[-4:]}"


def _resolve_cad_file(source_type: str, file_id: str) -> Path:
    if source_type == "upload":
        p = UPLOADS_DIR / Path(file_id).name
    else:
        p = SAMPLES_DIR / Path(file_id).name
    if not p.exists():
        raise FileNotFoundError(f"找不到 CAD 文件: {p.name}")
    return p


@app.route("/")
def index():
    return send_from_directory(str(STATIC_DIR), "index.html")


@app.route("/api/samples", methods=["GET"])
def api_samples():
    manifest = ensure_samples(SAMPLES_DIR)
    return jsonify({"samples": manifest, "tool_schemas": AGENT_TOOL_SCHEMAS})


@app.route("/api/upload", methods=["POST"])
def api_upload():
    if "file" not in request.files:
        return jsonify({"error": "未收到上传文件字段 file"}), 400
    f = request.files["file"]
    if not f.filename:
        return jsonify({"error": "文件名为空"}), 400
    ext = Path(f.filename).suffix.lower()
    if ext not in (".dwg", ".dxf", ".stl", ".step", ".stp", ".iges", ".igs", ".obj"):
        return jsonify({"error": f"暂不支持 {ext} 格式，请上传 .dwg / .dxf / .step / .stp / .stl 文件"}), 400

    safe_name = f"{uuid.uuid4().hex[:6]}_{Path(f.filename).name}"
    dest = UPLOADS_DIR / safe_name
    f.save(str(dest))
    return jsonify({"source_type": "upload", "file_id": safe_name, "original_name": Path(f.filename).name})


@app.route("/api/run", methods=["POST"])
def api_run():
    body = request.get_json(force=True) or {}
    source_type = body.get("source_type", "sample")
    file_id = body.get("file_id", "01_TC4多孔安装支架_t1.5.dxf")
    paired_2d_type = body.get("paired_2d_source_type")
    paired_2d_id = body.get("paired_2d_file_id")
    params = body.get("params") or {}
    user_prompt = body.get("prompt", "")
    llm_cfg = _merge_llm_cfg(body.get("llm_cfg") or {})

    try:
        cad_path = _resolve_cad_file(source_type, file_id)
        paired_2d_path = None
        if paired_2d_id:
            paired_2d_path = _resolve_cad_file(paired_2d_type or "sample", paired_2d_id)
        elif source_type == "sample":
            # Auto-attach paired 2D unfolded blank defined in samples manifest (e.g. Sample 03 rolled cylinder)
            manifest = ensure_samples(SAMPLES_DIR)
            entry = next((s for s in manifest if s["filename"] == cad_path.name), None)
            if entry and entry.get("paired_2d_filename"):
                p2 = SAMPLES_DIR / entry["paired_2d_filename"]
                if p2.exists():
                    paired_2d_path = p2

        result = run_dual_agent_pipeline(
            cad_path, params=params, user_prompt=user_prompt, llm_cfg=llm_cfg, paired_2d_path=paired_2d_path
        )
        run_id = uuid.uuid4().hex[:10]
        RUN_CACHE[run_id] = result
        # Keep cache bounded
        if len(RUN_CACHE) > 20:
            oldest = next(iter(RUN_CACHE))
            RUN_CACHE.pop(oldest, None)
        return jsonify({"run_id": run_id, **result})
    except Exception as e:
        return jsonify({"error": str(e)}), 400


@app.route("/api/nest", methods=["POST"])
def api_nest_only():
    """Lightweight nesting-only rerun (~10ms): reuses cached CAD geometry, skips CAD parsing & LLM calls."""
    t0 = time.time()
    body = request.get_json(force=True) or {}
    run_id = body.get("run_id", "")
    cached = RUN_CACHE.get(run_id)
    if not cached:
        return jsonify({"error": "当前运行缓存已过期，正在为您自动执行完整分析"}), 404

    params = body.get("params") or {}
    parsed = cached["parsed"]
    m = parsed["metrics"]
    f = parsed["features"]
    eff = dict(cached.get("effective_params") or {})

    sheet_w = float(params.get("sheet_w") or eff.get("sheet_w") or 1000.0)
    sheet_h = float(params.get("sheet_h") or eff.get("sheet_h") or 500.0)
    kerf_mm = float(params.get("kerf_mm") if params.get("kerf_mm") is not None else eff.get("kerf_mm", 4.0))
    margin_mm = float(params.get("margin_mm") if params.get("margin_mm") is not None else eff.get("margin_mm", 10.0))
    quantity = int(params.get("quantity") if params.get("quantity") is not None else eff.get("quantity", 0))
    allow_rotation = bool(params.get("allow_rotation") if params.get("allow_rotation") is not None else eff.get("allow_rotation", False))
    nest_mode = str(params.get("nest_mode") or eff.get("nest_mode") or "true_shape")

    eff.update({
        "sheet_w": sheet_w,
        "sheet_h": sheet_h,
        "kerf_mm": kerf_mm,
        "margin_mm": margin_mm,
        "quantity": quantity,
        "allow_rotation": allow_rotation,
        "nest_mode": nest_mode,
    })

    if f.get("is_cast"):
        nest_result = dict(cached["nesting"])
        nest_result.update({
            "sheet_w_mm": sheet_w,
            "sheet_h_mm": sheet_h,
            "kerf_mm": kerf_mm,
            "margin_mm": margin_mm,
            "allow_rotation": False,
            "nest_mode": nest_mode,
        })
    else:
        g2d = parsed.get("geometry_2d") or {}
        nest_result = run_rectangular_nesting(
            part_w=m["bbox_w_mm"],
            part_h=m["bbox_h_mm"],
            part_net_area=m["net_area_mm2"],
            part_label=parsed["part_no"],
            sheet_w=sheet_w,
            sheet_h=sheet_h,
            kerf_mm=kerf_mm,
            margin_mm=margin_mm,
            quantity=quantity,
            allow_rotation=allow_rotation,
            outer_coords=g2d.get("outer"),
            hole_coords_list=g2d.get("holes"),
            nest_mode=nest_mode,
        )
        nest_result["not_applicable"] = False

    # Fast deterministic sync of process book text & audit so Word export stays 100% consistent (~1ms, NO LLM!)
    new_spec = infer_process_spec(
        parsed,
        nest_result,
        extra_directives={
            "add_ndt": bool(eff.get("add_ndt", False)),
            "force_coating": bool(eff.get("force_coating", False)),
            "simulate_caliper_bug": False,
        },
    )
    new_audit = audit_process_spec(parsed, nest_result, new_spec)
    old_log = (cached.get("audit") or {}).get("repaired_log")
    if old_log:
        new_audit["repaired_log"] = old_log

    cached["nesting"] = nest_result
    cached["spec"] = new_spec
    cached["audit"] = new_audit
    cached["effective_params"] = eff

    ms = int((time.time() - t0) * 1000)
    return jsonify({
        "run_id": run_id,
        "nesting": nest_result,
        "spec": new_spec,
        "audit": new_audit,
        "effective_params": eff,
        "latency_ms": ms,
    })


@app.route("/api/llm/config", methods=["GET", "POST"])
def api_llm_config():
    if request.method == "GET":
        cfg = _load_server_llm_cfg()
        return jsonify({
            "configured": bool(cfg.get("api_base") and cfg.get("api_key")),
            "api_base": cfg.get("api_base", ""),
            "model": cfg.get("model", ""),
            "proxy": cfg.get("proxy", "127.0.0.1:10808"),
            "key_masked": _mask_key(cfg.get("api_key", "")),
        })
    body = request.get_json(force=True) or {}
    if body.get("clear"):
        if LOCAL_LLM_CFG_PATH.exists():
            LOCAL_LLM_CFG_PATH.unlink()
        return jsonify({"ok": True, "configured": False})
    cur = _load_server_llm_cfg()
    new_cfg = {
        "api_base": (body.get("api_base") or "").strip(),
        "api_key": (body.get("api_key") or "").strip() or cur.get("api_key", ""),
        "model": (body.get("model") or "").strip(),
        "proxy": body.get("proxy", "127.0.0.1:10808").strip(),
    }
    LOCAL_LLM_CFG_PATH.write_text(json.dumps(new_cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    return jsonify({"ok": True, "configured": bool(new_cfg["api_base"] and new_cfg["api_key"]), "key_masked": _mask_key(new_cfg["api_key"])})


@app.route("/api/llm/test", methods=["POST"])
def api_llm_test():
    body = request.get_json(force=True) or {}
    llm_cfg = _merge_llm_cfg(body.get("llm_cfg") or body)
    res = test_frozen_llm_connection(llm_cfg)
    return jsonify(res), (200 if res["ok"] else 502)


@app.route("/api/export/<run_id>/<fmt>", methods=["GET"])
def api_export(run_id: str, fmt: str):
    result = RUN_CACHE.get(run_id)
    if not result:
        return jsonify({"error": "运行记录已过期，请重新点击运行分析后再导出。"}), 404

    part_no = result["parsed"]["part_no"]
    job_dir = EXPORTS_DIR / run_id
    job_dir.mkdir(parents=True, exist_ok=True)

    if fmt == "docx":
        out_path = job_dir / f"{part_no}_横屏工艺规程书.docx"
        export_landscape_word_book(result, out_path, job_dir / "sketches")
        return send_file(str(out_path), as_attachment=True, download_name=out_path.name)
    else:
        return jsonify({"error": "当前仅支持导出横屏 Word (.docx) 工艺规程书"}), 400


@app.route("/api/sketch/<run_id>/<op_no>", methods=["GET"])
def api_op_sketch(run_id: str, op_no: str):
    """Serves real matplotlib-rendered high-res operation sketch PNG for the Book Preview pane!"""
    result = RUN_CACHE.get(run_id)
    if not result:
        return jsonify({"error": "run_id not found"}), 404
    op = next((o for o in result["spec"]["operations"] if o["op_no"] == op_no), result["spec"]["operations"][0])
    img_dir = EXPORTS_DIR / run_id / "sketches"
    img_dir.mkdir(parents=True, exist_ok=True)
    out_png = img_dir / f"op_{op['op_no']}_{op['stage']}.png"
    if not out_png.exists():
        render_operation_sketch_png(result["parsed"], op["stage"], f"工序 {op['op_no']} · {op['name']}", out_png)
    return send_file(str(out_png), mimetype="image/png")


if __name__ == "__main__":
    ensure_samples(SAMPLES_DIR)
    print("============================================================")
    print("  HIT 航空发动机钣金双智能体可执行 Demo 已启动")
    print("  访问地址: http://127.0.0.1:5050")
    print("============================================================")
    app.run(host="127.0.0.1", port=5050, debug=False)
