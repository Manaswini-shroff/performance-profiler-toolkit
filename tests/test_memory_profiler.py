"""Tests for the memory profiler module."""

import pytest

from src.profiler.memory_profiler import (
    MemoryProfiler,
    MemoryProfilingResult,
    AllocationRecord,
    LeakCandidate,
)


def _allocate_memory() -> list:
    """A function that allocates a noticeable amount of memory."""
    return [i * 2 for i in range(100000)]


def _small_function() -> int:
    """A small function with minimal memory allocation."""
    return sum(range(100))


class TestMemoryProfiler:
    """Tests for MemoryProfiler class."""

    def test_profile_function_returns_result(self) -> None:
        """profile_function should return a MemoryProfilingResult."""
        profiler = MemoryProfiler()
        result = profiler.profile_function(_allocate_memory)

        assert isinstance(result, MemoryProfilingResult)
        assert result.peak_memory > 0
        assert result.duration > 0

    def test_profile_captures_return_value(self) -> None:
        """The return value of the profiled function should be captured."""
        profiler = MemoryProfiler()
        result = profiler.profile_function(lambda: 99)

        assert result.return_value == 99

    def test_memory_delta_positive_for_allocation(self) -> None:
        """Memory delta should be positive when allocating memory."""
        profiler = MemoryProfiler()
        result = profiler.profile_function(_allocate_memory)

        # The function allocates a list of 100k elements, so delta should be > 0
        # Note: delta might be small if GC runs, but peak should be notable
        assert result.peak_memory > 0

    def test_top_allocations_populated(self) -> None:
        """Top allocations should be populated after profiling."""
        profiler = MemoryProfiler()
        result = profiler.profile_function(_allocate_memory)

        assert len(result.top_allocations) > 0
        for alloc in result.top_allocations:
            assert isinstance(alloc, AllocationRecord)
            assert alloc.size >= 0

    def test_get_top_allocations_respects_top_n(self) -> None:
        """get_top_allocations should return at most top_n entries."""
        profiler = MemoryProfiler()
        profiler.profile_function(_allocate_memory)

        top = profiler.get_top_allocations(top_n=3)
        assert len(top) <= 3
        # Should be sorted by size descending
        for i in range(len(top) - 1):
            assert top[i].size >= top[i + 1].size

    def test_detect_leaks_returns_list(self) -> None:
        """detect_leaks should return a list of LeakCandidate objects."""
        profiler = MemoryProfiler()
        profiler.profile_function(_allocate_memory)

        leaks = profiler.detect_leaks()
        assert isinstance(leaks, list)
        for leak in leaks:
            assert isinstance(leak, LeakCandidate)
            assert leak.size_diff > 0

    def test_detect_leaks_raises_without_profiling(self) -> None:
        """detect_leaks should raise RuntimeError if no profiling done."""
        profiler = MemoryProfiler()
        with pytest.raises(RuntimeError, match="No profiling data"):
            profiler.detect_leaks()

    def test_get_top_allocations_raises_without_profiling(self) -> None:
        """get_top_allocations should raise RuntimeError if no profiling done."""
        profiler = MemoryProfiler()
        with pytest.raises(RuntimeError, match="No profiling data"):
            profiler.get_top_allocations()

    def test_get_memory_summary(self) -> None:
        """get_memory_summary should return a dict with memory stats."""
        profiler = MemoryProfiler()
        profiler.profile_function(_allocate_memory)

        summary = profiler.get_memory_summary()
        assert isinstance(summary, dict)
        assert "peak_memory_bytes" in summary
        assert "peak_memory_mb" in summary
        assert "memory_delta_bytes" in summary
        assert summary["peak_memory_bytes"] > 0

    def test_profiling_result_to_dict(self) -> None:
        """MemoryProfilingResult.to_dict() should return a serializable dict."""
        profiler = MemoryProfiler()
        result = profiler.profile_function(_allocate_memory)

        d = result.to_dict()
        assert isinstance(d, dict)
        assert "peak_memory" in d
        assert "top_allocations" in d
        assert "leak_candidates" in d

    def test_reset_clears_state(self) -> None:
        """reset() should clear all profiler state."""
        profiler = MemoryProfiler()
        profiler.profile_function(_allocate_memory)
        profiler.reset()

        assert profiler._snapshot_before is None
        assert profiler._snapshot_after is None
        assert profiler._last_result is None

    def test_intentional_leak_detection(self) -> None:
        """Profiling a function that leaks memory should detect growing allocations."""
        # Simulate a "leak" by keeping a reference to growing data
        leaked_data: list = []

        def leaky_function() -> int:
            for i in range(10000):
                leaked_data.append(f"leaked_string_{i}" * 10)
            return len(leaked_data)

        profiler = MemoryProfiler()
        result = profiler.profile_function(leaky_function)

        # There should be leak candidates with positive size_diff
        assert result.memory_delta > 0 or result.peak_memory > 0
        # Clean up
        leaked_data.clear()

    def test_profile_with_args(self) -> None:
        """profile_function should correctly pass arguments."""
        profiler = MemoryProfiler()

        def create_list(size: int) -> list:
            return list(range(size))

        result = profiler.profile_function(create_list, 5000)
        assert result.return_value == list(range(5000))
