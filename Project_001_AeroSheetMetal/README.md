# Project_001_AeroSheetMetal

航空发动机钣金智能工艺设计与决策平台（中国航发沈阳黎明 × 哈尔滨工业大学）主工程项目。

## 目标与范围

- 基于官方开源版 **DeepSeek Harness (DSH)**（Cordis 插件架构）与 **Python MCP** 解耦架构，建设可纯内网离线部署的航发钣金智能工艺平台与通用工程工具库。
- 阶段一优先打通 1–2 类典型件（支架/加强件 + 筒体/环形件）的端到端工艺编制与规则审计闭环，并为仿真联动预留标准接口契约。
- `legacy_demo/` 为既有可运行网页 Demo 的**只读参考基线**，严禁直接修改其内部逻辑；可复用能力经审计后抽离重构至 `src/`。

## 当前状态

- **WAVE2C** 提供冻结模型路由、工具与 Skill 注册表、DSH 离线接入包导出和独立校验。默认 11 个 L1 工具，按需加载 4 个平台工具，合计 15 个。见下方离线挂载步骤。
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
# 在 Workspace 根目录运行 C2、C3 和 WAVE2A–2C 离线回归
mkdir -p Project_001_AeroSheetMetal/tmp
export TMPDIR="$PWD/Project_001_AeroSheetMetal/tmp" XDG_CACHE_HOME="$PWD/Project_001_AeroSheetMetal/tmp/cache"
Project_001_AeroSheetMetal/.venv/bin/python -m pytest -c Project_001_AeroSheetMetal/pyproject.toml Project_001_AeroSheetMetal/tests -v

# 启动真实 MCP stdio 服务端（与 SDK/CLI 共用同一底层 Python 函数）
PYTHONPATH=Project_001_AeroSheetMetal/src Project_001_AeroSheetMetal/.venv/bin/python -m aerosheet.mcp_server
```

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
| `manage_offline_models` | 校验完整目录，再按单卡显存上限、视觉需求和核验标记筛选。优先最高可用档，同档按路由键、模型 ID 升序。显式路由必须满足筛选，无候选时报错。 |
| `get_tool_skill_registry` | 默认返回 15 个描述符、两个试点件 Skill 和非阻塞仿真状态契约。设 `include_platform_tools=false` 仅列 L1。查询不改变进程内注册表。 |
| `export_dsh_offline_bundle` | 默认导出 16GB、eager 配置。自检通过后返回锁引用、stdio、模型、Skill、四个插件节点和 YAML。 |
| `validate_dsh_offline_config` | 传入 `{"bundle": 导出对象}`。逐项核对锁、治理、端点和插件副本，仅接受本版生成的规范 YAML，返回 valid、checks 和 errors。 |

- 内置 16/48/80GB 目录为合成配置样例。`offline_verified` 在样例中只表示离线夹具已校验。实际部署须传入已核验的冻结模型清单，仅用 `api_key_env` 指定凭据引用。工具不读密钥、不解析 DNS、不探测服务。部署方还需核实内网域名解析和运行环境的代理设置。
- 接入包的 `governance_guard` 限定模型只做编排和解释。禁止改写确定性数值和审计结论。两条 Skill 都要求四级审计通过并获 L1 同版授权才能签发。仿真仅登记六态契约。
- 校验原始包的签发策略和配置后，在部署副本中替换 `${AEROSHEET_PYTHON_BIN}` 和 `${WORKSPACE_ROOT}`，包括 Skill 目录。MCP 的 `expandTemplates=false`，宿主不会自动替换这两个部署变量。使用独立离线 Profile，如已有同 ID 节点应合并配置，避免重复插入。仅从 `skills/` 加载本项目的两个 Skill。
- `dsh_tool_name` 保存完整命名空间，`dsh_public_name` 按锁定客户端对超过 64 字符的名称截断并加哈希。MCP 的 `tools/call` 始终使用原始工具名。
- [回归测试](tests/test_wave2c_platform.py) 实测 Python stdio 进程、三端 JSON 字节和离线包校验。镜像在场时还会复算 SHA-256 并读取 TypeScript 字段声明。测试未启动 Node/Cordis 或实际推理服务。

### L1 只读资产与来源

[资产路径清单](data/read_only_assets.json) 提供只读根与标准模板位置，导出仍校验原模板 SHA-256。以下为 L1 源码注释对应的基线出处，保留原行号便于复核。

| L1 文件 | 只读出处 |
| --- | --- |
| `audit.py` | `legacy_demo/engine/agent_orchestrator.py:474-527`、`legacy_demo/engine/knowledge_graph.py:606-635` |
| `materials.py` | `legacy_demo/engine/cad_parser.py:6-32,222-223` |
| `dxf_parser.py` | `legacy_demo/engine/cad_parser.py:128-205,244-263` |
| `nesting.py` | `legacy_demo/engine/nester.py:129-186,203-258,261-279` |

## 目录说明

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
