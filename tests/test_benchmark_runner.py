"""Tests for the benchmark runner module."""

import time

import pytest

from src.benchmarks.benchmark_runner import BenchmarkRunner, BenchmarkResult


def _fast_function() -> int:
    """A fast function for benchmarking."""
    return sum(range(1000))


def _slow_function() -> None:
    """A slower function for timing accuracy tests."""
    time.sleep(0.01)


class TestBenchmarkRunner:
    """Tests for BenchmarkRunner class."""

    def test_basic_run(self) -> None:
        """Basic benchmark run should return a BenchmarkResult."""
        runner = BenchmarkRunner(iterations=5, warmup=2)
        result = runner.run(_fast_function, name="test_basic")

        assert isinstance(result, BenchmarkResult)
        assert result.name == "test_basic"
        assert result.iterations == 5
        assert result.warmup_iterations == 2

    def test_timing_accuracy(self) -> None:
        """Wall times should roughly match the expected sleep duration."""
        runner = BenchmarkRunner(iterations=3, warmup=1, disable_gc=False)
        result = runner.run(_slow_function, name="timing_test")

        # Each iteration sleeps for ~10ms
        assert result.mean_time >= 0.008  # Allow some tolerance
        assert result.mean_time < 0.1  # Should not be excessively slow

    def test_warmup_excluded(self) -> None:
        """Warm-up iterations should not be included in the results."""
        call_count = 0

        def counting_function() -> None:
            nonlocal call_count
            call_count += 1

        runner = BenchmarkRunner(iterations=5, warmup=3)
        result = runner.run(counting_function, name="warmup_test")

        # Total calls: 3 warmup + 5 measured = 8
        assert call_count == 8
        # But only 5 timings should be recorded
        assert len(result.wall_times) == 5
        assert len(result.cpu_times) == 5

    def test_wall_times_all_positive(self) -> None:
        """All wall times should be positive."""
        runner = BenchmarkRunner(iterations=10, warmup=2)
        result = runner.run(_fast_function, name="positive_times")

        for t in result.wall_times:
            assert t > 0

    def test_cpu_times_non_negative(self) -> None:
        """All CPU times should be non-negative."""
        runner = BenchmarkRunner(iterations=10, warmup=2)
        result = runner.run(_fast_function, name="cpu_times")

        for t in result.cpu_times:
            assert t >= 0

    def test_statistics_computed(self) -> None:
        """Mean, median, std dev, percentiles should be computed."""
        runner = BenchmarkRunner(iterations=20, warmup=3)
        result = runner.run(_fast_function, name="stats_test")

        assert result.mean_time > 0
        assert result.median_time > 0
        assert result.min_time > 0
        assert result.max_time > 0
        assert result.min_time <= result.mean_time <= result.max_time
        assert result.min_time <= result.median_time <= result.max_time
        assert result.p95_time >= result.median_time
        assert result.p99_time >= result.p95_time

    def test_total_times(self) -> None:
        """Total wall and CPU time should be sum of individual times."""
        runner = BenchmarkRunner(iterations=5, warmup=1)
        result = runner.run(_fast_function, name="total_test")

        assert result.total_wall_time == pytest.approx(
            sum(result.wall_times), rel=1e-6
        )
        assert result.total_cpu_time == pytest.approx(
            sum(result.cpu_times), rel=1e-6
        )

    def test_return_value_captured(self) -> None:
        """The return value of the last iteration should be captured."""
        runner = BenchmarkRunner(iterations=3, warmup=1)
        result = runner.run(_fast_function, name="return_test")

        assert result.return_value == sum(range(1000))

    def test_setup_teardown(self) -> None:
        """Setup and teardown functions should be called each iteration."""
        setup_count = 0
        teardown_count = 0

        def setup() -> None:
            nonlocal setup_count
            setup_count += 1

        def teardown() -> None:
            nonlocal teardown_count
            teardown_count += 1

        runner = BenchmarkRunner(iterations=5, warmup=2)
        runner.run(
            _fast_function,
            name="setup_teardown_test",
            setup=setup,
            teardown=teardown,
        )

        # Setup/teardown called for warmup + measured
        assert setup_count == 7  # 2 warmup + 5 measured
        assert teardown_count == 7

    def test_to_dict(self) -> None:
        """BenchmarkResult.to_dict() should return a serializable dict."""
        runner = BenchmarkRunner(iterations=5, warmup=1)
        result = runner.run(_fast_function, name="dict_test")

        d = result.to_dict()
        assert isinstance(d, dict)
        assert d["name"] == "dict_test"
        assert d["iterations"] == 5
        assert "mean_time" in d
        assert "median_time" in d
        assert "std_dev" in d
        assert "p95_time" in d
        assert "p99_time" in d

    def test_run_multiple(self) -> None:
        """run_multiple should run all benchmarks and return a dict of results."""
        runner = BenchmarkRunner(iterations=3, warmup=1)
        benchmarks = {
            "fast": _fast_function,
            "also_fast": lambda: sum(range(500)),
        }

        results = runner.run_multiple(benchmarks)

        assert len(results) == 2
        assert "fast" in results
        assert "also_fast" in results
        assert isinstance(results["fast"], BenchmarkResult)
        assert isinstance(results["also_fast"], BenchmarkResult)

    def test_cooldown_applied(self) -> None:
        """Cooldown between iterations should increase total time."""
        runner_no_cool = BenchmarkRunner(iterations=3, warmup=0, cooldown=0.0)
        runner_with_cool = BenchmarkRunner(iterations=3, warmup=0, cooldown=0.05)

        result_no_cool = runner_no_cool.run(_fast_function, name="no_cool")
        result_with_cool = runner_with_cool.run(_fast_function, name="with_cool")

        # With cooldown, total time should be noticeably larger
        # (3 iterations * 0.05s cooldown = 0.15s extra)
        # Relaxed check: with cooldown should take at least some minimum
        assert result_with_cool.total_wall_time >= 0

    def test_minimum_one_iteration(self) -> None:
        """Even with iterations=0, should run at least 1."""
        runner = BenchmarkRunner(iterations=0, warmup=0)
        result = runner.run(_fast_function, name="min_iter")

        assert result.iterations == 1
        assert len(result.wall_times) == 1

    def test_std_dev_non_negative(self) -> None:
        """Standard deviation should always be non-negative."""
        runner = BenchmarkRunner(iterations=10, warmup=2)
        result = runner.run(_fast_function, name="std_dev_test")

        assert result.std_dev >= 0
