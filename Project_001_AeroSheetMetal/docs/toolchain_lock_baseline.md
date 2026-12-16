# Project_001_AeroSheetMetal 工具链与依赖锁定基线（C3）

> 对应 [PROG-001-002_终审意见.md](PROG-001-002_终审意见.md) 附带条件 **C3** 与工程红线 **R7 / R8**。严禁在本文档与锁文件中写入本机绝对路径或默认外联代理。

## 1. 运行时小版本锁定（三端统一目标）

| 运行时 | 锁定版本 | 声明文件 | 选型依据 |
| --- | --- | --- | --- |
| Python | `3.13.12`（锁定 `3.13.x`，`>=3.13,<3.14`） | [`.python-version`](../.python-version) · [`pyproject.toml`](../pyproject.toml) | `cadquery-ocp` / `cadquery` 官方在 PyPI 提供 Python `3.13` 的 `macos_11_0_arm64` 与 `win_amd64` 预编译 wheel；避免使用缺少科学计算 wheel 的 `3.15` |
| Node.js | `26.14.0`（锁定 `26.14.x`） | [`.nvmrc`](../.nvmrc) | 对齐当前开发主机 Node 运行时，后续作为 DSH (Cordis) 宿主基线 |
| pip | `26.3.1` | 项目隔离 `.venv` | 支持 `--require-hashes` 与 `--report` 离线校验 |

## 2. Python 依赖哈希锁定与离线轮子缓存（Wave 1 + Wave 2A）

- 锁文件：[requirements.lock.txt](../requirements.lock.txt)（共 **24 个**含 `--hash=sha256:` 的锁定包，含 Wave 1 基础 17 项 + Wave 2A 增量 7 项）。
- 离线轮子缓存：`offline_mirrors/wheels/`（24 个 `.whl` 已通过 `--no-index --require-hashes` 离线复验，被 `.gitignore` 忽略不入库，支持零外网一键重建）。
- 已覆盖运行与测试集：
  - 契约与校验：`jsonschema==4.26.0`
  - 2D CAD 解析、几何与简图渲染：`ezdxf==1.4.5`、`shapely==2.2.0`、`numpy==2.5.5`、`pillow==13.0.0`（附 `fonttools==4.69.1`、`pyparsing==3.3.4`、`typing_extensions==4.16.0`）
  - Word 真模板导出：`python-docx==1.2.0`、`lxml==6.2.1`
  - 协议与网络客户端（仅白名单内网）：`requests==2.34.2`（补齐 `legacy_demo/requirements.txt` 漏列项）
  - 自动化测试：`pytest==9.2.0`
  - MCP 服务端实现：经实测官方 `mcp==2.3.0` 需额外引入 23 个重型传递依赖，故采用零外部依赖的标准 Python JSON-RPC 2.0 `stdio` 实现（[`src/aerosheet/mcp_server.py`](../src/aerosheet/mcp_server.py)）。
- **隔离虚拟环境**：项目本地 `.venv/` 与 `offline_mirrors/` 均已纳入 [`.gitignore`](../.gitignore)，不进入 Git 跟踪。

## 3. C3 闭环核验状态（已闭环）

| C3 验收项 | 状态 | 实证依据 |
| --- | --- | --- |
| DSH 提交哈希锁定、MIT 许可证与离线镜像 | **已闭环** | 锁定 `deepseek-ai/deepseek-harness@d87fa15ef2c744cab21b4684eb7bd3d882c36a39`（MIT），归档 `offline_mirrors/deepseek-harness-d87fa15ef2c7.tar.gz`（SHA-256 校验留档于 [dsh_offline_lock.md](dsh_offline_lock.md) 与 [dsh_lock.json](../config/dsh_lock.json)） |
| Node / Python 小版本锁定与哈希锁文件 | **已闭环** | Python `3.13.12`（[`.python-version`](../.python-version)）、Node `26.14.0`（[`.nvmrc`](../.nvmrc)）、17 项含 SHA-256 的 [requirements.lock.txt](../requirements.lock.txt) 与 `offline_mirrors/wheels/` |
| 真实 MCP `stdio` 服务端与 DSH 挂载模板 | **已闭环** | [`src/aerosheet/mcp_server.py`](../src/aerosheet/mcp_server.py)、[`config/dsh_mcp_client.example.json`](../config/dsh_mcp_client.example.json)、[`config/cordis.patch.example.yml`](../config/cordis.patch.example.yml) |
| SDK / CLI / MCP 三端同源与无 DSH 全绿 | **已闭环** | [`tests/test_mcp_c3_parity.py`](../tests/test_mcp_c3_parity.py) + [`tests/test_p0_regressions.py`](../tests/test_p0_regressions.py) 共 **33 passed**（清空 `PATH`、无 DSH/Node 环境下全绿） |

## 4. Wave 2 后续演进补全项（非 C3 阻塞项）

1. **三端多平台哈希补全**：在 Windows 办公端（`win_amd64`）与 `lab-gpu`（WSL2/Linux `manylinux`）按需补录同版本 wheel 哈希至 `requirements.lock.txt`。
2. **CAD/求解器原生包锁版**：Wave 2/3 引入并锁定 `ezdxf`、`networkx`、`python-docx`、`cadquery-ocp`/`cadquery` 与 `py-slvs`。
3. **DSH 真实宿主联调**：Wave 2 启动 P1/P4 插件骨架时，从 `offline_mirrors/` 离线还原 DSH 并执行 `@deepseek-ai/dsh-mcp-client` 端到端联调。
