"""Default-on embedded MTP for Qubitz-owned GLM-5.3-Flash launches."""

from __future__ import annotations

import os
import re
from pathlib import Path
from urllib.parse import urlsplit

from .startup_progress import report

SHARD_KEY = "GLM53_FLASH_GGUF_SHARDS"
_HEADER_BYTES = 1024 * 1024
_HEAD_TENSORS = (
    "blk.45.nextn.eh_proj.weight",
    "blk.45.nextn.enorm.weight",
    "blk.45.nextn.hnorm.weight",
    "blk.45.nextn.shared_head_norm.weight",
)


def _require_embedded_head(path: Path) -> None:
    with path.open("rb") as stream:
        header = stream.read(_HEADER_BYTES)

    # The pinned final shards store the NextN tensor names in their GGUF directory.
    names = (name.encode("ascii") for name in _HEAD_TENSORS)
    if not header.startswith(b"GGUF") or not all(
        len(name).to_bytes(8, "little") + name in header for name in names
    ):
        raise RuntimeError(f"GLM-5.3-Flash MTP head was not verified in {path.name}.")


def _draft_args(backend: str, help_text: str) -> list[str]:
    if backend == "official" and "--spec-draft-n-max" in help_text and re.search(
        r"(?m)^[ \t]*--spec-type[ \t]+[^\n]*\bdraft-mtp\b", help_text
    ):
        return ["--spec-type", "draft-mtp", "--spec-draft-n-max", "2"]
    if backend == "ik" and "--spec-type" in help_text and re.search(
        r"(?m)^[ \t]*types:[^\n]*\bmtp\b", help_text
    ):
        return ["--spec-type", "mtp:n_max=2,p_min=0.0"]
    raise RuntimeError(f"The selected GLM-5.3-Flash {backend} backend did not advertise native MTP.")


def install(namespace) -> None:
    base = namespace["_APP"].base
    shards = namespace[SHARD_KEY]
    runtime_backend = namespace["_glm53_flash_runtime_backend"]
    server = base.LlamaCppServerProcess
    client = base.LlamaCppClient
    original_launch = server._launch_command
    original_connect = client._connect_detected

    def eligible(config) -> bool:
        url = base.normalize_base_url(config.server_url or os.environ.get(base.LLAMACPP_SERVER_URL_ENV_NAME))
        return config.model_name == base.DEFAULT_MODEL and urlsplit(url).hostname in {"127.0.0.1", "localhost", "::1"}

    def status(config):
        supported = eligible(config)
        enabled = getattr(config, "mtp_enabled", None) is True
        return {
            "supported": supported,
            "available": supported,
            # The pinned model carries the head; verify it at launch, not during config creation.
            "default_available": (
                supported
                and not os.environ.get(base.GGUF_MODEL_PATH_ENV_NAME)
                and not os.environ.get("LLAMA_ARG_SPEC_TYPE")
            ),
            "enabled": enabled,
            "mode": "native" if enabled else "off",
            "label": "embedded head" if enabled else "default off",
            "detail": (
                "On uses the embedded MTP head with an owned local GLM-5.3-Flash backend."
                if supported else "MTP requires the launcher default model and a local Qubitz-owned backend."
            ),
        }

    def configure(config, enabled):
        if type(enabled) is not bool:
            raise ValueError("MTP selection must be boolean.")
        if enabled and not eligible(config):
            raise ValueError("GLM-5.3-Flash MTP requires the launcher default model and a local backend.")
        config.mtp_enabled = enabled

    def connect(cls, config, base_url, transports):
        if getattr(config, "mtp_enabled", None) is True and (transports or not eligible(config)):
            raise RuntimeError("GLM-5.3-Flash MTP requires a fresh Qubitz-owned local backend.")
        return original_connect(config, base_url, transports)

    def launch(manager):
        command = original_launch(manager)
        if getattr(manager.config, "mtp_enabled", None) is not True:
            return command
        if not eligible(manager.config):
            raise RuntimeError("GLM-5.3-Flash MTP requires the launcher default model and a local backend.")
        if os.environ.get("LLAMA_ARG_SPEC_TYPE") or any(
            flag.partition("=")[0] == "--spec-type" for flag in command[1:]
        ):
            raise RuntimeError("GLM-5.3-Flash MTP conflicts with an explicit speculation setting.")

        backend = runtime_backend()
        if backend == "ik" and command[command.index("--parallel") + 1] != "1":
            raise RuntimeError("GLM-5.3-Flash MTP on ik_llama.cpp requires one parallel slot.")

        help_text = getattr(server, "_qubitz_server_help_cache", {}).get(command[0], "")
        args = _draft_args(backend, help_text)
        first = Path(command[command.index("--model") + 1])
        if first.name != shards[0]:
            raise RuntimeError("GLM-5.3-Flash MTP requires the first shard of the expected GGUF set.")
        _require_embedded_head(first.with_name(shards[-1]))
        report(f"GLM-5.3-Flash native MTP configured for the {backend} backend")
        return [*command, *args]

    base.qubitz_mtp_status = status
    base.qubitz_configure_mtp = configure
    client._connect_detected = classmethod(connect)
    server._launch_command = launch
