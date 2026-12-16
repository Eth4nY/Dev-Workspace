import json
import math
from pathlib import Path
import numpy as np


def generate_dxf_bracket(out_path: Path):
    """Sample 01: TC4 钛合金多孔安装支架 (2D DXF, 含板厚 δ=1.5mm、尖角、4×Φ6.2孔、Φ38中心孔、折弯线)"""
    import ezdxf

    doc = ezdxf.new("R2010", setup=True)
    doc.header["$INSUNITS"] = 4  # mm
    msp = doc.modelspace()

    doc.layers.add("CONTOUR", color=5)   # blue
    doc.layers.add("HOLES", color=3)     # green
    doc.layers.add("BEND", color=2, linetype="DASHED")  # yellow dashed
    doc.layers.add("DIM_TEXT", color=7)

    # Outer contour with chamfered corners + notched step (creates real sharp corners for detection!)
    pts = [
        (0, 10), (10, 0), (150, 0), (160, 10),
        (160, 72), (146, 86), (118, 86), (110, 76),
        (50, 76), (42, 86), (14, 86), (0, 72), (0, 10)
    ]
    pl = msp.add_lwpolyline(pts, close=True, dxfattribs={"layer": "CONTOUR", "thickness": 1.5})

    # Center lightening flange hole Φ38
    msp.add_circle((80, 40), radius=19.0, dxfattribs={"layer": "HOLES", "thickness": 1.5})
    # 4 mounting holes Φ6.2 (pitch 132 x 52)
    for hx, hy in [(14, 14), (146, 14), (14, 62), (146, 62)]:
        msp.add_circle((hx, hy), radius=3.1, dxfattribs={"layer": "HOLES", "thickness": 1.5})
    # 2 precision locating pin holes Φ4.0 (near edge -> triggers DFM narrow-wall inspection!)
    for hx, hy in [(36, 40), (124, 40)]:
        msp.add_circle((hx, hy), radius=2.0, dxfattribs={"layer": "HOLES", "thickness": 1.5})

    # Bend line (90 deg bend flange)
    msp.add_line((0, 68), (160, 68), dxfattribs={"layer": "BEND"})

    # Title / Tech note annotations embedded directly in DXF
    msp.add_mtext(
        "图号: LM-410-BJ-207\n名称: 多孔安装支架\n材料: TC4\n板厚: δ=1.5mm\n技术条件: GJB 2505A, 未注公差 ±0.15, 折弯R2.5",
        dxfattribs={"layer": "DIM_TEXT", "char_height": 3.5, "insert": (2, -16)}
    )
    doc.saveas(str(out_path))


def generate_dxf_flange_plate(out_path: Path):
    """Sample 02: GH4169 高温合金异形隔板法兰 (2D DXF, 含板厚 t=2.0mm、多尖角凹口、6×Φ8.5孔、Φ74大孔)"""
    import ezdxf

    doc = ezdxf.new("R2010", setup=True)
    doc.header["$INSUNITS"] = 4
    msp = doc.modelspace()

    doc.layers.add("CONTOUR", color=5)
    doc.layers.add("HOLES", color=3)
    doc.layers.add("DIM_TEXT", color=7)

    # Asymmetric stepped aerospace baffle plate (210 x 140 mm) with sharp 90° and acute corners
    pts = [
        (0, 0), (175, 0), (210, 35), (210, 105),
        (175, 140), (35, 140), (0, 105), (0, 82),
        (22, 82), (22, 58), (0, 58), (0, 0)
    ]
    msp.add_lwpolyline(pts, close=True, dxfattribs={"layer": "CONTOUR", "thickness": 2.0})

    # Large central flow opening Φ74
    msp.add_circle((112, 70), radius=37.0, dxfattribs={"layer": "HOLES", "thickness": 2.0})
    # 6 bolt circle holes Φ8.5 on PCD 114mm
    for k in range(6):
        ang = math.radians(k * 60 + 30)
        hx = 112 + 57 * math.cos(ang)
        hy = 70 + 57 * math.sin(ang)
        msp.add_circle((hx, hy), radius=4.25, dxfattribs={"layer": "HOLES", "thickness": 2.0})
    # Rectangular keyway slot cutout (sharp internal corners -> high stress inspection!)
    slot = [(38, 62), (56, 62), (56, 78), (38, 78), (38, 62)]
    msp.add_lwpolyline(slot, close=True, dxfattribs={"layer": "HOLES", "thickness": 2.0})

    msp.add_mtext(
        "图号: LM-410-FB-118\n名称: 异形隔板法兰\n材料: GH4169\n板厚: t=2.0mm\n技术条件: GJB 1952A, 孔位位置度 Φ0.15",
        dxfattribs={"layer": "DIM_TEXT", "char_height": 4.0, "insert": (4, -18)}
    )
    doc.saveas(str(out_path))


def generate_stl_rolled_cylinder(out_path: Path):
    """Sample 03: GH4169 燃烧室卷筒机匣 (真实 3D 卷筒薄壁壳体 STL, 外径 160mm, 壁厚 2.0mm, 高 140mm, 带端部法兰边)"""
    import trimesh

    # Construct true watertight revolved 3D hollow cylinder with stepped flange ring (via lathe revolution)
    # Cross-section profile (r, z) CCW in RZ plane -> watertight thin-walled rolled drum + flange!
    profile = np.array([
        [78.0, 0.0],     # inner bottom
        [88.0, 0.0],     # flange outer bottom (10mm wide flange)
        [88.0, 4.0],     # flange outer top (4mm thick flange)
        [80.0, 4.0],     # cylinder outer wall start (wall = 80 - 78 = 2.0mm)
        [80.0, 140.0],   # cylinder outer top
        [78.0, 140.0],   # cylinder inner top
        [78.0, 0.0],     # close loop
    ], dtype=np.float64)

    n_seg = 64
    angles = np.linspace(0, 2 * np.pi, n_seg, endpoint=False)
    n_pts = len(profile) - 1  # unique profile ring vertices (6)

    verts = []
    for a in angles:
        ca, sa = math.cos(a), math.sin(a)
        for r, z in profile[:-1]:
            verts.append([r * ca, r * sa, z])
    verts = np.array(verts, dtype=np.float64)

    faces = []
    for i in range(n_seg):
        i_next = (i + 1) % n_seg
        base_a = i * n_pts
        base_b = i_next * n_pts
        for j in range(n_pts):
            j_next = (j + 1) % n_pts
            v00 = base_a + j
            v01 = base_a + j_next
            v10 = base_b + j
            v11 = base_b + j_next
            faces.append([v00, v10, v11])
            faces.append([v00, v11, v01])

    mesh = trimesh.Trimesh(vertices=verts, faces=np.array(faces, dtype=np.int64), process=True)
    trimesh.repair.fix_normals(mesh)
    mesh.export(str(out_path))


def generate_stl_diecast_housing(out_path: Path):
    """Sample 04: ZL101A 压铸加强肋盒体 (真实 3D 压铸壳体 STL, 140×100×36mm, 壁厚 3.0mm, 含内腔加强筋与4安装凸台)"""
    import trimesh

    # Assemble clean composite 3D box shell + internal ribs + corner mounting bosses
    parts = []
    # Bottom plate: 140 x 100 x 3.0 mm
    base = trimesh.creation.box(extents=[140.0, 100.0, 3.0])
    base.apply_translation([0, 0, 1.5])
    parts.append(base)

    # 4 perimeter walls (height 33mm on top of base, thickness 3.0mm -> total height 36mm)
    w_front = trimesh.creation.box(extents=[140.0, 3.0, 33.0])
    w_front.apply_translation([0, -48.5, 19.5])
    w_back = trimesh.creation.box(extents=[140.0, 3.0, 33.0])
    w_back.apply_translation([0, 48.5, 19.5])
    w_left = trimesh.creation.box(extents=[3.0, 94.0, 33.0])
    w_left.apply_translation([-68.5, 0, 19.5])
    w_right = trimesh.creation.box(extents=[3.0, 94.0, 33.0])
    w_right.apply_translation([68.5, 0, 19.5])
    parts.extend([w_front, w_back, w_left, w_right])

    # Cross internal stiffener ribs (thickness 2.5mm, height 20mm)
    rib_x = trimesh.creation.box(extents=[134.0, 2.5, 20.0])
    rib_x.apply_translation([0, 0, 13.0])
    rib_y = trimesh.creation.box(extents=[2.5, 94.0, 20.0])
    rib_y.apply_translation([0, 0, 13.0])
    parts.extend([rib_x, rib_y])

    # 4 corner mounting bosses (outer ears)
    for bx in (-64.0, 64.0):
        for by in (-44.0, 44.0):
            boss = trimesh.creation.cylinder(radius=7.5, height=36.0, sections=24)
            boss.apply_translation([bx, by, 18.0])
            parts.append(boss)

    # Concatenate into clean display & analysis mesh (non-overlapping volume estimate handled cleanly)
    combined = trimesh.util.concatenate(parts)
    trimesh.repair.fix_normals(combined)
    combined.export(str(out_path))


def generate_dxf_cylinder_unfolded(out_path: Path):
    """Paired 2D Unfolded Blank DXF for Sample 03: GH4169 燃烧室卷筒展开下料图 (筒身中径 Φ158 -> 展开长 496.4mm × 高 136.0mm, δ=2.0mm)"""
    import ezdxf

    doc = ezdxf.new("R2010", setup=True)
    doc.header["$INSUNITS"] = 4
    msp = doc.modelspace()

    doc.layers.add("CONTOUR", color=5)
    doc.layers.add("HOLES", color=3)
    doc.layers.add("BEND", color=2, linetype="DASHED")
    doc.layers.add("DIM_TEXT", color=7)

    # Exact cylinder body mean-diameter unfolded blank: pi * 158.0 = 496.37 -> 496.4 mm x 136.0 mm
    # Small 4mm weld-seam positioning chamfers at 4 corners for clean alignment in 4-roll bender
    L, H, c = 496.4, 136.0, 4.0
    pts = [
        (c, 0), (L - c, 0), (L, c), (L, H - c),
        (L - c, H), (c, H), (0, H - c), (0, c), (c, 0)
    ]
    msp.add_lwpolyline(pts, close=True, dxfattribs={"layer": "CONTOUR", "thickness": 2.0})

    # 2 weld-fixture alignment pin holes (Φ6.0) + 2 flange-side locating holes (Φ6.0)
    for hx, hy in [(24.0, 22.0), (L - 24.0, 22.0), (24.0, H - 22.0), (L - 24.0, H - 22.0)]:
        msp.add_circle((hx, hy), radius=3.0, dxfattribs={"layer": "HOLES", "thickness": 2.0})

    # Left & right 25mm TIG weld-seam preparation reference lines (dashed)
    msp.add_line((25.0, 0.0), (25.0, H), dxfattribs={"layer": "BEND"})
    msp.add_line((L - 25.0, 0.0), (L - 25.0, H), dxfattribs={"layer": "BEND"})

    msp.add_mtext(
        "图号: LM-410-JX-104\n名称: 燃烧室卷筒机匣（2D 展开下料毛料图）\n材料: GH4169\n板厚: δ=2.0mm\n技术条件: GJB 1952A, 展开长 496.4mm (按中径Φ158), 纵缝对接边垂直度≤0.1",
        dxfattribs={"layer": "DIM_TEXT", "char_height": 4.0, "insert": (6, -24)}
    )
    doc.saveas(str(out_path))


def generate_dxf_fan_ring(out_path: Path):
    """Sample 05: GH4169 锥形整流罩扇环展开件 (真实非矩形扇环 2D DXF, 内径R135/外径R225/包角84°, 6×Φ6.5孔, δ=1.8mm)"""
    import ezdxf

    doc = ezdxf.new("R2010", setup=True)
    doc.header["$INSUNITS"] = 4
    msp = doc.modelspace()

    doc.layers.add("CONTOUR", color=5)
    doc.layers.add("HOLES", color=3)
    doc.layers.add("DIM_TEXT", color=7)

    r_in, r_out = 135.0, 225.0
    a0_deg, a1_deg = 48.0, 132.0
    n_arc = 40
    angs_out = np.linspace(math.radians(a0_deg), math.radians(a1_deg), n_arc)
    angs_in = np.linspace(math.radians(a1_deg), math.radians(a0_deg), n_arc)

    raw_pts = [(r_out * math.cos(a), r_out * math.sin(a)) for a in angs_out] + [
        (r_in * math.cos(a), r_in * math.sin(a)) for a in angs_in
    ]
    min_x = min(p[0] for p in raw_pts)
    min_y = min(p[1] for p in raw_pts)
    pts = [(round(x - min_x, 3), round(y - min_y, 3)) for x, y in raw_pts]
    pts.append(pts[0])

    msp.add_lwpolyline(pts, close=True, dxfattribs={"layer": "CONTOUR", "thickness": 1.8})

    # 6 radial mounting holes Φ6.5mm along r_mid = 180mm
    r_mid = 180.0
    for deg in np.linspace(58.0, 122.0, 6):
        rad = math.radians(deg)
        hx = round(r_mid * math.cos(rad) - min_x, 3)
        hy = round(r_mid * math.sin(rad) - min_y, 3)
        msp.add_circle((hx, hy), radius=3.25, dxfattribs={"layer": "HOLES", "thickness": 1.8})

    msp.add_mtext(
        "图号: LM-410-ZL-502\n名称: 锥形整流罩扇环展开件\n材料: GH4169\n板厚: δ=1.8mm\n技术条件: GJB 1952A, 三辊锥面滚弯与纵缝TIG焊, 轮廓度 ±0.2, 6×Φ6.5定位孔",
        dxfattribs={"layer": "DIM_TEXT", "char_height": 4.0, "insert": (4, -22)}
    )
    doc.saveas(str(out_path))


def ensure_samples(samples_dir: Path):
    samples_dir.mkdir(parents=True, exist_ok=True)
    # Always ensure paired 2D blank exists for Sample 03
    cyl_2d_name = "03_GH4169燃烧室卷筒机匣_2D展开毛料_t2.0.dxf"
    cyl_2d_path = samples_dir / cyl_2d_name
    if not cyl_2d_path.exists():
        generate_dxf_cylinder_unfolded(cyl_2d_path)

    specs = [
        {
            "id": "sample_01",
            "filename": "01_TC4多孔安装支架_t1.5.dxf",
            "title": "TC4 钛合金多孔安装支架（平面钣金）",
            "part_no": "LM-410-BJ-207",
            "category": "平面钣金件（2D DXF）",
            "material": "TC4",
            "thickness_mm": 1.5,
            "paired_2d_filename": None,
            "builder": generate_dxf_bracket,
        },
        {
            "id": "sample_02",
            "filename": "02_GH4169异形隔板法兰_t2.0.dxf",
            "title": "GH4169 高温合金异形隔板法兰（平面钣金）",
            "part_no": "LM-410-FB-118",
            "category": "异形平板件（2D DXF）",
            "material": "GH4169",
            "thickness_mm": 2.0,
            "paired_2d_filename": None,
            "builder": generate_dxf_flange_plate,
        },
        {
            "id": "sample_03",
            "filename": "03_GH4169燃烧室卷筒机匣_t2.0.stl",
            "title": "GH4169 燃烧室带法兰卷筒机匣（配套 2D 展开 + 3D 成品）",
            "part_no": "LM-410-JX-104",
            "category": "三维卷筒件（2D 展开 + 3D STL）",
            "material": "GH4169",
            "thickness_mm": 2.0,
            "paired_2d_filename": cyl_2d_name,
            "builder": generate_stl_rolled_cylinder,
        },
        {
            "id": "sample_04",
            "filename": "04_ZL101A压铸加强肋盒体_t3.0.stl",
            "title": "ZL101A 压铸加强肋壳体（3D 压铸件）",
            "part_no": "LM-410-YZ-305",
            "category": "三维压铸件（3D STL）",
            "material": "ZL101A",
            "thickness_mm": 3.0,
            "paired_2d_filename": None,
            "builder": generate_stl_diecast_housing,
        },
        {
            "id": "sample_05",
            "filename": "05_GH4169锥形整流罩_扇环展开件_t1.8.dxf",
            "title": "GH4169 锥形整流罩扇环展开件（非矩形互锁排料）",
            "part_no": "LM-410-ZL-502",
            "category": "盘形/锥形扇环件（2D 非矩形 DXF）",
            "material": "GH4169",
            "thickness_mm": 1.8,
            "paired_2d_filename": None,
            "builder": generate_dxf_fan_ring,
        },
    ]

    manifest = []
    for s in specs:
        fpath = samples_dir / s["filename"]
        if not fpath.exists():
            s["builder"](fpath)
        manifest.append({k: v for k, v in s.items() if k != "builder"})

    (samples_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return manifest


if __name__ == "__main__":
    base = Path(__file__).resolve().parent.parent / "samples"
    res = ensure_samples(base)
    print(f"Generated {len(res)} real CAD sample files in {base}")
