---
name: skill_bracket_2d_process_plan
description: 为已登记的合成支架或加强件 DXF 编制工艺，四级审计通过并获授权后签发 Word。
---

按注册表的 dsh_public_name 调用下列工具。只可编排和解释，禁止改写工具数值、审计结论和签发状态。缺少材料、板材参数、件号、版次或输出路径时先补齐输入。任一步失败即停止。

1. 用 parse_dxf_2d 解析已登记的 DXF，提供样件清单并开启 strict_registry。
2. 用 plan_process_from_kg 将几何、材料、支架件号、名称和版次绑定到合成工艺图谱。未知材料或无合格路线时停止。
3. 向 optimize_sheet_nesting 传入 outer、合并的 circle_holes 与 slot_cutouts 及板材参数。
4. 用 validate_sheet_layout 复核排料。仅在 valid 为真时将完整排料结果原样绑定到 plan.nesting_layout。
5. 对最终 plan 调用 audit_process_plan。四级审计只有 pass 可继续。
6. 将同一 plan 与原始 audit_report 交给 authorize_spec_export。仅在 authorized 为真时继续。
7. 用 export_gated_docx 提交同版计划、报告和指定输出路径，返回原始签发回执。变更后须重新审计。
