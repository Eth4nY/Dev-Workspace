# WAVE2C C4 最小中台与 DSH 离线挂载契约复验

2026-12-17，在 MacBook M4、Python 3.13.12 离线隔离环境完成 Wave 2C 开发与独立复验（基线 `fc9f2e7`，目标目录 `Project_001_AeroSheetMetal/`）。全程 **零新增外部依赖**（沿用 27 个 SHA-256 锁定离线 wheel，`pyproject.toml` 与 `requirements.lock.txt` 零变更）。

## 1. DSH 锁定镜像纯离线契约核验

直接只读核对锁定的 `offline_mirrors/deepseek-harness-d87fa15ef2c7.tar.gz`（Commit `d87fa15ef2c744cab21b4684eb7bd3d882c36a39`，MIT，SHA-256 `b733f4f3395568e15bc3049f1b50d8d61a8f621556930aa0cee5b9f67453761c`），对齐以下真实上游配置契约：

- `@deepseek-ai/dsh-mcp-client`（`StdioConfig`）：`transport="stdio"`、`serverName`（`^[A-Za-z0-9_-]{1,32}$`）、`command`、`args`、`cwd`、`env`、`toolCallTimeoutMs`、`closeTimeoutMs`、`expandTemplates`、`failOnStartupError`、`toolLoading`；同时对齐 `tools.ts` 中超过 64 字符时客户端截断并附哈希的公开名规则（`dsh_public_name`，详见 `01_全局复利与踩坑日志.md` `LOG-20261217-001`）。
- `@deepseek-ai/dsh-llm-pi-ai` + `@deepseek-ai/dsh-agent-default-model`：`providers` 字典按 `route_key` 声明 `api="openai-completions"`、`baseURL`、`displayName`、`apiKeyEnv`、`models[]`，并配套默认路由 `{provider, model}`。
- `@deepseek-ai/dsh-skill-filesystem` 与 `cordis.patch.yml`：自定义 Skill 根目录（`includeDefaultRoots: false`）与标准 Cordis 补丁节点结构。

## 2. 分层实现与新增工具（严守 R1–R8）

- **L1 层（`src/aerosheet/`）零反向依赖**：仅在 `mcp_tools.py`、`cli.py`、`mcp_server.py` 增加通用的 `register_tool` / `load_tool_providers`（读取 `AEROSHEET_TOOL_PROVIDERS` 或 `--tool-provider`）插件机制，静态 AST 与全文本检查确认 `src/aerosheet/` 对 `aerosheet_platform`、`legacy_demo`、`flask`、`dsh`、`cordis` 零导入且零字符串引用。默认不设环境变量时，仍纯净暴露 **11 个 L1 工具**。
- **L2/L3 C4 最小中台层（`src/aerosheet_platform/`）**：单向依赖 `aerosheet`，含 5 个模块（`__init__.py`、`contracts.py`、`model_registry.py`、`tool_skill_registry.py`、`mcp_bridge.py`），并落盘 2 份试点件标准 Skill（`skills/skill_bracket_2d_process_plan/SKILL.md`、`skills/skill_cylinder_3d_process_plan/SKILL.md`）与 `data/read_only_assets.json`。

| 新增平台工具（SDK / MCP） | CLI 子命令 | 核心能力与红线约束 |
| --- | --- | --- |
| `manage_offline_models` | `manage-offline-models` | 冻结通用基座目录（16GB/48GB/80GB 档位）、确定性路由、导出 DSH Provider 片段；强制 R7 禁公网/禁代理/禁明文密钥、强制 R2 声明禁止改写确定性数值与审计状态 |
| `get_tool_skill_registry` | `get-tool-skill-registry` | 自动盘点 11 个 L1 + 4 个平台工具（共 15 个）及其 Schema、分类与 `dsh_public_name`；登记 2 类试点件 Skill 与阶段一异步仿真预留契约 `simulation_async_hook` |
| `export_dsh_offline_bundle` | `export-dsh-offline-bundle` | 一键生成并自检脱敏 `dsh_mcp_client`、`dsh_llm_provider`、`dsh_skill_provider` 与 `cordis_patch_yaml`（无绝对路径、无代理、无明文密钥） |
| `validate_dsh_offline_config` | `validate-dsh-offline-config` | 独立校验配置包结构、对象与 YAML 一致性、R2 治理声明及 R7 离线安全约束 |

## 3. 离线复验命令与结果

```bash
Project_001_AeroSheetMetal/.venv/bin/python -m pytest -v Project_001_AeroSheetMetal/tests
PYTHONPATH=Project_001_AeroSheetMetal/src PYTHONUTF8=1 \
  AEROSHEET_TOOL_PROVIDERS=aerosheet_platform.mcp_bridge \
  Project_001_AeroSheetMetal/.venv/bin/python -m aerosheet list-tools
git diff --check
```

- 全量测试：**150 passed in 16.62s**（Wave 1/2A/2B 原有 85 项 + Wave 2C 新增 65 项全绿）。
- 真实 MCP `stdio` 子进程实测：默认发现 11 个 L1 工具；挂载 `aerosheet_platform.mcp_bridge` 后发现全部 **15 个工具**，4 个新增工具满足 **SDK == CLI == MCP `stdio`** 逐字节一致输出且通过 Draft 2020-12 `inputSchema` / `outputSchema` 校验。
- 边界说明：已完成锁定 DSH 源码契约核对、配置生成/校验与真实 Python MCP `stdio` 联调；Node/Cordis 宿主运行时与实机 GPU 推理服务按阶段二规划在目标内网/实验室节点另行实测，部署前须在本地副本替换 `${AEROSHEET_PYTHON_BIN}` 与 `${WORKSPACE_ROOT}` 占位符。
