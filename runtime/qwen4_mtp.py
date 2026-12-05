"""Use the existing Qubitz MTP toggle for a Qwen4 target and its optional head."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from threading import Lock
from urllib.parse import urlsplit

from .model_acquisition import _qubitz_model_download_offline
from .startup_progress import checked_sha256, report


@dataclass(frozen=True)
class DraftHead:
    filename: str
    revision: str
    size: int
    sha256: str


def _file_identity(stat):
    return stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns


class Qwen4MTP:
    def __init__(self, base, native_args, *, head=None, preflight=None):
        self.base = base
        self.native_args = tuple(native_args)
        self.head = head
        self.preflight = preflight
        self._verified = None
        self._lock = Lock()
        base.qubitz_mtp_status = self.status
        base.qubitz_configure_mtp = self.configure
        original_detect = base.LlamaCppClient.detect

        def detect(cls, config):
            selected = getattr(config, "mtp_enabled", None)
            if selected is not None:
                url = base.normalize_base_url(config.server_url or os.environ.get(base.LLAMACPP_SERVER_URL_ENV_NAME))
                if urlsplit(url).hostname not in {"127.0.0.1", "localhost", "::1"} or cls._reachable_transports(url):
                    raise RuntimeError("Qwen4 MTP selection requires a fresh owned local backend; no server was changed.")
            client = original_detect(config)
            if selected is not None and client.server_process is None:
                raise RuntimeError("Qwen4 MTP selection could not verify an owned backend; no request was sent.")
            return client

        base.LlamaCppClient.detect = classmethod(detect)

    def status(self, config):
        enabled = getattr(config, "mtp_enabled", False) is True
        label = "Q8_0 head" if self.head else "embedded head"
        detail = ("On automatically prepares the pinned Q8_0 head at the next backend startup."
                  if self.head else "On uses the embedded MTP head; no additional model download is needed.")
        return {"supported": True, "enabled": enabled, "available": True,
                "mode": "native" if enabled else "off", "label": label if enabled else "default off", "detail": detail}

    @staticmethod
    def configure(config, enabled):
        if type(enabled) is not bool:
            raise ValueError("MTP selection must be boolean.")
        config.mtp_enabled = enabled

    def extra_memory(self, config):
        if getattr(config, "mtp_enabled", False) is not True:
            return 0, 0
        # Embedded weights are already counted. Allow scratch plus a full F16 draft attention cache.
        return (self.head.size if self.head else 0) + 1024**3, 2 * 256 * 4

    def _prepare_head(self, config):
        head = self.head
        root = self.base.config_runtime_workspace(config)
        repo = self.base.DEFAULT_HF_GGUF_REPO_ID
        directory = root / ".cache" / "models" / repo
        path = directory / head.filename
        if path.resolve() != path or path.is_symlink():
            raise RuntimeError("Refusing to use an aliased Qwen4 MTP head path.")

        with self._lock:
            if not path.exists():
                if (_qubitz_model_download_offline()
                        or str(getattr(config, "network_mode", "")).casefold() == "offline"):
                    raise RuntimeError(f"Qwen4 MTP requires {head.filename}, but downloads are disabled offline.")
                from huggingface_hub import hf_hub_download

                report(f"Checking storage for Qwen4 MTP head {head.filename}")
                receipt = self.preflight(root, repo, head.filename, subdir="", revision=head.revision, repair=False)
                if [(row["file"], row["size"]) for row in receipt["files"]] != [(head.filename, head.size)]:
                    raise RuntimeError("Unexpected Qwen4 MTP head in pinned metadata; no download was attempted.")
                report(f"Downloading pinned Qwen4 MTP head {head.filename}")
                result = hf_hub_download(repo_id=repo, filename=head.filename, revision=head.revision, local_dir=directory)
                if Path(result).resolve() != path or path.resolve() != path or path.is_symlink():
                    raise RuntimeError("Qwen4 MTP download did not produce the expected unaliased file.")

            if not path.is_file() or path.stat().st_size != head.size:
                raise RuntimeError(f"Invalid cached Qwen4 MTP head size: {path}; the file was left untouched.")
            identity = _file_identity(path.stat())
            if self._verified != (path, identity):
                with path.open("rb") as stream:
                    if stream.read(4) != b"GGUF" or _file_identity(os.fstat(stream.fileno())) != identity:
                        raise RuntimeError(f"Invalid or changed Qwen4 MTP head: {path}")
                    stream.seek(0)
                    if checked_sha256(stream) != head.sha256 or _file_identity(os.fstat(stream.fileno())) != identity:
                        raise RuntimeError(f"Qwen4 MTP head checksum failed: {path}; the file was left untouched.")
                if path.resolve() != path or _file_identity(path.stat()) != identity:
                    raise RuntimeError(f"Qwen4 MTP head changed during verification: {path}")
                self._verified = path, identity
        return path

    def arguments(self, config, executable):
        if getattr(config, "mtp_enabled", False) is not True:
            return ["--spec-type", "none"]
        if config.model_name != self.base.DEFAULT_MODEL:
            raise RuntimeError("Qwen4 MTP requires the launcher default model identity.")
        args = list(self.native_args)
        if self.head:
            path = self._prepare_head(config)
            draft_path = self.base.wsl_path_to_windows_path(path) if executable.lower().endswith(".exe") else str(path)
            args.extend(["--spec-draft-model", draft_path])
        report("Qwen4 native MTP configured for this backend launch")
        return args
