"""Validate frozen model declarations and compile local provider routes without I/O."""

from copy import deepcopy
from ipaddress import IPv4Address, IPv4Network
import re
from urllib.parse import urlsplit

from jsonschema import Draft202012Validator

from .contracts import BOOL, POSITIVE, array, metadata, record, result_schema

TIERS = ("8GB", "16GB", "24GB", "48GB", "80GB")
TIER = {"enum": list(TIERS)}
ROUTE = {"type": "string", "pattern": "^[a-z0-9][a-z0-9_-]{0,31}$"}
ENV_NAME = {"type": "string", "pattern": "^[A-Za-z_][A-Za-z0-9_]*$"}
_DEFAULT_API_KEY_ENV = "AEROSHEET_LOCAL_LLM_API_KEY"
MODEL_ID = {"type": "string", "pattern": r"^[\w-][\w.+-]*(?:/[\w-][\w.+-]*)*(?::[\w.-]+)?$"}
DISPLAY = {"type": "string", "pattern": r"^[\w(（][\w .+()（）-]*$"}
MODALITIES = {"enum": [["text"], ["text", "image"]]}
URL = {"type": "string", "pattern": r"^https?://[a-zA-Z0-9.:\[\]-]+(?:/[\w.-]+)*/?$"}
MODEL = record(model_id=MODEL_ID, display_name=DISPLAY,
               engine={"enum": ["vllm", "ollama", "sglang", "openai_compatible"]},
               route_key=ROUTE, base_url=URL, vram_tier=TIER, context_window=POSITIVE,
               max_tokens=POSITIVE, modalities=MODALITIES, frozen_weights={"const": True},
               offline_verified=BOOL, proxy_disabled={"const": True})
MODEL["properties"]["api_key_env"] = ENV_NAME
MODELS = {"anyOf": [array(MODEL, 1), {"type": "null"}]}
PROVIDER_MODEL = record(id=MODEL_ID, name=DISPLAY, contextWindow=POSITIVE, maxTokens=POSITIVE,
                        input=MODALITIES, reasoningEfforts={"const": False})
PROFILE = record(displayName=DISPLAY, api={"const": "openai-completions"},
                 baseURL=URL, apiKeyEnv=ENV_NAME, models=array(PROVIDER_MODEL, 1))
PROVIDERS = {"type": "object", "minProperties": 1, "propertyNames": ROUTE, "additionalProperties": PROFILE}
DEFAULT_MODEL = record(provider=ROUTE, model=MODEL_ID)
PROVIDER_CONFIG = record(providers=PROVIDERS, default_model=DEFAULT_MODEL)
MODEL_RESULT = result_schema("manage_offline_models", models=array(MODEL, 1), recommended_model=MODEL,
                             dsh_provider_config=PROVIDER_CONFIG)

_PRIVATE = tuple(map(IPv4Network, ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")))
_LOCAL_NAME = re.compile(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+(?:local|internal|lan)")


def local_url(value):
    """Use the exact network allowlist, without DNS resolution or proxy discovery."""
    if not re.fullmatch(URL["pattern"], value):
        return False
    try:
        url = urlsplit(value)
        host = url.hostname
        if not host or url.port in (0, 10808) or ".." in url.path.split("/"):
            return False
        if not re.fullmatch(r"(?:\[::1\]|[a-zA-Z0-9.-]+)(?::[0-9]+)?", url.netloc):
            return False
        if host in ("localhost", "127.0.0.1", "::1") or _LOCAL_NAME.fullmatch(host):
            return True
        address = IPv4Address(host)
        return any(address in net for net in _PRIVATE)
    except ValueError:
        return False


def valid_label(value):
    return (not any(ord(c) < 32 for c in value)
            and not re.search(r":0*10808\b", value)
            and not re.search(r"(?i)(?:^|[_./-])(?:https?|all|no)?_?proxy(?:$|[_./-])", value))


def _examples():
    # Synthetic declarations. Verification here refers only to these offline fixtures.
    return [
        dict(model_id=key, display_name=f"Local {tier}", engine=engine, route_key=key,
             base_url=url, vram_tier=tier, context_window=32768, max_tokens=4096,
             modalities=inputs, frozen_weights=True, offline_verified=True, proxy_disabled=True)
        for tier, key, engine, url, inputs in (
            ("16GB", "local16", "vllm", "http://127.0.0.1:8000/v1", ["text"]),
            ("16GB", "vision16", "ollama", "http://localhost:11434/v1", ["text", "image"]),
            ("48GB", "vision48", "sglang", "http://gpu48.internal:8000/v1", ["text", "image"]),
            ("80GB", "vision80", "vllm", "http://gpu80.lan:8000/v1", ["text", "image"]),
        )
    ]


def _catalog(models):
    rows = _examples() if models is None else deepcopy(models)
    if not Draft202012Validator(array(MODEL, 1)).is_valid(rows):
        raise ValueError("Invalid model declaration or unsupported field")
    seen, routes, route_env = set(), {}, {}
    for row in rows:
        key = row["route_key"]
        if not local_url(row["base_url"]) or not all(valid_label(v) for v in row.values() if isinstance(v, str)):
            raise ValueError("Invalid offline endpoint or model label")
        if any(type(row[k]) is not int for k in ("context_window", "max_tokens")):
            raise ValueError("Expected integer token limits")
        identity = (key, row["model_id"])
        endpoint = (row["engine"], row["base_url"])
        if identity in seen or routes.setdefault(key, endpoint) != endpoint:
            raise ValueError("Duplicate model or conflicting provider route")
        if "api_key_env" in row:
            env = row["api_key_env"]
            if route_env.setdefault(key, env) != env:
                raise ValueError("Conflicting api_key_env declarations for one provider route")
        seen.add(identity)
    rows.sort(key=lambda m: (-TIERS.index(m["vram_tier"]), m["route_key"], m["model_id"]))
    return rows, route_env


def manage_offline_models(models=None, *, required_vram_tier=None, require_vision=False,
                          only_verified=True, default_route_key=None):
    """Prefer the largest eligible single-card tier, then route key and model id."""
    if required_vram_tier is not None and required_vram_tier not in TIERS:
        raise ValueError("Invalid VRAM tier")
    if type(require_vision) is not bool or type(only_verified) is not bool:
        raise ValueError("Expected boolean routing filters")
    rows, route_env = _catalog(models)
    ceiling = TIERS.index(required_vram_tier or TIERS[-1])
    eligible = [m for m in rows if TIERS.index(m["vram_tier"]) <= ceiling
                and (not require_vision or "image" in m["modalities"])
                and (not only_verified or m["offline_verified"])]
    selected = next((m for m in eligible if default_route_key is None or m["route_key"] == default_route_key), None)
    if selected is None:
        raise ValueError("No eligible offline model for requested filters and route")
    providers = {}
    for m in eligible:
        profile = providers.setdefault(m["route_key"], dict(
            displayName=m["display_name"], api="openai-completions", baseURL=m["base_url"],
            apiKeyEnv=route_env.get(m["route_key"], _DEFAULT_API_KEY_ENV), models=[]))
        profile["models"].append(dict(id=m["model_id"], name=m["display_name"],
                                      contextWindow=m["context_window"], maxTokens=m["max_tokens"],
                                      input=m["modalities"][:], reasoningEfforts=False))
    default = dict(provider=selected["route_key"], model=selected["model_id"])
    return dict(metadata("manage_offline_models"), models=rows, recommended_model=deepcopy(selected),
                dsh_provider_config=dict(providers=providers, default_model=default))
