"""Neutral-axis development from tangent lengths and explicit allowance inputs."""

import math

from aerosheet.audit import synthetic_label
from aerosheet.contracts import compute_payload_hash, make_meta
from aerosheet.materials import resolve_material


def compute_blank_allowance(geometry=None, *, mode=None, thickness_mm=None, flat_segments_mm=None,
                            bends=None, width_mm=None, forming_allowance_mm=None, material=None,
                            parameter_basis=None, inner_diameter_mm=None, barrel_outer_diameter_mm=None,
                            height_mm=None, flange_outer_diameter_mm=None, k_factor=None,
                            flange_bend_radius_mm=None, flange_k_factor=None, weld_allowance_mm=None):
    """Straight segments terminate at tangency. Width is optional for length-only work."""
    geometry = {} if geometry is None else geometry
    if material is None:
        material = geometry.get("material") or None
    alloy = resolve_material(material)
    if (geometry.get("material") and alloy["known"]
            and alloy["material"] != resolve_material(geometry["material"])["material"]):
        raise ValueError("Conflicting material")
    geometry_estimate = bool(geometry.get("is_estimated")) or synthetic_label(geometry.get("source"))
    mode = mode or geometry.get("part_family")
    if mode is None:
        if bends is not None or flat_segments_mm is not None:
            mode = "bracket_bend"
        elif flange_outer_diameter_mm is not None or geometry.get("flange_outer_diameter_mm") is not None:
            mode = "flanged_cylinder"
        else:
            mode = "cylinder_ring"
    flange_inputs = (flange_outer_diameter_mm, flange_k_factor, flange_bend_radius_mm)
    cylinder_inputs = (inner_diameter_mm, barrel_outer_diameter_mm, height_mm, k_factor, weld_allowance_mm)
    if mode != "flanged_cylinder" and any(v is not None for v in flange_inputs):
        raise ValueError("Unexpected flange parameters")
    if mode == "bracket_bend":
        if geometry or any(v is not None for v in cylinder_inputs):
            raise ValueError("Unexpected cylinder parameters")
    elif any(v is not None for v in (bends, flat_segments_mm, width_mm)):
        raise ValueError("Unexpected bracket parameters")

    basis = parameter_basis or {}
    kind = basis.get("basis_type", "fallback_default")
    if kind not in ("certified_standard", "fallback_default", "synthetic_reference"):
        raise ValueError("Unknown parameter basis")
    ref = basis.get("standard_ref", "").strip()
    certified = kind == "certified_standard" and bool(ref) and not synthetic_label(ref)
    provenance = {}

    def number(key, value, default=None, *, maximum=None, positive=False):
        measured = key in geometry and geometry[key] is not None
        if measured:
            if value is not None and value != geometry[key]:
                raise ValueError(f"Conflicting dimension {key}")
            value = geometry[key]
        fallback = value is None
        if fallback:
            value = default
        if (type(value) not in (float, int) or not math.isfinite(value) or value < 0
                or (positive and value == 0) or (maximum is not None and value > maximum)):
            raise ValueError(f"Invalid or missing {key}")
        provenance[key] = dict(value=value, basis_type="fallback_default" if fallback else kind,
                               standard_ref="" if fallback else ref,
                               source="default" if fallback else ("geometry" if measured else "explicit"),
                               is_estimated=fallback or not certified or (measured and geometry_estimate))
        return value

    t = number("thickness_mm", thickness_mm, positive=True)
    forming = number("forming_allowance_mm", forming_allowance_mm, 0.0)
    summary = dict(forming_allowance_mm=forming)
    details = []
    mean = None
    if mode == "bracket_bend":
        if not bends or not flat_segments_mm or len(flat_segments_mm) != len(bends) + 1:
            raise ValueError("Require one more flat segment than bends")
        straight = math.fsum(number(f"flat_segments_mm[{i}]", v, positive=True)
                             for i, v in enumerate(flat_segments_mm))
        for i, bend in enumerate(bends):
            key = f"bends[{i}]."
            angle = number(key + "bend_angle_deg", bend.get("bend_angle_deg"), maximum=180, positive=True)
            radius = number(key + "inner_radius_mm", bend.get("inner_radius_mm"))
            k = number(key + "k_factor", bend.get("k_factor"), 0.42, maximum=1)
            details.append(dict(bend_angle_deg=angle, inner_radius_mm=radius, k_factor=k,
                                bend_allowance_mm=math.radians(angle) * (radius + k * t)))
        arc = math.fsum(d["bend_allowance_mm"] for d in details)
        length = straight + arc + forming
        width = number("width_mm", width_mm, positive=True) if width_mm is not None else None
        summary.update(flat_length_mm=straight, bend_allowance_mm=arc)
        formula = "L = sum(flat) + sum(radians(angle) * (R + K*t)) + forming"
    elif mode in ("cylinder_ring", "flanged_cylinder"):
        inner = number("inner_diameter_mm", inner_diameter_mm, positive=True)
        barrel = number("barrel_outer_diameter_mm", barrel_outer_diameter_mm, positive=True)
        height = number("height_mm", height_mm, positive=True)
        if not math.isclose(barrel - inner, 2*t, abs_tol=1e-8, rel_tol=0):
            raise ValueError("Inconsistent barrel wall thickness")
        k = number("k_factor", k_factor, 0.5, maximum=1)
        weld = number("weld_allowance_mm", weld_allowance_mm, 0.0)
        mean = inner + 2*k*t
        length = math.pi * mean + weld
        summary.update(circumference_mm=math.pi * mean, weld_allowance_mm=weld)
        formula = "L = pi*(D_inner + 2*K*t) + weld. "
        if mode == "flanged_cylinder":
            flange = number("flange_outer_diameter_mm", flange_outer_diameter_mm, positive=True)
            radius = number("flange_bend_radius_mm", flange_bend_radius_mm, 2*t)
            kf = number("flange_k_factor", flange_k_factor, 0.42, maximum=1)
            # Overall height includes the end wall. Radial overhang starts at barrel OD.
            axial = height - t - radius
            radial = (flange - barrel)/2 - radius
            if flange <= barrel or min(axial, radial) < 0:
                raise ValueError("Flange dimensions cannot accommodate tangent lengths")
            arc = math.pi/2 * (radius + kf*t)
            width = axial + arc + radial + forming
            summary.update(barrel_straight_mm=axial, flange_arc_mm=arc, flange_straight_mm=radial,
                           flange_developed_mm=arc + radial)
            formula += "W = H-t-Rf + pi/2*(Rf+Kf*t) + (D_flange-D_barrel)/2-Rf + forming"
        else:
            if geometry.get("flange_outer_diameter_mm") is not None:
                raise ValueError("Unexpected flange on a plain ring")
            width = height + forming
            summary.update(barrel_straight_mm=height)
            formula += "W = H + forming"
    else:
        raise ValueError("Unsupported blank mode")

    unknown = material is not None and not alloy["known"]
    estimated = unknown or geometry_estimate or any(p["is_estimated"] for p in provenance.values())
    blank = None if width is None else dict(
        mean_diameter_mm=mean, unfolded_length_mm=length, unfolded_width_mm=width,
        outer=[[0, 0], [length, 0], [length, width], [0, width]], holes=[],
        is_estimated=estimated, allowance_summary=summary)
    result = dict(mode=mode, material=alloy["material"], material_status=alloy["status"],
                  status="unknown" if unknown else "pass", error_code=alloy["error_code"] if unknown else None,
                  unfolded_length_mm=length, unfolded_width_mm=width, formula=formula,
                  allowance_summary=summary, bend_details=details, parameter_provenance=provenance,
                  developed_blank=blank)
    return dict(**make_meta(tool_name="compute_blank_allowance", is_estimated=estimated),
                revision_id=compute_payload_hash(result), **result)
