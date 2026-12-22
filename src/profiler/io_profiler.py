"""I/O profiling module using psutil for disk and network I/O per process.

Provides the IOProfiler class for tracking per-process disk I/O
(read_bytes, write_bytes, read_count, write_count), network I/O
(bytes_sent, bytes_recv), and calculating I/O rates over the
profiling duration.
"""

import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

import psutil


@dataclass
class DiskIOStats:
    """Disk I/O statistics for a process or the system.

    Attributes:
        read_bytes: Total bytes read from disk.
        write_bytes: Total bytes written to disk.
        read_count: Number of read operations.
        write_count: Number of write operations.
        read_rate: Read throughput in bytes per second.
        write_rate: Write throughput in bytes per second.
    """
    read_bytes: int = 0
    write_bytes: int = 0
    read_count: int = 0
    write_count: int = 0
    read_rate: float = 0.0
    write_rate: float = 0.0


@dataclass
class NetworkIOStats:
    """Network I/O statistics.

    Attributes:
        bytes_sent: Total bytes sent over the network.
        bytes_recv: Total bytes received from the network.
        packets_sent: Total packets sent.
        packets_recv: Total packets received.
        send_rate: Send throughput in bytes per second.
        recv_rate: Receive throughput in bytes per second.
    """
    bytes_sent: int = 0
    bytes_recv: int = 0
    packets_sent: int = 0
    packets_recv: int = 0
    send_rate: float = 0.0
    recv_rate: float = 0.0


@dataclass
class ProcessIOInfo:
    """I/O statistics for a specific process.

    Attributes:
        pid: Process ID.
        name: Process name.
        disk_io: Disk I/O statistics for this process.
        total_io_bytes: Combined read + write bytes.
    """
    pid: int = 0
    name: str = ""
    disk_io: DiskIOStats = field(default_factory=DiskIOStats)
    total_io_bytes: int = 0


@dataclass
class IOProfilingResult:
    """Result container for an I/O profiling session.

    Attributes:
        system_disk_io: System-wide disk I/O statistics.
        system_network_io: System-wide network I/O statistics.
        per_process_io: Per-process I/O statistics list.
        io_heavy_processes: Processes with the highest I/O activity.
        duration: Duration of the profiling session in seconds.
        timestamp: Unix timestamp when profiling was performed.
    """
    system_disk_io: DiskIOStats = field(default_factory=DiskIOStats)
    system_network_io: NetworkIOStats = field(default_factory=NetworkIOStats)
    per_process_io: List[ProcessIOInfo] = field(default_factory=list)
    io_heavy_processes: List[ProcessIOInfo] = field(default_factory=list)
    duration: float = 0.0
    timestamp: float = field(default_factory=time.time)

    def to_dict(self) -> Dict[str, Any]:
        """Serialize the I/O profiling result to a dictionary."""
        return {
            "duration": self.duration,
            "timestamp": self.timestamp,
            "system_disk_io": {
                "read_bytes": self.system_disk_io.read_bytes,
                "write_bytes": self.system_disk_io.write_bytes,
                "read_count": self.system_disk_io.read_count,
                "write_count": self.system_disk_io.write_count,
                "read_rate": self.system_disk_io.read_rate,
                "write_rate": self.system_disk_io.write_rate,
            },
            "system_network_io": {
                "bytes_sent": self.system_network_io.bytes_sent,
                "bytes_recv": self.system_network_io.bytes_recv,
                "packets_sent": self.system_network_io.packets_sent,
                "packets_recv": self.system_network_io.packets_recv,
                "send_rate": self.system_network_io.send_rate,
                "recv_rate": self.system_network_io.recv_rate,
            },
            "per_process_io": [
                {
                    "pid": p.pid,
                    "name": p.name,
                    "read_bytes": p.disk_io.read_bytes,
                    "write_bytes": p.disk_io.write_bytes,
                    "total_io_bytes": p.total_io_bytes,
                }
                for p in self.per_process_io
            ],
            "io_heavy_processes": [
                {
                    "pid": p.pid,
                    "name": p.name,
                    "total_io_bytes": p.total_io_bytes,
                }
                for p in self.io_heavy_processes
            ],
        }


class IOProfiler:
    """I/O profiler using psutil for disk and network I/O monitoring.

    Monitors system-wide and per-process disk and network I/O counters,
    calculates throughput rates, and identifies processes with the heaviest
    I/O activity.

    Example:
        >>> profiler = IOProfiler()
        >>> result = profiler.profile(duration=5.0)
        >>> heavy = profiler.identify_io_heavy_processes(top_n=5)
    """

    def __init__(self) -> None:
        """Initialize the IOProfiler."""
        self._last_result: Optional[IOProfilingResult] = None

    def profile(self, duration: float = 5.0) -> IOProfilingResult:
        """Profile system I/O activity over a given duration.

        Takes disk and network I/O counter snapshots at the start and end
        of the duration, computes deltas and rates, and collects per-process
        I/O data.

        Args:
            duration: Time in seconds to monitor I/O activity. Defaults to 5.0.

        Returns:
            IOProfilingResult with system and per-process I/O statistics.
        """
        # Capture initial system-level counters
        disk_start = psutil.disk_io_counters()
        net_start = psutil.net_io_counters()

        # Capture initial per-process I/O counters
        proc_io_start: Dict[int, Dict[str, Any]] = {}
        for proc in psutil.process_iter(["pid", "name"]):
            try:
                io_counters = proc.io_counters()
                proc_io_start[proc.pid] = {
                    "name": proc.info["name"],
                    "read_bytes": io_counters.read_bytes,
                    "write_bytes": io_counters.write_bytes,
                    "read_count": io_counters.read_count,
                    "write_count": io_counters.write_count,
                }
            except (psutil.NoSuchProcess, psutil.AccessDenied, AttributeError):
                continue

        # Wait for the specified duration
        time.sleep(duration)

        # Capture final system-level counters
        disk_end = psutil.disk_io_counters()
        net_end = psutil.net_io_counters()

        # Calculate system disk I/O deltas and rates
        disk_read_delta = disk_end.read_bytes - disk_start.read_bytes
        disk_write_delta = disk_end.write_bytes - disk_start.write_bytes
        disk_read_count = disk_end.read_count - disk_start.read_count
        disk_write_count = disk_end.write_count - disk_start.write_count

        system_disk = DiskIOStats(
            read_bytes=disk_read_delta,
            write_bytes=disk_write_delta,
            read_count=disk_read_count,
            write_count=disk_write_count,
            read_rate=disk_read_delta / duration if duration > 0 else 0.0,
            write_rate=disk_write_delta / duration if duration > 0 else 0.0,
        )

        # Calculate system network I/O deltas and rates
        net_sent_delta = net_end.bytes_sent - net_start.bytes_sent
        net_recv_delta = net_end.bytes_recv - net_start.bytes_recv
        packets_sent_delta = net_end.packets_sent - net_start.packets_sent
        packets_recv_delta = net_end.packets_recv - net_start.packets_recv

        system_net = NetworkIOStats(
            bytes_sent=net_sent_delta,
            bytes_recv=net_recv_delta,
            packets_sent=packets_sent_delta,
            packets_recv=packets_recv_delta,
            send_rate=net_sent_delta / duration if duration > 0 else 0.0,
            recv_rate=net_recv_delta / duration if duration > 0 else 0.0,
        )

        # Calculate per-process I/O deltas
        per_process_io: List[ProcessIOInfo] = []
        for proc in psutil.process_iter(["pid", "name"]):
            try:
                if proc.pid not in proc_io_start:
                    continue
                io_counters = proc.io_counters()
                start = proc_io_start[proc.pid]

                read_delta = io_counters.read_bytes - start["read_bytes"]
                write_delta = io_counters.write_bytes - start["write_bytes"]
                read_count = io_counters.read_count - start["read_count"]
                write_count = io_counters.write_count - start["write_count"]

                proc_disk = DiskIOStats(
                    read_bytes=read_delta,
                    write_bytes=write_delta,
                    read_count=read_count,
                    write_count=write_count,
                    read_rate=read_delta / duration if duration > 0 else 0.0,
                    write_rate=write_delta / duration if duration > 0 else 0.0,
                )

                per_process_io.append(
                    ProcessIOInfo(
                        pid=proc.pid,
                        name=proc.info["name"],
                        disk_io=proc_disk,
                        total_io_bytes=read_delta + write_delta,
                    )
                )
            except (psutil.NoSuchProcess, psutil.AccessDenied, AttributeError):
                continue

        # Sort by total I/O descending
        per_process_io.sort(key=lambda p: p.total_io_bytes, reverse=True)

        result = IOProfilingResult(
            system_disk_io=system_disk,
            system_network_io=system_net,
            per_process_io=per_process_io,
            io_heavy_processes=per_process_io[:5],
            duration=duration,
            timestamp=time.time(),
        )

        self._last_result = result
        return result

    def identify_io_heavy_processes(
        self, top_n: int = 5
    ) -> List[ProcessIOInfo]:
        """Return the top N processes by total I/O bytes from the last session.

        Args:
            top_n: Number of top I/O-heavy processes to return. Defaults to 5.

        Returns:
            List of ProcessIOInfo for the heaviest I/O processes.

        Raises:
            RuntimeError: If no profiling session has been run yet.
        """
        if self._last_result is None:
            raise RuntimeError(
                "No profiling data available. Run profile() first."
            )

        sorted_procs = sorted(
            self._last_result.per_process_io,
            key=lambda p: p.total_io_bytes,
            reverse=True,
        )
        top = sorted_procs[:top_n]
        self._last_result.io_heavy_processes = top
        return top

    def profile_process_io(
        self, pid: int, duration: float = 5.0
    ) -> ProcessIOInfo:
        """Profile I/O for a specific process by PID.

        Args:
            pid: Process ID to monitor.
            duration: Time in seconds to monitor. Defaults to 5.0.

        Returns:
            ProcessIOInfo with the process's I/O statistics over the duration.

        Raises:
            psutil.NoSuchProcess: If the process does not exist.
        """
        proc = psutil.Process(pid)
        io_start = proc.io_counters()

        time.sleep(duration)

        io_end = proc.io_counters()

        read_delta = io_end.read_bytes - io_start.read_bytes
        write_delta = io_end.write_bytes - io_start.write_bytes
        read_count_delta = io_end.read_count - io_start.read_count
        write_count_delta = io_end.write_count - io_start.write_count

        disk = DiskIOStats(
            read_bytes=read_delta,
            write_bytes=write_delta,
            read_count=read_count_delta,
            write_count=write_count_delta,
            read_rate=read_delta / duration if duration > 0 else 0.0,
            write_rate=write_delta / duration if duration > 0 else 0.0,
        )

        return ProcessIOInfo(
            pid=pid,
            name=proc.name(),
            disk_io=disk,
            total_io_bytes=read_delta + write_delta,
        )

    def reset(self) -> None:
        """Reset the profiler state, clearing all collected data."""
        self._last_result = None
