# WAVE2B 筒体与环形件离线复验

2026-12-17，Codex 在 MacBook M4、Python 3.13.12 上执行，基线为 `79cfc27`。已依次完整阅读 `AGENTS.md`、`00_全局控制台.md`、`01_全局复利与踩坑日志.md`、`02_新项目创建SOP.md`、`03_Skills调用规范.md`、`Program_01_大项目总纲.md` 并核对任务单。目标目录为 `Project_001_AeroSheetMetal/`。样件由测试现场构造，使用离线环境中的 cadquery-ocp 7.8.1.1.post1、cadquery_vtk 9.3.1 和 NetworkX 3.7。27 个 wheel 的 SHA-256 集合与锁文件相同。

## 离线复验

在 Workspace 根目录运行。测试将合成 STEP、来源登记表、PNG 和 Word 写入项目临时区，无需启动 DSH 或安装新依赖。

```bash
export TMPDIR="$PWD/Project_001_AeroSheetMetal/tmp"
export XDG_CACHE_HOME="$TMPDIR/cache"
mkdir -p "$TMPDIR"
Project_001_AeroSheetMetal/.venv/bin/python -m pytest -v Project_001_AeroSheetMetal/tests
Project_001_AeroSheetMetal/.venv/bin/python -m pytest -s Project_001_AeroSheetMetal/tests/test_wave2b_e2e.py::test_step_to_word
git diff --check
```

全量 85 项，含原有 60 项和本轮 25 项。三端测试直接启动 CLI 和 MCP 子进程，对同一份输入比对 SDK 结果的 UTF-8 JSON、CLI 去掉行尾 LF 的字节、MCP 文本块及结构化结果，并以实际公布的 Draft 2020-12 Schema 校验。重新运行 STEP 写入器可能产生不同时间戳，所以跨次生成的样件摘要可能不同。

## 接口与数据流

| SDK 和 MCP 工具 | CLI 子命令 | 输出契约 | 关键参数 |
| --- | --- | --- | --- |
| `parse_step_3d` | `parse-step-3d` | `step_3d` | `step_path`、`material`、`sample_registry_path`、`strict_registry` |
| `project_hlr_section` | `project-hlr-section` | `hlr_section` | 同一 STEP 与登记参数，可设 `view_direction`、`section_plane_normal`、`out_png_path` |
| `plan_process_from_kg` | `plan-process-from-kg` | `process_kg` | `geometry`、材料、图号、名称、修订号、排料、半剖、可选六库包 |

CLI 在项目目录采用 `PYTHONPATH=src .venv/bin/python -m aerosheet 子命令 --input tmp/args.json`，文件内容为工具参数对象。MCP 入口为 `PYTHONPATH=src .venv/bin/python -m aerosheet.mcp_server`。共 11 个工具。OCP 和 NetworkX 延迟加载。

以下 SDK 示例在项目目录使用已登记的合成文件。登记声明包括名称、类别、来源、脱敏说明及文件 SHA-256。登记本身不执行脱敏。

```python
import aerosheet as sdk

source = dict(step_path="tmp/pilot.step", sample_registry_path="tmp/registry.json",
              strict_registry=True)
part = sdk.parse_step_3d(**source, material="GH4169")
view = sdk.project_hlr_section(**source)
layout = sdk.optimize_sheet_nesting(part_polygon=part["developed_blank"],
                                    sheet_w_mm=1250, sheet_h_mm=1000)
trace = sdk.plan_process_from_kg(part, material="GH4169", nesting_layout=layout,
                                 hlr_projection=view)
plan = trace["plan"]
report = sdk.audit_process_plan(plan)
receipt = sdk.export_gated_docx(plan, report, "tmp/pilot.docx",
                                parsed=part, nesting=layout, hlr=view)
```

- STEP 和投影的 `revision_id` 同为文件内容的 SHA-256。严格模式先校验登记，再解析同一字节快照。包络按全局 X/Y/Z 方向取精确跨度。轴向高度与包络分开计算。回转轴最大绝对分量取正，局部原点取轴向低端中心。
- 默认沿 +Y 看向侧面，轴线在图中竖直。非 Z 轴件取横向分量。剖面过实测轴心，剖面法向须平行视线，视线须垂直回转轴。HLR 折线按 0.01 mm 偏差离散，同类同向或反向重复边去重。边数按左右裁剪前的完整视图统计。右侧剖面线由布尔剖切边界裁剪。中轴点画线在渲染时生成。
- `render_hlr_section_png(view, target, op_label="OP 05")` 接受 PNG 路径或二进制流。未指定投影输出路径时摘要为空、字节数为 0。卡片使用同一成品半剖并标明各工序号，不表示逐道成形模拟。
- 图谱以六库 ID 和合成工序规则关联资源。检索材料与特征共同匹配的起始工序，仅在 NEXT_OPERATION 子图中按稳定拓扑顺序遍历。结果包含激活节点、边、路线 ID 和完整计划，计划保存六库摘要。材料参数为 `None` 时读取几何已声明的牌号，空字符串或未知牌号不匹配路线。原始几何未声明材料时仍须补齐并重新解析后签发。支架输入沿用 DXF 的 `outer`，应显式给出支架图号及名称。
- 签发要求复算审计相符、状态为 `pass`、修订号与完整载荷摘要一致。附加输入须与计划内值或已审摘要一致，分离式半剖使用 `hlr_hash`。校验剖面来源、标注与折线数量，先在内存检查全部 XML，再原子替换目标文件。超程、未知材料、来源不一致、篡改、残余模板标记等拒签测试均未生成 DOCX。

## GH4169 合成件实测

| 指标 | 结果 |
| --- | --- |
| 轴心底点、轴向 | (7, −3, 11) mm，+Z |
| 包络、筒身、内径、翻边、壁厚 | 176 × 176 × 140 mm，Φ160、Φ156、Φ176、δ2 mm |
| 全表面积 | 149514.677570 mm²，0.149514678 m² |
| 实体体积 | 147428.660048 mm³，147.428660 cm³ |
| 密度与净重 | 8.24 g/cm³，1214.812159 g |
| 筒身中径与展开 | 158 mm，158π × 140 mm，约 496.371639 × 140 mm |
| 可见、隐藏、剖面边 | 7、9、14 |
| 图谱节点、边 | 47、74，激活 34 个节点、46 条边 |
| 排料 | 1250 × 1000 mm，边距 10 mm，割缝 4 mm，mixed_y，14 件/板，外框与净利用率均为 77.831073% |
| 审计与签发 | pass，7 张工序卡，8 张 PNG，全部通过 Pillow 校验并逐字节比对，0 残余占位符 |

工序依次为 05 激光下料、10 钳工去毛刺、15 化学除油清洗、20 卷圆与纵缝 TIG 焊、25 真空固溶退火校圆、30 荧光渗透探伤、35 终检入库。

**适用范围**仅覆盖单实体、同轴、直壁、等内径环件和单端外翻边件，图谱试点采用厚度不超过 3 mm 的 GH4169 筒体和 TC4 支架。矩形展开按筒身中径和总高估算，未计翻边展长、焊缝和成形余量。图谱定额、试验、设备和工序均为合成验证数据。审计通过仅表示本轮规则通过，未做生产工艺鉴定或跨端 Word 分页验收。

## LOG-20261217-001 原生 CAD 诊断影响 stdio

- 记录时间与最后修订时间为 2026-12-17 09:20 +0800。关联项目为 Project_001_AeroSheetMetal，记录人为 Codex。状态已验证，严重程度高，标签为 #测试 #依赖 #交付。关联 [MCP 入口](../src/aerosheet/mcp_server.py) 和 [回归测试](../tests/test_wave2b_e2e.py)。
- **背景与影响**。读取损坏 STEP 时，子进程先输出彩色诊断，客户端解析首行 JSON 失败，下一次读取还可能错配响应。未发现数据丢失。
- **根因与无效尝试**。只捕获 Python 异常能生成正确错误对象，无法阻止 OCCT 通过文件描述符 1 直接输出。测试失败时管道尾部仍有完整错误对象。
- **解决与验证**。独立 MCP 进程复制协议输出描述符并隔离普通 stdout。`test_bad_step_does_not_break_stdio` 验证返回 -32602 后同会话 ping 正常。SDK 不改变宿主描述符。无需数据回滚。
- **复利规则与边界**。接入原生库时先用真实管道发送坏输入，再检查后续响应及 EOF。禁止只验证进程内返回值。该隔离限独立 stdio 入口，其他宿主需另验。
- **后续与修订**。2026-12-17 09:20 +0800 首次记录并纳入回归。其他操作系统待复验。
