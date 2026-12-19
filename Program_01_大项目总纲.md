# Program 01 大项目总纲

Antigravity-Gemini 维护本总纲。执行与审阅按 [工作区规则](AGENTS.md) 和 [全局控制台](00_全局控制台.md) 分工。

## 当前待审与交接队列

仅限闸口任务。请切到 Claude 发“终审待审区”，由 Claude 本人回填结论并同步[第 5 节](#5-任务派发与终审流水记录)。

- **待终审项（WAVE2 里程碑验收：2A + 2B + 2C）**：[WAVE2A](Project_001_AeroSheetMetal/docs/WAVE2A.md)（`79cfc27`）· [WAVE2B](Project_001_AeroSheetMetal/docs/WAVE2B.md)（`fc9f2e7`）· [WAVE2C](Project_001_AeroSheetMetal/docs/WAVE2C.md)（本提交）
- **交付摘要**：双试点件端到端闭环（TC4 支架 2D DXF + GH4169 带翻边筒体 3D STEP/OCCT HLR 半剖/NetworkX 图谱 7 工序）→ 排料 → 四级审计 → 真模板横屏 A4 Word 签发（0 残余占位符、拒签零落盘）；C4 收窄最小中台落独立子包 `src/aerosheet_platform/`（离线冻结模型管理 + 15 工具/2 Skill 注册表 + DSH `d87fa15ef2c7` 脱敏配置生成校验）；零新增 Wave 2C 依赖（共 27 离线哈希 wheel）。
- **验证与红线**：`.venv` 独立复跑 `pytest -v` **150 passed**（2A 60 → 2B 85 → 2C 150）；L1 11 工具 / 挂载平台 15 工具均过真实 MCP `stdio` 三端同源与 Schema 校验；AST 静态守卫确认 R1（L1 零反向引用平台/DSH）、R2–R8 全绿，未改 `AGENTS.md`/`00`/`legacy_demo/`，新增 `LOG-20261217-001` 入[复利日志](01_全局复利与踩坑日志.md#log-20261217-001工具原名与客户端公开名称)。
- **决策点与未决风险**：1) 审批 Wave 2 里程碑退出并放行阶段二/Wave 3；2) 确认当前边界（Node/Cordis 宿主运行、实机 GPU 推理与桌面 Word 跨端分页留待阶段二联调；展开毛料未计翻边展长与成形余量，图谱定额为合成验证数据）。
- **Claude 终审结论**：2026-12-17 **Wave 2 有条件通过（Claude）**。独立复跑 150 项通过，双件受控签发闸门验收。阶段一的“DSH 真机闭环”未实测，阶段一里程碑不完整关闭，缺项转为 Wave 3 入口门槛 W3-0。**有条件放行 Wave 3**：W3-0 闭环前只推进 D 项，不派重型算法，也不启用 `lab-gpu`。
  - 红线：R1/R2/R3/R4/R6/R7 合规，R5、R8 部分合规；C1–C4 确认闭环。C4 偏差：P4 会话回放与 A3 未交付。
  - D1（W3-0）：Node 26 + `d87fa15` 离线启动 DSH，加载生成配置，由本地冻结模型经 `stdio` 跑通试点工具链（含拒签），并实证模型改不了数值和审计状态。
  - D2（W3-0）：P4 追加式会话回放 MVP（脱敏）；A3 移入 Wave 3，由 Gemini 修订 §1.6。
  - D3（W3-0）：签发模板迁出 `legacy_demo/`，放入项目自有的登记模板目录，并消除登记表中“非生产签发”的矛盾。
  - D4（W3-0）：导出物加“合成验证数据·非生产签发”标识并逐项标注估算量；生产模式下含估算量的计划至少判为 `needs_review`。
  - D5：Windows 全量 `pytest` 加桌面版 Word 分页核验，须在首个子波退出前完成。D6（W3-0）：Wave 3 拆子波并写明退出门槛。
  - W3-0 由 Gemini 初审闭环即可；如需缩范围、改路线或发现 DSH 契约不一致，须入队。全文见[终审意见](Project_001_AeroSheetMetal/docs/WAVE2_终审意见.md)。

## 1. 大项目背景与总目标

### 1.1 项目背景与总目标

- **项目名称**：航空发动机钣金智能工艺设计与决策平台（中国航发沈阳黎明 × 哈尔滨工业大学）。
- **建设周期**：1 年（2027.01–2028.01），划分为阶段一（第 1–4 月）、阶段二（第 5–8 月）与阶段三（第 9–12 月）。
- **最终交付目标**：构建支持**纯内网离线私有部署**的航空发动机钣金智能工艺平台与可扩展生态，交付多智能体系统、通用解耦工程工具库、6 大钣金专业数据库与工艺知识图谱、标准横屏 A4 Word 工艺规程书模板库，以及全套源码与工程文档。
- **三大核心技术原则**：
  1. **冻结通用基座 + 确定性工程引擎 + 免微调经验复利**：全程不微调大模型基座权重；由开源通用大模型调度确定性几何/工艺/排料/审核引擎、知识图谱与四级规则审计引擎；工艺员审签意见沉淀为结构化规则、范例库与图谱关系，实现免微调持续复利（后续视预算再评估垂域基座）。
  2. **平台化底座（最高优先级）**：告别单机网页 Demo，正式采用官方开源版 **DeepSeek Harness (DSH)**（`deepseek-ai/deepseek-harness`，MIT 协议，TypeScript/Node.js + **Cordis**“一切皆插件、状态可逆”微内核）的 **Cordis + Python MCP 解耦架构**，通过薄适配层隔离上游演进，**不强绑定单一 DSH 分支**；对标百炼类平台理念，补齐**模型管理、知识加工、数据集加工、Skill/智能体编排发布**四大平台级工具。
  3. **高通用化、可跨场景迁移的工程工具设计**：所有工程与算法能力封装为独立 Python SDK + CLI + MCP/HTTP 工具，可脱离页面和 DSH 独立运行与跨场景迁移；优先基于 OpenCASCADE (OCCT)、CadQuery、SolveSpace/PlaneGCS、ezdxf 等开源确定性内核建设。

### 1.2 业务覆盖范围与首批收敛边界

- **6 类典型航发钣金构件**：筒体/环形件、盘形/锥形件、管路/导流件、支架/加强件、多孔冷却结构件、喷管调节片。
- **4 大合金体系**：钛合金（TC4/TC1/TA15）、镍基高温合金（GH4169/GH3030/GH536）、不锈钢（0Cr18Ni9/1Cr18Ni9Ti）、铝合金（2A12/5A06/6061）。
- **阶段一首批收敛边界**：优先打通 **1–2 类典型件（支架/加强件 + 筒体/环形件）** 的端到端工艺编制与四级规则审计闭环，阶段二再横向扩展至全部 6 类构件与 4 大合金体系。
- **数据合规与涉密红线**：Git 仓库**仅跟踪代码、结构化 Schema 与确认脱敏/合成样件**；任何疑似厂内原始图纸（含 `.dwg`、未核验脱敏样件）、运行导出产物、本地密钥配置（如 `.local_llm_config.json`）及模型权重严格本地或纯内网离线隔离，通过项目级 `.gitignore` 强制阻断入库。

### 1.3 基于 DSH Cordis 与 Python MCP 的四层解耦架构

鉴于 DSH 为 TypeScript/Node.js + Cordis 运行时，而几何建模、视觉识别、图谱推理与 Word 渲染为 Python/C++ 原生生态，采用严格分层解耦架构：

| 架构层级 | 核心定位与职责 | 技术形态与解耦边界 |
| --- | --- | --- |
| **L4 多智能体应用矩阵层** | 面向工艺业务的智能体组合与协同编排 | 基于 DSH `cordis.yml` Profile + Skill 声明式编排，消费 L1/L2 结构化结果 |
| **L3 DSH 平台底座与四大中台插件层** | 对标百炼的平台治理、运行时承载与离线发布壳 | DSH (Cordis) 薄适配层 + 4 大中台 Cordis 插件（严格区分运行时 Plugin 与工艺 Skill） |
| **L2 领域知识、数据与模板资产层** | 6 大专业数据库、知识图谱、Word 模板与审签经验库 | 纯离线结构化存储（SQLite/PostgreSQL）+ NetworkX 图谱 + `.docx` 模板 + 免微调经验库 |
| **L1 通用确定性工程工具库层** | 10 大类跨场景可迁移的工程/几何/视觉/审核工具 | 独立 Python SDK + CLI + MCP/HTTP Server，统一版本化 JSON Schema I/O |

#### L4 多智能体矩阵与审计现状映射

- **A1 工艺编制智能体（已有需重构）**：串联多源输入解析 → 工序规划 → 排料/成形图/简化画法/模具 → 标准规程书导出；现有 Demo 仅为固定串行脚本，需重构为可独立调用的工具链与人工复核节点。
- **A2 工艺文档审查与四级规则审计智能体（已有需重构）**：与编制智能体解耦，执行材料、工艺参数、几何一致性与标准规范四级硬规则拦截并复查最终成文，阻断未通过签发。
- **A3 工艺知识问答与数据统计分析智能体（已有需重构）**：面向 6 大专业库与知识图谱的可溯源问答、跨库聚合统计与工艺对比。
- **A4 预算与成本估算智能体（完全缺口，阶段二落地）**：接入版本化费率，联动排料利用率、工时定额、材料单价与工装/模具摊销输出成本明细。
- **A5 仿真联动智能体（完全缺口，当前低优先级）**：面向变形/热成形仿真及厂内既有仿真器对接；**阶段一仅定义异步提交/查询/取消/超时/幂等键的标准 MCP 契约并用模拟任务验约，不阻塞主干推进**。

#### L3 DSH 四大平台中台插件与审计现状映射

四类 Cordis 插件本体当前均待从零搭建，业务功能按审计基线分级承接：

1. **P1 模型管理插件（已有需重构）**：纳管纯内网 OpenAI 兼容本地推理服务（vLLM / Ollama），支持多冻结基座目录、单卡显存路由、凭据隔离、健康巡检与评测挂载（替代 Demo 单套明文配置与默认加载行为）。
2. **P2 知识加工插件（已有需重构）**：管理 6 大专业库入库清洗、工艺标准解析、NetworkX 图谱构建/版本比对与审签经验免微调回流审批。
3. **P3 数据集加工插件（完全缺口）**：管理脱敏审批登记、光栅图 OBB/OCR 标注清洗、黄金样本集、工具回归集与阶段三盲测隔离。
4. **P4 Skill 与智能体编排发布插件（已有需重构）**：提供 Skill 目录、MCP 工具注册表、Profile 编排、版本回退及基于 DSH Append-only Session Log 的全链路审计回放。

#### L1 十大通用工程工具箱与审计现状映射

| 类别 | 工程工具能力与核心技术栈 | 审计基线状态 | 目标阶段 |
| --- | --- | --- | --- |
| T1 多源输入解析 | `ezdxf`/`OCCT` 2D/3D 矢量解析 + `YOLOv11-OBB`/VLM/超分 + `Drawing-Recode` 光栅重建 | 已有需重构（光栅链完全缺口） | 阶段一重构矢量 → 阶段二补光栅 |
| T2 特征检测与几何算量 | 边角/孔槽检测；包络、全表面积、体积、净重、割长确定性算量 | 已有需重构（3D 仅为网格估算） | 阶段一核心 |
| T3 多级自动尺寸标注 | 外接矩形、`SolveSpace`/`PlaneGCS` 全约束 `DoF=0`、沿型面轮廓、校修放大 | 已有需重构（缺型面/PlaneGCS） | 阶段二核心 |
| T4 毛料排布优化 | 多策略矩形实形、扇环 `0°/180°` 互锁、任意形状排样 | 已有需重构（存零割缝漏判） | 阶段一核心 → 阶段二扩展 |
| T5 成形图生成 | `OCCT HLR` 半剖/侧视投影、多道次逆向成形反推与特征逆序抑制、无 3D 重建 | 完全缺口（仅示意图原型） | 阶段二核心 |
| T6 立体件简化画法引擎 | 遵循 GB/T 16675 的本步高亮、阵列省略、2:1 局部放大 | 完全缺口 | 阶段二核心 |
| T7 压弯模具参数化生成 | `CadQuery`/`OCCT` 回弹过弯补偿 + `1.1δ` 偏置 + 模架装配 | 完全缺口 | 阶段二核心 |
| T8 量具定额与四级审计 | 量具/定额确定性规则推理 + 四级硬规则拦截与闭环自修复 | 已有需重构（存在 P0 假通过） | 阶段一优先修复 → 阶段二完备 |
| T9 知识图谱与 6 大库 | `NetworkX` 图谱 + 零件/材料/历史工艺/设备工装/质量缺陷/标准试验 6 大离线库 | 已有需重构（无持久化 6 库） | 阶段一建库构图 → 阶段二扩充 |
| T10 工艺规程书模板导出 | 标准横屏 A4 Word（`.docx`）自动灌数与排版导出 | 已有需重构（未真绑定 57 键模板） | 阶段一真绑定初版 → 阶段二对齐黎明 |

### 1.4 现有 legacy_demo 资产审计结论与迁移策略

Codex 已对只读基线 `Project_001_AeroSheetMetal/legacy_demo/` 完成代码级深度审计（详见 [legacy_demo_audit.md](Project_001_AeroSheetMetal/docs/legacy_demo_audit.md)）：

- **资产实证**：现有 Demo 为 Flask 单体原型（`app.py` + `engine/` 7 个业务模块），对照 19 项整项目标为 **0 项已有可用、13 项已有需重构、6 项完全缺口**；`requirements.txt` 13 项全部未锁版且漏列 `requests` 与 `py-slvs`，缺失完整 OCCT/CadQuery/PlaneGCS/YOLOv11-OBB/MCP/Cordis 链；`samples/` 与 `samples_dwg/` 共 12 个文件（6 个合成候选、1 个清单、4 个 DWG 与 1 个 BAK 待人工确认脱敏，已全部由 `.gitignore` 隔离）。
- **必须优先清零的 P0 阻断缺陷（严禁带病迁移）**：
  1. **审计假通过与签发失控**：旧编排对跨度 > 150 mm 主动注入小卡尺故障且二次审核后无条件写成功日志，合成复现跨度 1001 mm 复验失败仍标“通过”且未阻断 Word 导出；无卡尺或先热成形后涂覆亦可漏判通过。
  2. **排料碰撞边界与几何口径混用**：割缝 ≤ 0.15 mm 时存在交叠漏判；3D 展开与配图合并存在口径混用；未知材料静默回退 TC4 / 密度 4.43。
  3. **Word 模板未真绑定**：`templates/` 下标准横屏 A4 模板含 57 种占位键，但现导出器仍通过代码新建空白 `Document()`，且图片锚点、主材表与动态分页均不一致。
  4. **跨平台与安全隐患**：`启动Demo.bat` 与 DWG 转换器依赖 Windows 固定路径、Matplotlib/Word 字体偏 Windows、`.local_llm_config.json` 含凭据（已纳入 `.gitignore` 隔离）。
- **四级迁移解耦原则（`legacy_demo/` 保持只读，新实现全部落在 `src/`）**：
  - **直接抽离纯函数**：厚度正则/标注避让、轮廓清理/拟圆/孔阵列/分层、矩形条带候选等无副作用函数直接抽入 `src/` 并补单测；
  - **保留算法、重构入口**：2D 解析、`py-slvs` 全约束求解、实形互锁排料解耦文件与渲染副作用，补齐独立碰撞终检、单位/估算标注与统一 JSON Schema；
  - **规则数据化重构**：抽离版本化 6 大库 Schema 与离线存储，消除硬编码与故障注入，重写四级真审计与阻断签发；
  - **彻底重写平台与模板绑定**：废弃 Flask 全局 `RUN_CACHE` 与文本模拟工具循环，改由 DSH Cordis 适配层 + 真模板引擎承接。

### 1.5 官方三阶段里程碑与验收标准

| 阶段与周期 | 核心交付目标 | 关键验收门槛 |
| --- | --- | --- |
| **阶段一（2027.01–2027.04，第 1–4 月）** | 限定范围工具开发与平台原型验证：清零 Demo P0 缺陷；锁定 DSH Cordis 适配底座与四大中台 MVP 骨架；交付支架/加强件 + 筒体/环形件脱敏闭环；建成 6 大库 Schema/初版数据、NetworkX 初版图谱及解析/算量/排料/真审计/真模板初版工具；预留仿真联动异步契约 | 1–2 类脱敏典型件端到端跑通；L1 工具脱离 DSH 通过 CLI 与 MCP 同输入同输出单测；审计失败强制阻断导出；DSH 离线挂载本地模型与 Python MCP 闭环可用 |
| **阶段二（2027.05–2027.08，第 5–8 月）** | 全流程工程工具补齐与多基座压测：覆盖全部 6 类构件 × 4 大合金体系；补齐光栅解析链（调度 `lab-gpu`）、多级标注、`OCCT HLR` 成形图、GB/T 16675 简化画法、`CadQuery` 压弯模具与预算成本智能体；对齐黎明正式横屏 A4 Word 模板；完善四大中台并完成多冻结基座对比压测 | 10 大类工具与核心/预算智能体全链贯通；跨端 Word 真模板导出与分页校验通过；多基座冻结权重对比压测报告完成；四级审计拦截修复达标 |
| **阶段三（2027.09–2028.01，第 9–12 月）** | 盲测调优、经验复利与纯内网私有部署验收：跨类未知件盲测调优；打通工艺员审签经验免微调沉淀与回流验证；交付纯内网零外网离线部署包、全套源码与验收文档 | 盲测指标与审计拦截率达标；审签经验免微调回流可验证生效；纯内网离线环境一键复现部署并通过最终验收 |

### 1.6 围绕 Project_001_AeroSheetMetal 的模块推进路线

当前已按 SOP 建立主工程目录 `Project_001_AeroSheetMetal/`（`legacy_demo/` 严格只读，新增实现统一落于 `src/`、`data/`、`tests/`）。待 Claude 终审放行后分 4 波推进（若阶段二出现独立高耦合评测或仿真子系统，再按 SOP 评估是否另建 `Project_002`）：

| 推进波次 | 对应周期 | 核心交付模块（均落于 `Project_001_AeroSheetMetal/`） | 边界与退出门槛 |
| --- | --- | --- | --- |
| **Wave 1：契约、P0 清零与 DSH 底座** | M1（阶段一首期） | `src/contracts/`（版本化 JSON Schema/CLI/MCP 与仿真异步预留契约）、锁小版本 Python/Node 与含哈希依赖锁文件、C2 五大 P0 红绿回归用例与 L1 确定性核心/签发门禁、`src/dsh_adapter/`（DSH 锁提交哈希离线镜像 + 探针 MCP 闭环） | C2/C3 退出门槛全绿：五大 P0 先红后绿、CLI/MCP 同输入同输出、DSH 缺席时 L1 全绿；不提前开发重型模具/视觉算法 |
| **Wave 2：阶段一核心工具与双类件闭环（按 C4 收窄）** | M2–M4（阶段一主力） | `src/tools/`（T1 矢量解析、T2 确定性算量、T4 实形互锁排料、T8 四级真审计与阻断签发、T10 真模板 Word 初版）、`src/knowledge/`（P2 仅做 6 库 Schema 入库校验 + NetworkX 初版图谱）、`src/dsh_plugins/`（中台收敛为 **P1 模型目录/路由 MVP + P4 工具注册/会话回放 MVP**，**P3 仅做样件来源与脱敏登记**）与 A1/A2 核心编排（**A3 工艺知识问答与统计智能体按 D2 正式移入 Wave 3 W3-1**） | 支架/加强件 + 筒体/环形件脱敏合成件端到端闭环；CLI/MCP 双模式回归测试全绿；零 P0 漏判；完整中台功能与 A3 留待 Wave 3 |
| **Wave 3：阶段二全工具链、完整中台与多基座压测（分 W3-0 至 W3-4 子波）** | M5–M8（阶段二） | 详见 [WAVE3_PLAN.md](Project_001_AeroSheetMetal/docs/WAVE3_PLAN.md)：**W3-0**（D1–D4/D6 入口门槛）→ **W3-1**（翻边展长/余量 + **A3 问答统计** + **D5 Windows/Word 跨端核验**）→ **W3-2**（T3/T5/T6/T7 几何链与 6 类 × 4 合金全覆盖）→ **W3-3**（T1 光栅与 `lab-gpu` 多冻结基座压测）→ **W3-4**（完整 P1–P4 中台 + A4 预算 + 黎明正式模板对齐） | W3-0 全闭环后按子波退出门槛推进；D5 须在 W3-1 退出前闭环；覆盖 6 类构件 × 4 大合金体系与多基座压测报告 |
| **Wave 4：盲测、经验回流与纯内网交付** | M9–M12（阶段三） | 盲测基准与调优、审签经验免微调回流闭环、纯内网离线一键部署打包脚本、全套工程与运维文档 | 零外网离线部署验收通过 |

## 2. 三机硬件算力架构

| 设备 | 配置 | 用途与算力边界 |
| --- | --- | --- |
| MacBook | macOS，M4，16GB 统一内存 | 本地主控、架构设计、DSH (Cordis) 集成、轻量 CAD/Python 开发与日常编排 |
| 自用 Windows 办公端 | RTX 5060 Ti 8GB | 协同办公、开发、Word 模板核验与轻量单卡验证 |
| 实验室远程节点（`lab-gpu`） | RTX 5060 Ti 16GB × 2 | 按单卡 16GB 显存规划，承担重视觉（`YOLOv11-OBB`/超分）、VLM、本地开源冻结基座推理与批量回归测试；按授权经 SSH（统一别名 `lab-gpu`）调度，远端代码与产物严格写入 `.env.local` 指定的 `${REMOTE_WORKSPACE_WIN}` 或 `${REMOTE_WORKSPACE_WSL}` 对应子项目目录 |
| 实验室大卡集群（阶段二/三扩展） | 后续按需接入 | 承担大规模多基座对比评测与盲测压测（接入前另行履行授权与本地环境配置） |

## 3. 跨端 Git 同步与交接接力看板

| 当前设备 | 分支 | 最新提交 | 同步状态 | 下一步待办 |
| --- | --- | --- | --- | --- |
| MacBook M4 | main | `e44e3e4` → 本次提交 `docs(w3-1)`（W3-1 Mac 侧闭环：精密展开/余量、`compact` 排料压缩 `99.59%`、A3 知识问答统计与 Skill、14 L1 / 20 全工具 / 3 Skill / 244 passed + D5 交接包） | 本地领先 `origin/main`（待按需推送同步至 Windows 办公机） | 切至个人 Windows 办公机按 [D5_WINDOWS_CHECKLIST.md](Project_001_AeroSheetMetal/docs/D5_WINDOWS_CHECKLIST.md) 完成全量 `pytest` 与桌面 MS Word 逐页核验，正式结项 W3-1 后再确认启动 W3-2 |

交接前运行 `git status --short --branch` 和 `git log -1 --oneline`。交接消息附实际提交短哈希、验证结果和待办。看板记录所交付的工作提交。

配置并获准使用远端后，交出端推送已核验的提交。接收端先保护本地修改，再用 `git fetch` 和 `git pull --ff-only` 更新跟踪分支，核对提交后接手。出现分叉时先协调差异，禁止强制覆盖。环境、密钥和模型权重另行配置。

## 4. 子项目索引表

按 [建项 SOP](02_新项目创建SOP.md) 建项后登记，归档时保留编号。

| 编号 | 项目名及相对路径 | 目标 | 执行人 | 状态 | 验收依据 |
| --- | --- | --- | --- | --- | --- |
| Project_001 | [Project_001_AeroSheetMetal](Project_001_AeroSheetMetal/README.md) | 航空发动机钣金智能工艺平台主工程（DSH Cordis + Python MCP 架构、10 大通用工具库、6 大库图谱与规程书导出） | Codex / Antigravity-Gemini | **W3-1 Mac 侧闭环，待 Windows D5 结项**（20 工具 / 3 Skill / 244 passed；D5 通过前不启动 W3-2） | [D5 验收清单](Project_001_AeroSheetMetal/docs/D5_WINDOWS_CHECKLIST.md) · [WAVE3_PLAN](Project_001_AeroSheetMetal/docs/WAVE3_PLAN.md) · [D1 实机报告](Project_001_AeroSheetMetal/docs/D1_DSH_VERIFICATION.md) |

## 5. 任务派发与终审流水记录

任务单包含编号、派发方、目标与边界、设备、输入、约束、交付物和验收标准。执行人回填测试结果和证据链接。Gemini 记录初审结论与时间。日常任务不入队，终审列填“不适用”。仅闸口任务进入顶部队列，Gemini 写入摘要、决策点、风险与证据链接。Claude 本人回填队列并同步各对应行的终审意见与日期，严禁代签。

| 日期 / 编号 | 派发 → 执行 | 任务与验收依据 | Gemini 初审 | Claude 终审 |
| --- | --- | --- | --- | --- |
| 2026-12-15 / GOV-001 | 用户 → Codex | 工作区迁移和治理基线，核对只读备份、两条历史、十个跟踪文件与干净工作树 | 2026-12-15 通过（Gemini） | 2026-12-16 有条件通过（Claude，4 项条件已随 GOV-004 落实） |
| 2026-12-15 / GOV-002 | Antigravity-Gemini → Codex | [自动流转与分级审批](#当前待审与交接队列)。队列 15 行，2 条历史日志未变，根目录符合白名单，无新增本机路径，UTF-8/LF 与 `git diff --check` 通过，Codex CLI 自动闭环已跑通 | 2026-12-15 通过（Gemini） | 2026-12-16 有条件通过（Claude，4 项条件已随 GOV-004 落实） |
| 2026-12-15 / GOV-003 | 用户 → Codex | Mac 全局技能迁移与[验收](03_Skills调用规范.md#8-antigravity-全局技能验收)。保留 Codex 原库，CLI 核实 59 个独立入口，1,775 条索引通过，4 个长正文已标记。 | 2026-12-16 通过（Gemini，含 01 复验修订核对） | 不适用 |
| 2026-12-16 / GOV-004 | Antigravity-Gemini → Codex | 落实 Claude 4 项终审条件，固化[派单安全红线](GEMINI.md#智能体自动流转模式)、更新终审标记并清空待审队列、规范仓库本地 Git 作者邮箱、合并提交 GOV-003 [复验修订](01_全局复利与踩坑日志.md#log-20261215-001跨宿主技能发现与源码隔离)。含 `GEMINI.md` 的 TriBody Inbox 可选遥测联动（`6b4c7bc`）。 | 2026-12-16 通过（Gemini） | 不适用 |
| 2026-12-16 / PROG-001 | 用户 → Antigravity-Gemini | 基于真实审计定稿[大项目立项与顶层架构蓝图](#1-大项目背景与总目标)并入[待审队列](#当前待审与交接队列)。未改 `AGENTS.md`/`00`；队列 ≤20 行，无硬编码绝对路径，UTF-8/LF 与 `git diff --check` 通过。 | 2026-12-16 通过（Gemini，待终审） | 2026-12-16 有条件通过（Claude，C1–C4，放行 Wave 1，[终审意见](Project_001_AeroSheetMetal/docs/PROG-001-002_终审意见.md)） |
| 2026-12-16 / PROG-002 | Antigravity-Gemini → Codex | 建项归档 [Project_001_AeroSheetMetal](Project_001_AeroSheetMetal/README.md)（只读基线 + `.gitignore` 屏蔽样件/产物/`.dwg`/`.local_llm_config.json`）并完成 [legacy_demo_audit.md](Project_001_AeroSheetMetal/docs/legacy_demo_audit.md) 深度只读审计（19 项差距表、P0 审核假通过复现、57 键 Word 模板核对、12 样例脱敏初筛）。 | 2026-12-16 通过（Gemini，随 PROG-001 合并送审） | 2026-12-16 有条件通过（Claude，3 份 DOCX 模板误入库须按 C1 处置） |
| 2026-12-16 / PROG-003 | 用户 → Antigravity-Gemini | 归档[终审意见](Project_001_AeroSheetMetal/docs/PROG-001-002_终审意见.md)并闭环 C1/C4：建立[资产来源与脱敏登记表](Project_001_AeroSheetMetal/docs/asset_provenance_registry.md)留档 3 份经用户确认的自制合成 DOCX 模板并更正队列口径；按 C4 收窄 §1.6 Wave 2 中台范围；未配置远端，`git diff --check` 通过。 | 2026-12-16 通过（Gemini，C1/C4 闭环） | 不适用 |
| 2026-12-16 / WAVE1-C2 | Antigravity-Gemini → Antigravity-Gemini（`codex-fallback`） | Wave 1 隔离环境与 C2 五大 P0 红绿 TDD：锁定 Python `3.13.12`/Node `26.14.0` 与 17 项哈希锁文件（[toolchain_lock_baseline.md](Project_001_AeroSheetMetal/docs/toolchain_lock_baseline.md)）；`codex exec` 触发 5h 额度上限后由 Gemini 接力完成 `src/aerosheet/` 确定性核心、四态签发哈希门禁、MCP/CLI 同函数复用与 `tests/test_p0_regressions.py`（Red 10 failed/1 passed → Green 11 passed），R1–R8 静态守卫通过。 | 2026-12-16 通过（Gemini 客观 `pytest` 验收） | 不适用 |
| 2026-12-16 / WAVE1B-C3 | Antigravity-Gemini → Codex | 彻底闭环 C3：Gemini 锁定 DSH `d87fa15ef2c744cab21b4684eb7bd3d882c36a39`（MIT）并落盘离线镜像与 17 个 wheel 缓存（`offline_mirrors/` 严格忽略，见[dsh_offline_lock.md](Project_001_AeroSheetMetal/docs/dsh_offline_lock.md)）；Codex 纯离线实现零依赖 JSON-RPC 2.0 `stdio` MCP 服务端（`src/aerosheet/mcp_server.py`）、脱敏 DSH 接入模板与 `tests/test_mcp_c3_parity.py`，无 DSH 环境下全量 `pytest` **33 passed**，三端同源与 R1–R8 守卫通过。 | 2026-12-16 通过（Gemini 独立复跑 `.venv` `pytest` 33 passed） | 不适用 |
| 2026-12-16 / WAVE2A | Antigravity-Gemini → Codex | C4 最小 6 库基座 + 支架件 2D DXF 端到端受控 Word 签发闭环：新增锁版依赖 `ezdxf==1.4.5`、`python-docx==1.2.0`、`pillow==13.0.0`（共 24 个离线哈希轮子）；实现 `knowledge_db.py`、`sample_registry.py`、`dxf_parser.py`、`docx_exporter.py` 并升级 `nesting.py`，累计 8 个三端同源 MCP 工具；合成 TC4 支架（160×86×1.5 mm）单板排 30 件（外框 82.56%/净材 77.10%）、审计 `pass`、真模板导出 4 工序卡/5 简图/0 残余占位符，拒签零落盘；全量 `pytest` **60 passed**（见 [WAVE2A.md](Project_001_AeroSheetMetal/docs/WAVE2A.md)）。 | 2026-12-16 通过（Gemini 独立复跑 `.venv` `pytest` 60 passed） | 不适用 |
| 2026-12-17 / WAVE2B | Antigravity-Gemini → Codex | 第 2 类试点件（筒体/环形件）3D STEP + OCCT HLR 隐线半剖 + NetworkX 工艺知识图谱闭环：新增锁版依赖 `cadquery-ocp==7.8.1.1.post1`（仅 1 传递依赖 `cadquery_vtk==9.3.1`）与 `networkx==3.7`（累计 27 个离线哈希轮子）；实现 `step_parser.py`、`hlr_projection.py`、`process_kg.py` 并升级 `docx_exporter.py` 与 `mcp_server.py`（隔离原生 OCCT stdout 诊断），累计 11 个三端同源 MCP 工具；合成 GH4169 带翻边筒体（Φ176/Φ160/Φ156×140 mm，δ=2.0 mm，净重 1214.81 g，展开 496.37×140 mm）HLR 7 可见/9 隐藏/14 剖面边，图谱 47 节点激活 34 节点生成 7 道工序，1250×1000 mm 单板排 14 件（净利用率 77.83%）、审计 `pass`、真模板导出 7 工序卡/8 嵌入 PNG/0 残余占位符，超量程/未知材料/篡改拒签零落盘；全量 `pytest` **85 passed**（见 [WAVE2B.md](Project_001_AeroSheetMetal/docs/WAVE2B.md)）。 | 2026-12-17 通过（Gemini 独立复跑 `.venv` `pytest` 85 passed + CLI 预览导出复验） | 不适用 |
| 2026-12-17 / WAVE2C | Antigravity-Gemini → Codex | Wave 2 收官（C4 最小中台 + DSH `d87fa15ef2c7` 离线契约实测 + Wave 2 里程碑入队）：零新增外部依赖（维持 27 离线哈希轮子）；`src/aerosheet/` 仅加通用插件钩子保持零反向依赖；新增 `src/aerosheet_platform/`（5 模块）、2 份试点件标准 Skill 与 4 个三端同源平台工具（累计默认 11 L1 / 挂载 15 MCP 工具）；覆盖离线冻结模型目录/路由/R7 拦截/R2 防改写、15 工具与仿真异步契约登记、DSH 脱敏配置包生成与校验及真实 MCP `stdio` 子进程联调；追加 [LOG-20261217-001](01_全局复利与踩坑日志.md#log-20261217-001工具原名与客户端公开名称)；全量 `pytest` **150 passed**（见 [WAVE2C.md](Project_001_AeroSheetMetal/docs/WAVE2C.md)）。 | 2026-12-17 通过（Gemini 独立复跑 `.venv` `pytest` 150 passed，随 Wave 2A/2B 合并入队终审） | 2026-12-17 有条件通过（Claude，Wave 2 里程碑含 2A/2B；有条件放行 Wave 3，W3-0 须闭环 D1–D4、D6，[终审意见](Project_001_AeroSheetMetal/docs/WAVE2_终审意见.md)） |
| 2026-12-19 / W3-0A | Antigravity-Gemini → Codex | 闭环 Wave 3 入口门槛 D2/D3/D4/D6（零新增依赖）：D3 迁出签发模板至自有 `templates/`（SHA-256 校验，运行时彻底隔离 `legacy_demo/`）并更新[资产登记表](Project_001_AeroSheetMetal/docs/asset_provenance_registry.md)；D4 落盘封面/页眉/核心属性「合成验证数据·非生产签发」标识与估算量逐项标注，显式 `synthetic`/`production` 双模式且生产模式含估算或合成源至少判 `needs_review` 零落盘；D2 在平台层新增 `session_replay.py` 追加式防篡改脱敏回放（`record_session_event`/`replay_session`，累计 11 L1 + 6 平台 = 17 三端同源工具）并登记 A3 移入 W3-1；D6 交付 [WAVE3_PLAN.md](Project_001_AeroSheetMetal/docs/WAVE3_PLAN.md)（含防跑偏核查与 W3-0 至 W3-4 拆解及 D5 落点）；追加 [LOG-20261219-001](01_全局复利与踩坑日志.md#log-20261219-001脱敏匹配与标识符边界)；全量 `pytest` **180 passed**；同步完成 D1/D5 只读探测。 | 2026-12-19 通过（Gemini 独立复跑 `.venv` `pytest` 180 passed，按 Claude 放权闭环 D2/D3/D4/D6，待用户拍板 D1） | 不适用（Claude 放权由 Gemini 初审闭环） |
| 2026-12-19 / W3-0B-D1 | Antigravity-Gemini → Hub + Codex（D1-FIX） | 闭环 D1 真机宿主验证与 **W3-0 入口门槛正式收官**：Mac 安装 `pnpm@11.28.5` 并在 `offline_mirrors/` 离线缓存与构建锁版 DSH `d87fa15ef2c7`（`apps/cli/lib/bin.js`）；修正 2 处轻微配置偏差（Cordis 既有节点顶层覆写 + 离线 `apiKeyEnv` 契约，追加 [LOG-20261219-002](01_全局复利与踩坑日志.md#log-20261219-002基座节点覆写与离线路由凭据引用)）；直接加载 `export_dsh_offline_bundle` 补丁经临时隧道调用 `lab-gpu` 现成 Ollama `qwen3.8:27b` 跑通 6 步试点放行链（`pilot_pass.docx` 含非生产水印/估算标注/0 残余占位符）、`production` 阻断、伪造 `pass` 强导拒签（`-32001`、零落盘）与未知材料/超量程拦截，完成 P4 追加回放校验并关闭隧道释放端口；全量 `pytest` **189 passed**（见 [D1_DSH_VERIFICATION.md](Project_001_AeroSheetMetal/docs/D1_DSH_VERIFICATION.md)）；D5 明确挂钩 W3-1 退出前。 | 2026-12-19 通过（Gemini 独立实机复验 + 全量 `.venv` `pytest` 189 passed，W3-0 正式闭环） | 不适用（Claude 放权由 Gemini 初审闭环） |
| 2026-12-19 / W3-1A | Antigravity-Gemini → Codex | W3-1 第一阶段（Mac 纯离线实现与 D5 验收交接包，零新增依赖，`e44e3e4`）：新增 `blank_allowance.py` 精密中性层/翻边展长与焊缝成形余量计算（缺依据保持 `is_estimated=True` 及 `production` 拦截）；`nesting.py` 新增向后兼容 `response_mode="compact"` 摘要+内容寻址哈希引用（30 件 6 圆孔压缩率 `99.59%`，`1,376,606 B → 5,627 B`，全链直通且损坏/篡改 fail closed）；新增 L1 `knowledge_query.py`（`query_process_knowledge` / `summarize_knowledge_stats` 面向 6 库+图谱可溯源检索与统计，未知返回 `unknown`）及 `skill_a3_knowledge_qa_analytics/SKILL.md`，累计 **14 L1 / 20 全工具 / 3 Skill**；追加 [LOG-20261219-003](01_全局复利与踩坑日志.md#log-20261219-003图谱分组与跨进程字节一致性)；导出双试点件 `.docx` 至 `tmp/d5_preview/` 并交付 [D5_WINDOWS_CHECKLIST.md](Project_001_AeroSheetMetal/docs/D5_WINDOWS_CHECKLIST.md)；全量 `pytest` **244 passed**（+55 回归，R1–R8 全绿）。 | 2026-12-19 通过（Gemini 独立复跑 `.venv` `pytest` 244 passed + 双试点件 `.docx` 复验，待个人 Windows 端完成 D5 后结项 W3-1） | 不适用（常规子波推进，不惊动 Claude） |

> 2026-12-15 变更说明｜迁移至 Workspace，引入三角色协作、双向修订、总纲接力与跨端目录白名单，详见总纲 GOV-001，已由 Antigravity-Claude 终审（2026-12-16 有条件通过，4 项条件已随 GOV-004 落实）。

> 2026-12-15 变更说明｜GOV-002 引入自动派单与验收、Claude 分级阅读、文件总线和分级审批，清理日志占位文案，已由 Antigravity-Claude 终审（2026-12-16 有条件通过，4 项条件已随 GOV-004 落实）。
