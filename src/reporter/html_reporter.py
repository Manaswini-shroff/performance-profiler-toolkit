"""HTML report generator for profiling results.

Generates self-contained HTML reports with CSS styling, color-coded tables,
and simple CSS/HTML bar chart visualizations. No external JavaScript libraries
required.
"""

import html
import time
from typing import Any, Dict, List, Optional


class HTMLReporter:
    """HTML report generator for profiling results.

    Creates self-contained HTML files with inline CSS for styling, color-coded
    metric tables (green/yellow/red based on thresholds), and bar chart
    visualizations using pure CSS.

    Example:
        >>> reporter = HTMLReporter()
        >>> html_content = reporter.generate(profiling_data)
        >>> reporter.save(html_content, "report.html")
    """

    def generate(self, data: Dict[str, Any]) -> str:
        """Generate a complete HTML report from profiling data.

        Args:
            data: Dictionary containing profiling results with optional keys:
                  'cpu', 'memory', 'io', 'bottleneck', 'benchmark',
                  'comparison', 'statistics', 'system_info'.

        Returns:
            Self-contained HTML string.
        """
        sections: List[str] = []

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

        body = "\n".join(sections)
        timestamp = time.strftime("%Y-%m-%d %H:%M:%S")

        return self._wrap_html(body, timestamp)

    def save(self, html_content: str, filepath: str) -> None:
        """Save the HTML report to a file.

        Args:
            html_content: The HTML content string.
            filepath: Path to the output file.
        """
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(html_content)

    def _wrap_html(self, body: str, timestamp: str) -> str:
        """Wrap the body content in a full HTML document with CSS."""
        return f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Performance Profiler Report</title>
    <style>
        * {{ margin: 0; padding: 0; box-sizing: border-box; }}
        body {{
            font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
            background-color: #f5f5f5;
            color: #333;
            line-height: 1.6;
            padding: 20px;
        }}
        .container {{
            max-width: 1100px;
            margin: 0 auto;
            background: #fff;
            border-radius: 8px;
            box-shadow: 0 2px 10px rgba(0,0,0,0.1);
            overflow: hidden;
        }}
        .header {{
            background: linear-gradient(135deg, #1a237e, #283593);
            color: #fff;
            padding: 30px;
            text-align: center;
        }}
        .header h1 {{ font-size: 24px; margin-bottom: 5px; }}
        .header .timestamp {{ font-size: 14px; opacity: 0.8; }}
        .section {{
            padding: 25px 30px;
            border-bottom: 1px solid #e0e0e0;
        }}
        .section:last-child {{ border-bottom: none; }}
        .section h2 {{
            color: #1a237e;
            font-size: 18px;
            margin-bottom: 15px;
            padding-bottom: 8px;
            border-bottom: 2px solid #e8eaf6;
        }}
        .metric-grid {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
            gap: 15px;
            margin-bottom: 20px;
        }}
        .metric-card {{
            background: #f8f9fa;
            border-radius: 6px;
            padding: 15px;
            border-left: 4px solid #1a237e;
        }}
        .metric-card .label {{ font-size: 12px; color: #666; text-transform: uppercase; }}
        .metric-card .value {{ font-size: 20px; font-weight: bold; color: #1a237e; }}
        table {{
            width: 100%;
            border-collapse: collapse;
            margin-top: 10px;
            font-size: 14px;
        }}
        th {{
            background: #e8eaf6;
            color: #1a237e;
            padding: 10px 12px;
            text-align: left;
            font-weight: 600;
        }}
        td {{
            padding: 8px 12px;
            border-bottom: 1px solid #eee;
        }}
        tr:hover td {{ background: #f5f5f5; }}
        .bar-container {{
            background: #e0e0e0;
            border-radius: 4px;
            height: 20px;
            overflow: hidden;
            margin: 2px 0;
        }}
        .bar {{
            height: 100%;
            border-radius: 4px;
            transition: width 0.3s;
        }}
        .bar-green {{ background: linear-gradient(90deg, #43a047, #66bb6a); }}
        .bar-yellow {{ background: linear-gradient(90deg, #f9a825, #fdd835); }}
        .bar-red {{ background: linear-gradient(90deg, #e53935, #ef5350); }}
        .bar-blue {{ background: linear-gradient(90deg, #1565c0, #42a5f5); }}
        .status-improved {{ color: #2e7d32; font-weight: bold; }}
        .status-regressed {{ color: #c62828; font-weight: bold; }}
        .status-unchanged {{ color: #757575; }}
        .recommendation {{
            background: #fff3e0;
            border-left: 4px solid #ff9800;
            padding: 10px 15px;
            margin: 5px 0;
            border-radius: 0 4px 4px 0;
        }}
        .recommendation.critical {{
            background: #ffebee;
            border-left-color: #f44336;
        }}
        .score-bar {{
            display: flex;
            align-items: center;
            margin: 8px 0;
        }}
        .score-label {{ width: 80px; font-weight: 600; }}
        .score-track {{
            flex: 1;
            background: #e0e0e0;
            height: 24px;
            border-radius: 12px;
            overflow: hidden;
            margin: 0 10px;
        }}
        .score-fill {{ height: 100%; border-radius: 12px; }}
        .score-value {{ width: 50px; text-align: right; font-weight: bold; }}
        .footer {{
            text-align: center;
            padding: 15px;
            color: #999;
            font-size: 12px;
        }}
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>Performance Profiler Toolkit - Analysis Report</h1>
            <div class="timestamp">Generated: {timestamp}</div>
        </div>
{body}
        <div class="footer">
            Performance Profiler Toolkit v1.0.0
        </div>
    </div>
</body>
</html>"""

    def _esc(self, text: Any) -> str:
        """HTML-escape a value."""
        return html.escape(str(text))

    def _format_bytes(self, nbytes: int) -> str:
        """Format byte count to human-readable string."""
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

    def _bar_html(
        self, value: float, max_value: float, color_class: str = "bar-blue"
    ) -> str:
        """Generate an HTML/CSS bar element.

        Args:
            value: Current value.
            max_value: Maximum value for 100% width.
            color_class: CSS class for bar color.

        Returns:
            HTML string for the bar.
        """
        if max_value <= 0:
            pct = 0
        else:
            pct = min(value / max_value * 100, 100)

        return (
            f'<div class="bar-container">'
            f'<div class="bar {color_class}" style="width: {pct:.1f}%"></div>'
            f'</div>'
        )

    def _color_class_for_score(self, score: float) -> str:
        """Return CSS bar color class based on score value."""
        if score < 0.4:
            return "bar-green"
        elif score < 0.7:
            return "bar-yellow"
        return "bar-red"

    def _metric_card(self, label: str, value: str) -> str:
        """Generate a metric card HTML element."""
        return (
            f'<div class="metric-card">'
            f'<div class="label">{self._esc(label)}</div>'
            f'<div class="value">{self._esc(value)}</div>'
            f'</div>'
        )

    def _system_info_section(self, info: Dict[str, Any]) -> str:
        """Generate the system info HTML section."""
        cards = ""
        for key, val in info.items():
            cards += self._metric_card(key, str(val))

        return f"""
        <div class="section">
            <h2>System Information</h2>
            <div class="metric-grid">{cards}</div>
        </div>"""

    def _cpu_section(self, cpu_data: Dict[str, Any]) -> str:
        """Generate the CPU profiling HTML section."""
        cards = (
            self._metric_card("Total Time", f"{cpu_data.get('total_time', 0):.4f}s") +
            self._metric_card("Total Calls", f"{cpu_data.get('total_calls', 0):,}") +
            self._metric_card("Primitive Calls", f"{cpu_data.get('primitive_calls', 0):,}")
        )

        hotspots = cpu_data.get("hotspots", [])
        table = ""
        if hotspots:
            rows = ""
            max_cum = max((h.get("cumtime", 0) for h in hotspots), default=1) or 1
            for hs in hotspots[:10]:
                name = self._esc(hs.get("name", "?"))
                if len(name) > 60:
                    name = "..." + name[-57:]
                cum = hs.get("cumtime", 0)
                color = self._color_class_for_score(cum / max_cum)
                rows += f"""<tr>
                    <td>{name}</td>
                    <td>{hs.get('ncalls', 0)}</td>
                    <td>{hs.get('tottime', 0):.6f}</td>
                    <td>{cum:.6f}</td>
                    <td>{self._bar_html(cum, max_cum, color)}</td>
                </tr>"""

            table = f"""
            <table>
                <tr><th>Function</th><th>Calls</th><th>Tot Time (s)</th><th>Cum Time (s)</th><th>Relative</th></tr>
                {rows}
            </table>"""

        return f"""
        <div class="section">
            <h2>CPU Profile</h2>
            <div class="metric-grid">{cards}</div>
            {table}
        </div>"""

    def _memory_section(self, mem_data: Dict[str, Any]) -> str:
        """Generate the memory profiling HTML section."""
        cards = (
            self._metric_card("Peak Memory", self._format_bytes(mem_data.get("peak_memory", 0))) +
            self._metric_card("Memory Delta", self._format_bytes(mem_data.get("memory_delta", 0))) +
            self._metric_card("Current Memory", self._format_bytes(mem_data.get("current_memory", 0)))
        )

        allocs = mem_data.get("top_allocations", [])
        table = ""
        if allocs:
            rows = ""
            max_size = max((a.get("size", 0) for a in allocs), default=1) or 1
            for a in allocs[:10]:
                loc = f"{self._esc(a.get('filename', '?'))}:{a.get('lineno', 0)}"
                size = a.get("size", 0)
                rows += f"""<tr>
                    <td>{loc}</td>
                    <td>{self._format_bytes(size)}</td>
                    <td>{a.get('count', 0)}</td>
                    <td>{self._bar_html(size, max_size, 'bar-blue')}</td>
                </tr>"""

            table = f"""
            <table>
                <tr><th>Location</th><th>Size</th><th>Blocks</th><th>Relative</th></tr>
                {rows}
            </table>"""

        return f"""
        <div class="section">
            <h2>Memory Profile</h2>
            <div class="metric-grid">{cards}</div>
            {table}
        </div>"""

    def _io_section(self, io_data: Dict[str, Any]) -> str:
        """Generate the I/O profiling HTML section."""
        disk = io_data.get("system_disk_io", {})
        net = io_data.get("system_network_io", {})

        cards = (
            self._metric_card("Disk Read", self._format_bytes(disk.get("read_bytes", 0))) +
            self._metric_card("Disk Write", self._format_bytes(disk.get("write_bytes", 0))) +
            self._metric_card("Net Sent", self._format_bytes(net.get("bytes_sent", 0))) +
            self._metric_card("Net Recv", self._format_bytes(net.get("bytes_recv", 0)))
        )

        heavy = io_data.get("io_heavy_processes", [])
        table = ""
        if heavy:
            rows = ""
            max_io = max((p.get("total_io_bytes", 0) for p in heavy), default=1) or 1
            for p in heavy[:5]:
                total = p.get("total_io_bytes", 0)
                rows += f"""<tr>
                    <td>{p.get('pid', 0)}</td>
                    <td>{self._esc(p.get('name', '?'))}</td>
                    <td>{self._format_bytes(total)}</td>
                    <td>{self._bar_html(total, max_io, 'bar-blue')}</td>
                </tr>"""

            table = f"""
            <table>
                <tr><th>PID</th><th>Name</th><th>Total I/O</th><th>Relative</th></tr>
                {rows}
            </table>"""

        return f"""
        <div class="section">
            <h2>I/O Profile</h2>
            <div class="metric-grid">{cards}</div>
            {table}
        </div>"""

    def _bottleneck_section(self, bn_data: Dict[str, Any]) -> str:
        """Generate the bottleneck analysis HTML section."""
        bn_type = bn_data.get("bottleneck_type", "UNKNOWN")
        confidence = bn_data.get("confidence", 0)
        cpu_score = bn_data.get("cpu_score", 0)
        io_score = bn_data.get("io_score", 0)
        mem_score = bn_data.get("memory_score", 0)

        cards = (
            self._metric_card("Bottleneck", bn_type) +
            self._metric_card("Confidence", f"{confidence:.0%}")
        )

        scores_html = ""
        for label, score in [("CPU", cpu_score), ("I/O", io_score), ("Memory", mem_score)]:
            color = self._color_class_for_score(score)
            pct = score * 100
            scores_html += f"""
            <div class="score-bar">
                <span class="score-label">{label}</span>
                <div class="score-track">
                    <div class="score-fill {color}" style="width: {pct:.1f}%"></div>
                </div>
                <span class="score-value">{score:.2f}</span>
            </div>"""

        recs = bn_data.get("recommendations", [])
        recs_html = ""
        for rec in recs:
            cls = "recommendation critical" if "CRITICAL" in rec else "recommendation"
            recs_html += f'<div class="{cls}">{self._esc(rec)}</div>'

        return f"""
        <div class="section">
            <h2>Bottleneck Analysis</h2>
            <div class="metric-grid">{cards}</div>
            {scores_html}
            {recs_html}
        </div>"""

    def _benchmark_section(self, bench_data: Any) -> str:
        """Generate the benchmark results HTML section."""
        results = bench_data if isinstance(bench_data, list) else [bench_data]

        content = ""
        for result in results:
            cards = (
                self._metric_card("Benchmark", result.get("name", "unnamed")) +
                self._metric_card("Mean Time", f"{result.get('mean_time', 0):.6f}s") +
                self._metric_card("Median Time", f"{result.get('median_time', 0):.6f}s") +
                self._metric_card("Std Dev", f"{result.get('std_dev', 0):.6f}s")
            )
            content += f'<div class="metric-grid">{cards}</div>'

        return f"""
        <div class="section">
            <h2>Benchmark Results</h2>
            {content}
        </div>"""

    def _comparison_section(self, comp_data: Dict[str, Any]) -> str:
        """Generate the comparison results HTML section."""
        overall = comp_data.get("overall_improvement", 0)
        status_class = "status-improved" if overall > 0 else (
            "status-regressed" if overall < 0 else "status-unchanged"
        )

        cards = (
            self._metric_card("Baseline", comp_data.get("baseline_label", "baseline")) +
            self._metric_card("Optimized", comp_data.get("optimized_label", "optimized")) +
            self._metric_card("Overall Change", f"{overall:+.1f}%")
        )

        metrics = comp_data.get("metrics", [])
        table = ""
        if metrics:
            rows = ""
            for m in metrics:
                improved = m.get("improved", False)
                regressed = m.get("is_regression", False)
                if improved:
                    cls = "status-improved"
                    status = "IMPROVED"
                elif regressed:
                    cls = "status-regressed"
                    status = "REGRESSED"
                else:
                    cls = "status-unchanged"
                    status = "UNCHANGED"

                rows += f"""<tr>
                    <td>{self._esc(m.get('metric_name', '?'))}</td>
                    <td>{m.get('baseline_value', 0):.4f}</td>
                    <td>{m.get('optimized_value', 0):.4f}</td>
                    <td>{m.get('percentage_change', 0):+.1f}%</td>
                    <td class="{cls}">{status}</td>
                </tr>"""

            table = f"""
            <table>
                <tr><th>Metric</th><th>Baseline</th><th>Optimized</th><th>Change</th><th>Status</th></tr>
                {rows}
            </table>"""

        return f"""
        <div class="section">
            <h2>Comparison Report</h2>
            <div class="metric-grid">{cards}</div>
            {table}
        </div>"""

    def _statistics_section(self, stats_data: Dict[str, Any]) -> str:
        """Generate the statistical analysis HTML section."""
        cards = (
            self._metric_card("Mean", f"{stats_data.get('mean', 0):.6f}") +
            self._metric_card("Median", f"{stats_data.get('median', 0):.6f}") +
            self._metric_card("Std Dev", f"{stats_data.get('std_dev', 0):.6f}") +
            self._metric_card("P95", f"{stats_data.get('p95', 0):.6f}") +
            self._metric_card("P99", f"{stats_data.get('p99', 0):.6f}") +
            self._metric_card("Outliers", str(stats_data.get("outlier_count", 0)))
        )

        ci = stats_data.get("confidence_interval_95", [0, 0])
        ci_text = ""
        if isinstance(ci, (list, tuple)) and len(ci) == 2:
            ci_text = f"<p><strong>95% Confidence Interval:</strong> [{ci[0]:.6f}, {ci[1]:.6f}]</p>"

        return f"""
        <div class="section">
            <h2>Statistical Analysis</h2>
            <div class="metric-grid">{cards}</div>
            {ci_text}
        </div>"""
