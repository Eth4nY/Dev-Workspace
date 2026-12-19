"""Exact STEP properties for one coaxial, constant-bore ring, optionally end-flanged."""

from hashlib import sha256
from io import BytesIO
import math
from pathlib import Path

from aerosheet.contracts import make_meta
from aerosheet.materials import resolve_material
from aerosheet.sample_registry import UnregisteredSampleError, input_path, verify_sample_registered


def subshapes(shape, kind):
    from OCP.TopExp import TopExp_Explorer

    explorer = TopExp_Explorer(shape, kind)
    while explorer.More():
        yield explorer.Current()
        explorer.Next()


def read_ring(path, registry, strict):
    from OCP.BRepCheck import BRepCheck_Analyzer
    from OCP.IFSelect import IFSelect_RetDone
    from OCP.STEPControl import STEPControl_Reader
    from OCP.TopAbs import TopAbs_SOLID

    path = input_path(path)
    try:
        raw = path.read_bytes()
        digest = sha256(raw).hexdigest()
        if strict and verify_sample_registered(path, registry)["sha256"] != digest:
            raise UnregisteredSampleError("STEP changed during registration check")
        reader = STEPControl_Reader()
        if (not raw or reader.ReadStream(path.name, BytesIO(raw)) != IFSelect_RetDone
                or not reader.TransferRoots()):
            raise ValueError("Invalid STEP file")
        solids = list(subshapes(reader.OneShape(), TopAbs_SOLID))
        if len(solids) != 1 or not BRepCheck_Analyzer(solids[0]).IsValid():
            raise ValueError("Expected one valid STEP solid")
        solid = solids[0]
        return solid, digest, _measure(solid)
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError("Unreadable STEP or invalid geometry") from exc


def _measure(solid):
    from OCP.Bnd import Bnd_Box
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.BRepBndLib import BRepBndLib
    from OCP.BRepGProp import BRepGProp
    from OCP.GeomAbs import GeomAbs_Cylinder, GeomAbs_Plane
    from OCP.GProp import GProp_GProps
    from OCP.TopAbs import TopAbs_FACE
    from OCP.TopoDS import TopoDS
    from OCP.gp import gp_Lin, gp_Vec

    bounds = Bnd_Box()
    BRepBndLib.AddOptimal_s(solid, bounds, False, False)
    box = bounds.Get()
    sizes = [round(box[i + 3] - box[i], 9) for i in range(3)]
    surface, volume = GProp_GProps(), GProp_GProps()
    BRepGProp.SurfaceProperties_s(solid, surface)
    BRepGProp.VolumeProperties_s(solid, volume)
    area, vol = surface.Mass(), volume.Mass()
    if not all(math.isfinite(n) and n > 0 for n in [area, vol, *sizes]):
        raise ValueError("Invalid STEP properties")

    axis = None
    spans = {}
    for face in subshapes(solid, TopAbs_FACE):
        surf = BRepAdaptor_Surface(TopoDS.Face_s(face))
        if surf.GetType() == GeomAbs_Plane:
            continue
        if surf.GetType() != GeomAbs_Cylinder:
            raise ValueError("Only straight cylindrical walls are supported")
        cyl = surf.Cylinder()
        direction = cyl.Axis().Direction()
        if axis is None:
            if max(direction.Coord(), key=abs) < 0:
                direction.Reverse()
            axis = gp_Lin(cyl.Location(), direction)
        if (not direction.IsParallel(axis.Direction(), 1e-8)
                or axis.Distance(cyl.Location()) > 1e-6):
            raise ValueError("Non-coaxial STEP faces")
        limits = spans.setdefault(round(cyl.Radius(), 9), [])
        for v in (surf.FirstVParameter(), surf.LastVParameter()):
            point = surf.Value(surf.FirstUParameter(), v)
            limits.append(gp_Vec(axis.Location(), point).Dot(gp_Vec(axis.Direction())))
    if len(spans) not in (2, 3):
        raise ValueError("Expected a hollow ring with at most one flange")
    inner, barrel, *flange = sorted(spans)
    outer = max(spans)
    low, high = min(spans[inner]), max(spans[inner])
    height = round(high - low, 9)
    flange_height = round(max(spans[outer]) - min(spans[outer]), 9) if flange else 0
    # Reject partial cylinders, stepped bores and other shapes the blank cannot represent.
    expected = math.pi * ((barrel**2 - inner**2) * height + (outer**2 - barrel**2) * flange_height)
    if (inner <= 0 or height <= flange_height or not math.isclose(expected, vol, rel_tol=1e-8)
            or (flange and min(abs(min(spans[outer]) - low), abs(max(spans[outer]) - high)) > 1e-6)):
        raise ValueError("Unsupported cylinder profile")
    base = axis.Location().Translated(gp_Vec(axis.Direction()) * low)
    return dict(bbox_w_mm=sizes[0], bbox_h_mm=sizes[1], bbox_z_mm=sizes[2],
                part_family="flanged_cylinder" if flange else "cylinder_ring",
                axis_direction=list(axis.Direction().Coord()), axis_origin_mm=list(base.Coord()),
                outer_diameter_mm=2 * outer, barrel_outer_diameter_mm=2 * barrel,
                flange_outer_diameter_mm=2 * outer if flange else None,
                inner_diameter_mm=2 * inner, height_mm=height, thickness_mm=round(barrel - inner, 9),
                total_surface_area_mm2=area, total_surface_area_m2=area / 1e6,
                volume_mm3=vol, volume_cm3=vol / 1000)


def parse_step_3d(step_path, *, material=None, sample_registry_path=None, strict_registry=False):
    _, digest, dims = read_ring(step_path, sample_registry_path, strict_registry)
    alloy = resolve_material(material)
    density = alloy["density_g_cm3"]
    mean = (dims["barrel_outer_diameter_mm"] + dims["inner_diameter_mm"]) / 2
    length, width = math.pi * mean, dims["height_mm"]
    blank = dict(mean_diameter_mm=mean, unfolded_length_mm=length, unfolded_width_mm=width,
                 outer=[[0, 0], [length, 0], [length, width], [0, width]], holes=[],
                 is_estimated=True)
    return dict(**make_meta(tool_name="parse_step_3d", source="occt_step"), **dims,
                revision_id=digest, filename=Path(step_path).name, developed_blank=blank,
                material=alloy["material"], material_status=alloy["status"], density_g_cm3=density,
                error_code=alloy["error_code"], mass_g=dims["volume_cm3"] * density if density else None)
