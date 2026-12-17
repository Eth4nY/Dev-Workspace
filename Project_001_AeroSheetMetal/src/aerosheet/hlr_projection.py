"""Orthographic side HLR and meridional section of a registered ring."""

from hashlib import sha256
from io import BytesIO
import math
from pathlib import Path

from jsonschema import Draft202012Validator

from aerosheet.contracts import HLR_SECTION_SCHEMA, make_meta
from aerosheet.sample_registry import atomic_write, output_path
from aerosheet.step_parser import read_ring, subshapes


def _lines(shapes, project):
    from OCP.BRepAdaptor import BRepAdaptor_Curve
    from OCP.BRepLib import BRepLib
    from OCP.GCPnts import GCPnts_UniformDeflection
    from OCP.TopAbs import TopAbs_EDGE
    from OCP.TopoDS import TopoDS

    lines = set()
    for shape in shapes:
        if shape.IsNull():
            continue
        BRepLib.BuildCurves3d_s(shape)
        for edge in subshapes(shape, TopAbs_EDGE):
            curve = BRepAdaptor_Curve(TopoDS.Edge_s(edge))
            samples = GCPnts_UniformDeflection(curve, 0.01)
            if not samples.IsDone():
                raise ValueError("Cannot discretize projected edge")
            points = []
            for i in range(1, samples.NbPoints() + 1):
                p = tuple(round(n, 7) or 0.0 for n in project(samples.Value(i)))
                if not points or p != points[-1]:
                    points.append(p)
            if len(points) >= 2:
                lines.add(min(tuple(points), tuple(reversed(points))))
    return [[list(p) for p in line] for line in sorted(lines)]


def _hatch(section):
    from shapely.geometry import LineString
    from shapely.ops import polygonize, unary_union

    wall = unary_union([p for p in polygonize(section) if p.centroid.x > 0])
    if wall.is_empty:
        raise ValueError("Section did not enclose a wall")
    left, bottom, right, top = wall.bounds
    pitch = max(top - bottom, right - left) / 45
    lines = []
    for i in range(math.floor((bottom - right) / pitch), math.ceil((top - left) / pitch)):
        b = i * pitch
        diagonal = LineString([(left, left + b), (right, right + b)])
        cut = diagonal.intersection(wall)
        for segment in getattr(cut, "geoms", [cut]):
            if segment.length > 1e-7:
                lines.append([[round(x, 7), round(y, 7)] for x, y in segment.coords])
    return lines


def _project(shape, dims, view, normal):
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Section
    from OCP.HLRAlgo import HLRAlgo_Projector
    from OCP.HLRBRep import HLRBRep_Algo, HLRBRep_HLRToShape
    from OCP.gp import gp_Ax2, gp_Dir, gp_Pln, gp_Pnt, gp_Vec

    def direction(values):
        if (len(values) != 3 or any(type(n) not in (int, float) or not math.isfinite(n)
                                     for n in values) or math.hypot(*values) < 1e-10):
            raise ValueError("Invalid direction")
        return gp_Dir(*values)

    origin = gp_Pnt(*dims["axis_origin_mm"])
    up = direction(dims["axis_direction"])
    if view is None:
        # Project +Y into the transverse plane, with +X as a pole fallback.
        ref = gp_Dir(0, 1, 0) if abs(up.Y()) < 0.99 else gp_Dir(1, 0, 0)
        look = up.Crossed(ref).Crossed(up)
    else:
        look = direction(view)
    cut = direction(normal) if normal is not None else look
    if abs(up.Dot(look)) > 1e-9 or not look.IsParallel(cut, 1e-9):
        raise ValueError("Half-section requires a side view normal to the axial plane")
    right = look.Crossed(up)
    frame = gp_Ax2(origin, look.Reversed(), right)
    algo = HLRBRep_Algo()
    algo.Add(shape)
    algo.Projector(HLRAlgo_Projector(frame))
    algo.Update()
    algo.Hide()
    result = HLRBRep_HLRToShape(algo)

    def xy(p):
        return p.X(), p.Y()

    def local(p):
        v = gp_Vec(origin, p)
        return v.Dot(gp_Vec(right)), v.Dot(gp_Vec(up))

    visible = _lines([result.VCompound(), result.OutLineVCompound()], xy)
    hidden = _lines([result.HCompound(), result.OutLineHCompound()], xy)
    section = BRepAlgoAPI_Section(shape, gp_Pln(origin, cut))
    if not section.IsDone() or not visible or not hidden:
        raise ValueError("Incomplete HLR or section")
    edges = _lines([section.Shape()], local)
    points = [p for line in visible + edges for p in line]
    xs, ys = zip(*points)
    return dict(view_direction=list(look.Coord()), section_plane_normal=list(cut.Coord()),
                bbox_2d=[min(xs), min(ys), max(xs), max(ys)],
                visible_edge_count=len(visible), hidden_edge_count=len(hidden),
                section_edge_count=len(edges), visible_polylines=visible, hidden_polylines=hidden,
                section_polylines=edges, hatch_polylines=_hatch(edges))


def _annotations(dims):
    return dict(section="A-A", barrel=f"Φ{dims['barrel_outer_diameter_mm']:g}",
                inner=f"Φ{dims['inner_diameter_mm']:g}", outer=f"Φ{dims['outer_diameter_mm']:g}",
                height=f"H={dims['height_mm']:g}", thickness=f"δ={dims['thickness_mm']:g}")


def projection_matches(projection, geometry):
    if not Draft202012Validator(HLR_SECTION_SCHEMA).is_valid(projection):
        return False
    if projection["revision_id"] != geometry.get("revision_id"):
        return False
    if any(projection[k + "_edge_count"] != len(projection[k + "_polylines"])
           for k in ("visible", "hidden", "section")):
        return False
    try:
        return projection["annotations"] == _annotations(geometry)
    except (KeyError, TypeError, ValueError):
        return False


def project_hlr_section(step_path, *, view_direction=None, section_plane_normal=None,
                        out_png_path=None, sample_registry_path=None, strict_registry=False):
    shape, digest, dims = read_ring(step_path, sample_registry_path, strict_registry)
    vectors = _project(shape, dims, view_direction, section_plane_normal)
    notes = _annotations(dims)
    data = dict(**make_meta(tool_name="project_hlr_section", source="occt_hlr_section"),
                revision_id=digest, annotations=notes, **vectors, png_sha256=None, png_bytes=0)
    if out_png_path is not None:
        target = output_path(out_png_path, ".png")
        if target == Path(step_path).resolve():
            raise ValueError("Cannot overwrite input")
        stream = BytesIO()
        render_hlr_section_png(data, stream)
        png = stream.getvalue()
        atomic_write(target, png)
        data.update(png_bytes=len(png), png_sha256=sha256(png).hexdigest())
    return data


def render_hlr_section_png(hlr_data, target, *, op_label=None):
    """Clip side lines at the axis and draw only the positive half of the cut."""
    from PIL import Image, ImageDraw, ImageFont
    from shapely.geometry import LineString, box

    data = hlr_data
    notes = data["annotations"]
    xmin, ymin, xmax, ymax = data["bbox_2d"]
    image = Image.new("RGB", (1800, 1100), "white")
    pen = ImageDraw.Draw(image)
    ink, blue, dim = "#132e44", "#087579", "#36556c"
    font = ImageFont.load_default(size=35)
    small = ImageFont.load_default(size=29)
    scale = min(1140 / (xmax - xmin), 760 / (ymax - ymin))

    def xy(x, y):
        return 865 + scale * x, 556 - scale * (y - (ymax + ymin) / 2)

    def dashed(a, b, pattern, color):
        length = math.dist(a, b)
        if not length:
            return
        dx, dy = ((q - p) / length for p, q in zip(a, b))
        offset = i = 0
        while offset < length:
            end = min(length, offset + pattern[i % len(pattern)])
            if i % 2 == 0:
                pen.line((a[0] + dx * offset, a[1] + dy * offset,
                          a[0] + dx * end, a[1] + dy * end), fill=color, width=3)
            offset, i = end, i + 1

    pen.text((55, 28), f"{op_label or 'HLR'}    /    HALF SECTION   {notes['section']}", ink, font)
    pen.text((1745, 28), "DIMENSIONS   /   mm", blue, font, anchor="ra")
    pen.line((55, 88, 1745, 88), blue, 4)
    clip = box(xmin - 1, ymin - 1, 0, ymax + 1)
    for kind in ("hidden", "visible"):
        for line in data[kind + "_polylines"]:
            clipped = LineString(line).intersection(clip)
            for part in getattr(clipped, "geoms", [clipped]):
                if part.length == 0:
                    continue
                pixels = [xy(*p) for p in part.coords]
                if kind == "visible":
                    pen.line(pixels, ink, 6)
                else:
                    for a, b in zip(pixels, pixels[1:]):
                        dashed(a, b, (15, 9), dim)
    for kind, color, weight in (("hatch", blue, 2), ("section", ink, 5)):
        for line in data[kind + "_polylines"]:
            if min(x for x, y in line) >= 0:
                pen.line([xy(*p) for p in line], color, weight)
    left, top = xy(xmin, ymax)
    right, bottom = xy(xmax, ymin)
    dashed((865, top - 42), (865, bottom + 42), (42, 9, 6, 9), blue)

    # Draw diameter glyphs as strokes, independent of host fonts.
    def diameter(x, y, label):
        pen.ellipse((x, y + 4, x + 26, y + 30), outline=dim, width=3)
        pen.line((x + 13, y, x + 13, y + 34), dim, 3)
        pen.text((x + 35, y - 2), label[1:], dim, font)

    y = bottom + 70
    for x, sign in [(left, 1), (right, -1)]:
        pen.line((x, bottom + 10, x, y + 12), dim, 2)
        pen.polygon([(x, y), (x + sign * 23, y - 6), (x + sign * 23, y + 6)], dim)
    pen.line((left, y, right, y), dim, 2)
    diameter(817, y + 10, notes["outer"])
    x = right + 90
    for y, sign in [(top, 1), (bottom, -1)]:
        pen.line((right + 10, y, x + 12, y), dim, 2)
        pen.polygon([(x, y), (x - 6, y + sign * 23), (x + 6, y + sign * 23)], dim)
    pen.line((x, top, x, bottom), dim, 2)
    pen.text((x + 24, 535), notes["height"], dim, font)
    for i, (label, key) in enumerate([("BARREL", "barrel"), ("BORE", "inner"), ("WALL", "thickness")]):
        y = 350 + 140 * i
        pen.text((55, y), label, blue, small)
        if key == "thickness":
            pen.text((55, y + 43), "t" + notes[key][1:], dim, font)
        else:
            diameter(55, y + 43, notes[key])
    if hasattr(target, "write"):
        image.save(target, format="PNG")
    else:
        stream = BytesIO()
        image.save(stream, format="PNG")
        atomic_write(output_path(target, ".png"), stream.getvalue())
