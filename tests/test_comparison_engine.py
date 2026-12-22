"""Tests for the comparison engine module."""

import pytest

from src.analyzer.comparison_engine import (
    ComparisonEngine,
    ComparisonReport,
    MetricComparison,
)


class TestComparisonEngine:
    """Tests for ComparisonEngine class."""

    def setup_method(self) -> None:
        """Set up test fixtures."""
        self.engine = ComparisonEngine()

    def test_improvement_detection(self) -> None:
        """Lower values in lower-is-better metrics should be improvements."""
        baseline = {"total_time": 2.0, "peak_memory": 1024000}
        optimized = {"total_time": 1.5, "peak_memory": 800000}

        report = self.engine.compare(baseline, optimized)

        assert isinstance(report, ComparisonReport)
        assert len(report.improvements) > 0
        assert len(report.regressions) == 0

        # total_time should show improvement
        time_metric = next(
            m for m in report.metrics if m.metric_name == "total_time"
        )
        assert time_metric.improved is True
        assert time_metric.percentage_change < 0  # Decreased

    def test_regression_detection(self) -> None:
        """Higher values in lower-is-better metrics should be regressions."""
        baseline = {"total_time": 1.0, "peak_memory": 500000}
        optimized = {"total_time": 2.0, "peak_memory": 900000}

        report = self.engine.compare(baseline, optimized)

        assert len(report.regressions) > 0
        assert len(report.improvements) == 0

        time_metric = next(
            m for m in report.metrics if m.metric_name == "total_time"
        )
        assert time_metric.is_regression is True
        assert time_metric.percentage_change > 0  # Increased (bad)

    def test_mixed_results(self) -> None:
        """Some metrics improving and some regressing should be detected."""
        baseline = {"total_time": 2.0, "peak_memory": 500000}
        optimized = {"total_time": 1.0, "peak_memory": 800000}

        report = self.engine.compare(baseline, optimized)

        assert len(report.improvements) > 0
        assert len(report.regressions) > 0

    def test_no_change_detection(self) -> None:
        """Identical values should be classified as unchanged."""
        baseline = {"total_time": 1.0, "peak_memory": 500000}
        optimized = {"total_time": 1.0, "peak_memory": 500000}

        report = self.engine.compare(baseline, optimized)

        assert len(report.unchanged) == 2
        assert len(report.improvements) == 0
        assert len(report.regressions) == 0

    def test_percentage_change_calculation(self) -> None:
        """Percentage change should be calculated correctly."""
        baseline = {"total_time": 2.0}
        optimized = {"total_time": 1.0}

        report = self.engine.compare(baseline, optimized)
        metric = report.metrics[0]

        # (1.0 - 2.0) / 2.0 * 100 = -50%
        assert metric.percentage_change == pytest.approx(-50.0)

    def test_absolute_change_calculation(self) -> None:
        """Absolute change should be optimized - baseline."""
        baseline = {"total_time": 2.0}
        optimized = {"total_time": 1.5}

        report = self.engine.compare(baseline, optimized)
        metric = report.metrics[0]

        assert metric.absolute_change == pytest.approx(-0.5)

    def test_overall_improvement_positive(self) -> None:
        """Overall improvement should be positive for genuine improvements."""
        baseline = {"total_time": 2.0, "duration": 3.0}
        optimized = {"total_time": 1.0, "duration": 1.5}

        report = self.engine.compare(baseline, optimized)
        assert report.overall_improvement > 0

    def test_overall_improvement_negative_for_regression(self) -> None:
        """Overall improvement should be negative for regressions."""
        baseline = {"total_time": 1.0, "duration": 1.0}
        optimized = {"total_time": 2.0, "duration": 3.0}

        report = self.engine.compare(baseline, optimized)
        assert report.overall_improvement < 0

    def test_labels_in_report(self) -> None:
        """Custom labels should appear in the report."""
        report = self.engine.compare(
            {"total_time": 1.0}, {"total_time": 0.5},
            baseline_label="v1.0",
            optimized_label="v2.0",
        )
        assert report.baseline_label == "v1.0"
        assert report.optimized_label == "v2.0"

    def test_summary_generated(self) -> None:
        """Summary string should be non-empty."""
        report = self.engine.compare(
            {"total_time": 2.0}, {"total_time": 1.0}
        )
        assert len(report.summary) > 0

    def test_to_dict_serialization(self) -> None:
        """to_dict should return a serializable dictionary."""
        report = self.engine.compare(
            {"total_time": 2.0, "peak_memory": 1024},
            {"total_time": 1.0, "peak_memory": 512},
        )
        d = report.to_dict()

        assert isinstance(d, dict)
        assert "metrics" in d
        assert "improvements" in d
        assert "regressions" in d
        assert "overall_improvement" in d

    def test_common_metrics_only(self) -> None:
        """Only metrics present in both should be compared."""
        baseline = {"total_time": 2.0, "extra_metric": 100}
        optimized = {"total_time": 1.0, "other_metric": 50}

        report = self.engine.compare(baseline, optimized)

        metric_names = [m.metric_name for m in report.metrics]
        assert "total_time" in metric_names
        assert "extra_metric" not in metric_names
        assert "other_metric" not in metric_names

    def test_zero_baseline_handled(self) -> None:
        """Zero baseline value should not cause division by zero."""
        baseline = {"total_time": 0.0}
        optimized = {"total_time": 1.0}

        report = self.engine.compare(baseline, optimized)
        # Should not raise an error
        assert len(report.metrics) == 1

    def test_compare_multiple_runs_averages(self) -> None:
        """compare_multiple_runs should average metrics across runs."""
        baseline_runs = [
            {"total_time": 2.0},
            {"total_time": 2.2},
            {"total_time": 1.8},
        ]
        optimized_runs = [
            {"total_time": 1.0},
            {"total_time": 1.2},
            {"total_time": 0.8},
        ]

        report = self.engine.compare_multiple_runs(baseline_runs, optimized_runs)

        assert len(report.metrics) == 1
        metric = report.metrics[0]
        # Average baseline = 2.0, average optimized = 1.0
        assert metric.baseline_value == pytest.approx(2.0)
        assert metric.optimized_value == pytest.approx(1.0)

    def test_compare_multiple_runs_significance(self) -> None:
        """compare_multiple_runs should include significance p-values."""
        baseline_runs = [{"total_time": x} for x in [2.0, 2.1, 2.2, 1.9, 2.0]]
        optimized_runs = [{"total_time": x} for x in [1.0, 1.1, 0.9, 1.0, 1.1]]

        report = self.engine.compare_multiple_runs(baseline_runs, optimized_runs)

        metric = report.metrics[0]
        assert metric.significance is not None
        # Should be very significant (p < 0.05)
        assert metric.significance < 0.05

    def test_significance_threshold(self) -> None:
        """Very small changes should be classified as unchanged."""
        baseline = {"total_time": 1.0}
        optimized = {"total_time": 1.005}  # 0.5% change, below 1% threshold

        report = self.engine.compare(baseline, optimized)
        assert len(report.unchanged) == 1
        assert len(report.improvements) == 0

    def test_metric_comparison_to_dict(self) -> None:
        """MetricComparison.to_dict() should serialize correctly."""
        mc = MetricComparison(
            metric_name="total_time",
            baseline_value=2.0,
            optimized_value=1.0,
            absolute_change=-1.0,
            percentage_change=-50.0,
            improved=True,
            is_regression=False,
            significance=0.01,
        )
        d = mc.to_dict()
        assert d["metric_name"] == "total_time"
        assert d["significance"] == 0.01
