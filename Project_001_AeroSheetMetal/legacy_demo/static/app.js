/* HIT Aerospace Sheet-Metal Dual-Agent Workbench Frontend */

const state = {
  samples: [],
  toolSchemas: [],
  sourceType: "sample",
  fileId: "01_TC4多孔安装支架_t1.5.dxf",
  paired2dType: null,
  paired2dId: null,
  cadViewSubmode: "3d", // "3d" or "2d" when viewing a paired 2D+3D part
  uploadedLabel: null,
  runId: null,
  data: null,
  activeTab: "cad",
  activeAnnotId: null,
  activeDofDimId: null,
  nestSheetIdx: 0,
  bookPageIdx: 0, // 0=Cover, 1=TOC, 2=Tooling/Aux, 3..=Operations
  llmCfg: { api_base: "", api_key: "", model: "", proxy: "127.0.0.1:10808" },
  viewer3d: {
    yaw: 0.62,
    pitch: 0.56,
    zoom: 1.0,
    dragging: false,
    lastX: 0,
    lastY: 0,
    rafId: null,
  },
};

const $ = (id) => document.getElementById(id);

function showToast(msg, ms = 2600) {
  const el = $("toast");
  el.textContent = msg;
  el.classList.remove("hidden");
  clearTimeout(el._t);
  el._t = setTimeout(() => el.classList.add("hidden"), ms);
}

function setStatus(text, kind = "ok") {
  $("statusText").textContent = text;
  const dot = $("statusDot");
  dot.className = "status-dot" + (kind === "busy" ? " busy" : kind === "err" ? " err" : "");
}

function escHtml(s) {
  return String(s ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

/* ==================== API CALLS ==================== */
async function loadSamples() {
  const res = await fetch("/api/samples");
  const json = await res.json();
  state.samples = json.samples || [];
  state.toolSchemas = json.tool_schemas || [];
  $("toolSchemaPre").textContent = JSON.stringify(state.toolSchemas, null, 2);

  const sel = $("sampleSelect");
  sel.innerHTML = "";
  const shortLabels = {
    "01_TC4多孔安装支架_t1.5.dxf": "01 · TC4 安装支架 (2D DXF)",
    "02_GH4169异形隔板法兰_t2.0.dxf": "02 · GH4169 异形法兰 (2D DXF)",
    "03_GH4169燃烧室卷筒机匣_t2.0.stl": "03 · GH4169 卷筒 (2D+3D)",
    "04_ZL101A压铸加强肋盒体_t3.0.stl": "04 · ZL101A 压铸壳体 (3D STL)",
    "05_GH4169锥形整流罩_扇环展开件_t1.8.dxf": "05 · GH4169 扇环展开件 (非矩形)",
  };
  for (const s of state.samples) {
    const opt = document.createElement("option");
    opt.value = s.filename;
    opt.textContent = shortLabels[s.filename] || `${s.part_no} · ${s.title}`;
    opt.title = `${s.part_no} · ${s.title}`;
    sel.appendChild(opt);
  }
  if (state.samples.length > 0) {
    state.sourceType = "sample";
    state.fileId = state.samples[0].filename;
    sel.value = state.fileId;
  }
}

async function runPipeline(promptText = "", extraParams = {}) {
  setStatus("正在执行 CAD 解析、排料与智能体工艺推理...", "busy");
  $("btnRun").disabled = true;
  $("btnSendPrompt").disabled = true;

  const params = {
    material: $("matSelect").value || null,
    thickness_mm: $("thickInput").value ? parseFloat($("thickInput").value) : null,
    sheet_w: parseFloat($("sheetW").value) || 1000,
    sheet_h: parseFloat($("sheetH").value) || 500,
    kerf_mm: parseFloat($("kerfMm").value) || 4,
    margin_mm: parseFloat($("marginMm").value) || 10,
    quantity: parseInt($("qtyInput").value, 10) || 0,
    allow_rotation: $("allowRot").checked,
    nest_mode: $("nestModeSelect") ? $("nestModeSelect").value : "true_shape",
    ...extraParams,
  };

  try {
    const res = await fetch("/api/run", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        source_type: state.sourceType,
        file_id: state.fileId,
        paired_2d_source_type: state.paired2dType,
        paired_2d_file_id: state.paired2dId,
        params,
        prompt: promptText,
        llm_cfg: state.llmCfg,
      }),
    });
    const json = await res.json();
    if (!res.ok) throw new Error(json.error || "分析失败");

    state.runId = json.run_id;
    state.data = json;
    state.activeAnnotId = null;
    state.nestSheetIdx = 0;

    // Sync UI controls with effective params (when NL prompt changed sheet/thickness/rotation!)
    const ep = json.effective_params || {};
    if (ep.thickness_mm) $("thickInput").value = ep.thickness_mm;
    if (ep.material) $("matSelect").value = ep.material;
    if (ep.sheet_w) $("sheetW").value = ep.sheet_w;
    if (ep.sheet_h) $("sheetH").value = ep.sheet_h;
    if (ep.kerf_mm !== undefined) $("kerfMm").value = ep.kerf_mm;
    if (ep.margin_mm !== undefined) $("marginMm").value = ep.margin_mm;
    if (ep.quantity !== undefined) $("qtyInput").value = ep.quantity;
    if (ep.allow_rotation !== undefined) $("allowRot").checked = !!ep.allow_rotation;
    if (ep.nest_mode && $("nestModeSelect")) $("nestModeSelect").value = ep.nest_mode;

    // Keep book page index valid
    const maxBookIdx = 2 + json.spec.operations.length;
    if (state.bookPageIdx > maxBookIdx) state.bookPageIdx = 0;

    renderAll();

    $("btnExportDocx").disabled = false;
    const p = json.parsed;
    setStatus(`${p.part_no} · ${p.mode.toUpperCase()}实测 · ${p.material} δ=${p.thickness_mm}mm · 审计通过`, "ok");
  } catch (err) {
    setStatus(`执行异常：${err.message}`, "err");
    showToast(`执行异常：${err.message}`, 3600);
  } finally {
    $("btnRun").disabled = false;
    $("btnSendPrompt").disabled = false;
  }
}

async function rerunNestingOnly() {
  if (!state.runId || !state.data) {
    return runPipeline();
  }
  const btn = $("btnRenest");
  btn.disabled = true;
  setStatus("正在重算矩形排料...", "busy");

  const params = {
    sheet_w: parseFloat($("sheetW").value) || 1000,
    sheet_h: parseFloat($("sheetH").value) || 500,
    kerf_mm: parseFloat($("kerfMm").value) || 4,
    margin_mm: parseFloat($("marginMm").value) || 10,
    quantity: parseInt($("qtyInput").value, 10) || 0,
    allow_rotation: $("allowRot").checked,
    nest_mode: $("nestModeSelect") ? $("nestModeSelect").value : "true_shape",
  };

  try {
    const res = await fetch("/api/nest", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ run_id: state.runId, params }),
    });
    if (res.status === 404) {
      btn.disabled = false;
      return runPipeline();
    }
    const json = await res.json();
    if (!res.ok) throw new Error(json.error || "重算排料失败");

    state.data.nesting = json.nesting;
    state.data.spec = json.spec;
    state.data.audit = json.audit;
    state.data.effective_params = json.effective_params;
    state.nestSheetIdx = 0;

    const n = json.nesting;
    const p = state.data.parsed;
    $("tabNestBadge").textContent = n.not_applicable ? "不适用" : `${n.placed_count}件`;
    renderNestingView(n, p);
    renderBookNavAndSheet();

    const ms = json.latency_ms ?? 0;
    if (n.not_applicable) {
      setStatus(`${p.part_no} · 压铸件不适用平板排料（${ms}ms）`, "ok");
      showToast("当前零件为压铸件，不适用平板排料");
    } else {
      const gNote = n.gain_pcs > 0 ? `（较矩形多排+${n.gain_pcs}件）` : "";
      setStatus(`${p.part_no} · 排料已更新：${n.sheet_w_mm}×${n.sheet_h_mm}mm 排 ${n.placed_count} 件${gNote}（净材 ${n.net_utilization_pct}% · ${ms}ms）`, "ok");
      showToast(`排料重算完成：排入 ${n.placed_count} 件${gNote}，净材利用率 ${n.net_utilization_pct}%（${ms}ms）`);
    }
  } catch (err) {
    setStatus(`排料重算异常：${err.message}`, "err");
    showToast(`排料重算异常：${err.message}`, 3200);
  } finally {
    btn.disabled = false;
  }
}

async function handleFileUpload(file) {
  if (!file) return;
  const fd = new FormData();
  fd.append("file", file);
  setStatus(`正在上传 ${file.name}...`, "busy");
  try {
    const res = await fetch("/api/upload", { method: "POST", body: fd });
    const json = await res.json();
    if (!res.ok) throw new Error(json.error || "上传失败");
    state.sourceType = "upload";
    state.fileId = json.file_id;
    state.paired2dType = null;
    state.paired2dId = null;
    state.cadViewSubmode = "3d";
    state.uploadedLabel = json.original_name;

    // Add temporary option to dropdown
    const sel = $("sampleSelect");
    let upOpt = sel.querySelector('option[data-upload="1"]');
    if (!upOpt) {
      upOpt = document.createElement("option");
      upOpt.dataset.upload = "1";
      sel.insertBefore(upOpt, sel.firstChild);
    }
    upOpt.value = "__upload__";
    upOpt.textContent = `[已上传] ${json.original_name}`;
    sel.value = "__upload__";

    // Clear manual overrides so uploaded CAD auto-extracts cleanly
    $("matSelect").value = "";
    $("thickInput").value = "";
    showToast(`已导入图纸：${json.original_name}`);
    await runPipeline();
  } catch (err) {
    setStatus(`上传失败：${err.message}`, "err");
    showToast(err.message, 3600);
  }
}

async function handlePair2dUpload(file) {
  if (!file) return;
  const fd = new FormData();
  fd.append("file", file);
  setStatus(`正在上传配套 2D 展开图 ${file.name}...`, "busy");
  try {
    const res = await fetch("/api/upload", { method: "POST", body: fd });
    const json = await res.json();
    if (!res.ok) throw new Error(json.error || "上传失败");
    state.paired2dType = "upload";
    state.paired2dId = json.file_id;
    showToast(`已配套关联 2D 展开图：${json.original_name}`);
    await runPipeline();
  } catch (err) {
    setStatus(`上传失败：${err.message}`, "err");
    showToast(err.message, 3600);
  }
}

/* ==================== RENDER ORCHESTRATION ==================== */
function renderCadViewport(parsed) {
  const hasPair = parsed.mode === "3d" && parsed.has_paired_2d && parsed.paired_2d;
  $("pairModeSwitch").classList.toggle("hidden", !hasPair);
  if (!hasPair) state.cadViewSubmode = parsed.mode;

  const show2d = parsed.mode === "2d" || (hasPair && state.cadViewSubmode === "2d");
  $("btnView3d").classList.toggle("active", !show2d);
  $("btnView2d").classList.toggle("active", show2d);

  if (show2d) {
    stop3dLoop();
    $("layerControls2d").classList.remove("hidden");
    $("layerControls3d").classList.add("hidden");
    $("cadSvg").classList.remove("hidden");
    $("cad3dCanvas").classList.add("hidden");
    $("hint3d").classList.add("hidden");
    render2dSvg(hasPair ? parsed.paired_2d : parsed);
  } else {
    $("layerControls2d").classList.add("hidden");
    $("layerControls3d").classList.remove("hidden");
    $("cadSvg").classList.add("hidden");
    $("cad3dCanvas").classList.remove("hidden");
    $("hint3d").classList.remove("hidden");
    render3dCanvas();
  }
}

function switchTab(tab) {
  state.activeTab = tab;
  document.querySelectorAll(".tab-btn").forEach((b) => b.classList.toggle("active", b.dataset.tab === tab));
  document.querySelectorAll(".view").forEach((v) => v.classList.toggle("active", v.id === `view-${tab}`));
  if (tab === "cad" && state.data && state.data.parsed.mode === "3d") {
    render3dCanvas();
  } else {
    stop3dLoop();
  }
}

function renderV5PipelineBar(pipeline, spec) {
  const bar = $("v5PipelineBar");
  if (!bar) return;
  const steps = pipeline || [];
  bar.innerHTML = steps
    .map(
      (s, i) => `
      <button class="v5-step" type="button" data-step-idx="${i}" data-tab="${escHtml(s.tab)}" title="${escHtml(s.detail)}">
        <span class="v5-step-l">
          <span class="v5-dot ${escHtml(s.status)}"></span>
          <span class="v5-title">${escHtml(s.step)} ${escHtml(s.title)}</span>
        </span>
        <span class="v5-tag ${escHtml(s.status)}">${escHtml(s.status === "sub" ? "原型示意" : (s.badge === "DOF=0已实算" ? "DOF=0实算" : s.status === "partial" ? "部分示意" : "已实算"))}</span>
      </button>`
    )
    .join("");

  bar.querySelectorAll(".v5-step").forEach((btn) => {
    btn.addEventListener("click", () => {
      const idx = parseInt(btn.dataset.stepIdx, 10);
      const tab = btn.dataset.tab;
      if (idx === 1 && $("dimLevelSelect")) {
        switchTab("cad");
        $("dimLevelSelect").value = "full";
        if (state.data) {
          const p = state.data.parsed;
          if (p.mode === "2d") {
            render2dSvg(p);
            renderInspectOrDofList(p);
          } else if (p.has_paired_2d) {
            state.cadViewSubmode = "2d";
            renderCadViewport(p);
            renderInspectOrDofList(p.paired_2d);
          }
        }
        return;
      }
      if (idx === 4 && spec && spec.operations) {
        // Jump directly to the first prototype-substitute forming operation card in Process Book
        const formIdx = spec.operations.findIndex((o) => o.maturity === "prototype_sub");
        state.bookPageIdx = formIdx >= 0 ? 3 + formIdx : 3;
        renderBookNavAndSheet();
        switchTab("book");
        return;
      }
      switchTab(tab);
    });
  });
}

function renderAll() {
  if (!state.data) return;
  const { parsed, nesting, spec, audit, react_trace, assistant_reply, v5_pipeline } = state.data;

  // Badges on sub-tabs
  $("tabNestBadge").textContent = nesting.not_applicable ? "不适用" : `${nesting.placed_count}件`;
  $("tabBookBadge").textContent = `${spec.operations.length} 道工序`;
  const activeKg = spec.kg_view.nodes.filter((n) => n.active).length;
  $("tabKgBadge").textContent = `${activeKg} 节点`;

  renderV5PipelineBar(v5_pipeline, spec);

  // View 1: CAD + KPIs + Agent
  renderCadHeaderAndKpis(parsed);
  renderCadViewport(parsed);

  const active2dSrc = (parsed.mode === "3d" && parsed.has_paired_2d && state.cadViewSubmode === "2d")
    ? parsed.paired_2d
    : parsed;
  renderAgentConsole(audit, react_trace, assistant_reply, active2dSrc.annotations, active2dSrc);
  renderNestingView(nesting, parsed);
  renderBookNavAndSheet();
  renderKgView(spec);
}

/* ==================== VIEW 1: 2D CAD SVG & KPIS ==================== */
function renderCadHeaderAndKpis(p) {
  const m = p.metrics;
  const f = p.features;
  $("partTitle").textContent = `${p.part_no}（${p.material} · δ=${p.thickness_mm}mm）`;
  $("partTypeTag").textContent = p.part_type;
  $("thickSrcTag").textContent = p.thickness_source;

  $("kpiBbox").textContent = `${m.bbox_w_mm.toFixed(1)} × ${m.bbox_h_mm.toFixed(1)} × ${m.bbox_z_mm.toFixed(1)}`;
  $("kpiNetArea").textContent = `${m.net_area_mm2.toLocaleString("zh-CN", { maximumFractionDigits: 0 })} mm²`;
  $("kpiCutPerim").textContent = `总切长 ${m.total_cut_perimeter_mm.toFixed(1)} mm`;
  $("kpiSurfArea").textContent = `${m.total_surface_area_mm2.toLocaleString("zh-CN", { maximumFractionDigits: 0 })} mm²`;
  $("kpiSurfM2").textContent = `${m.total_surface_area_m2.toFixed(4)} m²（核算除油/涂覆定额）`;
  $("kpiVol").textContent = `${m.volume_cm3.toFixed(2)} cm³`;
  $("kpiVolCm3").textContent = `${m.volume_mm3.toLocaleString("zh-CN", { maximumFractionDigits: 0 })} mm³`;
  $("kpiMass").textContent = `${m.mass_g.toFixed(1)} g`;
  $("kpiDensity").textContent = `${p.material} 密度 ${p.density_g_cm3} g/cm³`;
  $("kpiFeats").textContent = `${f.sharp_corner_count} 尖角 / ${f.circle_hole_count} 孔`;
  $("kpiAnnotsCnt").textContent = `${p.annotations.length} 处人工检查标注`;
}

function render2dSvg(p) {
  const svg = $("cadSvg");
  const g = p.geometry_2d;
  const [minx, miny, maxx, maxy] = g.bbox;
  const w = Math.max(maxx - minx, 1);
  const h = Math.max(maxy - miny, 1);

  const showContour = $("chkContour").checked;
  const showHoles = $("chkHoles").checked;
  const showCorners = $("chkCorners").checked;
  const dimLevel = $("dimLevelSelect") ? $("dimLevelSelect").value : "feature";
  const showAnnots = $("chkAnnots").checked && dimLevel === "feature";
  const showBends = $("chkBends").checked;

  // Map CAD Y-up to SVG Y-down cleanly
  const toY = (y) => maxy - (y - miny);

  const fcd = p.full_constraint_dims;
  const isRealFull = dimLevel === "full" && fcd && fcd.dimensions && fcd.dimensions.length > 0;

  // Dynamic margins: in real SolveSpace DOF=0 mode, size each side strictly by its packed tier count!
  const boxW = Math.max(w * 0.58, 92);
  const boxH = Math.max(h * 0.175, 15.0);
  const tierGap = Math.max(Math.min(w, h) * 0.125, w * 0.052, 8.5);
  let padL = showAnnots ? w * 0.15 + boxW + w * 0.05 : w * 0.20;
  let padR = showAnnots ? w * 0.15 + boxW + w * 0.05 : (dimLevel === "repair" ? w * 0.62 : w * 0.24);
  let padTop = Math.max(h * 0.34, boxH * 1.5);
  let padBot = Math.max(h * 0.34, boxH * 1.5);

  let tBot = 0, tTop = 0, tLeft = 0, tRight = 0;
  if (isRealFull) {
    const maxTier = (kind, side) => {
      const ts = fcd.dimensions.filter((d) => d.kind === kind && d.side === side).map((d) => d.tier || 0);
      return ts.length ? Math.max(...ts) + 1 : 0;
    };
    tBot = maxTier("linear_x", "bottom");
    tTop = maxTier("linear_x", "top");
    tLeft = maxTier("linear_y", "left");
    tRight = maxTier("linear_y", "right");
    const hasLeftCall = fcd.dimensions.some((d) => d.kind === "diameter" && d.cx < (minx + maxx) / 2);
    const hasRightCall = fcd.dimensions.some((d) => d.kind === "pcd" || (d.kind === "diameter" && d.cx >= (minx + maxx) / 2));
    const callPadL = hasLeftCall ? Math.max(w * 0.28, 44) : w * 0.06;
    const callPadR = hasRightCall ? Math.max(w * 0.48, 86) : w * 0.08;
    padL = Math.max(w * 0.20, (tLeft + 1.35) * tierGap + callPadL);
    padR = Math.max(w * 0.24, (tRight + 1.35) * tierGap + callPadR);
    padTop = Math.max(h * 0.38, (tTop + 1.9) * tierGap + h * 0.16);
    padBot = Math.max(h * 0.36, (tBot + 1.5) * tierGap + h * 0.14);
    if (fcd.is_fan_ring_arcs) {
      padTop = Math.max(padTop, h * 0.50);
      padBot = Math.max(padBot, h * 0.44);
      padL = Math.max(padL, w * 0.26);
      padR = Math.max(padR, w * 0.44);
    }
  }

  const vx = minx - padL;
  const vy = miny - padTop;
  const vw = w + padL + padR;
  const vh = h + padTop + padBot;
  svg.setAttribute("viewBox", `${vx.toFixed(2)} ${vy.toFixed(2)} ${vw.toFixed(2)} ${vh.toFixed(2)}`);

  const sw = Math.max(w, h) * 0.0085;
  const parts = [];

  // Subtle bounding box dashed guide + overall W/H dimension labels
  parts.push(
    `<rect x="${minx}" y="${miny}" width="${w}" height="${h}" fill="none" stroke="#cbd5e1" stroke-width="${sw * 0.5}" stroke-dasharray="${sw * 2.4} ${sw * 1.8}" />`
  );
  const dimFs = Math.max(w * 0.026, 3.6);
  if (!isRealFull) {
    parts.push(
      `<text x="${(minx + maxx) / 2}" y="${maxy + padBot * 0.46}" text-anchor="middle" font-size="${dimFs}" fill="#64748b" font-weight="600">外包络 W = ${w.toFixed(1)} mm × H = ${h.toFixed(1)} mm · δ = ${p.thickness_mm} mm</text>`
    );
  }

  // Outer contour polygon
  if (showContour && g.outer && g.outer.length > 2) {
    const pts = g.outer.map(([x, y]) => `${x},${toY(y).toFixed(2)}`).join(" ");
    parts.push(`<polygon points="${pts}" fill="#e6f1fa" fill-opacity="0.88" stroke="#0f294a" stroke-width="${sw * 1.15}" stroke-linejoin="round" />`);
  }

  // Holes & internal slots
  if (showHoles && g.holes) {
    for (const hp of g.holes) {
      const pts = hp.map(([x, y]) => `${x},${toY(y).toFixed(2)}`).join(" ");
      parts.push(`<polygon points="${pts}" fill="#fafcff" stroke="#1f6fb2" stroke-width="${sw * 0.95}" />`);
    }
  }

  // Bend lines
  if (showBends && g.bends) {
    for (const bl of g.bends) {
      const d = bl.map(([x, y], i) => `${i === 0 ? "M" : "L"}${x},${toY(y).toFixed(2)}`).join(" ");
      parts.push(`<path d="${d}" fill="none" stroke="#b87a1e" stroke-width="${sw * 1.1}" stroke-dasharray="${sw * 3.2} ${sw * 2.0}" />`);
    }
  }

  // Sharp corners markers
  if (showCorners && p.features.sharp_corners) {
    const rDot = sw * 1.8;
    for (const sc of p.features.sharp_corners) {
      const tip = `${sc.source === "inner_slot" ? "内槽尖角" : "外廓转角"} ${sc.angle_deg}°（${sc.severity}）`;
      parts.push(`<circle cx="${sc.x}" cy="${toY(sc.y).toFixed(2)}" r="${rDot}" fill="#b87a1e" fill-opacity="0.88" stroke="#ffffff" stroke-width="${sw * 0.4}"><title>${escHtml(tip)}</title></circle>`);
    }
  }

  // Multi-level V5 P07 Dimensioning overlays (bbox / REAL SolveSpace C++ DOF=0 / manual repair inset prototype)
  if (dimLevel === "bbox") {
    const dimCol = "#b0452e";
    const offY = maxy + padBot * 0.22;
    const offX = maxx + padR * 0.34;
    // Bottom W overall arrow
    parts.push(`<line x1="${minx}" y1="${maxy}" x2="${minx}" y2="${offY + sw * 2}" stroke="${dimCol}" stroke-width="${sw * 0.55}" stroke-dasharray="${sw * 1.8} ${sw * 1.4}" />`);
    parts.push(`<line x1="${maxx}" y1="${maxy}" x2="${maxx}" y2="${offY + sw * 2}" stroke="${dimCol}" stroke-width="${sw * 0.55}" stroke-dasharray="${sw * 1.8} ${sw * 1.4}" />`);
    parts.push(`<line x1="${minx}" y1="${offY}" x2="${maxx}" y2="${offY}" stroke="${dimCol}" stroke-width="${sw * 0.9}" />`);
    parts.push(`<rect x="${(minx + maxx) / 2 - dimFs * 4.2}" y="${offY - dimFs * 0.82}" width="${dimFs * 8.4}" height="${dimFs * 1.4}" rx="${sw}" fill="#ffffff" />`);
    parts.push(`<text x="${(minx + maxx) / 2}" y="${offY + dimFs * 0.24}" text-anchor="middle" font-size="${dimFs * 1.05}" font-weight="700" fill="${dimCol}">总长 W = ${w.toFixed(1)}</text>`);
    // Right H overall arrow
    parts.push(`<line x1="${maxx}" y1="${miny}" x2="${offX + sw * 2}" y2="${miny}" stroke="${dimCol}" stroke-width="${sw * 0.55}" stroke-dasharray="${sw * 1.8} ${sw * 1.4}" />`);
    parts.push(`<line x1="${maxx}" y1="${maxy}" x2="${offX + sw * 2}" y2="${maxy}" stroke="${dimCol}" stroke-width="${sw * 0.55}" stroke-dasharray="${sw * 1.8} ${sw * 1.4}" />`);
    parts.push(`<line x1="${offX}" y1="${miny}" x2="${offX}" y2="${maxy}" stroke="${dimCol}" stroke-width="${sw * 0.9}" />`);
    parts.push(`<rect x="${offX - dimFs * 3.2}" y="${(miny + maxy) / 2 - dimFs * 0.8}" width="${dimFs * 6.4}" height="${dimFs * 1.4}" rx="${sw}" fill="#ffffff" />`);
    parts.push(`<text x="${offX}" y="${(miny + maxy) / 2 + dimFs * 0.24}" text-anchor="middle" font-size="${dimFs * 1.05}" font-weight="700" fill="${dimCol}">H = ${h.toFixed(1)}</text>`);
  }

  if (isRealFull) {
    const catColor = (cat) => {
      if (cat === "总体外形" || cat === "外廓半径" || cat === "扇红包角") return "#b0452e";
      if (cat === "分度圆阵列" || cat === "孔径特征" || cat === "阵列相位角" || cat === "阵列步距角" || cat === "内廓半径") return "#0e8f86";
      if (cat === "主孔定位" || cat === "孔位基准" || cat === "分度圆定位") return "#1f6fb2";
      if (cat === "内槽尺寸" || cat === "内槽定位") return "#6b5b95";
      if (cat === "折弯基准" || cat === "参考线定位") return "#b87a1e";
      return "#0f294a";
    };
    const arrL = Math.max(sw * 2.6, 2.2);
    const arrW = arrL * 0.42;
    const fsz = Math.max(tierGap * 0.44, dimFs * 0.78, 3.0);

    const drawArrowH = (xa, xb, yLine, col, lw) => {
      const lo = Math.min(xa, xb), hi = Math.max(xa, xb);
      const a = Math.min(arrL, (hi - lo) * 0.32);
      const aw = a * 0.42;
      return (
        `<line x1="${lo.toFixed(2)}" y1="${yLine.toFixed(2)}" x2="${hi.toFixed(2)}" y2="${yLine.toFixed(2)}" stroke="${col}" stroke-width="${lw.toFixed(2)}" />` +
        `<polygon points="${lo.toFixed(2)},${yLine.toFixed(2)} ${(lo + a).toFixed(2)},${(yLine - aw).toFixed(2)} ${(lo + a).toFixed(2)},${(yLine + aw).toFixed(2)}" fill="${col}" />` +
        `<polygon points="${hi.toFixed(2)},${yLine.toFixed(2)} ${(hi - a).toFixed(2)},${(yLine - aw).toFixed(2)} ${(hi - a).toFixed(2)},${(yLine + aw).toFixed(2)}" fill="${col}" />`
      );
    };
    const drawArrowV = (xLine, ya, yb, col, lw) => {
      const lo = Math.min(ya, yb), hi = Math.max(ya, yb);
      const a = Math.min(arrL, (hi - lo) * 0.32);
      const aw = a * 0.42;
      return (
        `<line x1="${xLine.toFixed(2)}" y1="${lo.toFixed(2)}" x2="${xLine.toFixed(2)}" y2="${hi.toFixed(2)}" stroke="${col}" stroke-width="${lw.toFixed(2)}" />` +
        `<polygon points="${xLine.toFixed(2)},${lo.toFixed(2)} ${(xLine - aw).toFixed(2)},${(lo + a).toFixed(2)} ${(xLine + aw).toFixed(2)},${(lo + a).toFixed(2)}" fill="${col}" />` +
        `<polygon points="${xLine.toFixed(2)},${hi.toFixed(2)} ${(xLine - aw).toFixed(2)},${(hi - a).toFixed(2)} ${(xLine + aw).toFixed(2)},${(hi - a).toFixed(2)}" fill="${col}" />`
      );
    };

    // Datum A/B badges on polygon parts
    if (!fcd.is_fan_ring_arcs) {
      parts.push(`<rect x="${minx - fsz * 2.5}" y="${maxy + padBot - fsz * 2.1}" width="${fsz * 5.0}" height="${fsz * 1.65}" rx="${sw}" fill="#0f294a" />`);
      parts.push(`<text x="${minx}" y="${maxy + padBot - fsz * 0.92}" text-anchor="middle" font-size="${fsz * 0.92}" font-weight="700" fill="#ffffff">基准 A/B</text>`);
    }

    // Pre-relax radial/diameter/PCD leader callout Y positions cleanly outside outermost vertical rails!
    const xCallR = maxx + (tRight + 1.35) * tierGap;
    const xCallL = minx - (tLeft + 1.35) * tierGap;
    const calloutPos = new Map();
    const leftCalls = [];
    const rightCalls = [];
    for (const d of fcd.dimensions) {
      if (d.kind === "pcd") {
        const ang = (d.is_full_circle ? 38 : 64) * Math.PI / 180;
        const px = d.cx + d.r * Math.cos(ang), py = toY(d.cy + d.r * Math.sin(ang));
        rightCalls.push({ id: d.id, ex: px, ey: py, ly: py - fsz * 1.2, side: "right" });
      } else if (d.kind === "diameter") {
        const dirRight = d.cx >= (minx + maxx) / 2;
        const ang = (dirRight ? 32 : 148) * Math.PI / 180;
        const ex = d.cx + d.r * Math.cos(ang), ey = toY(d.cy + d.r * Math.sin(ang));
        (dirRight ? rightCalls : leftCalls).push({ id: d.id, ex, ey, ly: ey, side: dirRight ? "right" : "left" });
      }
    }
    const relaxCalloutRail = (arr) => {
      arr.sort((a, b) => a.ly - b.ly);
      const minGap = fsz * 2.25;
      for (let i = 1; i < arr.length; i++) {
        if (arr[i].ly - arr[i - 1].ly < minGap) arr[i].ly = arr[i - 1].ly + minGap;
      }
      for (const it of arr) calloutPos.set(it.id, it);
    };
    relaxCalloutRail(leftCalls);
    relaxCalloutRail(rightCalls);

    for (const d of fcd.dimensions) {
      const isSel = state.activeDofDimId === d.id;
      const col = isSel ? "#dc2626" : catColor(d.category);
      const lw = isSel ? sw * 1.25 : sw * 0.58;
      const extW = isSel ? sw * 0.65 : sw * 0.34;
      const op = state.activeDofDimId && !isSel ? "0.38" : "1";
      const gChunks = [];

      if (d.kind === "linear_x") {
        const tier = d.tier || 0;
        const yDim = d.side === "top" ? (miny - (tier + 0.85) * tierGap) : (maxy + (tier + 0.85) * tierGap);
        const y1s = toY(d.y1), y2s = toY(d.y2);
        const extPad = (d.side === "top" ? -1 : 1) * sw * 1.6;
        gChunks.push(`<line x1="${d.x1}" y1="${y1s.toFixed(2)}" x2="${d.x1}" y2="${(yDim + extPad).toFixed(2)}" stroke="${col}" stroke-width="${extW.toFixed(2)}" stroke-dasharray="${sw * 1.4} ${sw * 1.1}" opacity="0.72" />`);
        gChunks.push(`<line x1="${d.x2}" y1="${y2s.toFixed(2)}" x2="${d.x2}" y2="${(yDim + extPad).toFixed(2)}" stroke="${col}" stroke-width="${extW.toFixed(2)}" stroke-dasharray="${sw * 1.4} ${sw * 1.1}" opacity="0.72" />`);
        gChunks.push(drawArrowH(d.x1, d.x2, yDim, col, lw));
        const mx = (d.x1 + d.x2) / 2;
        const tw = Math.max(d.label.length * fsz * 0.62 + fsz * 0.7, fsz * 2.6);
        gChunks.push(`<rect x="${(mx - tw / 2).toFixed(2)}" y="${(yDim - fsz * 0.72).toFixed(2)}" width="${tw.toFixed(2)}" height="${(fsz * 1.32).toFixed(2)}" rx="${sw * 0.8}" fill="#ffffff" fill-opacity="0.94" />`);
        gChunks.push(`<text x="${mx.toFixed(2)}" y="${(yDim + fsz * 0.30).toFixed(2)}" text-anchor="middle" font-size="${fsz.toFixed(2)}" font-weight="700" fill="${col}">${escHtml(d.label)}</text>`);
      } else if (d.kind === "linear_y") {
        // GB/T 4458.4 vertical dimension text rotated -90° along the dimension line -> ZERO cross-rail overlap!
        const tier = d.tier || 0;
        const xDim = d.side === "left" ? (minx - (tier + 0.95) * tierGap) : (maxx + (tier + 0.95) * tierGap);
        const y1s = toY(d.y1), y2s = toY(d.y2);
        const extPad = (d.side === "left" ? -1 : 1) * sw * 1.6;
        gChunks.push(`<line x1="${d.x1}" y1="${y1s.toFixed(2)}" x2="${(xDim + extPad).toFixed(2)}" y2="${y1s.toFixed(2)}" stroke="${col}" stroke-width="${extW.toFixed(2)}" stroke-dasharray="${sw * 1.4} ${sw * 1.1}" opacity="0.72" />`);
        gChunks.push(`<line x1="${d.x2}" y1="${y2s.toFixed(2)}" x2="${(xDim + extPad).toFixed(2)}" y2="${y2s.toFixed(2)}" stroke="${col}" stroke-width="${extW.toFixed(2)}" stroke-dasharray="${sw * 1.4} ${sw * 1.1}" opacity="0.72" />`);
        gChunks.push(drawArrowV(xDim, y1s, y2s, col, lw));
        const my = (y1s + y2s) / 2;
        const vLbl = d.label.replace(/^槽高\s*/, "");
        const tw = Math.max(vLbl.length * fsz * 0.62 + fsz * 0.7, fsz * 2.4);
        const th = fsz * 1.28;
        gChunks.push(
          `<g transform="rotate(-90 ${xDim.toFixed(2)} ${my.toFixed(2)})">` +
          `<rect x="${(xDim - tw / 2).toFixed(2)}" y="${(my - th / 2).toFixed(2)}" width="${tw.toFixed(2)}" height="${th.toFixed(2)}" rx="${sw * 0.7}" fill="#ffffff" fill-opacity="0.95" />` +
          `<text x="${xDim.toFixed(2)}" y="${(my + fsz * 0.30).toFixed(2)}" text-anchor="middle" font-size="${fsz.toFixed(2)}" font-weight="700" fill="${col}">${escHtml(vLbl)}</text>` +
          `</g>`
        );
      } else if (d.kind === "pcd") {
        const cys = toY(d.cy);
        if (d.is_full_circle) {
          gChunks.push(`<circle cx="${d.cx}" cy="${cys.toFixed(2)}" r="${d.r}" fill="none" stroke="${col}" stroke-width="${sw * 0.65}" stroke-dasharray="${sw * 3.0} ${sw * 1.5} ${sw * 0.8} ${sw * 1.5}" />`);
        } else {
          const a0 = 52 * Math.PI / 180, a1 = 128 * Math.PI / 180;
          const sx0 = d.cx + d.r * Math.cos(a0), sy0 = toY(d.cy + d.r * Math.sin(a0));
          const sx1 = d.cx + d.r * Math.cos(a1), sy1 = toY(d.cy + d.r * Math.sin(a1));
          gChunks.push(`<path d="M${sx0.toFixed(2)},${sy0.toFixed(2)} A${d.r},${d.r} 0 0,0 ${sx1.toFixed(2)},${sy1.toFixed(2)}" fill="none" stroke="${col}" stroke-width="${sw * 0.7}" stroke-dasharray="${sw * 3.0} ${sw * 1.5} ${sw * 0.8} ${sw * 1.5}" />`);
        }
        const cp = calloutPos.get(d.id);
        const tx = xCallR, ty = cp ? cp.ly : cys;
        const ex = cp ? cp.ex : d.cx + d.r, ey = cp ? cp.ey : cys;
        gChunks.push(`<polyline points="${ex.toFixed(2)},${ey.toFixed(2)} ${(tx - sw * 2.5).toFixed(2)},${ty.toFixed(2)} ${tx.toFixed(2)},${ty.toFixed(2)}" fill="none" stroke="${col}" stroke-width="${lw.toFixed(2)}" />`);
        gChunks.push(`<circle cx="${ex.toFixed(2)}" cy="${ey.toFixed(2)}" r="${sw * 0.85}" fill="${col}" />`);
        gChunks.push(`<text x="${(tx + sw * 1.2).toFixed(2)}" y="${(ty + fsz * 0.32).toFixed(2)}" text-anchor="start" font-size="${fsz.toFixed(2)}" font-weight="700" fill="${col}">${escHtml(d.label)}</text>`);
      } else if (d.kind === "diameter") {
        const cp = calloutPos.get(d.id);
        const dirRight = !cp || cp.side === "right";
        const lx = dirRight ? xCallR : xCallL;
        const ly = cp ? cp.ly : toY(d.cy);
        const ex = cp ? cp.ex : d.cx, ey = cp ? cp.ey : toY(d.cy);
        const elbowX = dirRight ? lx - sw * 2.5 : lx + sw * 2.5;
        gChunks.push(`<polyline points="${ex.toFixed(2)},${ey.toFixed(2)} ${elbowX.toFixed(2)},${ly.toFixed(2)} ${lx.toFixed(2)},${ly.toFixed(2)}" fill="none" stroke="${col}" stroke-width="${lw.toFixed(2)}" />`);
        gChunks.push(`<circle cx="${ex.toFixed(2)}" cy="${ey.toFixed(2)}" r="${sw * 0.85}" fill="${col}" />`);
        gChunks.push(`<text x="${(lx + (dirRight ? sw * 1.2 : -sw * 1.2)).toFixed(2)}" y="${(ly + fsz * 0.32).toFixed(2)}" text-anchor="${dirRight ? "start" : "end"}" font-size="${fsz.toFixed(2)}" font-weight="700" fill="${col}">${escHtml(d.label)}</text>`);
      } else if (d.kind === "radius") {
        const ang = (d.angle_deg || 75) * Math.PI / 180;
        const px = d.cx + d.r * Math.cos(ang), py = toY(d.cy + d.r * Math.sin(ang));
        const isOut = d.category === "外廓半径";
        if (isOut) {
          const ix = d.cx + (d.r - 18) * Math.cos(ang), iy = toY(d.cy + (d.r - 18) * Math.sin(ang));
          const lx = px + 26, ly = py - 18;
          gChunks.push(`<polyline points="${ix.toFixed(2)},${iy.toFixed(2)} ${px.toFixed(2)},${py.toFixed(2)} ${lx.toFixed(2)},${ly.toFixed(2)}" fill="none" stroke="${col}" stroke-width="${lw.toFixed(2)}" />`);
          gChunks.push(`<circle cx="${px.toFixed(2)}" cy="${py.toFixed(2)}" r="${sw * 1.0}" fill="${col}" />`);
          gChunks.push(`<text x="${(lx + sw).toFixed(2)}" y="${(ly + fsz * 0.32).toFixed(2)}" text-anchor="start" font-size="${(fsz * 1.06).toFixed(2)}" font-weight="700" fill="${col}">${escHtml(d.label)}</text>`);
        } else {
          // Pull inner radius leader cleanly DOWN into the open concave cavity below the inner arc!
          const ix = d.cx + (d.r - 26) * Math.cos(ang), iy = toY(d.cy + (d.r - 26) * Math.sin(ang));
          const lx = ix - 16, ly = iy + 6;
          gChunks.push(`<polyline points="${px.toFixed(2)},${py.toFixed(2)} ${ix.toFixed(2)},${iy.toFixed(2)} ${lx.toFixed(2)},${ly.toFixed(2)}" fill="none" stroke="${col}" stroke-width="${lw.toFixed(2)}" />`);
          gChunks.push(`<circle cx="${px.toFixed(2)}" cy="${py.toFixed(2)}" r="${sw * 1.0}" fill="${col}" />`);
          gChunks.push(`<text x="${(lx - sw).toFixed(2)}" y="${(ly + fsz * 0.34).toFixed(2)}" text-anchor="end" font-size="${(fsz * 1.06).toFixed(2)}" font-weight="700" fill="${col}">${escHtml(d.label)}</text>`);
        }
      } else if (d.kind === "angle" || d.kind === "angle_step" || d.kind === "angle_phase") {
        const rA = d.kind === "angle" ? d.r_arc : (d.kind === "angle_step" ? d.r_arc - 16 : d.r_arc);
        const a0r = d.a0_deg * Math.PI / 180, a1r = d.a1_deg * Math.PI / 180;
        const midR = 0.5 * (a0r + a1r);
        if (d.kind === "angle") {
          const sx0 = d.cx + rA * Math.cos(a0r), sy0 = toY(d.cy + rA * Math.sin(a0r));
          const sx1 = d.cx + rA * Math.cos(a1r), sy1 = toY(d.cy + rA * Math.sin(a1r));
          gChunks.push(`<path d="M${sx0.toFixed(2)},${sy0.toFixed(2)} A${rA},${rA} 0 0,0 ${sx1.toFixed(2)},${sy1.toFixed(2)}" fill="none" stroke="${col}" stroke-width="${lw.toFixed(2)}" />`);
          const tx = d.cx + (rA + fsz * 1.4) * Math.cos(midR), ty = toY(d.cy + (rA + fsz * 1.4) * Math.sin(midR));
          gChunks.push(`<text x="${tx.toFixed(2)}" y="${ty.toFixed(2)}" text-anchor="middle" font-size="${(fsz * 1.08).toFixed(2)}" font-weight="700" fill="${col}">包角 ${escHtml(d.label)}</text>`);
        } else {
          const tx = d.kind === "angle_step" ? (minx + w * 0.5) : (minx + w * 0.14);
          const ty = maxy + padBot * (d.kind === "angle_step" ? 0.42 : 0.72);
          gChunks.push(`<text x="${tx.toFixed(2)}" y="${ty.toFixed(2)}" text-anchor="middle" font-size="${(fsz * 0.96).toFixed(2)}" font-weight="700" fill="${col}">${escHtml(d.category + "：" + d.label)}</text>`);
        }
      }
      parts.push(`<g class="dof-dim-group" data-dof-id="${d.id}" opacity="${op}" style="cursor:pointer;"><title>${escHtml(`#${d.id} [${d.category}] ${d.label} (SolveSpace 消去 ${d.dof_reduced} 自由度 → 剩余 DOF=${d.remaining_dof})`)}</title>${gChunks.join("")}</g>`);
    }

    // Real SolveSpace C++ Verification Proof Banner at Top of SVG!
    const proofTxt = `SolveSpace C++ (py-slvs) 实算 · DOF: ${fcd.initial_dof}→${fcd.final_dof} · 显式 ${fcd.explicit_dim_count} 项（隐式 ${fcd.implicit_count} / 剔除冗余 ${fcd.rejected_redundant_count}）· 扰动重构误差 ${fcd.reconstruct_max_err_mm ?? 0} mm`;
    const bH = fsz * 1.75;
    parts.push(`<rect x="${(vx + vw * 0.02).toFixed(2)}" y="${(vy + vh * 0.018).toFixed(2)}" width="${(vw * 0.96).toFixed(2)}" height="${bH.toFixed(2)}" rx="${sw}" fill="#eaf6f5" stroke="#99d5cf" stroke-width="${sw * 0.55}" />`);
    parts.push(`<text x="${(vx + vw * 0.50).toFixed(2)}" y="${(vy + vh * 0.018 + bH * 0.68).toFixed(2)}" text-anchor="middle" font-size="${(fsz * 0.90).toFixed(2)}" font-weight="700" fill="#0e8f86">${escHtml(proofTxt)}</text>`);
  } else if (dimLevel === "full") {
    // Fallback if non-2D or solver unavailable
    parts.push(`<rect x="${vx + vw * 0.02}" y="${vy + vh * 0.03}" width="${vw * 0.58}" height="${dimFs * 1.8}" rx="${sw}" fill="#fdf6e9" stroke="#e7d1a7" stroke-width="${sw * 0.6}" />`);
    parts.push(`<text x="${vx + vw * 0.035}" y="${vy + vh * 0.03 + dimFs * 1.25}" font-size="${dimFs * 0.88}" font-weight="700" fill="#8a5a10">当前视图暂无 2D 全约束求解数据</text>`);
  }

  if (dimLevel === "repair") {
    const corners = p.features.sharp_corners || [];
    const c0 = corners.length ? [...corners].sort((a, b) => a.angle_deg - b.angle_deg)[0] : { x: minx + w * 0.2, y: miny + h * 0.5, angle_deg: 90 };
    const cx0 = c0.x, cy0 = toY(c0.y);
    const rRing = Math.max(Math.min(w, h) * 0.14, 12);
    const ix = maxx + padR * 0.12;
    const iw = padR * 0.80;
    const ih = h * 0.78;
    const iy = miny + (h - ih) / 2;
    parts.push(`<circle cx="${cx0}" cy="${cy0.toFixed(2)}" r="${rRing}" fill="none" stroke="#b0452e" stroke-width="${sw * 1.0}" stroke-dasharray="${sw * 2.5} ${sw * 1.5}" />`);
    parts.push(`<line x1="${cx0 + rRing}" y1="${cy0.toFixed(2)}" x2="${ix}" y2="${(iy + ih * 0.45).toFixed(2)}" stroke="#b0452e" stroke-width="${sw * 0.85}" stroke-dasharray="${sw * 2.2} ${sw * 1.5}" />`);
    parts.push(`<rect x="${ix}" y="${iy}" width="${iw}" height="${ih}" rx="${sw * 1.5}" fill="#fffaf7" stroke="#b0452e" stroke-width="${sw * 1.0}" />`);
    parts.push(`<text x="${ix + iw / 2}" y="${iy + dimFs * 1.5}" text-anchor="middle" font-size="${dimFs * 0.95}" font-weight="700" fill="#b0452e">局部放大 A (2:1) · 手工校修小图</text>`);
    // Stylized enlarged corner fillet inside inset
    const gx0 = ix + iw * 0.22, gx1 = ix + iw * 0.72, gy0 = iy + ih * 0.34, gy1 = iy + ih * 0.66;
    parts.push(`<path d="M${gx0},${gy1} L${gx0},${gy0 + ih * 0.08} Q${gx0},${gy0} ${gx0 + iw * 0.1},${gy0} L${gx1},${gy0}" fill="none" stroke="#0f294a" stroke-width="${sw * 1.3}" />`);
    parts.push(`<path d="M${gx0},${gy0 + ih * 0.08} Q${gx0},${gy0} ${gx0 + iw * 0.1},${gy0}" fill="none" stroke="#b0452e" stroke-width="${sw * 2.2}" />`);
    parts.push(`<text x="${ix + iw / 2}" y="${iy + ih * 0.78}" text-anchor="middle" font-size="${dimFs * 0.9}" font-weight="700" fill="#0f294a">钳工倒钝 R0.3（实测 ${c0.angle_deg}°）</text>`);
    parts.push(`<text x="${ix + iw / 2}" y="${iy + ih * 0.91}" text-anchor="middle" font-size="${dimFs * 0.85}" font-weight="700" fill="#b0452e">由尺寸 W=${w.toFixed(1)}±0.15 保证</text>`);
    parts.push(`<rect x="${vx + vw * 0.02}" y="${vy + vh * 0.03}" width="${vw * 0.50}" height="${dimFs * 1.8}" rx="${sw}" fill="#fdf6e9" stroke="#e7d1a7" stroke-width="${sw * 0.6}" />`);
    parts.push(`<text x="${vx + vw * 0.035}" y="${vy + vh * 0.03 + dimFs * 1.25}" font-size="${dimFs * 0.88}" font-weight="700" fill="#8a5a10">原型示意 · 手工校修局部放大保证小图（后续补足自动裁剪生成）</text>`);
  }

  // Non-overlapping callout annotations
  if (showAnnots && p.annotations) {
    const rCirc = Math.max(w * 0.022, 3.0);
    const fsT = Math.max(boxH * 0.29, 3.0);
    const fsD = Math.max(boxH * 0.22, 2.35);
    const clipTxt = (s, maxLen) => (s.length > maxLen ? s.slice(0, maxLen - 1) + "…" : s);

    // Ensure vertical spacing in SVG space never overlaps given our boxH
    const leftItems = p.annotations.filter((a) => a.side === "left").map((a) => ({ ...a, sy: toY(a.label_y) }));
    const rightItems = p.annotations.filter((a) => a.side !== "left").map((a) => ({ ...a, sy: toY(a.label_y) }));
    const minSep = boxH * 1.18;

    const relaxSvg = (arr) => {
      arr.sort((a, b) => a.sy - b.sy);
      for (let i = 1; i < arr.length; i++) {
        if (arr[i].sy - arr[i - 1].sy < minSep) {
          arr[i].sy = arr[i - 1].sy + minSep;
        }
      }
      if (arr.length) {
        const mid = (arr[0].sy + arr[arr.length - 1].sy) / 2;
        const targetMid = (miny + maxy) / 2;
        const shift = targetMid - mid;
        for (const it of arr) it.sy += shift;
      }
    };
    relaxSvg(leftItems);
    relaxSvg(rightItems);

    for (const a of [...leftItems, ...rightItems]) {
      const ax = a.x;
      const ay = toY(a.y);
      const isLeft = a.side === "left";
      const anchorEdgeX = isLeft ? minx - w * 0.14 : maxx + w * 0.14;
      const rx = isLeft ? anchorEdgeX - boxW : anchorEdgeX;
      const ry = a.sy - boxH / 2;
      const isSel = state.activeAnnotId === a.id;
      const strokeW = isSel ? sw * 1.3 : sw * 0.65;
      const bgFill = isSel ? "#edf4fa" : "#ffffff";

      // Clean elbow leader line
      const midX = isLeft ? Math.min(ax, minx - w * 0.05) : Math.max(ax, maxx + w * 0.05);
      parts.push(
        `<polyline points="${ax.toFixed(2)},${ay.toFixed(2)} ${midX.toFixed(2)},${a.sy.toFixed(2)} ${anchorEdgeX.toFixed(2)},${a.sy.toFixed(2)}" fill="none" stroke="${a.color}" stroke-width="${sw * 0.6}" stroke-dasharray="${sw * 1.8} ${sw * 1.2}" />`
      );
      parts.push(
        `<g class="annot-group" data-annot-id="${a.id}" style="cursor:pointer;">` +
        `<circle cx="${ax.toFixed(2)}" cy="${ay.toFixed(2)}" r="${rCirc}" fill="#ffffff" stroke="${a.color}" stroke-width="${sw * 0.85}" />` +
        `<text x="${ax.toFixed(2)}" y="${(ay + rCirc * 0.35).toFixed(2)}" text-anchor="middle" font-size="${rCirc * 1.15}" font-weight="700" fill="${a.color}">${a.id}</text>` +
        `<rect x="${rx.toFixed(2)}" y="${ry.toFixed(2)}" width="${boxW.toFixed(2)}" height="${boxH.toFixed(2)}" rx="${sw * 1.6}" fill="${bgFill}" stroke="${a.color}" stroke-width="${strokeW}" />` +
        `<text x="${(rx + boxW * 0.045).toFixed(2)}" y="${(ry + boxH * 0.43).toFixed(2)}" font-size="${fsT}" font-weight="700" fill="#0f294a">${escHtml(a.id + ". " + clipTxt(a.title, 22))}</text>` +
        `<text x="${(rx + boxW * 0.045).toFixed(2)}" y="${(ry + boxH * 0.79).toFixed(2)}" font-size="${fsD}" fill="#475569">${escHtml(clipTxt(a.detail, 26))}</text>` +
        `</g>`
      );
    }
  }

  svg.innerHTML = parts.join("");
  svg.querySelectorAll(".annot-group").forEach((el) => {
    el.addEventListener("click", () => {
      const id = parseInt(el.dataset.annotId, 10);
      state.activeAnnotId = state.activeAnnotId === id ? null : id;
      render2dSvg(p);
      highlightInspectRow();
    });
  });
  svg.querySelectorAll(".dof-dim-group").forEach((el) => {
    el.addEventListener("click", () => {
      const id = parseInt(el.dataset.dofId, 10);
      state.activeDofDimId = state.activeDofDimId === id ? null : id;
      render2dSvg(p);
      highlightInspectRow();
    });
  });
}

/* ==================== VIEW 1: ZERO-DEPENDENCY INTERACTIVE 3D CAD VIEWER ==================== */
function stop3dLoop() {
  if (state.viewer3d.rafId) {
    cancelAnimationFrame(state.viewer3d.rafId);
    state.viewer3d.rafId = null;
  }
}

function render3dCanvas() {
  if (!state.data || state.data.parsed.mode !== "3d") return;
  const canvas = $("cad3dCanvas");
  const rect = canvas.getBoundingClientRect();
  const dpr = Math.min(window.devicePixelRatio || 1, 2);
  const W = Math.max(Math.floor(rect.width), 320);
  const H = Math.max(Math.floor(rect.height), 260);
  if (canvas.width !== Math.floor(W * dpr) || canvas.height !== Math.floor(H * dpr)) {
    canvas.width = Math.floor(W * dpr);
    canvas.height = Math.floor(H * dpr);
  }
  const ctx = canvas.getContext("2d");
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, W, H);

  const g3 = state.data.parsed.geometry_3d;
  if (!g3 || !g3.vertices || !g3.faces) return;

  const verts = g3.vertices;
  const faces = g3.faces;
  const sharp = g3.sharp_edges || [];
  const ext = g3.extents || [100, 100, 100];
  const maxDim = Math.max(ext[0], ext[1], ext[2], 1);
  const scale = (Math.min(W, H) * 0.64 / maxDim) * state.viewer3d.zoom;

  const cy = Math.cos(state.viewer3d.yaw), sy = Math.sin(state.viewer3d.yaw);
  const cp = Math.cos(state.viewer3d.pitch), sp = Math.sin(state.viewer3d.pitch);

  // Transform all vertices once (CAD Z-up -> screen view space)
  const nV = verts.length;
  const px = new Float32Array(nV);
  const py = new Float32Array(nV);
  const pz = new Float32Array(nV);
  const vx3 = new Float32Array(nV);
  const vy3 = new Float32Array(nV);
  const vz3 = new Float32Array(nV);

  const cx = W * 0.5;
  const cyScr = H * 0.51;
  const camDist = maxDim * 3.6;

  for (let i = 0; i < nV; i++) {
    const x = verts[i][0];
    const y = verts[i][1];
    const z = verts[i][2];
    // Rotate around Z (yaw)
    const x1 = x * cy - y * sy;
    const y1 = x * sy + y * cy;
    // Rotate around X (pitch) so Z is up
    const y2 = y1 * cp - z * sp;
    const z2 = y1 * sp + z * cp;
    vx3[i] = x1;
    vy3[i] = z2; // up
    vz3[i] = y2; // depth into screen
    const persp = camDist / Math.max(camDist + y2, 10);
    px[i] = cx + x1 * scale * persp;
    py[i] = cyScr - z2 * scale * persp;
    pz[i] = y2;
  }

  const showSolid = $("chk3dSolid").checked;
  const showEdges = $("chk3dEdges").checked;

  // Painter's algorithm shaded triangles
  if (showSolid) {
    const drawList = [];
    // Normalized key light direction in view space
    const lx = 0.45, ly = 0.65, lz = -0.61;
    for (let i = 0; i < faces.length; i++) {
      const f = faces[i];
      const a = f[0], b = f[1], c = f[2];
      const ux = vx3[b] - vx3[a], uy = vy3[b] - vy3[a], uz = vz3[b] - vz3[a];
      const wx = vx3[c] - vx3[a], wy = vy3[c] - vy3[a], wz = vz3[c] - vz3[a];
      let nx = uy * wz - uz * wy;
      let ny = uz * wx - ux * wz;
      let nz = ux * wy - uy * wx;
      const len = Math.hypot(nx, ny, nz) || 1;
      nx /= len; ny /= len; nz /= len;
      const diff = Math.abs(nx * lx + ny * ly + nz * lz);
      const shade = 0.36 + 0.64 * diff;
      const zAvg = (pz[a] + pz[b] + pz[c]) / 3;
      drawList.push([zAvg, a, b, c, shade]);
    }
    drawList.sort((u, v) => v[0] - u[0]); // far to near

    ctx.lineWidth = 0.45;
    for (let i = 0; i < drawList.length; i++) {
      const [, a, b, c, shade] = drawList[i];
      const r = Math.round(145 + shade * 82);
      const g = Math.round(176 + shade * 64);
      const bl = Math.round(206 + shade * 45);
      ctx.fillStyle = `rgb(${r},${g},${bl})`;
      ctx.strokeStyle = `rgba(31, 95, 158, 0.26)`;
      ctx.beginPath();
      ctx.moveTo(px[a], py[a]);
      ctx.lineTo(px[b], py[b]);
      ctx.lineTo(px[c], py[c]);
      ctx.closePath();
      ctx.fill();
      ctx.stroke();
    }
  }

  // Highlighted sharp dihedral edges (>38°) in crisp engineering rust-red
  if (showEdges && sharp.length > 0) {
    ctx.strokeStyle = showSolid ? "rgba(176, 69, 46, 0.85)" : "#0f294a";
    ctx.lineWidth = showSolid ? 1.25 : 1.0;
    ctx.beginPath();
    for (let i = 0; i < sharp.length; i++) {
      const a = sharp[i][0], b = sharp[i][1];
      ctx.moveTo(px[a], py[a]);
      ctx.lineTo(px[b], py[b]);
    }
    ctx.stroke();
  }

  // Compact XYZ triad in top-left
  const tx = 44, ty = 44, tl = 22;
  const axes = [
    ["X", [1, 0, 0], "#b0452e"],
    ["Y", [0, 1, 0], "#0e8f86"],
    ["Z", [0, 0, 1], "#1f6fb2"],
  ];
  ctx.font = "bold 11px sans-serif";
  for (const [lbl, [ax, ay, az], col] of axes) {
    const x1 = ax * cy - ay * sy;
    const y1 = ax * sy + ay * cy;
    const z2 = y1 * sp + az * cp;
    ctx.strokeStyle = col;
    ctx.lineWidth = 1.8;
    ctx.beginPath();
    ctx.moveTo(tx, ty);
    ctx.lineTo(tx + x1 * tl, ty - z2 * tl);
    ctx.stroke();
    ctx.fillStyle = col;
    ctx.fillText(lbl, tx + x1 * (tl + 8) - 3, ty - z2 * (tl + 8) + 4);
  }

  if ($("chk3dSpin").checked && state.activeTab === "cad" && state.data.parsed.mode === "3d") {
    state.viewer3d.yaw += 0.008;
    state.viewer3d.rafId = requestAnimationFrame(render3dCanvas);
  } else {
    state.viewer3d.rafId = null;
  }
}

/* ==================== VIEW 1: AGENT CONSOLE ==================== */
function renderInspectOrDofList(p2d) {
  const dimLevel = $("dimLevelSelect") ? $("dimLevelSelect").value : "feature";
  const fcd = p2d && p2d.full_constraint_dims;
  const iList = $("inspectList");
  const titleEl = $("inspectCardTitle");

  if (dimLevel === "full" && fcd && fcd.dimensions && fcd.dimensions.length > 0) {
    if (titleEl) titleEl.textContent = `SolveSpace C++ 全约束尺寸清单（DOF=${fcd.final_dof}）`;
    $("inspectCount").textContent = `${fcd.explicit_dim_count} 显式 / ${fcd.implicit_count} 隐式`;
    const proofBg = fcd.perturbation_verified ? "#eaf6f5" : "#fdf6e9";
    const proofCol = fcd.perturbation_verified ? "#0e8f86" : "#b87a1e";
    const proofHeader = `
      <div class="inspect-row" style="background:${proofBg};border-color:${proofCol};cursor:default;">
        <span class="inspect-num" style="background:${proofCol}">✓</span>
        <div>
          <div class="inspect-title" style="color:${proofCol}">SolveSpace 数值重构证明通过（误差 ${fcd.reconstruct_max_err_mm ?? 0} mm）</div>
          <div class="inspect-detail">自由度 ${fcd.initial_dof}→${fcd.final_dof} · 自动剔除 ${fcd.rejected_redundant_count} 条冗余约束 · ${escHtml(fcd.datum.label)}</div>
        </div>
      </div>`;
    iList.innerHTML =
      proofHeader +
      fcd.dimensions
        .map((d) => {
          const col =
            d.category === "总体外形" || d.category === "外廓半径" || d.category === "扇红包角"
              ? "#b0452e"
              : d.category === "分度圆阵列" || d.category === "孔径特征" || d.category === "内廓半径"
              ? "#0e8f86"
              : "#1f6fb2";
          return `
            <div class="inspect-row ${state.activeDofDimId === d.id ? "active" : ""}" data-dof-id="${d.id}">
              <span class="inspect-num" style="background:${col}">${d.id}</span>
              <div>
                <div class="inspect-title">[${escHtml(d.category)}] ${escHtml(d.label)}</div>
                <div class="inspect-detail">消去 ${d.dof_reduced} 自由度 → 剩余 DOF = ${d.remaining_dof}</div>
              </div>
            </div>`;
        })
        .join("");
    iList.querySelectorAll(".inspect-row[data-dof-id]").forEach((row) => {
      row.addEventListener("click", () => {
        const id = parseInt(row.dataset.dofId, 10);
        state.activeDofDimId = state.activeDofDimId === id ? null : id;
        highlightInspectRow();
        render2dSvg(p2d);
      });
    });
    return;
  }

  // Standard manual inspection callout list
  if (titleEl) titleEl.textContent = "人工重点检查区域（点击联动标注）";
  const annots = (p2d && p2d.annotations) || [];
  $("inspectCount").textContent = `${annots.length} 处`;
  iList.innerHTML = annots
    .map(
      (a) => `
      <div class="inspect-row ${state.activeAnnotId === a.id ? "active" : ""}" data-annot-id="${a.id}">
        <span class="inspect-num" style="background:${escHtml(a.color)}">${a.id}</span>
        <div>
          <div class="inspect-title">${escHtml(a.title)}</div>
          <div class="inspect-detail">${escHtml(a.detail)}</div>
        </div>
      </div>`
    )
    .join("");
  iList.querySelectorAll(".inspect-row[data-annot-id]").forEach((row) => {
    row.addEventListener("click", () => {
      const id = parseInt(row.dataset.annotId, 10);
      state.activeAnnotId = state.activeAnnotId === id ? null : id;
      highlightInspectRow();
      if (state.data) {
        const p = state.data.parsed;
        if (p.mode === "2d") render2dSvg(p);
        else if (p.has_paired_2d && state.cadViewSubmode === "2d") render2dSvg(p.paired_2d);
      }
    });
  });
}

function renderAgentConsole(audit, trace, reply, annots, parsedSrc) {
  const badge = $("auditBadge");
  const hadRepair = trace.some((t) => t.status === "warn");
  badge.textContent = hadRepair ? "审计拦截 → 自动自修复" : (audit.passed ? "四级审计通过" : "存在告警");
  badge.className = "pill " + (hadRepair ? "pill-teal" : audit.passed ? "pill-teal" : "pill-amber");

  $("agentReply").textContent = reply || "";
  $("traceCount").textContent = `${trace.length} 步`;

  const tList = $("traceList");
  tList.innerHTML = trace
    .map(
      (t) => `
      <div class="trace-item ${t.status === "warn" ? "warn" : t.status === "ok" ? "ok" : ""}">
        <div class="trace-top">
          <span class="trace-phase">${escHtml(t.phase)}</span>
          <span class="muted">${escHtml(t.agent)}</span>
          <span class="trace-tool">${escHtml(t.tool)}</span>
        </div>
        <div class="trace-detail">${escHtml(t.detail)}</div>
      </div>`
    )
    .join("");

  renderInspectOrDofList(parsedSrc || { annotations: annots || [] });
}

function highlightInspectRow() {
  $("inspectList").querySelectorAll(".inspect-row[data-annot-id]").forEach((r) => {
    const id = parseInt(r.dataset.annotId, 10);
    r.classList.toggle("active", state.activeAnnotId === id);
  });
  $("inspectList").querySelectorAll(".inspect-row[data-dof-id]").forEach((r) => {
    const id = parseInt(r.dataset.dofId, 10);
    r.classList.toggle("active", state.activeDofDimId === id);
  });
}

/* ==================== VIEW 2: REAL-SHAPE & NON-RECTANGULAR NESTING ==================== */
function renderNestingView(nest, parsed) {
  const isNA = !!nest.not_applicable;
  $("nestRollingNote").textContent = parsed.has_paired_2d
    ? `配套 2D 展开图实算（${nest.part_w_mm}×${nest.part_h_mm}mm）· ${nest.rolling_note}`
    : nest.rolling_note;
  $("nestPlaced").textContent = isNA ? "不适用" : `${nest.placed_count} 件`;
  const gainNote = !isNA && nest.gain_pcs > 0
    ? `较矩形外框(${nest.bbox_baseline_count}件)多排 +${nest.gain_pcs} 件 (+${nest.gain_pct}%)`
    : (isNA ? "压铸模具型腔成形" : `单件包络 ${nest.part_w_mm} × ${nest.part_h_mm} mm`);
  $("nestBlankDim").textContent = gainNote;
  $("nestSheets").textContent = isNA ? "--" : `${nest.sheet_count} 张`;
  $("nestAlgo").textContent = nest.algorithm;
  $("nestBboxUtil").textContent = isNA ? "--" : `${nest.bbox_utilization_pct}%`;
  $("nestNetUtil").textContent = isNA ? "--" : `${nest.net_utilization_pct}%`;
  if ($("nestGainSub")) {
    $("nestGainSub").textContent = !isNA && nest.is_true_shape && nest.gain_pcs > 0
      ? `非矩形互锁实算（矩形基准净材 ${nest.bbox_baseline_net_util_pct}%）`
      : "扣除内孔与切角";
  }
  if ($("nestCanvasTitle")) {
    $("nestCanvasTitle").textContent = nest.is_true_shape
      ? "非矩形实形互锁排布预览（Shapely 碰撞验证）"
      : "板材实形排布预览";
  }

  const pager = $("sheetPager");
  pager.innerHTML = "";
  const svg = $("nestSvg");
  if (isNA) {
    svg.setAttribute("viewBox", "0 0 900 320");
    svg.innerHTML =
      `<rect x="60" y="50" width="780" height="220" rx="10" fill="#f8fafc" stroke="#cbd5e1" stroke-dasharray="8 6" stroke-width="1.5" />` +
      `<text x="450" y="148" text-anchor="middle" font-size="18" font-weight="700" fill="#0f294a">本件为三维铝合金压铸壳体，无需激光平板排料</text>` +
      `<text x="450" y="182" text-anchor="middle" font-size="13.5" fill="#475569">工艺规程中自动按压铸模具型腔成形与 72% 工艺出品率核算合金投料毛重</text>`;
    return;
  }

  const totalSheets = Math.max(nest.sheet_count, 1);
  if (state.nestSheetIdx >= totalSheets) state.nestSheetIdx = 0;
  for (let i = 0; i < totalSheets; i++) {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "btn btn-xs " + (i === state.nestSheetIdx ? "btn-primary" : "btn-outline");
    b.textContent = `第 ${i + 1} 张板`;
    b.addEventListener("click", () => {
      state.nestSheetIdx = i;
      renderNestingView(nest, parsed);
    });
    pager.appendChild(b);
  }

  const sw = nest.sheet_w_mm;
  const sh = nest.sheet_h_mm;
  const mg = nest.margin_mm;
  const padX = sw * 0.045;
  const padY = sh * 0.11;
  svg.setAttribute("viewBox", `${-padX} ${-padY * 0.65} ${sw + padX * 2} ${sh + padY * 1.45}`);

  const items = nest.placements.filter((p) => p.bin === state.nestSheetIdx);
  const strokeUnit = Math.max(sw, sh) * 0.0022;
  const fs = Math.max(Math.min(sw, sh) * 0.026, 11);

  const parts = [];
  // Raw sheet
  parts.push(`<rect x="0" y="0" width="${sw}" height="${sh}" fill="#eef3f8" stroke="#0f294a" stroke-width="${strokeUnit * 1.5}" />`);
  // Usable margin area
  parts.push(`<rect x="${mg}" y="${mg}" width="${sw - 2 * mg}" height="${sh - 2 * mg}" fill="none" stroke="#94a3b8" stroke-width="${strokeUnit}" stroke-dasharray="${strokeUnit * 4} ${strokeUnit * 3}" />`);
  // Dimensions caption
  const modeCap = nest.is_true_shape ? "非矩形实形互锁" : "实形轮廓排布";
  parts.push(`<text x="${sw / 2}" y="${sh + padY * 0.52}" text-anchor="middle" font-size="${fs}" fill="#475569" font-weight="600">原板材 ${sw} × ${sh} mm（留边 ${mg} mm · 割缝 ${nest.kerf_mm} mm · ${modeCap}排入 ${items.length} 件）</text>`);

  for (const p of items) {
    const ang = p.angle_deg !== undefined ? p.angle_deg : (p.rotated ? 90 : 0);
    let fill = "#dcebf7", stroke = "#1f6fb2", angTxt = "0°轧制方向";
    if (ang === 180) {
      fill = "#dcfce7"; stroke = "#0f766e"; angTxt = "180°反向互锁(同轧向)";
    } else if (ang === 90 || ang === 270) {
      fill = "#eaf6f5"; stroke = "#0e8f86"; angTxt = `${ang}°旋转`;
    }
    const tip = `${p.label} | 坐标(${p.x}, ${p.y}) | ${p.w}×${p.h}mm | ${angTxt}`;

    let shapeSvg = "";
    if (p.polygon && p.polygon.length >= 3) {
      const ptsStr = p.polygon.map(([px, py]) => `${px},${(sh - py).toFixed(1)}`).join(" ");
      shapeSvg += `<polygon points="${ptsStr}" fill="${fill}" stroke="${stroke}" stroke-width="${strokeUnit * 1.05}" stroke-linejoin="round" />`;
      if (p.holes && p.holes.length) {
        for (const hpts of p.holes) {
          if (hpts.length >= 3) {
            const hStr = hpts.map(([hx, hy]) => `${hx},${(sh - hy).toFixed(1)}`).join(" ");
            shapeSvg += `<polygon points="${hStr}" fill="#fafcff" stroke="${stroke}" stroke-width="${strokeUnit * 0.7}" />`;
          }
        }
      }
    } else {
      const ySvg = sh - p.y - p.h;
      shapeSvg = `<rect x="${p.x}" y="${ySvg.toFixed(2)}" width="${p.w}" height="${p.h}" fill="${fill}" stroke="${stroke}" stroke-width="${strokeUnit * 1.15}" />`;
    }

    const cxSvg = p.cx !== undefined ? p.cx : (p.x + p.w / 2);
    const cySvg = p.cy !== undefined ? (sh - p.cy) : (sh - p.y - p.h / 2);
    const lblFs = Math.min(fs * 0.88, Math.min(p.w, p.h) * 0.28);
    parts.push(
      `<g>` +
      `<title>${escHtml(tip)}</title>` +
      shapeSvg +
      (p.w > sw * 0.055 && p.h > sh * 0.075
        ? `<text x="${cxSvg.toFixed(1)}" y="${(cySvg + lblFs * 0.34).toFixed(1)}" text-anchor="middle" font-size="${lblFs.toFixed(1)}" font-weight="700" fill="#0f294a">#${p.id}</text>`
        : "") +
      `</g>`
    );
  }
  svg.innerHTML = parts.join("");
}

/* ==================== VIEW 3: LANDSCAPE PROCESS BOOK ==================== */
function renderBookNavAndSheet() {
  if (!state.data) return;
  const { parsed, nesting, spec, audit } = state.data;
  const ops = spec.operations;
  const totalPages = 3 + ops.length;

  const navItems = [
    { idx: 0, label: "封面与生产指标", pg: "P1" },
    { idx: 1, label: "工序总目录", pg: "P2" },
    { idx: 2, label: "量具装备与辅料", pg: "P3" },
  ];
  ops.forEach((op, i) => {
    navItems.push({ idx: 3 + i, label: `${op.op_no} · ${op.name}`, pg: `P${4 + i}`, isOp: true });
  });

  $("bookPageBadge").textContent = `P${state.bookPageIdx + 1} / ${totalPages}`;
  $("btnBookPrev").disabled = state.bookPageIdx <= 0;
  $("btnBookNext").disabled = state.bookPageIdx >= totalPages - 1;

  const list = $("bookNavList");
  list.innerHTML =
    navItems
      .slice(0, 3)
      .map(
        (it) =>
          `<button class="book-nav-item ${state.bookPageIdx === it.idx ? "active" : ""}" data-bidx="${it.idx}"><span>${escHtml(it.label)}</span><span class="book-nav-pg">${it.pg}</span></button>`
      )
      .join("") +
    `<div class="book-nav-sep">逐工序左图右文卡片（共 ${ops.length} 页）</div>` +
    navItems
      .slice(3)
      .map(
        (it) =>
          `<button class="book-nav-item ${state.bookPageIdx === it.idx ? "active" : ""}" data-bidx="${it.idx}"><span>${escHtml(it.label)}</span><span class="book-nav-pg">${it.pg}</span></button>`
      )
      .join("");

  list.querySelectorAll(".book-nav-item").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.bookPageIdx = parseInt(btn.dataset.bidx, 10);
      renderBookNavAndSheet();
    });
  });

  const sheet = $("bookSheet");
  const m = parsed.metrics;

  if (state.bookPageIdx === 0) {
    // PAGE 1: COVER
    sheet.innerHTML = `
      <div class="sheet-banner">
        <div class="sheet-kicker">航空发动机钣金智能工艺规程书（横屏 A4 模板 · 与导出 Word 一致）</div>
        <h2 class="sheet-h1">${escHtml(parsed.part_no)} · ${escHtml(parsed.part_type)}</h2>
        <div class="sheet-meta">规程编号：${escHtml(spec.spec_no)} &nbsp;|&nbsp; 材料牌号：${escHtml(parsed.material)} &nbsp;|&nbsp; 板厚/壁厚：δ = ${parsed.thickness_mm} mm</div>
      </div>
      <table class="data-table">
        <tbody>
          <tr>
            <td class="kv-key">零件图号</td><td><strong>${escHtml(parsed.part_no)}</strong></td>
            <td class="kv-key">材料牌号与密度</td><td>${escHtml(parsed.material)}（${parsed.density_g_cm3} g/cm³）</td>
          </tr>
          <tr>
            <td class="kv-key">CAD 源文件</td><td>${escHtml(parsed.filename)}（${parsed.has_paired_2d ? "配套 2D 展开 + 3D 成品双图实测" : parsed.mode.toUpperCase() + " 实测"}）</td>
            <td class="kv-key">板厚 / 壁厚来源</td><td>δ = ${parsed.thickness_mm} mm（${escHtml(parsed.thickness_source)}）</td>
          </tr>
          <tr>
            <td class="kv-key">外形包络尺寸</td><td>${m.bbox_w_mm.toFixed(2)} × ${m.bbox_h_mm.toFixed(2)} × ${m.bbox_z_mm.toFixed(2)} mm</td>
            <td class="kv-key">净面积 / 总切长</td><td>${m.net_area_mm2.toFixed(1)} mm² / ${m.total_cut_perimeter_mm.toFixed(1)} mm</td>
          </tr>
          <tr>
            <td class="kv-key">全表面积（含所有面）</td><td><strong>${m.total_surface_area_mm2.toFixed(1)} mm²</strong>（${m.total_surface_area_m2.toFixed(5)} m²）</td>
            <td class="kv-key">实体体积 / 净重</td><td>${m.volume_mm3.toFixed(1)} mm³（${m.volume_cm3.toFixed(3)} cm³） / ${m.mass_g.toFixed(1)} g</td>
          </tr>
          <tr>
            <td class="kv-key">毛料排布摘要</td><td>${nesting.not_applicable ? "压铸模具型腔成形（不适用平板排料，按 72% 工艺出品率核算投料）" : `${nesting.sheet_w_mm}×${nesting.sheet_h_mm} mm 排入 ${nesting.placed_count} 件（外框利用率 ${nesting.bbox_utilization_pct}%）`}</td>
            <td class="kv-key">规则审计与自修复</td><td style="color:#0e8f86;font-weight:600;">${escHtml(audit.repaired_log)}</td>
          </tr>
        </tbody>
      </table>
      <div class="signoff-grid">
        <div class="signoff-cell"><div class="signoff-h">智能体编制</div><div class="signoff-v">HIT 双智能体引擎</div></div>
        <div class="signoff-cell"><div class="signoff-h">工艺主管校对</div><div class="signoff-v">待签审</div></div>
        <div class="signoff-cell"><div class="signoff-h">标准化审查</div><div class="signoff-v">待签审</div></div>
        <div class="signoff-cell"><div class="signoff-h">质量/无损会签</div><div class="signoff-v">待签审</div></div>
        <div class="signoff-cell"><div class="signoff-h">总工艺师批准</div><div class="signoff-v">待签审</div></div>
      </div>`;
  } else if (state.bookPageIdx === 1) {
    // PAGE 2: PROCESS TOC
    sheet.innerHTML = `
      <h3 class="op-sec-title">一、工艺规程工序总目录（点击任意行跳转至对应左图右文工序页）</h3>
      <table class="data-table">
        <thead>
          <tr><th>工序号</th><th>工序名称</th><th>工作中心</th><th>主加工设备</th><th>配备工具 / 模具 / 千分尺量具</th><th>主要辅料</th><th>页次</th></tr>
        </thead>
        <tbody>
          ${ops
            .map(
              (op, i) => `
              <tr class="clickable" data-jump="${3 + i}">
                <td><strong>${escHtml(op.op_no)}</strong></td>
                <td><strong>${escHtml(op.name)}</strong></td>
                <td>${escHtml(op.center)}</td>
                <td>${escHtml(op.equip)}</td>
                <td>${escHtml(op.tools)}</td>
                <td>${escHtml(op.aux)}</td>
                <td>第 ${4 + i} 页</td>
              </tr>`
            )
            .join("")}
        </tbody>
      </table>`;
    sheet.querySelectorAll("tr[data-jump]").forEach((tr) => {
      tr.addEventListener("click", () => {
        state.bookPageIdx = parseInt(tr.dataset.jump, 10);
        renderBookNavAndSheet();
      });
    });
  } else if (state.bookPageIdx === 2) {
    // PAGE 3: GAUGES & AUX QUOTAS
    sheet.innerHTML = `
      <h3 class="op-sec-title">二、关键量具（千分尺 / 卡尺 / 通止规）精确选型表</h3>
      <table class="data-table" style="margin-bottom:16px;">
        <thead><tr><th>类别</th><th>精确规格</th><th>编码</th><th>CAD 图纸实测选型依据</th></tr></thead>
        <tbody>
          ${spec.gauges
            .map(
              (g) => `<tr><td><strong>${escHtml(g.type)}</strong></td><td>${escHtml(g.spec)}</td><td>${escHtml(g.code)}</td><td>${escHtml(g.reason)}</td></tr>`
            )
            .join("")}
        </tbody>
      </table>
      <h3 class="op-sec-title teal">三、主材与辅助材料消耗定额（基于 CAD 全表面积实算）</h3>
      <table class="data-table">
        <thead><tr><th>材料名称</th><th>适用工序</th><th>定额</th><th>实测计算与航标依据</th></tr></thead>
        <tbody>
          ${spec.materials_table
            .map(
              (mt) => `<tr><td><strong>主材：${escHtml(mt.grade)}</strong> (${escHtml(mt.spec)})</td><td>全流程</td><td>净重 ${mt.net_mass_g}g / 毛重 ${mt.gross_mass_g}g</td><td>${escHtml(mt.std)}</td></tr>`
            )
            .join("")}
          ${spec.aux_table
            .map(
              (a) => `<tr><td><strong>${escHtml(a.name)}</strong></td><td>${escHtml(a.op)}</td><td><strong>${escHtml(a.quota)}</strong></td><td>${escHtml(a.calc_basis)}</td></tr>`
            )
            .join("")}
        </tbody>
      </table>`;
  } else {
    // PAGES 4..N: DEDICATED LEFT-DRAWING / RIGHT-PREP-STEPS-RISKS CARD
    const op = ops[state.bookPageIdx - 3];
    const pageNo = state.bookPageIdx + 1;
    const sketchUrl = `/api/sketch/${encodeURIComponent(state.runId)}/${encodeURIComponent(op.op_no)}`;

    sheet.innerHTML = `
      <table class="op-head-table">
        <tbody>
          <tr>
            <td class="oh-k">零件图号</td><td><strong>${escHtml(parsed.part_no)}</strong></td>
            <td class="oh-k">工序号/名称</td><td><strong>工序 ${escHtml(op.op_no)} · ${escHtml(op.name)}</strong></td>
            <td class="oh-k">规程页次</td><td class="oh-pg">第 ${pageNo} / ${totalPages} 页 · ${escHtml(op.center)}</td>
          </tr>
          <tr>
            <td class="oh-k">材料与板厚</td><td>${escHtml(parsed.material)} · δ=${parsed.thickness_mm} mm</td>
            <td class="oh-k">主加工设备</td><td>${escHtml(op.equip)}</td>
            <td class="oh-k">引用标准</td><td>${escHtml(op.std_ref)}</td>
          </tr>
        </tbody>
      </table>

      <div class="op-book-split">
        <div class="op-left-col">
          <div style="display:flex;align-items:center;justify-content:space-between;gap:6px;">
            <div class="op-col-title">${op.maturity === "prototype_sub" ? "本工序成形/模具图（原型替代）" : "本工序图纸与人工检查标注"}</div>
            <span class="pill ${op.maturity === "prototype_sub" ? "pill-amber" : "pill-teal"}">${escHtml(op.maturity_label || "已实算渲染")}</span>
          </div>
          <div class="op-sketch-wrap">
            <img class="op-sketch-img" src="${sketchUrl}" alt="工序 ${escHtml(op.op_no)} 图纸简图" />
          </div>
          ${op.sub_note ? `<div class="op-sub-note">${escHtml(op.sub_note)}</div>` : ""}
          <div class="op-left-meta">
            <div><strong>包络与全表面积：</strong>${m.bbox_w_mm.toFixed(1)}×${m.bbox_h_mm.toFixed(1)} mm ｜ ${m.total_surface_area_mm2.toFixed(0)} mm²</div>
            <div><strong>工装与量具：</strong>${escHtml(op.tools)}</div>
            <div><strong>辅助材料：</strong>${escHtml(op.aux)}</div>
          </div>
        </div>

        <div class="op-right-col">
          <div>
            <h4 class="op-sec-title">一、工序前准备（工装、量具、材料核验）</h4>
            <ol class="op-list">${op.prep.map((x) => `<li>${escHtml(x)}</li>`).join("")}</ol>
          </div>
          <div>
            <h4 class="op-sec-title teal">二、具体工步与工艺参数</h4>
            <ol class="op-list">${op.steps.map((x) => `<li>${escHtml(x)}</li>`).join("")}</ol>
          </div>
          <div>
            <h4 class="op-sec-title rust">三、操作安全风险提示与防错要点</h4>
            <div class="op-risk-box">
              ${op.risks.map((x, i) => `<div><strong>⚠ 警示 ${i + 1}：</strong>${escHtml(x)}</div>`).join("")}
            </div>
          </div>
        </div>
      </div>`;
  }
}

/* ==================== VIEW 4: KNOWLEDGE GRAPH & STANDARDS ==================== */
function renderKgView(spec) {
  const { nodes, edges } = spec.kg_view;
  const activeCnt = nodes.filter((n) => n.active).length;
  $("kgActiveSummary").textContent = `已激活 ${activeCnt} / ${nodes.length} 知识节点`;

  const svg = $("kgSvg");
  const W = 1100, H = 420;
  const colors = {
    material: "#0f294a",
    feature: "#1f6fb2",
    operation: "#0e8f86",
    gauge: "#6b5b95",
    risk: "#b0452e",
  };
  const colTitles = ["材料牌号", "CAD 几何特征", "工艺路线节点", "量具与装备", "安全风险防控"];

  const pos = {};
  for (const n of nodes) {
    pos[n.id] = {
      x: 110 + (n.x_norm * 5 - 0.5) * 220,
      y: 48 + n.y_norm * (H - 72),
    };
  }

  const parts = [];
  // Column header labels
  for (let c = 0; c < 5; c++) {
    const cx = 110 + c * 220;
    parts.push(`<text x="${cx}" y="22" text-anchor="middle" font-size="12" font-weight="700" fill="#64748b">${colTitles[c]}</text>`);
  }

  // Edges first
  for (const e of edges) {
    const a = pos[e.source], b = pos[e.target];
    if (!a || !b) continue;
    const stroke = e.active ? "#1f6fb2" : "#cbd5e1";
    const op = e.active ? 0.9 : 0.4;
    const sw = e.active ? 1.8 : 1.0;
    const mx = (a.x + b.x) / 2;
    parts.push(
      `<path d="M${a.x},${a.y} C${mx},${a.y} ${mx},${b.y} ${b.x},${b.y}" fill="none" stroke="${stroke}" stroke-width="${sw}" opacity="${op}" />`
    );
  }

  // Nodes
  for (const n of nodes) {
    const p = pos[n.id];
    const col = colors[n.type] || "#0f294a";
    const op = n.active ? 1.0 : 0.34;
    const bw = 176, bh = 28;
    const lbl = n.label.length > 13 ? n.label.slice(0, 12) + "…" : n.label;
    parts.push(
      `<g opacity="${op}">` +
      `<title>${escHtml(n.label)}</title>` +
      `<rect x="${(p.x - bw / 2).toFixed(1)}" y="${(p.y - bh / 2).toFixed(1)}" width="${bw}" height="${bh}" rx="6" fill="${n.active ? "#ffffff" : "#f8fafc"}" stroke="${col}" stroke-width="${n.active ? 2 : 1}" />` +
      `<rect x="${(p.x - bw / 2).toFixed(1)}" y="${(p.y - bh / 2).toFixed(1)}" width="5" height="${bh}" rx="2" fill="${col}" />` +
      `<text x="${(p.x - bw / 2 + 12).toFixed(1)}" y="${(p.y + 4).toFixed(1)}" font-size="11.5" font-weight="${n.active ? 700 : 500}" fill="#0f294a">${escHtml(lbl)}</text>` +
      `</g>`
    );
  }
  svg.innerHTML = parts.join("");

  // Standards Grid
  const stds = spec.standards_cited || [];
  $("stdCount").textContent = `命中 ${stds.length} 份标准`;
  $("stdGrid").innerHTML = stds
    .map(
      (s) => `
      <div class="std-item">
        <div class="std-head">
          <span class="std-id">${escHtml(s.doc_id)} · ${escHtml(s.title)}</span>
          <span class="std-clause">${escHtml(s.clause)}</span>
        </div>
        <div class="std-body">${escHtml(s.content)}</div>
      </div>`
    )
    .join("");
}

/* ==================== EVENT WIRING ==================== */
function bindEvents() {
  // Sub-tabs
  document.querySelectorAll(".tab-btn").forEach((btn) => {
    btn.addEventListener("click", () => switchTab(btn.dataset.tab));
  });

  // Sample change -> reset manual overrides & auto-run
  $("sampleSelect").addEventListener("change", (e) => {
    const val = e.target.value;
    if (val === "__upload__") {
      state.sourceType = "upload";
    } else {
      state.sourceType = "sample";
      state.fileId = val;
    }
    state.paired2dType = null;
    state.paired2dId = null;
    state.cadViewSubmode = "3d";
    $("matSelect").value = "";
    $("thickInput").value = "";
    state.bookPageIdx = 0;
    runPipeline();
  });

  $("btnView3d").addEventListener("click", () => {
    if (!state.data) return;
    state.cadViewSubmode = "3d";
    renderCadViewport(state.data.parsed);
    renderAgentConsole(state.data.audit, state.data.react_trace, state.data.assistant_reply, state.data.parsed.annotations, state.data.parsed);
  });
  $("btnView2d").addEventListener("click", () => {
    if (!state.data || !state.data.parsed.has_paired_2d) return;
    state.cadViewSubmode = "2d";
    renderCadViewport(state.data.parsed);
    renderAgentConsole(state.data.audit, state.data.react_trace, state.data.assistant_reply, state.data.parsed.paired_2d.annotations, state.data.parsed.paired_2d);
  });
  $("btnPair2d").addEventListener("click", () => $("pair2dInput").click());
  $("pair2dInput").addEventListener("change", (e) => {
    if (e.target.files && e.target.files[0]) {
      handlePair2dUpload(e.target.files[0]);
      e.target.value = "";
    }
  });

  $("btnUpload").addEventListener("click", () => $("fileInput").click());
  $("fileInput").addEventListener("change", (e) => {
    if (e.target.files && e.target.files[0]) {
      handleFileUpload(e.target.files[0]);
      e.target.value = "";
    }
  });

  $("btnRun").addEventListener("click", () => runPipeline());
  $("btnRenest").addEventListener("click", () => rerunNestingOnly());
  if ($("nestModeSelect")) {
    $("nestModeSelect").addEventListener("change", () => rerunNestingOnly());
  }
  if ($("dimLevelSelect")) {
    $("dimLevelSelect").addEventListener("change", () => {
      state.activeDofDimId = null;
      if (!state.data) return;
      const p = state.data.parsed;
      if (p.mode === "2d") {
        render2dSvg(p);
        renderInspectOrDofList(p);
      } else if (p.has_paired_2d && state.cadViewSubmode === "2d") {
        render2dSvg(p.paired_2d);
        renderInspectOrDofList(p.paired_2d);
      }
    });
  }

  // Export Word
  $("btnExportDocx").addEventListener("click", () => {
    if (!state.runId) return;
    showToast("正在生成横屏 A4 Word 工艺规程书（含各工序矢量简图）...", 3200);
    window.location.href = `/api/export/${encodeURIComponent(state.runId)}/docx`;
  });

  // Agent prompt chips & submit
  document.querySelectorAll(".chip-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const p = btn.dataset.prompt;
      $("promptInput").value = p;
      runPipeline(p);
    });
  });
  $("btnSendPrompt").addEventListener("click", () => {
    runPipeline($("promptInput").value.trim());
  });
  $("promptInput").addEventListener("keydown", (e) => {
    if (e.key === "Enter") runPipeline($("promptInput").value.trim());
  });

  // 2D Layer toggles
  ["chkContour", "chkHoles", "chkCorners", "chkAnnots", "chkBends"].forEach((id) => {
    $(id).addEventListener("change", () => {
      if (!state.data) return;
      const p = state.data.parsed;
      if (p.mode === "2d") render2dSvg(p);
      else if (p.has_paired_2d && state.cadViewSubmode === "2d") render2dSvg(p.paired_2d);
    });
  });

  // 3D Controls & Orbit mouse interactions
  ["chk3dSolid", "chk3dEdges", "chk3dSpin"].forEach((id) => {
    $(id).addEventListener("change", () => render3dCanvas());
  });
  $("btnReset3d").addEventListener("click", () => {
    state.viewer3d.yaw = 0.62;
    state.viewer3d.pitch = 0.44;
    state.viewer3d.zoom = 1.0;
    render3dCanvas();
  });

  const c3d = $("cad3dCanvas");
  c3d.addEventListener("mousedown", (e) => {
    state.viewer3d.dragging = true;
    state.viewer3d.lastX = e.clientX;
    state.viewer3d.lastY = e.clientY;
  });
  window.addEventListener("mousemove", (e) => {
    if (!state.viewer3d.dragging) return;
    const dx = e.clientX - state.viewer3d.lastX;
    const dy = e.clientY - state.viewer3d.lastY;
    state.viewer3d.lastX = e.clientX;
    state.viewer3d.lastY = e.clientY;
    state.viewer3d.yaw += dx * 0.01;
    state.viewer3d.pitch = Math.max(-1.45, Math.min(1.45, state.viewer3d.pitch + dy * 0.01));
    render3dCanvas();
  });
  window.addEventListener("mouseup", () => {
    state.viewer3d.dragging = false;
  });
  c3d.addEventListener("wheel", (e) => {
    e.preventDefault();
    const factor = e.deltaY > 0 ? 0.92 : 1.08;
    state.viewer3d.zoom = Math.max(0.45, Math.min(2.6, state.viewer3d.zoom * factor));
    render3dCanvas();
  }, { passive: false });

  window.addEventListener("resize", () => {
    if (state.activeTab === "cad" && state.data && state.data.parsed.mode === "3d") {
      render3dCanvas();
    }
  });

  // Book Prev/Next
  $("btnBookPrev").addEventListener("click", () => {
    if (state.bookPageIdx > 0) {
      state.bookPageIdx--;
      renderBookNavAndSheet();
    }
  });
  $("btnBookNext").addEventListener("click", () => {
    if (!state.data) return;
    const maxIdx = 2 + state.data.spec.operations.length;
    if (state.bookPageIdx < maxIdx) {
      state.bookPageIdx++;
      renderBookNavAndSheet();
    }
  });

  // LLM Config Modal (syncs with local server .local_llm_config.json + live connectivity test)
  state.serverLlmConfigured = false;
  const updateLlmBtnLabel = () => {
    const active = state.serverLlmConfigured || !!(state.llmCfg.api_base && state.llmCfg.api_key);
    $("btnLlmCfg").textContent = active ? `● 基座API (${state.llmCfg.model || "已配"})` : "⚙ 基座API";
    $("btnLlmCfg").style.color = active ? "#0e8f86" : "";
    $("btnLlmCfg").style.fontWeight = active ? "700" : "";
  };
  const syncServerLlmConfig = async () => {
    try {
      const r = await fetch("/api/llm/config");
      const j = await r.json();
      state.serverLlmConfigured = !!j.configured;
      state.llmCfg = {
        api_base: j.api_base || "",
        api_key: "",
        model: j.model || "",
        proxy: j.proxy !== undefined ? j.proxy : "127.0.0.1:10808",
      };
      $("llmBaseUrl").value = state.llmCfg.api_base;
      $("llmApiKey").value = "";
      $("llmApiKey").placeholder = j.key_masked ? `已内置保存 (${j.key_masked})，留空则沿用` : "sk-...";
      $("llmModel").value = state.llmCfg.model;
      $("llmProxy").value = state.llmCfg.proxy;
    } catch (_) {}
    updateLlmBtnLabel();
  };
  syncServerLlmConfig();

  const closeModal = () => $("llmModal").classList.add("hidden");
  $("btnLlmCfg").addEventListener("click", () => {
    $("llmTestResult").classList.add("hidden");
    $("llmModal").classList.remove("hidden");
  });
  $("btnCloseModal").addEventListener("click", closeModal);
  $("modalBackdrop").addEventListener("click", closeModal);

  $("btnTestLlm").addEventListener("click", async () => {
    const cfg = {
      api_base: $("llmBaseUrl").value.trim(),
      api_key: $("llmApiKey").value.trim(),
      model: $("llmModel").value.trim(),
      proxy: $("llmProxy").value.trim(),
    };
    const box = $("llmTestResult");
    box.classList.remove("hidden");
    box.style.color = "#0f294a";
    box.style.borderColor = "#cbd5e1";
    box.style.background = "#f8fafc";
    box.textContent = "正在通过配置线路测试外部大模型 API 连通性...";
    $("btnTestLlm").disabled = true;
    try {
      const res = await fetch("/api/llm/test", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ llm_cfg: cfg }),
      });
      const json = await res.json();
      if (json.ok) {
        box.style.color = "#0f766e";
        box.style.borderColor = "#99f6e4";
        box.style.background = "#f0fdfa";
        box.textContent = `连通成功（${json.model || cfg.model} · ${json.latency_ms}ms · 代理：${json.proxy_used}）回复：${json.reply}`;
      } else {
        box.style.color = "#b91c1c";
        box.style.borderColor = "#fecaca";
        box.style.background = "#fef2f2";
        box.textContent = `未连通（代理：${json.proxy_used || "无"} · 地址：${json.url_used || "未填"}）原因：${json.error}`;
      }
    } catch (e) {
      box.style.color = "#b91c1c";
      box.textContent = `本地请求失败：${e.message}`;
    } finally {
      $("btnTestLlm").disabled = false;
    }
  });

  $("btnSaveLlm").addEventListener("click", async () => {
    const cfg = {
      api_base: $("llmBaseUrl").value.trim(),
      api_key: $("llmApiKey").value.trim(),
      model: $("llmModel").value.trim(),
      proxy: $("llmProxy").value.trim(),
    };
    try {
      const r = await fetch("/api/llm/config", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(cfg),
      });
      const j = await r.json();
      state.serverLlmConfigured = !!j.configured;
      if (j.key_masked) $("llmApiKey").placeholder = `已内置保存 (${j.key_masked})，留空则沿用`;
    } catch (_) {}
    state.llmCfg = { ...cfg, api_key: "" };
    $("llmApiKey").value = "";
    updateLlmBtnLabel();
    closeModal();
    const active = state.serverLlmConfigured;
    const pNote = state.llmCfg.proxy ? `（代理 ${state.llmCfg.proxy}）` : "（直连）";
    showToast(active ? `已保存并应用 ${state.llmCfg.model} 配置${pNote}` : "当前为离线 ReAct 规划模式");
    if (active) runPipeline($("promptInput").value.trim());
  });
  $("btnClearLlm").addEventListener("click", async () => {
    try {
      await fetch("/api/llm/config", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ clear: true }),
      });
    } catch (_) {}
    $("llmBaseUrl").value = "";
    $("llmApiKey").value = "";
    $("llmApiKey").placeholder = "sk-...";
    $("llmModel").value = "";
    $("llmProxy").value = "127.0.0.1:10808";
    $("llmTestResult").classList.add("hidden");
    state.serverLlmConfigured = false;
    state.llmCfg = { api_base: "", api_key: "", model: "", proxy: "127.0.0.1:10808", disabled: true };
    updateLlmBtnLabel();
    closeModal();
    showToast("已恢复离线 ReAct 工具规划模式");
  });
}

/* ==================== BOOTSTRAP ==================== */
(async function init() {
  bindEvents();
  try {
    await loadSamples();
    await runPipeline();
  } catch (err) {
    setStatus(`初始化失败：${err.message}`, "err");
  }
})();
