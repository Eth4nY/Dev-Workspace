"""Offline discovery and constrained Cordis patch compilation for the pinned host."""

from copy import deepcopy
from hashlib import sha256
import json
import re

from jsonschema import Draft202012Validator

from aerosheet import mcp_tools
from aerosheet.contracts import SIMULATION_JOB_SCHEMA, TOOL_VERSION

from .contracts import BOOL, POSITIVE, TEXT, array, metadata, record, result_schema
from .model_registry import (DEFAULT_MODEL, PROVIDER_CONFIG, PROVIDERS, local_url,
                             manage_offline_models, valid_label)

SERVER = {"type": "string", "pattern": "^[A-Za-z0-9_-]{1,32}$"}
LOADING = {"enum": ["eager", "on-demand"]}
_CATEGORIES = {
    "record_session_event": "P4_session_replay", "replay_session": "P4_session_replay",
    "parse_dxf_2d": "T1_parsing", "parse_step_3d": "T1_parsing",
    "compute_blank_allowance": "T2_measurement",
    "query_process_knowledge": "T9_knowledge_kg", "summarize_knowledge_stats": "T9_knowledge_kg",
    "resolve_material": "T2_measurement",
    "optimize_sheet_nesting": "T4_nesting", "validate_sheet_layout": "T4_nesting",
    "project_hlr_section": "T5_hlr",
    "audit_process_plan": "T8_audit", "authorize_spec_export": "T8_audit",
    "validate_knowledge_db": "T9_knowledge_kg", "plan_process_from_kg": "T9_knowledge_kg",
    "export_gated_docx": "T10_docx_export", "manage_offline_models": "P1_model_ops",
}
_TOOL = record(name=TEXT, description=TEXT, tool_version=TEXT, category=TEXT, dsh_tool_name=TEXT,
               dsh_public_name=TEXT,
               inputSchema={"type": "object"}, outputSchema={"type": "object"})
_SKILL = record(skill_id=TEXT, version=TEXT, target_component=TEXT, steps=array(TEXT, 1),
                input_contract={"type": "object"}, output_contract={"type": "object"},
                mandatory_audit={"const": True}, requires_l1_gate_for_export={"const": True})
_STATES = SIMULATION_JOB_SCHEMA["properties"]["status"]["enum"]
_HOOK = record(non_blocking={"const": True}, states={"const": _STATES},
               schema={"const": SIMULATION_JOB_SCHEMA})
REGISTRY_RESULT = result_schema("get_tool_skill_registry", server_name=SERVER, tools=array(_TOOL, 14),
                                skills=array(_SKILL, 3), simulation_async_hook=_HOOK)
REGISTRY_RESULT["properties"]["tools"].update({
    "if": {"contains": {"properties": {"category": {"pattern": "^P[0-9]"}}}},
    "then": {"minItems": 20},
})


def _skills(tools):
    tail = ["optimize_sheet_nesting", "validate_sheet_layout", "audit_process_plan",
            "authorize_spec_export", "export_gated_docx"]
    for part, target, head in (
        ("bracket_2d", "支架/加强件", ["parse_dxf_2d", "plan_process_from_kg"]),
        ("cylinder_3d", "筒体/环形件", ["parse_step_3d", "project_hlr_section", "plan_process_from_kg"]),
    ):
        yield dict(skill_id=f"skill_{part}_process_plan", version="1.0.0", target_component=target,
                   steps=head + tail, mandatory_audit=True, requires_l1_gate_for_export=True,
                   input_contract=tools[head[0]]["inputSchema"],
                   output_contract=tools[tail[-1]]["outputSchema"])

    steps = ["validate_knowledge_db", "query_process_knowledge", "summarize_knowledge_stats"]
    yield dict(skill_id="skill_a3_knowledge_qa_analytics", version="1.0.0",
               target_component="6大专业库与工艺知识图谱", steps=steps,
               mandatory_audit=True, requires_l1_gate_for_export=True,
               input_contract=tools[steps[0]]["inputSchema"],
               output_contract=tools[steps[-1]]["outputSchema"])


def _check_options(server_name, include_platform_tools):
    if not isinstance(server_name, str) or not re.fullmatch(SERVER["pattern"], server_name):
        raise ValueError("Invalid serverName")
    if type(include_platform_tools) is not bool:
        raise ValueError("Expected boolean include_platform_tools")


def _public_name(server, raw):
    """Mirror publicToolName in the locked client for long or normalized names."""
    joined = f"mcp__{server}__{raw}"
    clean = re.sub(r"[^A-Za-z0-9_-]", "_", joined)
    if clean == joined and len(clean) <= 64:
        return joined
    digest = sha256(f"{server}\0{raw}".encode()).hexdigest()[:12]
    return f"{clean[:51]}_{digest}"


def get_tool_skill_registry(*, server_name="aerosheet", include_platform_tools=True):
    """Describe the requested catalog without changing the caller's live dispatch table."""
    _check_options(server_name, include_platform_tools)
    tools = {d["name"]: d for d in mcp_tools.list_tools()
             if include_platform_tools or d["name"] in mcp_tools.BUILTIN_NAMES}
    if include_platform_tools:
        from .mcp_bridge import register_tools

        def preview(*args, **kwargs):
            descriptor = mcp_tools.describe_tool(*args, **kwargs)
            name = descriptor["name"]
            if tools.setdefault(name, deepcopy(descriptor)) != descriptor:
                raise ValueError("Conflicting platform tool")

        register_tools(preview)
    for name, item in tools.items():
        item.update(tool_version=TOOL_VERSION, category=_CATEGORIES.get(name, "P4_registry_ops"),
                    dsh_tool_name=f"mcp__{server_name}__{name}",
                    dsh_public_name=_public_name(server_name, name))
    hook = dict(non_blocking=True, states=_STATES[:], schema=deepcopy(SIMULATION_JOB_SCHEMA))
    return dict(metadata("get_tool_skill_registry"), server_name=server_name, tools=list(tools.values()),
                skills=list(_skills(tools)), simulation_async_hook=hook)


_LOCK = dict(commit_sha="d87fa15ef2c744cab21b4684eb7bd3d882c36a39", license="MIT")
_CWD = "${WORKSPACE_ROOT}/Project_001_AeroSheetMetal"
_COMMAND = "${AEROSHEET_PYTHON_BIN}"
_ARGS = ["-m", "aerosheet.mcp_server"]
_ENV = dict(PYTHONPATH=_CWD + "/src", PYTHONUTF8="1")
_EXT_ENV = dict(_ENV, AEROSHEET_TOOL_PROVIDERS="aerosheet_platform.mcp_bridge")
_SKILL_PROVIDER = dict(providerName="aerosheet-skills", includeDefaultRoots=False,
                       customSkillDirs=[_CWD + "/skills"])
_TIMEOUT = {**POSITIVE, "maximum": 2147483647}
_CLIENT = record(transport={"const": "stdio"}, serverName=SERVER, command={"const": _COMMAND},
                 args={"const": _ARGS}, cwd={"const": _CWD}, env={"enum": [_ENV, _EXT_ENV]},
                 toolCallTimeoutMs=_TIMEOUT, startupTimeoutMs=_TIMEOUT, closeTimeoutMs=_TIMEOUT,
                 expandTemplates={"const": False}, failOnStartupError={"const": True}, toolLoading=LOADING)
_OVERRIDES = (
    ("llm-pi-ai", record(providers=PROVIDERS)),
    ("agent-default-model", DEFAULT_MODEL),
    ("skill-filesystem", {"const": _SKILL_PROVIDER}),
)
_CHECKS = ["lock", "governance_guard", "stdio", "providers", "default_model", "skill_roots",
           "cordis_patch", "no_absolute_paths", "no_proxies", "no_plaintext_keys"]
_REPORT = dict(valid=BOOL, checks={"const": _CHECKS}, errors=array(TEXT))
VALIDATION_RESULT = result_schema("validate_dsh_offline_config", **_REPORT)


_MCP_NAME = "@deepseek-ai/dsh-mcp-client"
_MCP_NODE = record(id={"type": "string", "pattern": "^mcp-[A-Za-z0-9_-]{1,32}$"},
                   name={"const": _MCP_NAME}, config=_CLIENT)
_ENTRIES = {"type": "array", "minItems": 4, "maxItems": 4, "prefixItems": [
    *(record(id={"const": key}, config=schema) for key, schema in _OVERRIDES),
    record(insert={**array(_MCP_NODE, 1), "maxItems": 1}),
]}
_BODY = result_schema(
    "export_dsh_offline_bundle", dsh_lock_ref={"const": _LOCK}, dsh_mcp_client=_CLIENT,
    dsh_llm_provider=PROVIDER_CONFIG, dsh_skill_provider={"const": _SKILL_PROVIDER},
    cordis_patch_entries=_ENTRIES, cordis_patch_yaml=TEXT,
)

BUNDLE_RESULT = deepcopy(_BODY)
BUNDLE_RESULT["properties"]["validation"] = {"const": dict(valid=True, checks=_CHECKS, errors=[])}
BUNDLE_RESULT["required"].append("validation")


def _flow(config):
    # JSON flow mappings are valid YAML 1.2. Quote all user data and sort keys.
    return json.dumps(config, sort_keys=True, allow_nan=False)


def _patch(client, llm, skills):
    configs = ({"providers": llm["providers"]}, llm["default_model"], skills)
    overrides = [dict(id=key, config=deepcopy(config))
                 for (key, _), config in zip(_OVERRIDES, configs, strict=True)]
    mcp = dict(id="mcp-" + client["serverName"], name=_MCP_NAME, config=deepcopy(client))
    lines = []
    for node in overrides:
        lines.extend([f"- id: {node['id']}", f"  config: {_flow(node['config'])}"])
    lines.extend(["- insert:", f"    - id: {mcp['id']}", f"      name: '{mcp['name']}'",
                  f"      config: {_flow(mcp['config'])}"])
    return [*overrides, {"insert": [mcp]}], "\n".join(lines) + "\n"


def _provider_errors(llm):
    providers = llm["providers"]
    default = llm["default_model"]
    found = False
    for route, profile in providers.items():
        if not local_url(profile["baseURL"]):
            yield "dsh_llm_provider.providers: invalid offline baseURL or proxy port"
        labels = [route, profile["displayName"], profile["apiKeyEnv"]]
        seen = set()
        for model in profile["models"]:
            labels.extend([model["id"], model["name"]])
            if model["id"] in seen:
                yield "providers: duplicate model id"
            seen.add(model["id"])
            if any(type(model[k]) is not int for k in ("contextWindow", "maxTokens")):
                yield "providers: integer token limits required"
        if not all(map(valid_label, labels)):
            yield "providers: invalid identifier or credential reference"
        if route == default["provider"] and default["model"] in seen:
            found = True
    if not found:
        yield "default_model: missing provider or model"


def _check_bundle(bundle, schema):
    errors = []
    # Only schema-owned field names are safe in diagnostics. Provider keys are user data.
    for error in Draft202012Validator(schema).iter_errors(bundle):
        path = list(error.path)
        if "providers" in path:
            i = path.index("providers") + 1
            path[i:i+1] = ["*"]
        location = ".".join(map(str, path)) or "bundle"
        reason = "unexpected field (proxy/secret or unknown)" if error.validator == "additionalProperties" else error.validator
        errors.append(f"{location}: {reason}")
    if not errors:
        client = bundle["dsh_mcp_client"]
        llm = bundle["dsh_llm_provider"]
        if not re.fullmatch(SERVER["pattern"], client["serverName"]):
            errors.append("invalid serverName")
        if any(type(v) is not int for k, v in client.items() if k.endswith("TimeoutMs")):
            errors.append("stdio: integer timeouts required")
        errors.extend(_provider_errors(llm))
        entries, yaml = _patch(client, llm, bundle["dsh_skill_provider"])
        if entries != bundle["cordis_patch_entries"]:
            errors.append("cordis_patch_entries: inconsistent plugin config")
        if yaml != bundle["cordis_patch_yaml"]:
            errors.append("cordis_patch_yaml: inconsistent or noncanonical patch")
    return dict(valid=not errors, errors=sorted(set(errors)), checks=_CHECKS[:])


def validate_dsh_offline_config(bundle):
    """Accept only the closed offline export format. Never echo untrusted values."""
    return dict(metadata("validate_dsh_offline_config"), **_check_bundle(bundle, BUNDLE_RESULT))


def export_dsh_offline_bundle(*, server_name="aerosheet", models=None, required_vram_tier="16GB",
                              tool_loading="eager", include_platform_tools=True):
    _check_options(server_name, include_platform_tools)
    if tool_loading not in LOADING["enum"]:
        raise ValueError("Invalid toolLoading")
    client = dict(transport="stdio", serverName=server_name, command=_COMMAND, args=_ARGS[:], cwd=_CWD,
                  env=(_EXT_ENV if include_platform_tools else _ENV).copy(), toolCallTimeoutMs=60000,
                  startupTimeoutMs=30000, closeTimeoutMs=5000, expandTemplates=False,
                  failOnStartupError=True, toolLoading=tool_loading)
    llm = manage_offline_models(models, required_vram_tier=required_vram_tier)["dsh_provider_config"]
    skills = deepcopy(_SKILL_PROVIDER)
    entries, yaml = _patch(client, llm, skills)
    bundle = dict(metadata("export_dsh_offline_bundle"), dsh_lock_ref=_LOCK.copy(), dsh_mcp_client=client,
                  dsh_llm_provider=llm, dsh_skill_provider=skills, cordis_patch_entries=entries,
                  cordis_patch_yaml=yaml)
    result = _check_bundle(bundle, _BODY)
    if not result["valid"]:
        raise ValueError(result["errors"])
    return dict(bundle, validation=result)
