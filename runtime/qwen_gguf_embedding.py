"""Pinned CPU semantic retrieval for Qubitz, with project-local acquisition."""

from __future__ import annotations

import hashlib
import http.client
import json
import math
import os
import platform
import secrets
import shutil
import socket
import subprocess
import tarfile
import tempfile
import time
import zipfile
from contextlib import contextmanager, suppress
from pathlib import Path
from typing import Any
from urllib.request import Request, urlopen

MODEL = "Qwen/Qwen3-Embedding-0.6B-GGUF:Q8_0"
RERANKER = "ggml-org/Qwen3-Reranker-0.6B-Q8_0-GGUF:Q8_0"
PAIRED_MODEL = f"{MODEL} + {RERANKER}"
WEIGHTS = Path(".cache/models/Qwen/Qwen3-Embedding-0.6B-GGUF/Qwen3-Embedding-0.6B-Q8_0.gguf")
RERANKER_WEIGHTS = Path(".cache/models/ggml-org/Qwen3-Reranker-0.6B-Q8_0-GGUF/qwen3-reranker-0.6b-q8_0.gguf")
SERVER = Path(".cache/llama.cpp-linux/build/bin/llama-server")
REVISION = "370f27d7550e0def9b39c1f16d3fbaa13aa67728"
WEIGHTS_SHA256 = "06507c7b42688469c4e7298b0a1e16deff06caf291cf0a5b278c308249c3e439"
RERANKER_REVISION = "a02f48bb4f057028298c21fa033da2b30d7742d5"
RERANKER_SHA256 = "22c9979ce4fbcdc5acdc310c6641c32797eff1aa980b8f7a2db8a8ea23429a48"
WEIGHTS_SIZE = 639150592
RERANKER_SIZE = 639153184
PORTABLE_TAG = "b12359"
PORTABLE_ARCHIVES = {
    "Linux": ("llama-b12359-bin-ubuntu-x64.tar.gz", 23311084,
              "0bc1f091e8916102b6d8f2cf944233a620e90a0f856c72d0ce41150c65c2e72e", "llama-server"),
    "Windows": ("llama-b12359-bin-win-cpu-x64.zip", 25097509,
                "837c1655e87df3b66989f4be33a792a1399c785bf259038dc75c900096683e69", "llama-server.exe"),
}
RERANK_TOP = 12
DIMENSIONS = 1024
INSTRUCTION = "Given a code search query, retrieve relevant repository source and documentation that answer the query"
MAX_REPLY = 8_000_000


class RetrievalAssetsUnavailable(RuntimeError):
    """Files could not be prepared; no retrieval server was launched."""


def _portable_paths(root: Path) -> tuple[Path, tuple[str, int, str, str]]:
    system = platform.system()
    if system not in PORTABLE_ARCHIVES or platform.machine().lower() not in {"amd64", "x86_64"}:
        raise RetrievalAssetsUnavailable("The pinned Qwen CPU backend supports x86-64 Linux/WSL and Windows.")
    spec = PORTABLE_ARCHIVES[system]
    directory = root / ".cache" / "runtimes" / f"qwen-retrieval-{PORTABLE_TAG}-{system.lower()}-x64"
    return directory, spec


def _server_executable(root: Path) -> Path:
    legacy = root / SERVER
    if platform.system() == "Linux" and legacy.is_file() and legacy.resolve() == legacy:
        return legacy
    directory, spec = _portable_paths(root)
    receipt = directory / "server.json"
    if not receipt.exists():
        return directory / spec[3]
    _require_unaliased(receipt)
    try:
        relative = Path(json.loads(receipt.read_text(encoding="utf-8"))["executable"])
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise RetrievalAssetsUnavailable("Invalid pinned Qwen retrieval runtime receipt.") from exc
    if relative.is_absolute() or ".." in relative.parts or relative.name != spec[3]:
        raise RetrievalAssetsUnavailable("Invalid pinned Qwen retrieval executable path.")
    return directory / relative


def _weight_specs(paired: bool) -> tuple:
    embedding = (WEIGHTS, REVISION, WEIGHTS_SIZE, WEIGHTS_SHA256)
    reranker = (RERANKER_WEIGHTS, RERANKER_REVISION, RERANKER_SIZE, RERANKER_SHA256)
    return (embedding, reranker) if paired else (embedding,)


def preparation_required(root: Path, *, paired: bool) -> bool:
    try:
        return any(not (root / spec[0]).is_file() for spec in _weight_specs(paired)) or not _server_executable(root).is_file()
    except (OSError, RetrievalAssetsUnavailable):
        return True


def _require_unaliased(path: Path) -> None:
    if path.is_symlink() or path.resolve() != path:
        raise RetrievalAssetsUnavailable(f"Refusing an aliased retrieval cache path: {path.name}")


def _validate_weight(path: Path, size: int, sha256: str | None = None) -> None:
    _require_unaliased(path)
    if not path.is_file() or path.stat().st_size != size:
        raise RetrievalAssetsUnavailable(f"Missing or invalid pinned retrieval GGUF: {path.name}; existing files were left untouched.")
    with path.open("rb") as stream:
        if stream.read(4) != b"GGUF":
            raise RetrievalAssetsUnavailable(f"Invalid GGUF header: {path.name}; existing files were left untouched.")
        if sha256 is not None:
            stream.seek(0)
            if hashlib.file_digest(stream, "sha256").hexdigest() != sha256:
                raise RetrievalAssetsUnavailable(f"SHA-256 mismatch for {path.name}; download was not installed.")


def _download_weight(path: Path, repo: str, revision: str, size: int, digest: str) -> None:
    from huggingface_hub import get_hf_file_metadata, hf_hub_download, hf_hub_url

    metadata = get_hf_file_metadata(hf_hub_url(repo, path.name, revision=revision), token=False)
    if metadata.commit_hash != revision or metadata.size != size:
        raise RetrievalAssetsUnavailable(f"Unexpected publisher metadata for {path.name}; no download was attempted.")
    path.parent.mkdir(parents=True, exist_ok=True)
    print(f"Downloading pinned Qwen retrieval weights: {path.name}", flush=True)
    with tempfile.TemporaryDirectory(prefix=".qwen-weights-", dir=path.parent) as stage:
        cached = Path(hf_hub_download(repo, path.name, revision=revision, local_dir=stage, token=False))
        if cached != Path(stage) / path.name:
            raise RetrievalAssetsUnavailable(f"Unexpected download location for {path.name}")
        _validate_weight(cached, size, digest)
        # Publish only a complete file and never replace a concurrent or existing cache entry.
        try:
            os.link(cached, path)
        except FileExistsError:
            _validate_weight(path, size, digest)


def _download_archive(path: Path, name: str, size: int, expected: str) -> None:
    url = f"https://github.com/ggml-org/llama.cpp/releases/download/{PORTABLE_TAG}/{name}"
    digest, total = hashlib.sha256(), 0
    with urlopen(Request(url, headers={"User-Agent": "Qubitz-retrieval"}), timeout=30) as source, path.open("xb") as target:
        while chunk := source.read(1024 * 1024):
            total += len(chunk)
            if total > size:
                raise RetrievalAssetsUnavailable("The retrieval runtime archive exceeds the pinned size.")
            digest.update(chunk)
            target.write(chunk)
    if total != size or digest.hexdigest() != expected:
        raise RetrievalAssetsUnavailable("The retrieval runtime archive did not match the pinned size and SHA-256.")


def _extract_server(archive: Path, stage: Path, executable_name: str) -> Path:
    limit = 192 * 1024 * 1024
    if archive.suffix == ".zip":
        with zipfile.ZipFile(archive) as source:
            entries = source.infolist()
            if sum(item.file_size for item in entries) > limit or any(
                not (stage / item.filename).resolve().is_relative_to(stage) for item in entries
            ):
                raise RetrievalAssetsUnavailable("Invalid retrieval runtime ZIP entries.")
            source.extractall(stage)
    else:
        with tarfile.open(archive, "r:gz") as source:
            entries = source.getmembers()
            if sum(item.size for item in entries) > limit:
                raise RetrievalAssetsUnavailable("The unpacked retrieval runtime exceeds the storage limit.")
            source.extractall(stage, entries, filter="data")
    candidates = [path for path in stage.rglob(executable_name) if path.is_file() and path.resolve() == path]
    if len(candidates) != 1:
        raise RetrievalAssetsUnavailable("The pinned retrieval archive did not contain exactly one server executable.")
    return candidates[0]


def _prepare_server(root: Path) -> None:
    install, (name, size, digest, filename) = _portable_paths(root)
    _require_unaliased(install)
    if install.exists():
        raise RetrievalAssetsUnavailable(f"The existing retrieval backend is incomplete: {install.name}")
    install.parent.mkdir(parents=True, exist_ok=True)
    print(f"Preparing the pinned llama.cpp {PORTABLE_TAG} CPU retrieval runtime.", flush=True)
    with tempfile.TemporaryDirectory(prefix=".qwen-runtime-", dir=install.parent) as directory:
        stage = Path(directory)
        archive = stage / name
        _download_archive(archive, name, size, digest)
        unpacked = stage / "unpacked"
        server = _extract_server(archive, unpacked, filename)
        options = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
        probe = subprocess.run([str(server), "--help"], cwd=server.parent, capture_output=True,
                               timeout=15, check=False, **options)
        if probe.returncode or not all(
            flag in probe.stdout + probe.stderr for flag in (b"--embedding", b"--rerank", b"--device")
        ):
            raise RetrievalAssetsUnavailable("The pinned retrieval backend could not validate its embedding and reranking options.")
        with (unpacked / "server.json").open("x", encoding="utf-8") as file:
            json.dump({"executable": server.relative_to(unpacked).as_posix()}, file)
        try:
            unpacked.rename(install)
        except OSError:
            if not _server_executable(root).is_file():
                raise


def prepare_assets(root: Path, *, paired: bool, allow_download: bool) -> None:
    """Populate only missing pinned files; cached assets remain usable offline."""
    from .native_runtime import offline

    root = root.resolve()
    server = _server_executable(root)
    _require_unaliased(server)
    missing = []
    for relative, revision, size, digest in _weight_specs(paired):
        path = root / relative
        _require_unaliased(path)
        if path.exists():
            _validate_weight(path, size)
        else:
            repo = "/".join(relative.parts[2:4])
            missing.append((path, repo, revision, size, digest))
    missing_server = not server.is_file()
    if not (missing or missing_server):
        return
    if not allow_download or offline():
        raise RetrievalAssetsUnavailable("Qwen retrieval assets are missing and downloads are disabled in Offline mode.")
    required = sum(item[3] for item in missing) * 2 + (256 * 1024 * 1024 if missing_server else 0)
    if shutil.disk_usage(root).free < required:
        raise RetrievalAssetsUnavailable("Not enough project-disk space to stage the missing Qwen retrieval assets.")
    try:
        if missing_server:
            _prepare_server(root)
        for item in missing:
            _download_weight(*item)
    except RetrievalAssetsUnavailable:
        raise
    except Exception as exc:
        raise RetrievalAssetsUnavailable(f"Could not prepare Qwen retrieval assets: {type(exc).__name__}: {exc}") from exc


def _assets(root: Path, *, rerank: bool = False) -> tuple[Path, Path]:
    root = root.resolve()
    model, server = root / (RERANKER_WEIGHTS if rerank else WEIGHTS), _server_executable(root)
    _validate_weight(model, RERANKER_SIZE if rerank else WEIGHTS_SIZE)
    _require_unaliased(server)
    if not server.is_file():
        raise RetrievalAssetsUnavailable(f"Missing retrieval backend: {server.name}")
    return model, server


def asset_manifest(root: Path, *, paired: bool = False) -> dict:
    model, server = _assets(root)
    with model.open("rb") as stream:
        weights = hashlib.file_digest(stream, "sha256").hexdigest()
    if weights != WEIGHTS_SHA256:
        raise RuntimeError("Pinned Qwen embedding GGUF SHA256 mismatch")
    with server.open("rb") as stream:
        backend = hashlib.file_digest(stream, "sha256").hexdigest()
    manifest = {"model": MODEL, "publisher_revision": REVISION, "weights_sha256": weights,
                "backend": server.relative_to(root.resolve()).as_posix(), "backend_sha256": backend,
                "device": "cpu", "dimensions": DIMENSIONS, "pooling": "last", "normalization": "L2",
                "ranking": "numpy_exact_inner_product"}
    if paired:
        reranker, _ = _assets(root, rerank=True)
        with reranker.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        if digest != RERANKER_SHA256:
            raise RuntimeError("Pinned Qwen reranker GGUF SHA256 mismatch")
        manifest["reranker"] = {"model": RERANKER, "publisher_revision": RERANKER_REVISION,
                                "weights_sha256": digest, "device": "cpu", "candidate_floor": RERANK_TOP,
                                "scope": "semantic_shortlist_only"}
    return manifest


def _request(port: int, token: str, path: str, data: dict | None = None, timeout: float = 90) -> dict:
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
    try:
        connection.request("GET" if data is None else "POST", path, None if data is None else json.dumps(data),
                           {"Authorization": "Bearer " + token, "Content-Type": "application/json"})
        response = connection.getresponse()
        body = response.read(MAX_REPLY + 1)
        if response.status != 200 or len(body) > MAX_REPLY:
            raise RuntimeError(f"Qwen embedding backend returned HTTP {response.status} or exceeded its response bound")
        payload = json.loads(body)
        if not isinstance(payload, dict):
            raise TypeError("Embedding backend returned an unexpected response type")
        return payload
    finally:
        connection.close()


def vectors_from_response(payload: dict, alias: str, count: int) -> Any:
    import numpy as np

    rows = payload.get("data")
    if payload.get("model") != alias or not isinstance(rows, list) or len(rows) != count:
        raise ValueError("Embedding response did not match the owned model or expected row count")
    vectors = {}
    for row in rows:
        index, vector = row["index"], row["embedding"]
        if (type(index) is not int or not 0 <= index < count or index in vectors
                or not isinstance(vector, list) or len(vector) != DIMENSIONS
                or any(type(value) not in {int, float} for value in vector)):
            raise ValueError("Invalid Qwen embedding row")
        vectors[index] = vector
    result = np.asarray([vectors[i] for i in range(count)], dtype=np.float32)
    if not np.isfinite(result).all() or not np.allclose(np.linalg.norm(result, axis=1), 1.0, atol=1e-3):
        raise ValueError("Invalid or unnormalized Qwen embeddings")
    return np.ascontiguousarray(result)


class Embedder:
    device = "cpu"

    def __init__(self, port: int, token: str, alias: str, process: subprocess.Popen):
        self.port, self.token, self.alias, self.process = port, token, alias, process

    def encode_documents(self, texts):
        started = time.monotonic()
        if self.process.poll() is not None:
            raise RuntimeError("Owned Qwen embedding backend has exited")
        data = _request(self.port, self.token, "/v1/embeddings",
                        {"model": self.alias, "input": list(texts), "encoding_format": "float"})
        vectors = vectors_from_response(data, self.alias, len(texts))
        print(f"Qwen embedding completed: rows={len(texts)} dimensions={DIMENSIONS} seconds={time.monotonic()-started:.3f}",
              flush=True)
        return vectors

    def encode_queries(self, texts):
        return self.encode_documents([f"Instruct: {INSTRUCTION}\nQuery: {text}" for text in texts])


def rankings_from_response(payload: dict, alias: str, count: int) -> list[tuple[int, float]]:
    rows = payload.get("results")
    if payload.get("model") != alias or not isinstance(rows, list) or len(rows) != count:
        raise ValueError("Reranker response did not match the owned model or expected row count")
    seen = set()
    ranked = []
    for row in rows:
        index, score = row["index"], row["relevance_score"]
        if (type(index) is not int or not 0 <= index < count or index in seen
                or type(score) not in {int, float} or not math.isfinite(score)):
            raise ValueError("Invalid Qwen reranker result")
        seen.add(index)
        ranked.append((index, float(score)))
    return sorted(ranked, key=lambda pair: (-pair[1], pair[0]))


def rerank_shortlist(root: Path, query: str, documents: list[str], ranked: list, limit: int) -> list:
    candidates = [i for i, _ in ranked]
    if not candidates:
        return []
    started = time.monotonic()
    with local_backend(root, rerank=True) as backend:
        data = _request(backend.port, backend.token, "/v1/rerank", {
            "model": backend.alias, "query": query,
            "documents": [documents[i] for i in candidates], "top_n": len(candidates),
        })
        reranked = [(candidates[i], score) for i, score in rankings_from_response(data, backend.alias, len(candidates))]
    print(f"Qwen reranking completed: candidates={len(candidates)} seconds={time.monotonic()-started:.3f}; "
          f"embedding order={candidates}; reranked order={[i for i, _ in reranked]}", flush=True)
    return reranked[:limit]


@contextmanager
def local_backend(root: Path, *, rerank: bool = False):
    model, server = _assets(root, rerank=rerank)
    model_label = RERANKER if rerank else MODEL
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    token = secrets.token_hex(24)
    alias = "qubitz-embed-" + secrets.token_hex(12)
    env = {key: value for key, value in os.environ.items() if not key.startswith("LLAMA_ARG_")}
    env["CUDA_VISIBLE_DEVICES"] = ""
    mode = ["--rerank", "--pooling", "rank"] if rerank else ["--embedding", "--pooling", "last", "--embd-normalize", "2"]
    argv = [str(server), "--model", str(model), "--alias", alias, "--host", "127.0.0.1", "--port", str(port),
            "--api-key", token, *mode,
            "--device", "none", "--gpu-layers", "0", "--ctx-size", "8192", "--ubatch-size", "8192",
            "--batch-size", "8192", "--parallel", "1", "--threads", "6"]
    options = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
    process = subprocess.Popen(argv, cwd=root, env=env, stdin=subprocess.DEVNULL, **options)
    started = time.monotonic()
    try:
        while time.monotonic() - started < 60:
            if process.poll() is not None:
                raise RuntimeError(f"Owned Qwen embedding backend exited during startup: {process.returncode}")
            models = []
            with suppress(OSError, RuntimeError, http.client.HTTPException):
                models = _request(port, token, "/v1/models", timeout=1).get("data", [])
            if any(row.get("id") == alias for row in models):
                print(f"Retrieval backend ready: {model_label} CPU pid={process.pid} seconds={time.monotonic()-started:.3f}",
                      flush=True)
                yield Embedder(port, token, alias, process)
                return
            time.sleep(0.1)
        raise TimeoutError("Owned Qwen embedding backend did not become ready")
    finally:
        if process.poll() is None:
            process.terminate()
        try:
            code = process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            code = process.wait(timeout=10)
        print(f"Embedding backend actual wait: pid={process.pid} exit={code}", flush=True)
