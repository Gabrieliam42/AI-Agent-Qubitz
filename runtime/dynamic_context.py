"""Size an owned context before generation, without changing its configured limit."""

import base64
import json
import re
from contextlib import contextmanager

INITIAL_LIMIT = 131072
SHORT_CREATION_WINDOW = 32768


def configured_ceiling(config):
    current = config.num_ctx
    if current == getattr(config, "_qubitz_effective_num_ctx", None):
        return getattr(config, "_qubitz_requested_num_ctx", current)
    return current


def limit(config, variant_default):
    return min(configured_ceiling(config), variant_default)


def launch_context_request(server):
    directory = getattr(server, "_qubitz_lifetime_directory", None)
    if directory is None:
        return None
    try:
        intent = json.loads((directory / "intent.json").read_bytes())
        argv = intent.get("command")
        if intent.get("owner_token") != directory.name or not isinstance(argv, list):
            return None
        values = []
        for index, option in enumerate(argv[1:], 1):
            flag, separator, value = option.partition("=")
            if flag in {"--ctx-size", "-c"}:
                values.append(value if separator else argv[index + 1])
        if len(values) == 1 and re.fullmatch(r"[0-9]{1,9}", values[0]):
            return int(values[0]) or None
    except (OSError, ValueError, AttributeError, IndexError, TypeError):
        return None
    return None


def status_line(client):
    requested = launch_context_request(getattr(client, "server_process", None))
    loaded = getattr(client, "_qubitz_server_context_window", None)
    ceiling = getattr(client.config, "_qubitz_dynamic_launch_ceiling", None)
    if ceiling is None:
        ceiling = configured_ceiling(client.config)
    fields = (
        ("requested at launch", requested),
        ("loaded", loaded),
        ("configured ceiling", ceiling),
    )
    return "llama.cpp context: " + " / ".join(
        f"{label} {value:,}" if type(value) is int and value > 0 else f"{label} unknown"
        for label, value in fields
    ) + " tokens."


def required_window(input_tokens, output_reserve):
    return ((input_tokens + max(256, output_reserve)) * 10 + 8) // 9


def initial_window(ceiling, input_tokens=0, output_reserve=0, *, short_creation=False):
    needed = required_window(input_tokens, output_reserve)
    if short_creation and output_reserve > 0 and needed <= SHORT_CREATION_WINDOW:
        return min(ceiling, SHORT_CREATION_WINDOW)
    return min(ceiling, max(INITIAL_LIMIT, (needed + 4095) // 4096 * 4096))


@contextmanager
def launch_window(config, target, ceiling):
    """Keep the original ceiling separate from the staged launch and measured fit."""
    original = config.num_ctx
    config._qubitz_dynamic_launch_ceiling = ceiling
    config.num_ctx = target
    try:
        yield
    finally:
        del config._qubitz_dynamic_launch_ceiling
        if config.num_ctx != getattr(config, "_qubitz_effective_num_ctx", None):
            config.num_ctx = original


def verified_exit(server, process):
    outcome = getattr(server, "_qubitz_cleanup_outcome", None) or {}
    lifetime = outcome.get("server_lifetime") or {}
    return (
        process.poll() is not None
        and outcome.get("status") in {"stopped", "recovered_after_proxy_close"}
        and type(lifetime.get("native_exit")) is int
        and (not lifetime.get("proxy_launch.json") or type(lifetime.get("proxy_exit")) is int)
    )


def bound_launch_command(argv, target):
    """Keep automatic layer fitting enabled, but bind the staged KV window."""
    argv = list(argv)
    encoded = next((idx + 1 for idx, part in enumerate(argv[:-1])
                    if part.casefold() == "-encodedcommand"), None)
    if encoded is not None:
        script = base64.b64decode(argv[encoded]).decode("utf-16le")
        for option in ("--ctx-size", "--fit-ctx"):
            pattern = rf"\s+'{re.escape(option)}'\s+'\d+'"
            script, count = re.subn(pattern, f" '{option}' '{target}'", script)
            if not count and option == "--ctx-size":
                script = script.rstrip() + f" '{option}' '{target}'"
        argv[encoded] = base64.b64encode(script.encode("utf-16le")).decode("ascii")
        return argv
    for option in ("--ctx-size", "--fit-ctx"):
        if option in argv:
            argv[argv.index(option) + 1] = str(target)
        elif option == "--ctx-size":
            argv.extend([option, str(target)])
    return argv


def install_launch_bound(base):
    server = base.LlamaCppServerProcess
    original = server._launch_command

    def command(manager):
        argv = original(manager)
        if getattr(manager.config, "_qubitz_dynamic_launch_ceiling", None) is None:
            return argv
        return bound_launch_command(argv, manager.config.num_ctx)

    server._launch_command = command
