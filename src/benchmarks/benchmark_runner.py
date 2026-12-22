"""Benchmark runner for executing callables with warm-up, iterations, and cooldown.

Provides the BenchmarkRunner class that runs a callable N times with M warm-up
runs, measuring wall time and CPU time for each iteration, and returning
comprehensive timing statistics.
"""

import gc
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional

from src.analyzer.statistical_analyzer import StatisticalAnalyzer


@dataclass
class BenchmarkResult:
    """Result container for a benchmark run.

    Attributes:
        name: Name/label of the benchmark.
        iterations: Number of measured iterations.
        warmup_iterations: Number of warm-up iterations (excluded from stats).
        wall_times: List of wall-clock times per iteration (seconds).
        cpu_times: List of CPU times per iteration (seconds).
        mean_time: Mean wall-clock time across iterations.
        median_time: Median wall-clock time.
        min_time: Minimum wall-clock time.
        max_time: Maximum wall-clock time.
        std_dev: Standard deviation of wall-clock times.
        p95_time: 95th percentile wall-clock time.
        p99_time: 99th percentile wall-clock time.
        total_wall_time: Total wall-clock time for all measured iterations.
        total_cpu_time: Total CPU time for all measured iterations.
        return_value: Return value of the last iteration.
        timestamp: Unix timestamp when the benchmark was run.
    """
    name: str = "benchmark"
    iterations: int = 0
    warmup_iterations: int = 0
    wall_times: List[float] = field(default_factory=list)
    cpu_times: List[float] = field(default_factory=list)
    mean_time: float = 0.0
    median_time: float = 0.0
    min_time: float = 0.0
    max_time: float = 0.0
    std_dev: float = 0.0
    p95_time: float = 0.0
    p99_time: float = 0.0
    total_wall_time: float = 0.0
    total_cpu_time: float = 0.0
    return_value: Any = None
    timestamp: float = field(default_factory=time.time)

    def to_dict(self) -> Dict[str, Any]:
        """Serialize the benchmark result to a dictionary."""
        return {
            "name": self.name,
            "iterations": self.iterations,
            "warmup_iterations": self.warmup_iterations,
            "mean_time": self.mean_time,
            "median_time": self.median_time,
            "min_time": self.min_time,
            "max_time": self.max_time,
            "std_dev": self.std_dev,
            "p95_time": self.p95_time,
            "p99_time": self.p99_time,
            "total_wall_time": self.total_wall_time,
            "total_cpu_time": self.total_cpu_time,
            "timestamp": self.timestamp,
        }


class BenchmarkRunner:
    """Benchmark runner with warm-up, iterations, cooldown, and setup/teardown.

    Runs a callable multiple times, discarding warm-up iterations, and
    collects per-iteration wall-clock and CPU timing data. Computes
    comprehensive statistics including mean, median, percentiles, and
    standard deviation.

    Example:
        >>> runner = BenchmarkRunner(iterations=100, warmup=10)
        >>> result = runner.run(my_function, name="my_benchmark")
        >>> print(f"Mean: {result.mean_time:.6f}s, P95: {result.p95_time:.6f}s")
    """

    def __init__(
        self,
        iterations: int = 100,
        warmup: int = 10,
        cooldown: float = 0.0,
        disable_gc: bool = True,
    ) -> None:
        """Initialize the BenchmarkRunner.

        Args:
            iterations: Number of measured iterations to run. Defaults to 100.
            warmup: Number of warm-up iterations (excluded from results).
                    Defaults to 10.
            cooldown: Time in seconds to sleep between iterations for thermal
                      throttling mitigation. Defaults to 0.0 (no cooldown).
            disable_gc: If True, disable garbage collection during iterations
                        for more consistent timings. Defaults to True.
        """
        self._iterations = max(iterations, 1)
        self._warmup = max(warmup, 0)
        self._cooldown = max(cooldown, 0.0)
        self._disable_gc = disable_gc

    @property
    def iterations(self) -> int:
        """Return the configured number of iterations."""
        return self._iterations

    @property
    def warmup(self) -> int:
        """Return the configured number of warm-up iterations."""
        return self._warmup

    def run(
        self,
        func: Callable,
        *args: Any,
        name: str = "benchmark",
        setup: Optional[Callable] = None,
        teardown: Optional[Callable] = None,
        **kwargs: Any,
    ) -> BenchmarkResult:
        """Run the benchmark and collect timing statistics.

        Executes warm-up iterations (discarded), then measured iterations,
        with optional setup/teardown around each iteration.

        Args:
            func: The callable to benchmark.
            *args: Positional arguments to pass to the callable.
            name: Label for this benchmark. Defaults to "benchmark".
            setup: Optional callable to run before each iteration.
            teardown: Optional callable to run after each iteration.
            **kwargs: Keyword arguments to pass to the callable.

        Returns:
            BenchmarkResult with all timing data and statistics.
        """
        # Run warm-up iterations
        for _ in range(self._warmup):
            if setup:
                setup()
            func(*args, **kwargs)
            if teardown:
                teardown()

        # Optionally disable GC for consistent measurements
        gc_was_enabled = gc.isenabled()
        if self._disable_gc:
            gc.disable()

        wall_times: List[float] = []
        cpu_times: List[float] = []
        return_value = None

        try:
            for _ in range(self._iterations):
                if setup:
                    setup()

                # Measure wall-clock and CPU time
                wall_start = time.perf_counter()
                cpu_start = time.process_time()

                return_value = func(*args, **kwargs)

                cpu_end = time.process_time()
                wall_end = time.perf_counter()

                wall_times.append(wall_end - wall_start)
                cpu_times.append(cpu_end - cpu_start)

                if teardown:
                    teardown()

                if self._cooldown > 0:
                    time.sleep(self._cooldown)
        finally:
            # Re-enable GC if it was enabled before
            if gc_was_enabled:
                gc.enable()

        # Compute statistics
        analyzer = StatisticalAnalyzer(wall_times)

        if wall_times:
            stats = analyzer.summary()
            mean_time = stats.mean
            median_time = stats.median
            min_time = stats.min_val
            max_time = stats.max_val
            std_dev = stats.std_dev
            p95_time = stats.p95
            p99_time = stats.p99
        else:
            mean_time = 0.0
            median_time = 0.0
            min_time = 0.0
            max_time = 0.0
            std_dev = 0.0
            p95_time = 0.0
            p99_time = 0.0

        return BenchmarkResult(
            name=name,
            iterations=self._iterations,
            warmup_iterations=self._warmup,
            wall_times=wall_times,
            cpu_times=cpu_times,
            mean_time=mean_time,
            median_time=median_time,
            min_time=min_time,
            max_time=max_time,
            std_dev=std_dev,
            p95_time=p95_time,
            p99_time=p99_time,
            total_wall_time=sum(wall_times),
            total_cpu_time=sum(cpu_times),
            return_value=return_value,
            timestamp=time.time(),
        )

    def run_multiple(
        self,
        benchmarks: Dict[str, Callable],
        *args: Any,
        **kwargs: Any,
    ) -> Dict[str, BenchmarkResult]:
        """Run multiple benchmarks and return results keyed by name.

        Args:
            benchmarks: Dictionary mapping benchmark names to callables.
            *args: Positional arguments passed to each benchmark callable.
            **kwargs: Keyword arguments passed to each benchmark callable.

        Returns:
            Dictionary mapping benchmark names to their BenchmarkResult.
        """
        results: Dict[str, BenchmarkResult] = {}
        for name, func in benchmarks.items():
            results[name] = self.run(func, *args, name=name, **kwargs)
        return results
