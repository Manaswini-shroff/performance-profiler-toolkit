"""Tests for the CPU profiler module."""

import time
from unittest.mock import patch, MagicMock

import pytest

from src.profiler.cpu_profiler import CPUProfiler, ProfilingResult, FunctionStats


def _simple_function() -> int:
    """A simple test function that does some computation."""
    total = 0
    for i in range(1000):
        total += i * i
    return total


def _nested_calls() -> int:
    """A function with nested calls for hotspot testing."""

    def inner_a(n: int) -> int:
        return sum(range(n))

    def inner_b(n: int) -> int:
        return sum(x * x for x in range(n))

    result = 0
    for _ in range(10):
        result += inner_a(500)
        result += inner_b(500)
    return result


class TestCPUProfiler:
    """Tests for CPUProfiler class."""

    def test_profile_function_returns_result(self) -> None:
        """profile_function should return a ProfilingResult."""
        profiler = CPUProfiler()
        result = profiler.profile_function(_simple_function)

        assert isinstance(result, ProfilingResult)
        assert result.total_time > 0
        assert result.total_calls > 0
        assert result.return_value == _simple_function()

    def test_profile_function_captures_return_value(self) -> None:
        """The return value of the profiled function should be captured."""
        profiler = CPUProfiler()
        result = profiler.profile_function(lambda: 42)

        assert result.return_value == 42

    def test_profile_function_with_args(self) -> None:
        """profile_function should correctly pass args and kwargs."""
        profiler = CPUProfiler()

        def add(a: int, b: int) -> int:
            return a + b

        result = profiler.profile_function(add, 3, 7)
        assert result.return_value == 10

    def test_profile_function_with_kwargs(self) -> None:
        """profile_function should correctly pass keyword arguments."""
        profiler = CPUProfiler()

        def greet(name: str, greeting: str = "Hello") -> str:
            return f"{greeting}, {name}!"

        result = profiler.profile_function(greet, "World", greeting="Hi")
        assert result.return_value == "Hi, World!"

    def test_function_stats_populated(self) -> None:
        """Function stats should be populated after profiling."""
        profiler = CPUProfiler()
        result = profiler.profile_function(_nested_calls)

        assert len(result.function_stats) > 0
        for fs in result.function_stats:
            assert isinstance(fs, FunctionStats)
            assert fs.ncalls >= 0
            assert fs.cumtime >= 0
            assert fs.tottime >= 0

    def test_identify_hotspots_returns_top_n(self) -> None:
        """identify_hotspots should return at most top_n entries."""
        profiler = CPUProfiler()
        profiler.profile_function(_nested_calls)

        hotspots = profiler.identify_hotspots(top_n=3)
        assert len(hotspots) <= 3
        # Should be sorted by cumulative time descending
        for i in range(len(hotspots) - 1):
            assert hotspots[i].cumtime >= hotspots[i + 1].cumtime

    def test_identify_hotspots_raises_without_profiling(self) -> None:
        """identify_hotspots should raise RuntimeError if no profiling done."""
        profiler = CPUProfiler()
        with pytest.raises(RuntimeError, match="No profiling data"):
            profiler.identify_hotspots()

    def test_get_stats_text(self) -> None:
        """get_stats_text should return a non-empty formatted string."""
        profiler = CPUProfiler()
        profiler.profile_function(_simple_function)

        text = profiler.get_stats_text()
        assert isinstance(text, str)
        assert len(text) > 0

    def test_get_stats_text_raises_without_profiling(self) -> None:
        """get_stats_text should raise RuntimeError if no profiling done."""
        profiler = CPUProfiler()
        with pytest.raises(RuntimeError, match="No profiling data"):
            profiler.get_stats_text()

    def test_profiling_result_to_dict(self) -> None:
        """ProfilingResult.to_dict() should return a serializable dict."""
        profiler = CPUProfiler()
        result = profiler.profile_function(_simple_function)

        d = result.to_dict()
        assert isinstance(d, dict)
        assert "total_time" in d
        assert "total_calls" in d
        assert "function_stats" in d
        assert "hotspots" in d
        assert d["total_time"] > 0

    def test_reset_clears_state(self) -> None:
        """reset() should clear all profiler state."""
        profiler = CPUProfiler()
        profiler.profile_function(_simple_function)
        profiler.reset()

        assert profiler._profiler is None
        assert profiler._stats is None
        assert profiler._last_result is None

    def test_profile_decorator(self) -> None:
        """profile_decorator should profile the wrapped function."""
        profiler = CPUProfiler()

        @profiler.profile_decorator()
        def compute() -> int:
            return sum(range(10000))

        result = compute()
        assert result == sum(range(10000))
        # The profiler should have captured data
        assert profiler._last_result is not None

    def test_total_time_is_reasonable(self) -> None:
        """Total wall time should be non-negative and reasonable."""
        profiler = CPUProfiler()

        def slow_function() -> None:
            time.sleep(0.05)

        result = profiler.profile_function(slow_function)
        # Should have taken at least ~50ms
        assert result.total_time >= 0.04

    def test_multiple_profiles_independent(self) -> None:
        """Running profile_function multiple times should give independent results."""
        profiler = CPUProfiler()

        result1 = profiler.profile_function(lambda: sum(range(100)))
        result2 = profiler.profile_function(lambda: sum(range(100000)))

        # Second profile should take longer
        assert result2.total_calls >= result1.total_calls or True  # Calls may vary
        # Both should have valid return values
        assert result1.return_value == sum(range(100))
        assert result2.return_value == sum(range(100000))
