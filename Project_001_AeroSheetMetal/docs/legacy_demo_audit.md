# PROG-002｜legacy_demo 只读审计与迁移清单

2026-12-16 · Codex · MacBook M4 本地沙箱 · 供 Antigravity-Gemini 初审

**首要结论**　暂停把 Demo 的“审计通过”用作签发依据。合成测试中，跨度 1001 mm 的复验结果仍为失败，日志却写入通过，网页和 Word 均会沿用成功文案。先统一审核状态和导出条件，再迁移几何、排料、规则与文档工具。

**范围与基线**　已按序通读 `AGENTS.md`、全局 00–03、[大项目总纲](../../Program_01_大项目总纲.md) 和[项目 README](../README.md)，核对任务单。总纲 §1.6、§4 仍是规划快照，立项待终审。本次仅审计既有 `Project_001_AeroSheetMetal/legacy_demo/`，不作立项或迁移放行。分支 `main`，仓库 HEAD 为 `2c77b29`，项目尚未跟踪，行号对应本地文件，不能从该提交还原 Demo。

**证据边界**　以下文件名相对 [legacy_demo](../legacy_demo/)，七个业务模块均在 `engine/`。检查 Python 语法树、调用点、页面事件、文档和 Word 主文档 XML。用隔离的 Python 进程在内存中抽取指定函数，合成测试见 §1.1。未导入应用、启动服务、执行生成器或转换器，未联网、安装依赖、渲染文档或访问运行产物。样例仅清点元数据。项目 `.gitignore` 第 8–9 行已忽略存在的 `.local_llm_config.json`，未读取该配置。

## 1. 现有能力与算法清单

### 1.1 优先处理的可复核问题

前两列区分实测与静态推断。P0 表示应阻断正式输出，P1 表示应在对应模块迁移前修复。

|优先级与证据|观察与影响|修复及验收条件|
|---|---|---|
|P0 · 合成复现 + 静态追踪|编排 474–527 对跨度大于 150 的初稿主动注入小量程卡尺。二次审核后无条件写成功日志。知识图谱 222–225、606–613 的最大卡尺档为 1000。跨度 1001 时仍有 `GAUGE_RANGE_OVERFLOW`，但日志称通过。JS 144–146 开放导出并显示通过，1279 显示日志，app 268–283 不查状态，导出器 141 把日志写入封面。|移除生产故障注入。失败、未知、待复核均禁止签发，服务端复核同一版本结果，界面和封面从同一结构化结论生成。超量程应转人工或匹配其他合格设备。|
|P0 · 合成复现|知识图谱 606–635 仅在找到卡尺时比较量程。钛材检查只判断两个工序是否存在。构造无卡尺、先热成形后涂覆的工序表仍通过。非压铸零排入、禁转时仅报低利用率警告。|必需资源缺失、前置顺序颠倒、不可排入和欠交均独立拦截。经济性提示另列。|
|P0 · 谓词测试|排料 203–258 在相交距离为 0 时，若割缝 ≤0.15 mm，条件 `distance < kerf_mm - 0.15` 不成立。零割缝还会让节距搜索接受重叠位置。简化与坐标取整后无统一终检。|在原轮廓上独立检验正面积交叠、板界及间距。定义接触、容差和最小节距，覆盖 0、0.15、0.16 三个边界。|
|P1 · 静态追踪|标注 1013–1073 将零自由度与扰动验证分开，编排 563–572 仅看前者。JS 976–986 有尺寸即写“证明通过”，缺失误差显示 0。|区分未求解、部分约束、零自由度未验证、验证通过。缺失误差显示未知，验证几何覆盖率。|
|P1 · 合成复现|编排 112–141 对子串按固定顺序匹配。“非矩形排料”进入矩形模式，“不允许旋转”开启旋转，“无需探伤”新增探伤。|先处理否定、冲突及最长匹配，显示参数变更供复核，工艺强制规则不可由文本解除。|
|P1 · 静态追踪|app 202–229 快速重排更新规程和审核却复用旧修复日志。JS 187–197 未同步轨迹、回复和流程条。JS 1052–1054 把任意警告当成已修复，包括编排 555–560 的模型异常。|重排创建新修订，按事件类型区分工具失败与审核修复，过期派生内容统一失效。|

**复核方法与对照组**　按函数名从 AST 抽取原函数定义，禁写字节码，不执行模块顶层。未使用任何样件。以下为函数级结果，网页、Word 影响由调用链推断。

- 抽取 `run_dual_agent_pipeline`、`_extract_nl_directives`、`_compose_grounded_reply`、`select_gauges_from_cad`、`audit_process_spec`。用固定 2D 字典代替解析，宽取 145、160、1001 mm，高和厚均为 1 mm，排料替身返回排入件数 0、利用率 0、禁转。规程替身仅调用原量具函数并提供空工序列表，模型替身不发请求。三组均有 `LOW_NEST_UTIL`，最终 `passed` 依次为 true、true、false，后两组日志均称修复成功。另直接调用审核函数，TC4、空量具、排料不适用，仅有热成形时失败，末尾追加涂覆后通过。
- 原 `_best_single_sheet_guillotine` 与 `_grid_pack_zone` 在 100×100、单件 30×20、零割缝零留边时，禁转 15 件、允许旋转 16 件。对 `_validate_single_sheet_layout` 输入两次相同位置，以相同边界、距离恒为 0 的替身隔离判断条件，0、0.15、0.16 mm 三档割缝分别保留 2、2、1 件。未执行 Shapely、rectpack 或完整排料。
- 首次构造测试替身时缺少 `net_area_mm2` 和 `kerf_mm`，补齐后整组重跑。两字段分别为编排 445、466 的必读项，后续契约测试应覆盖缺字段错误。

### 1.2 应用路由与页面状态

[app.py](../legacy_demo/app.py) 5–27 使用 Flask，未见 FastAPI。导入即按脚本目录建样例、上传和导出目录，进程全局 `RUN_CACHE` 保存结果。128–134 用 UUID 前 10 个十六进制字符作键，超过 20 条按插入顺序淘汰，无会话归属、持久化或修订号。301–307 主程序先补样，再监听本机回环 5050。下表 JS 行号指 [static/app.js](../legacy_demo/static/app.js)。

|方法与路由|入口及 app 行号|交互与副作用|
|---|---|---|
|GET `/`|index 72–74，静态挂载 24|返回 index.html。JS 1780–1788 自动加载样例并运行。|
|GET `/api/samples`|api_samples 77–80|JS 56–85 取 samples 和 tool_schemas。调用 ensure_samples，可能生成图纸且重写清单。|
|POST `/api/upload`|api_upload 83–97|JS 216–274 主图和配图共用 multipart 字段 file。按扩展名过滤，加 UUID 六位前缀落盘，返回 source_type、file_id、original_name。|
|POST `/api/run`|api_run 100–136，路径解析 62–69|JS 86–154 提交 JSON。显式配图优先，样例可自动关联，成功缓存全量结果并附 run_id，异常返回 400。|
|POST `/api/nest`|api_nest_only 139–230|JS 156–214 用 run_id 和 params 复用解析，重算排料、规程和审核，返回四个更新对象及 latency_ms。404 回到完整分析。|
|GET、POST `/api/llm/config`|api_llm_config 233–257，辅助函数 30–59|JS 1664–1779 查看掩码状态、保存或清空本地配置。|
|POST `/api/llm/test`|api_llm_test 260–265|JS 1706 附近发起兼容端点探测，返回 200 或 502。|
|GET `/api/export/<run_id>/<fmt>`|api_export 268–283|JS 1567 请求 docx，按运行分目录生成附件。其他格式返回 400，缓存过期 404。|
|GET `/api/sketch/<run_id>/<op_no>`|api_op_sketch 286–298|JS 1355 请求 PNG，按工序号和阶段缓存。找不到工序时取第一道，可能错配，应明确报错。|

- [index.html](../legacy_demo/static/index.html) 25、34–39、75–104、197–224、277–298、333–372 定义文件选择、五个手选牌号、配图、标注、排料、工艺书、图谱和模型配置。割缝及留边允许 0，JS 96–97、167–168 用逻辑或将 0 改成 4 和 10。应仅对缺值赋默认值。
- JS 3–29 管理文件对、运行、视图、页码和相机。275–388 切换图纸及流程，409–815 生成 SVG，823–969 绘制 3D Canvas，970–1088 联动尺寸和审核，1089–1203 分板展示，1204–1410 重建 HTML 预览，1411–1490 绘图谱，1491 起绑定事件。HTML 预览与 Word 分别生成。
- [styles.css](../legacy_demo/static/styles.css) 33、497–549、753–796、827–906、1097–1171、1227–1242 处理字体、视口、排料、书页、图谱、弹窗及响应式断点。样式不参与算量，也不能保证 Word 分页。

### 1.3 引擎逐文件证据

app 与引擎共 9 个 Python 文件，AST 均可解析，未发现自定义类。下文“解析、标注、排料、图谱、编排、导出、生成”分别指以下模块。

|模块与入口|已实现算法和边界|
|---|---|
|[__init__.py](../legacy_demo/engine/__init__.py) 1|仅包注释，未定义稳定公开 API。|
|[cad_parser.py](../legacy_demo/engine/cad_parser.py) 6–48、109–241、697–754|detect_material、detect_thickness_from_text、parse_cad_file 分派。parse_dxf 读模型空间文字、圆、多段线、直线、圆弧，按图层或线型筛折弯，碎线 union 后 polygonize，最大面为外环，代表点在内且面积小于外环 95% 的候选去重后作差。圆取 48 点、弧取 24 点，多段线只取 XY。未处理凸度、块展开、单位归一及多零件分离。|
|解析 51–106、244–450|点积求外环与内槽角，去近共线点，≤162° 计角，≤95° 高风险。圆度 4πA/P² 大于 0.90 判圆孔，等面积直径 ≤12 mm 视为小孔，边距小于 max(2.5 倍厚度, 5 mm) 报薄壁。扇环依文件名、文本或低充实度和点数判别。solve_non_overlapping_labels 左右均衡、按 Y 贪心拉开后居中，未测字框实际尺寸。|
|解析 453–621、624–754|parse_3d_cad 用 trimesh.load 强制网格，取包围盒、面积、体积和大于 38° 的邻面棱。按名称、横向尺寸接近度等猜筒体或铸件。_convert_dwg_to_dxf 调用外部程序。配图递归解析后仅替换部分字段，详见 §2。|
|解析 757–987、990–1072、1075–1257|build_operation_annotations 按工序选检查点，_get_3d_operation_focus_text 生成提示。render_operation_sketch_png 选前序配套 2D 或成品视图，Matplotlib 输出 180 dpi PNG。_draw_forming_prototype_panel 用图元和文字示意锥筒、道次和模具，未生成工程实体。|
|[auto_dimensioner.py](../legacy_demo/engine/auto_dimensioner.py) 5–250、253–438|_clean_ring_vertices 去重与去共线，_fit_circle_lsq 最小二乘拟圆，_detect_fan_ring_arcs 识别同心弧，_detect_bolt_circles 识别等角孔阵列。solve_full_constraint_dimensions 建 SolveSpace 工作平面、外环、孔槽、分度圆与折弯线。清理后超过 12 点的非圆槽可能漏建。|
|标注 441–657、661–1013、1016–1083|并查集辅助去重，逐条试加隐式、外形、孔径、位置、角度和基准尺寸。返回码 0、自由度下降且漂移小于 0.05 才保留，否则撤回。零自由度后固定种子 42，扰动 ±0.35，最大误差小于 0.001 才标记验证。_pack_interval_tiers 按跨度分层，整体尺寸外置。|
|[nester.py](../legacy_demo/engine/nester.py) 6–200、454–552|run_rectangular_nesting 归一化、简化轮廓，按 0.1 mm 整数尺度调用四种 MaxRects，另枚举横纵两区条带。保留禁转基线，依次优先多件、少板、少旋转。扣双边留量，在件间计割缝。|
|排料 203–451、555–642、645–705|非 rectangular 且有轮廓、充实度小于 0.96 时，_generate_true_shape_candidates 用二分求单件和组节距，试同向、0°/180° 行列错位互锁，允许跨轧向时加 90°/270° 与余料混排。按件数、板数严格胜出才替换。孔与外环分开保存，碰撞只看外形。render_nesting_png 仅画首板。|
|[knowledge_graph.py](../legacy_demo/engine/knowledge_graph.py) 6–185、188–326、328–635|build_sheet_metal_kg 建有向图，export_kg_visualization_data 分五列标亮，search_standards 对标签和子串分别计 2、1 分取前四。select_gauges_from_cad 选量具，infer_process_spec 内嵌 add_op 按条件组工序，遍历边补风险。audit_process_spec 仅两项 ERROR 和一项 WARN。|
|[agent_orchestrator.py](../legacy_demo/engine/agent_orchestrator.py) 16–143、146–328、331–618|列出 parse_cad_drawing、run_blank_nesting、infer_process_book、audit_process_spec、search_aerospace_standards 五个函数描述。_extract_nl_directives 改参数，run_dual_agent_pipeline 顺序直调解析、排料、编制、审核，铸件跳排，失败重试一次。_compose_grounded_reply 生成本地答复，_call_optional_frozen_llm 可追加点评。请求体 203–218 未发送工具定义，无模型驱动的工具循环。|
|[doc_exporter.py](../legacy_demo/engine/doc_exporter.py) 8–78、81–337、340–439|OOXML 样式辅助函数和 export_landscape_word_book 动态建表插图。export_excel_workbook 创建几何排料、目录、量具装备、主辅料、工步风险五张表，Web 未开放 Excel。|
|[sample_generator.py](../legacy_demo/engine/sample_generator.py) 7–252、255–335|四个 DXF 构造函数与两个 STL 构造函数。ezdxf 建图，trimesh 构面或拼接基本体并修正法向。ensure_samples 补缺并写清单，详见 §4。|

`engine/__pycache__/` 中以上八个模块各有一份 `.cpython-313.pyc`。逐个核对 16 字节头，均为时间戳模式，记录的源文件长度均与对应源码相符。未执行或反编译，长度相同不能证明内容一致，迁移排除全部缓存。

**与 [系统执行步骤与算法说明.md](../legacy_demo/系统执行步骤与算法说明.md) 的差异**　46 行称按非水密回退，解析 508 实按体积阈值。53 行称小于 138°，解析 244、277、290 实取 ≤162°，图谱 61 的标签另写小于 110°。60–69 行仅述矩形并行择优，排料 523–529 是顺序循环，另有实形分支。77 行称全部孔径，图谱 230–234 只列前三种。81、90–91 行的复验、图像和 Excel 要结合 §1.1 与 §2.3 限定。99 行“已验证”没有作为本次运行证据。

### 1.4 完整依赖矩阵与离线可复现性

[requirements.txt](../legacy_demo/requirements.txt) 共 13 项，全部无版本、平台标记和哈希。对当前沙箱 `python3 -IB`（3.15.2）用 `find_spec` 检查下列导入名，13 项均不可发现，另测 requests、socks、py_slvs、OCP、OCC、cadquery、planegcs、ultralytics、mcp 亦不可发现。只说明该解释器的搜索结果，不能推断其他虚拟环境或系统程序状态。

|行|声明|源码导入或使用证据|
|---|---|---|
|1|flask|app 5、24，HTTP 与静态服务。|
|2|ezdxf|解析 117、121、639，生成 9、50、177、214。DXF 直读，DWG 需转换器。|
|3|shapely|解析 118–119、184–204，排料 2–3。多边形、布尔、仿射及距离。|
|4|trimesh|解析 455–463，生成 89、135。网格读写与测量。|
|5|cascadio|解析 454 注释、编排 373 文案提及。仅见 trimesh.load，未见直接导入或加载器可用性检查。STEP 后端需单独验证。|
|6|rectpack|排料 94–108、479、516–529，四种 MaxRects。|
|7|networkx|图谱 2、45–47，DiGraph。|
|8|python-docx|导出 9–10、91–95、104，导入名 docx。|
|9|openpyxl|导出 342–343、383–438，仅 Excel 函数。|
|10|matplotlib|解析 1082–1088，排料 647–652，Agg 出图。|
|11|numpy|解析 4、标注 2、生成 4，数组、拟合、扰动。|
|12|scipy|未见直接导入，是否由其他包间接使用待锁版验证。|
|13|pillow|未见直接导入 PIL，图像相关间接依赖待验证。|

- **漏列**　编排 6 顶层导入 requests，app 8 随之加载，即使关闭模型仍需要。编排 146–162 的 SOCKS 分支另需验证 requests 的 SOCKS 扩展及 PySocks。标注 270 真实导入 `py_slvs.slvs`（py-slvs），308 建 System，解析 445–449 捕获所有异常并置空，缺包可能被静默掩盖。
- **未见工具实现**　无直接 OCCT/OCP/OCC 或 CadQuery 建模调用，不能把 cascadio 的声明折算为可用 B-rep、HLR 能力。未见 PlaneGCS、YOLOv11-OBB、VLM 图像输入、超分、Drawing-Recode、MCP 或 Cordis 的运行接入。依据为全量 Python 导入、函数体、静态三文件及依赖表。未核实任何外部安装或在线资料。

## 2. 数据结构与模板契约

### 2.1 当前 JSON 流与计量语义

以下为从读写点反推的字段，尚无统一 JSON Schema。花括号表示对象，方括号表示列表，问号表示可缺失或为空。单位按代码假设，未见输入单位验证。

|对象及证据|字段、类型与约束|
|---|---|
|运行请求，app 100–127、编排 341–359|字符串 source_type、file_id、paired_2d_source_type?、paired_2d_file_id?、prompt?，对象 params、llm_cfg?。params 默认 thickness_mm、material 为空，sheet_w、sheet_h 为 1000、500，kerf_mm、margin_mm 为 4、10，quantity 为整数 0，allow_rotation、add_ndt、force_coating 为 false，nest_mode 为 true_shape。非空请求值覆盖默认值，文本解析最后覆盖。|
|运行响应，编排 570–589、app 128–134|run_id、parsed、nesting、spec、audit、effective_params、react_trace[]、assistant_reply、v5_pipeline[]、tool_schemas[]。轨迹含 phase、agent、tool、status、detail。流程条含 step、title、status、badge、tab、detail。effective_params 保留参数意图，自动识别值以 parsed 为准。|
|parsed，解析 396–449、561–621、697–752|mode 为 2d 或 3d，另含 filename、part_no、part_type、material、density_g_cm3、thickness_mm、thickness_source、metrics、features、annotations[]、geometry_2d、geometry_3d?、full_constraint_dims?、has_paired_2d、paired_2d?。后者为嵌套解析对象。|
|metrics，解析 225–237、405–421、570–590|数值 bbox_w_mm、bbox_h_mm、bbox_z_mm、gross_area_mm2、hole_area_mm2、net_area_mm2、outer_perimeter_mm、inner_perimeter_mm、total_cut_perimeter_mm、total_surface_area_mm2、total_surface_area_m2、volume_mm3、volume_cm3、mass_g。2D 另有 solidity，3D 增 bbox_x_mm、bbox_y_mm、is_watertight、face_count、vertex_count。配图增 blank_source。|
|features 和显示数据，解析 282–316、422–443、591–620|sharp_corner_count、sharp_corners[]（2D 最多 200）、circle_hole_count、circle_holes[]（cx、cy、diameter_mm、edge_dist_mm、is_small、thin_wall_risk）、slot_cutout_count、slot_cutouts[]、has_bend、bend_count、thin_wall_alerts[]、raw_notes[]，分支另有 is_fan_ring 或 is_cylinder、is_cast。geometry_2d 为 bbox、outer、holes、bends 点列，geometry_3d 为 vertices、faces、sharp_edges、extents。annotations 含锚点、label_x/y、side、id、kind、title、detail、color。|
|full_constraint_dims，标注 1054–1083|solver、initial_dof、dof_after_implicit、final_dof、is_fully_constrained、implicit_count、explicit_dim_count、rejected_redundant_count、perturbation_verified、reconstruct_max_err_mm?、is_fan_ring_arcs、pcd_count、datum、implicit_summary、dimensions[]。尺寸有 kind、value、label、category、id、自由度变化及按类型给出的端点、角度、层级。|
|nesting，排料 59–78、619–642，编排 415–457|algorithm、nest_mode、is_true_shape、has_real_contour、part_solidity、sheet_w_mm、sheet_h_mm、part_w_mm、part_h_mm、margin_mm、kerf_mm、allow_rotation、rolling_note、placed_count、sheet_count、bbox_utilization_pct、net_utilization_pct、bbox_baseline_count、bbox_baseline_net_util_pct、gain_pcs、gain_pct。placements[] 含 bin、id、x/y、w/h、cx/cy、angle_deg、rotated、flipped、label、polygon、holes。编排添加 not_applicable，铸件为 true、空排布并省略基线和增益等键。|
|spec，图谱 305–326、535–592|spec_no、part_no、part_type、material、thickness_mm，附 gauges[]、operations[]、tooling_table[]、materials_table[]、aux_table[]、standards_cited[]、kg_view。工序含 op_no（从 05 递增 5 的字符串）、kg_id、name、stage、center、equip、tools、aux、prep[]、steps[]、risks[]、std_ref、maturity、maturity_label、sub_note。|
|audit，图谱 595–635、编排 497–537|passed 布尔值，issues[] 含 gate、severity、code、msg。存在 ERROR 即失败，WARN 不阻断。repaired_log 由编排追加，不能充当判定值。|

**量值来源及易混点**

1. 解析 135–136、208–223 的厚度顺序为人工正值、图中文字、文件名、实体厚度中位数、默认 1.5 mm。2D 净面积 A 为布尔差面积，割长 P 为外环及各内环周长之和。厚度 t 时全表面积为 2A + Pt，体积为 At，质量克数为体积立方毫米数乘密度再除以 1000。离散圆及嵌套、重叠内环可能使扣面积与累计周长口径不一致。
2. 解析 466–515、537–540、570–589 的 3D 厚度可由体积及面积反演并限制在 0.5–20 mm。体积绝对值大于 1 mm³ 即采用，否则估为表面积乘半厚，水密标志没有控制该分支。筒体展开宽为 π 乘以最大横向包络减厚度后的差，高取 Z。普通件净面积用 XY 包围矩形，割长用矩形周长，孔槽默认零。网格显示最多抽取 2200 面、350 条锐边，不能由显示网格回算原值。
3. 解析 609–614、725–751 和编排 441–455 存在两类混用。未配图筒体向排料器同时传展开宽高和 XY 矩形，排料 496–550 按前者排位却按后者生成轮廓。配图时 3D 材料、厚度可覆盖 2D 识别结果，顶层更新展开宽高、净面积、周长、轮廓及圆孔，却保留 3D 总面积、孔面积、槽计数和质量。应分开毛料、成品与显示模型，显式标注计算方法、单位、估算标志和配对一致性。
4. 排料 485–494 指定数量最多 200 件、10 张板，自动模式只排一板，180 是 rectpack 的自动目标上限，条带与实形另行枚举。未返回欠交数。597–604 外框利用率上限为 99.9%，净材利用率按总排入净面积除以所用整板面积。排料 667、699 只画首板，导出 249 却把总件数称为单板件数。应输出每板统计、全批统计和未排原因。

### 2.2 规则和知识资产

|位置与格式|内容与核对结果|
|---|---|
|解析 6–32、222–223、475–476 的 Python 字典|ALLOY_DENSITY 含 TC4、TA15、GH4169、GH3030、1Cr18Ni9Ti、2A12、6061、ZL101A、Q235 九项。未知识别默认 TC4，未知指定牌号密度回退 4.43。编排 99 仅匹配六种，页面可选五种。|
|图谱 6–42、45–172、175–185、251–262、519–533|AEROSPACE_STANDARDS 是五条模拟记录的列表，字段 doc_id、title、tags、clause、content。DiGraph 有材料 4、特征 7、工序 11、量具 6、风险 5，共 33 节点、30 条关系。kg_view 为 nodes[] 和 edges[]，含坐标或源目标、激活标志。图谱外牌号回退 TC4 节点，564 行还据此给出主材标准。模拟条文未经有效性核验。|
|图谱 188–243、535–553|量具列表字段 type、spec、code、max_range_mm、reason、kg_node。厚度按 25 分档，卡尺按 145/290/490 分档，最高 1000 却仍指向 500 节点。小孔径取一位小数后去重，规格仅前三种，编号只取第一种。tooling_table 另列 category、name、code、ops、basis、max_range_mm。|
|图谱 257–295、555–577|材料表字段 grade、spec、std、net_mass_g、gross_mass_g、density。毛重按铸件 0.72 或净利用率与 0.25 的较大值作除数。辅料表字段 name、op、quota、calc_basis。除油、涂覆按平方米分别乘 120、180，最低 4、6 克，气体按割长米数乘 0.28，最低 0.12 立方米。定额以字符串附单位。均为旧代码常量，未作工艺批准。|
|图谱 302–518、595–635|压铸、普通下料、折弯、扇环、卷筒、探伤及终检由条件分支和文本列表装配。没有版本化规则库或基于图拓扑的通用排程。三条检查为卡尺越界、缺涂覆、禁转且外框利用率低于 55%。|

### 2.3 Word 模板实物与字段映射

只在内存中读取三份 DOCX 的 `word/document.xml`，按段落合并文本节点匹配双花括号，按硬分页符分组，表格按行×列记录，嵌套表单列。未提取图片或复述业务正文。三份均为单节横向 A4，页面 16838×11906 twip（约 297×210 mm），上下边距 680、左右 794 twip（约 12、14 mm），可用宽约 269 mm。下列页数是逻辑页数，未验证 Word 实际换页。

|文件|物理结构和用途|
|---|---|
|[Word模板结构与字段说明.md](../legacy_demo/templates/Word模板结构与字段说明.md) 5–27|Markdown 无固有纸张。三列文件清单，15–21 行定义封面、目录、定额排料、逐工序卡，25–27 行说明人工填写及保留键名。列举 `{{op.*}}`、`{{...}}`、`{{part_no}}`、`{{op.op_no}}`、`{{op.sketch_image}}`。|
|[Word模板结构与字段说明.docx](../legacy_demo/templates/Word模板结构与字段说明.docx)|2 页，第一页规格表 5×5，第二页字典 15×5，32 个不同标记，含通用示例。|
|[航空发动机钣金工艺规程书_标准模板.docx](../legacy_demo/templates/航空发动机钣金工艺规程书_标准模板.docx)|4 页，6 张顶层表、3 张嵌套表。第 1 页 5×4 总览及 2×5 审签，第 2 页 5×7 目录，仅一个数据行带键。第 3 页 1×2（142/127 mm），内嵌两张 4×3 量具及辅料表，各一个数据行带键，排料图框 120×64 mm。第 4 页为下述工序卡。74 次双花括号，57 种，包含省略示例。|
|[空白工序卡_独立样页.docx](../legacy_demo/templates/空白工序卡_独立样页.docx)|2 页，第一页手填无文本键，第二页有 23 种键。每页一张 2×6 信息表、一张 1×2 主表（126/143 mm），右列嵌 1×1 风险框，左图 116×76 mm。共 4 张顶层表、2 张嵌套表。|

**可复查的占位符全集**　下表省略每个键的外层 `{{ }}`，各行可重复用键。标准模板第 4 页与独立样页第 2 页共用两行工序卡字段。

|位置|XML 中的文本键|
|---|---|
|标准封面与审签| `part_no spec_no part_type date material density_g_cm3 filename parse_mode thickness_mm thickness_source bbox_w_mm bbox_h_mm bbox_z_mm net_area_mm2 total_cut_perimeter_mm total_surface_area_mm2 total_surface_area_m2 volume_mm3 volume_cm3 mass_g nest_summary audit_repaired_log author_or_engine ...` |
|标准目录与溯源| `op_count part_no op.op_no op.name op.center op.equip op.tools op.aux op.page_num standards_cited` |
|标准量具、辅料和排料| `part_no g.type g.spec g.reason aux.name aux.quota aux.calc_basis sheet_w_mm sheet_h_mm thickness_mm margin_mm kerf_mm rolling_note placed_count bbox_utilization_pct net_utilization_pct` |
|共用工序卡表头| `part_no op.op_no op.name op.page_num total_pages op.center material thickness_mm op.equip op.std_ref` |
|共用工序卡正文| `bbox_w_mm bbox_h_mm total_surface_area_mm2 op.tools op.aux op.prep[0] op.prep[1] op.prep[2] op.steps[0] op.steps[1] op.steps[2] op.risks[0] op.risks[1]` |
|说明 DOCX 全部示例| `字段名 part_no spec_no material thickness_mm bbox_w_mm bbox_h_mm bbox_z_mm total_surface_area_mm2 mass_g nest_summary audit_repaired_log op.op_no op.name op.center g.type g.spec g.reason aux.name aux.quota aux.calc_basis nesting_image placed_count op.equip op.std_ref op.page_num op.sketch_image op.tools op.aux op.prep[0..n] op.steps[0..n] op.risks[0..n]` |

**绑定风险与迁移要求**

- 标准模板还有一处 `{% for op in operations %}` 示例，未见对应结束标记。`...` 和“字段名”是示例。说明中的 `nesting_image`、`op.sketch_image` 在标准模板和独立卡正文均无同名文本键，实际为绘图对象。应显式指定图片锚点及尺寸，独立定义重复行与分页，不能直接全局替换文本。
- 建议映射 `parsed` 和 `parsed.metrics` 到基础字段，`spec.operations[] → op`、`spec.gauges[] → g`、`spec.aux_table[] → aux`，排料字段取 nesting。parse_mode、nest_summary、audit_repaired_log、standards_cited、author_or_engine、date、op_count、op.page_num、total_pages 需转换、汇总或注入。数组须支持空值和超出 3/3/2 个槽位时的续页。
- 导出 104 用空白 Document()，128–336 自建表格，不读取上述模板。目录页按索引加 4，页数按工序数加 3，工序图宽 118 mm 与模板 116 mm 不同。导出 209–227 的两张表只遍历量具和辅料，主材表另见 Excel 423 起。验收应对齐主材、图片、签核、长文本溢出及真实页码，验证修改模板后输出随之变化。

## 3. 复用与解耦评估

### 3.1 迁移边界

|处置|对象及证据|面向 Python SDK、CLI、MCP 的建议|
|---|---|---|
|保留并直接抽取函数|解析 35–106 的厚度匹配、标注分流，标注 5–250 的清理、拟圆、阵列、分层，排料 129–200 的网格与两区候选|只接收值对象，声明 NumPy 等依赖。先做合成件单测，保留来源、误差与适用条件。直接抽取不意味着已经通过工程验收。|
|保留算法，重构入口|解析 116–754，标注 253–1083，排料 454–642|将文件加载、单位转换、几何计算、验证和渲染分开。为 DXF、网格、外部转换器和原生求解器分别做适配器，区分未支持、缺依赖、输入错误和求解失败。|
|规则数据化后复用|图谱 6–635|保留选型、定额、关键词评分及图序列化思路。抽离版本化材料、工序、标准、量具与阈值，未知牌号停止推断，移除故障注入和成功文案硬编码。|
|隔离文件与渲染副作用|解析 1075–1257、排料 645–705、导出 81–439、生成 255–335|以受控输入、输出目录或字节流为边界，图片与文档返回工件引用。生成器仅作为显式测试夹具，禁用启动补样及读取接口写文件。|
|重写平台集成|app 14–52、100–298，编排 146–589，JS 3–29、86–214|舍弃全局缓存、客户端配置合并、文本模拟工具轨迹和界面自判通过。拆成可独立调用的服务，DSH 仅负责注册、会话、模型和审批。原页面留作交互参考。|
|不作为工程结果迁移|解析 990–1072、JS 716–736，图谱 422–480|示意图保留原型标签，禁止作为投影、校修图或模具交付。缓存、原始样件、未审模板不进入发布包。|

建议 L1 同一 Python 函数供 SDK、CLI 和 MCP 调用，统一版本化输入输出，携带任务及修订号、单位、来源、工具与规则版本、估算状态、错误及产物引用。L2 管理离线资产，L3 用薄 Cordis 适配层注册工具、模型和会话事件，L4 消费结构化结果。工具描述缺文件引用、输出定义及不少必需参数，例如编排 36–43 无留边、66 审核参数为空，需补齐后再注册。未在本次实现这些接口。

### 3.2 跨平台及数据边界

|实证|风险与控制|
|---|---|
|[启动Demo.bat](../legacy_demo/启动Demo.bat) 2–9，app 14–24、301–307|依赖 Windows 代码页切换、盘符切换、解释器固定盘符回退、cmd 延时开浏览器。macOS/Linux 无同等入口。保留 pathlib，移除固定路径，以包入口和就绪检查替代延时。测试中文、空格、分隔符和只读安装目录。|
|解析 638–689、708–719|ODA 优先，随后 Windows 盘符通配搜索 AutoCAD Core Console，最后在 PATH 查 LibreDWG。后两者超时 45/30 秒，未强制检查退出码。ODA 异常被忽略，第二级若抛超时或 ASCII 编码异常可能中断后续回退。系统临时目录不保证在项目内。应注入受控临时根及命令路径，逐端验证许可、退出状态、格式和清理。|
|解析 1082–1089、排料 647–653、导出 44–51、CSS 33|Agg 全局字体列表偏 Windows，浏览器另有苹方，Word 指定微软雅黑。缺字和字体替换影响图例、行高、页码。配置获许可的离线中文字体和独立缓存，在三端检查中文、直径符号、负号与换页。|
|app 30–52、233–265，编排 146–176、190–201、227–279、299–328、541–560，JS 1780–1784|页面初始化即运行，服务端可合并已有设置。有端点及鉴权配置时会提交图号、材料、指标、工序、量具与指令。回环地址直连，其他地址可能走 HTTP 或 SOCKS，Session 忽略环境代理。默认离线文案不保证零外联。应改为显式启用、仅允许批准的内网服务、最小字段集和脱敏日志。|
|解析 433、615–619，app 94–97、128–134、275–298，项目 .gitignore 3–11|响应可能含原图文字和顶点，不能直接写进平台会话日志。淘汰内存记录不会清理落盘文件。应隔离用户与任务、限制保存期限。三份 DOCX 当前列为未跟踪且未被忽略，结构核对不能确认来源或脱敏，初审前勿整目录暂存。|

## 4. 样例清单与脱敏初筛

仅依据目录项名称、后缀和文件大小，未打开任何样例、备份或清单，未嗅探格式、读图或计算图纸内容哈希。下表 KB 按 1024 字节折算，类型据扩展名推定。行号均指生成模块。

|目录|文件名|后缀|字节|KB|来源初筛与依据|
|---|---|---|---:|---:|---|
|samples|01_TC4多孔安装支架_t1.5.dxf|.dxf|44869|43.82|合成候选，generate_dxf_bracket 7–45、265–273|
|samples|02_GH4169异形隔板法兰_t2.0.dxf|.dxf|44866|43.81|合成候选，generate_dxf_flange_plate 48–84、276–284|
|samples|03_GH4169燃烧室卷筒机匣_2D展开毛料_t2.0.dxf|.dxf|44597|43.55|合成配图候选，generate_dxf_cylinder_unfolded 175–209、258–261、294|
|samples|03_GH4169燃烧室卷筒机匣_t2.0.stl|.stl|38484|37.58|合成候选，generate_stl_rolled_cylinder 87–130、287–295|
|samples|04_ZL101A压铸加强肋盒体_t3.0.stl|.stl|23484|22.93|合成候选，generate_stl_diecast_housing 133–172、298–306|
|samples|05_GH4169锥形整流罩_扇环展开件_t1.8.dxf|.dxf|46399|45.31|合成候选，generate_dxf_fan_ring 212–252、309–317|
|samples|manifest.json|.json|1762|1.72|脚本清单候选，321–328，非图纸|
|samples_dwg|01_TC4多孔安装支架_t1.5.dwg|.dwg|20739|20.25|来源与脱敏待人工确认|
|samples_dwg|02_GH4169异形隔板法兰_t2.0.dwg|.dwg|20807|20.32|来源与脱敏待人工确认|
|samples_dwg|02_GH4169异形隔板法兰_t2.0_修改.bak|.bak|20807|20.32|备份候选，格式和脱敏待人工确认|
|samples_dwg|02_GH4169异形隔板法兰_t2.0_修改.dwg|.dwg|34207|33.41|修改版，来源与脱敏待人工确认|
|samples_dwg|03_GH4169燃烧室卷筒机匣_2D展开毛料_t2.0.dwg|.dwg|20770|20.28|来源与脱敏待人工确认|

- `samples/` 共 7 个、244461 字节，其中 DXF 4 个共 180731 字节，STL 2 个共 61968 字节，JSON 1 个 1762 字节。
- `samples_dwg/` 共 5 个、117330 字节，其中 DWG 4 个共 96523 字节，BAK 1 个 20807 字节。两目录合计 **12 个、361791 字节**。
- 生成 260、324 仅在文件缺失时创建，不能用同名证明来源。未见 DWG 或 BAK 生成路径，同名或同大小也不能证明转换关系。两目录继续按项目 .gitignore 6–7 隔离。黄金样本宜从审定脚本独立重建并记录来源，外部样件经人工确认后再决定用途。

## 5. 与目标方案的精确差距表

对照总纲 §1.2–1.6 和任务单。按整项目标分类。“已有可用”表示限定范围内可直接调用且有证据，“已有需重构”表示已有实质业务逻辑但仍需补齐或解耦，“完全缺口”表示未找到目标执行能力。仅有文案、示意、数据原料不计作目标实现。中台按可迁移的业务功能计，四类 Cordis 插件本体均未发现。

### 5.1 L1 十大通用工程工具箱

|编号与目标|状态|已有证据和缺口|迁移建议|
|---|---|---|---|
|T1 多源输入解析|已有需重构|app 90–92、解析 116–204、453–463、624–754。DXF、转换后 DWG、网格已接入。STEP/STP、IGES/IGS、STL、OBJ 在入口名单中，PLY/GLB 仅解析器放行。扩展名放行不代表加载成功。光栅切片、YOLOv11-OBB、VLM、超分与 Drawing-Recode 完全缺口。|分格式探测，建立单位、坐标及置信度契约，分别验收网格与精确实体，另建光栅重建链。|
|T2 边角、孔槽与确定性算量|已有需重构|解析 225–316、466–515、570–606、737–747。2D 已算净面积、侧壁、重量、割长，3D 仅有网格与包络估计，未提取真实三维孔槽。|将估算与实测分栏，增加解析精度、非水密、孔槽和双图一致性检查。|
|T3 多级自动尺寸标注|已有需重构|HTML 87–91、JS 515–736、标注 270–308、445–471、1013–1083。外接矩形与 2D SolveSpace 路径存在，未见沿型面标注、PlaneGCS 接入，校修 2:1 为 SVG 示意。|锁定原生绑定，输出求解与重构证据，增加型面参数和按真实区域裁剪的校修图。|
|T4 毛料排布优化|已有需重构|排料 129–184、261–451、485–494、555–595。矩形、同形异向及扇环可用的 0°/180° 互锁候选已实现。没有通用多品种、任意角度和孔内排样，存在 §1.1 的距离判定问题。|先保留矩形基线，独立校验全部候选，再扩展异形混排、轧向集合和欠交报告。|
|T5 成形图生成|完全缺口|解析 990–1042、1156–1160、1237–1241，编排 575。仅有多道次替代图。无 OCCT HLR 半剖侧视、逆向成形、特征逆序抑制、无 3D 重建或相似图编辑。|单独定义特征树、道次状态及投影输出，分别测试有模型与无模型路径。|
|T6 立体件剪切、冲孔简化画法|完全缺口|解析 757–963、1198–1255 与 JS 716–736 只有阶段标注、网格显示和校修示意。未见 GB/T 16675 规则、立体件本步剪冲特征识别、阵列省略及真实 2:1 局部视图。|建立工步与实体特征对应、视图省略规则和标准审图样例。|
|T7 压弯模具参数化生成|完全缺口|解析 1044–1066、图谱 422–423。1.1δ 只写进标注，回弹角为固定图文，无 CadQuery/OCCT 型面偏置、过弯求解或模架装配。|拆分材料回弹模型、型面偏置和装配，验收实体间隙及干涉检查。|
|T8 量具定额与四级审计|已有需重构|图谱 188–243、292–295、555–635，编排 474–537。选型与定额存在，三条检查无法覆盖材料、参数、几何、标准四级，复验存在假通过。|先按 §1.1 封堵签发，按层返回规则编号、证据、修复前后值、复验及人工处理状态。|
|T9 工艺知识图谱与六大库|已有需重构|图谱 6–185、246–326、519–592。有 NetworkX 内存图与模拟标准。零件、材料、历史工艺、设备工装、质量缺陷、标准试验六库均未见持久化读写，缺独立定额节点和审签版本。|建离线 Schema 与稳定主键，由已审快照构图，验证查询、版本差异和逆向溯源。|
|T10 标准横屏 A4 Word 自动灌数导出|已有需重构|导出 104–112、128–337 和 §2.3。可编程生成横屏工艺书，未使用模板文件绑定，图片、数组、主材与分页存在差异。|定义模板版本和字段映射，测试缺键、列表扩展、嵌图、多板和审核阻断，跨端核验实际页数。|

### 5.2 L3 四大平台中台插件

|目标|状态|证据及差距|迁移建议|
|---|---|---|---|
|P1 模型管理|已有需重构|app 233–265、编排 146–328。单套连接设置、连通测试、可选回复。无多模型目录、路由、显存调度、持续健康检查或评测挂载。|注册内网冻结基座，按单卡资源约束路由，独立管理凭据、健康与评测。|
|P2 知识加工|已有需重构|图谱 6–185、519–533。已有建图及关键词检索，无标准解析、六库清洗入库、图谱版本对比、审签回流。|把构图与检索封装为工具，新增来源和版本审核，批准后再发布。|
|P3 数据集加工|完全缺口|生成 255–329 仅补样和写列表。无脱敏审批、OBB/OCR 清洗、黄金集、工具回归集与盲测隔离。|登记来源、授权、版本和分组，先隔离未确认样件，再建立可重建测试集。|
|P4 Skill 与智能体编排发布|已有需重构|编排 16–80、331–589、app 26–27。可复用工具意图和流程顺序，缺 MCP 注册、Skill 目录、Profile、版本发布及会话回放。|区分运行时插件与工艺 Skill，建立工具注册、版本回退和追加式会话事件。|

### 5.3 L4 多智能体矩阵

|目标|状态|证据及差距|迁移建议|
|---|---|---|---|
|A1 工艺编制|已有需重构|编排 386–497、图谱 328–518、app 268–283。已有固定串行规划与单独导出，成形、简化图和模具尚为示意或缺失。|先用支架与筒体两类合成输入贯通可独立调用的工具，保留人工确认点。|
|A2 工艺文档审查与四级审计|已有需重构|图谱 595–635、编排 497–537、导出 141。只查内存对象，不审实际成文，未验证修复成功。|将审查器与编制器分开，对照源数据复查最终文档，失败停止签发。|
|A3 知识问答与统计分析|已有需重构|图谱 175–185、编排 592–618。按关键词取模拟条文、回答当前单件，缺跨库统计、工艺对比及可验证引用。|保留检索基线，增加只读聚合、证据定位和统计口径。|
|A4 预算与成本估算|完全缺口|图谱 292–295、555–577 只有局部工时、质量及辅料估算。无单价、综合工时、工装摊销与金额汇总。|阶段二接入版本化费率，按批量、利用率、工时和模具分摊输出明细。|
|A5 仿真联动预留接口|完全缺口|app 72–298、编排 16–80、579–589 无异步仿真路由、工具或任务状态。|阶段一只定义提交、查状态、取消、结果引用、超时和幂等键，用模拟任务验约，暂不连接仿真器。|

**初审建议**　19 个整项目标中，已有可用 0 项，已有需重构 13 项，完全缺口 6 项。可直接抽取的函数见 §3.1。优先处理审核误报、未知材料回退、排料交叠和离线数据边界，再用脱敏或独立生成的样件验证 CLI 与 MCP 同输入同输出。依赖锁定、外部转换器、原生求解、Word 实际分页及模板来源仍待验证。本报告不替代里程碑验收。
