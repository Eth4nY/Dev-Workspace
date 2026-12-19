"""Local provenance declarations. Registration records human approval, it does not redact CAD."""

import json
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile

from aerosheet.contracts import SCHEMA_VERSION

ROOT = Path(__file__).resolve().parents[2]
_ASSETS = ROOT / "data" / "read_only_assets.json"


class UnregisteredSampleError(ValueError):
    """No complete, matching declaration exists for this file."""


def read_only_assets():
    manifest = json.loads(_ASSETS.read_text(encoding="utf-8"))
    root = ROOT / manifest["legacy_root"]
    relative = Path(manifest["spec_template"])
    template = ROOT / relative
    directory = ROOT / "templates"
    if (root.parent != ROOT or root.resolve() != root or directory.resolve() != directory
            or relative.is_absolute() or ".." in relative.parts or template.resolve() != template
            or not template.is_relative_to(directory) or template.suffix != ".docx"
            or template.is_relative_to(root)):
        raise ValueError("Invalid asset manifest")
    return root, template


def _within(path, directory):
    # Also protect case-insensitive volumes when an alias uses different casing.
    return tuple(p.casefold() for p in path.parts[:len(directory.parts)]) == tuple(
        p.casefold() for p in directory.parts)


def input_path(path):
    archive, _ = read_only_assets()
    original = Path(path).absolute()
    if _within(original, archive):
        raise ValueError("Access to forbidden archive")
    target = original.resolve()
    if _within(target, archive):
        raise ValueError("Access to forbidden archive")
    return target


def output_path(path, suffix, *, extra_read_only=()):
    target = input_path(path)
    original = Path(path).absolute()
    protected = (ROOT / "templates", _ASSETS, *extra_read_only)
    if (any(_within(target, root) or _within(original, root) for root in protected)
            or target.suffix.lower() != suffix
            or (target.exists() and target.stat().st_nlink > 1)):
        raise ValueError("Invalid output path or read-only baseline")
    return target


def load_registry(registry_path):
    path = input_path(registry_path) if registry_path else None
    if not path or not path.exists():
        return {"schema_version": SCHEMA_VERSION, "samples": []}
    try:
        bundle = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise UnregisteredSampleError("Unreadable sample registry") from exc
    if (not isinstance(bundle, dict) or bundle.get("schema_version") != SCHEMA_VERSION
            or not isinstance(bundle.get("samples"), list)
            or not all(isinstance(item, dict) for item in bundle["samples"])):
        raise UnregisteredSampleError("Invalid registry format")
    return bundle


def _complete(entry):
    return all(isinstance(entry.get(k), str) and entry[k].strip()
               for k in ("name", "category", "source", "desensitization"))


def register_sample(sample_path, registry_path, *, name, category, source, desensitization):
    target = output_path(registry_path, ".json")
    sample = input_path(sample_path)
    entry = dict(name=name, category=category, source=source, desensitization=desensitization,
                 filename=sample.name, sha256=sha256(sample.read_bytes()).hexdigest())
    if not _complete(entry) or sample.resolve() == target:
        raise UnregisteredSampleError("Require distinct registry and full provenance declaration")
    registry = load_registry(target)
    if entry not in registry["samples"]:
        registry["samples"].append(entry)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(registry, ensure_ascii=False, indent=2) + "\n",
                          encoding="utf-8", newline="\n")
    return entry


def verify_sample_registered(sample_path, registry_path):
    path = input_path(sample_path)
    digest = sha256(path.read_bytes()).hexdigest()
    for entry in load_registry(registry_path)["samples"]:
        if (entry.get("filename") == path.name and entry.get("sha256") == digest
                and _complete(entry)):
            return entry
    raise UnregisteredSampleError("Unregistered sample or SHA-256 mismatch")


def atomic_write(target, data):
    target.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=target.parent, delete_on_close=False) as temp:
        temp.write(data)
        temp.close()
        Path(temp.name).replace(target)
