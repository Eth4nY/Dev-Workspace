"""Hash-gated filling of the registered A4 specification template."""

from copy import deepcopy
from hashlib import sha256
from io import BytesIO
import re
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from docx import Document
from docx.shared import Mm, Pt, RGBColor
from docx.text.paragraph import Paragraph

from aerosheet.audit import (ExportBlockedError, authorize_spec_export, has_estimate,
                              has_synthetic_source, synthetic_label)
from aerosheet.contracts import compute_payload_hash, make_meta
from aerosheet.hlr_projection import projection_matches, render_hlr_section_png
from aerosheet.materials import resolve_material
from aerosheet.nesting import restore_layout, render_layout_png, render_part_sketch_png, validate_sheet_layout
from aerosheet.sample_registry import atomic_write, input_path, output_path, read_only_assets

_TEMPLATE_SHA = "edf4620821aa3aa22abeabe473ed35de7f2287d0a22cf79441b112635664db59"
_TOKEN = re.compile(r"{{\s*([^{}]+?)\s*}}( *(?:mm[²³]?|cm³|m²|g|%|件))?|{%.*?%}")
_MARK = "合成验证数据·非生产签发"
_EST = "（估算）"


def _mark_document(doc):
    for paragraph, size in ((doc.paragraphs[0], 14), (doc.sections[0].header.paragraphs[0], 10)):
        run = paragraph.add_run("    " + _MARK)
        run.bold = True
        run.font.size = Pt(size)
        run.font.color.rgb = RGBColor.from_string("992E17")
    doc.core_properties.subject = doc.core_properties.comments = _MARK


def _quota_rows(plan):
    for row in plan.get("auxiliaries") or plan.get("aux_materials") or []:
        if row.get("quota") is not None and (synthetic_label(row) or has_estimate(row)
                                             or plan.get("is_estimated")):
            label = "（合成估算）" if synthetic_label(row) else _EST
            yield dict(row, quota=_display(row["quota"]) + label)
        else:
            yield row


def _display(value):
    if value is None or value == "":
        return "—"
    if isinstance(value, (list, tuple)):
        return "、".join(map(_display, value))
    if isinstance(value, float):
        return f"{value:.6f}".rstrip("0").rstrip(".")
    return str(value)


def _fill(element, parent, fields, estimated=()):
    def replace(match):
        key = match[1]
        if not key:
            return ""
        value = _display(fields.get(key))
        suffix = _EST if key in estimated and value != "—" else ""
        return value + (match[2] or "") + suffix

    # Work at paragraph scope so a placeholder split across Word runs is still replaced.
    for node in element.xpath(".//w:p"):
        p = Paragraph(node, parent)
        text = p.text
        if text.startswith(("模板使用提示", "编排说明")):
            node.getparent().remove(node)
            continue
        if not _TOKEN.search(text) and "标准可编辑模板" not in text:
            continue
        text = text.replace("（标准可编辑模板）", "")
        text = re.sub(r"\s*（(?:例：|填写|可按需).*?$", "", text)
        text = _TOKEN.sub(replace, text)
        first, *others = p.runs
        first.text = text
        for run in others:
            run.clear()
        if first.font.size and first.font.size.pt < 12:
            first.font.color.rgb = RGBColor.from_string("183852")


def _rows(table, records, prefix):
    prototype = table.rows[1]._tr
    for row in table.rows[1:]:
        table._tbl.remove(row._tr)
    for record in records:
        row = deepcopy(prototype)
        table._tbl.append(row)
        _fill(row, table, {f"{prefix}.{k}": v for k, v in record.items()})


def _picture(table, column, renderer, data, **kwargs):
    cell = table.cell(0, column)
    anchor = next(p for p in cell.paragraphs if p._p.xpath(".//w:drawing"))
    anchor.clear()
    if data:
        stream = BytesIO()
        renderer(data, stream, **kwargs)
        stream.seek(0)
        anchor.add_run().add_picture(stream, width=Mm(115))
    else:
        anchor.add_run("未提供图形数据")


def _card_fields(op, index):
    fields = dict(op)
    fields.setdefault("op_no", f"{5 * (index + 1):02d}")
    fields.setdefault("name", op.get("code"))
    fields["page_num"] = index + 4
    for key, slots in (("prep", 3), ("steps", 3), ("risks", 2)):
        values = op.get(key) or []
        if isinstance(values, str):
            values = [values]
        for n, value in enumerate(values[:slots]):
            fields[f"{key}[{n}]"] = value if n < slots - 1 else values[n:]
    return fields


def _populate(doc, plan, gate, part, layout, projection):
    operations = [_card_fields(op, i) for i, op in enumerate(plan["operations"])]
    if not operations:
        raise ExportBlockedError("No operation cards")
    fields = {**plan, **layout, **part, **resolve_material(plan["material"])}
    revision = gate["target_revision_id"]
    estimated = set()
    geometry_estimate = plan.get("is_estimated") or part.get("is_estimated")
    blank_estimate = geometry_estimate or (part.get("developed_blank") or {}).get("is_estimated")
    layout_estimate = blank_estimate or layout.get("is_estimated")
    if geometry_estimate:
        estimated.update(("bbox_w_mm", "bbox_h_mm", "bbox_z_mm", "total_surface_area_mm2",
                          "total_surface_area_m2", "volume_mm3", "volume_cm3", "mass_g"))
        if part.get("thickness_source") != "输入参数":
            estimated.add("thickness_mm")
    if blank_estimate:
        estimated.update(("net_area_mm2", "total_cut_perimeter_mm"))
    label = _EST if layout_estimate else ""
    if layout_estimate:
        estimated.update(("placed_count", "bbox_utilization_pct", "net_utilization_pct"))
    fields.update(spec_no=plan.get("spec_no", revision), op_count=len(operations),
                  total_pages=len(operations) + 3, author_or_engine=plan.get("author_or_engine", "AeroSheet"),
                  audit_repaired_log=f"{gate['audit_status']}  /  {revision}",
                  rolling_note=layout.get("strategy"), nest_summary=(
                      f"{layout['placed_count']} 件{label}/板，净利用率 {layout['net_utilization_pct']:.2f}%{label}"
                      if "net_utilization_pct" in layout else None))
    if "developed_blank" in part:
        blank = part["developed_blank"]
        length, width = blank["unfolded_length_mm"], blank["unfolded_width_mm"]
        mark = _EST if blank_estimate else ""
        dims = f"展开 {_display(length)} mm{mark} × {_display(width)} mm{mark}"
        note = "，未计翻边余量" if blank.get("is_estimated") else ""
        if "allowance_summary" in blank:
            summary = blank["allowance_summary"]
            items = (("bend_allowance_mm", "折弯展长"), ("flange_developed_mm", "翻边展长"),
                     ("weld_allowance_mm", "焊缝"), ("forming_allowance_mm", "成形"))
            note = "".join(f"，{label} {_display(summary[key])} mm{mark}"
                           for key, label in items if key in summary)
        if blank.get("mean_diameter_mm") is not None:
            fields.update(parse_mode="STEP / OCCT", thickness_source="同轴圆柱半径差")
        fields.update(net_area_mm2=length * width, total_cut_perimeter_mm=2 * (length + width),
                      rolling_note=f"{layout.get('strategy', '')} {dims}{note}")
    directory, materials, header, card = doc.tables[2:]
    _rows(directory, operations, "op")
    gauges, auxiliaries = materials.cell(0, 0).tables
    _rows(gauges, plan["gauges"], "g")
    _rows(auxiliaries, _quota_rows(plan), "aux")

    # Detach the sample card (including its spacer), retaining the section and page break.
    body = doc._element.body
    spacer = header._tbl.getnext()
    for item in (header._tbl, spacer, card._tbl):
        body.remove(item)
    for rel in list(doc.part.rels.values()):
        if rel.reltype.endswith("/image"):
            doc.part.drop_rel(rel.rId)
    _picture(materials, 1, render_layout_png, layout)
    _fill(body, doc, fields, estimated)
    for section in doc.sections:
        for story in (section.header, section.footer, section.first_page_header,
                      section.first_page_footer, section.even_page_header, section.even_page_footer):
            if not story.is_linked_to_previous:
                _fill(story._element, story, fields, estimated)
    for i, op in enumerate(operations):
        if i:
            doc.add_page_break()
        for item in (header._tbl, spacer, card._tbl):
            body.insert_element_before(deepcopy(item), "w:sectPr")
        top, detail = doc.tables[-2:]
        label = f"OP {op['op_no']}"
        if projection:
            _picture(detail, 0, render_hlr_section_png, projection, op_label=label)
        else:
            _picture(detail, 0, render_part_sketch_png, part if "outer" in part else None,
                     op_label=label)
        values = {**fields, **{f"op.{k}": v for k, v in op.items()}}
        _fill(top._tbl, top, values, estimated)
        _fill(detail._tbl, detail, values, estimated)


def _package(doc):
    # Normalize ZIP timestamps, including media. Verify the entire package before any write.
    original, normalized = BytesIO(), BytesIO()
    doc.save(original)
    with ZipFile(original) as src, ZipFile(normalized, "w") as dst:
        for name in sorted(src.namelist()):
            data = src.read(name)
            if name.endswith(".xml") and (b"{{" in data or b"{%" in data):
                raise ExportBlockedError("Residual Word template marker")
            dst.writestr(ZipInfo(name), data, compress_type=ZIP_DEFLATED)
    return normalized.getvalue()


def export_gated_docx(plan, audit_report, out_docx_path, *, parsed=None, nesting=None, hlr=None,
                      template_path=None, work_dir=None):
    gate = authorize_spec_export(plan, audit_report)
    if not gate["authorized"]:
        raise ExportBlockedError(", ".join(gate["block_reasons"]))
    for key, field, value in (("parsed_hash", "geometry", parsed),
                              ("nesting_hash", "nesting_layout", nesting),
                              ("hlr_hash", "hlr_projection", hlr)):
        embedded = plan.get(field)
        if key in plan:
            if value is None or compute_payload_hash(value) != plan[key]:
                raise ExportBlockedError(f"Missing or altered {field}")
        if value is not None:
            if not value or (embedded is None and key not in plan):
                raise ExportBlockedError(f"Unbound {field}")
            if embedded is not None:
                # A digest-bound detailed parse may supplement an audited geometry summary.
                subset = {k: value.get(k) for k in embedded} if key == "parsed_hash" and key in plan else value
                if compute_payload_hash(subset) != compute_payload_hash(embedded):
                    raise ExportBlockedError(f"Altered {field}")
    try:
        target = output_path(out_docx_path, ".docx")
        template = input_path(template_path or read_only_assets()[1])
    except ValueError as exc:
        raise ExportBlockedError("Forbidden output or template path") from exc
    if target == template:
        raise ExportBlockedError("Refusing to overwrite template")
    # Optional detached inputs must be bound by value or digest in the audited payload.
    geometry = plan["geometry"]
    part = geometry if parsed is None else parsed
    audited_layout = plan.get("nesting_layout") or {}
    layout = audited_layout if nesting is None else nesting
    projection = plan.get("hlr_projection") if hlr is None else hlr
    production = plan.get("run_mode") == "production"
    attachments = (parsed, nesting, hlr)
    if production and (has_estimate(attachments) or has_synthetic_source(attachments)):
        raise ExportBlockedError("Production attachments require review")
    if projection is not None and not projection_matches(projection, part):
        raise ExportBlockedError("Projection differs from audited geometry")
    grade = resolve_material(plan["material"])["material"]
    if part.get("material", grade) != grade or part.get("material_status") == "unknown":
        raise ExportBlockedError("Inconsistent material")
    try:
        layout = restore_layout(layout)
    except ValueError as exc:
        raise ExportBlockedError("Invalid layout reference") from exc
    if layout and not validate_sheet_layout(layout)["valid"]:
        raise ExportBlockedError("Invalid layout")
    raw = template.read_bytes()
    if sha256(raw).hexdigest() != _TEMPLATE_SHA:
        raise ExportBlockedError("Unregistered specification template")
    doc = Document(BytesIO(raw))
    _populate(doc, plan, gate, part, layout, projection)
    if not production:
        _mark_document(doc)
    doc.core_properties.identifier = gate["actual_payload_hash"]
    payload = _package(doc)
    atomic_write(target, payload)
    return {
        **make_meta(tool_name="export_gated_docx", source="registered_a4_template", unit="bytes",
                    is_estimated=audit_report["is_estimated"] or has_estimate(attachments)),
        "exported": True, "revision_id": gate["target_revision_id"],
        "audit_status": gate["audit_status"], "payload_hash": gate["actual_payload_hash"],
        "output_sha256": sha256(payload).hexdigest(), "output_bytes": len(payload),
        "residual_placeholder_count": 0, "embedded_image_count": len(doc.inline_shapes),
        "operation_card_count": len(plan["operations"]),
    }
