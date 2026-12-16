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

## 分级审批瘦身

- **日常任务**包括常规代码开发、测试、调试、普通文档整理、子项目迭代和踩坑日志追加。由 Codex 执行、Gemini 初审，双方自动闭环，不通知 Claude，不入待审队列。
- **闸口任务**仅限大项目或子项目的立项与顶层架构决策、核心治理条款改动（包括删除核心条款或改动 `AGENTS.md`、`00_全局控制台.md` 的顶层架构或协作审批机制）、里程碑最终验收及高风险不可逆操作。命中任一项即入队请 Claude 终审。高风险不可逆操作须在执行前完成终审并取得必要授权。
