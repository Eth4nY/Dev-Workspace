"""Opt-in provider. Importing this module does not register tools."""

from .session_replay import (EVENT, EVENT_OPTIONS, EVENT_TYPE, LOG_ARGS, SUMMARY,
                             record_session_event, replay_session)
from .model_registry import MODEL_RESULT, MODELS, ROUTE, TIER, manage_offline_models
from .tool_skill_registry import (BUNDLE_RESULT, LOADING, REGISTRY_RESULT, SERVER, VALIDATION_RESULT,
                                  export_dsh_offline_bundle, get_tool_skill_registry,
                                  validate_dsh_offline_config)


def register_tools(register_tool):
    tier = {"anyOf": [TIER, {"type": "null"}]}
    register_tool(manage_offline_models, MODEL_RESULT, "Route frozen models without network access.", {},
                  models=MODELS, required_vram_tier=tier, require_vision="boolean", only_verified="boolean",
                  default_route_key={"anyOf": [ROUTE, {"type": "null"}]})
    register_tool(get_tool_skill_registry, REGISTRY_RESULT, "Describe tools and audited skill chains.", {},
                  server_name=SERVER, include_platform_tools="boolean")
    register_tool(export_dsh_offline_bundle, BUNDLE_RESULT, "Compile a pinned offline plugin patch.", {},
                  server_name=SERVER, models=MODELS, required_vram_tier=tier, tool_loading=LOADING,
                  include_platform_tools="boolean")
    register_tool(validate_dsh_offline_config, VALIDATION_RESULT, "Check the complete offline bundle.",
                  {"bundle": "object"})
    register_tool(record_session_event, EVENT, "Append a redacted event to a verified session.",
                  dict(LOG_ARGS, event_type=EVENT_TYPE), **EVENT_OPTIONS)
    register_tool(replay_session, SUMMARY, "Verify a session and return its redacted prefix.", LOG_ARGS)
