"""Line-delimited JSON-RPC 2.0 transport for the deterministic L1 tools."""

import argparse
import json
import os
import sys

from aerosheet.audit import ExportBlockedError
from aerosheet.contracts import TOOL_VERSION, tool_json
from aerosheet.mcp_tools import call_tool, list_tools, load_tool_providers

PROTOCOL_VERSIONS = ("2024-11-05", "2025-03-26", "2025-06-18", "2025-11-25", "2026-07-28")


def _error(request_id, code: int, message: str) -> dict:
    return {"jsonrpc": "2.0", "id": request_id, "error": {"code": code, "message": message}}


def _tool_result(params: dict) -> dict:
    name = params.get("name")
    arguments = params.get("arguments", {})
    value = call_tool(name, arguments)
    return {
        "content": [{"type": "text", "text": tool_json(value)}],
        "structuredContent": value,
        "isError": False,
    }


def handle_jsonrpc_message(msg: dict) -> dict | None:
    if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0":
        return _error(None, -32600, "Invalid Request")
    if not isinstance(msg.get("method"), str):
        return _error(None, -32600, "Invalid Request")
    if "id" not in msg:
        return None

    request_id = msg["id"]
    if type(request_id) not in (str, int):
        return _error(None, -32600, "Invalid Request")
    method = msg["method"]
    params = msg.get("params", {})
    if not isinstance(params, dict):
        return _error(request_id, -32602, "Invalid params")
    if method == "initialize":
        version = params.get("protocolVersion")
        if not isinstance(version, str):
            return _error(request_id, -32602, "Invalid protocolVersion")
        result = {
            "protocolVersion": version if version in PROTOCOL_VERSIONS else PROTOCOL_VERSIONS[-1],
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": "aerosheet-l1-mcp", "version": TOOL_VERSION},
            "instructions": (
                "Preserve estimates and knowledge citations. Keep compact layout references intact. "
                "Audit the plan before export. Check authorization for the same revision."
            ),
        }
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        result = {"tools": list_tools()}
    elif method == "tools/call":
        try:
            result = _tool_result(params)
        except ExportBlockedError:
            return _error(request_id, -32001, "Specification export blocked")
        except (LookupError, TypeError, ValueError, AttributeError, OverflowError):
            return _error(request_id, -32602, "Invalid tool name or arguments")
        except Exception:
            # Keep the session alive without exposing payloads or local paths.
            return _error(request_id, -32603, "Internal error")
    else:
        return _error(request_id, -32601, "Method not found")

    return {"jsonrpc": "2.0", "id": request_id, "result": result}


def _reject_constant(token: str):
    raise ValueError(f"Invalid JSON constant: {token}")


def serve_stdio(stdin, stdout) -> int:
    for line in stdin:
        try:
            if isinstance(line, bytes):
                line = line.decode("utf-8")
            msg = json.loads(line, parse_constant=_reject_constant)
        except (ValueError, RecursionError):
            response = _error(None, -32700, "Parse error")
        else:
            response = handle_jsonrpc_message(msg)
        if response is not None:
            stdout.write(json.dumps(response, allow_nan=False) + "\n")
            stdout.flush()
    return 0


if __name__ == "__main__":
    # Reserve a private pipe for JSON-RPC. Native OCCT diagnostics write directly
    # to fd 1, bypassing Python's redirect_stdout and potentially leaking paths.
    with os.fdopen(os.dup(sys.stdout.fileno()), "w", encoding="utf-8", newline="\n") as protocol:
        with open(os.devnull, "w") as sink:
            os.dup2(sink.fileno(), sys.stdout.fileno())
        parser = argparse.ArgumentParser()
        parser.add_argument("--tool-provider", action="append", metavar="MODULE")
        load_tool_providers(parser.parse_args().tool_provider)
        raise SystemExit(serve_stdio(sys.stdin.buffer, protocol))
