"""Elapsed-time measurements for display and telemetry."""

from __future__ import annotations

import sys
import time
from collections.abc import Callable
from functools import partial


def _select_elapsed_clock() -> Callable[[], float]:
    # The raw Linux clock avoids guest clock-rate adjustments observed on WSL.
    # Select once so an interval always uses the same clock at both ends.
    if sys.platform == "linux" and hasattr(time, "CLOCK_MONOTONIC_RAW"):
        raw_clock = partial(time.clock_gettime, time.CLOCK_MONOTONIC_RAW)
        try:
            raw_clock()
        except OSError:
            pass
        else:
            return raw_clock
    return time.perf_counter


elapsed_clock = _select_elapsed_clock()
