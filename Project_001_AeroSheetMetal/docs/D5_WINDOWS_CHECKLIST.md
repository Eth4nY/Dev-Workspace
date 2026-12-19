# D5 个人 Windows 办公端全量测试与桌面 Microsoft Word 分页验收清单

> 本文档用于 **W3-1 退出门槛 D5** 的跨端收口。所有路径均以当前仓库根目录（`git rev-parse --show-toplevel`）为基准，禁止在代码或文档中写入本机绝对路径。在个人 Windows 办公端完成本清单并确认全部通过前，严禁启动 W3-2。

## 1. 基线与前置信息

| 项目 | 预期值 |
| --- | --- |
| 代码基线提交 | `e44e3e4`（`feat(w3-1): add deterministic blank allowance, compact nesting payload, and A3 knowledge query`）及紧随其后的 `docs(w3-1)` 提交 |
| Python 版本 | `3.13.x`（锁版基线 `3.13.12`，须与 `pyproject.toml` 和 `requirements.lock.txt` 对齐） |
| 全量测试基线（Mac） | `244 passed`（14 个 L1 工具 / 20 个全工具 / 3 个标准 Skill / R1–R8 静态守卫全绿） |
| 模板 SHA-256 | `edf4620821aa3aa22abeabe473ed35de7f2287d0a22cf79441b112635664db59`（`Project_001_AeroSheetMetal/templates/航空发动机钣金工艺规程书_标准模板.docx`） |
| 待人工复核复利项 | `LOG-20261219-001`（Windows 文件锁与 P4 回放）、`LOG-20261219-003`（Windows 跨进程字节一致性） |

## 2. Windows 端同步与全量 `pytest` 验收步骤

在 Windows 办公机仓库根目录打开 PowerShell：

```powershell
# 1. 拉取最新基线（如已配置远端）并核对干净工作树
git fetch
git pull --ff-only
git log -2 --oneline
git status --short --branch

# 2. 准备虚拟环境（已有 .venv 可跳过；纯离线时使用本地 win_amd64 wheel 目录加 --no-index）
py -3.13 -m venv Project_001_AeroSheetMetal\.venv
Project_001_AeroSheetMetal\.venv\Scripts\python.exe -m pip install --require-hashes -r Project_001_AeroSheetMetal\requirements.lock.txt
Project_001_AeroSheetMetal\.venv\Scripts\python.exe -m pip install --no-deps --no-build-isolation -e Project_001_AeroSheetMetal

# 3. 运行全量回归测试（预期 244 passed）
Project_001_AeroSheetMetal\.venv\Scripts\python.exe -m pytest -v Project_001_AeroSheetMetal\tests

# 4. 验证工作树与编码卫生
git diff --check
git status --short --branch
```

## 3. 双试点件 `.docx` 获取与预期指纹

两份验收文件默认输出在被 `.gitignore` 屏蔽的 `Project_001_AeroSheetMetal/tmp/d5_preview/` 下（不入库）。Windows 端可通过以下任一方式获取：

- **方式 A（推荐直接核验 Mac 生成件）**：将 Mac 端 `Project_001_AeroSheetMetal/tmp/d5_preview/` 下的两份 `.docx` 拷贝至 Windows 本机同一路径，用 `Get-FileHash -Algorithm SHA256` 核对与下表完全一致后用桌面版 Microsoft Word 打开。
- **方式 B（Windows 本机现场复现生成）**：在仓库根运行下方单段命令在 Windows 侧现场生成两份 `.docx`（注：Windows 与 macOS 默认字体/Pillow 渲染像素可能存在细微差异，XML 结构、水印、估算标注、工序卡数与 `0` 残余占位符必须 100% 一致）：

```powershell
@'
import hashlib, sys
from pathlib import Path
from zipfile import ZipFile
import ezdxf
from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut, BRepAlgoAPI_Fuse
from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder
from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer
from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt

proj = Path("Project_001_AeroSheetMetal")
sys.path.insert(0, str(proj / "src"))
from aerosheet import (
    audit_process_plan, compute_blank_allowance, export_gated_docx,
    optimize_sheet_nesting, parse_dxf_2d, parse_step_3d,
    plan_process_from_kg, project_hlr_section,
)

out_dir = proj / "tmp" / "d5_preview"
out_dir.mkdir(parents=True, exist_ok=True)

# 1. TC4 多孔支架（compact 排料 + 4 工序卡）
dxf_path = out_dir / "pilot_bracket_tc4.dxf"
doc = ezdxf.new("R2010")
doc.header["$INSUNITS"] = 4
msp = doc.modelspace()
msp.add_lwpolyline([(0, 0), (160, 0), (160, 86), (0, 86)], close=True)
for cx, cy in [(20, 20), (80, 20), (140, 20), (20, 66), (80, 66), (140, 66)]:
    msp.add_circle((cx, cy), radius=4.0)
msp.add_lwpolyline([(50, 35), (110, 35), (110, 43), (50, 43)], close=True)
doc.saveas(dxf_path)

parsed_b = parse_dxf_2d(str(dxf_path), material="TC4", thickness_mm=1.5)
nest_b = optimize_sheet_nesting(
    parsed_b["outer"], holes=parsed_b["circle_holes"] + parsed_b["slot_cutouts"],
    sheet_w_mm=1000.0, sheet_h_mm=500.0, margin_mm=10.0, kerf_mm=4.0,
    allow_rotation=True, response_mode="compact",
)
plan_b = plan_process_from_kg(
    parsed_b, material="TC4", part_no="SYN-BRK-W31",
    part_name="合成TC4多孔折弯支架（W3-1验收件）", revision_id="w3-1-bracket-01",
    nesting_layout=nest_b, run_mode="synthetic",
)["plan"]
audit_b = audit_process_plan(plan_b)
docx_b = out_dir / "pilot_bracket_tc4_w3_1.docx"
export_gated_docx(plan_b, audit_b, str(docx_b), parsed=parsed_b, nesting=nest_b)

# 2. GH4169 带翻边筒体（精密翻边展长 + 焊缝/成形余量 + HLR 半剖 + compact 排料 + 7 工序卡）
step_path = out_dir / "pilot_flanged_cylinder_gh4169.step"
ax = gp_Ax2(gp_Pnt(0, 0, 0), gp_Dir(0, 0, 1))
solid = BRepAlgoAPI_Cut(
    BRepAlgoAPI_Fuse(
        BRepPrimAPI_MakeCylinder(ax, 80.0, 140.0).Shape(),
        BRepPrimAPI_MakeCylinder(ax, 88.0, 2.0).Shape(),
    ).Shape(),
    BRepPrimAPI_MakeCylinder(ax, 78.0, 140.0).Shape(),
).Shape()
writer = STEPControl_Writer()
writer.Transfer(solid, STEPControl_AsIs)
writer.Write(str(step_path))

parsed_c = parse_step_3d(str(step_path), material="GH4169")
cyl_blank = compute_blank_allowance(parsed_c, weld_allowance_mm=3.0, forming_allowance_mm=2.0)
parsed_c2 = dict(parsed_c, developed_blank=cyl_blank["developed_blank"])
hlr_c = project_hlr_section(str(step_path))
nest_c = optimize_sheet_nesting(
    cyl_blank["developed_blank"], sheet_w_mm=1250.0, sheet_h_mm=1000.0,
    margin_mm=10.0, kerf_mm=4.0, allow_rotation=True, response_mode="compact",
)
plan_c = plan_process_from_kg(
    parsed_c2, material="GH4169", part_no="SYN-CYL-W31",
    part_name="合成GH4169带翻边筒体（W3-1验收件）", revision_id="w3-1-cylinder-01",
    nesting_layout=nest_c, hlr_projection=hlr_c, run_mode="synthetic",
)["plan"]
audit_c = audit_process_plan(plan_c)
docx_c = out_dir / "pilot_flanged_cylinder_gh4169_w3_1.docx"
export_gated_docx(plan_c, audit_c, str(docx_c), parsed=parsed_c2, nesting=nest_c, hlr=hlr_c)

for p in (docx_b, docx_c):
    raw = p.read_bytes()
    with ZipFile(p) as zf:
        xml = "\n".join(zf.read(n).decode("utf-8", errors="ignore") for n in zf.namelist() if n.endswith(".xml"))
    print(p.name, len(raw), hashlib.sha256(raw).hexdigest(), "residual=", xml.count("{{") + xml.count("{%"))
'@ | Project_001_AeroSheetMetal\.venv\Scripts\python.exe -
```

### Mac 侧最新生成基线（`e44e3e4`）

| 试点件文件（相对路径） | 体积（bytes） | SHA-256 | 工序卡数 | 预期总页数 | 嵌入 PNG 数 | 残余占位符 |
| --- | ---: | --- | ---: | ---: | ---: | ---: |
| `Project_001_AeroSheetMetal/tmp/d5_preview/pilot_bracket_tc4_w3_1.docx` | `100,485` | `5e91767db6ea363bb80c1d0a32e210160465eaa7277e47de5762089b30eccbd1` | 4 | 7（封面+目录+主材排料+4卡） | 5（1 排料 + 4 简图） | 0 |
| `Project_001_AeroSheetMetal/tmp/d5_preview/pilot_flanged_cylinder_gh4169_w3_1.docx` | `252,055` | `4c8e65773945e79ff6a1f84d4e16b5bf91430ed689aa79a53a7eddfcec417e62` | 7 | 10（封面+目录+主材排料+7卡） | 8（1 排料 + 7 HLR 半剖） | 0 |

## 4. 桌面版 Microsoft Word 逐页人工核验表（须由人工填写留档）

> 须使用**桌面版 Microsoft Word**（非 WPS / 非浏览器预览）分别打开两份 `.docx`，逐页核对后将结果回填下表（全部零缺陷方可宣布 D5 与 W3-1 正式结项）：

### 环境记录
- Windows 版本：`[待填]`
- Microsoft Word 版本与内部版本号（文件 → 账户 → 关于 Word）：`[待填]`
- Windows 全量 `pytest -v` 结果：`[待填：如 244 passed in XXs]`

### 逐页检查项（每项须为「通过 / 0 缺陷」）

| 检查项 | 试点件 1（`pilot_bracket_tc4_w3_1.docx`） | 试点件 2（`pilot_flanged_cylinder_gh4169_w3_1.docx`） | 验收标准 |
| --- | --- | --- | --- |
| 页面方向与尺寸 | `[ ]` | `[ ]` | 全文横屏 A4，无异常竖屏或边距溢出 |
| 实际总页数 | `[ ]`（预期 7 页） | `[ ]`（预期 10 页） | 与封面/页脚总页数完全一致，无多出空白页 |
| 封面与页眉非生产水印 | `[ ]` | `[ ]` | 封面与页眉清晰显示红色加粗「合成验证数据·非生产签发」 |
| 第 2 页工序目录表 | `[ ]` | `[ ]` | 4 道 / 7 道工序齐全，无跨页断行撕裂 |
| 第 3 页主材/量具/辅料与排料图 | `[ ]` | `[ ]` | 辅料定额与利用率带「（估算）」，排料图清晰含孔/板框无裁切；筒体含翻边与余量说明 |
| 工序卡逐页分页（第 4 页起） | `[ ]`（第 4–7 页，4 卡） | `[ ]`（第 4–10 页，7 卡） | 每页严格对应 1 张工序卡，抬头与卡片不分离 |
| 工序简图 / HLR 半剖图清晰度 | `[ ]`（4 张支架简图） | `[ ]`（7 张 HLR 半剖图） | 图像完整无遮挡、无红叉、尺寸标注可读 |
| 页码连续性与零残余占位符 | `[ ]` | `[ ]` | 页码连续无错页，全文肉眼无 `{{` / `{%` / 模板提示残留 |
| 漏卡 / 截断 / 错页计数 | 漏卡 `0` / 截断 `0` / 错页 `0` | 漏卡 `0` / 截断 `0` / 错页 `0` | 全部须为 `0` |

## 5. D5 通过后收口动作
1. 将上方实测数据与结论回填本文件，同步更新 `Project_001_AeroSheetMetal/docs/WAVE3_PLAN.md`、`Program_01_大项目总纲.md` 及 `01_全局复利与踩坑日志.md` 中 `LOG-20261219-001` / `LOG-20261219-003` 的 Windows 复验勾选框。
2. 确认无新增未忽略文件后提交至 `main`，即可按 `WAVE3_PLAN.md` 向用户确认启动 **W3-2**。
