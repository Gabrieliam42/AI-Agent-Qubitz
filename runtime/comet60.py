"""Comet 60B publisher defaults and embedded-MTP launch policy."""

from __future__ import annotations

import os
import re
from pathlib import Path
from threading import Lock

from .dense_split_gguf import install as install_fit
from .dense_split_gguf import rewrite_launch_command
from .gpu_devices import native_path
from .ngram import _help_text, ngram_launch_command
from .qwen4_mtp import Qwen4MTP
from .startup_progress import checked_sha256

RELEASE = "v1.1.1"
BUILD = "b12977"
RUNTIME_COMMIT = "1579b02545274244eb159d204218d8dfab37baf0"
REVISION = "927789b886647961bef3cfd8c60eb387ac78baf1"
SIZE = 64_192_443_904
SHA256 = "18319ab9f953076c4e1eb239ef5ccd285f49ed0c035675865f5967951d78af9e"
CONTEXT = 262_144
POSITION_LIMIT = 1_048_576
SAMPLING = (1.0, 0.95, 0, 0.0, 1.0, 0.0)
MTP_ARGS = ("--spec-type", "draft-mtp", "--spec-draft-n-max", "3")
ATTENTION_KV_F16_BYTES_PER_TOKEN = 8 * 2 * 128 * 2 * 2


def speculation(argv, native_args, help_text, *, ngram_enabled):
    args = list(argv)
    matches = [i for i, flag in enumerate(args) if flag == "--spec-type" or flag.startswith("--spec-type=")]
    if matches:
        if len(matches) != 1 or args[matches[0]] == "--spec-type" and matches[0] + 1 == len(args):
            raise RuntimeError("The Comet backend has ambiguous speculation options.")
        index, = matches
        flag = args[index]
        old = flag.partition("=")[2] if "=" in flag else args[index + 1]
        if old not in {"none", "ngram-simple"}:
            raise RuntimeError("The Comet MTP selection conflicts with another speculation mode.")
        del args[index:index + (1 if "=" in flag else 2)]
    if native_args and native_args[1] == "draft-mtp" and (
        "--spec-draft-n-max" not in help_text or not re.search(r"(?m)^\s*--spec-type\s+[^\n]*\bdraft-mtp\b", help_text)
    ):
        raise RuntimeError("The selected Comet backend did not advertise embedded MTP.")
    args.extend(native_args)
    return ngram_launch_command(args, help_text) if ngram_enabled else args


def install(app, *, route_profile, preflight):
    base = app.base
    original_release = base.fetch_latest_llamacpp_release
    filename = base.DEFAULT_GGUF_MODEL_FILENAME
    report_lock = Lock()
    verified = None

    @base.dataclass
    class CometConfig(base.AgentConfig):
        temperature: float = 1.0
        top_p: float = 0.95
        top_k: int = 0
        min_p: float = 0.0
        repeat_penalty: float = 1.0
        presence_penalty: float = 0.0

    def release():
        value = original_release()
        if value.get("tag_name") != RELEASE or value.get("target_commitish") != RUNTIME_COMMIT:
            raise RuntimeError("Comet requires the pinned upstream llama.cpp release metadata.")
        return value

    base.AgentConfig = CometConfig
    base.DEFAULT_CHAT_TEMPERATURE, base.DEFAULT_CHAT_TOP_P = SAMPLING[:2]
    base.DEFAULT_CHAT_MIN_P, base.DEFAULT_REPEAT_PENALTY = SAMPLING[3:5]
    base.fetch_latest_llamacpp_release = release
    mtp = Qwen4MTP(base, MTP_ARGS, model_label="Comet-60B-A12B Q8_0")
    install_fit(app, subdir="", revision=REVISION, names=(filename,), sizes=(SIZE,),
                max_context=POSITION_LIMIT, margin_mib=1536, kv_type="q8_0", tag=BUILD, release=RELEASE,
                minimum_build=12977, kv_bytes_per_token=ATTENTION_KV_F16_BYTES_PER_TOKEN,
                runtime_channel="comet60-official", preflight=preflight, extra_memory=mtp.extra_memory)
    # Use the shared stable build cache rather than acquiring identical runtimes twice.
    base.DEFAULT_LLAMACPP_RELEASE_API_URL = f"https://api.github.com/repos/ggml-org/llama.cpp/releases/tags/{RELEASE}"
    base.llamacpp_native_runtime_dir = lambda workspace: workspace / ".cache" / f"llama.cpp-linux-{BUILD}"
    server = base.LlamaCppServerProcess
    original_launch = server._launch_command

    def identity(stat):
        return stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns

    def launch(process):
        def append_options(argv):
            nonlocal verified
            model = Path(native_path(argv[argv.index("--model") + 1]))
            with report_lock:
                fingerprint = (model, identity(model.stat()))
                if fingerprint != verified:
                    with model.open("rb") as stream:
                        if (identity(os.fstat(stream.fileno())) != fingerprint[1] or checked_sha256(stream) != SHA256
                                or identity(model.stat()) != fingerprint[1]):
                            raise RuntimeError("Comet's GGUF does not match the pinned publisher checksum; no model was loaded.")
                    verified = fingerprint
            if os.environ.get("LLAMA_ARG_SPEC_TYPE"):
                raise RuntimeError("Clear LLAMA_ARG_SPEC_TYPE before selecting Comet speculation in Qubitz.")
            updated = speculation(argv, mtp.arguments(process.config, argv[0]), _help_text(process, argv[0]),
                                  ngram_enabled=getattr(process.config, "ngram_enabled", True))
            return [*updated, "--top-k", str(getattr(process.config, "top_k", 0)),
                    "--presence-penalty", str(getattr(process.config, "presence_penalty", 0.0))]

        return rewrite_launch_command(original_launch(process), append_options)

    def sampling_profile(prompt, selected_route, model_name=None):
        profile = route_profile(prompt, selected_route, model_name)
        if str(model_name or base.DEFAULT_MODEL).split(":", 1)[0].casefold() != base.DEFAULT_HF_GGUF_REPO_ID.casefold():
            return profile
        return (f"comet60_{profile[0].removeprefix('fallback_')}", *SAMPLING)

    server._launch_command = launch
    return sampling_profile
