# Project_001_AeroSheetMetal 工具链与依赖锁定基线（C3）

> 对应 [PROG-001-002_终审意见.md](PROG-001-002_终审意见.md) 附带条件 **C3** 与工程红线 **R7 / R8**。严禁在本文档与锁文件中写入本机绝对路径或默认外联代理。

## 1. 运行时小版本锁定（三端统一目标）

| 运行时 | 锁定版本 | 声明文件 | 选型依据 |
| --- | --- | --- | --- |
| Python | `3.13.12`（锁定 `3.13.x`，`>=3.13,<3.14`） | [`.python-version`](../.python-version) · [`pyproject.toml`](../pyproject.toml) | `cadquery-ocp` / `cadquery` 官方在 PyPI 提供 Python `3.13` 的 `macos_11_0_arm64` 与 `win_amd64` 预编译 wheel；避免使用缺少科学计算 wheel 的 `3.15` |
| Node.js | `26.14.0`（锁定 `26.14.x`） | [`.nvmrc`](../.nvmrc) | 对齐当前开发主机 Node 运行时，后续作为 DSH (Cordis) 宿主基线 |
| pip | `26.3.1` | 项目隔离 `.venv` | 支持 `--require-hashes` 与 `--report` 离线校验 |

## 2. Python 依赖哈希锁定（Wave 1 基础集）

- 锁文件：[requirements.lock.txt](../requirements.lock.txt)（共 17 个含 `--hash=sha256:` 的锁定包）。
- 已覆盖 Wave 1 核心运行与测试集：
  - 契约与校验：`jsonschema==4.26.0`
  - 几何与计算：`shapely==2.2.0`、`numpy==2.5.5`
  - 协议与网络客户端（仅白名单内网）：`requests==2.34.2`（补齐 `legacy_demo/requirements.txt` 漏列项）
  - 自动化测试：`pytest==9.2.0`
- **隔离虚拟环境**：项目本地 `.venv/` 已纳入 [`.gitignore`](../.gitignore)，不进入 Git 跟踪。

## 3. Wave 1 退出前待补齐的 C3 项（DSH 接入子阶段）

1. **DSH (Cordis) 锁定**：在 `src/dsh_adapter/` 接入阶段，将 `deepseek-ai/deepseek-harness` 锁定至明确 Git 提交哈希、留档 MIT 许可证并建立纯离线镜像包（npm/pnpm tarball 缓存清单）。
2. **三端多平台哈希补全**：在 Windows 办公端（`win_amd64`）与 `lab-gpu`（WSL2/Linux `manylinux`）补录同版本 wheel 的 SHA-256 哈希至 `requirements.lock.txt`，形成跨平台离线 wheelhouse。
3. **CAD/求解器原生包锁版**：按波次引入并锁定 `ezdxf`、`networkx`、`python-docx`、`cadquery-ocp`/`cadquery`，以及 `py-slvs`（注意：`py-slvs` 在 Python 3.13 可能需要锁定对应 conda-forge 构建或源码构建参数，接入 T3 时单独验证三端一致）。
