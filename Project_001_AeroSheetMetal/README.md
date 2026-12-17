# Project_001_AeroSheetMetal

航空发动机钣金智能工艺设计与决策平台（中国航发沈阳黎明 × 哈尔滨工业大学）主工程项目。

## 目标与范围

- 基于官方开源版 **DeepSeek Harness (DSH)**（Cordis 插件架构）与 **Python MCP** 解耦架构，建设可纯内网离线部署的航发钣金智能工艺平台与通用工程工具库。
- 阶段一优先打通 1–2 类典型件（支架/加强件 + 筒体/环形件）的端到端工艺编制与规则审计闭环，并为仿真联动预留标准接口契约。
- `legacy_demo/` 为既有可运行网页 Demo 的**只读参考基线**，严禁直接修改其内部逻辑；可复用能力经审计后抽离重构至 `src/`。

## 当前状态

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
# 在 Workspace 根目录运行 C2、C3、WAVE2A 和 WAVE2B 离线回归
mkdir -p Project_001_AeroSheetMetal/tmp
export TMPDIR="$PWD/Project_001_AeroSheetMetal/tmp" XDG_CACHE_HOME="$PWD/Project_001_AeroSheetMetal/tmp/cache"
Project_001_AeroSheetMetal/.venv/bin/python -m pytest -c Project_001_AeroSheetMetal/pyproject.toml Project_001_AeroSheetMetal/tests -v

# 启动真实 MCP stdio 服务端（与 SDK/CLI 共用同一底层 Python 函数）
PYTHONPATH=Project_001_AeroSheetMetal/src Project_001_AeroSheetMetal/.venv/bin/python -m aerosheet.mcp_server
```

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
