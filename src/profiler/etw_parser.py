"""ETW (Event Tracing for Windows) trace parser.

Parses ETW trace logs exported from Windows Performance Recorder (WPR)
and Windows Performance Analyzer (WPA) to identify performance issues,
context switches, disk I/O patterns, and CPU scheduling behaviour.

Supported input formats:
  - ``.csv``  -- WPA-exported CSV files
  - ``.txt``  -- xperf text summary output
  - ``.xml``  -- trace configuration files (metadata only)
"""

import csv
import io
import os
import random
import re
import textwrap
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple


# ---------------------------------------------------------------------------
# Dataclasses
# ---------------------------------------------------------------------------

@dataclass
class TraceEvent:
    """Single event parsed from an ETW trace.

    Attributes:
        timestamp: Event timestamp in microseconds from trace start.
        process_name: Name of the owning process.
        pid: Process ID.
        tid: Thread ID.
        event_type: Category (e.g. ``CSwitch``, ``DiskIO``, ``CPU``).
        duration_us: Duration of the event in microseconds.
        cpu_id: Logical CPU on which the event occurred.
        details: Free-form detail string from the trace row.
    """

    timestamp: float = 0.0
    process_name: str = ""
    pid: int = 0
    tid: int = 0
    event_type: str = ""
    duration_us: float = 0.0
    cpu_id: int = 0
    details: str = ""


@dataclass
class ContextSwitchAnalysis:
    """Results of context-switch analysis.

    Attributes:
        total_switches: Total number of context-switch events.
        per_process: Mapping of *process_name* to switch count.
        top_switchers: Sorted list of ``(process_name, count)`` tuples
            (descending by count).
        avg_time_between_us: Mean interval between consecutive switches
            across the whole trace (microseconds).
    """

    total_switches: int = 0
    per_process: Dict[str, int] = field(default_factory=dict)
    top_switchers: List[Tuple[str, int]] = field(default_factory=list)
    avg_time_between_us: float = 0.0


@dataclass
class CPUUsageAnalysis:
    """Results of CPU-usage analysis.

    Attributes:
        per_process_cpu: Mapping of *process_name* to total CPU time (us).
        timeline: List of ``(timestamp, utilisation_pct)`` pairs.
        peak_periods: List of ``(start_us, end_us, utilisation_pct)``
            tuples identifying high-CPU intervals.
    """

    per_process_cpu: Dict[str, float] = field(default_factory=dict)
    timeline: List[Tuple[float, float]] = field(default_factory=list)
    peak_periods: List[Tuple[float, float, float]] = field(default_factory=list)


@dataclass
class DiskIOAnalysis:
    """Results of disk I/O analysis.

    Attributes:
        per_process_io: Mapping of *process_name* to
            ``{'read_bytes': int, 'write_bytes': int}``.
        total_read_bytes: Aggregate bytes read.
        total_write_bytes: Aggregate bytes written.
        sequential_ratio: Fraction of I/O classified as sequential
            (0.0 .. 1.0).
        avg_queue_depth: Estimated average I/O queue depth.
    """

    per_process_io: Dict[str, Dict[str, int]] = field(default_factory=dict)
    total_read_bytes: int = 0
    total_write_bytes: int = 0
    sequential_ratio: float = 0.0
    avg_queue_depth: float = 0.0


@dataclass
class WaitChainAnalysis:
    """Results of wait-chain / blocking analysis.

    Attributes:
        chains: List of blocking chains.  Each chain is a list of
            ``(tid, process_name)`` tuples ordered from blocker to waiter.
        critical_path: The longest chain.
        potential_deadlocks: Chains where a circular wait was detected.
    """

    chains: List[List[Tuple[int, str]]] = field(default_factory=list)
    critical_path: List[Tuple[int, str]] = field(default_factory=list)
    potential_deadlocks: List[List[Tuple[int, str]]] = field(default_factory=list)


@dataclass
class TraceSummary:
    """High-level summary of a parsed ETW trace.

    Attributes:
        duration_ms: Total trace duration in milliseconds.
        top_cpu: Top CPU-consuming processes
            ``[(name, cpu_time_us), ...]``.
        top_io: Top I/O-consuming processes
            ``[(name, total_bytes), ...]``.
        context_switch_hotspots: Processes with the most context switches
            ``[(name, count), ...]``.
        recommendations: Actionable performance recommendations.
    """

    duration_ms: float = 0.0
    top_cpu: List[Tuple[str, float]] = field(default_factory=list)
    top_io: List[Tuple[str, int]] = field(default_factory=list)
    context_switch_hotspots: List[Tuple[str, int]] = field(default_factory=list)
    recommendations: List[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# ETW Trace Parser
# ---------------------------------------------------------------------------

class ETWTraceParser:
    """Parse and analyse ETW trace files exported from WPR / WPA / xperf.

    Args:
        trace_path: Path to the trace file (CSV, TXT, or XML).
    """

    def __init__(self, trace_path: str) -> None:
        self.trace_path = trace_path
        self._events: List[TraceEvent] = []

    # ------------------------------------------------------------------
    # Parsing
    # ------------------------------------------------------------------

    def parse(self) -> List[TraceEvent]:
        """Auto-detect format and parse the trace file.

        Returns:
            List of :class:`TraceEvent` instances.

        Raises:
            FileNotFoundError: If *trace_path* does not exist.
            ValueError: If the file extension is unsupported.
        """
        if not os.path.isfile(self.trace_path):
            raise FileNotFoundError(f"Trace file not found: {self.trace_path}")

        ext = os.path.splitext(self.trace_path)[1].lower()
        if ext == ".csv":
            self._events = self.parse_csv_trace(self.trace_path)
        elif ext == ".txt":
            # For .txt we store the parsed summary but also try to
            # extract events if the format allows it.
            self.parse_xperf_summary(self.trace_path)
        elif ext == ".xml":
            # XML config — no events, just metadata.
            pass
        else:
            raise ValueError(
                f"Unsupported trace file extension '{ext}'. "
                "Use .csv, .txt, or .xml."
            )
        return self._events

    def parse_csv_trace(self, filepath: str) -> List[TraceEvent]:
        """Parse a WPA-exported CSV trace.

        Expected columns (order-independent):
            Timestamp, Process, PID, TID, EventType, Duration, CPU, Details

        Columns are matched case-insensitively. Missing optional columns
        are tolerated.

        Args:
            filepath: Path to the CSV file.

        Returns:
            List of :class:`TraceEvent` instances.
        """
        events: List[TraceEvent] = []

        with open(filepath, "r", newline="", encoding="utf-8-sig") as fh:
            reader = csv.DictReader(fh)
            if reader.fieldnames is None:
                return events

            # Build a normalised column-name map (lowercase -> original)
            col_map: Dict[str, str] = {
                name.strip().lower(): name for name in reader.fieldnames
            }

            for row in reader:
                # Skip completely empty rows.
                if not any(v.strip() for v in row.values() if v):
                    continue

                try:
                    ev = TraceEvent(
                        timestamp=_safe_float(row.get(col_map.get("timestamp", ""), "")),
                        process_name=row.get(col_map.get("process", ""), "").strip(),
                        pid=_safe_int(row.get(col_map.get("pid", ""), "")),
                        tid=_safe_int(row.get(col_map.get("tid", ""), "")),
                        event_type=row.get(col_map.get("eventtype", ""), "").strip(),
                        duration_us=_safe_float(row.get(col_map.get("duration", ""), "")),
                        cpu_id=_safe_int(row.get(col_map.get("cpu", ""), "")),
                        details=row.get(col_map.get("details", ""), "").strip(),
                    )
                    events.append(ev)
                except Exception:
                    # Silently skip malformed rows.
                    continue

        self._events = events
        return events

    def parse_xperf_summary(self, filepath: str) -> Dict[str, Any]:
        """Parse an xperf text summary and extract high-level metrics.

        The expected format contains sections such as::

            CPU Usage by Process:
              process.exe   45.2%
              svchost.exe   12.1%

            Context Switches:  142857

            DPC/ISR Time:  3.2%

            Disk I/O Summary:
              Read:  1024 MB
              Write: 512 MB

        Args:
            filepath: Path to the xperf ``.txt`` output.

        Returns:
            Dictionary with keys ``cpu_by_process``, ``context_switches``,
            ``dpc_isr_time_pct``, ``disk_io_summary``.
        """
        summary: Dict[str, Any] = {
            "cpu_by_process": {},
            "context_switches": 0,
            "dpc_isr_time_pct": 0.0,
            "disk_io_summary": {"read_mb": 0.0, "write_mb": 0.0},
        }

        with open(filepath, "r", encoding="utf-8-sig") as fh:
            content = fh.read()

        # CPU usage by process
        cpu_section = re.search(
            r"CPU Usage by Process:\s*\n((?:\s+\S+.*\n)+)", content, re.IGNORECASE,
        )
        if cpu_section:
            for line in cpu_section.group(1).strip().splitlines():
                parts = line.strip().split()
                if len(parts) >= 2:
                    name = parts[0]
                    pct = _safe_float(parts[1].rstrip("%"))
                    summary["cpu_by_process"][name] = pct

        # Context switches
        cs_match = re.search(
            r"Context Switches:\s*([\d,]+)", content, re.IGNORECASE,
        )
        if cs_match:
            summary["context_switches"] = int(cs_match.group(1).replace(",", ""))

        # DPC / ISR time
        dpc_match = re.search(
            r"DPC/ISR Time:\s*([\d.]+)%", content, re.IGNORECASE,
        )
        if dpc_match:
            summary["dpc_isr_time_pct"] = float(dpc_match.group(1))

        # Disk I/O
        read_match = re.search(r"Read:\s*([\d.]+)\s*MB", content, re.IGNORECASE)
        write_match = re.search(r"Write:\s*([\d.]+)\s*MB", content, re.IGNORECASE)
        if read_match:
            summary["disk_io_summary"]["read_mb"] = float(read_match.group(1))
        if write_match:
            summary["disk_io_summary"]["write_mb"] = float(write_match.group(1))

        return summary

    # ------------------------------------------------------------------
    # Analysis helpers
    # ------------------------------------------------------------------

    def analyze_context_switches(
        self,
        events: Optional[List[TraceEvent]] = None,
    ) -> ContextSwitchAnalysis:
        """Analyse context-switch events.

        Args:
            events: Events to analyse.  Defaults to the internally-parsed
                events.

        Returns:
            :class:`ContextSwitchAnalysis` with per-process switch counts.
        """
        evts = events if events is not None else self._events
        cs_events = [e for e in evts if e.event_type.lower() in ("cswitch", "context_switch", "contextswitch")]

        per_process: Dict[str, int] = defaultdict(int)
        for e in cs_events:
            per_process[e.process_name] += 1

        total = len(cs_events)

        # Average time between consecutive switches (trace-wide)
        avg_between: float = 0.0
        if len(cs_events) >= 2:
            sorted_cs = sorted(cs_events, key=lambda e: e.timestamp)
            deltas = [
                sorted_cs[i + 1].timestamp - sorted_cs[i].timestamp
                for i in range(len(sorted_cs) - 1)
            ]
            avg_between = sum(deltas) / len(deltas) if deltas else 0.0

        top = sorted(per_process.items(), key=lambda x: x[1], reverse=True)

        return ContextSwitchAnalysis(
            total_switches=total,
            per_process=dict(per_process),
            top_switchers=top,
            avg_time_between_us=avg_between,
        )

    def analyze_cpu_usage(
        self,
        events: Optional[List[TraceEvent]] = None,
    ) -> CPUUsageAnalysis:
        """Analyse CPU usage across the trace.

        CPU events are those with ``event_type`` matching ``CPU``,
        ``CpuUsage``, or ``SampledProfile``.

        Args:
            events: Events to analyse.  Defaults to internally-parsed events.

        Returns:
            :class:`CPUUsageAnalysis` with per-process CPU time.
        """
        evts = events if events is not None else self._events
        cpu_types = {"cpu", "cpuusage", "sampledprofile", "cpu_usage"}

        cpu_events = [
            e for e in evts if e.event_type.lower() in cpu_types
        ]

        per_process: Dict[str, float] = defaultdict(float)
        for e in cpu_events:
            per_process[e.process_name] += e.duration_us

        # Build a simple utilisation timeline (bucket by 1 ms intervals)
        timeline: List[Tuple[float, float]] = []
        if cpu_events:
            sorted_ev = sorted(cpu_events, key=lambda e: e.timestamp)
            bucket_width = 1000.0  # 1 ms in us
            start_ts = sorted_ev[0].timestamp
            end_ts = sorted_ev[-1].timestamp
            bucket_start = start_ts
            while bucket_start <= end_ts:
                bucket_end = bucket_start + bucket_width
                in_bucket = [
                    e for e in sorted_ev
                    if bucket_start <= e.timestamp < bucket_end
                ]
                cpu_time = sum(e.duration_us for e in in_bucket)
                util_pct = min(100.0, (cpu_time / bucket_width) * 100.0)
                timeline.append((bucket_start, util_pct))
                bucket_start = bucket_end

        # Peak periods (> 80% utilisation)
        peak_threshold = 80.0
        peak_periods: List[Tuple[float, float, float]] = []
        in_peak = False
        peak_start = 0.0
        peak_vals: List[float] = []
        for ts, util in timeline:
            if util >= peak_threshold:
                if not in_peak:
                    peak_start = ts
                    peak_vals = []
                    in_peak = True
                peak_vals.append(util)
            else:
                if in_peak:
                    peak_periods.append((
                        peak_start,
                        ts,
                        sum(peak_vals) / len(peak_vals) if peak_vals else 0.0,
                    ))
                    in_peak = False
        if in_peak and peak_vals:
            peak_periods.append((
                peak_start,
                timeline[-1][0] if timeline else peak_start,
                sum(peak_vals) / len(peak_vals),
            ))

        return CPUUsageAnalysis(
            per_process_cpu=dict(per_process),
            timeline=timeline,
            peak_periods=peak_periods,
        )

    def analyze_disk_io(
        self,
        events: Optional[List[TraceEvent]] = None,
    ) -> DiskIOAnalysis:
        """Analyse disk I/O events.

        I/O events are matched by ``event_type`` containing ``DiskIO``,
        ``FileIO``, or ``IO``.

        The *details* field is inspected for read/write direction and
        byte count using patterns like ``Read 4096 bytes`` or
        ``Write 8192 bytes @ offset 12345``.

        Args:
            events: Events to analyse.  Defaults to internally-parsed events.

        Returns:
            :class:`DiskIOAnalysis`.
        """
        evts = events if events is not None else self._events
        io_types = {"diskio", "fileio", "io", "disk_io", "file_io"}

        io_events = [
            e for e in evts if e.event_type.lower() in io_types
        ]

        per_process: Dict[str, Dict[str, int]] = defaultdict(
            lambda: {"read_bytes": 0, "write_bytes": 0}
        )
        total_read = 0
        total_write = 0

        offsets: List[int] = []

        for e in io_events:
            detail_lower = e.details.lower()
            byte_match = re.search(r"(\d+)\s*bytes", detail_lower)
            nbytes = int(byte_match.group(1)) if byte_match else 0

            offset_match = re.search(r"offset\s+(\d+)", detail_lower)
            if offset_match:
                offsets.append(int(offset_match.group(1)))

            if "read" in detail_lower:
                per_process[e.process_name]["read_bytes"] += nbytes
                total_read += nbytes
            elif "write" in detail_lower:
                per_process[e.process_name]["write_bytes"] += nbytes
                total_write += nbytes
            else:
                # Unknown direction – attribute half-and-half as heuristic.
                half = nbytes // 2
                per_process[e.process_name]["read_bytes"] += half
                per_process[e.process_name]["write_bytes"] += nbytes - half
                total_read += half
                total_write += nbytes - half

        # Sequential-ratio heuristic: fraction of I/O where offset
        # increases monotonically.
        seq_count = 0
        if len(offsets) >= 2:
            for i in range(1, len(offsets)):
                if offsets[i] >= offsets[i - 1]:
                    seq_count += 1
            sequential_ratio = seq_count / (len(offsets) - 1)
        else:
            sequential_ratio = 1.0 if offsets else 0.0

        # Average queue depth approximation: concurrent I/O events.
        avg_queue_depth = 0.0
        if io_events:
            sorted_io = sorted(io_events, key=lambda e: e.timestamp)
            active: List[float] = []  # end-times of in-flight I/Os
            depth_sum = 0.0
            for e in sorted_io:
                # Remove completed I/Os.
                end_time = e.timestamp + e.duration_us
                active = [t for t in active if t > e.timestamp]
                active.append(end_time)
                depth_sum += len(active)
            avg_queue_depth = depth_sum / len(sorted_io)

        return DiskIOAnalysis(
            per_process_io=dict(per_process),
            total_read_bytes=total_read,
            total_write_bytes=total_write,
            sequential_ratio=round(sequential_ratio, 4),
            avg_queue_depth=round(avg_queue_depth, 2),
        )

    def analyze_wait_chain(
        self,
        events: Optional[List[TraceEvent]] = None,
    ) -> WaitChainAnalysis:
        """Identify thread-blocking relationships.

        Looks for events whose *details* contain ``blocked by TID <n>``
        or ``readying TID <n>`` and reconstructs wait chains.

        Args:
            events: Events to analyse.  Defaults to internally-parsed events.

        Returns:
            :class:`WaitChainAnalysis`.
        """
        evts = events if events is not None else self._events

        # Map tid -> (process_name, tid)
        tid_info: Dict[int, str] = {}
        for e in evts:
            if e.tid and e.process_name:
                tid_info[e.tid] = e.process_name

        # Build an adjacency list:  waiter_tid -> blocker_tid
        waiter_to_blocker: Dict[int, int] = {}
        for e in evts:
            detail_lower = e.details.lower()
            m = re.search(r"blocked by tid\s+(\d+)", detail_lower)
            if m:
                blocker_tid = int(m.group(1))
                waiter_to_blocker[e.tid] = blocker_tid
                continue
            m = re.search(r"readying tid\s+(\d+)", detail_lower)
            if m:
                ready_tid = int(m.group(1))
                waiter_to_blocker[ready_tid] = e.tid

        # Reconstruct chains.
        visited_global: Set[int] = set()
        chains: List[List[Tuple[int, str]]] = []

        for waiter_tid in waiter_to_blocker:
            if waiter_tid in visited_global:
                continue
            chain: List[Tuple[int, str]] = []
            visited_local: Set[int] = set()
            tid = waiter_tid
            while tid and tid not in visited_local:
                visited_local.add(tid)
                visited_global.add(tid)
                chain.append((tid, tid_info.get(tid, "unknown")))
                tid = waiter_to_blocker.get(tid, 0)
                if tid and tid in visited_local:
                    # Circular wait detected.
                    chain.append((tid, tid_info.get(tid, "unknown")))
                    break
            if len(chain) >= 2:
                chains.append(chain)

        # Detect circular waits (last element repeats an earlier one).
        potential_deadlocks: List[List[Tuple[int, str]]] = []
        for chain in chains:
            tids_in_chain = [t for t, _ in chain]
            if len(tids_in_chain) != len(set(tids_in_chain)):
                potential_deadlocks.append(chain)

        # Critical path = longest chain.
        critical_path: List[Tuple[int, str]] = []
        if chains:
            critical_path = max(chains, key=len)

        return WaitChainAnalysis(
            chains=chains,
            critical_path=critical_path,
            potential_deadlocks=potential_deadlocks,
        )

    # ------------------------------------------------------------------
    # Summary
    # ------------------------------------------------------------------

    def generate_summary(
        self,
        events: Optional[List[TraceEvent]] = None,
        top_n: int = 5,
    ) -> TraceSummary:
        """Generate a high-level summary of the trace.

        Args:
            events: Events to summarise.  Defaults to internally-parsed
                events.
            top_n: Number of top processes to include.

        Returns:
            :class:`TraceSummary`.
        """
        evts = events if events is not None else self._events

        if not evts:
            return TraceSummary(
                duration_ms=0.0,
                top_cpu=[],
                top_io=[],
                context_switch_hotspots=[],
                recommendations=["No events found in trace."],
            )

        # Trace duration
        timestamps = [e.timestamp for e in evts]
        duration_us = max(timestamps) - min(timestamps)
        duration_ms = duration_us / 1000.0

        # CPU analysis
        cpu_analysis = self.analyze_cpu_usage(evts)
        top_cpu = sorted(
            cpu_analysis.per_process_cpu.items(), key=lambda x: x[1], reverse=True,
        )[:top_n]

        # I/O analysis
        io_analysis = self.analyze_disk_io(evts)
        top_io_items: List[Tuple[str, int]] = []
        for name, io_dict in io_analysis.per_process_io.items():
            total = io_dict["read_bytes"] + io_dict["write_bytes"]
            top_io_items.append((name, total))
        top_io_items.sort(key=lambda x: x[1], reverse=True)
        top_io = top_io_items[:top_n]

        # Context switches
        cs_analysis = self.analyze_context_switches(evts)
        cs_hotspots = cs_analysis.top_switchers[:top_n]

        # Recommendations
        recommendations: List[str] = []
        if top_cpu:
            top_name, top_time = top_cpu[0]
            recommendations.append(
                f"Process '{top_name}' consumed the most CPU time "
                f"({top_time:.0f} us). Profile its hot path."
            )
        if io_analysis.sequential_ratio < 0.5 and io_analysis.total_read_bytes + io_analysis.total_write_bytes > 0:
            recommendations.append(
                "High ratio of random I/O detected. Consider I/O "
                "batching or sequential access patterns."
            )
        if cs_analysis.total_switches > 0 and cs_analysis.avg_time_between_us < 100:
            recommendations.append(
                "Very frequent context switches detected. Check for "
                "lock contention or spin-waits."
            )
        if io_analysis.avg_queue_depth > 4:
            recommendations.append(
                f"Average I/O queue depth is {io_analysis.avg_queue_depth:.1f}. "
                "Consider reducing concurrent I/O or increasing I/O throughput."
            )
        if not recommendations:
            recommendations.append("No significant performance issues detected.")

        return TraceSummary(
            duration_ms=round(duration_ms, 3),
            top_cpu=top_cpu,
            top_io=top_io,
            context_switch_hotspots=cs_hotspots,
            recommendations=recommendations,
        )


# ---------------------------------------------------------------------------
# Sample trace generator
# ---------------------------------------------------------------------------

def generate_sample_trace(
    output_path: Optional[str] = None,
    num_events: int = 500,
    seed: int = 42,
) -> str:
    """Create a sample CSV trace file with realistic-looking ETW data.

    The file is suitable for testing and demonstrations.  It contains
    a mix of CPU scheduling, context-switch, and disk I/O events across
    several simulated processes.

    Args:
        output_path: Where to write the CSV.  If *None*, a default name
            ``sample_trace.csv`` in the current directory is used.
        num_events: Approximate number of events to generate.
        seed: Random seed for reproducibility.

    Returns:
        The absolute path of the generated file.
    """
    rng = random.Random(seed)

    processes = [
        ("chrome.exe", 1234),
        ("devenv.exe", 2345),
        ("svchost.exe", 456),
        ("explorer.exe", 789),
        ("python.exe", 5678),
        ("SearchIndexer.exe", 3456),
    ]
    event_types = [
        ("CSwitch", 0.40),
        ("CPU", 0.30),
        ("DiskIO", 0.20),
        ("CSwitch", 0.10),  # duplicate weight for more switches
    ]

    # Pre-compute cumulative weights.
    cum_weights = []
    cum = 0.0
    for _, w in event_types:
        cum += w
        cum_weights.append(cum)

    if output_path is None:
        output_path = "sample_trace.csv"

    rows: List[Dict[str, str]] = []
    timestamp = 0.0

    for _ in range(num_events):
        proc_name, pid = rng.choice(processes)
        tid = pid * 10 + rng.randint(0, 9)
        cpu_id = rng.randint(0, 7)

        # Pick event type via weighted random.
        r = rng.random() * cum_weights[-1]
        etype = "CSwitch"
        for (et, _), cw in zip(event_types, cum_weights):
            if r <= cw:
                etype = et
                break

        duration_us = 0.0
        details = ""

        if etype == "CSwitch":
            duration_us = rng.uniform(1, 500)
            other_proc, _ = rng.choice(processes)
            other_tid = rng.randint(1000, 9999)
            if rng.random() < 0.3:
                details = f"blocked by TID {other_tid} ({other_proc})"
            else:
                details = f"readying TID {other_tid} ({other_proc})"
        elif etype == "CPU":
            duration_us = rng.uniform(10, 5000)
            details = f"CPU usage sample on core {cpu_id}"
        elif etype == "DiskIO":
            duration_us = rng.uniform(50, 20000)
            nbytes = rng.choice([512, 4096, 8192, 65536, 131072])
            offset = rng.randint(0, 10_000_000)
            if rng.random() < 0.5:
                details = f"Read {nbytes} bytes @ offset {offset}"
            else:
                details = f"Write {nbytes} bytes @ offset {offset}"

        timestamp += rng.uniform(1, 200)  # advance 1-200 us

        rows.append({
            "Timestamp": f"{timestamp:.2f}",
            "Process": proc_name,
            "PID": str(pid),
            "TID": str(tid),
            "EventType": etype,
            "Duration": f"{duration_us:.2f}",
            "CPU": str(cpu_id),
            "Details": details,
        })

    # Write CSV
    fieldnames = ["Timestamp", "Process", "PID", "TID", "EventType",
                  "Duration", "CPU", "Details"]

    abs_path = os.path.abspath(output_path)
    with open(abs_path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    return abs_path


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _safe_float(value: str) -> float:
    """Convert *value* to float, returning 0.0 on failure."""
    try:
        return float(value.strip().replace(",", ""))
    except (ValueError, AttributeError):
        return 0.0


def _safe_int(value: str) -> int:
    """Convert *value* to int, returning 0 on failure."""
    try:
        return int(float(value.strip().replace(",", "")))
    except (ValueError, AttributeError):
        return 0
