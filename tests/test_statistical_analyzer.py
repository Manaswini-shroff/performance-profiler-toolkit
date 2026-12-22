"""Tests for the statistical analyzer module."""

import math

import pytest

from src.analyzer.statistical_analyzer import StatisticalAnalyzer, StatsSummary


class TestStatisticalAnalyzer:
    """Tests for StatisticalAnalyzer class."""

    def setup_method(self) -> None:
        """Set up test data."""
        self.data = [1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 10.0]
        self.analyzer = StatisticalAnalyzer(self.data)

    def test_mean_known_data(self) -> None:
        """Mean of [1..10] should be 5.5."""
        assert self.analyzer.mean() == pytest.approx(5.5)

    def test_mean_single_value(self) -> None:
        """Mean of a single value should be that value."""
        a = StatisticalAnalyzer([42.0])
        assert a.mean() == pytest.approx(42.0)

    def test_mean_empty_raises(self) -> None:
        """Mean of empty data should raise ValueError."""
        a = StatisticalAnalyzer([])
        with pytest.raises(ValueError, match="empty"):
            a.mean()

    def test_median_even_count(self) -> None:
        """Median of even-count data should be average of two middle values."""
        # [1..10] -> median = (5+6)/2 = 5.5
        assert self.analyzer.median() == pytest.approx(5.5)

    def test_median_odd_count(self) -> None:
        """Median of odd-count data should be the middle value."""
        a = StatisticalAnalyzer([1.0, 2.0, 3.0, 4.0, 5.0])
        assert a.median() == pytest.approx(3.0)

    def test_median_empty_raises(self) -> None:
        """Median of empty data should raise ValueError."""
        a = StatisticalAnalyzer([])
        with pytest.raises(ValueError, match="empty"):
            a.median()

    def test_percentile_0(self) -> None:
        """P0 should return the minimum value."""
        assert self.analyzer.percentile(0) == pytest.approx(1.0)

    def test_percentile_100(self) -> None:
        """P100 should return the maximum value."""
        assert self.analyzer.percentile(100) == pytest.approx(10.0)

    def test_percentile_50_equals_median(self) -> None:
        """P50 should equal the median."""
        assert self.analyzer.percentile(50) == pytest.approx(self.analyzer.median())

    def test_percentile_95(self) -> None:
        """P95 should be close to the high end of the data."""
        p95 = self.analyzer.percentile(95)
        assert 9.0 <= p95 <= 10.0

    def test_percentile_out_of_range_raises(self) -> None:
        """Percentile outside [0, 100] should raise ValueError."""
        with pytest.raises(ValueError, match="between 0 and 100"):
            self.analyzer.percentile(101)
        with pytest.raises(ValueError, match="between 0 and 100"):
            self.analyzer.percentile(-1)

    def test_percentile_empty_raises(self) -> None:
        """Percentile of empty data should raise ValueError."""
        a = StatisticalAnalyzer([])
        with pytest.raises(ValueError, match="empty"):
            a.percentile(50)

    def test_std_dev_known_data(self) -> None:
        """Standard deviation of [1..10] should match expected value."""
        expected = math.sqrt(
            sum((x - 5.5) ** 2 for x in self.data) / (len(self.data) - 1)
        )
        assert self.analyzer.std_dev() == pytest.approx(expected, rel=1e-6)

    def test_std_dev_population(self) -> None:
        """Population std dev (ddof=0) should be smaller than sample std dev."""
        pop_sd = self.analyzer.std_dev(ddof=0)
        sample_sd = self.analyzer.std_dev(ddof=1)
        assert pop_sd < sample_sd

    def test_variance_known_data(self) -> None:
        """Variance should be std_dev squared."""
        var = self.analyzer.variance()
        sd = self.analyzer.std_dev()
        assert var == pytest.approx(sd ** 2, rel=1e-6)

    def test_variance_insufficient_data_raises(self) -> None:
        """Variance with ddof=1 and only 1 data point should raise ValueError."""
        a = StatisticalAnalyzer([5.0])
        with pytest.raises(ValueError, match="data points"):
            a.variance(ddof=1)

    def test_confidence_interval_95(self) -> None:
        """95% CI should contain the mean."""
        ci = self.analyzer.confidence_interval(0.95)
        m = self.analyzer.mean()
        assert ci[0] <= m <= ci[1]
        assert ci[0] < ci[1]

    def test_confidence_interval_99(self) -> None:
        """99% CI should be wider than 95% CI."""
        ci_95 = self.analyzer.confidence_interval(0.95)
        ci_99 = self.analyzer.confidence_interval(0.99)
        width_95 = ci_95[1] - ci_95[0]
        width_99 = ci_99[1] - ci_99[0]
        assert width_99 > width_95

    def test_confidence_interval_invalid_raises(self) -> None:
        """Invalid confidence level should raise ValueError."""
        with pytest.raises(ValueError, match="between 0 and 1"):
            self.analyzer.confidence_interval(1.5)

    def test_histogram_bins(self) -> None:
        """Histogram should return the correct number of bins."""
        hist = self.analyzer.histogram(bins=5)
        assert len(hist) == 5

        # Total counts across bins should equal data length
        total = sum(count for _, _, count in hist)
        assert total == len(self.data)

    def test_histogram_single_bin(self) -> None:
        """Histogram with 1 bin should contain all data points."""
        hist = self.analyzer.histogram(bins=1)
        assert len(hist) == 1
        assert hist[0][2] == len(self.data)

    def test_histogram_identical_values(self) -> None:
        """Histogram of identical values should have one bin with all data."""
        a = StatisticalAnalyzer([5.0, 5.0, 5.0])
        hist = a.histogram(bins=3)
        total = sum(count for _, _, count in hist)
        assert total == 3

    def test_histogram_empty_raises(self) -> None:
        """Histogram of empty data should raise ValueError."""
        a = StatisticalAnalyzer([])
        with pytest.raises(ValueError, match="empty"):
            a.histogram()

    def test_detect_outliers_iqr(self) -> None:
        """IQR method should detect obvious outliers."""
        data_with_outlier = [1.0, 2.0, 2.5, 3.0, 3.5, 4.0, 4.5, 5.0, 100.0]
        a = StatisticalAnalyzer(data_with_outlier)
        outliers = a.detect_outliers(method="iqr")
        assert 100.0 in outliers

    def test_detect_outliers_zscore(self) -> None:
        """Z-score method should detect obvious outliers."""
        data_with_outlier = [1.0, 2.0, 2.5, 3.0, 3.5, 4.0, 4.5, 5.0, 100.0]
        a = StatisticalAnalyzer(data_with_outlier)
        outliers = a.detect_outliers(method="zscore")
        assert 100.0 in outliers

    def test_detect_outliers_no_outliers(self) -> None:
        """Normal data should have no outliers."""
        a = StatisticalAnalyzer([1.0, 1.1, 1.2, 1.0, 1.1, 1.3, 1.0, 1.2])
        outliers = a.detect_outliers(method="iqr")
        assert len(outliers) == 0

    def test_detect_outliers_unknown_method_raises(self) -> None:
        """Unknown method should raise ValueError."""
        with pytest.raises(ValueError, match="Unknown"):
            self.analyzer.detect_outliers(method="invalid")

    def test_summary_all_fields(self) -> None:
        """summary() should return a StatsSummary with all fields populated."""
        summary = self.analyzer.summary()

        assert isinstance(summary, StatsSummary)
        assert summary.count == 10
        assert summary.mean == pytest.approx(5.5)
        assert summary.median == pytest.approx(5.5)
        assert summary.std_dev > 0
        assert summary.variance > 0
        assert summary.min_val == 1.0
        assert summary.max_val == 10.0
        assert summary.p50 == pytest.approx(5.5)
        assert summary.p90 > 0
        assert summary.p95 > 0
        assert summary.p99 > 0
        assert summary.iqr > 0

    def test_summary_to_dict(self) -> None:
        """StatsSummary.to_dict() should return a serializable dict."""
        summary = self.analyzer.summary()
        d = summary.to_dict()

        assert isinstance(d, dict)
        assert "mean" in d
        assert "median" in d
        assert "std_dev" in d
        assert "p95" in d
        assert "confidence_interval_95" in d

    def test_data_setter(self) -> None:
        """Setting new data should invalidate cached sorted data."""
        a = StatisticalAnalyzer([1.0, 2.0, 3.0])
        assert a.mean() == pytest.approx(2.0)

        a.data = [10.0, 20.0, 30.0]
        assert a.mean() == pytest.approx(20.0)
