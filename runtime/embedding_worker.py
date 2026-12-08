"""Isolate native document and query ranking from the interactive agent process."""

from __future__ import annotations

import json
import math
import os
import runpy
import subprocess
import sys
import tempfile
from pathlib import Path

_CONFIG = (
    "embed_model_name", "embed_device", "local_files_only", "embed_min_free_vram_gib",
    "retrieval_gpu_reserve_gib", "retrieval_backend", "retrieval_ivf_nlist", "retrieval_ivf_nprobe",
    "retrieval_ivfpq_m", "retrieval_ivfpq_bits", "retrieval_cagra_graph_degree",
    "retrieval_cagra_intermediate_graph_degree", "retrieval_cagra_search_width", "retrieval_rmm_pool_gib",
)
_MAX_REQUEST = 2_000_000
_MAX_RESPONSE = 64_000


def retrieval_backend_status(config) -> str:
    from runtime.qwen_gguf_embedding import MODEL, PAIRED_MODEL

    prefix = "Retrieval backend preference: "
    if config.embed_model_name == PAIRED_MODEL:
        return prefix + "Qwen3 embedding and reranking on CPU (exact vector search)."
    if config.embed_model_name == MODEL:
        return prefix + "Qwen3 embedding on CPU (exact vector search; no reranking)."
    if str(config.embed_model_name).strip().casefold() == "baai/bge-code-v1" and config.embed_device in {"auto", "cpu"}:
        return prefix + "cached BGE embedding on CPU."
    return (
        f"{prefix}CUDA {config.retrieval_backend} (when CUDA ranking is available; "
        "auto uses exact flat cuVS; ivf_flat, ivf_pq, and cagra opt into ANN)."
    )


class RankingUnavailable(RuntimeError):
    def __init__(self, message: str, *, disable_for_session: bool = True):
        super().__init__(message)
        self.disable_for_session = disable_for_session


def validate_ranking(backend, ranked, count, limit):
    if (not isinstance(backend, str) or not 1 <= len(backend) <= 80 or not backend.isascii()
            or not backend.replace("-", "").replace("_", "").isalnum()
            or not isinstance(ranked, list) or len(ranked) > min(count, limit)):
        raise ValueError("Invalid semantic ranking response")
    seen = set()
    for pair in ranked:
        if not isinstance(pair, (list, tuple)) or len(pair) != 2:
            raise ValueError("Invalid semantic ranking pair")
        index, score = pair
        if (type(index) is not int or not 0 <= index < count or index in seen
                or type(score) not in {float, int} or not math.isfinite(score)):
            raise ValueError("Invalid semantic ranking score or index")
        seen.add(index)
    return ranked


def rank_isolated(retriever, variant, documents, query, limit, cancelled_type):
    from runtime.bound_followups import verified_wait
    from runtime.command_receipts import run_owned_command
    from runtime.native_runtime import offline
    from runtime.paths import PROJECT_ROOT, variant_path
    from runtime.qwen_gguf_embedding import MODEL, PAIRED_MODEL, preparation_required

    class Cancellation:
        def is_set(self):
            try:
                retriever.checkpoint()
            except cancelled_type:
                return True
            return False

    launcher = variant_path(variant)
    if not launcher.is_file():
        raise RankingUnavailable("the loaded variant is no longer available", disable_for_session=False)
    root = retriever.runtime_workspace.resolve()
    model = retriever.config.embed_model_name
    network_mode = str(getattr(retriever.config, "network_mode", "online")).strip().casefold()
    allow_download = not retriever.config.local_files_only and not offline() and network_mode == "online"
    setup = (model in {MODEL, PAIRED_MODEL} and allow_download
             and preparation_required(root, paired=model == PAIRED_MODEL))
    if setup:
        retriever._report("Preparing missing pinned Qwen retrieval assets before semantic ranking.")
    request = json.dumps({"config": {name: getattr(retriever.config, name) for name in _CONFIG},
                          "workspace": str(retriever.workspace), "runtime_workspace": str(root),
                          "documents": documents, "query": query, "limit": limit,
                          "allow_asset_download": allow_download}, ensure_ascii=True)
    if len(request) > _MAX_REQUEST:
        raise RankingUnavailable("shortlist exceeded the worker input limit", disable_for_session=False)
    with tempfile.TemporaryDirectory(prefix="rank-", dir=retriever.cache_dir) as directory:
        request_path = Path(directory) / "request.json"
        request_path.write_text(request, encoding="ascii")
        command = [sys.executable, "-I", "-B", "-X", "faulthandler", str(Path(__file__).resolve()),
                   variant, str(request_path)]
        try:
            code, _, _, receipt = run_owned_command(command, cwd=PROJECT_ROOT, timeout_seconds=1800 if setup else 480,
                                                    cancel_event=Cancellation())
        except InterruptedError:
            retriever.checkpoint()
            raise
        except subprocess.TimeoutExpired as exc:
            if getattr(exc, "execution_receipt", {}).get("stopped") is not True:
                raise
            raise RankingUnavailable("semantic worker timed out and was stopped", disable_for_session=not setup) from exc
        if not verified_wait(receipt, code):
            raise RuntimeError("Semantic worker exit was not verified")
        logs = receipt.get("directory")
        if code:
            raise RankingUnavailable(f"semantic worker exited with code {code}; diagnostics: {logs}")
        try:
            with request_path.with_name("response.json").open("rb") as stream:
                raw = stream.read(_MAX_RESPONSE + 1)
            if len(raw) > _MAX_RESPONSE:
                raise ValueError("Semantic ranking response exceeds its limit")
            result = json.loads(raw)
            if not isinstance(result, dict):
                raise TypeError("Invalid semantic ranking response")
            if result.get("status") == "retrieval_assets_unavailable" and isinstance(result.get("message"), str):
                raise RankingUnavailable(result["message"], disable_for_session=False)
            ranked = validate_ranking(result["backend"], result["ranked"], len(documents), limit)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            raise RankingUnavailable(f"invalid semantic worker response; diagnostics: {logs}") from exc
        retriever._report(f"Semantic worker exited cleanly; diagnostics: {logs}")
        return result["backend"], ranked


def _main(variant: str, request_path: Path) -> None:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from runtime.paths import variant_path

    with request_path.open("rb") as stream:
        payload = stream.read(_MAX_REQUEST + 1)
    if len(payload) > _MAX_REQUEST:
        raise ValueError("Semantic ranking request exceeds its limit")
    request = json.loads(payload)
    options = request["config"]
    if (str(options["embed_model_name"]).strip().casefold() == "baai/bge-code-v1"
            and options["embed_device"] in {"auto", "cpu"}):
        os.environ["CUDA_VISIBLE_DEVICES"] = ""
    base = runpy.run_path(str(variant_path(variant)))["_APP"].base
    config = base.AgentConfig(workspace=Path(request["workspace"]), runtime_workspace=Path(request["runtime_workspace"]),
                              **{name: options[name] for name in _CONFIG})
    retriever = base.RepoRetriever(config, progress_callback=lambda text: print(text, flush=True))
    from runtime.qwen_gguf_embedding import (
        MODEL,
        PAIRED_MODEL,
        RERANK_TOP,
        RetrievalAssetsUnavailable,
        local_backend,
        prepare_assets,
        rerank_shortlist,
    )

    if config.embed_model_name in {MODEL, PAIRED_MODEL}:
        paired = config.embed_model_name == PAIRED_MODEL
        documents, limit = request["documents"], request["limit"]
        candidates = max(limit, RERANK_TOP) if paired else limit
        root = retriever.runtime_workspace
        try:
            prepare_assets(root, paired=paired,
                           allow_download=request.get("allow_asset_download") is True and not config.local_files_only)
        except RetrievalAssetsUnavailable as exc:
            with request_path.with_name("response.json").open("x", encoding="ascii") as stream:
                json.dump({"status": "retrieval_assets_unavailable", "message": str(exc)[:800]}, stream, ensure_ascii=True)
            return
        with local_backend(root) as embedder:
            retriever.embedder = embedder
            # CPU Qwen retrieval uses exact NumPy ranking, not the CUDA FAISS probe.
            retriever._ensure_faiss_index = lambda: False
            backend, ranked = retriever._rank_shortlist(documents, request["query"], candidates)
        if paired:
            validate_ranking(backend, ranked, len(documents), candidates)
            ranked = rerank_shortlist(root, request["query"], documents, ranked, limit)
            backend = "qwen-gguf-reranked"
        else:
            backend = "qwen-gguf-" + backend
    else:
        backend, ranked = retriever._rank_shortlist(request["documents"], request["query"], request["limit"])
    validate_ranking(backend, ranked, len(request["documents"]), request["limit"])
    with request_path.with_name("response.json").open("x", encoding="ascii") as stream:
        json.dump({"backend": backend, "ranked": ranked}, stream, allow_nan=False)


if __name__ == "__main__":
    _main(sys.argv[1], Path(sys.argv[2]))
