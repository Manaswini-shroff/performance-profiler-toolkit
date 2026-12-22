"""Bottleneck detection module for identifying CPU-bound, I/O-bound, and memory-bound issues.

Analyzes CPU, memory, and I/O profiling results to classify the primary
bottleneck type with a confidence score and actionable recommendations.
"""

import enum
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


class BottleneckType(enum.Enum):
    """Classification of system bottleneck types."""
    CPU_BOUND = "CPU_BOUND"
    IO_BOUND = "IO_BOUND"
    MEMORY_BOUND = "MEMORY_BOUND"
    BALANCED = "BALANCED"
    UNKNOWN = "UNKNOWN"


@dataclass
class BottleneckAnalysis:
    """Result of a bottleneck analysis.

    Attributes:
        bottleneck_type: The classified bottleneck type.
        confidence: Confidence score from 0.0 to 1.0.
        cpu_score: Normalized CPU pressure score (0.0 to 1.0).
        io_score: Normalized I/O pressure score (0.0 to 1.0).
        memory_score: Normalized memory pressure score (0.0 to 1.0).
        recommendations: List of actionable recommendations.
        details: Additional analysis details as key-value pairs.
    """
    bottleneck_type: BottleneckType = BottleneckType.UNKNOWN
    confidence: float = 0.0
    cpu_score: float = 0.0
    io_score: float = 0.0
    memory_score: float = 0.0
    recommendations: List[str] = field(default_factory=list)
    details: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        """Serialize the bottleneck analysis to a dictionary."""
        return {
            "bottleneck_type": self.bottleneck_type.value,
            "confidence": self.confidence,
            "cpu_score": self.cpu_score,
            "io_score": self.io_score,
            "memory_score": self.memory_score,
            "recommendations": self.recommendations,
            "details": self.details,
        }


class BottleneckDetector:
    """Identifies system bottlenecks from profiling data.

    Takes CPU usage, memory usage, and I/O metrics to classify whether
    the system is CPU-bound, I/O-bound, memory-bound, or balanced.
    Provides confidence scores and actionable optimization recommendations.

    Example:
        >>> detector = BottleneckDetector()
        >>> analysis = detector.analyze(
        ...     cpu_percent=92.0,
        ...     memory_percent=45.0,
        ...     io_wait_percent=5.0,
        ...     disk_read_rate=1024,
        ...     disk_write_rate=512,
        ... )
        >>> print(analysis.bottleneck_type)
        BottleneckType.CPU_BOUND
    """

    # Thresholds for bottleneck classification
    CPU_HIGH_THRESHOLD = 80.0
    CPU_MODERATE_THRESHOLD = 50.0
    IO_HIGH_THRESHOLD = 40.0
    IO_MODERATE_THRESHOLD = 20.0
    MEMORY_HIGH_THRESHOLD = 80.0
    MEMORY_MODERATE_THRESHOLD = 60.0

    def analyze(
        self,
        cpu_percent: float = 0.0,
        memory_percent: float = 0.0,
        io_wait_percent: float = 0.0,
        disk_read_rate: float = 0.0,
        disk_write_rate: float = 0.0,
        network_send_rate: float = 0.0,
        network_recv_rate: float = 0.0,
        memory_delta_bytes: int = 0,
        total_memory_bytes: int = 0,
        available_memory_bytes: int = 0,
    ) -> BottleneckAnalysis:
        """Analyze system metrics to identify the primary bottleneck.

        Uses a scoring system to evaluate CPU, I/O, and memory pressure,
        then classifies the bottleneck type based on which score is highest.

        Args:
            cpu_percent: CPU utilization percentage (0-100).
            memory_percent: Memory utilization percentage (0-100).
            io_wait_percent: I/O wait time percentage (0-100).
            disk_read_rate: Disk read throughput in bytes/sec.
            disk_write_rate: Disk write throughput in bytes/sec.
            network_send_rate: Network send throughput in bytes/sec.
            network_recv_rate: Network receive throughput in bytes/sec.
            memory_delta_bytes: Net change in memory usage.
            total_memory_bytes: Total physical memory in bytes.
            available_memory_bytes: Available physical memory in bytes.

        Returns:
            BottleneckAnalysis with type, confidence, scores, and recommendations.
        """
        # Calculate normalized scores (0.0 to 1.0)
        cpu_score = self._compute_cpu_score(cpu_percent)
        io_score = self._compute_io_score(
            io_wait_percent, disk_read_rate, disk_write_rate,
            network_send_rate, network_recv_rate
        )
        memory_score = self._compute_memory_score(
            memory_percent, memory_delta_bytes,
            total_memory_bytes, available_memory_bytes
        )

        # Classify bottleneck type
        bottleneck_type, confidence = self._classify(
            cpu_score, io_score, memory_score
        )

        # Generate recommendations
        recommendations = self._generate_recommendations(
            bottleneck_type, cpu_percent, memory_percent,
            io_wait_percent, cpu_score, io_score, memory_score
        )

        details = {
            "cpu_percent": cpu_percent,
            "memory_percent": memory_percent,
            "io_wait_percent": io_wait_percent,
            "disk_total_rate": disk_read_rate + disk_write_rate,
            "network_total_rate": network_send_rate + network_recv_rate,
        }

        return BottleneckAnalysis(
            bottleneck_type=bottleneck_type,
            confidence=confidence,
            cpu_score=cpu_score,
            io_score=io_score,
            memory_score=memory_score,
            recommendations=recommendations,
            details=details,
        )

    def _compute_cpu_score(self, cpu_percent: float) -> float:
        """Compute a normalized CPU pressure score.

        Args:
            cpu_percent: CPU utilization percentage.

        Returns:
            Score from 0.0 to 1.0 indicating CPU pressure level.
        """
        return min(cpu_percent / 100.0, 1.0)

    def _compute_io_score(
        self,
        io_wait_percent: float,
        disk_read_rate: float,
        disk_write_rate: float,
        network_send_rate: float,
        network_recv_rate: float,
    ) -> float:
        """Compute a normalized I/O pressure score.

        Combines I/O wait percentage with disk and network throughput
        to estimate overall I/O pressure.

        Args:
            io_wait_percent: I/O wait percentage.
            disk_read_rate: Disk read bytes/sec.
            disk_write_rate: Disk write bytes/sec.
            network_send_rate: Network send bytes/sec.
            network_recv_rate: Network receive bytes/sec.

        Returns:
            Score from 0.0 to 1.0 indicating I/O pressure level.
        """
        # I/O wait is the primary indicator
        io_wait_score = min(io_wait_percent / 100.0, 1.0)

        # High disk throughput contributes to I/O pressure
        # Normalize assuming 500 MB/s is saturated
        disk_total = disk_read_rate + disk_write_rate
        disk_score = min(disk_total / (500 * 1024 * 1024), 1.0)

        # High network throughput contributes to I/O pressure
        # Normalize assuming 1 Gbps (125 MB/s) is saturated
        net_total = network_send_rate + network_recv_rate
        net_score = min(net_total / (125 * 1024 * 1024), 1.0)

        # Weighted combination: I/O wait is most significant
        return min(
            io_wait_score * 0.6 + disk_score * 0.25 + net_score * 0.15,
            1.0,
        )

    def _compute_memory_score(
        self,
        memory_percent: float,
        memory_delta_bytes: int,
        total_memory_bytes: int,
        available_memory_bytes: int,
    ) -> float:
        """Compute a normalized memory pressure score.

        Args:
            memory_percent: Memory utilization percentage.
            memory_delta_bytes: Net change in memory usage.
            total_memory_bytes: Total system memory.
            available_memory_bytes: Available system memory.

        Returns:
            Score from 0.0 to 1.0 indicating memory pressure level.
        """
        usage_score = min(memory_percent / 100.0, 1.0)

        # Growing memory usage indicates potential leak pressure
        growth_score = 0.0
        if total_memory_bytes > 0 and memory_delta_bytes > 0:
            growth_score = min(
                memory_delta_bytes / (total_memory_bytes * 0.1), 1.0
            )

        # Low available memory indicates pressure
        avail_score = 0.0
        if total_memory_bytes > 0 and available_memory_bytes > 0:
            avail_ratio = available_memory_bytes / total_memory_bytes
            avail_score = max(1.0 - avail_ratio, 0.0)

        return min(
            usage_score * 0.5 + growth_score * 0.25 + avail_score * 0.25,
            1.0,
        )

    def _classify(
        self,
        cpu_score: float,
        io_score: float,
        memory_score: float,
    ) -> tuple:
        """Classify the bottleneck type based on scores.

        Args:
            cpu_score: CPU pressure score (0-1).
            io_score: I/O pressure score (0-1).
            memory_score: Memory pressure score (0-1).

        Returns:
            Tuple of (BottleneckType, confidence_score).
        """
        scores = {
            BottleneckType.CPU_BOUND: cpu_score,
            BottleneckType.IO_BOUND: io_score,
            BottleneckType.MEMORY_BOUND: memory_score,
        }

        max_type = max(scores, key=scores.get)  # type: ignore[arg-type]
        max_score = scores[max_type]

        # Check if scores are close (balanced system)
        score_values = sorted(scores.values(), reverse=True)
        if len(score_values) >= 2:
            spread = score_values[0] - score_values[1]
        else:
            spread = 1.0

        # If the top score is very low, it's balanced
        if max_score < 0.2:
            return BottleneckType.BALANCED, 0.9

        # If scores are very close, classify as balanced
        if spread < 0.1 and max_score < 0.5:
            return BottleneckType.BALANCED, 0.7

        # Confidence is based on how dominant the top score is
        if spread > 0.3:
            confidence = min(0.6 + spread, 0.95)
        elif spread > 0.15:
            confidence = 0.5 + spread
        else:
            confidence = 0.4 + spread

        return max_type, round(confidence, 2)

    def _generate_recommendations(
        self,
        bottleneck_type: BottleneckType,
        cpu_percent: float,
        memory_percent: float,
        io_wait_percent: float,
        cpu_score: float,
        io_score: float,
        memory_score: float,
    ) -> List[str]:
        """Generate actionable recommendations based on the bottleneck type.

        Args:
            bottleneck_type: Classified bottleneck type.
            cpu_percent: CPU utilization percentage.
            memory_percent: Memory utilization percentage.
            io_wait_percent: I/O wait percentage.
            cpu_score: CPU pressure score.
            io_score: I/O pressure score.
            memory_score: Memory pressure score.

        Returns:
            List of recommendation strings.
        """
        recommendations: List[str] = []

        if bottleneck_type == BottleneckType.CPU_BOUND:
            recommendations.extend([
                "Profile CPU-intensive functions to identify hotspots.",
                "Consider algorithmic optimizations to reduce computational complexity.",
                "Evaluate parallelization opportunities using multiprocessing or threading.",
                "Check for unnecessary computations or redundant calculations.",
                "Consider using compiled extensions (Cython, C) for critical paths.",
            ])
            if cpu_percent > 95:
                recommendations.append(
                    "CRITICAL: CPU is near 100%. Immediate optimization required."
                )

        elif bottleneck_type == BottleneckType.IO_BOUND:
            recommendations.extend([
                "Use asynchronous I/O or I/O multiplexing to reduce wait times.",
                "Implement caching to reduce disk or network reads.",
                "Consider buffered I/O or batch operations to reduce syscall overhead.",
                "Evaluate if data can be compressed to reduce I/O volume.",
                "Check for unnecessary file operations or redundant network calls.",
            ])
            if io_wait_percent > 60:
                recommendations.append(
                    "CRITICAL: High I/O wait. Consider SSD upgrade or I/O redesign."
                )

        elif bottleneck_type == BottleneckType.MEMORY_BOUND:
            recommendations.extend([
                "Profile memory allocations to find the largest consumers.",
                "Check for memory leaks using snapshot comparison.",
                "Consider using generators instead of lists for large datasets.",
                "Evaluate data structure choices for memory efficiency.",
                "Implement object pooling for frequently allocated/freed objects.",
            ])
            if memory_percent > 90:
                recommendations.append(
                    "CRITICAL: Memory usage is very high. Risk of OOM errors."
                )

        elif bottleneck_type == BottleneckType.BALANCED:
            recommendations.extend([
                "System resources are well balanced. No single bottleneck detected.",
                "Consider overall architectural optimizations.",
                "Monitor for changes under different workloads.",
            ])

        return recommendations

    def analyze_from_profiling_data(
        self,
        cpu_profiling_result: Optional[Dict[str, Any]] = None,
        memory_profiling_result: Optional[Dict[str, Any]] = None,
        io_profiling_result: Optional[Dict[str, Any]] = None,
    ) -> BottleneckAnalysis:
        """Analyze bottlenecks from profiling result dictionaries.

        Convenience method that extracts metrics from profiling result dicts
        and delegates to analyze().

        Args:
            cpu_profiling_result: CPU profiling result dict with 'total_time'.
            memory_profiling_result: Memory profiling result dict with memory stats.
            io_profiling_result: I/O profiling result dict with I/O rates.

        Returns:
            BottleneckAnalysis from the extracted metrics.
        """
        cpu_percent = 0.0
        memory_percent = 0.0
        io_wait_percent = 0.0
        disk_read_rate = 0.0
        disk_write_rate = 0.0

        if cpu_profiling_result:
            # Estimate CPU intensity from total time vs wall time
            total_time = cpu_profiling_result.get("total_time", 0)
            if total_time > 0:
                cpu_percent = min(total_time * 100, 100.0)

        if memory_profiling_result:
            peak = memory_profiling_result.get("peak_memory", 0)
            # Rough estimate: use virtual memory percent from psutil if available
            import psutil
            vm = psutil.virtual_memory()
            if vm.total > 0:
                memory_percent = (peak / vm.total) * 100.0
            memory_percent = min(memory_percent, 100.0)

        if io_profiling_result:
            disk_io = io_profiling_result.get("system_disk_io", {})
            disk_read_rate = disk_io.get("read_rate", 0.0)
            disk_write_rate = disk_io.get("write_rate", 0.0)
            # Estimate I/O wait from the ratio of I/O time to total time
            total_io = disk_read_rate + disk_write_rate
            if total_io > 10 * 1024 * 1024:  # > 10 MB/s
                io_wait_percent = min(total_io / (500 * 1024 * 1024) * 100, 100)

        return self.analyze(
            cpu_percent=cpu_percent,
            memory_percent=memory_percent,
            io_wait_percent=io_wait_percent,
            disk_read_rate=disk_read_rate,
            disk_write_rate=disk_write_rate,
        )
