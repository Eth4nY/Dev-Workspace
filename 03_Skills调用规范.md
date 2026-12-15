# 03 Skills 调用规范与安装清单

治理更新于 2026-12-15。第 3 至 7 节保留 Codex 在 2026-10-31 的 Mac 审计快照。Antigravity 的安装范围与实测结果见[第 8 节](#8-antigravity-全局技能验收)。

## 1. 存放位置与适用范围

本规范适用于 macOS 和 Windows。Antigravity 派单时写明目标设备、技能名和所需依赖。Codex 在执行端核实入口、工具、服务和凭据是否可用。只加载所选技能和必要引用，大型合集按目录进入对应子流程。

### Mac 本地信息，供 Antigravity 派单参考

- Codex 本地技能目录为 `~/.codex/skills/`。此路径仅供本机查找，禁止写入项目代码或作为跨端默认值。
- 以下路径均相对于 Mac 用户主目录。`.agents/skills/` 链接到同一实体目录，跨工作区调用提示位于 `.codex/AGENTS.md`。
- `.codex/skill-library/` 下的 `sources/` 保存大型仓库源码、许可证和来源审计，不批量注册子技能。`install-manifest.json` 记录新增入口，`validation.json` 汇总验证。
- 旧技能在修改或改名前完整备份于该库的 `backups/2026-10-31/`。全局技能治理不创建子项目。
- Windows 办公端与远程节点依据各自宿主配置发现技能。Git 同步工作区不会安装本机技能、复制凭据或开通服务。

### Codex 与 Antigravity 双份隔离维护

- Antigravity App 与 CLI 共用全局技能目录 `~/.gemini/config/skills/`，独立源码库位于 `~/.gemini/config/skill-library/sources/`。合集通过各自的 `catalog.json` 按需读取源码。备份和审计放在同级 `skill-library/` 内，避免参与技能发现。
- 两端各自保存实体文件，分别升级、备份、验证和回滚。跨端迁移时先核对目标端自定义内容，备份后再复制。检查脚本默认路径、环境变量、目录链接及索引目标，禁止跨端软链接、硬链接和自动覆盖。保留 Codex 原有的 `~/.agents/skills/` 发现链接，不用它作为 Antigravity 的安装目标。
- Antigravity 默认只扫描一层。本机 `~/.gemini/config/skills.json` 额外扫描 `~/.gemini/config/skills/.system/`，并在顶层 `exclude` 排除旧版 `hatch-pet`。共享目录仍可能提供其他独有技能，更新后须核对实际来源。详见 [Antigravity 发现清单](https://antigravity.google/docs/customization-discovery/)。

## 2. 默认调用规则

Codex 与 Antigravity-Gemini 每次任务前须依次通读并确认 `AGENTS.md`、`00_全局控制台.md`、`01_全局复利与踩坑日志.md`、`02_新项目创建SOP.md` 和本文件，即使无需额外技能也不得跳过。Antigravity-Gemini 每次还须通读并确认 `Program_01_大项目总纲.md`，负责前置合规把关。Codex 须通读并确认适用总纲，接单时核对任务单。

Antigravity-Claude 常规终审只读 `CLAUDE.md`、`Program_01_大项目总纲.md` 顶部的 `## 当前待审与交接队列` 和队列显式链接的受影响条款与证据。免于通读 `01`、`02`、`03` 及冗长中间日志。仅在对应专项终审、全面治理审计或文档冲突时定向查阅相关材料。

强制阅读本文件不等于每次对话加载全部技能。默认是“阅读路由规范，匹配任务后选用”：先尊重用户明确指令、工作区 `AGENTS.md` 和可用的产品工具，再选择最小且相关的技能组合，只读取被选中技能的 `SKILL.md` 及其必要引用。

| 场景 | 默认组合 | 可选增强 |
| --- | --- | --- |
| 普通对话与简单操作 | 检查相关技能；无匹配时直接处理 | 不强加科研、TDD或方案评审 |
| 多阶段任务、需要跨会话续作 | planning-with-files | handoff |
| 新功能、方案尚不清楚 | brainstorming | grill-me；在仓库中用grill-with-docs |
| 前端界面 | frontend-design-direction → frontend-design | tdd、playwright-cli |
| 修复或实现代码 | 按仓库规范实施；适合时tdd | code-review、improve-codebase-architecture |
| 浏览器测试与自动化 | 已连接的专用工具优先；适合CLI时playwright-cli | agent-browser（需先有CLI） |
| PDF与文件转换 | 内置pdf；需要扩展操作时pdf-toolkit；转Markdown用markitdown | pdf-zh-image-translator |
| 中文润色 | humanizer-zh | 学术英文用nature-polishing |
| 科研选题 | scientific-brainstorming | supervisor-skills、aris |
| 文献检索与综述 | nature-academic-search、literature-review | deep-research、academic-research-suite |
| 数据统计与真实图表 | statistical-analysis、scientific-visualization | scientific-agent-skills、auto-empirical-research-skills |
| 论文写作 | nature-writing | research-paper-writing、paper-spine、academic-research-suite |
| 配图、审稿、回复、数据、汇报 | nature-figure / nature-reviewer / nature-response / nature-data / nature-paper2ppt（择一匹配） | academic-figure-prompt |
| 找技能或维护技能 | find-skills；内置skill-installer / skill-creator | skill-creator-advanced |
| Obsidian、Paperclip、宠物 | 仅在对应任务触发对应技能 | 当前宠物优先work-pets插件 |

用户可以直接写：`用 $literature-review 做这篇论文的文献综述`；`用 $grill-me 帮我澄清方案`；`用 $aris，选择实验规划子技能，先检查依赖`。
若某入口未出现在选择器，可要求按实体目录读取对应SKILL.md。新增技能下一轮可发现；未刷新或禁用配置变更后重启Codex。

在 Antigravity 输入框键入 `/` 并选择技能，或直接输入 `/<技能名>` 加任务，例如 `/literature-review 整理这组论文的研究方法`。CLI 用 `/skills` 查看清单，更新后用 `/skills reload` 刷新或新开会话。可用 `agy -p "/skills" --output-format json` 核对 `command.data.skills[].path`。菜单显示与宿主工具、服务授权分别验证。

## 3. 全部原始清单逐项映射

“新增/保留”仅指技能文件与入口完成安装；不声称所有第三方服务和依赖均已配置。

### 通用开发、系统与效率

| 用户清单 → 实际调用名 | 实际用途 | 安装/兼容状态 |
| --- | --- | --- |
| playwright-cli | 浏览器自动化、网页测试 | 原有保留；CLI已存在 |
| frontend-design-direction | 产品视觉方向 | 原有保留 |
| planning-with-files | 复杂任务落盘计划 | 原有保留 |
| paperclip | Paperclip任务协调 | 原有保留；需服务与凭据 |
| pdf-zh-image-translator | 英文PDF视觉中文翻译 | 原有保留；需图像生成工具 |
| humanizer-zh | 中文自然化润色 | 原有保留 |
| obsidian-vault | 笔记检索与组织 | 已修复Windows路径；本机未发现vault配置，使用前确认库位置 |
| hatch-pet | 旧版Codex动画宠物 | 原有保留并解除旧禁用；当前产品优先使用work-pets插件，旧接口未实测 |
| using-superpowers | 技能发现与工作流选择 | 原有保留；用户明确指令优先 |
| code-review | 标准与需求双轴代码审查 | 原有保留；按技能要求支持并行审查 |
| markitdown | 文件转Markdown | 原有保留；需按输入类型配置转换依赖 |
| pdf → pdf-toolkit | PDF读取、合并、表单、OCR | 旧自装版改名，内置pdf仍保留 |
| skill-creator → skill-creator-advanced | 技能创建、优化、评估 | 旧增强版改名，内置skill-creator仍保留 |
| brainstorming | 需求与方案讨论 | 原有保留；已有明确授权时避免机械重复确认 |
| find-skills | 寻找技能来源 | 新增；查找不等于自动安装 |
| grill-me | 通过追问澄清想法 | 新增；手动；依赖grilling已安装 |
| grill-with-docs | 追问并沉淀词汇、ADR | 新增；手动；依赖grilling和domain-modeling已安装 |
| improve-codebase-architecture | 分析模块边界与架构改进 | 新增；依赖codebase-design已安装 |
| tdd | 有意义的测试驱动实现 | 新增；按任务风险与仓库规则选择 |
| frontend-design | 页面结构、视觉层次与实现 | 新增；先用frontend-design-direction确定方向 |
| agent-browser | 浏览器自动化CLI工作流 | 新增技能；本机缺agent-browser CLI，未执行浏览器端到端测试 |
| setup-matt-pocock-skills | 配置工程流程与issue tracker | 新增；配置目标项目时手动调用 |
| handoff | 生成下一会话接力文档 | 新增；手动；产物位置服从工作区边界 |
| triage | Issue/PR分类、核实与移交 | 新增；手动；需项目tracker配置，安装不授权对外发消息 |

### 科研与学术工作流

| 用户清单 → 实际调用名 | 实际用途 | 安装/兼容状态 |
| --- | --- | --- |
| scientific-brainstorming | 科研选题与假设形成 | 新增 |
| nature-academic-search | 多源检索、引文核验 | 新增；需相应MCP/API，未自动连接 |
| literature-review | 系统性、范围性与叙述性综述 | 新增；导出PDF等步骤有额外依赖 |
| academic-research-suite | ARS Codex科研全流程路由 | 新增；采用官方Codex适配仓库 |
| statistical-analysis | 统计方法、假设检验与报告 | 新增；科学Python环境使用时验证 |
| scientific-visualization | 真实数据驱动的科研图表 | 新增；绘图库与导出依赖使用时验证 |
| nature-figure | 学术配图与图稿设计 | 新增；绘图/生图能力按工作流配置 |
| nature-writing | 学术论文正文 | 新增；保留nature-shared共享资料 |
| nature-polishing | 学术英语润色 | 新增 |
| nature-reviewer | 论文预审与缺陷识别 | 新增 |
| nature-response | 逐条回复审稿意见 | 新增 |
| nature-data | 研究数据整理与交付 | 新增；期刊政策须检索核验 |
| nature-paper2ppt | 论文转学术报告 | 新增；需匹配的幻灯片/渲染工具 |

### 科研仓库与技能合集

| 用户清单 → 实际调用名 | 实际用途 | 安装/兼容状态 |
| --- | --- | --- |
| academic-research-skills | 原版ARS研究、写作、审稿 | 完整源码＋academic-research-skills入口；Codex默认选academic-research-suite |
| ARIS → aris | 自动化ML研究与实验流程 | 完整源码＋aris入口；需外部模型/GPU等，不因安装启动后台实验 |
| Supervisor-Skills → supervisor-skills | 导师经验、选题、写作、预审 | 完整源码＋supervisor-skills入口 |
| PaperSpine → paper-spine | 研究动机、论文证据链与交付 | 采用仓库dist/codex版本；其当前能力已扩展为论文编排器 |
| scientific-agent-skills | 跨学科科学工具与数据库 | 完整源码＋同名入口；数据库服务与凭据按需配置 |
| Auto-Empirical Research-Skills → auto-empirical-research-skills | 社科实证与因果推断 | 完整源码＋同名入口；69-Paper-WorkFlow子模块已补齐 |
| academic-figure-generator → academic-figure-prompt | 论文内容转科研配图提示词 | 完整平台源码已下载；安装配套skill，不启动Web平台 |
| nature-skills | Nature风格学术工作流合集 | 完整源码＋同名入口；与单项nature技能共用上游来源 |
| Research-Paper-Writing-Skills → research-paper-writing | ML/CV/NLP论文写作 | 新增；保留上游归属说明 |
| AI research skill → ai-research-skills | AI研究工程技能库 | 按描述选Orchestra-Research/AI-research-SKILLs；名称有歧义，来源已明确，非Toadoum同名单技能 |
| Deep Research Skill for Claude Code → deep-research | 八阶段深度调研与引文核验 | 采用199-biotechnologies/claude-deep-research-skill；Claude工具名映射本机能力 |

## 4. 去重策略与补充入口

- 原有14项技能完整保留。两项与内置技能同名，改成pdf-toolkit、skill-creator-advanced；它们提供扩展能力，不是无差别删除。
- Matt合集中的code-review不重复安装，继续使用原有双轴版本。
- academic-research-suite在上游有两份分发位置，只安装plugins/ars-codex版本。
- ARIS含通用、Codex、跨模型版本，只在入口选择一个合适版本；优先skills/skills-codex。
- AERS聚合了其他仓库；重复快照保留作源码参考，不批量注册重复入口。
- 补充依赖入口：grilling、domain-modeling、codebase-design、nature-shared。
- 大型合集入口是本地编写的路由，catalog.json列出原始子技能路径；不是声称上游本身存在同名根技能。
- 不擅自删除或修改插件缓存；系统/插件提供的pdf、skill-creator等入口有各自作用域。

## 5. 来源与维护

- [199-biotechnologies/claude-deep-research-skill](https://github.com/199-biotechnologies/claude-deep-research-skill)：源码快照，1个SKILL.md（包含测试/重复/多宿主版本，不等于独立注册数）。
- [HKUSTDial/Supervisor-Skills](https://github.com/HKUSTDial/Supervisor-Skills)：源码快照，12个SKILL.md（包含测试/重复/多宿主版本，不等于独立注册数）。
- [Imbad0202/academic-research-skills](https://github.com/Imbad0202/academic-research-skills)：源码快照，5个SKILL.md（包含测试/重复/多宿主版本，不等于独立注册数）。
- [Imbad0202/academic-research-skills-codex](https://github.com/Imbad0202/academic-research-skills-codex)：源码快照，2个SKILL.md（包含测试/重复/多宿主版本，不等于独立注册数）。
- [K-Dense-AI/scientific-agent-skills](https://github.com/K-Dense-AI/scientific-agent-skills)：源码快照，177个SKILL.md（包含测试/重复/多宿主版本，不等于独立注册数）。
- [LigphiDonk/academic-figure-generator](https://github.com/LigphiDonk/academic-figure-generator)：源码快照，2个SKILL.md（包含测试/重复/多宿主版本，不等于独立注册数）。
- [Master-cai/Research-Paper-Writing-Skills](https://github.com/Master-cai/Research-Paper-Writing-Skills)：源码快照，1个SKILL.md（包含测试/重复/多宿主版本，不等于独立注册数）。
- [Orchestra-Research/AI-research-SKILLs](https://github.com/Orchestra-Research/AI-research-SKILLs)：源码快照，98个SKILL.md（包含测试/重复/多宿主版本，不等于独立注册数）。
- [WUBING2023/PaperSpine](https://github.com/WUBING2023/PaperSpine)：源码快照，7个SKILL.md（包含测试/重复/多宿主版本，不等于独立注册数）。
- [Yuan1z0825/nature-skills](https://github.com/Yuan1z0825/nature-skills)：源码快照，24个SKILL.md（包含测试/重复/多宿主版本，不等于独立注册数）。
- [anthropics/skills](https://github.com/anthropics/skills)：源码快照，20个SKILL.md（包含测试/重复/多宿主版本，不等于独立注册数）。
- [brycewang-stanford/Auto-Empirical-Research-Skills](https://github.com/brycewang-stanford/Auto-Empirical-Research-Skills)：源码快照，1262个SKILL.md（包含测试/重复/多宿主版本，不等于独立注册数）。
- [mattpocock/skills](https://github.com/mattpocock/skills)：源码快照，38个SKILL.md（包含测试/重复/多宿主版本，不等于独立注册数）。
- [vercel-labs/agent-browser](https://github.com/vercel-labs/agent-browser)：源码快照，11个SKILL.md（包含测试/重复/多宿主版本，不等于独立注册数）。
- [vercel-labs/skills](https://github.com/vercel-labs/skills)：源码快照，3个SKILL.md（包含测试/重复/多宿主版本，不等于独立注册数）。
- [wanshuiyin/Auto-claude-code-research-in-sleep](https://github.com/wanshuiyin/Auto-claude-code-research-in-sleep)：源码快照，197个SKILL.md（包含测试/重复/多宿主版本，不等于独立注册数）。

原有14项技能采用本机现存文件，不虚构原始仓库地址。新增内容通过skill-installer的下载、路径安全检查与复制逻辑准备；少量宿主兼容修改已体现在安装哈希中。源码快照不是固定commit版本承诺；更新前读取audit.json、比较版本并备份，不直接覆盖自定义内容。

## 6. 验证范围与限制

已验证：入口存在、YAML可解析、名称唯一、复制文件哈希、路由目录与目录索引可达、Nature共享相对引用、用户级发现链接；检查过旧技能路径与常用命令可用性。未执行所有科研脚本、联网数据库查询、付费API、实验流水线或投稿操作。

本机审计时agent-browser、uv、pandoc、claude不在PATH；playwright-cli、node、npx与pdftoppm存在。Python科学包、数据库API、MCP、LaTeX、GPU、远程审稿模型等按具体任务核实。

AERS上游的`skills/69-Paper-WorkFlow`是git子模块，GitHub源码zip不含其内容；本次已从brycewang-stanford/Paper-WorkFlow补齐，并验证入口可达。旧planning-with-files缺少的两份参考文档也已从OthmanAdi/planning-with-files补齐。依赖完整不等于科研工作流已端到端验证。

旧hatch-pet此前被config.toml禁用，本次根据“全部全局可调用”的请求恢复启用；重启后生效。当前work-pets插件生命周期优先，旧接口能力尚未端到端验证。

参考：[Codex官方技能说明](https://learn.chatgpt.com/docs/build-skills)。同名技能不会自动合并；安装多不代表应同时加载。

## 7. 2026-10-31 安装验收

14个原有用户技能均保留，新增38个入口，合计52个，入口YAML名称无重复。52个入口均可解析；所有新增复制文件哈希一致，集合目录索引与Nature共享引用检查通过。详见用户级skill-library/validation.json。

补充来源：[Paper-WorkFlow](https://github.com/brycewang-stanford/Paper-WorkFlow)、[planning-with-files](https://github.com/OthmanAdi/planning-with-files)。下载审计和回滚记录保存在skill-library；不在Workspace根目录留临时脚本。

## 8. Antigravity 全局技能验收

2026-12-15，Mac，Antigravity CLI 1.5.31。依照 [Agent skills 官方说明](https://antigravity.google/docs/skills/) 校验。

- Codex 当日有 53 个顶层技能。排除 `hatch-pet` 后复制 52 个，另保留并注册 7 个 `.system` 入口。59 个 `SKILL.md` 均有可解析 YAML、唯一且与目录一致的名称、非空描述和正文。CLI 逐项返回本机 Antigravity 副本路径，无重名或 `hatch-pet`。
- 技能目录 3,573 个文件，改写 18 个文件，指定的 Codex 旧路径残留为零。独立源码库 18 个来源、22,404 个文件，含实体化的 `69-Paper-WorkFlow`。7 份合集索引共 1,775 项，路径与 SHA-256 均通过。两棵副本均无软链接和 `.DS_Store`。
- 按 CLI 返回的名称、路径、描述以制表符分隔、每项一行，估算每 3 个 UTF-8 字节约 1 Token。迁移入口共 21,816 字节，约 7,272 Token。加上 5 个插件入口共约 8,310 Token。8 个宿主内置入口免计。技能部分低于 20,000 Token，共享预算还包括自定义子代理、工作流和 MCP 工具。此处未测量整个会话开销。

下列正文超过预加载上限 24,000 字节，已保留全文。预加载可能截断尾部，调用时应分段读完。`academic-research-suite` 全文件也超过单次读取的 46,080 字节。

| 技能 | 去除 YAML 后的字节数 |
| --- | ---: |
| academic-research-suite | 49,411 |
| paperclip | 39,471 |
| skill-creator-advanced | 32,807 |
| planning-with-files | 24,554 |

原目录备份在 `~/.gemini/config/skill-library/backups/20261215-233353/skills/`。同一库的 `audit-20261215-233353/` 保存 `validation.json`、`cli-discovery.json` 和源文件基线。3 个带 Markdown 围栏的原始评测样本保留原样，内部 JSON 可解析。验证覆盖文件、路由和 CLI 发现，未逐项运行科研流程、宿主专用脚本或外部服务。
