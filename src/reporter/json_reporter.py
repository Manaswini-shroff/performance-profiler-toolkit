"""JSON report generator for profiling results.

Generates machine-readable JSON reports with metadata including timestamp,
system information, and profiler version. Provides a documented schema
for downstream consumption.
"""

import json
import platform
import time
from typing import Any, Dict, Optional

import psutil


# JSON Report Schema Documentation
REPORT_SCHEMA = {
    "description": "Performance Profiler Toolkit JSON Report Schema",
    "version": "1.0.0",
    "fields": {
        "metadata": {
            "description": "Report metadata including timestamp and system info",
            "fields": {
                "timestamp": "ISO 8601 timestamp of report generation",
                "timestamp_unix": "Unix timestamp of report generation",
                "profiler_version": "Version of the profiler toolkit",
                "system_info": {
                    "platform": "Operating system platform",
                    "platform_version": "OS version string",
                    "architecture": "CPU architecture",
                    "processor": "Processor description",
                    "cpu_count": "Number of logical CPUs",
                    "total_memory_bytes": "Total physical memory in bytes",
                    "python_version": "Python interpreter version",
                },
            },
        },
        "cpu": "CPU profiling results (ProfilingResult.to_dict())",
        "memory": "Memory profiling results (MemoryProfilingResult.to_dict())",
        "io": "I/O profiling results (IOProfilingResult.to_dict())",
        "bottleneck": "Bottleneck analysis (BottleneckAnalysis.to_dict())",
        "benchmark": "Benchmark results (BenchmarkResult.to_dict())",
        "comparison": "Comparison report (ComparisonReport.to_dict())",
        "statistics": "Statistical summary (StatsSummary.to_dict())",
    },
}


class JSONReporter:
    """JSON report generator for profiling results.

    Serializes all profiling, analysis, and benchmark results into a
    structured JSON document with metadata and system information.

    Example:
        >>> reporter = JSONReporter()
        >>> json_str = reporter.generate(profiling_data)
        >>> reporter.save(json_str, "report.json")
    """

    VERSION = "1.0.0"

    def generate(
        self,
        data: Dict[str, Any],
        pretty: bool = True,
        include_schema: bool = False,
    ) -> str:
        """Generate a JSON report from profiling data.

        Args:
            data: Dictionary containing profiling results with optional keys:
                  'cpu', 'memory', 'io', 'bottleneck', 'benchmark',
                  'comparison', 'statistics', 'system_info'.
            pretty: If True, format JSON with indentation. Defaults to True.
            include_schema: If True, include the report schema in the output.

        Returns:
            JSON string containing the report.
        """
        report: Dict[str, Any] = {
            "metadata": self._build_metadata(),
        }

        # Include each section if present in the input data
        for key in [
            "cpu", "memory", "io", "bottleneck", "benchmark",
            "comparison", "statistics", "system_info",
        ]:
            if key in data:
                report[key] = data[key]

        if include_schema:
            report["_schema"] = REPORT_SCHEMA

        indent = 2 if pretty else None
        return json.dumps(report, indent=indent, default=self._json_serializer)

    def save(self, json_content: str, filepath: str) -> None:
        """Save the JSON report to a file.

        Args:
            json_content: The JSON content string.
            filepath: Path to the output file.
        """
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(json_content)

    def load(self, filepath: str) -> Dict[str, Any]:
        """Load a JSON report from a file.

        Args:
            filepath: Path to the JSON report file.

        Returns:
            Parsed dictionary from the JSON file.
        """
        with open(filepath, "r", encoding="utf-8") as f:
            return json.load(f)

    def _build_metadata(self) -> Dict[str, Any]:
        """Build the metadata section with timestamp and system info.

        Returns:
            Dictionary with report metadata.
        """
        vm = psutil.virtual_memory()

        return {
            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            "timestamp_unix": time.time(),
            "profiler_version": self.VERSION,
            "system_info": {
                "platform": platform.system(),
                "platform_version": platform.version(),
                "architecture": platform.machine(),
                "processor": platform.processor(),
                "cpu_count": psutil.cpu_count(logical=True),
                "cpu_count_physical": psutil.cpu_count(logical=False),
                "total_memory_bytes": vm.total,
                "available_memory_bytes": vm.available,
                "python_version": platform.python_version(),
                "hostname": platform.node(),
            },
        }

    @staticmethod
    def _json_serializer(obj: Any) -> Any:
        """Custom JSON serializer for objects not natively serializable.

        Handles dataclasses, sets, bytes, and other common types.

        Args:
            obj: Object to serialize.

        Returns:
            JSON-serializable representation of the object.

        Raises:
            TypeError: If the object cannot be serialized.
        """
        if hasattr(obj, "to_dict"):
            return obj.to_dict()
        if hasattr(obj, "__dataclass_fields__"):
            from dataclasses import asdict
            return asdict(obj)
        if isinstance(obj, set):
            return list(obj)
        if isinstance(obj, bytes):
            return obj.decode("utf-8", errors="replace")
        if hasattr(obj, "isoformat"):
            return obj.isoformat()
        raise TypeError(f"Object of type {type(obj).__name__} is not JSON serializable")

    @staticmethod
    def get_schema() -> Dict[str, Any]:
        """Return the JSON report schema documentation.

        Returns:
            Schema dictionary describing the report format.
        """
        return REPORT_SCHEMA
