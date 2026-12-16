"""Deterministic aerospace sheet-metal alloy registry (R2/R4).

Replaces silent TC4/4.43 fallback observed in legacy_demo/engine/cad_parser.py:6-32,222-223.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from aerosheet.contracts import AUDIT_STATUS_C2_MAP, AuditStatus, make_meta


class UnknownMaterialError(ValueError):
    """Raised when strict material resolution encounters an unregistered alloy."""


@dataclass(frozen=True)
class AlloySpec:
    grade: str
    family: str
    density_g_cm3: float
    requires_antioxidation_before_hot_forming: bool


# Versioned 4-family aerospace sheet-metal alloy registry (Wave 1 baseline)
ALLOY_REGISTRY: dict[str, AlloySpec] = {
    # Titanium alloys
    "TC4": AlloySpec("TC4", "titanium", 4.43, True),
    "TC1": AlloySpec("TC1", "titanium", 4.50, True),
    "TA15": AlloySpec("TA15", "titanium", 4.45, True),
    # Nickel-based superalloys
    "GH4169": AlloySpec("GH4169", "nickel_superalloy", 8.24, False),
    "GH3030": AlloySpec("GH3030", "nickel_superalloy", 8.40, False),
    "GH536": AlloySpec("GH536", "nickel_superalloy", 8.28, False),
    # Stainless steels
    "0CR18NI9": AlloySpec("0Cr18Ni9", "stainless_steel", 7.93, False),
    "1CR18NI9TI": AlloySpec("1Cr18Ni9Ti", "stainless_steel", 7.90, False),
    # Aluminum alloys
    "2A12": AlloySpec("2A12", "aluminum", 2.78, False),
    "5A06": AlloySpec("5A06", "aluminum", 2.64, False),
    "6061": AlloySpec("6061", "aluminum", 2.70, False),
}


def resolve_material(grade: str | None) -> dict[str, Any]:
    """Deterministically resolve an alloy grade without ever falling back to TC4 (R4)."""
    normalized_raw = (grade or "").strip()
    lookup_key = normalized_raw.upper()

    if lookup_key in ALLOY_REGISTRY:
        spec = ALLOY_REGISTRY[lookup_key]
        status = AuditStatus.PASS.value
        return {
            **make_meta(tool_name="resolve_material", unit="g/cm3"),
            "status": status,
            "c2_status": AUDIT_STATUS_C2_MAP[status],
            "known": True,
            "material": spec.grade,
            "density_g_cm3": spec.density_g_cm3,
            "family": spec.family,
            "requires_antioxidation_before_hot_forming": spec.requires_antioxidation_before_hot_forming,
            "requires_manual_review": False,
            "error_code": None,
            "message": f"Resolved registered alloy {spec.grade} ({spec.family}).",
        }

    status = AuditStatus.UNKNOWN.value
    return {
        **make_meta(tool_name="resolve_material", unit="g/cm3"),
        "status": status,
        "c2_status": AUDIT_STATUS_C2_MAP[status],
        "known": False,
        "material": normalized_raw,
        "density_g_cm3": None,
        "family": None,
        "requires_antioxidation_before_hot_forming": None,
        "requires_manual_review": True,
        "error_code": "UNKNOWN_MATERIAL_GRADE",
        "message": (
            f"Unregistered or empty material grade '{normalized_raw}'. "
            "Silent fallback to TC4 is prohibited (R4); manual confirmation required."
        ),
    }


def resolve_material_strict(grade: str | None) -> dict[str, Any]:
    """Resolve an alloy grade or raise UnknownMaterialError if unregistered."""
    result = resolve_material(grade)
    if not result["known"]:
        raise UnknownMaterialError(result["message"])
    return result
