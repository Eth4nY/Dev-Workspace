# Project_001_AeroSheetMetal

航空发动机钣金智能工艺设计与决策平台（中国航发沈阳黎明 × 哈尔滨工业大学）主工程项目。

## 目标与范围

- 基于官方开源版 **DeepSeek Harness (DSH)**（Cordis 插件架构）与 **Python MCP** 解耦架构，建设可纯内网离线部署的航发钣金智能工艺平台与通用工程工具库。
- 阶段一优先打通 1–2 类典型件（支架/加强件 + 筒体/环形件）的端到端工艺编制与规则审计闭环，并为仿真联动预留标准接口契约。
- `legacy_demo/` 为既有可运行网页 Demo 的**只读参考基线**，严禁直接修改其内部逻辑；可复用能力经审计后抽离重构至 `src/`。

## 当前状态

- **W3-1A** 新增折弯与筒体展开、排料摘要与 A3 问答统计。默认 14 个 L1 工具，挂载后共 20 个工具和 3 份 Skill。D5 的 Windows 回归与桌面 Word 分页核验仍待完成。
- **W3-0B** 已完成 [D1 真实宿主联调](docs/D1_DSH_VERIFICATION.md)。
- **W3-0A** 交付项目模板、双模式签发门禁和 P4 追加式会话回放。默认 11 个 L1 工具，挂载后增加 6 个平台工具，合计 17 个。按[Wave 2 终审意见](docs/WAVE2_终审意见.md)，D5 须在 W3-1 退出前闭环。见 [Wave 3 计划与退出门槛](docs/WAVE3_PLAN.md)。
- **WAVE2C** 提供冻结模型路由、工具与 Skill 注册表、DSH 离线接入包导出和独立校验。见下方离线挂载步骤。
- **WAVE2B** 已打通合成 GH4169 筒体的 STEP 算量、OCCT 半剖、展开排料、NetworkX 七道工序、审计与 Word 签发。累计 11 个工具支持 SDK、CLI 与 MCP stdio。展开仅按筒身中径和总高估算，未计翻边余量。见 [接口、实测与离线复验](docs/WAVE2B.md)。
- **WAVE2A** 已实现六库结构校验、样件登记、2D DXF 支架算量、排料复验及受控 Word 导出。当时的八个工具可通过 SDK、CLI、MCP stdio 离线调用。见 [使用说明与复验记录](docs/WAVE2A.md)。
- 基线：**Wave 1 退出门槛全部闭环（C1–C4 均已达成）**——C1（模板来源登记）、C2（五大 P0 红绿 TDD 与四态签发门禁）、C3（DSH 提交锁定与离线镜像、17 项离线轮子缓存、零依赖 JSON-RPC 2.0 `stdio` MCP 服务端与 SDK/CLI/MCP 三端同源 33 passed）、C4（Wave 2 收窄）全部验证通过，具备进入 Wave 2 条件。
- 终审意见：[docs/PROG-001-002_终审意见.md](docs/PROG-001-002_终审意见.md)（含附带条件 C1–C4 与工程红线 R1–R8）。
- 审计报告：[docs/legacy_demo_audit.md](docs/legacy_demo_audit.md)。
- 资产登记：[docs/asset_provenance_registry.md](docs/asset_provenance_registry.md)（P3 来源与脱敏登记表）。
- 环境与 DSH 锁定：[docs/toolchain_lock_baseline.md](docs/toolchain_lock_baseline.md) · [docs/dsh_offline_lock.md](docs/dsh_offline_lock.md) · [config/dsh_lock.json](config/dsh_lock.json) · [requirements.lock.txt](requirements.lock.txt)。
- 大项目总纲：[../Program_01_大项目总纲.md](../Program_01_大项目总纲.md)。

## 快速验证方法

```bash
# 在 Workspace 根目录运行 C2、C3、WAVE2A–2C 和 W3-0 至 W3-1A 离线回归
mkdir -p Project_001_AeroSheetMetal/tmp
export TMPDIR="$PWD/Project_001_AeroSheetMetal/tmp" XDG_CACHE_HOME="$PWD/Project_001_AeroSheetMetal/tmp/cache"
Project_001_AeroSheetMetal/.venv/bin/python -m pytest -c Project_001_AeroSheetMetal/pyproject.toml Project_001_AeroSheetMetal/tests -v

# 启动真实 MCP stdio 服务端（与 SDK/CLI 共用同一底层 Python 函数）
PYTHONPATH=Project_001_AeroSheetMetal/src Project_001_AeroSheetMetal/.venv/bin/python -m aerosheet.mcp_server
```

## W3-1A 离线调用

以下示例在项目虚拟环境中使用，设置 `PYTHONPATH=src`。CLI 将工具名中的下划线改为短横线，以 `--input` 传入 JSON 参数文件。MCP 直接使用 SDK 函数名。

```python
from aerosheet import (compute_blank_allowance, optimize_sheet_nesting,
                       query_process_knowledge, summarize_knowledge_stats)

result = compute_blank_allowance(mode="flanged_cylinder", material="GH4169",
                                 inner_diameter_mm=156, barrel_outer_diameter_mm=160,
                                 height_mm=140, thickness_mm=2, flange_outer_diameter_mm=176,
                                 weld_allowance_mm=2, forming_allowance_mm=3)
layout = optimize_sheet_nesting(result["developed_blank"], response_mode="compact")
hits = query_process_knowledge(collection="quality_defects", query="焊缝")
stats = summarize_knowledge_stats(family="nickel_superalloy")
```

- 支架采用 `mode="bracket_bend"`，直边按切点间长度输入，段数比折弯数多一。未给宽度时只计算长度。折弯 K 缺省取 0.42，标为估算。
- 筒体可传 `geometry=parse_step_3d(...)`，保留原始 STEP 解析行为。无翻边用 `cylinder_ring`。单端外翻边按总高 H 计，轴向直段为 H − t − Rf，径向直段为 (翻边外径 − 筒身外径)/2 − Rf。任一直段为负即拒绝。筒身 K、过渡半径和翻边 K 默认分别为 0.5、2t、0.42。焊缝与成形余量均默认 0 mm。将新 `developed_blank` 写回几何再生成计划、审计及导出。
- 任何默认工艺值或缺少可靠依据时均标估算。测试采用解析算例，绝对数值容差 1e-9 mm 仅用于软件回归。调用方提供的 `certified_standard` 与 `standard_ref` 是来源声明，工具不核验标准真实性。
- 默认 `full` 内联完整布局。`compact` 将规范 JSON 原子写入 `AEROSHEET_NESTING_CACHE_DIR` 或项目的 `tmp/nesting_cache/`。验证、审计、绘图和导出需访问同一缓存。跨设备传递时须连同对应 SHA-256 文件一起交接。缓存丢失或内容不符时拒绝使用，需重新排料并复审。
- 六库与图谱支持多关键词同时命中。结构化过滤按材料、零件和历史路线关联资源。设备类型筛选保留使用该类型的路线，仅汇总该类型的设备。量程最小值和最大值取自组内各条记录的 `max_range_mm`。没有历史工艺时均值为空。未知查询返回 `unknown`，引用保留原始记录及库修订号。详见 [A3 Skill](skills/skill_a3_knowledge_qa_analytics/SKILL.md)。

## Wave 2C 离线挂载

在项目目录执行以下命令。插件按 Python 模块导入，只能指定受信任的本地模块。CLI 与 MCP 均接受顶层 `--tool-provider aerosheet_platform.mcp_bridge`，也可使用逗号分隔的环境变量。未设置时不会加载平台。

```bash
mkdir -p tmp
export PYTHONPATH=src PYTHONUTF8=1
export AEROSHEET_TOOL_PROVIDERS=aerosheet_platform.mcp_bridge
.venv/bin/python -m aerosheet list-tools
printf '%s\n' '{"required_vram_tier":"16GB"}' > tmp/wave2c-input.json
.venv/bin/python -m aerosheet export-dsh-offline-bundle --input tmp/wave2c-input.json > tmp/wave2c-bundle.json
.venv/bin/python -m aerosheet.mcp_server
```

SDK 可直接从 `aerosheet_platform` 导入下列函数。CLI 子命令将函数名的下划线替换成连字符，通过 `--input` 传入 JSON 参数对象。原有命令和参数继续可用。

| 函数 | 行为与限制 |
| --- | --- |
| `record_session_event` | 按 `session_id` 在 `log_dir` 追加脱敏 JSONL。事件类型为 `tool_call`、`audit`、`export_gate`、`export_docx` 或 `session_note`。 |
| `replay_session` | 校验序号、前驱摘要和事件摘要，返回有效前缀、最近修订、审计和授权结果。完整文件摘要为 `replay_digest`。 |
| `manage_offline_models` | 校验完整目录，再按单卡显存上限、视觉需求和核验标记筛选。优先最高可用档，同档按路由键、模型 ID 升序。显式路由必须满足筛选，无候选时报错。 |
| `get_tool_skill_registry` | 默认返回 20 个描述符、两份试点件 Skill、A3 问答统计 Skill 和非阻塞仿真状态契约。设 `include_platform_tools=false` 仅列 L1。查询不改变进程内注册表。 |
| `export_dsh_offline_bundle` | 默认导出 16GB、eager 配置。自检通过后返回锁引用、stdio、模型、Skill、结构化补丁和对应 YAML。 |
| `validate_dsh_offline_config` | 传入 `{"bundle": 导出对象}`。逐项核对锁、治理、端点和插件副本，仅接受本版生成的规范 YAML，返回 valid、checks 和 errors。 |

- 内置 16/48/80GB 目录为合成配置样例。`offline_verified` 在样例中只表示离线夹具已校验。实际部署须传入已核验的冻结模型清单。工具不读密钥、不解析 DNS、不探测服务。部署方还需核实内网域名解析和运行环境的代理设置。
- 每条 `openai-completions` 路由的 `apiKeyEnv` 只保存环境变量名。同一路由共用模型声明的 `api_key_env`，名称冲突时拒绝导出，全部省略时使用 `AEROSHEET_LOCAL_LLM_API_KEY`。启动 DSH 前由宿主设置对应变量，免鉴权的本地服务也需提供非空占位值。
- 锁版 `headless` 补丁在顶层按 ID 覆写 `llm-pi-ai`、`agent-default-model` 和 `skill-filesystem`。`insert` 仅新增 MCP 客户端，默认 ID 为 `mcp-aerosheet`。旧版全量插入的补丁需重新导出。
- 接入包的 `governance_guard` 限定模型只做编排和解释。禁止改写确定性数值和审计结论。两条 Skill 都要求四级审计通过并获 L1 同版授权才能签发。仿真仅登记六态契约。
- 校验原始包的签发策略和配置后，在部署副本中替换 `${AEROSHEET_PYTHON_BIN}` 和 `${WORKSPACE_ROOT}`，包括 Skill 目录。MCP 的 `expandTemplates=false`，宿主不会自动替换这两个部署变量。使用独立离线 Profile，如已有同 ID 节点应合并配置，避免重复插入。仅从 `skills/` 加载本项目的三个 Skill。
- `dsh_tool_name` 保存完整命名空间，`dsh_public_name` 按锁定客户端对超过 64 字符的名称截断并加哈希。MCP 的 `tools/call` 始终使用原始工具名。
- [回归测试](tests/test_wave2c_platform.py) 实测 Python stdio 进程、三端 JSON 字节和离线包校验。镜像在场时还会复算 SHA-256 并读取 TypeScript 字段声明。测试未启动 Node/Cordis 或实际推理服务。

### P4 会话记录与回放

在项目目录按上节挂载后执行。SDK 也可从 `aerosheet_platform` 导入这两个同名函数。每次调用记录工具都追加一行，跨端比较须使用相同初始历史。

```bash
printf '%s\n' '{"session_id":"trial-01","log_dir":"tmp/sessions","event_type":"audit","revision_id":"r1","audit_status":"pass","run_mode":"synthetic"}' > tmp/event.json
printf '%s\n' '{"session_id":"trial-01","log_dir":"tmp/sessions"}' > tmp/replay.json
.venv/bin/python -m aerosheet record-session-event --input tmp/event.json
.venv/bin/python -m aerosheet replay-session --input tmp/replay.json
```

调用方显式记录事件，优先记录摘要，勿传入原始凭据或图纸。记录器递归遮蔽敏感键值、路径及代理信息。会话 ID 限 1–64 位英文字母、数字、下划线或连字符。无效链禁止续写，`chain_valid=false` 时摘要仅供排查。哈希链可检出历史行被改动，若要识别整链重写或完整尾行删除，需另存可信摘要比对。日志记录不授予签发权限。

### 运行模式与签发

`plan_process_from_kg` 默认写入 `run_mode="synthetic"`，旧计划缺省时同样处理。此模式的受控 Word 导出在封面、页眉和核心属性标明“合成验证数据·非生产签发”，估算字段与合成定额逐项标注。非法模式产生一级 `unknown`。显式 `production` 遇到估算或合成来源至少为 `needs_review`，导出前复算审计并检查附件，拒签时不创建文件。当前合成图谱、筒体估算展开和优化排料结果均不可据此生产签发。合规样例通过生产分支仅验证软件门禁，正式模板与工艺审批仍待落实。

### L1 只读资产与来源

[资产路径清单](data/read_only_assets.json) 分别登记隔离根与项目自有模板。运行时禁读禁写历史目录，禁止向模板目录写入产物。导出前校验模板 SHA-256。以下为 L1 源码注释对应的基线出处，保留原行号便于复核。

| L1 文件 | 只读出处 |
| --- | --- |
| `audit.py` | `legacy_demo/engine/agent_orchestrator.py:474-527`、`legacy_demo/engine/knowledge_graph.py:606-635` |
| `materials.py` | `legacy_demo/engine/cad_parser.py:6-32,222-223` |
| `dxf_parser.py` | `legacy_demo/engine/cad_parser.py:128-205,244-263` |
| `nesting.py` | `legacy_demo/engine/nester.py:129-186,203-258,261-279` |

## 目录说明

- `templates/` 存放[横屏 A4 登记验证模板](docs/asset_provenance_registry.md)，等待 W3-4 对齐黎明正式模板。
- `legacy_demo/`：既有可执行网页 Demo 只读基线（其 `outputs/`、`exports/`、`uploads/`、`samples/`、`samples_dwg/` 均由项目级 `.gitignore` 隔离）。
- `docs/`：架构设计、审计报告、接口契约与决策记录。
- `src/`：解耦通用工程工具库（Python SDK / CLI / MCP Server）与 DSH (Cordis) 平台插件源码。
- `data/`：确认脱敏或合成的标准测试数据与结构化 Schema（严禁提交真实涉密图纸与原始厂内数据）。
- `tests/`：自动化单元测试、回归测试与验收脚本。
- `tmp/`：临时任务单与中间产物（已纳入 `.gitignore`）。

## 数据安全与使用规范

- 任何真实厂内图纸、`.dwg` 文件、未确认脱敏样件、运行导出物与模型权重严禁纳入 Git 跟踪。
- 全项目代码与文档严禁硬编码本机绝对路径，统一使用相对路径与 `.env.local` 环境变量。
- 重视觉/VLM 与本地冻结基座推理通过授权 SSH 别名 `lab-gpu` 调度，远端目录遵循 `.env.local` 配置。
