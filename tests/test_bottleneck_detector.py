"""Tests for the bottleneck detector module."""

import pytest

from src.analyzer.bottleneck_detector import (
    BottleneckDetector,
    BottleneckAnalysis,
    BottleneckType,
)


class TestBottleneckDetector:
    """Tests for BottleneckDetector class."""

    def setup_method(self) -> None:
        """Set up test fixtures."""
        self.detector = BottleneckDetector()

    def test_cpu_bound_detection(self) -> None:
        """High CPU with low I/O should be classified as CPU_BOUND."""
        analysis = self.detector.analyze(
            cpu_percent=95.0,
            memory_percent=30.0,
            io_wait_percent=2.0,
        )

        assert isinstance(analysis, BottleneckAnalysis)
        assert analysis.bottleneck_type == BottleneckType.CPU_BOUND
        assert analysis.confidence > 0.0
        assert analysis.cpu_score > analysis.io_score
        assert analysis.cpu_score > analysis.memory_score

    def test_io_bound_detection(self) -> None:
        """High I/O wait with low CPU should be classified as IO_BOUND."""
        analysis = self.detector.analyze(
            cpu_percent=15.0,
            memory_percent=30.0,
            io_wait_percent=70.0,
        )

        assert analysis.bottleneck_type == BottleneckType.IO_BOUND
        assert analysis.io_score > analysis.cpu_score

    def test_memory_bound_detection(self) -> None:
        """High memory usage with low CPU and I/O should be MEMORY_BOUND."""
        analysis = self.detector.analyze(
            cpu_percent=20.0,
            memory_percent=95.0,
            io_wait_percent=5.0,
        )

        assert analysis.bottleneck_type == BottleneckType.MEMORY_BOUND
        assert analysis.memory_score > analysis.cpu_score
        assert analysis.memory_score > analysis.io_score

    def test_balanced_detection(self) -> None:
        """Low usage across all resources should be classified as BALANCED."""
        analysis = self.detector.analyze(
            cpu_percent=10.0,
            memory_percent=15.0,
            io_wait_percent=5.0,
        )

        assert analysis.bottleneck_type == BottleneckType.BALANCED

    def test_recommendations_generated(self) -> None:
        """Recommendations should be generated for each bottleneck type."""
        analysis = self.detector.analyze(cpu_percent=90.0)
        assert len(analysis.recommendations) > 0

        analysis = self.detector.analyze(io_wait_percent=60.0)
        assert len(analysis.recommendations) > 0

        analysis = self.detector.analyze(memory_percent=90.0)
        assert len(analysis.recommendations) > 0

    def test_critical_cpu_recommendation(self) -> None:
        """Very high CPU should trigger a CRITICAL recommendation."""
        analysis = self.detector.analyze(cpu_percent=98.0)
        critical = [r for r in analysis.recommendations if "CRITICAL" in r]
        assert len(critical) > 0

    def test_critical_io_recommendation(self) -> None:
        """Very high I/O wait should trigger a CRITICAL recommendation."""
        analysis = self.detector.analyze(io_wait_percent=65.0)
        critical = [r for r in analysis.recommendations if "CRITICAL" in r]
        assert len(critical) > 0

    def test_critical_memory_recommendation(self) -> None:
        """Very high memory should trigger a CRITICAL recommendation."""
        analysis = self.detector.analyze(memory_percent=95.0)
        critical = [r for r in analysis.recommendations if "CRITICAL" in r]
        assert len(critical) > 0

    def test_confidence_range(self) -> None:
        """Confidence should be between 0 and 1."""
        analysis = self.detector.analyze(cpu_percent=70.0, memory_percent=50.0)
        assert 0.0 <= analysis.confidence <= 1.0

    def test_scores_normalized(self) -> None:
        """All scores should be between 0 and 1."""
        analysis = self.detector.analyze(
            cpu_percent=50.0,
            memory_percent=50.0,
            io_wait_percent=50.0,
        )
        assert 0.0 <= analysis.cpu_score <= 1.0
        assert 0.0 <= analysis.io_score <= 1.0
        assert 0.0 <= analysis.memory_score <= 1.0

    def test_to_dict_serialization(self) -> None:
        """to_dict should return a serializable dictionary."""
        analysis = self.detector.analyze(cpu_percent=80.0)
        d = analysis.to_dict()

        assert isinstance(d, dict)
        assert "bottleneck_type" in d
        assert "confidence" in d
        assert "cpu_score" in d
        assert "recommendations" in d
        assert isinstance(d["bottleneck_type"], str)

    def test_zero_input_handled(self) -> None:
        """All-zero inputs should not raise errors."""
        analysis = self.detector.analyze(
            cpu_percent=0.0,
            memory_percent=0.0,
            io_wait_percent=0.0,
        )
        assert analysis.bottleneck_type == BottleneckType.BALANCED

    def test_details_populated(self) -> None:
        """Analysis details should include input metrics."""
        analysis = self.detector.analyze(
            cpu_percent=50.0,
            memory_percent=40.0,
            io_wait_percent=20.0,
        )
        assert "cpu_percent" in analysis.details
        assert "memory_percent" in analysis.details
        assert analysis.details["cpu_percent"] == 50.0

    def test_disk_io_contributes_to_io_score(self) -> None:
        """High disk I/O rates should increase the I/O score."""
        low_io = self.detector.analyze(disk_read_rate=0, disk_write_rate=0)
        high_io = self.detector.analyze(
            disk_read_rate=200 * 1024 * 1024,  # 200 MB/s
            disk_write_rate=100 * 1024 * 1024,  # 100 MB/s
        )
        assert high_io.io_score > low_io.io_score
