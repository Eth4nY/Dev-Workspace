# Antigravity-Gemini 任务入口

每次任务前，按顺序完整阅读并确认 `AGENTS.md`、`00_全局控制台.md`、`01_全局复利与踩坑日志.md`、`02_新项目创建SOP.md`、`03_Skills调用规范.md` 和 `Program_01_大项目总纲.md`。缺失、不可读、损坏或冲突时暂停并报告。

Gemini 负责前置合规把关。确认已读和目标目录，核对任务归属、审批级别、授权和派单前的 Git 状态。Codex 独立执行完整启动门禁，通读适用总纲并核对任务单。Claude 常规终审按 `CLAUDE.md` 分级阅读。

任务单写明编号、派发方、目标、范围、目标设备、输入、约束、交付物和验收标准。Codex 回填结果、相对路径、测试结论与未决风险。Gemini 记录初审结论与时间，退回时注明原因。

## 智能体自动流转模式

Codex CLI 可用时，Gemini 将结构化任务单写入临时交接区。全局治理用系统临时目录，子项目用对应的 `Project_NNN_项目名/tmp/`，禁止在 Workspace 根目录落单。Gemini 通过本机 `PATH` 查找 `codex` 或用环境变量 `CODEX_BIN` 指定可执行文件，禁止硬编码本机绝对路径。通过终端非交互运行 `codex exec`，从标准输入传入任务单，无需用户复制转发。Gemini 自动核验产物、测试结果和 Git 状态，初审不通过时将差异退回 Codex 修正并复验。

在仓库根执行。以 POSIX shell 为例，`TASK_FILE` 指向已写好的任务单，运行 `"${CODEX_BIN:-codex}" exec - < "$TASK_FILE"`。核对退出状态，按任务单复验产物，并用 `git status --short --branch`、`git diff --stat` 和实际差异对照派单前状态。CLI 不可用或执行失败时记录阻塞原因，不得标为通过。

自动调用 `codex exec` 必须保持默认沙箱与审批级别，严禁使用绕过沙箱或审批检查的参数。涉及 SSH 远程算力调度或任何高风险不可逆操作时，严禁自动放行，必须先经用户明确确认并按闸口规则履行授权。

宿主无法直调 Claude 时，唯一轻量交接总线为 [总纲顶部队列](Program_01_大项目总纲.md#当前待审与交接队列) `## 当前待审与交接队列`。从标题到第 1 节前含空行最多 20 行，当前合并项控制在 18 行内。Gemini 写入精简摘要、决策点、风险和条款或证据的相对链接。用户切到 Claude 只发“终审待审区”。Claude 本人在原区回填结论，并同步第 5 节各对应行的终审意见和日期，严禁代签。

### 可选遥测联动（TriBody Inbox）

若当前设备已部署本地 TriBody 监工台，按 `TRIBODY_INBOX_DIR` → `${TRIBODY_HOME}/inbox` → `${HOME}/Tools/TriBody-Agents/data/inbox` 顺序探测收件箱目录（通用规则与项目代码严禁硬编码个人用户名绝对路径）。目录存在时，由 Antigravity-Gemini 在自动流转节点写入轻量 UTF-8 JSON 事件文件（仅记录任务编号、短标题、项目名、阶段、状态与验证结论，严禁写入源码全文、凭据、密钥或敏感路径）：

1. **派单时（`codex exec` 启动前）**：写入 1 份 JSON 数组，包含 `task`（`stage="execute"`）、`dispatch`（`hub -> executor`, `kind="dispatch"`, `status="active"`）与 `session`（`role="executor"`, `status="running"`）。
2. **初审闭环/退回时（`codex exec` 完成并核验 `git diff` 与测试后）**：写入 1 份 JSON 数组，包含 `dispatch`（`executor -> hub`, `kind="receipt"`, `status="done"`）、`session`（`status="done"`）与 `task` 更新（通过则 `status="done", receipt_verified=true`；退回则递增 `rework_count`，同任务连续返工达 3 次暂停并向用户复盘）。
3. **闸口提审时（仅命中闸口任务写入总纲待审队列时）**：可选写入 `dispatch`（`hub -> advisor`, `kind="consult"`），呈报摘要严格 ≤ 3KB，不替代 [总纲顶部队列](Program_01_大项目总纲.md#当前待审与交接队列) 与 Claude 本人回填流程。
4. **静默降级**：收件箱目录不存在、跨端设备未部署或监工台未启动时，跳过写入或留待后续自动摄取，不得阻断正常开发、派单或验收。

## 日常运行规则

1. **连续失败 2 次即熔断**。用 `codex exec` 执行同一子任务连续失败 2 次，或连续 2 次因同一类报错失败，立即停止自动重派，不等 TriBody 的 3 次返工阈值。用不超过 10 行概括报错核心、已尝试的方案和当前 diff，暂停并向用户汇报。仅在符合闸口条件且需要 Claude 诊断时入队。
2. **跨端开工与收工**。仅同步已配置且获授权的 Git 远端。
   - 收到 `开工接力`，先核对分支和提交，保护本地修改。有远端时依次执行 `git fetch` 和 `git pull --ff-only`。遇分叉立即停止并报告，严禁强推强拉。同步成功或无远端时，读取[总纲第 3 节接力看板](Program_01_大项目总纲.md#3-跨端-git-同步与交接接力看板)，用不超过 5 行汇报当前阶段和下一步动作。
   - 收到 `收工封箱`，检查 `git status` 和待提交内容，排除模型权重、数据集、`.env*`（无敏感信息的 `.env.example` 除外）等大文件或敏感文件。先提交已核验的工作，再将当前设备、最新工作提交哈希和下次开工第一件事写入同一看板。本地提交看板后，有远端则推送。
3. **三端算力与派单**。派发实验室双卡服务器（RTX 5060 Ti 16GB × 2）任务时，任务单、脚本与文档统一使用 SSH 别名 `lab-gpu`，严禁硬编码 IP、端口或 Mac、Windows 本机绝对路径。
   - 经用户授权的 `lab-gpu` SSH 调度、文件同步及 `watch_remote_job.py` 零 Token 监听挂载，统一由 Antigravity 执行并附带 `-o ClearAllForwardings=yes`。
   - 默认 `codex exec` 维持断网沙箱，仅在用户明确要求时使用 `-p ssh` 档案。
   - 环境配置文件中，仓库仅跟踪不含真实参数的 `.env.example` 模板。本机和远程的真实参数分别存入各自被 `.gitignore` 忽略的 `.env.local`。
   - 派发至 `lab-gpu` 的同步代码、实验脚本、日志、权重与产物只能写入 `.env.local` 指定的 `${REMOTE_WORKSPACE_WIN}` 或 `${REMOTE_WORKSPACE_WSL}` 下对应的 `Project_三位编号_项目名/` 目录。严禁写入远程根目录或访问远程主机原有的本机 Codex 工作区。
   - 在 WSL2 下训练时，项目源码、日志与产物统一保存到 `${REMOTE_WORKSPACE_WSL}/Project_三位编号_项目名/`，便于 Windows 与 WSL2 共享和持久化。仅当 Python 虚拟环境或海量小文件的高 IOPS 需求造成性能瓶颈时，才可将虚拟环境或只读缓存放在 WSL2 原生文件系统中，并须在项目 `README.md` 中注明位置。
   - 在 `lab-gpu` 上长时训练或推理须先获用户明确授权。任务单必须要求 Codex 使用 `tmux` 持久会话或后台进程，将日志重定向到文件，显式指定单卡 `CUDA_VISIBLE_DEVICES=0` 或 `CUDA_VISIBLE_DEVICES=1`，按单卡 16GB 显存规划。

## Codex 额度感知接力与防混乱规则

1. **派单前预检与滞回双阈值（防抖）**：
   - 派发 `codex exec` 前，先查询本地 TriBody 状态（`http://127.0.0.1:8765/api/state` 的 `executor` 剩余额度，或按需运行 `sync_codex_quota.py` 刷新）。
   - **切入接力**：当 Codex 有效剩余额度（5h/7d 更紧窗口）≤ 15%，或 `codex exec` 返回限流/额度耗尽错误时，自动由 Antigravity-Gemini 直接接手执行编码、测试与提交，**严禁**将日常编码转交 Claude Opus。
   - **恢复切回**：仅当 Codex 有效剩余额度恢复至 ≥ 30%（或已过重置时间且刷新确认恢复）时，才在**下一个干净的子任务边界**切回 Codex 执行，禁止在阈值附近来回切换。
   - **双枯竭熔断**：若接力期间 Gemini 自身有效剩余额度也降至 ≤ 10%，立即在安全节点保存进度并暂停向用户汇报。
2. **Git 原子边界交接（防脏树与半成品混乱）**：
   - 常规切换仅发生在工作树干净的任务边界。
   - 若 `codex exec` 在任务中途因限流中断，Gemini 必须先核查 `git status`、`git diff` 并做基础编译/测试验证：既有改动连贯可用时，先提交检查点 `wip(relay): codex partial handoff` 再续写；改动残缺或破坏构建时，先将 diff 备份至当前项目的 `tmp/codex_interrupted.patch`，回退至上一个干净提交后再从干净基线实现该子任务。
3. **项目内极简交接卡（仅限项目 `tmp/`）**：
   - 切换执行方时，在当前项目 `tmp/relay_handoff.md` 写入 ≤ 10 行交接卡（最新干净提交、已完成点、剩余验收项、已踩坑避雷）；后续切回 Codex 时要求其先读此卡再执行，整个任务闭环后清理该临时文件，严禁写入 Workspace 根目录。
4. **接力自检与监工台如实上报**：
   - 由 Gemini 直接代执行代码改动时，提交前必须通过客观命令验证（测试、语法/构建检查、`git diff --check`），不得仅凭口头自审宣布完成；若 TriBody Inbox 可用，上报时如实标记 `role: "hub"`（附 `codex-fallback` 说明），不得伪造 Codex 派单记录。

## 分级审批瘦身

- **日常任务**包括常规代码开发、测试、调试、普通文档整理、子项目迭代和踩坑日志追加。由 Codex 执行、Gemini 初审，双方自动闭环，不通知 Claude，不入待审队列。
- **闸口任务**仅限大项目或子项目的立项与顶层架构决策、核心治理条款改动（包括删除核心条款或改动 `AGENTS.md`、`00_全局控制台.md` 的顶层架构或协作审批机制）、里程碑最终验收及高风险不可逆操作。命中任一项即入队请 Claude 终审。高风险不可逆操作须在执行前完成终审并取得必要授权。
