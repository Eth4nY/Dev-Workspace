"""P4 local audit journal. Only the verified prefix is exposed on replay."""

from collections import Counter
from contextlib import contextmanager
from hashlib import sha256
import json
import os
from pathlib import Path
import re

from jsonschema import Draft202012Validator

from aerosheet.sample_registry import ROOT, output_path
from .contracts import BOOL, DRAFT, POSITIVE, TEXT, array, record

_TYPES = ("tool_call", "audit", "export_gate", "export_docx", "session_note")
_SESSION = {"type": "string", "pattern": r"^[A-Za-z0-9_-]{1,64}$", "maxLength": 64}
_HASH = {"type": "string", "pattern": "^[a-f0-9]{64}$", "maxLength": 64}
_NULL_TEXT = {"type": ["string", "null"]}
LOG_ARGS = dict(session_id=_SESSION, log_dir=TEXT)
EVENT_TYPE = {"enum": list(_TYPES)}
EVENT_OPTIONS = dict(
    tool_name=_NULL_TEXT, revision_id=_NULL_TEXT,
    payload_hash={"anyOf": [_HASH, {"type": "null"}]},
    audit_status={"enum": [None, "pass", "fail", "unknown", "needs_review"]},
    authorized={"type": ["boolean", "null"]}, run_mode={"enum": [None, "synthetic", "production"]},
    details={"type": ["object", "null"]},
)
EVENT = {"$schema": DRAFT, **record(session_id=_SESSION, event_type=EVENT_TYPE, seq=POSITIVE,
                                   prev_event_hash=_HASH, event_hash=_HASH, **EVENT_OPTIONS)}
SUMMARY = {"$schema": DRAFT, **record(
    session_id=_SESSION, event_count={"type": "integer", "minimum": 0}, chain_valid=BOOL,
    integrity_errors=array(TEXT), latest_revision_id=_NULL_TEXT,
    latest_audit_status=EVENT_OPTIONS["audit_status"], latest_export_authorized=EVENT_OPTIONS["authorized"],
    event_type_counts={"type": "object", "additionalProperties": False,
                       "properties": dict.fromkeys(_TYPES, POSITIVE)},
    replay_digest=_HASH, events=array(EVENT))}
_VALIDATOR = Draft202012Validator(EVENT)
_ZERO = "0" * 64
_SECRET = re.compile(r"(?:api|access|private)[\s_-]*key|token|secret|password|authorization|credential|cookie", re.I)
_PROXY = re.compile(r"prox(?:y|ies)|socks[45]?h?://|:\s*0*10808\b", re.I)
_INLINE = re.compile(r"(?:bearer|basic)\s+\S+|(?<![a-z0-9])(?:sk-|ghp_|github_pat_)\S+|://[^/\s]+@", re.I)
_PATH = re.compile(r"[a-zA-Z]:[\\/]|\\\\|/")


def _clean_text(text):
    # Drop the entire field so spaces, quoting and multi-word paths cannot leak a suffix.
    if _PROXY.search(text):
        return "[REDACTED_PROXY]"
    if _INLINE.search(text) or (_SECRET.search(text) and re.search(r"[:=\s]", text)):
        return "[REDACTED]"
    if _PATH.search(text):
        return "[REDACTED_PATH]"
    return text


def _clean(value):
    if isinstance(value, dict):
        result = {}
        for key, item in value.items():
            if not isinstance(key, str):
                raise ValueError("Expected JSON string keys")
            if _SECRET.search(key):
                result[_clean_text(key)] = "[REDACTED]"
            elif _PROXY.search(key):
                standard = re.fullmatch(r"(?i)(?:(?:https?|all|no)_?)?prox(?:y|ies)", key)
                name = key if standard else _clean_text(key)
                result[name] = "[REDACTED_PROXY]"
            else:
                result[_clean_text(key)] = _clean(item)
        return result
    if isinstance(value, list):
        return [_clean(v) for v in value]
    if isinstance(value, str):
        return _clean_text(value)
    if value is None or type(value) in (bool, int, float):
        return value
    raise ValueError("Expected JSON values")


def _log_path(session_id, log_dir):
    if (not isinstance(session_id, str) or not re.fullmatch(_SESSION["pattern"], session_id)
            or _clean_text(session_id) != session_id or not log_dir):
        raise ValueError("Invalid session or directory")
    folder = Path(log_dir)
    if ".." in re.split(r"[\\/]", str(folder)):
        raise ValueError("Invalid log directory")
    path = folder / (session_id + ".jsonl")
    target = output_path(path, ".jsonl", extra_read_only=(ROOT / "src",))
    if path.is_symlink() or (target.exists() and not target.is_file()):
        raise ValueError("Invalid log file")
    return target


@contextmanager
def _locked(path, *, append):
    # Serialize validation + sequence allocation + append across CLI/SDK/MCP processes.
    if append:
        path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a" if append else "r", encoding="utf-8", newline="\n") as stream:
        if os.name == "nt":
            import msvcrt
            # Lock a byte beyond the data, leaving the separate read handle usable.
            stream.seek(2**31 - 1)
            msvcrt.locking(stream.fileno(), msvcrt.LK_LOCK, 1)
            stream.seek(0, os.SEEK_END)
        else:
            import fcntl
            fcntl.flock(stream, fcntl.LOCK_EX if append else fcntl.LOCK_SH)
        yield stream
        # Closing the handle flushes the line and releases the lock.


def _canonical(data):
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                      allow_nan=False).encode("utf-8")


def _read(path, session_id):
    events, errors = [], []
    digest = sha256()
    previous = _ZERO
    with path.open("rb") as stream:
        for seq, line in enumerate(stream, 1):
            digest.update(line)
            if errors:
                continue
            try:
                event = json.loads(line.decode("utf-8"))
                if (not _VALIDATOR.is_valid(event) or _canonical(event) + b"\n" != line
                        or event != _clean(event) or event["session_id"] != session_id):
                    raise ValueError
                content = {k: v for k, v in event.items() if k != "event_hash"}
                if type(event["seq"]) is not int or event["seq"] != seq:
                    errors.append(f"line {seq}: invalid sequence")
                elif event["prev_event_hash"] != previous:
                    errors.append(f"line {seq}: invalid previous hash")
                elif event["event_hash"] != sha256(_canonical(content)).hexdigest():
                    errors.append(f"line {seq}: invalid event hash")
                else:
                    events.append(event)
                    previous = event["event_hash"]
            except (ValueError, RecursionError, OverflowError):
                errors.append(f"line {seq}: malformed or unsafe event")
    return events, errors, digest.hexdigest()


def record_session_event(session_id, event_type, *, log_dir, tool_name=None, revision_id=None,
                         payload_hash=None, audit_status=None, authorized=None, run_mode=None, details=None):
    """Append a sanitized event, rejecting invalid input and damaged history."""
    path = _log_path(session_id, log_dir)
    event = _clean(dict(session_id=session_id, event_type=event_type, tool_name=tool_name,
                        revision_id=revision_id, payload_hash=payload_hash, audit_status=audit_status,
                        authorized=authorized, run_mode=run_mode, details=details))
    if not _VALIDATOR.is_valid(dict(event, seq=1, prev_event_hash=_ZERO, event_hash=_ZERO)):
        raise ValueError("Invalid session event")
    _canonical(event)  # Reject non-finite JSON and invalid Unicode before creating a log.
    with _locked(path, append=True) as stream:
        events, errors, _ = _read(path, session_id)
        if errors:
            raise ValueError("Session integrity check failed")
        event.update(seq=len(events) + 1, prev_event_hash=events[-1]["event_hash"] if events else _ZERO)
        event["event_hash"] = sha256(_canonical(event)).hexdigest()
        stream.write(_canonical(event).decode("utf-8") + "\n")
    return event


def replay_session(session_id, *, log_dir):
    """Hash all physical lines. Never return unchecked data or sort away reordering."""
    path = _log_path(session_id, log_dir)
    with _locked(path, append=False):
        events, errors, digest = _read(path, session_id)

    def latest(field):
        return next((e[field] for e in reversed(events) if e[field] is not None), None)

    return dict(session_id=session_id, event_count=len(events), chain_valid=not errors,
                integrity_errors=errors, latest_revision_id=latest("revision_id"),
                latest_audit_status=latest("audit_status"), latest_export_authorized=latest("authorized"),
                event_type_counts=dict(Counter(e["event_type"] for e in events)),
                replay_digest=digest, events=events)
