---
name: skill_cylinder_3d_process_plan
description: 为已登记的合成筒体或环形件 STEP 生成半剖、图谱路线和展开排料，经四级审计和签发授权后导出 Word。
---

按注册表的 dsh_public_name 调用下列工具。只可编排和解释，禁止改写工具数值、审计结论和签发状态。缺少材料、板材参数、件号、版次或输出路径时先补齐输入。任一步失败即停止。

1. 用 parse_step_3d 读取已登记的 STEP，提供样件清单并开启 strict_registry。
2. 对同一文件用 project_hlr_section 生成 OCCT 隐线投影和轴向半剖，沿用同一登记约束。
3. 用 plan_process_from_kg 传入几何、材料、件号、名称、版次和 hlr_projection，取得 NetworkX 路线。未知材料或无合格路线时停止。
4. 向 optimize_sheet_nesting 传入原始 developed_blank 和板材参数，保留展开估算标记。
5. 用 validate_sheet_layout 复核排料。仅在 valid 为真时将完整排料结果原样绑定到 plan.nesting_layout。
6. 对最终 plan 调用 audit_process_plan。四级审计只有 pass 可继续。
7. 将同一 plan 与原始 audit_report 交给 authorize_spec_export。仅在 authorized 为真时继续。
8. 用 export_gated_docx 提交同版计划、报告和指定输出路径，返回原始签发回执。变更后须重新审计。
