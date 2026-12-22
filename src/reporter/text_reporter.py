"""Plain text report generator for profiling results.

Generates formatted plain text reports with sections for Summary, CPU Profile,
Memory Profile, I/O Profile, Bottleneck Analysis, and Recommendations using
manual tabulate-style formatting with no external dependencies.
"""

import time
from typing import Any, Dict, List, Optional


class TextReporter:
    """Plain text report generator for profiling results.

    Formats profiling data into a human-readable text report with sections,
    tables, and aligned columns. No external dependencies required.

    Example:
        >>> reporter = TextReporter()
        >>> report = reporter.generate(profiling_data)
        >>> print(report)
        >>> reporter.save(report, "report.txt")
    """

    SEPARATOR = "=" * 78
    SUB_SEPARATOR = "-" * 78

    def generate(self, data: Dict[str, Any]) -> str:
        """Generate a full text report from profiling data.

        Args:
            data: Dictionary containing profiling results with optional keys:
                  'cpu', 'memory', 'io', 'bottleneck', 'benchmark',
                  'comparison', 'statistics', 'system_info'.

        Returns:
            Formatted plain text report string.
        """
        sections: List[str] = []

        sections.append(self._header())

        if "system_info" in data:
            sections.append(self._system_info_section(data["system_info"]))

        if "cpu" in data:
            sections.append(self._cpu_section(data["cpu"]))

        if "memory" in data:
            sections.append(self._memory_section(data["memory"]))

        if "io" in data:
            sections.append(self._io_section(data["io"]))

        if "bottleneck" in data:
            sections.append(self._bottleneck_section(data["bottleneck"]))

        if "benchmark" in data:
            sections.append(self._benchmark_section(data["benchmark"]))

        if "comparison" in data:
            sections.append(self._comparison_section(data["comparison"]))

        if "statistics" in data:
            sections.append(self._statistics_section(data["statistics"]))

        sections.append(self._footer())

        return "\n\n".join(sections)

    def save(self, report: str, filepath: str) -> None:
        """Save the report to a file.

        Args:
            report: The report text string.
            filepath: Path to the output file.
        """
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(report)

    def _header(self) -> str:
        """Generate the report header."""
        timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
        return (
            f"{self.SEPARATOR}\n"
            f"  PERFORMANCE PROFILER TOOLKIT - ANALYSIS REPORT\n"
            f"{self.SEPARATOR}\n"
            f"  Generated: {timestamp}\n"
            f"{self.SEPARATOR}"
        )

    def _footer(self) -> str:
        """Generate the report footer."""
        return (
            f"{self.SEPARATOR}\n"
            f"  END OF REPORT\n"
            f"{self.SEPARATOR}"
        )

    def _format_table(
        self,
        headers: List[str],
        rows: List[List[str]],
        col_widths: Optional[List[int]] = None,
    ) -> str:
        """Format data as an aligned text table.

        Args:
            headers: Column header strings.
            rows: List of row data (each row is a list of strings).
            col_widths: Optional explicit column widths.

        Returns:
            Formatted table string.
        """
        if col_widths is None:
            col_widths = []
            for i, header in enumerate(headers):
                max_width = len(header)
                for row in rows:
                    if i < len(row):
                        max_width = max(max_width, len(str(row[i])))
                col_widths.append(max_width + 2)

        # Header row
        header_line = "  ".join(
            str(h).ljust(col_widths[i]) for i, h in enumerate(headers)
        )
        separator_line = "  ".join("-" * w for w in col_widths)

        # Data rows
        data_lines = []
        for row in rows:
            line = "  ".join(
                str(row[i] if i < len(row) else "").ljust(col_widths[i])
                for i in range(len(headers))
            )
            data_lines.append(line)

        return f"  {header_line}\n  {separator_line}\n" + "\n".join(
            f"  {line}" for line in data_lines
        )

    def _format_bytes(self, nbytes: int) -> str:
        """Format byte count to human-readable string.

        Args:
            nbytes: Number of bytes.

        Returns:
            Formatted string (e.g., '1.5 MB', '256 KB').
        """
        if nbytes < 0:
            sign = "-"
            nbytes = abs(nbytes)
        else:
            sign = ""

        for unit in ["B", "KB", "MB", "GB", "TB"]:
            if nbytes < 1024:
                return f"{sign}{nbytes:.1f} {unit}"
            nbytes /= 1024  # type: ignore[assignment]
        return f"{sign}{nbytes:.1f} PB"

    def _system_info_section(self, info: Dict[str, Any]) -> str:
        """Generate the system information section."""
        lines = [
            f"  SYSTEM INFORMATION",
            f"  {self.SUB_SEPARATOR}",
        ]
        for key, value in info.items():
            lines.append(f"  {key:<25s}: {value}")
        return "\n".join(lines)

    def _cpu_section(self, cpu_data: Dict[str, Any]) -> str:
        """Generate the CPU profiling section."""
        lines = [
            f"  CPU PROFILE",
            f"  {self.SUB_SEPARATOR}",
            f"  Total Execution Time : {cpu_data.get('total_time', 0):.4f} seconds",
            f"  Total Function Calls : {cpu_data.get('total_calls', 0):,}",
            f"  Primitive Calls      : {cpu_data.get('primitive_calls', 0):,}",
        ]

        hotspots = cpu_data.get("hotspots", [])
        if hotspots:
            lines.append(f"\n  Top Hotspots:")
            headers = ["Function", "Calls", "Tot Time (s)", "Cum Time (s)"]
            rows = []
            for hs in hotspots[:10]:
                name = hs.get("name", "?")
                # Truncate long names
                if len(name) > 50:
                    name = "..." + name[-47:]
                rows.append([
                    name,
                    str(hs.get("ncalls", 0)),
                    f"{hs.get('tottime', 0):.6f}",
                    f"{hs.get('cumtime', 0):.6f}",
                ])
            lines.append(self._format_table(headers, rows))

        return "\n".join(lines)

    def _memory_section(self, mem_data: Dict[str, Any]) -> str:
        """Generate the memory profiling section."""
        lines = [
            f"  MEMORY PROFILE",
            f"  {self.SUB_SEPARATOR}",
            f"  Peak Memory          : {self._format_bytes(mem_data.get('peak_memory', 0))}",
            f"  Current Memory       : {self._format_bytes(mem_data.get('current_memory', 0))}",
            f"  Memory Before        : {self._format_bytes(mem_data.get('memory_before', 0))}",
            f"  Memory After         : {self._format_bytes(mem_data.get('memory_after', 0))}",
            f"  Memory Delta         : {self._format_bytes(mem_data.get('memory_delta', 0))}",
        ]

        top_allocs = mem_data.get("top_allocations", [])
        if top_allocs:
            lines.append(f"\n  Top Allocations:")
            headers = ["File:Line", "Size", "Count"]
            rows = []
            for alloc in top_allocs[:10]:
                loc = f"{alloc.get('filename', '?')}:{alloc.get('lineno', 0)}"
                if len(loc) > 50:
                    loc = "..." + loc[-47:]
                rows.append([
                    loc,
                    self._format_bytes(alloc.get("size", 0)),
                    str(alloc.get("count", 0)),
                ])
            lines.append(self._format_table(headers, rows))

        leaks = mem_data.get("leak_candidates", [])
        if leaks:
            lines.append(f"\n  Potential Memory Leaks:")
            headers = ["File:Line", "Size Growth", "Count Growth"]
            rows = []
            for leak in leaks[:5]:
                loc = f"{leak.get('filename', '?')}:{leak.get('lineno', 0)}"
                if len(loc) > 50:
                    loc = "..." + loc[-47:]
                rows.append([
                    loc,
                    self._format_bytes(leak.get("size_diff", 0)),
                    str(leak.get("count_diff", 0)),
                ])
            lines.append(self._format_table(headers, rows))

        return "\n".join(lines)

    def _io_section(self, io_data: Dict[str, Any]) -> str:
        """Generate the I/O profiling section."""
        disk = io_data.get("system_disk_io", {})
        net = io_data.get("system_network_io", {})

        lines = [
            f"  I/O PROFILE",
            f"  {self.SUB_SEPARATOR}",
            f"  Duration             : {io_data.get('duration', 0):.2f} seconds",
            f"\n  Disk I/O:",
            f"    Read               : {self._format_bytes(disk.get('read_bytes', 0))}",
            f"    Written            : {self._format_bytes(disk.get('write_bytes', 0))}",
            f"    Read Rate          : {self._format_bytes(int(disk.get('read_rate', 0)))}/s",
            f"    Write Rate         : {self._format_bytes(int(disk.get('write_rate', 0)))}/s",
            f"\n  Network I/O:",
            f"    Sent               : {self._format_bytes(net.get('bytes_sent', 0))}",
            f"    Received           : {self._format_bytes(net.get('bytes_recv', 0))}",
            f"    Send Rate          : {self._format_bytes(int(net.get('send_rate', 0)))}/s",
            f"    Recv Rate          : {self._format_bytes(int(net.get('recv_rate', 0)))}/s",
        ]

        heavy = io_data.get("io_heavy_processes", [])
        if heavy:
            lines.append(f"\n  I/O-Heavy Processes:")
            headers = ["PID", "Name", "Total I/O"]
            rows = []
            for proc in heavy[:5]:
                rows.append([
                    str(proc.get("pid", 0)),
                    str(proc.get("name", "?")),
                    self._format_bytes(proc.get("total_io_bytes", 0)),
                ])
            lines.append(self._format_table(headers, rows))

        return "\n".join(lines)

    def _bottleneck_section(self, bn_data: Dict[str, Any]) -> str:
        """Generate the bottleneck analysis section."""
        lines = [
            f"  BOTTLENECK ANALYSIS",
            f"  {self.SUB_SEPARATOR}",
            f"  Bottleneck Type      : {bn_data.get('bottleneck_type', 'UNKNOWN')}",
            f"  Confidence           : {bn_data.get('confidence', 0):.0%}",
            f"\n  Pressure Scores:",
            f"    CPU                : {bn_data.get('cpu_score', 0):.2f} / 1.00",
            f"    I/O                : {bn_data.get('io_score', 0):.2f} / 1.00",
            f"    Memory             : {bn_data.get('memory_score', 0):.2f} / 1.00",
        ]

        recommendations = bn_data.get("recommendations", [])
        if recommendations:
            lines.append(f"\n  Recommendations:")
            for i, rec in enumerate(recommendations, 1):
                lines.append(f"    {i}. {rec}")

        return "\n".join(lines)

    def _benchmark_section(self, bench_data: Dict[str, Any]) -> str:
        """Generate the benchmark results section."""
        lines = [
            f"  BENCHMARK RESULTS",
            f"  {self.SUB_SEPARATOR}",
        ]

        results = bench_data if isinstance(bench_data, list) else [bench_data]
        for result in results:
            lines.extend([
                f"  Benchmark: {result.get('name', 'unnamed')}",
                f"    Iterations         : {result.get('iterations', 0)}",
                f"    Mean Time          : {result.get('mean_time', 0):.6f} s",
                f"    Median Time        : {result.get('median_time', 0):.6f} s",
                f"    Std Dev            : {result.get('std_dev', 0):.6f} s",
                f"    Min Time           : {result.get('min_time', 0):.6f} s",
                f"    Max Time           : {result.get('max_time', 0):.6f} s",
                "",
            ])

        return "\n".join(lines)

    def _comparison_section(self, comp_data: Dict[str, Any]) -> str:
        """Generate the comparison results section."""
        lines = [
            f"  COMPARISON: {comp_data.get('baseline_label', 'baseline')} vs "
            f"{comp_data.get('optimized_label', 'optimized')}",
            f"  {self.SUB_SEPARATOR}",
            f"  Overall Improvement  : {comp_data.get('overall_improvement', 0):.1f}%",
        ]

        metrics = comp_data.get("metrics", [])
        if metrics:
            headers = ["Metric", "Baseline", "Optimized", "Change %", "Status"]
            rows = []
            for m in metrics:
                status = "IMPROVED" if m.get("improved") else (
                    "REGRESSED" if m.get("is_regression") else "UNCHANGED"
                )
                rows.append([
                    m.get("metric_name", "?"),
                    f"{m.get('baseline_value', 0):.4f}",
                    f"{m.get('optimized_value', 0):.4f}",
                    f"{m.get('percentage_change', 0):.1f}%",
                    status,
                ])
            lines.append(self._format_table(headers, rows))

        summary = comp_data.get("summary", "")
        if summary:
            lines.append(f"\n  Summary:\n  {summary}")

        return "\n".join(lines)

    def _statistics_section(self, stats_data: Dict[str, Any]) -> str:
        """Generate the statistical analysis section."""
        lines = [
            f"  STATISTICAL ANALYSIS",
            f"  {self.SUB_SEPARATOR}",
            f"  Count                : {stats_data.get('count', 0)}",
            f"  Mean                 : {stats_data.get('mean', 0):.6f}",
            f"  Median               : {stats_data.get('median', 0):.6f}",
            f"  Std Dev              : {stats_data.get('std_dev', 0):.6f}",
            f"  Variance             : {stats_data.get('variance', 0):.6f}",
            f"  Min                  : {stats_data.get('min', 0):.6f}",
            f"  Max                  : {stats_data.get('max', 0):.6f}",
            f"  P50                  : {stats_data.get('p50', 0):.6f}",
            f"  P90                  : {stats_data.get('p90', 0):.6f}",
            f"  P95                  : {stats_data.get('p95', 0):.6f}",
            f"  P99                  : {stats_data.get('p99', 0):.6f}",
            f"  IQR                  : {stats_data.get('iqr', 0):.6f}",
        ]

        ci = stats_data.get("confidence_interval_95", [0, 0])
        if isinstance(ci, (list, tuple)) and len(ci) == 2:
            lines.append(f"  95% CI               : [{ci[0]:.6f}, {ci[1]:.6f}]")

        lines.append(f"  Outliers             : {stats_data.get('outlier_count', 0)}")

        return "\n".join(lines)
