# WAVE2A 离线接口与复验

## 本机复验

2026-12-16 在 Mac 的 Python 3.13.12 环境离线运行全量测试，60 项通过，含 33 项 C2/C3 基线。新工具三端 JSON 一致，使用同一输入时三份导出文件的 SHA-256 一致。

合成 TC4 支架包络为 160 × 86 × 1.5 mm，含 6 个圆孔和 1 个矩形槽。1000 × 500 mm 板材采用 10 mm 边距、4 mm 割缝，0° 阵列每板 30 件，外框利用率 82.56%，净利用率 77.102443%。审核结果为 `pass`，导出含 4 张工序卡、5 张图片，XML 残余标记为 0。测试文档不留库。

## 从合成图到规程书

在项目目录内用已锁定环境运行。测试会现场合成 DXF，自动登记，检查签发后的 Word 包，再移除测试文档。

```sh
export TMPDIR="$PWD/tmp" XDG_CACHE_HOME="$PWD/tmp/cache" PYTHONPATH=src
.venv/bin/python -m pytest tests/test_wave2a_e2e.py -k bracket_to_word -s
.venv/bin/python -m aerosheet list-tools
```

SDK 的调用顺序见 [端到端用例](../tests/test_wave2a_e2e.py)。CLI 的四个新增命令均接受 `--input <参数文件.json>`，文件内容与 MCP 的 `arguments` 一致。输入和输出契约由 `list-tools` 返回。

| SDK / MCP | CLI | 参数与口径 |
| --- | --- | --- |
| `validate_knowledge_db` | `validate-knowledge-db` | `db_bundle` 传完整六库对象。种子由 `load_seed_db()` 读取。仅校验结构，示例标准与定额不供生产使用。 |
| `parse_dxf_2d` | `parse-dxf-2d` | `dxf_path`、`material`、`thickness_mm`。严格模式再传 `strict_registry=true` 和 `sample_registry_path`。 |
| `optimize_sheet_nesting` | `optimize-sheet-nesting` | `part_polygon` 取解析结果的 `outer`，`holes` 传 `circle_holes + slot_cutouts`。 |
| `export_gated_docx` | `export-gated-docx` | `plan`、`audit_report`、`out_docx_path`。推荐将完整解析和排料结果放在计划的 `geometry` 和 `nesting_layout` 中，再执行 `audit_process_plan`。 |

- 用 `register_sample(sample_path, registry_path, name=..., category=..., source=..., desensitization=...)` 登记人工核验过的样件。登记仅记录声明和字节哈希，不对图纸自动脱敏。运行文件应放在忽略区 `tmp/`，不提交原图、登记文件或导出物。
- 解析范围为显式毫米、XY 平面、单外轮廓的文本 DXF。圆按解析公式算量，弧及凸度按最大 1° 离散，角点阈值为 162°。未知材料没有密度与质量，禁签。
- 排料比较单板规则阵列、双区及非矩形互锁候选，按件数择优，不保证全局最优。`target_quantity=0` 时尽量排满。正数时 `placements` 和两种利用率均描述首板，`sheet_count` 按此方案重复计算，末板取所需前缀。分母为整板面积。互锁时外框可重叠，应以净利用率衡量材料消耗。
- 审核后若单独传 `parsed` 或 `nesting`，须与计划内数据一致。分离存储时可在审核前将 `compute_payload_hash` 的结果写入 `parsed_hash`、`nesting_hash`，同时保留审核所需的包络、板厚和排料信息。附件缺失或改动即阻断。
- `operations` 每项生成一张卡，支持 `op_no/name/center/equip/tools/aux/std_ref/prep/steps/risks`。量具用 `gauges`，辅料用 `auxiliaries` 的 `name/quota/calc_basis`。空字段用横线表示。默认模板按登记 SHA-256 校验，`template_path` 可指向相同字节的副本。图片和封装都在内存中完成，`work_dir` 预留兼容。页码按前三页和每道工序一页编排，超长文本或超多表行需在目标 Word 端复核分页。

## LOG-20261216-001 附件一致性复验

- 记录与修订时间为 2026-12-16 22:54 +0800。项目为 Project_001_AeroSheetMetal，执行人为 Codex。严重程度高，状态已验证。标签为签发、测试。
- 背景与影响。模板接收可选几何与排料附件。空字典曾导致已审图形从成文中消失，影响签发一致性。仅在合成测试中出现。
- 根因与无效尝试。只逐项比较双方都有的字段，缺失键和空对象不会触发不等判断。
- 解决方案。先复算审核结果，随后比较完整附件的规范化哈希，验证布局，在内存中验完包才写出。涉及 [导出器](../src/aerosheet/docx_exporter.py) 和 [审核器](../src/aerosheet/audit.py)。无需数据迁移。
- 验证结果。端到端测试中的 `test_export_rejects_incomplete_or_replaced_attachments` 覆盖空对象、质量改写和排料数量改写，四种情况均被阻断且没有写入 Word。
- 复利规则与边界。对影响成文的附加对象先绑定再渲染，回归应同时覆盖删除和替换。哈希用于内容一致性，不证明签署人身份。尚未在桌面 Word 做分页验收。
- 后续与修订。首次记录于上述时间，已补充测试和使用说明。跨端分页留待目标环境复核。
