"""Pinned native backend and publisher defaults for text-only GGUF variants."""

from __future__ import annotations

import os

from .dense_split_gguf import install as install_gguf
from .dense_split_gguf import rewrite_launch_command
from .qwen4_mtp import Qwen4MTP

LLAMA_TAG = "b12992"
LLAMA_COMMIT = "a274a3948fa5c917d54a3f28fe8af74bca513688"


def install(app, *, subdir, revision, shards, sizes, kv_type, kv_bytes_per_token,
            identifier, sampling, route_profile, preflight, embedded_mtp_args=()):
    base = app.base
    temp, p, k, min_prob, repetition, presence = sampling
    original_resolve = base.resolve_gguf_model_path
    original_release = base.fetch_latest_llamacpp_release

    @base.dataclass
    class VariantConfig(base.AgentConfig):
        temperature: float = temp
        top_p: float = p
        top_k: int = k
        min_p: float = min_prob
        repeat_penalty: float = repetition
        presence_penalty: float = presence

    def explicit_model_only(workspace, configured_path=None, preferred_filename=shards[0]):
        explicit = configured_path or os.environ.get(base.GGUF_MODEL_PATH_ENV_NAME, "").strip()
        return original_resolve(workspace, explicit, preferred_filename) if explicit else None

    def pinned_release():
        release = original_release()
        if release.get("tag_name") != LLAMA_TAG or release.get("target_commitish") != LLAMA_COMMIT:
            raise RuntimeError(f"Pinned llama.cpp release metadata does not match {LLAMA_TAG}.")
        return release

    base.DEFAULT_CHAT_TEMPERATURE = temp
    base.DEFAULT_CHAT_TOP_P = p
    base.DEFAULT_CHAT_MIN_P = min_prob
    base.DEFAULT_REPEAT_PENALTY = repetition
    base.AgentConfig = VariantConfig
    base.resolve_gguf_model_path = explicit_model_only
    base.fetch_latest_llamacpp_release = pinned_release

    mtp = (Qwen4MTP(base, embedded_mtp_args, model_label=base.DEFAULT_GGUF_MODEL_LABEL)
           if embedded_mtp_args else None)
    install_gguf(
        app, subdir=subdir, revision=revision, names=shards, sizes=sizes,
        max_context=base.DEFAULT_NUM_CTX, margin_mib=1536, kv_type=kv_type,
        kv_bytes_per_token=kv_bytes_per_token, tag=LLAMA_TAG, preflight=preflight,
        runtime_channel=f"{identifier}-isolated",
        extra_memory=mtp.extra_memory if mtp else None,
    )
    server = base.LlamaCppServerProcess
    fitted_launch = server._launch_command

    def launch(process):
        def append_options(args):
            spec = mtp.arguments(process.config, args[0]) if mtp else ["--spec-type", "none"]
            return [*args, "--top-k", str(getattr(process.config, "top_k", k)),
                    "--presence-penalty", str(getattr(process.config, "presence_penalty", presence)), *spec]

        return rewrite_launch_command(fitted_launch(process), append_options)

    def sampling_profile(prompt, selected_route, model_name=None):
        profile = route_profile(prompt, selected_route, model_name)
        repo = str(model_name or base.DEFAULT_MODEL).split(":", 1)[0].casefold()
        if repo != base.DEFAULT_HF_GGUF_REPO_ID.casefold():
            return profile
        return (f"{identifier}_{profile[0].removeprefix('fallback_')}", *sampling)

    server._launch_command = launch
    return sampling_profile
