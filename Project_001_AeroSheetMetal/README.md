# Project_001_AeroSheetMetal

航空发动机钣金智能工艺设计与决策平台（中国航发沈阳黎明 × 哈尔滨工业大学）主工程项目。

## 目标与范围

- 基于官方开源版 **DeepSeek Harness (DSH)**（Cordis 插件架构）与 **Python MCP** 解耦架构，建设可纯内网离线部署的航发钣金智能工艺平台与通用工程工具库。
- 阶段一优先打通 1–2 类典型件（支架/加强件 + 筒体/环形件）的端到端工艺编制与规则审计闭环，并为仿真联动预留标准接口契约。
- `legacy_demo/` 为既有可运行网页 Demo 的**只读参考基线**，严禁直接修改其内部逻辑；可复用能力经审计后抽离重构至 `src/`。

## 当前状态

- 状态：Wave 1 推进中——C1（模板来源登记）与 C4（Wave 2 收窄）已闭环；C2（L1 确定性核心、四态签发门禁与五大 P0 红绿 TDD）已全绿通过；C3 已锁定 Python `3.13.12` / Node `26.14.0` 与 17 项哈希锁文件（DSH 提交锁定与离线镜像待下一子步骤补齐）。
- 终审意见：[docs/PROG-001-002_终审意见.md](docs/PROG-001-002_终审意见.md)（含附带条件 C1–C4 与工程红线 R1–R8）。
- 审计报告：[docs/legacy_demo_audit.md](docs/legacy_demo_audit.md)。
- 资产登记：[docs/asset_provenance_registry.md](docs/asset_provenance_registry.md)（P3 来源与脱敏登记表）。
- 环境锁基线：[docs/toolchain_lock_baseline.md](docs/toolchain_lock_baseline.md) · [requirements.lock.txt](requirements.lock.txt)。
- 大项目总纲：[../Program_01_大项目总纲.md](../Program_01_大项目总纲.md)。

## 快速验证方法

```bash
# 运行全部 L1 确定性核心与 C2 五大 P0 回归测试（不依赖 DSH）
Project_001_AeroSheetMetal/.venv/bin/python -m pytest -c Project_001_AeroSheetMetal/pyproject.toml Project_001_AeroSheetMetal/tests -v

# CLI 与 SDK/MCP 共用同一底层函数
PYTHONPATH=Project_001_AeroSheetMetal/src Project_001_AeroSheetMetal/.venv/bin/python -m aerosheet list-tools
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
