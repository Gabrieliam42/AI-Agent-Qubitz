"""Narrow exact-target follow-up contracts, with no inferred command dispatch."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

_LIMIT = 1_048_576
_FIELD = r"[A-Za-z_][\w-]{0,80}"
_REFERENCE = re.compile(rf"\s*(?:please\s+)?(?:change|set|update)\s+that\s+(?P<field>{_FIELD})\s+to\b", re.IGNORECASE)
_READ = re.compile(rf"\s*(?:what\s+is|tell\s+me|report|show)\s+(?:the\s+)?(?P<field>{_FIELD})\s+(?:in|from)\s+", re.IGNORECASE)
_RERUN = re.compile(
    r"(?:^|\bthen\s+)(?:please\s+)?(?:re-?run|run|execute)\s+the\s+same\s+"
    r"`?(?P<path>[\w./\\-]+\.py)`?\s+command(?=\s*[.!?;]|\s*$)", re.IGNORECASE,
)
_JSON_EDIT = re.compile(
    rf"\s*(?:in\s+qfile,\s*)?(?:please\s+)?(?:change|set|update)\s+(?:that\s+|the\s+)?(?P<field>{_FIELD})"
    rf"\s+to\s+(?P<value>true|false|null|-?\d+(?:\.\d+)?|\"[^\"\r\n]*\")"
    rf"(?:,?\s+(?:preserving\s+(?:the\s+)?|(?:and\s+)?(?:keep|leave)\s+(?:the\s+)?)(?P<preserve>{_FIELD})"
    r"(?:\s+unchanged)?)?[.!]?\s*", re.IGNORECASE,
)


def bound_file_bytes(workspace: Path, path: Path) -> bytes:
    if not path.is_relative_to(workspace.resolve()) or path.resolve(strict=True) != path or not path.is_file():
        raise ValueError("File identity is outside the bound workspace or aliased")
    with path.open("rb") as stream:
        raw = stream.read(_LIMIT + 1)
    if len(raw) > _LIMIT:
        raise ValueError("File exceeds the follow-up evidence limit")
    return raw


def _object(raw):
    def unique(pairs):
        result = dict(pairs)
        if len(result) != len(pairs):
            raise ValueError("Duplicate JSON key")
        return result

    def invalid(constant):
        raise ValueError(f"Invalid JSON constant: {constant}")

    value = json.loads(raw, object_pairs_hook=unique, parse_constant=invalid)
    if not isinstance(value, dict):
        raise TypeError("A JSON object is required")
    return value


def _canonical(value):
    return json.dumps(value, sort_keys=True, allow_nan=False, separators=(",", ":"))


def read_binding(workspace, prompt, answer, receipts, turn):
    match = _READ.match(prompt)
    if not match or not isinstance(receipts, dict) or len(receipts) != 1:
        return None
    name, receipt = next(iter(receipts.items()))
    path = Path(name)
    root = workspace.resolve()
    if (path.suffix.lower() != ".json" or receipt.get("turn_id") != turn
            or receipt.get("workspace") != str(root) or not path.is_relative_to(root)):
        return None
    token = path.relative_to(root).as_posix()
    if not re.match(r"`?" + re.escape(token) + r"`?(?=[?.;\s]|$)", prompt[match.end():]):
        return None
    try:
        raw = bound_file_bytes(root, path)
        digest = hashlib.sha256(raw).hexdigest()
        value = _object(raw)[match["field"]]
        rendered = value if isinstance(value, str) else _canonical(value)
        if (type(value) in {str, int, float, bool} and digest == receipt.get("sha256")
                and answer.strip() == rendered and raw == str(receipt.get("body", "")).encode("utf-8")):
            return {"workspace": str(root), "path": name, "field": match["field"], "sha256": digest}
    except (OSError, ValueError, TypeError, KeyError, RecursionError):
        pass
    return None


def prior_field_path(workspace, prompt, binding):
    match = _REFERENCE.match(prompt)
    if (not match or not _JSON_EDIT.fullmatch(prompt) or not binding or match["field"] != binding.get("field")
            or str(workspace.resolve()) != binding.get("workspace")):
        return ""
    try:
        path = Path(binding["path"])
        if hashlib.sha256(bound_file_bytes(workspace, path)).hexdigest() == binding["sha256"]:
            return str(path)
    except (OSError, ValueError):
        pass
    return ""


def compare_json_edit(prompt, previous, current):
    match = _JSON_EDIT.fullmatch(prompt)
    if not match:
        return None
    try:
        expected = _object(previous)
        if (match["field"] not in expected or match["field"] == match["preserve"]
                or match["preserve"] and match["preserve"] not in expected
                or type(expected[match["field"]]) not in {str, int, float, bool, type(None)}):
            return False
        expected[match["field"]] = json.loads(match["value"])
        return _canonical(expected) == _canonical(_object(current))
    except (ValueError, TypeError, RecursionError):
        return False


def same_python_request(prompt):
    matches = tuple(_RERUN.finditer(prompt))
    return matches[0]["path"] if len(matches) == 1 else ""


def split_deferred_python_rerun(prompt: str) -> tuple[str, str] | None:
    """Separate one explicit post-edit rerun from its remaining request."""
    matches = tuple(_RERUN.finditer(prompt))
    if len(matches) != 1 or matches[0].start() == 0:
        return None
    clause = matches[0]
    return clause["path"], prompt[:clause.start()].rstrip(" ,") + prompt[clause.end():]


def current_python_rerun_target(workspace: Path, name: str, binding: dict, generation: int) -> Path | None:
    """Revalidate a previously recorded invocation without executing anything."""
    if not isinstance(binding, dict) or binding.get("cwd") != str(workspace):
        return None
    if binding.get("workspace_generation") != generation or not binding.get("command"):
        return None
    try:
        relative = Path(name.replace("\\", "/"))
        target = Path(binding["target"])
        if relative.is_absolute() or ".." in relative.parts or workspace / relative != target:
            return None
        if hashlib.sha256(bound_file_bytes(workspace, target)).hexdigest() != binding["sha256"]:
            return None
        interpreter = Path(binding["interpreter"]).stat()
        if (interpreter.st_dev, interpreter.st_ino, interpreter.st_size, interpreter.st_mtime_ns) != binding["interpreter_stamp"]:
            return None
    except (OSError, KeyError, TypeError, ValueError, RuntimeError):
        return None
    return target


def verified_wait(receipt, code):
    if not isinstance(receipt, dict) or type(code) is not int:
        return False
    started, ended = receipt.get("started") or {}, receipt.get("exit") or {}
    return bool(started.get("token") and started["token"] == ended.get("token")
                and started.get("identity") and started["identity"] == ended.get("identity")
                and receipt.get("supervisor_actual_wait") is True and ended.get("actual_wait") is True
                and ended.get("tree_verified") is True and ended.get("returncode") == code)
