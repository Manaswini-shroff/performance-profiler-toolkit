"""Process-level profiling module using psutil for per-PID resource monitoring.

Provides the ProcessProfiler class for profiling a specific process by PID,
collecting CPU percent, memory info (RSS, VMS, private), thread count,
handle count, and open files. Supports time-series sampling and resource
spike detection.
"""

import time
import statistics
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

import psutil


@dataclass
class ProcessSnapshot:
    """A single point-in-time snapshot of process resource usage.

    Attributes:
        timestamp: Unix timestamp of this snapshot.
        cpu_percent: CPU usage as a percentage (0-100 per core).
        rss: Resident Set Size in bytes (physical memory used).
        vms: Virtual Memory Size in bytes.
        private: Private bytes (platform-dependent, may equal RSS on some OS).
        num_threads: Number of active threads in the process.
        num_handles: Number of OS handles held (Windows-specific, 0 on other OS).
        open_files_count: Number of open file descriptors/handles.
        status: Process status string (running, sleeping, etc.).
    """
    timestamp: float = 0.0
    cpu_percent: float = 0.0
    rss: int = 0
    vms: int = 0
    private: int = 0
    num_threads: int = 0
    num_handles: int = 0
    open_files_count: int = 0
    status: str = ""


@dataclass
class ResourceSpike:
    """A detected spike in resource usage.

    Attributes:
        metric: Name of the metric that spiked (e.g., 'cpu_percent', 'rss').
        timestamp: Unix timestamp when the spike was detected.
        value: Value of the metric at the spike.
        previous_value: Value of the metric just before the spike.
        change_percent: Percentage change from previous to current value.
    """
    metric: str
    timestamp: float
    value: float
    previous_value: float
    change_percent: float


@dataclass
class ProcessProfilingResult:
    """Result container for a process profiling session.

    Attributes:
        pid: Process ID that was profiled.
        name: Process name.
        snapshots: Time-series list of ProcessSnapshot objects.
        avg_cpu_percent: Average CPU usage over the sampling period.
        max_cpu_percent: Maximum CPU usage observed.
        avg_rss: Average RSS in bytes over the sampling period.
        max_rss: Maximum RSS observed in bytes.
        spikes: Detected resource spikes during sampling.
        duration: Total sampling duration in seconds.
        timestamp: Unix timestamp when profiling started.
    """
    pid: int = 0
    name: str = ""
    snapshots: List[ProcessSnapshot] = field(default_factory=list)
    avg_cpu_percent: float = 0.0
    max_cpu_percent: float = 0.0
    avg_rss: int = 0
    max_rss: int = 0
    spikes: List[ResourceSpike] = field(default_factory=list)
    duration: float = 0.0
    timestamp: float = field(default_factory=time.time)

    def to_dict(self) -> Dict[str, Any]:
        """Serialize the process profiling result to a dictionary."""
        return {
            "pid": self.pid,
            "name": self.name,
            "avg_cpu_percent": self.avg_cpu_percent,
            "max_cpu_percent": self.max_cpu_percent,
            "avg_rss": self.avg_rss,
            "max_rss": self.max_rss,
            "duration": self.duration,
            "timestamp": self.timestamp,
            "snapshot_count": len(self.snapshots),
            "spikes": [
                {
                    "metric": s.metric,
                    "timestamp": s.timestamp,
                    "value": s.value,
                    "previous_value": s.previous_value,
                    "change_percent": s.change_percent,
                }
                for s in self.spikes
            ],
            "snapshots": [
                {
                    "timestamp": snap.timestamp,
                    "cpu_percent": snap.cpu_percent,
                    "rss": snap.rss,
                    "vms": snap.vms,
                    "num_threads": snap.num_threads,
                    "num_handles": snap.num_handles,
                }
                for snap in self.snapshots
            ],
        }


class ProcessProfiler:
    """Process-level profiler using psutil for per-PID resource monitoring.

    Profiles a specific process by PID, sampling CPU, memory, threads,
    handles, and open files at regular intervals. Supports time-series
    data collection and automatic spike detection.

    Example:
        >>> profiler = ProcessProfiler(pid=1234)
        >>> result = profiler.profile(duration=10.0, interval=0.5)
        >>> spikes = profiler.detect_resource_spikes()
    """

    def __init__(self, pid: Optional[int] = None) -> None:
        """Initialize the ProcessProfiler.

        Args:
            pid: Process ID to profile. If None, uses the current process.
        """
        self._pid = pid if pid is not None else psutil.Process().pid
        self._last_result: Optional[ProcessProfilingResult] = None

    @property
    def pid(self) -> int:
        """Return the PID being profiled."""
        return self._pid

    def _take_snapshot(self, proc: psutil.Process) -> ProcessSnapshot:
        """Take a single resource usage snapshot of the process.

        Args:
            proc: The psutil.Process object to sample.

        Returns:
            ProcessSnapshot with current resource usage data.
        """
        cpu = proc.cpu_percent(interval=0)
        mem = proc.memory_info()

        try:
            num_threads = proc.num_threads()
        except (psutil.AccessDenied, AttributeError):
            num_threads = 0

        # num_handles is Windows-specific
        try:
            num_handles = proc.num_handles()
        except (psutil.AccessDenied, AttributeError):
            num_handles = 0

        try:
            open_files = proc.open_files()
            open_files_count = len(open_files)
        except (psutil.AccessDenied, AttributeError):
            open_files_count = 0

        try:
            status = proc.status()
        except (psutil.AccessDenied, AttributeError):
            status = "unknown"

        # Private bytes: use USS if available, fall back to RSS
        try:
            full_mem = proc.memory_full_info()
            private = getattr(full_mem, "uss", mem.rss)
        except (psutil.AccessDenied, AttributeError):
            private = mem.rss

        return ProcessSnapshot(
            timestamp=time.time(),
            cpu_percent=cpu,
            rss=mem.rss,
            vms=mem.vms,
            private=private,
            num_threads=num_threads,
            num_handles=num_handles,
            open_files_count=open_files_count,
            status=status,
        )

    def profile(
        self, duration: float = 10.0, interval: float = 0.5
    ) -> ProcessProfilingResult:
        """Profile the process over a given duration, sampling at regular intervals.

        Args:
            duration: Total time in seconds to profile. Defaults to 10.0.
            interval: Time in seconds between samples. Defaults to 0.5.

        Returns:
            ProcessProfilingResult with time-series snapshots and aggregated stats.

        Raises:
            psutil.NoSuchProcess: If the process no longer exists.
        """
        proc = psutil.Process(self._pid)

        # Prime the cpu_percent measurement (first call always returns 0)
        proc.cpu_percent(interval=0)

        snapshots: List[ProcessSnapshot] = []
        start_time = time.time()
        end_time = start_time + duration

        while time.time() < end_time:
            try:
                snapshot = self._take_snapshot(proc)
                snapshots.append(snapshot)
            except psutil.NoSuchProcess:
                break
            time.sleep(interval)

        actual_duration = time.time() - start_time

        # Compute aggregated statistics
        if snapshots:
            cpu_values = [s.cpu_percent for s in snapshots]
            rss_values = [s.rss for s in snapshots]
            avg_cpu = statistics.mean(cpu_values)
            max_cpu = max(cpu_values)
            avg_rss = int(statistics.mean(rss_values))
            max_rss = max(rss_values)
        else:
            avg_cpu = 0.0
            max_cpu = 0.0
            avg_rss = 0
            max_rss = 0

        # Detect resource spikes
        spikes = self._find_spikes(snapshots)

        result = ProcessProfilingResult(
            pid=self._pid,
            name=proc.name(),
            snapshots=snapshots,
            avg_cpu_percent=avg_cpu,
            max_cpu_percent=max_cpu,
            avg_rss=avg_rss,
            max_rss=max_rss,
            spikes=spikes,
            duration=actual_duration,
            timestamp=start_time,
        )

        self._last_result = result
        return result

    def _find_spikes(
        self,
        snapshots: List[ProcessSnapshot],
        cpu_threshold: float = 50.0,
        mem_threshold: float = 50.0,
    ) -> List[ResourceSpike]:
        """Find sudden jumps in CPU or memory usage between consecutive samples.

        A spike is detected when a metric increases by more than the given
        threshold percentage between two consecutive samples.

        Args:
            snapshots: List of time-series snapshots to analyze.
            cpu_threshold: Percentage change threshold for CPU spikes.
            mem_threshold: Percentage change threshold for memory (RSS) spikes.

        Returns:
            List of ResourceSpike objects for detected spikes.
        """
        spikes: List[ResourceSpike] = []

        for i in range(1, len(snapshots)):
            prev = snapshots[i - 1]
            curr = snapshots[i]

            # CPU spike detection
            if prev.cpu_percent > 0:
                cpu_change = (
                    (curr.cpu_percent - prev.cpu_percent) / prev.cpu_percent
                ) * 100
                if abs(cpu_change) > cpu_threshold:
                    spikes.append(
                        ResourceSpike(
                            metric="cpu_percent",
                            timestamp=curr.timestamp,
                            value=curr.cpu_percent,
                            previous_value=prev.cpu_percent,
                            change_percent=cpu_change,
                        )
                    )

            # Memory spike detection
            if prev.rss > 0:
                mem_change = ((curr.rss - prev.rss) / prev.rss) * 100
                if abs(mem_change) > mem_threshold:
                    spikes.append(
                        ResourceSpike(
                            metric="rss",
                            timestamp=curr.timestamp,
                            value=float(curr.rss),
                            previous_value=float(prev.rss),
                            change_percent=mem_change,
                        )
                    )

        return spikes

    def detect_resource_spikes(
        self,
        cpu_threshold: float = 50.0,
        mem_threshold: float = 50.0,
    ) -> List[ResourceSpike]:
        """Detect resource spikes from the last profiling session.

        Args:
            cpu_threshold: Percentage change threshold for CPU spikes.
            mem_threshold: Percentage change threshold for memory spikes.

        Returns:
            List of ResourceSpike objects.

        Raises:
            RuntimeError: If no profiling session has been run yet.
        """
        if self._last_result is None:
            raise RuntimeError(
                "No profiling data available. Run profile() first."
            )
        return self._find_spikes(
            self._last_result.snapshots, cpu_threshold, mem_threshold
        )

    def reset(self) -> None:
        """Reset the profiler state, clearing all collected data."""
        self._last_result = None
