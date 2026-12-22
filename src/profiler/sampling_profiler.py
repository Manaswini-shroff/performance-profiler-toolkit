"""Statistical sampling profiler using threading and sys._current_frames().

Provides a lightweight SamplingProfiler that periodically snapshots all
running Python thread frames at a configurable rate, building a call
frequency histogram to identify where the program spends most of its time
without the overhead of deterministic profiling.
"""

import sys
import time
import threading
from collections import Counter
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Tuple


@dataclass
class FrameSample:
    """A single sampled stack frame.

    Attributes:
        filename: Source file name.
        lineno: Line number in the source file.
        function: Name of the function.
        full_key: Combined key string of filename:lineno(function).
    """
    filename: str
    lineno: int
    function: str
    full_key: str = ""

    def __post_init__(self) -> None:
        if not self.full_key:
            self.full_key = f"{self.filename}:{self.lineno}({self.function})"


@dataclass
class SamplingResult:
    """Result container for a sampling profiler session.

    Attributes:
        total_samples: Total number of samples taken.
        sample_rate: Configured samples per second.
        duration: Actual duration of the sampling session in seconds.
        call_histogram: Frequency count of each function location sampled.
        top_functions: Top functions by sample count (hotspots).
        return_value: Return value of the profiled function.
        timestamp: Unix timestamp when profiling started.
    """
    total_samples: int = 0
    sample_rate: int = 100
    duration: float = 0.0
    call_histogram: Dict[str, int] = field(default_factory=dict)
    top_functions: List[Tuple[str, int, float]] = field(default_factory=list)
    return_value: Any = None
    timestamp: float = field(default_factory=time.time)

    def to_dict(self) -> Dict[str, Any]:
        """Serialize the sampling result to a dictionary."""
        return {
            "total_samples": self.total_samples,
            "sample_rate": self.sample_rate,
            "duration": self.duration,
            "timestamp": self.timestamp,
            "top_functions": [
                {
                    "function": fn,
                    "sample_count": count,
                    "percentage": pct,
                }
                for fn, count, pct in self.top_functions
            ],
            "call_histogram": self.call_histogram,
        }


class SamplingProfiler:
    """Lightweight statistical profiler using sys._current_frames().

    Periodically samples the call stacks of all Python threads at a
    configurable rate. Builds a histogram of where execution time is spent,
    allowing hotspot detection with minimal overhead compared to
    deterministic profilers.

    Example:
        >>> profiler = SamplingProfiler(sample_rate=100)
        >>> result = profiler.profile_function(my_function, arg1, arg2)
        >>> for func, count, pct in result.top_functions:
        ...     print(f"{func}: {count} samples ({pct:.1f}%)")
    """

    def __init__(self, sample_rate: int = 100) -> None:
        """Initialize the SamplingProfiler.

        Args:
            sample_rate: Number of samples to take per second.
                         Higher rates give more accurate results but
                         increase overhead. Defaults to 100.
        """
        self._sample_rate = sample_rate
        self._interval = 1.0 / sample_rate
        self._running = False
        self._samples: Counter = Counter()
        self._total_samples = 0
        self._sampler_thread: Optional[threading.Thread] = None
        self._target_thread_id: Optional[int] = None
        self._last_result: Optional[SamplingResult] = None

    @property
    def sample_rate(self) -> int:
        """Return the configured sample rate."""
        return self._sample_rate

    def _sampler_loop(self) -> None:
        """Background thread that collects stack frame samples.

        Runs in a loop until self._running is set to False, sleeping
        for self._interval between samples. Each sample captures the
        current call stack of the target thread.
        """
        while self._running:
            try:
                frames = sys._current_frames()

                for thread_id, frame in frames.items():
                    # Skip the sampler thread itself
                    if thread_id == threading.current_thread().ident:
                        continue

                    # If we have a target thread, only sample that thread
                    if (
                        self._target_thread_id is not None
                        and thread_id != self._target_thread_id
                    ):
                        continue

                    # Walk the frame stack and record each frame
                    current_frame = frame
                    while current_frame is not None:
                        code = current_frame.f_code
                        key = f"{code.co_filename}:{current_frame.f_lineno}({code.co_name})"
                        self._samples[key] += 1
                        self._total_samples += 1
                        current_frame = current_frame.f_back

            except Exception:
                # Silently ignore errors from frames disappearing
                pass

            time.sleep(self._interval)

    def start(self) -> None:
        """Start the background sampling thread.

        Begins collecting stack frame samples at the configured rate.
        Call stop() to end sampling.
        """
        if self._running:
            return

        self._samples.clear()
        self._total_samples = 0
        self._running = True
        self._sampler_thread = threading.Thread(
            target=self._sampler_loop, daemon=True, name="SamplingProfiler"
        )
        self._sampler_thread.start()

    def stop(self) -> SamplingResult:
        """Stop sampling and return the collected results.

        Returns:
            SamplingResult with the call histogram and top functions.
        """
        self._running = False
        if self._sampler_thread is not None:
            self._sampler_thread.join(timeout=2.0)
            self._sampler_thread = None

        result = self._build_result()
        self._last_result = result
        return result

    def profile_function(
        self, func: Callable, *args: Any, **kwargs: Any
    ) -> SamplingResult:
        """Profile a callable using statistical sampling.

        Starts the sampler, runs the function in the current thread, then
        stops the sampler and returns the results.

        Args:
            func: The callable to profile.
            *args: Positional arguments to pass to the callable.
            **kwargs: Keyword arguments to pass to the callable.

        Returns:
            SamplingResult with call histogram and hotspot data.
        """
        self._target_thread_id = threading.current_thread().ident
        self._samples.clear()
        self._total_samples = 0

        self.start()
        wall_start = time.perf_counter()

        try:
            return_value = func(*args, **kwargs)
        finally:
            wall_end = time.perf_counter()
            self.stop()
            self._target_thread_id = None

        result = self._build_result(
            duration=wall_end - wall_start, return_value=return_value
        )
        self._last_result = result
        return result

    def _build_result(
        self,
        duration: float = 0.0,
        return_value: Any = None,
    ) -> SamplingResult:
        """Build a SamplingResult from collected data.

        Args:
            duration: Wall-clock duration of the profiled operation.
            return_value: Return value of the profiled function.

        Returns:
            SamplingResult with histogram and top functions.
        """
        histogram = dict(self._samples)
        total = self._total_samples if self._total_samples > 0 else 1

        # Build top functions list sorted by sample count
        top_functions: List[Tuple[str, int, float]] = []
        for key, count in self._samples.most_common():
            percentage = (count / total) * 100.0
            top_functions.append((key, count, percentage))

        return SamplingResult(
            total_samples=self._total_samples,
            sample_rate=self._sample_rate,
            duration=duration,
            call_histogram=histogram,
            top_functions=top_functions[:50],  # Top 50 hottest functions
            return_value=return_value,
            timestamp=time.time(),
        )

    def get_top_functions(self, top_n: int = 10) -> List[Tuple[str, int, float]]:
        """Return the top N functions by sample count from the last session.

        Args:
            top_n: Number of top functions to return. Defaults to 10.

        Returns:
            List of (function_key, sample_count, percentage) tuples.

        Raises:
            RuntimeError: If no profiling session has been run yet.
        """
        if self._last_result is None:
            raise RuntimeError(
                "No profiling data available. Run profile_function() or start()/stop() first."
            )
        return self._last_result.top_functions[:top_n]

    def reset(self) -> None:
        """Reset the profiler state, clearing all collected data."""
        if self._running:
            self.stop()
        self._samples.clear()
        self._total_samples = 0
        self._last_result = None
        self._target_thread_id = None
