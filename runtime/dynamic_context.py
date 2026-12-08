"""Size an owned context before generation, without changing its configured limit."""

import base64
import re
from contextlib import contextmanager

INITIAL_LIMIT = 131072


def configured_ceiling(config):
    current = config.num_ctx
    if current == getattr(config, "_qubitz_effective_num_ctx", None):
        return getattr(config, "_qubitz_requested_num_ctx", current)
    return current


def limit(config, variant_default):
    return min(configured_ceiling(config), variant_default)


def required_window(input_tokens, output_reserve):
    return ((input_tokens + max(256, output_reserve)) * 10 + 8) // 9


def initial_window(ceiling, input_tokens=0, output_reserve=0):
    needed = required_window(input_tokens, output_reserve)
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
