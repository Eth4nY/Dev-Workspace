from datetime import datetime
from pathlib import Path

from .cad_parser import render_operation_sketch_png
from .nester import render_nesting_png


def _set_cell_shading(cell, fill_hex: str):
    from docx.oxml import parse_xml
    from docx.oxml.ns import nsdecls
    shading = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{fill_hex}"/>')
    cell._tc.get_or_add_tcPr().append(shading)


def _set_cell_margins(cell, top=60, bottom=60, left=100, right=100):
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = OxmlElement("w:tcMar")
    for m, val in [("top", top), ("bottom", bottom), ("left", left), ("right", right)]:
        node = OxmlElement(f"w:{m}")
        node.set(qn("w:w"), str(val))
        node.set(qn("w:type"), "dxa")
        tcMar.append(node)
    tcPr.append(tcMar)


def _set_table_borders(table, color="94A3B8", sz="4"):
    from docx.oxml import parse_xml
    from docx.oxml.ns import nsdecls
    borders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        f'<w:top w:val="single" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'<w:bottom w:val="single" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'<w:left w:val="single" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'<w:right w:val="single" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'<w:insideH w:val="single" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'<w:insideV w:val="single" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'</w:tblBorders>'
    )
    table._tbl.tblPr.append(borders)


def _style_run(run, size_pt=10, bold=False, color_rgb=(15, 23, 42)):
    from docx.shared import Pt, RGBColor
    from docx.oxml.ns import qn
    run.font.name = "微软雅黑"
    run._element.rPr.rFonts.set(qn("w:eastAsia"), "微软雅黑")
    run.font.size = Pt(size_pt)
    run.bold = bold
    run.font.color.rgb = RGBColor(*color_rgb)


def _add_p(container, text, size_pt=9.5, bold=False, color=(51, 65, 85), align=None, space_after=3, space_before=0):
    from docx.shared import Pt
    p = container.add_paragraph() if hasattr(container, "add_paragraph") else container
    if align is not None:
        p.alignment = align
    p.paragraph_format.space_before = Pt(space_before)
    p.paragraph_format.space_after = Pt(space_after)
    p.paragraph_format.line_spacing = 1.15
    r = p.add_run(text)
    _style_run(r, size_pt=size_pt, bold=bold, color_rgb=color)
    return p


def _fill_cell(cell, text, size_pt=9.5, bold=False, color=(30, 41, 59), fill_hex=None, align=None):
    from docx.enum.table import WD_ALIGN_VERTICAL
    cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
    _set_cell_margins(cell, top=55, bottom=55, left=90, right=90)
    if fill_hex:
        _set_cell_shading(cell, fill_hex)
    p = cell.paragraphs[0]
    p.text = ""
    if align is not None:
        p.alignment = align
    r = p.add_run(str(text))
    _style_run(r, size_pt=size_pt, bold=bold, color_rgb=color)


def export_landscape_word_book(result: dict, out_docx: Path, tmp_img_dir: Path):
    """
    Exports a REAL Landscape A4 (297×210mm) Process Specification BOOK (.docx) matching 410 Factory requirements:
      - Page 1: Cover & Production Geometry Metrics Summary + Approval Signatures
      - Page 2: Process Directory TOC (工序目录 + 工具与页次索引)
      - Page 3: Tooling/Gauges/Micrometers Table + Material & Surface-Area Aux Quotas + Real Nesting Sheet Diagram
      - Pages 4..N: Dedicated 1-page-per-operation Two-Column Cards:
            LEFT COLUMN: Real CAD-rendered annotated engineering sketch for this operation!
            RIGHT COLUMN: ① 工序前准备（工具/量具/辅料） ② 具体工步与参数 ③ 操作安全风险提示!
    """
    from docx import Document
    from docx.shared import Mm, Inches, Pt
    from docx.enum.section import WD_ORIENT
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.enum.table import WD_TABLE_ALIGNMENT

    tmp_img_dir.mkdir(parents=True, exist_ok=True)
    parsed = result["parsed"]
    nest = result["nesting"]
    spec = result["spec"]
    audit = result["audit"]
    m = parsed["metrics"]

    doc = Document()
    sec = doc.sections[0]
    sec.orientation = WD_ORIENT.LANDSCAPE
    sec.page_width = Mm(297)
    sec.page_height = Mm(210)
    sec.top_margin = Mm(12)
    sec.bottom_margin = Mm(12)
    sec.left_margin = Mm(14)
    sec.right_margin = Mm(14)

    # Usable content width = 297 - 28 = 269 mm!
    NAVY = (0, 32, 96)
    WHITE = (255, 255, 255)
    RUST = (176, 69, 46)
    TEAL = (14, 143, 134)

    # ==================================================================
    # PAGE 1: 封面与零件生产几何总览
    # ==================================================================
    _add_p(doc, "中国航发沈阳黎明 × 哈尔滨工业大学 · 智能工艺规程书（自动生成）", size_pt=11, bold=True, color=(31, 111, 178), align=WD_ALIGN_PARAGRAPH.CENTER, space_before=6, space_after=6)
    _add_p(doc, f"航空发动机钣金件工艺规程：{parsed['part_no']}", size_pt=22, bold=True, color=NAVY, align=WD_ALIGN_PARAGRAPH.CENTER, space_before=8, space_after=4)
    _add_p(doc, f"规程编号：{spec['spec_no']}   |   零件类别：{parsed['part_type']}   |   编制日期：{datetime.now().strftime('%Y-%m-%d')}", size_pt=10.5, bold=False, color=(85, 102, 117), align=WD_ALIGN_PARAGRAPH.CENTER, space_after=14)

    # Key production info summary table
    t_info = doc.add_table(rows=5, cols=4)
    t_info.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_table_borders(t_info, color="1F497D", sz="6")
    nest_summary_str = (
        "压铸模具型腔成形（不适用平板排料，按 72% 工艺出品率核算投料）"
        if nest.get("not_applicable")
        else f"板材 {nest['sheet_w_mm']:.0f}×{nest['sheet_h_mm']:.0f}mm · 排 {nest['placed_count']} 件 · 利用率 {nest['bbox_utilization_pct']}%"
    )
    info_rows = [
        ("零件图号", parsed["part_no"], "材料牌号与密度", f"{parsed['material']}（{parsed['density_g_cm3']} g/cm³）"),
        ("源文件与模式", f"{parsed['filename']}（{'2D+3D 双图实测' if parsed.get('has_paired_2d') else parsed['mode'].upper() + ' 实测'}）", "实测板厚 / 壁厚", f"δ = {parsed['thickness_mm']} mm（{parsed['thickness_source']}）"),
        ("外形包络尺寸", f"{m['bbox_w_mm']:.2f} × {m['bbox_h_mm']:.2f} × {m['bbox_z_mm']:.2f} mm", "单件净面积 / 切割周长", f"{m['net_area_mm2']:.1f} mm²  /  {m['total_cut_perimeter_mm']:.1f} mm"),
        ("全表面积（含所有面）", f"{m['total_surface_area_mm2']:.1f} mm²（{m['total_surface_area_m2']:.5f} m²）", "实体体积 / 估算净重", f"{m['volume_mm3']:.1f} mm³（{m['volume_cm3']:.3f} cm³） /  {m['mass_g']:.1f} g"),
        ("排料与毛料概要", nest_summary_str, "四级规则审计结论", audit["repaired_log"]),
    ]
    col_ws = [Mm(48), Mm(86), Mm(50), Mm(85)]
    for ri, (k1, v1, k2, v2) in enumerate(info_rows):
        row = t_info.rows[ri]
        for ci, cw in enumerate(col_ws):
            row.cells[ci].width = cw
        _fill_cell(row.cells[0], k1, size_pt=9.5, bold=True, color=NAVY, fill_hex="EDF4FA")
        _fill_cell(row.cells[1], v1, size_pt=9.5, bold=False)
        _fill_cell(row.cells[2], k2, size_pt=9.5, bold=True, color=NAVY, fill_hex="EDF4FA")
        _fill_cell(row.cells[3], v2, size_pt=9.5, bold=(ri == 4), color=TEAL if ri == 4 else (30, 41, 59))

    _add_p(doc, "", space_after=14)
    # Sign-off bar
    t_sign = doc.add_table(rows=2, cols=5)
    t_sign.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_table_borders(t_sign, color="94A3B8", sz="4")
    sign_heads = ["智能体自动编制", "工艺主管校对", "标准化审查", "质量/无损会签", "总工艺师批准"]
    sign_vals = ["HIT 双智能体引擎（冻结基座）", "待签字：___________", "待签字：___________", "待签字：___________", "待签字：___________"]
    for ci in range(5):
        t_sign.rows[0].cells[ci].width = Mm(53.8)
        t_sign.rows[1].cells[ci].width = Mm(53.8)
        _fill_cell(t_sign.rows[0].cells[ci], sign_heads[ci], size_pt=9.5, bold=True, color=WHITE, fill_hex="0F1E2E", align=WD_ALIGN_PARAGRAPH.CENTER)
        _fill_cell(t_sign.rows[1].cells[ci], sign_vals[ci], size_pt=9.0, align=WD_ALIGN_PARAGRAPH.CENTER)

    # ==================================================================
    # PAGE 2: 工艺规程总目录（工序、设备与量具索引）
    # ==================================================================
    doc.add_page_break()
    _add_p(doc, f"一、工艺规程工序总目录（共 {len(spec['operations'])} 道工序 · 图号 {parsed['part_no']}）", size_pt=14, bold=True, color=NAVY, space_after=6)

    t_toc = doc.add_table(rows=len(spec["operations"]) + 1, cols=7)
    t_toc.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_table_borders(t_toc, color="CBD5E1", sz="4")
    toc_headers = ["工序号", "工序名称", "工作中心", "主要加工设备", "配备工具 / 模具 / 千分尺量具", "主要辅料消耗", "卡片页次"]
    toc_ws = [Mm(18), Mm(40), Mm(32), Mm(48), Mm(68), Mm(43), Mm(20)]
    for ci, htxt in enumerate(toc_headers):
        t_toc.rows[0].cells[ci].width = toc_ws[ci]
        _fill_cell(t_toc.rows[0].cells[ci], htxt, size_pt=9.5, bold=True, color=WHITE, fill_hex="0F1E2E", align=WD_ALIGN_PARAGRAPH.CENTER)
    for idx, op in enumerate(spec["operations"]):
        r = t_toc.rows[idx + 1]
        bg = "FFFFFF" if idx % 2 == 0 else "F8FAFC"
        vals = [op["op_no"], op["name"], op["center"], op["equip"], op["tools"], op["aux"], f"第 {idx + 4} 页"]
        for ci, val in enumerate(vals):
            r.cells[ci].width = toc_ws[ci]
            _fill_cell(r.cells[ci], val, size_pt=8.8, bold=(ci < 2), color=NAVY if ci < 2 else (51, 65, 85), fill_hex=bg, align=WD_ALIGN_PARAGRAPH.CENTER if ci in (0, 6) else None)

    _add_p(doc, "依据标准与知识图谱溯源：" + "  |  ".join(f"《{s['doc_id']}》{s['clause']}" for s in spec["standards_cited"]), size_pt=8.5, color=(85, 102, 117), space_before=8)

    # ==================================================================
    # PAGE 3: 工艺装备/量具总表 + 主辅材定额 + 排料毛料图表
    # ==================================================================
    doc.add_page_break()
    _add_p(doc, f"二、工艺装备、主辅材料定额与毛料排布图表（图号 {parsed['part_no']}）", size_pt=14, bold=True, color=NAVY, space_after=6)

    # Two-column layout table on Page 3: Left = Tooling & Aux Tables, Right = Nesting Diagram PNG
    p3_grid = doc.add_table(rows=1, cols=2)
    p3_grid.alignment = WD_TABLE_ALIGNMENT.CENTER
    p3_grid.rows[0].cells[0].width = Mm(142)
    p3_grid.rows[0].cells[1].width = Mm(127)
    c_left, c_right = p3_grid.rows[0].cells[0], p3_grid.rows[0].cells[1]
    _set_cell_margins(c_left, top=20, bottom=20, left=20, right=80)
    _set_cell_margins(c_right, top=20, bottom=20, left=80, right=20)

    c_left.paragraphs[0].text = ""
    r_lh = c_left.paragraphs[0].add_run("1. 关键量具（千分尺/卡尺/通止规）与装备表")
    _style_run(r_lh, size_pt=10.5, bold=True, color_rgb=NAVY)

    t_g = c_left.add_table(rows=len(spec["gauges"]) + 1, cols=3)
    _set_table_borders(t_g, color="CBD5E1", sz="4")
    for ci, (ht, cw) in enumerate(zip(["类别", "推荐精确规格", "图纸实测选型依据"], [Mm(26), Mm(54), Mm(58)])):
        t_g.rows[0].cells[ci].width = cw
        _fill_cell(t_g.rows[0].cells[ci], ht, size_pt=8.5, bold=True, color=WHITE, fill_hex="1F6FB2", align=WD_ALIGN_PARAGRAPH.CENTER)
    for gi, g in enumerate(spec["gauges"]):
        row = t_g.rows[gi + 1]
        for ci, val in enumerate([g["type"], g["spec"], g["reason"]]):
            _fill_cell(row.cells[ci], val, size_pt=8.2, bold=(ci == 0), fill_hex="FFFFFF" if gi % 2 == 0 else "F8FAFC")

    _add_p(c_left, "2. 主材与辅助材料消耗定额（基于 CAD 全表面积实算）", size_pt=10.5, bold=True, color=NAVY, space_before=8, space_after=3)
    t_aux = c_left.add_table(rows=len(spec["aux_table"]) + 1, cols=3)
    _set_table_borders(t_aux, color="CBD5E1", sz="4")
    for ci, (ht, cw) in enumerate(zip(["辅助材料", "单件定额", "计算与标准依据"], [Mm(42), Mm(28), Mm(68)])):
        t_aux.rows[0].cells[ci].width = cw
        _fill_cell(t_aux.rows[0].cells[ci], ht, size_pt=8.5, bold=True, color=WHITE, fill_hex="0E8F86", align=WD_ALIGN_PARAGRAPH.CENTER)
    for ai, a in enumerate(spec["aux_table"]):
        row = t_aux.rows[ai + 1]
        for ci, val in enumerate([a["name"], a["quota"], a["calc_basis"]]):
            _fill_cell(row.cells[ci], val, size_pt=8.2, bold=(ci == 1), fill_hex="FFFFFF" if ai % 2 == 0 else "F8FAFC")

    # Right cell: Real nesting PNG OR die-cast mold note
    c_right.paragraphs[0].text = ""
    if nest.get("not_applicable"):
        r_rh = c_right.paragraphs[0].add_run("3. 毛料成形与投料说明（压铸件）")
        _style_run(r_rh, size_pt=10.5, bold=True, color_rgb=NAVY)
        _add_p(c_right, "• 本件为三维铝合金压铸壳体，采用高压压铸模具型腔成形，不适用平板激光下料排布。", size_pt=9.2, space_before=6, space_after=4)
        _add_p(c_right, f"• 实体净重：{m['mass_g']:.1f} g；按压铸典型工艺出品率 72% 核算单件浇冒口合金投料毛重约 {round(m['mass_g']/0.72, 1)} g。", size_pt=9.2, bold=True, color=NAVY, space_after=4)
    else:
        n_hdr = "3. 非矩形实形互锁排布图（Shapely 碰撞校核实算）" if nest.get("is_true_shape") else "3. 毛料实形排布图（多策略择优实算）"
        r_rh = c_right.paragraphs[0].add_run(n_hdr)
        _style_run(r_rh, size_pt=10.5, bold=True, color_rgb=NAVY)
        nest_png = tmp_img_dir / "nesting_layout.png"
        render_nesting_png(nest, nest_png)
        p_nimg = c_right.add_paragraph()
        p_nimg.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_nimg.add_run().add_picture(str(nest_png), width=Mm(120))
        _add_p(c_right, f"• 板材规格：{nest['sheet_w_mm']:.0f} × {nest['sheet_h_mm']:.0f} × {parsed['thickness_mm']} mm（边距 {nest['margin_mm']} mm，割缝 {nest['kerf_mm']} mm）", size_pt=8.5, space_after=2)
        _add_p(c_right, f"• 排料策略：{nest['algorithm']} · {nest['rolling_note']}", size_pt=8.5, space_after=2)
        gain_part = f"（较矩形外框多排 +{nest['gain_pcs']} 件）" if nest.get("gain_pcs", 0) > 0 else ""
        _add_p(c_right, f"• 单板排入：{nest['placed_count']} 件{gain_part}  |  外框利用率：{nest['bbox_utilization_pct']}%  |  真实净材利用率：{nest['net_utilization_pct']}%", size_pt=8.8, bold=True, color=NAVY)

    # ==================================================================
    # PAGES 4..N: 逐工序独立工艺卡页（左栏图纸 + 右栏准备/工步/风险提示！）
    # ==================================================================
    total_pages = len(spec["operations"]) + 3
    for idx, op in enumerate(spec["operations"]):
        doc.add_page_break()
        page_num = idx + 4

        # Top unified process card header bar (total usable width = 269 mm)
        t_head = doc.add_table(rows=2, cols=6)
        t_head.alignment = WD_TABLE_ALIGNMENT.CENTER
        _set_table_borders(t_head, color="002060", sz="6")
        h_ws = [Mm(28), Mm(48), Mm(28), Mm(72), Mm(28), Mm(65)]
        for ci, (txt, bld, bg) in enumerate([
            ("零件图号", True, "EDF4FA"), (parsed["part_no"], True, "FFFFFF"),
            ("工序号/名称", True, "EDF4FA"), (f"工序 {op['op_no']} · {op['name']}", True, "EAF6F5"),
            ("规程页次", True, "EDF4FA"), (f"第 {page_num} / {total_pages} 页（{op['center']}）", True, "0F1E2E"),
        ]):
            t_head.rows[0].cells[ci].width = h_ws[ci]
            _fill_cell(t_head.rows[0].cells[ci], txt, size_pt=8.8, bold=bld, color=WHITE if bg == "0F1E2E" else NAVY, fill_hex=bg, align=WD_ALIGN_PARAGRAPH.CENTER if ci in (0, 2, 4, 5) else None)
        for ci, (txt, bld, bg) in enumerate([
            ("材料与板厚", True, "F8FAFC"), (f"{parsed['material']} · δ={parsed['thickness_mm']}mm", False, "FFFFFF"),
            ("主加工设备", True, "F8FAFC"), (op["equip"], False, "FFFFFF"),
            ("引用标准", True, "F8FAFC"), (op["std_ref"], False, "FFFFFF"),
        ]):
            t_head.rows[1].cells[ci].width = h_ws[ci]
            _fill_cell(t_head.rows[1].cells[ci], txt, size_pt=8.5, bold=bld, color=NAVY if bld else (51, 65, 85), fill_hex=bg, align=WD_ALIGN_PARAGRAPH.CENTER if ci in (0, 2, 4) else None)

        _add_p(doc, "", space_after=3)

        # MAIN TWO-COLUMN BOOK BODY: LEFT = Operation Drawing | RIGHT = Prep + Steps + Risks!
        t_body = doc.add_table(rows=1, cols=2)
        t_body.alignment = WD_TABLE_ALIGNMENT.CENTER
        _set_table_borders(t_body, color="94A3B8", sz="6")
        left_cell = t_body.rows[0].cells[0]
        right_cell = t_body.rows[0].cells[1]
        left_cell.width = Mm(126)
        right_cell.width = Mm(143)
        _set_cell_margins(left_cell, top=70, bottom=70, left=80, right=80)
        _set_cell_margins(right_cell, top=70, bottom=70, left=100, right=100)

        # ---- LEFT COLUMN: Real Rendered Annotated Operation CAD Sketch ----
        sketch_png = tmp_img_dir / f"op_{op['op_no']}_{op['stage']}.png"
        render_operation_sketch_png(parsed, op["stage"], f"工序 {op['op_no']} · {op['name']}", sketch_png)
        left_cell.paragraphs[0].text = ""
        m_tag = "【原型替代示意·后续补足】" if op.get("maturity") == "prototype_sub" else "【本工序标注简图与人工检查区域】"
        r_lt = left_cell.paragraphs[0].add_run(m_tag)
        _style_run(r_lt, size_pt=10.0, bold=True, color_rgb=RUST if op.get("maturity") == "prototype_sub" else NAVY)

        p_img = left_cell.add_paragraph()
        p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_img.paragraph_format.space_before = Pt(4)
        p_img.paragraph_format.space_after = Pt(4)
        p_img.add_run().add_picture(str(sketch_png), width=Mm(118))

        _add_p(left_cell, f"• 外形包络：{m['bbox_w_mm']:.1f} × {m['bbox_h_mm']:.1f} mm  |  全表面积：{m['total_surface_area_mm2']:.0f} mm²", size_pt=8.4, color=(51, 65, 85), space_after=2)
        _add_p(left_cell, f"• 本步工装与量具：{op['tools']}", size_pt=8.4, bold=True, color=NAVY, space_after=2)
        _add_p(left_cell, f"• 本步辅助材料：{op['aux']}", size_pt=8.4, color=TEAL, space_after=2)

        # ---- RIGHT COLUMN: ① 工序前准备  ② 具体工步  ③ 操作风险提示 ----
        right_cell.paragraphs[0].text = ""
        r_b1 = right_cell.paragraphs[0].add_run("一、工序前准备（工装、量具、材料核验）")
        _style_run(r_b1, size_pt=10.5, bold=True, color_rgb=NAVY)
        for pi, item in enumerate(op["prep"], start=1):
            _add_p(right_cell, f"  {pi}. {item}", size_pt=9.2, color=(30, 41, 59), space_after=2.5)

        _add_p(right_cell, "二、具体工步与工艺参数（含人工检查部位与要求）", size_pt=10.5, bold=True, color=TEAL, space_before=8, space_after=3)
        for si, item in enumerate(op["steps"], start=1):
            _add_p(right_cell, f"  工步 {si}：{item}", size_pt=9.2, color=(15, 23, 42), space_after=3)

        # Highlighted Risk Box inside Right Column
        _add_p(right_cell, "三、操作安全风险提示与质量防错要点", size_pt=10.5, bold=True, color=RUST, space_before=8, space_after=3)
        t_risk = right_cell.add_table(rows=1, cols=1)
        _set_table_borders(t_risk, color="D97757", sz="6")
        rc = t_risk.rows[0].cells[0]
        rc.width = Mm(134)
        _set_cell_shading(rc, "FBEFEE")
        _set_cell_margins(rc, top=60, bottom=60, left=80, right=80)
        rc.paragraphs[0].text = ""
        for ri_idx, rtxt in enumerate(op["risks"]):
            p_r = rc.paragraphs[0] if ri_idx == 0 else rc.add_paragraph()
            p_r.paragraph_format.space_after = Pt(2)
            rr = p_r.add_run(f"⚠ 警示 {ri_idx + 1}：{rtxt}")
            _style_run(rr, size_pt=9.0, bold=(ri_idx == 0), color_rgb=RUST)

    doc.save(str(out_docx))
    return out_docx


def export_excel_workbook(result: dict, out_xlsx: Path):
    """Exports a clean, multi-sheet aerospace CAPP Excel workbook (.xlsx) via openpyxl."""
    import openpyxl
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side

    parsed = result["parsed"]
    nest = result["nesting"]
    spec = result["spec"]
    m = parsed["metrics"]

    wb = openpyxl.Workbook()
    navy_fill = PatternFill("solid", fgColor="0F1E2E")
    sub_fill = PatternFill("solid", fgColor="EDF4FA")
    head_font = Font(name="微软雅黑", size=10, bold=True, color="FFFFFF")
    bold_font = Font(name="微软雅黑", size=10, bold=True, color="002060")
    body_font = Font(name="微软雅黑", size=9.5, color="1E293B")
    thin = Side(style="thin", color="CBD5E1")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    def style_sheet(ws, headers, rows_data, widths):
        ws.append(headers)
        for ci in range(1, len(headers) + 1):
            c = ws.cell(1, ci)
            c.fill = navy_fill
            c.font = head_font
            c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            c.border = border
        ws.row_dimensions[1].height = 24
        for r_idx, rdata in enumerate(rows_data, start=2):
            ws.append(rdata)
            for ci in range(1, len(headers) + 1):
                c = ws.cell(r_idx, ci)
                c.font = bold_font if ci == 1 else body_font
                c.alignment = Alignment(vertical="center", wrap_text=True)
                c.border = border
                if r_idx % 2 == 1:
                    c.fill = sub_fill
            ws.row_dimensions[r_idx].height = 28
        for ci, w in enumerate(widths, start=1):
            ws.column_dimensions[openpyxl.utils.get_column_letter(ci)].width = w

    # Sheet 1: 零件生产信息与排料
    ws1 = wb.active
    ws1.title = "01_零件几何与排料"
    style_sheet(
        ws1,
        ["指标项", "实测数值", "单位/备注"],
        [
            ["规程编号", spec["spec_no"], "自动生成"],
            ["零件图号", parsed["part_no"], parsed["part_type"]],
            ["材料牌号", parsed["material"], f"密度 {parsed['density_g_cm3']} g/cm³"],
            ["板厚 / 壁厚", parsed["thickness_mm"], f"mm（{parsed['thickness_source']}）"],
            ["外形包络 (W×H×Z)", f"{m['bbox_w_mm']} × {m['bbox_h_mm']} × {m['bbox_z_mm']}", "mm"],
            ["净面积（扣内孔）", m["net_area_mm2"], "mm²"],
            ["总切割周长", m["total_cut_perimeter_mm"], "mm"],
            ["全表面积（含所有面）", m["total_surface_area_mm2"], f"mm²（{m['total_surface_area_m2']} m²）"],
            ["实体体积", m["volume_mm3"], f"mm³（{m['volume_cm3']} cm³）"],
            ["估算单件净重", m["mass_g"], "g"],
            ["排料板材与单板件数", f"{nest['sheet_w_mm']}×{nest['sheet_h_mm']} mm / {nest['placed_count']} 件", nest["rolling_note"]],
            ["外框 / 净材利用率", f"{nest['bbox_utilization_pct']}% / {nest['net_utilization_pct']}%", nest["algorithm"]],
        ],
        [24, 34, 46]
    )

    # Sheet 2: 工序目录
    ws2 = wb.create_sheet("02_工序目录")
    style_sheet(
        ws2,
        ["工序号", "工序名称", "工作中心", "主加工设备", "工具/模具/千分尺量具", "辅助材料", "引用标准"],
        [[o["op_no"], o["name"], o["center"], o["equip"], o["tools"], o["aux"], o["std_ref"]] for o in spec["operations"]],
        [10, 24, 18, 28, 36, 28, 22]
    )

    # Sheet 3: 装备与量具表
    ws3 = wb.create_sheet("03_量具与装备表")
    style_sheet(
        ws3,
        ["装备类别", "精确规格", "编号/关联", "适用工序", "图纸实测选型依据"],
        [[t["category"], t["name"], t["code"], t["ops"], t["basis"]] for t in spec["tooling_table"]],
        [16, 36, 16, 22, 44]
    )

    # Sheet 4: 主辅材定额
    ws4 = wb.create_sheet("04_主辅材料定额")
    aux_rows = [[a["name"], a["op"], a["quota"], a["calc_basis"]] for a in spec["aux_table"]]
    for mt in spec["materials_table"]:
        aux_rows.insert(0, [f"主材：{mt['grade']} ({mt['spec']})", "下料/全流程", f"净重 {mt['net_mass_g']}g / 毛重 {mt['gross_mass_g']}g", mt["std"]])
    style_sheet(ws4, ["材料名称", "适用工序", "定额", "计算与标准依据"], aux_rows, [32, 18, 24, 46])

    # Sheet 5: 逐工序详细工步与风险
    ws5 = wb.create_sheet("05_逐工序工步与风险")
    style_sheet(
        ws5,
        ["工序号", "工序名称", "工序前准备", "具体工步与工艺参数", "操作安全风险提示"],
        [[o["op_no"], o["name"], "\n".join(o["prep"]), "\n".join(f"{i+1}. {s}" for i, s in enumerate(o["steps"])), "\n".join(f"⚠ {r}" for r in o["risks"])] for o in spec["operations"]],
        [10, 22, 40, 48, 42]
    )

    wb.save(str(out_xlsx))
    return out_xlsx
