"""Memory profiling module using tracemalloc for allocation tracking and leak detection.

Provides the MemoryProfiler class that leverages Python's tracemalloc module
to track memory allocations, compare snapshots to detect leaks, and identify
the largest memory consumers by source file and line number.
"""

import tracemalloc
import time
import os
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Tuple


@dataclass
class AllocationRecord:
    """A single memory allocation record.

    Attributes:
        filename: Source file of the allocation.
        lineno: Line number of the allocation.
        size: Size in bytes of the allocation.
        count: Number of memory blocks allocated at this location.
        traceback: String representation of the traceback.
    """
    filename: str
    lineno: int
    size: int
    count: int = 1
    traceback: str = ""


@dataclass
class LeakCandidate:
    """A potential memory leak identified by snapshot comparison.

    Attributes:
        filename: Source file of the growing allocation.
        lineno: Line number of the growing allocation.
        size_diff: Size difference in bytes between snapshots.
        count_diff: Block count difference between snapshots.
        current_size: Current allocation size in bytes.
        traceback: String representation of the traceback.
    """
    filename: str
    lineno: int
    size_diff: int
    count_diff: int
    current_size: int
    traceback: str = ""


@dataclass
class MemoryProfilingResult:
    """Result container for a memory profiling session.

    Attributes:
        peak_memory: Peak memory usage in bytes during profiling.
        current_memory: Current memory usage in bytes at end of profiling.
        memory_before: Memory usage in bytes before the profiled function ran.
        memory_after: Memory usage in bytes after the profiled function ran.
        memory_delta: Net change in memory usage in bytes.
        top_allocations: Largest memory consumers sorted by size descending.
        leak_candidates: Potential memory leaks detected by snapshot comparison.
        return_value: Return value of the profiled function.
        timestamp: Unix timestamp when profiling was performed.
        duration: Wall-clock time of the profiled function in seconds.
    """
    peak_memory: int = 0
    current_memory: int = 0
    memory_before: int = 0
    memory_after: int = 0
    memory_delta: int = 0
    top_allocations: List[AllocationRecord] = field(default_factory=list)
    leak_candidates: List[LeakCandidate] = field(default_factory=list)
    return_value: Any = None
    timestamp: float = field(default_factory=time.time)
    duration: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        """Serialize the memory profiling result to a dictionary."""
        return {
            "peak_memory": self.peak_memory,
            "current_memory": self.current_memory,
            "memory_before": self.memory_before,
            "memory_after": self.memory_after,
            "memory_delta": self.memory_delta,
            "duration": self.duration,
            "timestamp": self.timestamp,
            "top_allocations": [
                {
                    "filename": a.filename,
                    "lineno": a.lineno,
                    "size": a.size,
                    "count": a.count,
                }
                for a in self.top_allocations
            ],
            "leak_candidates": [
                {
                    "filename": lc.filename,
                    "lineno": lc.lineno,
                    "size_diff": lc.size_diff,
                    "count_diff": lc.count_diff,
                    "current_size": lc.current_size,
                }
                for lc in self.leak_candidates
            ],
        }


class MemoryProfiler:
    """Memory profiler using tracemalloc for allocation tracking and leak detection.

    Uses Python's tracemalloc module to take memory snapshots before and after
    function execution, track peak memory usage, and compare snapshots to
    identify growing allocations that may indicate memory leaks.

    Example:
        >>> profiler = MemoryProfiler()
        >>> result = profiler.profile_function(my_function, arg1, arg2)
        >>> leaks = profiler.detect_leaks()
        >>> top = profiler.get_top_allocations(top_n=5)
    """

    def __init__(self, nframes: int = 25) -> None:
        """Initialize the MemoryProfiler.

        Args:
            nframes: Number of frames to store in tracebacks. Higher values
                     give more context but use more memory. Defaults to 25.
        """
        self._nframes = nframes
        self._snapshot_before: Optional[tracemalloc.Snapshot] = None
        self._snapshot_after: Optional[tracemalloc.Snapshot] = None
        self._last_result: Optional[MemoryProfilingResult] = None
        self._snapshots: List[tracemalloc.Snapshot] = []

    def profile_function(
        self, func: Callable, *args: Any, **kwargs: Any
    ) -> MemoryProfilingResult:
        """Profile memory usage of a callable.

        Takes tracemalloc snapshots before and after execution, measures
        peak memory usage, and collects allocation statistics.

        Args:
            func: The callable to profile.
            *args: Positional arguments to pass to the callable.
            **kwargs: Keyword arguments to pass to the callable.

        Returns:
            MemoryProfilingResult with allocation data and memory usage stats.
        """
        # Start tracemalloc if not already running
        was_tracing = tracemalloc.is_tracing()
        if not was_tracing:
            tracemalloc.start(self._nframes)
        else:
            # Clear previous peak if already tracing
            tracemalloc.reset_peak()

        # Take a snapshot before running the function
        self._snapshot_before = tracemalloc.take_snapshot()
        mem_before = tracemalloc.get_traced_memory()[0]

        wall_start = time.perf_counter()
        return_value = func(*args, **kwargs)
        wall_end = time.perf_counter()

        # Take a snapshot after running the function
        mem_after, peak = tracemalloc.get_traced_memory()
        self._snapshot_after = tracemalloc.take_snapshot()

        # Store snapshots for multi-snapshot leak detection
        self._snapshots.append(self._snapshot_after)

        # Filter out tracemalloc internals for cleaner output
        snapshot_filtered = self._snapshot_after.filter_traces(
            (
                tracemalloc.Filter(False, tracemalloc.__file__),
                tracemalloc.Filter(False, "<frozen importlib._bootstrap>"),
                tracemalloc.Filter(False, "<frozen importlib._bootstrap_external>"),
                tracemalloc.Filter(False, "<unknown>"),
            )
        )

        # Get top allocations by size
        top_stats = snapshot_filtered.statistics("lineno")
        top_allocations = [
            AllocationRecord(
                filename=stat.traceback[0].filename if stat.traceback else "<unknown>",
                lineno=stat.traceback[0].lineno if stat.traceback else 0,
                size=stat.size,
                count=stat.count,
            )
            for stat in top_stats
        ]

        # Detect leaks by comparing before/after snapshots
        leak_candidates = self._compare_snapshots(
            self._snapshot_before, self._snapshot_after
        )

        if not was_tracing:
            tracemalloc.stop()

        result = MemoryProfilingResult(
            peak_memory=peak,
            current_memory=mem_after,
            memory_before=mem_before,
            memory_after=mem_after,
            memory_delta=mem_after - mem_before,
            top_allocations=top_allocations,
            leak_candidates=leak_candidates,
            return_value=return_value,
            timestamp=time.time(),
            duration=wall_end - wall_start,
        )

        self._last_result = result
        return result

    def _compare_snapshots(
        self,
        before: tracemalloc.Snapshot,
        after: tracemalloc.Snapshot,
    ) -> List[LeakCandidate]:
        """Compare two snapshots and identify growing allocations.

        Args:
            before: Snapshot taken before the profiled operation.
            after: Snapshot taken after the profiled operation.

        Returns:
            List of LeakCandidate objects for allocations that grew.
        """
        # Filter out internal noise
        filters = (
            tracemalloc.Filter(False, tracemalloc.__file__),
            tracemalloc.Filter(False, "<frozen importlib._bootstrap>"),
            tracemalloc.Filter(False, "<frozen importlib._bootstrap_external>"),
            tracemalloc.Filter(False, "<unknown>"),
        )
        before_filtered = before.filter_traces(filters)
        after_filtered = after.filter_traces(filters)

        diff_stats = after_filtered.compare_to(before_filtered, "lineno")

        candidates: List[LeakCandidate] = []
        for stat in diff_stats:
            if stat.size_diff > 0:
                tb = stat.traceback
                filename = tb[0].filename if tb else "<unknown>"
                lineno = tb[0].lineno if tb else 0
                candidates.append(
                    LeakCandidate(
                        filename=filename,
                        lineno=lineno,
                        size_diff=stat.size_diff,
                        count_diff=stat.count_diff,
                        current_size=stat.size,
                    )
                )

        # Sort by size difference descending
        candidates.sort(key=lambda c: c.size_diff, reverse=True)
        return candidates

    def detect_leaks(self) -> List[LeakCandidate]:
        """Detect potential memory leaks from the last profiling session.

        Compares the before and after snapshots to find allocations that grew
        during the profiled function's execution.

        Returns:
            List of LeakCandidate objects sorted by size difference descending.

        Raises:
            RuntimeError: If no profiling session has been run yet.
        """
        if self._last_result is None:
            raise RuntimeError(
                "No profiling data available. Run profile_function() first."
            )
        return self._last_result.leak_candidates

    def get_top_allocations(self, top_n: int = 10) -> List[AllocationRecord]:
        """Return the top N memory allocations by size from the last session.

        Args:
            top_n: Number of top allocations to return. Defaults to 10.

        Returns:
            List of AllocationRecord objects for the largest allocations.

        Raises:
            RuntimeError: If no profiling session has been run yet.
        """
        if self._last_result is None:
            raise RuntimeError(
                "No profiling data available. Run profile_function() first."
            )

        sorted_allocs = sorted(
            self._last_result.top_allocations,
            key=lambda a: a.size,
            reverse=True,
        )
        return sorted_allocs[:top_n]

    def get_memory_summary(self) -> Dict[str, Any]:
        """Return a summary of memory usage from the last profiling session.

        Returns:
            Dictionary with peak, current, before, after, and delta memory.

        Raises:
            RuntimeError: If no profiling session has been run yet.
        """
        if self._last_result is None:
            raise RuntimeError(
                "No profiling data available. Run profile_function() first."
            )

        r = self._last_result
        return {
            "peak_memory_bytes": r.peak_memory,
            "peak_memory_mb": r.peak_memory / (1024 * 1024),
            "current_memory_bytes": r.current_memory,
            "memory_before_bytes": r.memory_before,
            "memory_after_bytes": r.memory_after,
            "memory_delta_bytes": r.memory_delta,
            "memory_delta_mb": r.memory_delta / (1024 * 1024),
            "leak_candidates_count": len(r.leak_candidates),
        }

    def reset(self) -> None:
        """Reset the profiler state, clearing all collected data."""
        self._snapshot_before = None
        self._snapshot_after = None
        self._last_result = None
        self._snapshots.clear()
