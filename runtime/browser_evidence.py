"""Exact resource admission and explicit browser-verification scope; no acquisition."""
from __future__ import annotations

import base64
import hashlib
import json
import mimetypes
import re
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit

WORKSPACE_MANIFEST = ".qubitz-browser-assets.json"
WORKSPACE_ORIGIN = "http://127.0.0.1:18765"
_MAX_LOCAL_ASSETS = 24
_MAX_LOCAL_BYTES = 8 * 1024 * 1024


@dataclass(frozen=True)
class CachedResource:
    path: Path
    sha256: str
    version: str = ""


@dataclass(frozen=True)
class WorkspaceGraph:
    root: Path
    files: dict[str, CachedResource]
    imports: dict[str, str]

    def relative_imports(self, target: Path) -> dict[str, str]:
        import posixpath

        parent = self.target_name(target).rpartition("/")[0] or "."
        result = {}
        for alias, name in self.imports.items():
            relative = posixpath.relpath(name, parent)
            result[alias] = relative if relative.startswith("../") else "./" + relative
        return result

    def target_name(self, target: Path) -> str:
        if target.resolve() != target.absolute() or not target.is_relative_to(self.root):
            raise ValueError("Browser target escapes or aliases the active workspace")
        name = target.relative_to(self.root).as_posix()
        if name in self.files:
            raise ValueError("Browser target is a declared dependency")
        return name

    def probe(self, target: Path) -> dict:
        files = {}
        total = 0
        for name, resource in self.files.items():
            total += resource.path.stat().st_size
            if total > _MAX_LOCAL_BYTES:
                raise ValueError("Workspace browser assets exceed the probe size limit")
            raw = resource_bytes(resource)
            files[WORKSPACE_ORIGIN + "/" + quote(name, safe="/")] = {
                "body": base64.b64encode(raw).decode("ascii"),
                "mime": ("text/javascript" if resource.path.suffix.lower() in {".js", ".mjs"}
                         else mimetypes.guess_type(name)[0] or "application/octet-stream"),
            }
        return {"document": WORKSPACE_ORIGIN + "/" + quote(self.target_name(target), safe="/"), "files": files}


def workspace_graph(root: Path) -> WorkspaceGraph | None:
    """Resolve only an explicit project-local manifest, never a repository-wide scan."""
    root = root.resolve()
    manifest = root / WORKSPACE_MANIFEST
    if manifest.is_symlink():
        raise ValueError("Aliased workspace browser manifest")
    if not manifest.exists():
        return None
    if not manifest.is_file() or manifest.stat().st_size > 32768:
        raise ValueError("Invalid workspace browser manifest")

    def unique_fields(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("Duplicate workspace browser manifest field")
            result[key] = value
        return result

    data = json.loads(manifest.read_text(encoding="utf-8"), object_pairs_hook=unique_fields)
    if (not isinstance(data, dict) or set(data) != {"schema_version", "version", "files", "imports"}
            or type(data["schema_version"]) is not int or data["schema_version"] != 1
            or not isinstance(data["version"], str) or not re.fullmatch(r"[a-zA-Z0-9._+-]{1,48}", data["version"])
            or not isinstance(data["files"], dict) or not 1 <= len(data["files"]) <= _MAX_LOCAL_ASSETS
            or not isinstance(data["imports"], dict) or len(data["imports"]) > _MAX_LOCAL_ASSETS):
        raise ValueError("Invalid workspace browser manifest")
    files = {}
    total = 0
    for name, digest in data["files"].items():
        if (not isinstance(name, str) or not re.fullmatch(r"[a-zA-Z0-9._ /-]{1,180}", name)
                or any(not part or part.startswith(".") for part in name.split("/"))
                or not isinstance(digest, str) or not re.fullmatch(r"[a-f0-9]{64}", digest)):
            raise ValueError("Invalid workspace browser asset path or hash")
        path = root / name
        if (not path.is_file() or path.resolve() != path or
                any(parent.is_symlink() for parent in (path, *path.parents))):
            raise ValueError("Workspace browser asset is absent or aliases another path")
        total += path.stat().st_size
        if total > _MAX_LOCAL_BYTES:
            raise ValueError("Workspace browser assets exceed the probe size limit")
        resource = CachedResource(path, digest, data["version"])
        resource_bytes(resource)
        files[name] = resource
    for alias, name in data["imports"].items():
        if (not re.fullmatch(r"@?[a-zA-Z0-9][a-zA-Z0-9._/-]{0,127}", alias)
                or any(part in {"", ".", ".."} for part in alias.split("/"))
                or not isinstance(name, str) or name not in files
                or files[name].path.suffix.lower() not in {".js", ".mjs"}):
            raise ValueError("Invalid workspace browser module mapping")
    return WorkspaceGraph(root, files, data["imports"])


def open_probe_page(context, page, payload: dict, fallback, blocked: list | None = None,
                    served: list | None = None) -> None:
    local = payload.get("local")
    if not local:
        context.route("**/*", fallback)
        page.set_content(payload["content"], wait_until="domcontentloaded", timeout=8000)
        return
    document = local["document"]
    resources = local["files"]
    policy = ("default-src 'none'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; "
              "img-src 'self' data: blob:; font-src 'self'; connect-src 'self'; base-uri 'none'; "
              "form-action 'none'; object-src 'none'; frame-src 'none'; worker-src 'none'")

    def route(request):
        url = request.request.url
        if request.request.method == "GET" and url == document and request.request.resource_type == "document":
            request.fulfill(body=payload["content"], content_type="text/html; charset=utf-8",
                            headers={"Content-Security-Policy": policy})
        elif request.request.method == "GET" and url in resources:
            resource = resources[url]
            request.fulfill(body=base64.b64decode(resource["body"]), content_type=resource["mime"])
            if served is not None and url not in served:
                served.append(url)
        else:
            if blocked is not None:
                blocked.append(url[:200])
            request.abort()

    context.route("**/*", route)
    context.route_web_socket("**/*", lambda ws: ws.close())
    page.goto(document, wait_until="domcontentloaded", timeout=8000)


def resource_bytes(resource: CachedResource) -> bytes:
    if any(path.is_symlink() for path in (resource.path, *resource.path.parents)):
        raise ValueError("Aliased browser resource")
    raw = resource.path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != resource.sha256:
        raise ValueError("Cached browser resource SHA-256 mismatch")
    return raw


def cached_browser_resources(root: Path | None = None) -> dict[str, CachedResource]:
    root = (root or Path(__file__).resolve().parents[1]).resolve()
    catalog = root / "runtime/browser_resources.json"
    if any(path.is_symlink() for path in (catalog, *catalog.parents)):
        raise ValueError("Aliased browser resource catalog")
    data = json.loads(catalog.read_text(encoding="utf-8"))
    if data.get("schema_version") != 1 or not isinstance(data.get("resources"), list):
        raise ValueError("Unsupported browser resource catalog")
    result = {}
    for entry in data["resources"]:
        relative = entry["path"]
        if (not isinstance(relative, str) or "\\" in relative or ":" in relative
                or any(part in {"", ".", ".."} for part in relative.split("/"))):
            raise ValueError("Invalid browser resource path")
        path = root / relative
        if not path.resolve().is_relative_to(root) or not re.fullmatch(r"[0-9a-f]{64}", entry["sha256"]):
            raise ValueError("Browser resource escapes its catalog or lacks a pinned hash")
        resource = CachedResource(path, entry["sha256"], entry.get("version", ""))
        for url in entry["urls"]:
            parsed = urlsplit(url)
            if parsed.scheme != "https" or not parsed.netloc or parsed.fragment or parsed.username or url in result:
                raise ValueError("Invalid or duplicate admitted resource URL")
            result[url] = resource
    return result


def resource_capabilities() -> dict:
    available, unavailable = [], []
    for url, resource in cached_browser_resources().items():
        try:
            resource_bytes(resource)
        except (OSError, ValueError) as exc:
            unavailable.append({"url": url, "reason": str(exc)})
        else:
            available.append({"url": url, "sha256": resource.sha256, "version": resource.version})
    return {"available": available, "unavailable": unavailable, "acquisition_allowed": False,
            "scope": "Available exact cached bytes, not proof an artifact uses them or renders correctly."}


def verification_context(content: str | bytes, *, origin: str, network_policy: str,
                         engine: str = "chromium", admitted: dict[str, CachedResource] | None = None,
                         online_hosts: tuple[str, ...] | list[str] = ()) -> dict:
    raw = content.encode("utf-8") if isinstance(content, str) else content
    return {"schema_version": 1, "artifact_sha256": hashlib.sha256(raw).hexdigest(),
            "origin": origin, "network_policy": network_policy, "browser_engine": engine,
            "admitted_resources": [{"url": url, "sha256": item.sha256, "version": item.version}
                                   for url, item in sorted((admitted or {}).items())],
            "online_hosts": sorted(online_hosts),
            "scope": "This resource policy only; load is not behavior, offline portability or scientific verification."}


class OfflineResources:
    """Serve only owned workspace files or explicitly hash-bound cached URLs."""

    def __init__(self, root: Path, cached: dict[str, CachedResource] | None = None,
                 *, origin: str = "http://127.0.0.1:18765"):
        self.root = root.resolve()
        self.origin = urlsplit(origin)
        self.cached = dict(cached or {})
        self.blocked: list[str] = []
        self.served: list[dict] = []
        self.failures: list[dict] = []

    def route(self, route):
        url = route.request.url
        try:
            parsed = urlsplit(url)
            resource = self.cached.get(url)
            if resource is not None:
                path = resource.path
                raw = resource_bytes(resource)
            elif parsed.scheme == self.origin.scheme and parsed.netloc == self.origin.netloc:
                path = self.root / unquote(parsed.path).lstrip("/")
                if not path.resolve().is_relative_to(self.root):
                    raise ValueError("Workspace resource escapes its root")
                if any(parent.is_symlink() for parent in (path, *path.parents)):
                    raise ValueError("Aliased browser resource")
                raw = path.read_bytes()
            else:
                self.blocked.append(url)
                route.abort()
                return
            digest = hashlib.sha256(raw).hexdigest()
            mime = "text/javascript" if path.suffix.lower() in {".js", ".mjs"} else mimetypes.guess_type(path)[0]
            route.fulfill(body=raw, content_type=mime, headers={"Access-Control-Allow-Origin": "*"})
            self.served.append({"url": url, "path": str(path), "bytes": len(raw), "sha256": digest})
        except (OSError, ValueError) as exc:
            self.failures.append({"url": url, "exception_type": type(exc).__name__, "message": str(exc)})
            self.blocked.append(url)
            route.abort()
