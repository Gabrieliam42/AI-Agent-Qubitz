"""Pre-dispatch validation only; never grants tool authority or replays requests."""
from __future__ import annotations

import ast
import hashlib
import json
import re
from collections.abc import Sequence
from html.parser import HTMLParser
from itertools import combinations, pairwise
from pathlib import Path
from typing import Any
from urllib.parse import quote, unquote, urljoin, urlsplit


class ConnectionUnavailable(RuntimeError):
    """All attempted connections failed before a request could be accepted."""


class StagedAnchorError(ValueError):
    """A proposal could not be resolved into disjoint edits within its excerpts."""

    def __init__(self, message: str, anchors: Sequence[str]):
        super().__init__(message)
        self.anchors = tuple(anchors)


class StagedPatchConflict(StagedAnchorError):
    def __init__(self, conflicts: Sequence[dict]):
        super().__init__("the staged patch ranges overlap", ())
        self.conflicts = tuple(conflicts)


class LocalModuleError(ValueError):
    artifact_validation_stage = "local_dependency"

    def __init__(self, specifier: str, reason: str) -> None:
        self.dependency_key = specifier
        super().__init__(f"Unadmitted workspace browser dependency {specifier[:240]!r}: {reason}")


def traceback_repair_excerpt(content: str, target: Path, failure: str) -> tuple[tuple[int, int], str] | None:
    """Show a faulting Python definition and its direct module dependencies, or use the full snapshot."""
    if any(ch in content for ch in "\v\f\x1c\x1d\x1e\x85\u2028\u2029"):
        return None  # AST and snapshot line numbering must agree.
    if (failure.count("Traceback (most recent call last):") > 1
            or len(re.findall(r"(?m)^Case [0-9]+\b", failure)) > 1):
        return None  # Multiple traces can require disjoint repairs.
    frames = re.findall(r'(?m)^[ \t]+File "([^"\r\n]+)", line ([1-9][0-9]{0,5})(?:,|$)', failure)
    line_numbers = [int(line) for path, line in frames if path in {str(target), target.as_posix()}]
    if not line_numbers:
        return None
    lines = content.splitlines(keepends=True)
    if any(line > len(lines) for line in line_numbers):
        return None
    try:
        tree = ast.parse(content)
    except (SyntaxError, ValueError, RecursionError):
        return None
    definitions = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
    unit = next((node for node in tree.body if isinstance(node, definitions)
                 and node.lineno <= line_numbers[-1] <= node.end_lineno), None)
    if unit is None:
        return None
    names = {node.id for node in ast.walk(unit) if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load)}

    def bounds(node):
        first = min((item.lineno for item in getattr(node, "decorator_list", ())), default=node.lineno)
        return first, node.end_lineno

    def numbered(node):
        start, end = bounds(node)
        return "".join(f"{number}: {lines[number - 1]}" for number in range(start, end + 1)).rstrip("\r\n")

    def binds(node):
        if isinstance(node, definitions):
            return {node.name}
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            return {item.asname or item.name.split(".")[0] for item in node.names}
        targets = node.targets if isinstance(node, ast.Assign) else [node.target] if isinstance(node, ast.AnnAssign) else ()
        return {name.id for target in targets for name in ast.walk(target)
                if isinstance(name, ast.Name) and isinstance(name.ctx, ast.Store)}

    editable = numbered(unit)
    dependencies = [numbered(node) for node in tree.body if node is not unit and names.intersection(binds(node))]
    excerpt = "Editable traceback definition (original line numbers):\n" + editable
    if dependencies:
        excerpt += "\n\nRead-only referenced definitions:\n" + "\n\n".join(dependencies)
    if len(excerpt) > min(8_000, len(content) - 512):
        return None
    return bounds(unit), excerpt


def snapshot_proposal_schema(snapshots: dict[str, str], max_replacements: int = 32,
                             *, line_bounds: dict[str, tuple[int, int]] | None = None) -> dict:
    """Constrain each path to its own original snapshot, not another file's bounds."""
    if not isinstance(snapshots, dict) or not 1 <= len(snapshots) <= 6:
        raise ValueError("One to six exact snapshot targets are required")
    if type(max_replacements) is not int or not 1 <= max_replacements <= 32:
        raise ValueError("Invalid snapshot replacement budget")
    line_bounds = line_bounds or {}
    if not line_bounds.keys() <= snapshots.keys():
        raise ValueError("Line bounds require an exact snapshot target")
    branches = []
    for path, content in sorted(snapshots.items()):
        if not isinstance(path, str) or not path or not isinstance(content, str) or not content:
            raise ValueError("Every snapshot target requires a path and nonempty original text")
        lines = len(content.splitlines(keepends=True))
        start, end = line_bounds.get(path, (1, lines))
        if type(start) is not int or type(end) is not int or not 1 <= start <= end <= lines:
            raise ValueError("Invalid bounded snapshot region")
        span = {"type": "object", "properties": {
            "start_line": {"type": "integer", "minimum": start, "maximum": end},
            "end_line": {"type": "integer", "minimum": start, "maximum": end},
            # Independent subrules avoid a single 24,000-fold grammar expansion.
            # Both encodings describe the same bounded replacement text.
            "new_text": {"anyOf": [
                {"type": "string", "maxLength": 1000},
                {"type": "array", "maxItems": 24,
                 "items": {"type": "string", "maxLength": 1000}},
            ]},
        }, "required": ["start_line", "end_line", "new_text"], "additionalProperties": False}
        branches.append({"type": "object", "properties": {
            "path": {"type": "string", "enum": [path]},
            "replacements": {"type": "array", "minItems": 1,
                             "maxItems": max_replacements, "items": span},
        }, "required": ["path", "replacements"], "additionalProperties": False})
    return {"type": "object", "properties": {"patches": {
        "type": "array", "minItems": 1, "maxItems": len(branches), "items": {"anyOf": branches},
    }}, "required": ["patches"], "additionalProperties": False}


def snapshot_line_replacements(
    content: str, spans: list[dict[str, Any]], *, preserve_line_endings: bool = True,
) -> list[dict[str, str]]:
    """Resolve inclusive original-snapshot lines; never reconstruct old text from a model."""
    lines = content.splitlines(keepends=True)
    if not content or not isinstance(spans, list) or not 1 <= len(spans) <= 32:
        raise ValueError("A nonempty snapshot and 1-32 line spans are required")
    intervals = []
    for span in spans:
        if not isinstance(span, dict) or set(span) != {"start_line", "end_line", "new_text"}:
            raise ValueError("Each span requires only start_line, end_line and new_text")
        start, end, text = span["start_line"], span["end_line"], span["new_text"]
        if type(start) is not int or type(end) is not int or not 1 <= start <= end <= len(lines):
            raise ValueError(f"Invalid snapshot line span: require 1 <= start_line <= end_line <= {len(lines)}")
        if isinstance(text, list):
            if len(text) > 24 or any(not isinstance(part, str) or len(part) > 1000 for part in text):
                raise ValueError("Snapshot replacement requires at most 24 text parts of 1000 characters")
            text = "".join(text)
        if not isinstance(text, str) or len(text) > 24000:
            raise ValueError("Snapshot replacement must be text of at most 24000 characters")
        ending = re.search(r"(?:\r\n|\n|\r)$", lines[end - 1])
        if preserve_line_endings and text and ending and not text.endswith(("\r", "\n")):
            text += ending[0]
        intervals.append((start - 1, end, text))
    intervals.sort()
    if any(left[1] > right[0] for left, right in pairwise(intervals)):
        raise ValueError("Snapshot line spans must not overlap")
    updated = list(lines)
    for start, end, text in reversed(intervals):
        updated[start:end] = [text]
    # A single exact replacement also handles repeated/blank lines unambiguously.
    return [{"old_text": content, "new_text": "".join(updated)}]


def importmap_issues(content: str) -> list[str]:
    """Diagnose literal prefix mismatches without guessing URLs or fetching assets."""
    regions = _staged_script_regions(content)
    modules = [content[r["start_offset"]:r["end_offset"]] for r in regions if r["script_type"] == "module"]
    imports = set(re.findall(r"\b(?:from\s*|import\s*\(?\s*)['\"]([^'\"]+)['\"]", "\n".join(modules)))
    issues = []
    for region in regions:
        if region["script_type"] != "importmap":
            continue
        try:
            mapping = json.loads(content[region["start_offset"]:region["end_offset"]])
        except (ValueError, TypeError):
            continue
        if not isinstance(mapping, dict):
            continue
        maps = [mapping.get("imports")]
        scopes = mapping.get("scopes")
        if isinstance(scopes, dict):
            maps.extend(scopes.values())
        for entries in maps:
            if not isinstance(entries, dict):
                continue
            for key, url in entries.items():
                if not isinstance(url, str) or key.endswith("/") or not url.endswith("/"):
                    continue
                unresolved = sorted(item for item in imports if item.startswith(key + "/")
                                    and item not in entries and not any(
                                        k.endswith("/") and item.startswith(k) for k in entries))
                if unresolved:
                    issues.append(f"Import-map key {key!r} targets {url[:500]!r} and is exact, not a prefix for {unresolved[0]!r}; "
                                  "a subpath prefix requires trailing slashes on both key and URL.")
    return issues


def staged_repair_schema(content_length: int, *, host_anchors: bool = False) -> dict:
    """Describe one bounded repair response; aggregate text limits are host-enforced."""
    if type(content_length) is not int or not 1 <= content_length <= 160000:
        raise ValueError("Invalid staged draft length")
    item = {
        "type": "object", "additionalProperties": False,
        "properties": {
            "old_text": {"type": "string", "minLength": 1, "maxLength": 4096},
            "new_text": {"type": "string", "minLength": 1, "maxLength": 4096},
            "old_offset": {"type": "integer", "minimum": 0, "maximum": content_length},
        },
        "required": ["old_text", "new_text"],
    }
    if host_anchors:
        del item["properties"]["old_offset"]
        item["properties"]["excerpt_id"] = {"type": "string", "pattern": "^excerpt-[1-8]$"}
    return {
        "type": "object", "additionalProperties": False,
        "properties": {"patches": {"type": "array", "minItems": 1, "maxItems": 8, "items": item}},
        "required": ["patches"],
    }


def _staged_script_regions(content: str) -> list[dict]:
    starts = [0, *(match.end() for match in re.finditer("\n", content))]

    class Parser(HTMLParser):
        def __init__(self):
            super().__init__(convert_charrefs=False)
            self.regions = []
            self.active = None

        def source_offset(self):
            line, column = self.getpos()
            return starts[line - 1] + column

        def handle_starttag(self, tag, attrs):
            if tag != "script":
                return
            attrs = dict(attrs)
            script_type = (attrs.get("type") or "").strip().casefold()
            if script_type in {"", "module", "text/javascript", "application/javascript",
                               "text/ecmascript", "application/ecmascript"}:
                language = "JavaScript"
            elif script_type in {"importmap", "application/json", "application/ld+json", "speculationrules"}:
                language = "JSON"
            else:
                language = "data"
            self.active = {
                "language": language, "script_type": (script_type or "classic")[:160],
                "src": attrs.get("src", "")[:240] if attrs.get("src") else None,
                "src_was_truncated": len(attrs.get("src") or "") > 240,
                "tag_offset": self.source_offset(),
                "start_offset": self.source_offset() + len(self.get_starttag_text()),
                "end_offset": len(content),
                "closed": False,
            }
            self.regions.append(self.active)

        def handle_endtag(self, tag):
            if tag == "script" and self.active is not None:
                self.active["end_offset"] = max(self.active["start_offset"], self.source_offset())
                self.active["closed"] = True
                self.active = None

    parser = Parser()
    parser.feed(content)
    return parser.regions


_MODULE_SPACE = re.compile(r"(?:\s+|//[^\n]*(?:\n|$)|/\*[\s\S]*?\*/)*")
_HEADER_IMPORT = re.compile(
    r"""import\b\s*(?:(?P<bindings>[\w$*,\s{}]+?)\bfrom\s*)?"""
    r"""(?P<quote>['"])(?P<specifier>[^'"\\\r\n]+)(?P=quote)[ \t]*(?:;|(?=\r?\n)|\Z)"""
)


def _header_imports(script: str, closed: bool):
    """Only recognize complete, leading static imports; defer other JavaScript to the browser."""
    cursor = 0
    while True:
        cursor = _MODULE_SPACE.match(script, cursor).end()
        match = _HEADER_IMPORT.match(script, cursor)
        if not match or (not closed and match.end() == len(script) and not match[0].endswith(";")):
            return
        yield match
        cursor = match.end()


def check_local_module_header(content: str, target: str, files: dict, aliases: dict) -> None:
    """Reject clear mismatches early, without fetching or opening an undeclared file."""
    base = "https://workspace.invalid/" + quote(target, safe="/")

    def resource(raw: str) -> str | None:
        raw = raw.strip()
        if not raw or "\\" in raw or any(ord(char) < 32 for char in raw):
            return None
        try:
            parsed = urlsplit(urljoin(base, raw))
        except ValueError:
            return None
        if (parsed.scheme, parsed.netloc) != ("https", "workspace.invalid") or parsed.query or parsed.fragment:
            return None
        return unquote(parsed.path).lstrip("/")

    def admitted(raw: str, *, prefix: bool = False) -> bool:
        path = resource(raw)
        if path is None:
            return False
        if prefix:
            return raw.endswith("/") and any(name.startswith(path) for name in files)
        return path in files and Path(path).suffix.casefold() in {".js", ".mjs"}

    exact = {}
    has_scopes = False
    for region in _staged_script_regions(content):
        kind = region["script_type"]
        if region["src"] and region["language"] == "JavaScript":
            src = region["src"]
            if region["src_was_truncated"] or not admitted(src):
                raise LocalModuleError(src, "script source is not an admitted module")
            continue
        script = content[region["start_offset"]:region["end_offset"]]
        if kind == "importmap" and region["closed"]:
            try:
                data = json.loads(script)
            except ValueError:
                continue  # The syntax validator reports malformed import maps.
            if not isinstance(data, dict):
                continue
            scopes = data.get("scopes")
            has_scopes |= bool(scopes)
            maps = [data.get("imports"), *(scopes.values() if isinstance(scopes, dict) else ())]
            for entries in maps:
                if not isinstance(entries, dict):
                    continue
                for alias, raw in entries.items():
                    if not isinstance(raw, str):
                        continue  # Null and malformed mappings cannot grant access.
                    prefix = alias.endswith("/")
                    if not admitted(raw, prefix=prefix) or (
                        alias in aliases and resource(raw) != aliases[alias]
                    ):
                        raise LocalModuleError(alias, f"mapping {raw[:160]!r} is not an admitted target for this module")
                if entries is data.get("imports"):
                    exact.update(entries)
        elif kind == "module":
            for match in _header_imports(script, region["closed"]):
                name = match["specifier"]
                if isinstance(exact.get(name), str):
                    continue
                if has_scopes:
                    continue  # Chromium applies scope precedence and validates the actual requests.
                prefix = max((alias for alias in exact if alias.endswith("/") and name.startswith(alias)),
                             key=len, default="")
                if prefix:
                    raw = exact[prefix]
                    resolved = raw + name[len(prefix):] if isinstance(raw, str) else ""
                    if not admitted(resolved) or not (resource(resolved) or "").startswith(resource(raw) or ""):
                        raise LocalModuleError(name, "import-map prefix resolves outside its admitted modules")
                    continue
                if name.startswith(("./", "../", "/", "http:", "https:")):
                    if not admitted(name):
                        raise LocalModuleError(name, "module path is not admitted")
                else:
                    reason = ("add its exact manifest mapping before the module script"
                              if name in aliases else "no verified local module or mapping exists")
                    raise LocalModuleError(name, reason)


def check_inline_browser_syntax(content: str) -> None:
    """Parse inline scripts without executing them or loading their imports."""
    import os
    import shutil
    import subprocess
    import time

    node = shutil.which("node") or shutil.which("node.exe")
    deadline = time.monotonic() + 5.0
    for region in _staged_script_regions(content)[:16]:
        if region["src"]:
            continue
        start = region["start_offset"]
        script = content[start:region["end_offset"]]
        if not script.strip():
            continue
        message = None
        line = 1
        if region["script_type"] == "importmap":
            try:
                document = json.loads(script)
            except json.JSONDecodeError as exc:
                message, line = exc.msg, exc.lineno
            else:
                if not isinstance(document, dict) or any(
                    key in document and not isinstance(document[key], dict) for key in ("imports", "scopes")
                ):
                    message = "Import map must be a JSON object with object-valued imports and scopes"
        elif node and region["language"] == "JavaScript" and time.monotonic() < deadline:
            mode = "module" if region["script_type"] == "module" else "commonjs"
            try:
                parsed = subprocess.run(
                    [node, "--check", "--input-type=" + mode], input=script, encoding="utf-8",
                    capture_output=True, timeout=max(0.1, deadline - time.monotonic()),
                    env={key: value for key, value in os.environ.items() if key not in {"NODE_OPTIONS", "NODE_PATH"}},
                    check=False,
                )
            except (OSError, UnicodeError, subprocess.TimeoutExpired):
                continue  # The browser probe remains the fallback when the parser is unavailable.
            diagnostic = re.search(r"(?m)^SyntaxError: ([^\r\n]+)", parsed.stderr)
            location = re.search(r"(?m)^\[stdin\]:(\d+)\s*$", parsed.stderr)
            if parsed.returncode and diagnostic and location:
                message, line = diagnostic[1], int(location[1])
        if message:
            failure = ValueError(f"{region['language']} syntax check failed: {message[:240]}")
            failure.artifact_validation_stage = "syntax"
            failure.html_browser_diagnostics = [{
                "kind": "static_syntax", "name": "SyntaxError", "message": message[:240],
                "url": "about:blank", "line": content.count("\n", 0, start) + line,
                "location_kind": "inline_script",
            }]
            raise failure


def new_repair_diagnostic(previous: Exception, current: Exception) -> bool:
    """Only spend a second repair on a different, actionable precommit failure."""
    def key(error):
        stage = str(getattr(error, "artifact_validation_stage", ""))
        detail = str(error).strip()
        return stage, detail

    if (getattr(previous, "dependency_key", None)
            and getattr(previous, "dependency_key", None) == getattr(current, "dependency_key", None)):
        return False
    stage, detail = key(current)
    if key(previous) == (stage, detail):
        return False
    return (isinstance(current, SyntaxError)
            or stage in {"syntax", "module_resolution", "browser_load", "rendering", "local_dependency"}
            or detail.startswith("HTML dependency is missing (HTTP "))


def html_module_resolution(content: str, errors: Sequence[str], diagnostics: Sequence[dict],
                           requested_scripts: Sequence[str] = ()) -> dict | None:
    """Classify observed bare imports and derive only a mapping already supplied by the draft."""
    pattern = r"Failed to resolve module specifier\s+['\"]((?:@[\w.-]+/)?[\w][\w./-]{0,127})['\"]"
    matches = sorted({match[1] for message in errors for match in re.finditer(pattern, message, re.ASCII)})
    if not matches:
        return None
    primary = next((item for item in diagnostics if re.search(pattern, str(item.get("message", "")), re.ASCII)), {})
    origin = primary.get("url")
    regions = _staged_script_regions(content)
    modules = [region for region in regions if region["script_type"] == "module"]
    maps = [region for region in regions if region["script_type"] == "importmap"]
    evidence = {
        "specifiers": matches, "importer_url": origin if isinstance(origin, str) and origin.startswith("https://") else None,
        "requested_scripts": list(requested_scripts[:12]), "mapping": None, "insertion_offset": None,
        "module_tag": None, "draft_sha256": hashlib.sha256(content.encode("utf-8")).hexdigest(),
        "reason": "no_unique_pinned_namespace_import",
    }
    if not modules or len(matches) != 1:
        return evidence
    first = modules[0]
    evidence["module_tag"] = content[first["tag_offset"]:first["start_offset"]][:400]
    if maps:
        evidence.update(reason="existing_import_map_not_rewritten",
                        import_map=content[maps[0]["tag_offset"]:maps[0]["end_offset"]][:1200])
        return evidence
    name = matches[0]
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", name):
        return evidence
    version_pattern = rf"(?:^|/){re.escape(name)}@(\d+\.\d+\.\d+)(?:/|$)"
    text = "\n".join(content[part["start_offset"]:part["end_offset"]] for part in modules if not part["src"])
    versions = set(re.findall(version_pattern, text))
    # Also account for pin conflicts on the external module tags and observed script URLs.
    for url in [*(part["src"] for part in modules if part["src"]), *requested_scripts]:
        versions.update(re.findall(version_pattern, url))
    imports = re.findall(r"(?m)^[ \t]*import\s+\*\s+as\s+([A-Za-z_$][\w$]*)\s+from\s+['\"](https://[^'\"\s<>]+)['\"]", text)
    candidates = set()
    for alias, url in imports:
        try:
            parsed = urlsplit(url)
        except ValueError:
            continue
        if (alias.casefold() == name.casefold() and parsed.hostname and not parsed.username
                and not (parsed.query or parsed.fragment) and re.search(version_pattern, parsed.path)):
            candidates.add(url)
    if len(candidates) == 1 and len(versions) == 1:
        evidence.update(mapping={name: candidates.pop()}, insertion_offset=first["tag_offset"], reason="exact_pinned_import")
    return evidence


def repair_missing_import_map(content: str, evidence: dict) -> str:
    """Stage one insertion without rewriting any existing import map or changing a dependency URL."""
    if evidence.get("draft_sha256") != hashlib.sha256(content.encode("utf-8")).hexdigest():
        raise ValueError("the staged module draft changed")
    mapping = evidence.get("mapping")
    offset = evidence.get("insertion_offset")
    if not mapping or type(offset) is not int or not 0 <= offset < len(content):
        raise ValueError("unresolved module has no unambiguous pinned mapping in this draft")
    tag = '<script type="importmap">' + json.dumps({"imports": mapping}, ensure_ascii=True) + "</script>\n"
    return content[:offset] + tag + content[offset:]


def _inline_runtime_spans(content: str, source: dict, location: int, line_end: int) -> list[tuple[int, int]]:
    """Prioritize the fault and nearby lexical clues to a loop receiver's producers."""
    start, end = source["start_offset"], source["end_offset"]
    spans = [(max(start, location - 550), min(end, location + 550))]
    nearby = content[max(start, location - 550):min(end, line_end, location + 550)]
    loops = list(re.finditer(
        r"\bfor\s*\(\s*(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s+of\s+([A-Za-z_$][\w$]*)\s*\)",
        content[max(start, location - 550):location],
    ))
    for loop in reversed(loops):
        receiver, collection = map(re.escape, loop.groups())
        if not re.search(rf"(?<![\w$]){receiver}\s*[.\[]", nearby):
            continue
        pattern = re.compile(
            rf"(?<![\w$])(?:\b(?:const|let|var)\s+{collection}\s*=|"
            rf"{collection}\s*\.\s*(?:push|unshift|splice)\s*\()"
        )
        for match in pattern.finditer(content, start, end):
            spans.append((max(start, match.start() - 150), min(end, match.end() + 350)))
            if len(spans) == 12:
                break
        break
    return spans


def _focused_repair_ranges(content: str, dependency: str, regions: list[dict],
                           requested: Sequence[str], runtime_spans: Sequence[tuple[int, int]]) -> list[tuple[int, int]]:
    spans = []

    def include(start: int, end: int, padding: int) -> None:
        spans.append((max(0, start - padding), min(len(content), end + padding)))

    spans.extend(runtime_spans[:1])
    for anchor in requested[:8]:
        begin = content.find(anchor)
        if begin >= 0 and content.find(anchor, begin + 1) < 0:
            include(begin, begin + len(anchor), 220)
    spans.extend(runtime_spans[1:])
    if dependency:
        names = set()
        for region in regions:
            if region["script_type"] == "module":
                start = region["start_offset"]
                for match in _header_imports(content[start:region["end_offset"]], region["closed"]):
                    if match["specifier"] == dependency:
                        names.update(re.findall(r"[a-zA-Z_$][\w$]*", match["bindings"] or ""))
        for name in sorted(names - {"as"})[:8]:
            for match in re.finditer(rf"\b(?:const|let|var)\s+([a-zA-Z_$][\w$]*)\s*=\s*new\s+{re.escape(name)}\s*\(",
                                     content):
                names.add(match[1])
        for token in [dependency, *sorted(names - {"as"})[:8]]:
            pattern = re.escape(token) if token == dependency else rf"(?<![\w$]){re.escape(token)}(?![\w$])"
            for match in re.finditer(pattern, content):
                include(match.start(), match.end(), 385)
                if len(spans) >= 36:
                    break
            if len(spans) >= 36:
                break

    selected: list[tuple[int, int]] = []
    for span in spans:
        combined = []
        for start, end in sorted([*selected, span]):
            if combined and start <= combined[-1][1]:
                combined[-1] = (combined[-1][0], max(end, combined[-1][1]))
            else:
                combined.append((start, end))
        if len(combined) <= 8 and sum(end - start for start, end in combined) <= 12000:
            selected = combined
    return selected


def staged_repair_context(content: str, failure: Exception, suffix: str, *,
                          requested_anchors: Sequence[str] = ()) -> dict:
    """Keep bounded exact excerpts and supplied coordinates; never infer missing locations."""
    diagnostic = str(failure)[:500]
    browser = [item for item in getattr(failure, "html_browser_diagnostics", ())
               if isinstance(item, dict)][:4]
    syntax = [item for item in browser if item.get("name") == "SyntaxError"]
    primary = (syntax or browser or [{}])[0]
    module_resolution = getattr(failure, "html_module_resolution", None)
    error_class = primary.get("name") or type(failure).__name__
    line = getattr(failure, "lineno", None) if isinstance(failure, SyntaxError) else primary.get("line")
    column = getattr(failure, "offset", None) if isinstance(failure, SyntaxError) else primary.get("column")
    url = primary.get("url", "")
    draft_hash = hashlib.sha256(content.encode("utf-8")).hexdigest()
    receipt = getattr(failure, "verification_context", None)
    exact_document = (
        isinstance(receipt, dict) and receipt.get("network_policy") == "offline_exact_workspace"
        and receipt.get("artifact_sha256") == draft_hash
        and bool(url) and url == receipt.get("document_url")
    )
    lines = re.split(r"(?<=\n)|(?<=\r)(?!\n)", content) if exact_document else content.splitlines(keepends=True)
    same_source = isinstance(failure, SyntaxError) or url == "about:blank" or exact_document
    anchor = -1
    line_in_source = same_source and type(line) is int and 1 <= line <= len(lines)
    if line_in_source:
        anchor = sum(len(text) for text in lines[:line - 1])
    if anchor < 0:
        for match in re.finditer(r"https?://[^\s\"'<>]+", diagnostic):
            anchor = content.find(match.group().rstrip(".,;:)"))
            if anchor >= 0:
                break
    if anchor >= 0:
        start = max(0, anchor - 3000)
        excerpt = content[start:start + 6000]
    else:
        start = 0
        excerpt = content if len(content) <= 12000 else content[:6000] + "\n[omitted]\n" + content[-6000:]
    ranges = [{"draft_offset": start, "excerpt_offset": 0, "length": len(excerpt)}]
    if anchor < 0 and len(content) > 12000:
        ranges = [{"draft_offset": 0, "excerpt_offset": 0, "length": 6000},
                  {"draft_offset": len(content) - 6000,
                   "excerpt_offset": 6000 + len("\n[omitted]\n"), "length": 6000}]
    artifact_language = {".py": "Python", ".html": "HTML", ".htm": "HTML"}.get(suffix.casefold(), "text")
    regions = _staged_script_regions(content) if suffix.casefold() in {".html", ".htm"} else []
    source = None
    runtime_spans = []
    if (line_in_source and type(column) is int and 1 <= column <= len(lines[line - 1]) + 1
            # Browser columns can count UTF-16 units, unlike Python string offsets.
            and (isinstance(failure, SyntaxError) or lines[line - 1].isascii())):
        location = anchor + column - 1
        source = next((region for region in regions if not region["src"]
                       and region["start_offset"] <= location < region["end_offset"]), None)
        if exact_document and source and source["language"] == "JavaScript" and not syntax:
            runtime_spans = _inline_runtime_spans(content, source, location, anchor + len(lines[line - 1]))
    dependency = str(getattr(failure, "dependency_key", "") or "")
    focused = _focused_repair_ranges(content, dependency, regions, requested_anchors, runtime_spans)
    if focused:
        separator = "\n[omitted]\n"
        excerpts = []
        ranges = []
        cursor = 0
        for start, end in focused:
            excerpts.append(content[start:end])
            ranges.append({"draft_offset": start, "excerpt_offset": cursor, "length": end - start})
            cursor += end - start + len(separator)
        excerpt = separator.join(excerpts)
        start = focused[0][0]
    for index, region in enumerate(ranges, 1):
        region["excerpt_id"] = f"excerpt-{index}"
    return {
        "diagnostic": diagnostic, "error_class": error_class,
        "validation_phase": ("syntax" if isinstance(failure, SyntaxError) or syntax else
                             "local_dependency" if dependency else
                             "module_resolution" if module_resolution else "runtime_or_artifact"),
        "artifact_language": artifact_language,
        "expected_language": source["language"] if source else artifact_language,
        "reported_location": {"url": url, "line": line, "column": column},
        "located_script": source,
        "script_regions": regions[:16], "script_regions_truncated": len(regions) > 16,
        "importmap_hints": importmap_issues(content) if suffix.casefold() in {".html", ".htm"} else [],
        "browser_diagnostics": browser, "module_resolution": module_resolution, "rejected_draft_excerpt": excerpt,
        "excerpt_start": start, "excerpt_ranges": ranges,
        "draft_sha256": draft_hash,
        "draft_was_truncated": sum(region["length"] for region in ranges) < len(content),
    }


def repair_staged_text(content: str, patch: dict, context: dict, *, host_anchors: bool = False) -> str:
    """Apply original-snapshot edits in memory atomically; never write or grant authority."""
    if not isinstance(patch, dict):
        raise ValueError("the bounded patch has invalid fields")  # noqa: TRY004 - Public validation exception contract.
    patches = patch["patches"] if set(patch) == {"patches"} else [patch]
    if not isinstance(patches, list) or not 1 <= len(patches) <= 8:
        raise ValueError("the bounded patch set requires one to eight patches")
    if hashlib.sha256(content.encode()).hexdigest() != context.get("draft_sha256"):
        raise ValueError("the staged draft hash changed")
    intervals = []
    old_size = new_size = 0
    anchors = [item["old_text"] for item in patches if isinstance(item, dict)
               and isinstance(item.get("old_text"), str) and 1 <= len(item["old_text"]) <= 4096]
    excerpt = context["rejected_draft_excerpt"]

    def shown(offset: int, old: str, ranges: Sequence[dict]) -> bool:
        for region in ranges:
            relative = offset - region["draft_offset"]
            start = region["excerpt_offset"] + relative
            if (0 <= relative and relative + len(old) <= region["length"]
                    and excerpt[start:start + len(old)] == old):
                return True
        return False

    for number, item in enumerate(patches, 1):
        if not isinstance(item, dict) or set(item) not in (
                {"old_text", "new_text"}, {"old_text", "new_text", "old_offset"},
                {"old_text", "new_text", "excerpt_id"}):
            raise ValueError("the bounded patch has invalid fields")
        old, new = item["old_text"], item["new_text"]
        if (not isinstance(old, str) or not isinstance(new, str) or not old or not new
                or len(old) > 4096 or len(new) > 4096 or old == new):
            raise ValueError("the bounded patch has invalid or unchanged fields")
        old_size += len(old)
        new_size += len(new)
        if old_size > 4096 or new_size > 4096:
            raise ValueError("the bounded patch set exceeds the aggregate text limit")
        ranges = context["excerpt_ranges"]
        if "excerpt_id" in item:
            ranges = [region for region in ranges if region.get("excerpt_id") == item["excerpt_id"]]
            if len(ranges) != 1:
                raise StagedAnchorError("unknown staged repair excerpt; use a supplied excerpt ID", anchors)

        offset = item.get("old_offset")
        if "old_offset" in item and type(offset) is not int:
            raise ValueError("the staged patch offset must be an integer")
        if (not host_anchors and type(offset) is int and offset >= 0 and content[offset:offset + len(old)] == old
                and shown(offset, old, ranges)):
            pass
        elif "excerpt_id" in item:
            region = ranges[0]
            begin = region["draft_offset"]
            end = begin + region["length"]
            offset = content.find(old, begin, end)
            if offset < 0 or not shown(offset, old, ranges):
                raise StagedAnchorError("the staged patch occurrence is outside the diagnosed excerpt", anchors)
            if content.find(old, offset + 1, end) >= 0:
                raise StagedAnchorError("the patch target is not unique in the selected excerpt", anchors)
        else:
            offset = content.find(old)
            if offset < 0:
                raise StagedAnchorError("the patch target is absent from the staged file; quote exact original text", anchors)
            if content.find(old, offset + 1) >= 0:
                raise StagedAnchorError("the patch target is not unique in the staged file; quote more context or name an excerpt", anchors)
            if not shown(offset, old, ranges):
                raise StagedAnchorError("the staged patch occurrence is outside the diagnosed excerpt", anchors)
        intervals.append((offset, offset + len(old), number, new))
    intervals.sort()
    conflicts = [
        {"edits": sorted((left[2], right[2])),
         "shared_old_text_excerpt": content[right[0]:min(left[1], right[1], right[0] + 80)]}
        for left, right in combinations(intervals, 2) if left[1] > right[0]
    ]
    if conflicts:
        raise StagedPatchConflict(conflicts)
    result = content
    for start, end, _, new in reversed(intervals):
        result = result[:start] + new + result[end:]
    if len(result) > 160000:
        raise ValueError("the repaired file exceeds the staging capacity")
    return result


def validate_tool_history(messages: Sequence[dict[str, Any]]) -> None:
    """Require exact, unique call/result pairs without inventing missing receipts."""
    pending: set[str] = set()
    for message in messages:
        role = message.get("role")
        if role == "tool":
            key = message.get("tool_call_id")
            if not isinstance(key, str) or key not in pending:
                raise ValueError("Invalid tool history: unmatched or duplicate tool result")
            pending.remove(key)
            continue
        if pending:
            raise ValueError("Invalid tool history: missing tool result before the next message")
        calls = message.get("tool_calls") or []
        if calls and role != "assistant":
            raise ValueError("Invalid tool history: only an assistant may supply tool calls")
        for call in calls:
            key = call.get("id") if isinstance(call, dict) else None
            if not isinstance(key, str) or not key or key in pending:
                raise ValueError("Invalid tool history: missing or duplicate tool call ID")
            pending.add(key)
    if pending:
        raise ValueError("Invalid tool history: missing terminal tool results")


def append_recovery_instruction(messages: Sequence[dict[str, Any]], instruction: str) -> list[dict[str, Any]]:
    """Keep tool results byte-for-byte and avoid a user turn immediately after them."""
    validate_tool_history(messages)
    result = [dict(message) for message in messages]
    if result and result[-1].get("role") == "tool":
        index = next((i for i in range(len(result) - 1, -1, -1) if result[i].get("role") == "user"), None)
        if index is None:
            raise ValueError("Cannot place recovery guidance without an existing user task")
    elif result and result[-1].get("role") == "user":
        index = len(result) - 1
    else:
        result.append({"role": "user", "content": instruction})
        return result
    content = result[index].get("content", "")
    if isinstance(content, str):
        result[index]["content"] = content + "\n\n" + instruction
    elif isinstance(content, list):
        result[index]["content"] = [*content, {"type": "text", "text": instruction}]
    else:
        raise TypeError("Unsupported user-message content for wrapper recovery")
    return result


def python_edit_error(content: str, path: Path, prompt: str) -> dict[str, Any] | None:
    """Compile the complete candidate, without execution or escape conversion."""
    if path.suffix.casefold() != ".py":
        return None
    # Only a positive, explicit user request may intentionally keep malformed code.
    unquoted = re.sub(r"```.*?```|`[^`]*`|\"[^\"]*\"|'[^']*'", "", prompt, flags=re.DOTALL)
    for clause in re.split(r"[;\n]+|[.!?](?=\s)", unquoted):
        if re.search(r"\b(?:do\s+not|don't|never|without|explain|says?|quoted?)\b", clause, re.IGNORECASE):
            continue
        if re.search(r"^\s*(?:please\s+)?(?:create|write|make|keep|leave)\b.{0,200}"
                     r"\bintentionally\s+(?:invalid|malformed|incomplete)\s+Python\b", clause, re.IGNORECASE):
            return None
    try:
        compile(content, str(path), "exec", dont_inherit=True)
    except (SyntaxError, ValueError) as exc:
        return {"status": "invalid_patch_content", "path": str(path),
                "reason": getattr(exc, "msg", str(exc)), "line": getattr(exc, "lineno", None) or 1,
                "offset": getattr(exc, "offset", None), "files_unchanged": True,
                "instruction": "The complete candidate is invalid Python; no patch was dispatched. "
                               "Correct only the authorized edit from its exact current snapshot within the "
                               "remaining recovery budget. Do not unescape text automatically or replay a mutation."}
    return None
