"""CPU profiling module using cProfile for function-level timing and hotspot detection.

Provides the CPUProfiler class that wraps Python's cProfile module to collect
function call counts, cumulative time, and per-call time. Supports hotspot
identification to find the most time-consuming functions in a codebase.
"""

import cProfile
import pstats
import io
import time
import functools
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Tuple


@dataclass
class FunctionStats:
    """Statistics for a single profiled function.

    Attributes:
        name: Fully qualified function name (module:lineno(function)).
        ncalls: Number of times the function was called.
        tottime: Total time spent in the function (excluding sub-calls).
        percall_tottime: Total time per call (tottime / ncalls).
        cumtime: Cumulative time spent in the function (including sub-calls).
        percall_cumtime: Cumulative time per call (cumtime / ncalls).
        filename: Source file where the function is defined.
        lineno: Line number of the function definition.
    """
    name: str
    ncalls: int
    tottime: float
    percall_tottime: float
    cumtime: float
    percall_cumtime: float
    filename: str = ""
    lineno: int = 0


@dataclass
class ProfilingResult:
    """Result container for a CPU profiling session.

    Attributes:
        function_stats: List of per-function statistics collected.
        total_time: Wall-clock time for the entire profiling session.
        total_calls: Total number of function calls recorded.
        primitive_calls: Number of non-recursive (primitive) function calls.
        return_value: The return value of the profiled function.
        hotspots: Top functions ranked by cumulative time.
        timestamp: Unix timestamp when profiling was performed.
    """
    function_stats: List[FunctionStats] = field(default_factory=list)
    total_time: float = 0.0
    total_calls: int = 0
    primitive_calls: int = 0
    return_value: Any = None
    hotspots: List[FunctionStats] = field(default_factory=list)
    timestamp: float = field(default_factory=time.time)

    def to_dict(self) -> Dict[str, Any]:
        """Serialize the profiling result to a dictionary."""
        return {
            "total_time": self.total_time,
            "total_calls": self.total_calls,
            "primitive_calls": self.primitive_calls,
            "timestamp": self.timestamp,
            "function_stats": [
                {
                    "name": fs.name,
                    "ncalls": fs.ncalls,
                    "tottime": fs.tottime,
                    "percall_tottime": fs.percall_tottime,
                    "cumtime": fs.cumtime,
                    "percall_cumtime": fs.percall_cumtime,
                    "filename": fs.filename,
                    "lineno": fs.lineno,
                }
                for fs in self.function_stats
            ],
            "hotspots": [
                {
                    "name": hs.name,
                    "ncalls": hs.ncalls,
                    "tottime": hs.tottime,
                    "cumtime": hs.cumtime,
                }
                for hs in self.hotspots
            ],
        }


class CPUProfiler:
    """CPU profiler using cProfile for function-level timing and hotspot detection.

    This profiler wraps Python's built-in cProfile module to collect detailed
    function call statistics including call counts, cumulative time, and
    per-call time. It can profile individual functions or be used as a
    decorator.

    Example:
        >>> profiler = CPUProfiler()
        >>> result = profiler.profile_function(my_function, arg1, arg2)
        >>> hotspots = profiler.identify_hotspots(top_n=5)
    """

    def __init__(self) -> None:
        """Initialize the CPUProfiler with an empty profiler instance."""
        self._profiler: Optional[cProfile.Profile] = None
        self._stats: Optional[pstats.Stats] = None
        self._last_result: Optional[ProfilingResult] = None

    def profile_function(
        self, func: Callable, *args: Any, **kwargs: Any
    ) -> ProfilingResult:
        """Profile a callable and return structured profiling results.

        Runs the given function under cProfile, collects all function-level
        statistics, and identifies hotspots by cumulative time.

        Args:
            func: The callable to profile.
            *args: Positional arguments to pass to the callable.
            **kwargs: Keyword arguments to pass to the callable.

        Returns:
            ProfilingResult containing function stats, timing data, and hotspots.
        """
        self._profiler = cProfile.Profile()

        wall_start = time.perf_counter()
        self._profiler.enable()
        return_value = func(*args, **kwargs)
        self._profiler.disable()
        wall_end = time.perf_counter()

        total_wall_time = wall_end - wall_start

        # Capture stats into a stream to parse them
        stream = io.StringIO()
        self._stats = pstats.Stats(self._profiler, stream=stream)
        self._stats.sort_stats("cumulative")

        # Extract raw stats from pstats
        function_stats_list: List[FunctionStats] = []
        raw_stats = self._stats.stats  # dict keyed by (filename, lineno, funcname)

        total_calls = 0
        primitive_calls = 0

        for (filename, lineno, funcname), (
            cc,
            nc,
            tt,
            ct,
            _callers,
        ) in raw_stats.items():
            func_name = f"{filename}:{lineno}({funcname})"
            percall_tt = tt / nc if nc > 0 else 0.0
            percall_ct = ct / cc if cc > 0 else 0.0

            fs = FunctionStats(
                name=func_name,
                ncalls=nc,
                tottime=tt,
                percall_tottime=percall_tt,
                cumtime=ct,
                percall_cumtime=percall_ct,
                filename=filename,
                lineno=lineno,
            )
            function_stats_list.append(fs)
            total_calls += nc
            primitive_calls += cc

        # Sort by cumulative time descending for hotspot identification
        function_stats_list.sort(key=lambda s: s.cumtime, reverse=True)

        result = ProfilingResult(
            function_stats=function_stats_list,
            total_time=total_wall_time,
            total_calls=total_calls,
            primitive_calls=primitive_calls,
            return_value=return_value,
            hotspots=function_stats_list[:10],
            timestamp=time.time(),
        )

        self._last_result = result
        return result

    def identify_hotspots(self, top_n: int = 10) -> List[FunctionStats]:
        """Return the top N functions by cumulative time from the last profile run.

        Args:
            top_n: Number of top functions to return. Defaults to 10.

        Returns:
            List of FunctionStats for the most time-consuming functions.

        Raises:
            RuntimeError: If no profiling session has been run yet.
        """
        if self._last_result is None:
            raise RuntimeError(
                "No profiling data available. Run profile_function() first."
            )

        sorted_stats = sorted(
            self._last_result.function_stats,
            key=lambda s: s.cumtime,
            reverse=True,
        )
        hotspots = sorted_stats[:top_n]
        self._last_result.hotspots = hotspots
        return hotspots

    def get_stats_text(self, sort_by: str = "cumulative") -> str:
        """Return a formatted text representation of profiling statistics.

        Args:
            sort_by: Sort key for stats. Options: 'cumulative', 'time',
                     'calls', 'name'. Defaults to 'cumulative'.

        Returns:
            Formatted string of profiling statistics.

        Raises:
            RuntimeError: If no profiling session has been run yet.
        """
        if self._stats is None:
            raise RuntimeError(
                "No profiling data available. Run profile_function() first."
            )

        stream = io.StringIO()
        stats = pstats.Stats(self._profiler, stream=stream)
        stats.sort_stats(sort_by)
        stats.print_stats()
        return stream.getvalue()

    def profile_decorator(self) -> Callable:
        """Return a decorator that profiles the wrapped function.

        Returns:
            A decorator function that profiles calls and stores results.

        Example:
            >>> profiler = CPUProfiler()
            >>> @profiler.profile_decorator()
            ... def compute():
            ...     return sum(range(1000000))
            >>> result = compute()
        """

        def decorator(func: Callable) -> Callable:
            @functools.wraps(func)
            def wrapper(*args: Any, **kwargs: Any) -> Any:
                result = self.profile_function(func, *args, **kwargs)
                return result.return_value

            wrapper._profiling_result = None  # type: ignore[attr-defined]

            @functools.wraps(func)
            def profiled_wrapper(*args: Any, **kwargs: Any) -> Any:
                result = self.profile_function(func, *args, **kwargs)
                profiled_wrapper._profiling_result = result  # type: ignore[attr-defined]
                return result.return_value

            profiled_wrapper._profiling_result = None  # type: ignore[attr-defined]
            return profiled_wrapper

        return decorator

    def reset(self) -> None:
        """Reset the profiler state, clearing all collected data."""
        self._profiler = None
        self._stats = None
        self._last_result = None
