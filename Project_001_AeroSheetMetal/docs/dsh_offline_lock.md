# DeepSeek Harness (DSH) 提交锁定与离线镜像说明（C3）

> 对应 [PROG-001-002_终审意见.md](PROG-001-002_终审意见.md) 附带条件 **C3** 与工程红线 **R1 / R7 / R8**。镜像包与轮子缓存全部位于被 `.gitignore` 忽略的 `offline_mirrors/` 目录，严禁提交进 Git 仓库。

## 1. 上游仓库与精确提交锁定

| 项目 | 锁定值 |
| --- | --- |
| 上游仓库 | `https://github.com/deepseek-ai/deepseek-harness` |
| 跟踪分支 | `master` |
| 精确 Commit SHA（40 位） | `d87fa15ef2c744cab21b4684eb7bd3d882c36a39` |
| 提交时间（UTC） | `2026-12-16T07:47:33Z` |
| 包版本（`@deepseek-ai/dsh-mcp-client`） | `0.3.0-rc.3` |
| 许可证（已核验根目录 `LICENSE`） | `MIT License` · `Copyright (c) 2026 DeepSeek` |
| 结构化锁文件 | [`config/dsh_lock.json`](../config/dsh_lock.json) |

## 2. 离线镜像包与校验值

| 产物 | 相对路径（已 `.gitignore` 忽略） | 大小 / 数量 | SHA-256 校验值 |
| --- | --- | --- | --- |
| DSH 锁定提交源码归档 | `offline_mirrors/deepseek-harness-d87fa15ef2c7.tar.gz` | 57,385,222 字节（29,808 项） | `b733f4f3395568e15bc3049f1b50d8d61a8f621556930aa0cee5b9f67453761c` |
| Python 3.13.12 离线 Wheel 缓存 | `offline_mirrors/wheels/` | 17 个 `.whl` 文件 | 逐包校验见 [`requirements.lock.txt`](../requirements.lock.txt) |

## 3. MCP Python 服务端技术选型实证

经在项目隔离 `.venv`（Python `3.13.12`）中执行 `pip install --dry-run mcp` 评估：

- 官方 `mcp==2.3.0` 需额外引入 **23 个重型传递依赖**（包含 `cryptography`、`cffi`、`pydantic_core` 等原生/Rust 扩展，以及 `starlette`、`sse-starlette`、`uvicorn`、`httpx2`、`httpcore2`、`PyJWT`、`opentelemetry-api` 等 Web/HTTP/遥测栈）。
- 结合本平台纯内网离线（R7）、三端可复现（R8）与 L1 轻量解耦原则，选定**零外部依赖的标准 Python JSON-RPC 2.0 `stdio` 实现**（`src/aerosheet/mcp_server.py`）：
  - 完整实现 MCP `stdio` 握手与核心方法：`initialize`、`notifications/initialized`、`ping`、`tools/list`、`tools/call`；
  - 兼容 `@deepseek-ai/dsh-mcp-client`（基于 `@modelcontextprotocol/client@2.2.0`）的协议版本协商（`2024-11-05` 至 `2026-07-28`）及探针进程启动模式；
  - `tools/call` 同时返回标准 `content`（JSON 文本块）与 `structuredContent`（原始结构化字典），确保与任意标准 MCP 宿主互通并保留无 DSH 退出路径。

## 4. 纯断网内网一键还原步骤

在无外网环境下（假设已拷贝本仓库与 `offline_mirrors/` 目录至目标机项目根）：

```bash
# 1) 校验 DSH 离线镜像 SHA-256（应与上表完全一致）
shasum -a 256 Project_001_AeroSheetMetal/offline_mirrors/deepseek-harness-d87fa15ef2c7.tar.gz

# 2) 解压 DSH 锁定源码至项目外或临时构建目录（不污染 Git 跟踪树）
mkdir -p Project_001_AeroSheetMetal/tmp/dsh_src
tar -xzf Project_001_AeroSheetMetal/offline_mirrors/deepseek-harness-d87fa15ef2c7.tar.gz \
  -C Project_001_AeroSheetMetal/tmp/dsh_src

# 3) 使用锁定版本 Python 3.13.12 纯离线重建 L1 虚拟环境（强制校验 SHA-256）
python3.13 -m venv Project_001_AeroSheetMetal/.venv
Project_001_AeroSheetMetal/.venv/bin/python -m pip install \
  --no-index \
  --find-links Project_001_AeroSheetMetal/offline_mirrors/wheels \
  --require-hashes \
  -r Project_001_AeroSheetMetal/requirements.lock.txt

# 4) 无 DSH 离线自检（验证 L1 + MCP stdio 全绿）
Project_001_AeroSheetMetal/.venv/bin/python -m pytest \
  -c Project_001_AeroSheetMetal/pyproject.toml \
  Project_001_AeroSheetMetal/tests -v
```
