"""Turn-local backend startup status; never changes probes or timeout policy."""
from __future__ import annotations

import hashlib
import inspect
import os
import threading
from contextlib import contextmanager, suppress
from contextvars import ContextVar
from pathlib import Path

from .elapsed_clock import elapsed_clock


class WaitingStatus:
    """Emit elapsed wait time, without changing deadlines or claiming forward progress."""
    def __init__(self, emit, stage: str, *, interval: float = 20, clock=elapsed_clock):
        self.emit, self.stage, self.interval, self.clock = emit, stage, interval, clock
        self.done = threading.Event()
        self.started_at = clock()

    def __enter__(self):
        if callable(self.emit):
            threading.Thread(target=self._watch, daemon=True, name="qubitz-wait-status").start()
        return self

    def _watch(self) -> None:
        while not self.done.wait(self.interval):
            if not self.done.is_set():
                with suppress(Exception):
                    self.emit(f"{self.stage} ({self.clock() - self.started_at:.0f}s elapsed).")

    def close(self) -> None:
        self.done.set()

    def __exit__(self, *_exc) -> None:
        self.close()


class Progress:
    def __init__(self, emit, clock=elapsed_clock):
        self.emit = emit
        self.clock = clock
        self.started_at = clock()
        self.last_at = self.started_at
        self.last_stage = ""
        self.display_error = ""
        self.waiting = None

    def update(self, stage: str) -> None:
        self.end_wait()
        now = self.clock()
        if stage != self.last_stage or now - self.last_at >= 8:
            self.last_at, self.last_stage = now, stage
            try:
                self.emit(f"{stage} ({now - self.started_at:.0f}s elapsed).")
            except Exception as error:  # noqa: BLE001 - display failures must not affect startup
                self.display_error = type(error).__name__

    def begin_wait(self, stage: str) -> None:
        self.update(stage)
        self.waiting = WaitingStatus(self.emit, stage, clock=self.clock)
        self.waiting.__enter__()

    def end_wait(self) -> None:
        if self.waiting is not None:
            self.waiting.close()
            self.waiting = None


_CURRENT: ContextVar[Progress | None] = ContextVar("qubitz_model_startup_progress", default=None)


@contextmanager
def capture(emit):
    progress = Progress(emit)
    token = _CURRENT.set(progress)
    try:
        yield
    finally:
        progress.end_wait()
        _CURRENT.reset(token)


@contextmanager
def startup_progress(callback):
    with capture(lambda message: callback("status", message)):
        yield


def report(stage: str) -> None:
    if (progress := _CURRENT.get()) is not None:
        progress.update(stage)


def report_waiting(stage: str) -> None:
    if (progress := _CURRENT.get()) is not None:
        progress.begin_wait(stage)


@contextmanager
def hub_download_status(download, description: str, size: int):
    """Use a per-download callback only when the installed transport exposes one."""
    progress = _CURRENT.get()
    if progress is None:
        yield {}
        return
    supports_callback = False
    with suppress(TypeError, ValueError):
        supports_callback = "tqdm_class" in inspect.signature(download).parameters
    unit = 1024**2
    message = f"Downloading {description} ({size / unit:.0f} MiB pinned size)"
    if not supports_callback:
        progress.begin_wait(message + "; the downloader does not expose live byte counts")
        try:
            yield {}
        finally:
            progress.end_wait()
        return

    from huggingface_hub.utils import tqdm

    class ByteProgress(tqdm):
        _reported_at = 0.0

        def update(self, n=1):
            before = self.n
            result = super().update(n)
            now = elapsed_clock()
            if (getattr(self, "unit", None) in {"B", "byte", "bytes"} and self.total == size
                    and before < self.n <= size and (now - self._reported_at >= 5 or self.n == size)):
                self._reported_at = now
                progress.update(f"Download progress: {description}: {self.n / unit:.0f}/{size / unit:.0f} MiB")
            return result

    progress.begin_wait(message)
    try:
        yield {"tqdm_class": ByteProgress}
    finally:
        progress.end_wait()


def checked_sha256(stream):
    progress = _CURRENT.get()
    if progress is None:
        return hashlib.file_digest(stream, "sha256").hexdigest()
    size = os.fstat(stream.fileno()).st_size
    if size < 64 * 1024 * 1024:
        return hashlib.file_digest(stream, "sha256").hexdigest()
    label = Path(stream.name).name
    started = last_update = elapsed_clock()
    digest = hashlib.sha256()
    block = bytearray(1024 * 1024)
    view = memoryview(block)
    done = 0

    def emit(message):
        with suppress(Exception):
            progress.emit(message)

    emit(f"Validating cached runtime files: hashing {label} ({size / 1048576:.0f} MiB). Model loading has not started.")
    while used := stream.readinto(block):
        digest.update(view[:used])
        done += used
        now = elapsed_clock()
        if now - last_update >= 5 and done < size:
            emit(f"Artifact checksum progress: {label}: {done / 1048576:.0f}/{size / 1048576:.0f} MiB.")
            last_update = now
    emit(f"Checksum calculated for {label} in {elapsed_clock() - started:.1f}s; checking pinned digest.")
    return digest.hexdigest()
