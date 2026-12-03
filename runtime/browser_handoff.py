"""Bounded URL extraction and an explicit, non-verifying desktop handoff."""
from __future__ import annotations

import base64
import json
import os
import re
import shutil
import stat
import subprocess
from pathlib import Path
from urllib.parse import urlsplit

MAX_URLS = 64
MAX_SOURCE_BYTES = 1024 * 1024
_SUFFIXES = {".md", ".markdown", ".txt", ".csv", ".tsv"}
_REQUEST = re.compile(
    r"\s*(?:please\s+)?open\s+(?:(?:all|the)\s+)*(?:urls?|links?)\s+"
    r"(?:from|in)\s+(?P<path>`[^`\r\n]+`|\"[^\"\r\n]+\"|'[^'\r\n]+'|[^\s`'\";]+)"
    r"(?P<destination>(?:\s+(?:as\s+(?:browser\s+)?tabs?|(?:in|using|with)\s+"
    r"(?:(?:a|an|the)\s+)?(?:new\s+)?(?:default\s+)?"
    r"(?:(?:mozilla\s+)?firefox|(?:microsoft\s+)?edge|(?:google\s+)?chrome|browser|window|tabs?)"
    r"(?:\s+(?:browser|window))?)){0,3})[.!]?\s*",
    re.IGNORECASE,
)
_URL = re.compile(r"\bhttps?://[^\s<>\"'|]+", re.IGNORECASE)
_BROWSERS = {"firefox": "Firefox", "edge": "Microsoft Edge", "chrome": "Google Chrome"}
_LINUX = {"firefox": ("firefox",), "edge": ("microsoft-edge", "microsoft-edge-stable"),
          "chrome": ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser")}


def file_request(prompt: str) -> tuple[str, bool, str] | None:
    if match := _REQUEST.fullmatch(prompt):
        path = match["path"].strip("`\"'").rstrip(".!")
        if Path(path).suffix.casefold() in _SUFFIXES:
            destination = match["destination"]
            return path, bool(re.search(r"\bwindow\b", destination, re.IGNORECASE)), destination
    return None


def _eligible_url(url: object) -> bool:
    if not isinstance(url, str) or not 0 < len(url) <= 4096 or re.search(r"[\s\x00-\x1f\x7f\"<>\\|]", url):
        return False
    try:
        parsed = urlsplit(url)
        return (parsed.scheme in {"http", "https"} and bool(parsed.hostname)
                and parsed.username is None and parsed.port != 0)
    except ValueError:
        return False


def extract_links(workspace: Path, relative: str, *, limit: int = MAX_URLS) -> list[str]:
    relative = relative.replace("\\", "/")
    parts = relative.split("/")
    if (any(part in {"", ".", ".."} for part in parts) or ":" in relative or len(relative) > 256
            or any(part.startswith(".") for part in parts) or re.search(r"[\x00-\x1f\x7f]", relative)):
        raise ValueError("Name a text file by its exact workspace-relative path.")
    target = workspace / relative
    if target.suffix.casefold() not in _SUFFIXES:
        raise ValueError("Use a supported text file (.md, .txt, .csv or .tsv).")
    if target.resolve(strict=True) != target:
        raise ValueError("The source file path must not use links or aliases.")
    before = target.stat()
    if not stat.S_ISREG(before.st_mode) or before.st_size > MAX_SOURCE_BYTES:
        raise ValueError("The source must be a regular text file of at most 1 MiB.")
    with target.open("rb") as handle:
        opened = os.fstat(handle.fileno())
        if not os.path.samestat(before, opened):
            raise ValueError("The source changed before it could be read.")
        raw = handle.read(MAX_SOURCE_BYTES + 1)
        after = os.fstat(handle.fileno())
    if (len(raw) > MAX_SOURCE_BYTES or len(raw) != opened.st_size or target.resolve(strict=True) != target
            or not os.path.samestat(after, target.stat())
            or (opened.st_size, opened.st_mtime_ns, opened.st_ctime_ns)
            != (after.st_size, after.st_mtime_ns, after.st_ctime_ns)):
        raise ValueError("The source changed while reading it; no URLs were dispatched.")
    if b"\x00" in raw:
        raise ValueError("The source is not a supported UTF-8 text file.")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeError as exc:
        raise ValueError("The source is not a supported UTF-8 text file.") from exc
    found = {}
    for match in _URL.finditer(text):
        url = match[0]
        # Ignore dangling Markdown/prose delimiters, but keep balanced URL parentheses.
        while url and (url[-1] in ".,;" or url[-1] == ")" and url.count(")") > url.count("(")
                       or url[-1] == "]" and url.count("]") > url.count("[")):
            url = url[:-1]
        if _eligible_url(url):
            found.setdefault(url, None)
    if len(found) > limit:
        raise ValueError(f"Found {len(found)} distinct URLs; the one-batch limit is {limit}. No subset was sent.")
    return list(found)


_WINDOWS_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
$request = [Console]::In.ReadToEnd() | ConvertFrom-Json
$name = $request.browser
if ($name -eq 'default') {
    $choice = (Get-ItemProperty -LiteralPath 'HKCU:\Software\Microsoft\Windows\Shell\Associations\UrlAssociations\https\UserChoice' -ErrorAction SilentlyContinue).ProgId
    $name = switch -Regex ($choice) {
        '^FirefoxURL(?:-|$)' { 'firefox'; break }
        '^ChromeHTML(?:[.-]|$)' { 'chrome'; break }
        '^MSEdgeHTM(?:[.-]|$)' { 'edge'; break }
        default { '' }
    }
}
if (-not $name) { Write-Output 'blocked:unsupported_default'; exit 0 }
$exe = @{ firefox = 'firefox.exe'; chrome = 'chrome.exe'; edge = 'msedge.exe' }[$name]
$folder = @{ firefox = 'Mozilla Firefox'; chrome = 'Google\Chrome\Application'; edge = 'Microsoft\Edge\Application' }[$name]
if (-not $exe) { Write-Output 'blocked:unsupported_default'; exit 0 }
if ((Get-Process -Id $PID).SessionId -eq 0) { Write-Output 'blocked:no_desktop'; exit 0 }
$paths = @()
foreach ($hive in @('HKCU:', 'HKLM:')) {
    $key = "$hive\SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\$exe"
    $value = Get-ItemProperty -LiteralPath $key -ErrorAction SilentlyContinue
    if ($value) { $paths += $value.'(default)' }
}
foreach ($root in @($env:ProgramFiles, ${env:ProgramFiles(x86)}, $env:LOCALAPPDATA)) {
    if ($root) { $paths += Join-Path (Join-Path $root $folder) $exe }
}
$browserPath = $paths | Where-Object { $_ -and [IO.Path]::IsPathRooted($_) -and
    [IO.Path]::GetFileName($_) -eq $exe -and (Test-Path -LiteralPath $_ -PathType Leaf) } | Select-Object -First 1
if (-not $browserPath) { Write-Output 'blocked:no_browser'; exit 0 }
$arguments = @($request.urls)
# Firefox groups multiple bare URLs in one new window; -new-window consumes just one URI.
if ($request.new_window -and $name -ne 'firefox') { $arguments = @('--new-window') + $arguments }
if ($request.new_window -and $name -eq 'firefox' -and $arguments.Count -eq 1) { $arguments = @('-new-window') + $arguments }
if (-not $request.new_window -and $name -eq 'firefox') { $arguments = @($arguments | ForEach-Object { '-new-tab'; $_ }) }
Start-Process -FilePath $browserPath -ArgumentList ($arguments -join ' ')
Write-Output "dispatched:$name"
"""


def _result(status: str, browser: str, requested: int, dispatched: int | None, *, reason: str = "") -> dict:
    return {"status": status, "browser": browser, "requested_count": requested,
            "dispatched_count": dispatched, "verified_count": 0, "reason": reason}


def handoff(urls: list[str], browser: str = "default", *, new_window: bool = False, wsl: bool = False) -> dict:
    """Dispatch once, outside the owned command job; never infer opened tabs."""
    requested = len(urls)
    if browser not in {*_BROWSERS, "default"}:
        return _result("browser_blocked", browser, requested, 0, reason="Choose Firefox, Chrome, Edge or the default browser.")
    if not 1 <= requested <= MAX_URLS or not all(_eligible_url(url) for url in urls):
        return _result("browser_blocked", browser, requested, 0, reason="Invalid URL or batch too large; nothing was sent.")
    if sum(len(url.encode("utf-16-le")) // 2 + 1 for url in urls) > 24000:
        return _result("browser_blocked", browser, requested, 0, reason="The complete URL batch exceeds the launch limit.")
    if os.name == "nt" or wsl:
        powershell = shutil.which("powershell.exe") or shutil.which("pwsh.exe")
        if not powershell:
            return _result("browser_blocked", browser, requested, 0, reason="Windows PowerShell interop is unavailable.")
        encoded = base64.b64encode(_WINDOWS_SCRIPT.encode("utf-16-le")).decode("ascii")
        request = json.dumps({"browser": browser, "urls": urls, "new_window": new_window}, ensure_ascii=True)
        try:
            result = subprocess.run(
                [powershell, "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded], input=request,
                encoding="utf-8", errors="replace", capture_output=True, timeout=15, check=False,
            )
        except OSError:
            return _result("browser_blocked", browser, requested, 0, reason="Could not start the Windows desktop launcher.")
        except subprocess.TimeoutExpired:
            return _result("browser_handoff_unknown", browser, requested, None, reason="The desktop launcher timed out.")
        marker = result.stdout.strip()
        if result.returncode == 0:
            selected = marker.removeprefix("dispatched:")
            if marker.startswith("dispatched:") and selected in _BROWSERS and browser in {selected, "default"}:
                return _result("browser_dispatched", selected, requested, requested)
            if marker in {"blocked:unsupported_default", "blocked:no_browser", "blocked:no_desktop"}:
                return _result("browser_blocked", browser, requested, 0, reason="No supported browser or interactive desktop was available.")
        return _result("browser_handoff_unknown", browser, requested, None, reason="No matching desktop handoff receipt was returned.")

    selected = browser
    if selected == "default":
        try:
            default = subprocess.run(["xdg-settings", "get", "default-web-browser"], capture_output=True,
                                     text=True, check=True, timeout=5).stdout.strip().casefold()
        except (OSError, subprocess.SubprocessError):
            default = ""
        selected = next((name for name, commands in _LINUX.items()
                         if any(default in {f"{command}.desktop", f"{command}_{command}.desktop"} for command in commands)), "")
    executable = next((path for command in _LINUX.get(selected, ()) if (path := shutil.which(command))), None)
    if executable is None:
        return _result("browser_blocked", browser, requested, 0, reason="No supported desktop browser was found.")
    arguments = urls
    if new_window:
        if selected != "firefox" or len(urls) == 1:
            arguments = ["-new-window" if selected == "firefox" else "--new-window", *urls]
    elif selected == "firefox":
        arguments = [value for url in urls for value in ("-new-tab", url)]
    try:
        subprocess.Popen([executable, *arguments], stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    except OSError:
        return _result("browser_blocked", selected, requested, 0, reason="Could not start the desktop browser launcher.")
    return _result("browser_dispatched", selected, requested, requested)


def describe(result: dict) -> str:
    browser = _BROWSERS.get(result.get("browser"), "the desktop browser")
    count = result.get("requested_count", 0)
    dispatched = result.get("dispatched_count")
    if result.get("status") == "browser_dispatched" and type(dispatched) is int and dispatched == count and count > 0:
        message = f"Sent {dispatched} of {count} requested URLs to {browser}. Tabs were not verified."
    elif dispatched is None:
        message = f"Could not confirm the handoff of {count} URLs to {browser}. {result.get('reason', '')} No retry was made."
    else:
        message = f"No URLs were sent. {result.get('reason', '')}"
    return message + "\n\n[Completion status: partial]"
