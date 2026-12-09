"""Negotiate the optional n-gram decoder for a Qubitz-owned server launch."""

from __future__ import annotations

import os
import re
import subprocess

from .gpu_devices import native_path
from .startup_progress import report

_OPTION = "--spec-type"
_MODE = "ngram-simple"
_HELP = re.compile(r"(?m)^[ \t]*--spec-type[ \t]+([a-z0-9_,|\[\]-]+)(?=[ \t\r\n]|$)")


def _help_text(server, executable):
    cache = getattr(type(server), "_qubitz_server_help_cache", {})
    if executable in cache:
        return cache[executable]
    try:
        probe = subprocess.run(
            [native_path(executable), "--help"],
            cwd=server.runtime_workspace,
            capture_output=True,
            text=True,
            errors="replace",
            timeout=10,
            check=False,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.SubprocessError):
        return ""
    return probe.stdout + "\n" + probe.stderr if probe.returncode == 0 else ""


def _ngram_plan(command, help_text):
    matches = [
        (i, flag) for i, flag in enumerate(command[1:], 1)
        if flag == _OPTION or flag.startswith(_OPTION + "=")
    ]
    if len(matches) > 1:
        return command, "multiple explicit speculation options; existing options preserved"
    modes = []
    if matches:
        index, flag = matches[0]
        inline = "=" in flag
        if not inline and index + 1 == len(command):
            return command, "incomplete speculation option; existing options preserved"
        value = flag.split("=", 1)[1] if inline else command[index + 1]
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]*(?:,[a-z0-9][a-z0-9-]*)*", value):
            return command, "unrecognized speculation option; existing options preserved"
        modes = [] if value == "none" else value.split(",")
        # A caller or variant that explicitly chooses a different n-gram keeps its policy.
        if any(mode.startswith("ngram-") for mode in modes):
            return command, "an explicit N-gram mode is already configured"
    if not help_text.strip():
        return command, "backend capability help could not be verified"
    option = _HELP.search(help_text)
    if option is None:
        return command, "backend does not advertise a compatible --spec-type option"
    advertised = re.split("[,|]", option[1].strip("[]"))
    if _MODE not in advertised:
        return command, "backend does not advertise ngram-simple"
    if any(mode not in advertised for mode in modes):
        return command, "the current speculation mode is not advertised alongside ngram-simple"
    if modes and "comma-separated list" not in help_text[option.start():option.end() + 180].lower():
        return command, "combining ngram-simple with the current speculation mode is not verified"
    replacement = ",".join([*modes, _MODE])
    if not matches:
        return [*command, _OPTION, replacement], ""
    if inline:
        return [*command[:index], _OPTION + "=" + replacement, *command[index + 1:]], ""
    return [*command[:index + 1], replacement, *command[index + 2:]], ""


def ngram_launch_command(command, help_text):
    """Return a new argv only if the selected modes can be combined explicitly."""
    return _ngram_plan(command, help_text)[0]


def configure_owned_ngram(server, command):
    config = getattr(server, "config", None)
    if config is None or not getattr(config, "ngram_enabled", True):
        return command
    if os.environ.get("LLAMA_ARG_SPEC_TYPE"):
        report("N-gram preference skipped: LLAMA_ARG_SPEC_TYPE is set")
        return command
    updated, reason = _ngram_plan(command, _help_text(server, command[0]))
    if updated is not command:
        report("N-gram requested for the owned llama.cpp startup")
    elif reason == "an explicit N-gram mode is already configured":
        report("N-gram preference unchanged: " + reason)
    else:
        report("N-gram preference not applied: " + reason)
    return updated
