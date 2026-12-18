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
_RERUN_ONLY = re.compile(r"\s*(?:please\s+)?(?:run\s+it\s+again|rerun\s+(?:it|the\s+same\s+command))\s*[.!]?\s*", re.IGNORECASE)
_FORMAT_SUFFIXES = {
    "html": {".html", ".htm"}, "css": {".css"}, "javascript": {".js", ".mjs", ".cjs"},
    "typescript": {".ts", ".tsx"}, "python": {".py", ".pyw"}, "json": {".json"},
    "yaml": {".yaml", ".yml"}, "markdown": {".md", ".markdown"}, "csv": {".csv"},
    "svg": {".svg"},
}
_FORMAT = "|".join(_FORMAT_SUFFIXES)
_ARTIFACT_NOUN = rf"(?:file|script|document|page|notebook|report|artifact|config|{_FORMAT})"
_ARTIFACT_QUALIFIERS = r"(?:(?!(?:and|or|the)\b)[\w][\w-]{0,31}\s+){0,4}"
_ARTIFACT_DESCRIPTION = rf"{_ARTIFACT_QUALIFIERS}{_ARTIFACT_NOUN}"
_ARTIFACT_AUTHOR = (
    r"\s+(?:(?:that|which)\s+)?(?:you(?:'ve|\s+have)?|we(?:'ve|\s+have)?)\s+"
    r"(?:(?:just|previously|earlier|recently)\s+)?(?:created|generated|made|wrote|written|saved|edited|updated)"
)
_PRIOR_ARTIFACT = (
    rf"(?:the\s+{_ARTIFACT_DESCRIPTION}{_ARTIFACT_AUTHOR}"
    rf"|(?:this|that|the\s+(?:last|previous))\s+{_ARTIFACT_NOUN})"
)
_EDIT_VERB = r"make|edit|modify|change|set|update|patch|fix|repair|adjust|revise|extend|refactor|add|remove|replace"
_EDIT_REFERENCE = re.compile(
    r"^(?:(?:and|also|now|please),? +)*(?:(?:can|could|would|will)\s+you\s+)?"
    rf"(?P<verb>{_EDIT_VERB})\s+"
    rf"(?:(?:it|its|{_PRIOR_ARTIFACT})\b|[^;!?\r\n]{{1,100}}\s+(?:in|of|to|on|from)\s+(?:it|{_PRIOR_ARTIFACT})\b)",
    re.IGNORECASE,
)
_ARTIFACT_MENTION = re.compile(rf"\b{_PRIOR_ARTIFACT}\b", re.IGNORECASE)
_FRONTED_EDIT = re.compile(
    rf"^(?:please\s+)?(?:in|on|for)\s+{_PRIOR_ARTIFACT}\s*,\s*(?:please\s+)?(?:{_EDIT_VERB})\b",
    re.IGNORECASE,
)
_AUTHORED_FORMAT = re.compile(
    rf"\bthe\s+{_ARTIFACT_QUALIFIERS}(?P<format>{_FORMAT})"
    rf"(?:\s+{_ARTIFACT_NOUN})?{_ARTIFACT_AUTHOR}\b",
    re.IGNORECASE,
)
_JSON_EDIT = re.compile(
    rf"\s*(?:in\s+qfile,\s*)?(?:please\s+)?(?:change|set|update)\s+(?:that\s+|the\s+)?(?P<field>{_FIELD})"
    rf"\s+to\s+(?P<value>true|false|null|-?\d+(?:\.\d+)?|\"[^\"\r\n]*\")"
    rf"(?:,?\s+(?:preserving\s+(?:the\s+)?|(?:and\s+)?(?:keep|leave)\s+(?:the\s+)?)(?P<preserve>{_FIELD})"
    r"(?:\s+unchanged)?)?[.!]?\s*", re.IGNORECASE,
)
_JSON_FILE_FOLLOWUP = re.compile(
    rf"\s*(?:please\s+)?(?:change|set|update)\s+(?:the\s+)?(?P<field>{_FIELD})"
    r"\s+in\s+(?:that|this|the same|the previous)\s+file"
    rf"\s+to\s+(?P<value>true|false|null|-?\d+(?:\.\d+)?|\"[^\"\r\n]*\")"
    rf"[.;]\s*(?:preserve|keep|leave)\s+(?:its\s+|the\s+)?(?:current\s+)?(?P<preserve>{_FIELD})"
    r"(?:\s+unchanged)?(?:;\s*(?:another|an external)\s+(?:editor|process|user)\s+may\s+have\s+"
    r"(?:changed|edited|updated)\s+(?:it|the file)\s+since\s+(?:your\s+)?(?:previous|last)\s+read)?[.!]?\s*",
    re.IGNORECASE,
)


def mentions_prior_artifact(prompt: str) -> bool:
    return bool(_ARTIFACT_MENTION.search(prompt.replace(chr(0x2019), "'")))


def artifact_reference_matches(prompt: str, target: Path) -> bool:
    """Do not edit a differently typed artifact just because it is the sole recent file."""
    formats = _AUTHORED_FORMAT.finditer(prompt.replace(chr(0x2019), "'"))
    return all(target.suffix.casefold() in _FORMAT_SUFFIXES[match["format"].casefold()] for match in formats)


def artifact_edit_reference(prompt: str, semantic) -> bool:
    """Recognize a requested edit, not an instruction to act on any nearby pronoun."""
    text = prompt.strip().replace(chr(0x2019), "'")
    if not text or len(text) > 12000 or semantic.prohibited_actions.intersection({"edit", "tool_use"}):
        return False
    directive = " ".join(text.partition("\n")[0].split())
    match = _EDIT_REFERENCE.match(directive)
    if semantic.requested_actions - {"read", "edit", "verify"}:
        return False
    if semantic.speech_act == "request" and semantic.requests("edit"):
        return match is not None or bool(_FRONTED_EDIT.match(directive))
    if match is None:
        return False
    # A resultative "make it/its ..." is not necessarily recognized by the
    # general verb parser. Do not count a bare or hypothetical use of "make".
    directed = bool(re.search(r"\b(?:can|could|would|will) you make\b", match[0], re.IGNORECASE))
    tail = directive[match.end():].strip().rstrip(".!?")
    return bool(
        match["verb"].casefold() == "make" and tail and not semantic.requested_actions
        and semantic.speech_act in {"request", "statement"}
        and (directed or "?" not in directive)
        and not re.search(r";|\b(?:what if|how to|do not|don't|never)\b", directive, re.IGNORECASE)
        and not re.match(r"(?:run|execute|start|stop|delete|move|copy|install)\b", tail, re.IGNORECASE)
    )


def prior_artifact_target(workspace: Path, previous: dict) -> Path | None:
    """A missing or replaced target never disambiguates a multi-file record."""
    root = workspace.resolve()
    if previous.get("workspace") != str(root):
        return None
    paths = previous.get("artifact_paths", ())
    if len(paths) != 1:
        return None
    target = Path(paths[0])
    try:
        if target.is_absolute() and target.is_relative_to(root) and target.resolve(strict=True) == target and target.is_file():
            return target
    except (OSError, RuntimeError, ValueError):
        pass
    return None


def inspected_artifacts(workspace: Path, generation: int, request_index: int, turn_id: str,
                        receipts: dict, evidence: list[dict]) -> dict:
    """Retain verified file identities, not their contents or permission to edit."""
    root = workspace.resolve()
    paths = {path for path, receipt in receipts.items()
             if receipt.get("turn_id") == turn_id and receipt.get("workspace") == str(root)}
    paths.update(str(read["path"]) for row in evidence
                 if row.get("success") and row.get("turn_id") == turn_id
                 and row.get("workspace_generation") == generation
                 and row.get("tool") in {"read_file", "read_file_snapshot"}
                 and isinstance(read := row.get("read_receipt"), dict) and read.get("path"))
    return {"workspace": str(root), "generation": generation, "request_index": request_index,
            "artifact_paths": sorted(paths)}


def prior_inspected_target(workspace: Path, generation: int, request_index: int, previous: dict) -> Path | None:
    if previous.get("generation") != generation or previous.get("request_index") != request_index - 1:
        return None
    return prior_artifact_target(workspace, previous)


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
    match = _JSON_EDIT.fullmatch(prompt) or _JSON_FILE_FOLLOWUP.fullmatch(prompt)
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


def standalone_python_rerun(workspace: Path, prompt: str, binding: dict | None) -> str:
    """Recognize a bare command reference, never a request with new arguments or other actions."""
    if not isinstance(binding, dict):
        return ""
    explicit = _RERUN.fullmatch(prompt.strip().removesuffix(".").removesuffix("!").strip())
    if explicit:
        return explicit["path"]
    if not _RERUN_ONLY.fullmatch(prompt):
        return ""
    try:
        return Path(binding["target"]).relative_to(workspace.resolve()).as_posix()
    except (KeyError, TypeError, ValueError):
        return ""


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
