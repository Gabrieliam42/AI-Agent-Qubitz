"""Monotonic request observations, independent of model prose and wall clocks."""
from __future__ import annotations

import asyncio
from contextlib import contextmanager, suppress
from contextvars import ContextVar

from .elapsed_clock import elapsed_clock

_TIMING = ContextVar("qubitz_transport_timing", default=None)


@contextmanager
def request_timings():
    events = {}
    token = _TIMING.set(events)
    try:
        yield events
    finally:
        _TIMING.reset(token)


def observed(event: str) -> None:
    events = _TIMING.get()
    if events is not None and event in {"request", "first_data", "prefill", "decode", "response", "error"}:
        events.setdefault(event, elapsed_clock())


def durations(events: dict) -> dict:
    if "request" not in events:
        return {}
    fields = {"first_data": "first_transport_frame_seconds", "prefill": "first_prefill_count_seconds",
              "decode": "first_decode_delta_seconds", "response": "first_complete_model_response_seconds",
              "error": "model_time_to_error_seconds"}
    return {name: round(max(0.0, events[event] - events["request"]), 4)
            for event, name in fields.items() if event in events}


async def await_buffered_repair(operation, callback, *, interval: float = 15.0):
    """Report elapsed waiting without claiming token progress or replaying a request."""
    if callback is None:
        return await operation
    task = asyncio.ensure_future(operation)
    started = elapsed_clock()
    try:
        while not task.done():
            done, _ = await asyncio.wait({task}, timeout=interval)
            if not done:
                with suppress(Exception):
                    callback("status", f"Waiting for the bounded repair proposal ({elapsed_clock() - started:.0f}s elapsed; no patch applied).")
        return task.result()
    finally:
        if not task.done():
            task.cancel()
