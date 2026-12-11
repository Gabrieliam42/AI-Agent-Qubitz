"""Acquire the exact Windows CUDA runtime selected by a Qwen3.8 Flash Next launcher."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

from .native_runtime import cancelled, digest, offline, run_owned
from .startup_progress import hub_download_status, report

OFFICIAL_REPOSITORY = "https://github.com/ggml-org/llama.cpp"
FORK_REPOSITORY = "https://github.com/danielhanchen/llama.cpp"
SHARED_COMMIT = "6fcaa16f4b360649933a54d1f91ad40ed35c0e11"
SHARED_TAG = "unsloth-mtp-6fcaa16f"
SHARED_HEAD_REPO = "unsloth/Qwen3.8-Flash-Next-GGUF"
SHARED_HEAD_REVISION = "766911a6b7369840a91dbcd95f9f997acaab6cd6"
SHARED_HEADS = {
    "shared-q4": ("mtp-Qwen3.8-Flash-Next-shared-Q4_K_M.gguf", 1907151936),
    "shared-q8": ("mtp-Qwen3.8-Flash-Next-shared-Q8_0.gguf", 2786568256),
}
OFFICIAL_ARCHIVES = {
    "b10809": "c77bfcd9ed8d91e8721a2d6a290b907fddd4fa5412a47b21c6fa1709116b85f9",
    "b11887": "de6805092f1bf48e2587d083f522e6fd2d8254ee5eadfb16061516fb8dd82892",
    "b12359": "e9c0abf442e8339c06728366c1ad2c711332f9939c0c00603fb75d85fd44c914",
}
CUDA_ARCHIVE = "cudart-llama-bin-win-cuda-12.4-x64.zip"
CUDA_SHA256 = "8c79a9b226de4b3cacfd1f83d24f962d0773be79f1e7b75c6af4ded7e32ae1d6"
CUDA_DLLS = ("cublas64_12.dll", "cublasLt64_12.dll", "cudart64_12.dll")
REQUIRED_FILES = (
    "llama-server.exe", "llama-server-impl.dll", "llama.dll", "llama-common.dll",
    "ggml.dll", "ggml-base.dll", "ggml-cuda.dll", "mtmd.dll", *CUDA_DLLS,
)


def required_files(tag):
    return (*REQUIRED_FILES, "ggml-cpu.dll") if tag == SHARED_TAG else (
        *REQUIRED_FILES, "ggml-cpu-x64.dll", "libomp.dll",
    )


def runtime_directory(root, tag):
    if tag not in (*OFFICIAL_ARCHIVES, SHARED_TAG):
        raise ValueError(f"Unsupported Qwen3.8 runtime tag: {tag}")
    directory = Path(root) / ".cache" / f"llama.cpp-{tag}"
    if directory.resolve() != Path(root).resolve() / ".cache" / directory.name:
        raise RuntimeError("Qwen3.8 runtime cache is not an ordinary project-local directory")
    return directory


def missing_files(directory, tag):
    missing = [
        name for name in required_files(tag)
        if not (directory / name).is_file() or (directory / name).is_symlink()
        or not (directory / name).stat().st_size
    ]
    if tag == SHARED_TAG and not missing:
        try:
            path = directory / "qubitz-build.json"
            if path.is_symlink():
                return ["qubitz-build.json"]
            receipt = json.loads(path.read_text(encoding="utf-8"))
            if receipt["commit"] != SHARED_COMMIT or any(
                receipt["files"][name]["bytes"] != (directory / name).stat().st_size
                for name in required_files(tag)
            ):
                return ["qubitz-build.json"]
        except (OSError, ValueError, TypeError, KeyError):
            return ["qubitz-build.json"]
    return missing


@contextmanager
def _install_lock(target, event):
    # Directory creation is exclusive even when Windows and WSL use the same cache.
    lock = target.with_name(target.name + ".preparing")
    deadline = time.monotonic() + 7200
    while True:
        cancelled(event)
        try:
            lock.mkdir()
            break
        except FileExistsError:
            if time.monotonic() >= deadline:
                raise RuntimeError(f"Qwen3.8 runtime preparation is locked: {lock}")
            time.sleep(0.25)
    try:
        yield
    finally:
        lock.rmdir()


def _official_runtime(base, root, stage, tag, report, event):
    cache = runtime_directory(root, tag).parent / "downloads" / "llama.cpp" / tag
    cache.mkdir(parents=True, exist_ok=True)
    if not cache.resolve().is_relative_to(runtime_directory(root, tag).parent.resolve()):
        raise RuntimeError("Qwen3.8 download cache escapes the project cache")
    assets = (
        (f"llama-{tag}-bin-win-cuda-12.4-x64.zip", OFFICIAL_ARCHIVES[tag]),
        (CUDA_ARCHIVE, CUDA_SHA256),
    )
    for name, expected in assets:
        cancelled(event)
        archive = cache / name
        if not archive.is_file() or archive.is_symlink() or digest(archive) != expected:
            report("downloading", f"Downloading pinned Qwen3.8 runtime asset: {name}")
            partial = cache / (name + "." + uuid4().hex + ".partial")
            base.download_url_to_path(f"{OFFICIAL_REPOSITORY}/releases/download/{tag}/{name}", partial)
            if digest(partial) != expected:
                raise RuntimeError(f"Qwen3.8 runtime asset checksum mismatch: {partial}")
            cancelled(event)
            partial.replace(archive)
        # Only the pinned, checksum-verified archives reach extraction.
        unpacked = stage.parent / name.removesuffix(".zip")
        base.extract_zip_to_dir(archive, unpacked)
        shutil.copytree(base.normalize_archive_root(unpacked), stage, dirs_exist_ok=True)


def _windows_path(path):
    if os.name == "nt":
        return str(path)
    parts = path.resolve().parts
    if len(parts) < 4 or parts[1] != "mnt" or len(parts[2]) != 1:
        raise RuntimeError("The pinned Windows MTP build requires a drive-mounted WSL project")
    return parts[2].upper() + ":\\" + "\\".join(parts[3:])


def _windows_toolchain():
    program_files = Path(os.environ.get("ProgramFiles", "C:/Program Files")) if os.name == "nt" else Path("/mnt/c/Program Files")
    x86 = Path(os.environ.get("ProgramFiles(x86)", "C:/Program Files (x86)")) if os.name == "nt" else Path("/mnt/c/Program Files (x86)")
    toolkit = program_files / "NVIDIA GPU Computing Toolkit/CUDA/v12.9"
    vswhere = x86 / "Microsoft Visual Studio/Installer/vswhere.exe"
    cmake_suffix = "Common7/IDE/CommonExtensions/Microsoft/CMake/CMake/bin/cmake.exe"
    if not (toolkit / "bin/nvcc.exe").is_file() or not vswhere.is_file():
        raise RuntimeError("Shared MTP requires installed CUDA 12.9 and Visual Studio 2022 C++ build tools; none were installed automatically")
    result = subprocess.run(
        [str(vswhere), "-latest", "-version", "[17.0,18.0)", "-requires",
         "Microsoft.VisualStudio.Component.VC.Tools.x86.x64", "-find", cmake_suffix.replace("/", "\\")],
        capture_output=True, text=True, timeout=15, check=True,
    )
    cmake = result.stdout.strip()
    if os.name != "nt" and cmake:
        cmake = subprocess.check_output(["wslpath", "-u", cmake], text=True, timeout=5).strip()
    git = shutil.which("git")
    if not cmake or not Path(cmake).is_file() or not git:
        raise RuntimeError("Shared MTP requires Git and the installed Visual Studio 2022 CMake tools")
    return git, Path(cmake), toolkit


def _build_shared_runtime(root, stage, report, event):
    git, cmake, toolkit = _windows_toolchain()
    source, build = stage.parent / "source", stage.parent / "build"
    source.mkdir()
    report("downloading", f"Fetching pinned Shared MTP source commit {SHARED_COMMIT[:8]}.")

    def run(name, argv, timeout=300):
        run_owned(argv, root=root, directory=stage.parent / name, event=event, timeout=timeout)

    run("init", [git, "-C", source, "init", "--quiet"])
    run("fetch", [git, "-C", source, "fetch", "--no-tags", "--depth", "1", FORK_REPOSITORY, SHARED_COMMIT])
    run("identify", [git, "-C", source, "rev-parse", "FETCH_HEAD"])
    if (stage.parent / "identify/stdout.log").read_text(encoding="utf-8").strip() != SHARED_COMMIT:
        raise RuntimeError("Fetched Shared MTP source does not match the pinned commit")
    run("checkout", [git, "-C", source, "-c", "core.hooksPath=.git/no-hooks", "checkout", "--quiet", "--detach", SHARED_COMMIT])
    report("building", "Building the pinned Shared MTP Windows CUDA runtime; model loading has not started.")
    run("configure", [
        cmake, "-S", _windows_path(source), "-B", _windows_path(build),
        "-G", "Visual Studio 17 2022", "-A", "x64", "-T", "cuda=12.9",
        "-DGGML_CUDA=ON", "-DCMAKE_CUDA_ARCHITECTURES=86", "-DBUILD_SHARED_LIBS=ON",
        "-DLLAMA_BUILD_NUMBER=1", f"-DLLAMA_BUILD_COMMIT={SHARED_COMMIT[:7]}",
        "-DLLAMA_BUILD_TESTS=OFF", "-DLLAMA_BUILD_EXAMPLES=OFF", "-DLLAMA_BUILD_UI=OFF",
        "-DLLAMA_OPENSSL=OFF", f"-DCMAKE_RUNTIME_OUTPUT_DIRECTORY_RELEASE={_windows_path(stage)}",
        f"-DCMAKE_LIBRARY_OUTPUT_DIRECTORY_RELEASE={_windows_path(stage)}",
    ], timeout=900)
    run("compile", [cmake, "--build", _windows_path(build), "--config", "Release",
                    "--target", "llama-server", "--parallel", "8"], timeout=7200)
    for name in CUDA_DLLS:
        shutil.copy2(toolkit / "bin" / name, stage / name)
    report("validating", "Validating Shared MTP executable and build fingerprints.")
    executable = stage / "llama-server.exe"
    run("version", [executable, "--version"], timeout=30)
    run("help", [executable, "--help"], timeout=30)

    def output(name):
        return "".join(
            (stage.parent / name / (stream + ".log")).read_text(encoding="utf-8", errors="replace")
            for stream in ("stdout", "stderr")
        )

    version, help_text = output("version"), output("help")
    if SHARED_COMMIT[:7] not in version or not all(
        flag in help_text for flag in ("--spec-type", "draft-mtp", "--spec-draft-model", "--spec-draft-n-max")
    ):
        raise RuntimeError("Built Shared MTP runtime did not report the pinned version and MTP options")
    files = {name: {"bytes": (stage / name).stat().st_size, "sha256": digest(stage / name)}
             for name in required_files(SHARED_TAG)}
    (stage / "qubitz-build.json").write_text(json.dumps(
        {"repository": FORK_REPOSITORY, "commit": SHARED_COMMIT, "source_unmodified": True,
         "architecture": "sm_86", "cuda_toolkit": "12.9", "version": version, "files": files},
        indent=2,
    ), encoding="utf-8")


def prepare_runtime(base, root, tag, *, report=None, cancel_event=None):
    root = Path(root).resolve()
    target = runtime_directory(root, tag)
    missing = missing_files(target, tag)
    result = {"executable": target / "llama-server.exe", "runtime_dir": target,
              "release_tag": tag, "missing_before": missing, "downloaded": False}
    if not missing:
        return result
    if offline():
        raise RuntimeError(f"Qwen3.8 runtime {tag} is missing or incomplete; automatic preparation is disabled offline")
    if os.name != "nt" and not base.in_wsl():
        raise RuntimeError("The selected Qwen3.8 runtime requires Windows or working WSL Windows interop")
    target.parent.mkdir(parents=True, exist_ok=True)
    if report is None:
        def report(_state, message):
            print(f"[status] {message}", flush=True)
    with _install_lock(target, cancel_event):
        if not missing_files(target, tag):
            return result
        stage = target.parent / f"{target.name}.stage-{uuid4().hex}" / "runtime"
        stage.mkdir(parents=True)
        if tag == SHARED_TAG:
            _build_shared_runtime(root, stage, report, cancel_event)
        else:
            _official_runtime(base, root, stage, tag, report, cancel_event)
        if pending := missing_files(stage, tag):
            raise RuntimeError(f"Prepared Qwen3.8 runtime {tag} is incomplete: {', '.join(pending)}")
        cancelled(cancel_event)
        previous = target.with_name(f"{target.name}.incomplete-{uuid4().hex}")
        if target.exists():
            target.rename(previous)
        try:
            stage.rename(target)
        except OSError:
            if previous.exists() and not target.exists():
                previous.rename(target)
            raise
    return {**result, "downloaded": True}


def install_mtp_policy(namespace):
    base = namespace["_APP"].base
    if base.DEFAULT_HF_GGUF_REPO_ID != SHARED_HEAD_REPO:
        return
    status = base.qubitz_mtp_status
    configure = base.qubitz_configure_mtp
    preflight = namespace["_model_storage_preflight"]

    def head_path(config, mode):
        root = base.config_runtime_workspace(config)
        directory = root / ".cache" / "models" / SHARED_HEAD_REPO
        name, size = SHARED_HEADS[mode]
        path = directory / "MTP" / name
        if path.resolve() != path or path.is_symlink():
            raise RuntimeError("Shared MTP requires an unaliased project-local head path.")
        return root, directory, path, size

    def shared_status(config):
        result = status(config)
        mode = result["selected_head"]
        if mode not in SHARED_HEADS:
            return result
        try:
            _, _, path, size = head_path(config, mode)
            cached = path.is_file() and path.stat().st_size == size
        except (OSError, RuntimeError):
            cached = False
        return {
            **result, "default_available": cached, "default_pending": True,
            "detail": (
                "On uses the pinned shared head and fork; integrity is checked at launch."
                if cached else "The selected pinned shared head is prepared at backend startup when online."
            ),
        }

    def configure_shared(config, enabled, mode=None):
        if enabled is not True:
            return configure(config, enabled, mode)
        # Keep the variant's mode validation; defer head acquisition to an owned launch.
        configure(config, False, mode)
        config.mtp_enabled = True

    def prepare_head(config, mode):
        root, directory, path, size = head_path(config, mode)
        if path.exists():
            if not path.is_file() or path.stat().st_size != size:
                raise RuntimeError(f"Invalid cached MTP head size: {path.name}; the file was left untouched.")
            return
        if offline() or str(getattr(config, "network_mode", "")).casefold() == "offline":
            raise RuntimeError(f"Shared MTP requires {path.name}, but downloads are disabled offline.")
        from huggingface_hub import hf_hub_download

        relative = f"MTP/{path.name}"
        report(f"Checking storage for Qwen3.8 Shared MTP head {path.name}")
        receipt = preflight(root, SHARED_HEAD_REPO, path.name, subdir="MTP", revision=SHARED_HEAD_REVISION)
        if [(row["file"], row["size"]) for row in receipt["files"]] != [(relative, size)]:
            raise RuntimeError("Unexpected Shared MTP metadata; no download was attempted.")
        with hub_download_status(hf_hub_download, "Qwen3.8 Shared MTP head", size) as progress_options:
            result = hf_hub_download(
                repo_id=SHARED_HEAD_REPO, filename=relative, revision=SHARED_HEAD_REVISION,
                local_dir=directory, **progress_options,
            )
        if Path(result).resolve() != path or path.resolve() != path or not path.is_file() or path.stat().st_size != size:
            raise RuntimeError("Shared MTP download did not produce the expected unaliased file.")
        # The existing launch argument builder checks the pinned SHA-256 before use.

    base.qubitz_mtp_status = shared_status
    base.qubitz_configure_mtp = configure_shared
    base._qubitz_prepare_qwen_shared_head = prepare_head


def install(base, runtime_tag, mtp_mode):
    if getattr(base, "_QUBITZ_QWEN38_FLASH_NEXT_RUNTIME_INSTALLED", False):
        return
    tag = runtime_tag()
    base.llamacpp_runtime_dir = lambda workspace: runtime_directory(workspace, runtime_tag())
    base.DEFAULT_LLAMACPP_RELEASE_API_URL = "https://api.github.com/repos/ggml-org/llama.cpp/releases/tags/" + tag
    base.QUBITZ_LLAMACPP_RUNTIME_CHANNEL = "qwen3.8-flash-next-isolated"
    base.QUBITZ_LLAMACPP_RUNTIME_RELEASE = base.QUBITZ_LLAMACPP_RUNTIME_TAG = tag
    base._QUBITZ_QWEN38_FLASH_NEXT_RUNTIME_INSTALLED = True
    base._qubitz_runtime_prepared_by_detect = True
    if not hasattr(base, "LlamaCppClient"):
        return

    def prepare(root, **kwargs):
        return prepare_runtime(base, root, runtime_tag(), **kwargs)

    def no_native_fallback(_root):
        raise RuntimeError("The pinned Qwen3.8 Windows runtime requires working WSL Windows interop; no substitute backend was selected")

    base.ensure_project_local_llamacpp_runtime = prepare
    base.ensure_project_local_native_llamacpp_runtime = no_native_fallback
    original_detect = base.LlamaCppClient.detect

    def prepare_configured(config, *, report=None, cancel_event=None):
        explicit_path = os.environ.get(base.LLAMACPP_SERVER_PATH_ENV_NAME)
        if config.llama_server_path != getattr(config, "_qubitz_qwen_runtime_path", None):
            explicit_path = config.llama_server_path or explicit_path
        explicit_url = os.environ.get(base.LLAMACPP_SERVER_URL_ENV_NAME)
        url = base.normalize_base_url(config.server_url or explicit_url)
        if explicit_path or explicit_url or url != base.DEFAULT_LLAMACPP_BASE_URL:
            return None
        if base.in_wsl() and not shutil.which("powershell.exe"):
            no_native_fallback(None)
        selected = runtime_tag(config)
        root = base.config_runtime_workspace(config)
        if str(getattr(config, "network_mode", "")).lower() == "offline" and missing_files(runtime_directory(root, selected), selected):
            raise RuntimeError(f"Qwen3.8 runtime {selected} is missing or incomplete; automatic preparation is disabled offline")
        return prepare_runtime(base, root, selected, report=report, cancel_event=cancel_event)

    def detect(_cls, config):
        from contextlib import contextmanager

        @contextmanager
        def launch_scope(transports):
            if transports:
                if mtp_mode(config) != "off" or getattr(config, "mtp_enabled", None) is not None:
                    raise RuntimeError("MTP selection requires a fresh owned backend; an existing server cannot be reused or changed automatically.")
                yield
                return
            info = prepare_configured(config)
            if info is None:
                yield
                return
            prepare_head = getattr(base, "_qubitz_prepare_qwen_shared_head", None)
            mode = mtp_mode(config)
            if getattr(config, "mtp_enabled", None) is True and mode in SHARED_HEADS and prepare_head:
                prepare_head(config, mode)
            previous = config.llama_server_path
            selected = str(info["executable"])
            config.llama_server_path = selected
            try:
                yield
            except BaseException:
                config.llama_server_path = previous
                raise
            config._qubitz_qwen_runtime_path = selected

        return original_detect(config, launch_scope=launch_scope)

    base._qubitz_prepare_configured_runtime = prepare_configured
    base.LlamaCppClient.detect = classmethod(detect)
