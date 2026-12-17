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
    root = (ROOT / manifest["root"]).resolve()
    template = (root / manifest["spec_template"]).resolve()
    if root.parent != ROOT or not template.is_relative_to(root):
        raise ValueError("Invalid asset manifest")
    return root, template


def output_path(path, suffix):
    target = Path(path).resolve()
    if (target == _ASSETS.resolve() or target.is_relative_to(read_only_assets()[0])
            or target.suffix.lower() != suffix
            or (target.exists() and target.stat().st_nlink > 1)):
        raise ValueError("Invalid output path or read-only baseline")
    return target


def load_registry(registry_path):
    if not registry_path or not Path(registry_path).exists():
        return {"schema_version": SCHEMA_VERSION, "samples": []}
    try:
        bundle = json.loads(Path(registry_path).read_text(encoding="utf-8"))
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
    sample = Path(sample_path)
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
    path = Path(sample_path)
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
