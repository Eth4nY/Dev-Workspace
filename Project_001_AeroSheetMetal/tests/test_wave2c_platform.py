"""Wave 2C offline public contracts and process isolation."""

import ast
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator
from test_mcp_c3_parity import PROJECT_ROOT, SRC_ROOT, handshake, offline_env, request, rpc

from aerosheet import mcp_tools
from aerosheet.contracts import SIMULATION_JOB_SCHEMA, tool_json
from aerosheet.sample_registry import output_path


def test_layer_boundaries():
    for package in ("aerosheet", "aerosheet_platform"):
        banned = {"legacy_demo", "flask", "dsh", "cordis"}
        files = list((SRC_ROOT / package).rglob("*.py"))
        assert files
        if package == "aerosheet":
            banned.add("aerosheet_platform")
        for path in files:
            source = path.read_bytes().decode()
            assert "\r" not in source and "127.0.0.1:10808" not in source
            assert not re.search(r"""['"](?:/(?:Users|home|tmp|private|opt|etc)/|[A-Za-z]:[\\/])""", source)
            for node in ast.walk(ast.parse(source)):
                if isinstance(node, ast.Import):
                    assert all(set(a.name.split(".")).isdisjoint(banned) for a in node.names)
                if isinstance(node, ast.ImportFrom):
                    assert set((node.module or "").split(".")).isdisjoint(banned)
                    assert all(a.name not in banned for a in node.names)
                if package == "aerosheet" and isinstance(node, ast.Constant) and isinstance(node.value, str):
                    assert not any(word in node.value.lower() for word in banned), path
    with pytest.raises(ValueError):
        output_path(PROJECT_ROOT / "legacy_demo" / "blocked.json", ".json")


def test_duplicate_tool_cannot_replace_builtin():
    def resolve_material(grade):
        return {}
    with pytest.raises(ValueError):
        mcp_tools.register_tool(resolve_material, {"type": "object"}, "duplicate", {"grade": "string"})
    assert len(mcp_tools.list_tools()) == 14
    assert mcp_tools.call_tool("resolve_material", {"grade": "TC4"})["known"]


@pytest.mark.parametrize("tier", ["16GB", "48GB", "80GB"])
def test_offline_routing(tier):
    from aerosheet_platform import manage_offline_models
    result = manage_offline_models(required_vram_tier=tier)
    assert result["recommended_model"]["vram_tier"] == tier
    assert result["governance_guard"] == {
        "model_role": "orchestration_and_commentary_only", "frozen_weights_only": True,
        "can_override_deterministic_values": False, "can_override_audit_status": False,
        "requires_l1_gate_for_export": True,
    }
    config = result["dsh_provider_config"]
    assert {p["apiKeyEnv"] for p in config["providers"].values()} == {"AEROSHEET_LOCAL_LLM_API_KEY"}
    selected = config["default_model"]
    assert selected["model"] == result["recommended_model"]["model_id"]
    assert selected["provider"] in config["providers"]
    assert result == manage_offline_models(list(reversed(result["models"])), required_vram_tier=tier)


@pytest.mark.parametrize("change", [
    {"base_url": url} for url in (
        "https://api.openai.com/v1", "http://8.8.8.8:8000/v1", "http://127.0.0.1:10808",
        "http://a:b@localhost/v1", "socks5://localhost", "http://169.254.1.1",
        "http://host.internal.evil", "http://localhost/v1?token=x", "http://127.0.0.1:010808",
        "http://evil.com\\@box.local", "http://[::1]evil.local/v1", "http://172.32.0.1",
    )
] + [{"http_proxy": "x"}, {"proxy": {}}, {"api_key": "x"}, {"token": "x"}, {"secret": "x"},
     {"frozen_weights": False}, {"proxy_disabled": False}, {"context_window": True},
     {"api_key_env": "bad-var"}, {"display_name": "/tmp/weights"}, {"route_key": "Bad"}, {"model_id": "127.0.0.1:10808"}])
def test_reject_unsafe_models_even_if_filtered(change):
    from aerosheet_platform import manage_offline_models
    model = manage_offline_models()["models"][0]
    with pytest.raises(ValueError):
        manage_offline_models([{**model, "offline_verified": False, **change}])


def test_route_shares_one_explicit_api_key_env_across_models():
    from aerosheet_platform import manage_offline_models
    first = dict(manage_offline_models()["models"][0], model_id="a", vram_tier="16GB")
    second = dict(first, model_id="b", api_key_env="LOCAL_VLLM_API_KEY")
    result = manage_offline_models([first, second])
    assert result == manage_offline_models([second, first])
    profile = result["dsh_provider_config"]["providers"][first["route_key"]]
    assert profile["apiKeyEnv"] == "LOCAL_VLLM_API_KEY"
    assert [model["id"] for model in profile["models"]] == ["a", "b"]
    with pytest.raises(ValueError, match="api_key_env"):
        manage_offline_models([dict(first, api_key_env="OTHER_KEY"), second])


def test_custom_vision_and_explicit_route():
    from aerosheet_platform import manage_offline_models
    model = dict(manage_offline_models()["models"][0], route_key="a", base_url="https://[::1]/v1",
                 modalities=["text"], api_key_env="LOCAL_VLLM_API_KEY")
    vision = dict(model, route_key="b", modalities=["text", "image"], offline_verified=False)
    with pytest.raises(ValueError):
        manage_offline_models([model, vision], require_vision=True)
    result = manage_offline_models([model, vision], require_vision=True, only_verified=False)
    assert result["recommended_model"] == vision
    assert result["dsh_provider_config"]["providers"]["b"]["apiKeyEnv"] == "LOCAL_VLLM_API_KEY"
    with pytest.raises(ValueError):
        manage_offline_models([model, vision], default_route_key="b")
    with pytest.raises(ValueError):
        manage_offline_models([model, model])


BRIDGE = "aerosheet_platform.mcp_bridge"
TOOLS = {"manage_offline_models", "get_tool_skill_registry", "export_dsh_offline_bundle",
         "validate_dsh_offline_config", "record_session_event", "replay_session"}


def test_registry_and_simulation_without_mutating_l1():
    from aerosheet_platform import get_tool_skill_registry
    base = mcp_tools.list_tools()
    registry = get_tool_skill_registry(server_name="shop-1")
    tools = {t["name"]: t for t in registry["tools"]}
    assert len(base) == len(get_tool_skill_registry(include_platform_tools=False)["tools"]) == 14
    assert len(tools) == 20
    assert set(tools) == {t["name"] for t in base} | TOOLS
    for name, descriptor in tools.items():
        assert descriptor["dsh_tool_name"] == f"mcp__shop-1__{name}"
        assert descriptor["category"] and descriptor["tool_version"]
        for key in ("inputSchema", "outputSchema"):
            Draft202012Validator.check_schema(descriptor[key])
    assert {s["skill_id"] for s in registry["skills"]} == {
        "skill_bracket_2d_process_plan", "skill_cylinder_3d_process_plan", "skill_a3_knowledge_qa_analytics"}
    for skill in registry["skills"]:
        assert skill["requires_l1_gate_for_export"] is True
        assert set(skill["steps"]) <= tools.keys()
        if skill["skill_id"] == "skill_a3_knowledge_qa_analytics":
            assert skill["steps"] == ["validate_knowledge_db", "query_process_knowledge", "summarize_knowledge_stats"]
        else:
            assert skill["steps"][-3:] == ["audit_process_plan", "authorize_spec_export", "export_gated_docx"]
        assert skill["input_contract"] and skill["output_contract"]
    hook = registry["simulation_async_hook"]
    assert hook["non_blocking"] is True and hook["schema"] == SIMULATION_JOB_SCHEMA
    assert hook["states"] == ["queued", "running", "succeeded", "failed", "cancelled", "timed_out"]
    assert mcp_tools.list_tools() == base


def test_offline_bundle_roundtrip():
    from aerosheet_platform import export_dsh_offline_bundle, validate_dsh_offline_config
    bundle = export_dsh_offline_bundle(tool_loading="on-demand")
    lock = json.loads((PROJECT_ROOT / "config/dsh_lock.json").read_text())
    assert bundle["dsh_lock_ref"] == dict(commit_sha=lock["commit_sha"], license="MIT")
    client = bundle["dsh_mcp_client"]
    assert client["env"]["AEROSHEET_TOOL_PROVIDERS"] == BRIDGE
    assert client["toolLoading"] == "on-demand" and client["transport"] == "stdio"
    assert client["command"] == "${AEROSHEET_PYTHON_BIN}"
    assert client["cwd"] == "${WORKSPACE_ROOT}/Project_001_AeroSheetMetal"
    assert bundle["dsh_skill_provider"]["includeDefaultRoots"] is False
    assert bundle["dsh_llm_provider"]["default_model"]["provider"] == "local16"
    llm = bundle["dsh_llm_provider"]
    overrides = [
        {"id": "llm-pi-ai", "config": {"providers": llm["providers"]}},
        {"id": "agent-default-model", "config": llm["default_model"]},
        {"id": "skill-filesystem", "config": bundle["dsh_skill_provider"]},
    ]
    mcp = {"id": "mcp-aerosheet", "name": "@deepseek-ai/dsh-mcp-client", "config": client}
    assert bundle["cordis_patch_entries"] == [*overrides, {"insert": [mcp]}]
    lines = bundle["cordis_patch_yaml"].splitlines()
    for node in overrides:
        assert lines.pop(0) == "- id: " + node["id"]
        assert lines.pop(0) == "  config: " + json.dumps(node["config"], sort_keys=True)
    assert lines[:3] == ["- insert:", "    - id: mcp-aerosheet", "      name: '@deepseek-ai/dsh-mcp-client'"]
    assert lines[3:] == ["      config: " + json.dumps(client, sort_keys=True)]
    assert bundle["validation"]["valid"] is True
    assert validate_dsh_offline_config(json.loads(tool_json(bundle)))["valid"] is True
    assert not re.search(r'/Users/|10808|proxy|"api_?key"\s*:', tool_json(bundle), re.I)


@pytest.mark.parametrize("index", [0, 1, 2])
def test_reject_reinserted_base_plugin(index):
    from aerosheet_platform import export_dsh_offline_bundle, validate_dsh_offline_config
    bundle = export_dsh_offline_bundle()
    entries = bundle["cordis_patch_entries"]
    node = entries.pop(index)
    entries[-1]["insert"].append(node)
    lines = bundle["cordis_patch_yaml"].splitlines()
    moved = lines[2 * index:2 * index + 2]
    del lines[2 * index:2 * index + 2]
    lines.extend("    " + line for line in moved)
    bundle["cordis_patch_yaml"] = "\n".join(lines) + "\n"
    assert validate_dsh_offline_config(bundle)["valid"] is False


@pytest.mark.parametrize("bad", [None, "", "9INVALID", "bad-var", "sensitive value"])
def test_reject_invalid_api_key_env_even_with_matching_patch(bad):
    from aerosheet_platform import export_dsh_offline_bundle, validate_dsh_offline_config
    bundle = export_dsh_offline_bundle()
    config = bundle["cordis_patch_entries"][0]["config"]
    for source in (bundle["dsh_llm_provider"], config):
        profile = source["providers"]["vision16"]
        if bad is None:
            profile.pop("apiKeyEnv", None)
        else:
            profile["apiKeyEnv"] = bad
    lines = bundle["cordis_patch_yaml"].splitlines()
    lines[1] = "  config: " + json.dumps(config, sort_keys=True)
    bundle["cordis_patch_yaml"] = "\n".join(lines) + "\n"
    report = validate_dsh_offline_config(bundle)
    assert report["valid"] is False
    assert any(error.startswith("dsh_llm_provider.providers.") for error in report["errors"])
    assert "sensitive" not in tool_json(report)


@pytest.mark.parametrize(("path", "bad"), [
    (("dsh_mcp_client", "serverName"), "bad server"),
    (("dsh_mcp_client", "command"), "/usr/bin/python"),
    (("dsh_mcp_client", "cwd"), "C:/work"),
    (("dsh_mcp_client", "env", "HTTPS_PROXY"), "sensitive"),
    (("dsh_mcp_client", "toolCallTimeoutMs"), 0),
    (("dsh_llm_provider", "providers", "local16", "baseURL"), "https://api.openai.com/v1"),
    (("dsh_llm_provider", "providers", "local16", "baseURL"), "http://127.0.0.1:10808"),
    (("dsh_llm_provider", "providers", "local16", "api_key"), "sensitive"),
    (("dsh_llm_provider", "default_model", "provider"), "missing"),
    (("dsh_skill_provider", "includeDefaultRoots"), True),
    (("cordis_patch_entries", 3, "insert", 0, "config", "args"), ["-c", "sensitive"]),
    (("cordis_patch_yaml",), "- insert: sensitive"),
    (("governance_guard", "can_override_audit_status"), 0),
    (("governance_guard", "requires_l1_gate_for_export"), False),
    (("dsh_lock_ref", "commit_sha"), "wrong"),
    (("validation", "valid"), False),
    (("secret",), "sensitive"),
])
def test_bad_bundle_is_diagnosed_without_echoing_secrets(path, bad):
    from aerosheet_platform import export_dsh_offline_bundle, validate_dsh_offline_config
    bundle = export_dsh_offline_bundle()
    target = bundle
    for key in path[:-1]:
        target = target[key]
    target[path[-1]] = bad
    result = validate_dsh_offline_config(bundle)
    assert result["valid"] is False and result["errors"]
    assert "sensitive" not in tool_json(result)


def test_skill_mount_sources():
    import aerosheet_platform as sdk
    bundle = sdk.export_dsh_offline_bundle()
    root, = bundle["dsh_skill_provider"]["customSkillDirs"]
    for skill in sdk.get_tool_skill_registry()["skills"]:
        path = Path(root.replace("${WORKSPACE_ROOT}", str(PROJECT_ROOT.parent))) / skill["skill_id"]
        source = (path / "SKILL.md").read_text(encoding="utf-8")
        assert source.startswith("---\nname: " + skill["skill_id"] + "\n")
        positions = [source.index(step) for step in skill["steps"]]
        assert positions == sorted(positions)


@pytest.fixture(params=[False, True], ids=["l1", "platform"])
def mounted(request, offline_env):
    import aerosheet_platform as sdk
    enabled = request.param
    client = sdk.export_dsh_offline_bundle(include_platform_tools=enabled)["dsh_mcp_client"]
    offline_env.pop("AEROSHEET_TOOL_PROVIDERS", None)
    for key in list(offline_env):
        if "proxy" in key.lower():
            del offline_env[key]
    offline_env.update({k: v.replace("${WORKSPACE_ROOT}", str(PROJECT_ROOT.parent))
                        for k, v in client["env"].items()})
    assert client["args"] == ["-m", "aerosheet.mcp_server"]
    assert Path(client["cwd"].replace("${WORKSPACE_ROOT}", str(PROJECT_ROOT.parent))) == PROJECT_ROOT
    assert (offline_env.get("AEROSHEET_TOOL_PROVIDERS") == BRIDGE) is enabled
    return enabled


def test_live_stdio_sdk_cli_bytes(mounted, rpc, offline_env, tmp_path):
    import aerosheet_platform as sdk
    descriptors = handshake(rpc)
    assert len(descriptors) == (20 if mounted else 14)
    by_name = {d["name"]: d for d in descriptors}
    assert set(by_name) == mcp_tools.BUILTIN_NAMES | (TOOLS if mounted else set())
    for d in descriptors:
        for key in ("inputSchema", "outputSchema"):
            Draft202012Validator.check_schema(d[key])
    if not mounted:
        return
    for name, args in [
        ("manage_offline_models", {"required_vram_tier": "16GB", "require_vision": True}),
        ("get_tool_skill_registry", {"server_name": "shop-1"}),
        ("export_dsh_offline_bundle", {"tool_loading": "on-demand"}),
        ("validate_dsh_offline_config", {"bundle": sdk.export_dsh_offline_bundle()}),
    ]:
        tool = by_name[name]
        Draft202012Validator(tool["inputSchema"]).validate(args)
        expected = getattr(sdk, name)(**args)
        payload = tool_json(expected).encode()
        path = tmp_path / "args.json"
        path.write_bytes(tool_json(args).encode())
        cli = subprocess.run([sys.executable, "-m", "aerosheet", name.replace("_", "-"), "--input", path],
                             cwd=PROJECT_ROOT, env=offline_env, capture_output=True, check=True, timeout=15)
        reply = rpc(request("tools/call", {"name": name, "arguments": args}))["result"]
        assert not reply["isError"] and not cli.stderr
        assert cli.stdout == payload + b"\n"
        assert reply["content"][0]["text"].encode() == payload == tool_json(reply["structuredContent"]).encode()
        Draft202012Validator(tool["outputSchema"]).validate(expected)


def test_explicit_provider_flags(offline_env):
    offline_env.pop("AEROSHEET_TOOL_PROVIDERS", None)
    options = ["--tool-provider", BRIDGE, "--tool-provider", BRIDGE]
    cli = subprocess.check_output([sys.executable, "-m", "aerosheet", *options, "list-tools"],
                                  env=offline_env, cwd=PROJECT_ROOT, timeout=10)
    mcp = subprocess.check_output([sys.executable, "-m", "aerosheet.mcp_server", *options],
                                  env=offline_env, cwd=PROJECT_ROOT, timeout=10,
                                  input=(tool_json(request("tools/list")) + "\n").encode())
    assert len(json.loads(cli)) == 20
    assert json.loads(cli) == json.loads(mcp)["result"]["tools"]


def test_long_namespace_matches_pinned_public_name():
    from hashlib import sha256
    from aerosheet_platform import get_tool_skill_registry
    server = "a" * 32
    tools = get_tool_skill_registry(server_name=server)["tools"]
    descriptor = next(t for t in tools if t["name"] == "validate_dsh_offline_config")
    signature = sha256((server + "\0validate_dsh_offline_config").encode()).hexdigest()[:12]
    assert descriptor["dsh_public_name"] == f"mcp__{server}__validate_dsh_{signature}"
    assert all(len(d["dsh_public_name"]) <= 64 for d in tools)


def test_pinned_mirror_and_yaml_plugin_contract():
    """Read upstream text only. No extraction or Node runtime required."""
    import hashlib
    import tarfile
    from aerosheet_platform import export_dsh_offline_bundle
    lock = json.loads((PROJECT_ROOT / "config/dsh_lock.json").read_text())
    mirror = lock["offline_mirror"]
    path = PROJECT_ROOT / mirror["relative_dir"] / mirror["archive_filename"]
    if not path.exists():
        pytest.skip("Local upstream mirror unavailable")
    with path.open("rb") as stream:
        assert hashlib.file_digest(stream, "sha256").hexdigest() == mirror["archive_sha256"]
    prefix = "deepseek-harness-" + lock["commit_sha"] + "/packages/"
    targets = {
        "mcp/mcp-client/src/config.ts": "mcp-client",
        "llm/llm-pi-ai/src/config.ts": "llm-pi-ai",
        "core/agent-default-model/src/index.ts": "agent-default-model",
        "skill/skill-filesystem/src/index.ts": "skill-filesystem",
        "mcp/mcp-client/src/tools.ts": "naming",
    }
    sources = {}
    with tarfile.open(path, "r|gz") as archive:
        for member in archive:
            key = targets.get(member.name.removeprefix(prefix))
            if key:
                sources[key] = archive.extractfile(member).read().decode()
    assert "const MAX_PUBLIC_NAME_LENGTH = 64" in sources["naming"]
    assert "const HASH_LENGTH = 12" in sources["naming"]
    bundle = export_dsh_offline_bundle()
    *overrides, insertion = bundle["cordis_patch_entries"]
    for node in [*overrides, *insertion["insert"]]:
        source = sources[node.get("name", node["id"]).removeprefix("@deepseek-ai/dsh-")]
        keys = list(node["config"])
        if "providers" in keys:
            for profile in node["config"]["providers"].values():
                keys.extend(profile)
                keys.extend(profile["models"][0])
        for field in keys:
            assert re.search(r"\b" + field + r"\??:", source)


@pytest.mark.parametrize("host", ["10.0.0.1", "172.16.0.1", "172.31.255.254", "192.168.0.2",
                                  "model.local", "gpu.lan", "a.b.internal", "localhost", "[::1]"])
def test_private_routes_do_not_contact_endpoints(host, monkeypatch):
    import socket
    import aerosheet_platform as sdk

    def offline(*args, **kwargs):
        pytest.fail("Unexpected network access")

    monkeypatch.setattr(socket, "getaddrinfo", offline)
    monkeypatch.setattr(socket.socket, "connect", offline)
    monkeypatch.setenv("LOCAL_VLLM_API_KEY", "sensitive")
    monkeypatch.setenv("HTTP_PROXY", "sensitive")
    row = dict(sdk.manage_offline_models()["models"][0], base_url=f"http://{host}:8000/v1",
               api_key_env="LOCAL_VLLM_API_KEY", vram_tier="8GB", model_id="org/model:8b")
    bundle = sdk.export_dsh_offline_bundle(models=[row])
    assert sdk.validate_dsh_offline_config(bundle)["valid"]
    assert "sensitive" not in tool_json(bundle)


def test_registration_rollback_and_csv(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(tmp_path))
    (tmp_path / "conflict_provider.py").write_text(
        "def trial(): return {}\n"
        "def register_tools(register):\n"
        "    for _ in range(2): register(trial, {'type': 'object'}, 'trial', {})\n",
        encoding="utf-8",
    )
    before = mcp_tools.list_tools()
    monkeypatch.setenv("AEROSHEET_TOOL_PROVIDERS", ", conflict_provider, ")
    with pytest.raises(ValueError, match="Duplicate"):
        mcp_tools.load_tool_providers()
    assert mcp_tools.list_tools() == before
