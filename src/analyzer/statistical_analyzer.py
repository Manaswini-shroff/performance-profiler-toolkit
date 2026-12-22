"""Statistical analysis module for profiling data.

Provides the StatisticalAnalyzer class with methods for computing mean,
median, percentiles, standard deviation, variance, confidence intervals,
histogram generation, and outlier detection.
"""

import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple


@dataclass
class StatsSummary:
    """Summary of all computed statistics for a data series.

    Attributes:
        count: Number of data points.
        mean: Arithmetic mean.
        median: Median value.
        std_dev: Standard deviation.
        variance: Variance.
        min_val: Minimum value.
        max_val: Maximum value.
        p50: 50th percentile (same as median).
        p90: 90th percentile.
        p95: 95th percentile.
        p99: 99th percentile.
        iqr: Interquartile range (Q3 - Q1).
        confidence_interval_95: 95% confidence interval as (lower, upper).
        outliers: List of outlier values.
    """
    count: int = 0
    mean: float = 0.0
    median: float = 0.0
    std_dev: float = 0.0
    variance: float = 0.0
    min_val: float = 0.0
    max_val: float = 0.0
    p50: float = 0.0
    p90: float = 0.0
    p95: float = 0.0
    p99: float = 0.0
    iqr: float = 0.0
    confidence_interval_95: Tuple[float, float] = (0.0, 0.0)
    outliers: List[float] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        """Serialize the statistics summary to a dictionary."""
        return {
            "count": self.count,
            "mean": self.mean,
            "median": self.median,
            "std_dev": self.std_dev,
            "variance": self.variance,
            "min": self.min_val,
            "max": self.max_val,
            "p50": self.p50,
            "p90": self.p90,
            "p95": self.p95,
            "p99": self.p99,
            "iqr": self.iqr,
            "confidence_interval_95": list(self.confidence_interval_95),
            "outlier_count": len(self.outliers),
        }


class StatisticalAnalyzer:
    """Statistical analyzer for profiling and benchmark data.

    Provides methods for computing common descriptive statistics, percentiles,
    confidence intervals, histograms, and outlier detection on numeric data
    series. Useful for analyzing timing data from benchmarks and profiling.

    Example:
        >>> analyzer = StatisticalAnalyzer([1.2, 1.3, 1.1, 1.4, 1.2, 1.5, 1.3])
        >>> print(analyzer.mean())
        1.2857...
        >>> print(analyzer.percentile(95))
        1.48...
        >>> summary = analyzer.summary()
    """

    def __init__(self, data: Optional[List[float]] = None) -> None:
        """Initialize the StatisticalAnalyzer.

        Args:
            data: Optional list of numeric data points. Can also be set later.
        """
        self._data: List[float] = list(data) if data else []
        self._sorted: Optional[List[float]] = None

    @property
    def data(self) -> List[float]:
        """Return the current data series."""
        return self._data

    @data.setter
    def data(self, value: List[float]) -> None:
        """Set the data series and invalidate cached sorted data."""
        self._data = list(value)
        self._sorted = None

    def _get_sorted(self) -> List[float]:
        """Return a cached sorted copy of the data."""
        if self._sorted is None:
            self._sorted = sorted(self._data)
        return self._sorted

    def mean(self) -> float:
        """Compute the arithmetic mean of the data.

        Returns:
            The arithmetic mean.

        Raises:
            ValueError: If the data series is empty.
        """
        if not self._data:
            raise ValueError("Cannot compute mean of empty data.")
        return sum(self._data) / len(self._data)

    def median(self) -> float:
        """Compute the median of the data.

        Returns:
            The median value.

        Raises:
            ValueError: If the data series is empty.
        """
        if not self._data:
            raise ValueError("Cannot compute median of empty data.")
        sorted_data = self._get_sorted()
        n = len(sorted_data)
        mid = n // 2
        if n % 2 == 0:
            return (sorted_data[mid - 1] + sorted_data[mid]) / 2.0
        return sorted_data[mid]

    def percentile(self, p: float) -> float:
        """Compute the p-th percentile of the data using linear interpolation.

        Args:
            p: Percentile to compute (0-100).

        Returns:
            The p-th percentile value.

        Raises:
            ValueError: If the data is empty or p is out of range.
        """
        if not self._data:
            raise ValueError("Cannot compute percentile of empty data.")
        if not 0 <= p <= 100:
            raise ValueError(f"Percentile must be between 0 and 100, got {p}.")

        sorted_data = self._get_sorted()
        n = len(sorted_data)

        if n == 1:
            return sorted_data[0]

        # Linear interpolation method
        rank = (p / 100.0) * (n - 1)
        lower = int(math.floor(rank))
        upper = int(math.ceil(rank))

        if lower == upper:
            return sorted_data[lower]

        fraction = rank - lower
        return sorted_data[lower] + fraction * (sorted_data[upper] - sorted_data[lower])

    def std_dev(self, ddof: int = 1) -> float:
        """Compute the standard deviation of the data.

        Args:
            ddof: Delta degrees of freedom. Use 1 for sample std dev (default),
                  0 for population std dev.

        Returns:
            The standard deviation.

        Raises:
            ValueError: If the data has insufficient points.
        """
        return math.sqrt(self.variance(ddof=ddof))

    def variance(self, ddof: int = 1) -> float:
        """Compute the variance of the data.

        Args:
            ddof: Delta degrees of freedom. Use 1 for sample variance (default),
                  0 for population variance.

        Returns:
            The variance.

        Raises:
            ValueError: If the data has insufficient points.
        """
        n = len(self._data)
        if n < 1 + ddof:
            raise ValueError(
                f"Need at least {1 + ddof} data points for variance with ddof={ddof}."
            )

        m = self.mean()
        ss = sum((x - m) ** 2 for x in self._data)
        return ss / (n - ddof)

    def confidence_interval(self, confidence: float = 0.95) -> Tuple[float, float]:
        """Compute a confidence interval for the mean.

        Uses the t-distribution critical value approximation for small samples
        and the normal distribution for large samples.

        Args:
            confidence: Confidence level (0 to 1). Defaults to 0.95.

        Returns:
            Tuple of (lower_bound, upper_bound) for the confidence interval.

        Raises:
            ValueError: If insufficient data or invalid confidence level.
        """
        if not self._data:
            raise ValueError("Cannot compute confidence interval of empty data.")
        if not 0 < confidence < 1:
            raise ValueError(f"Confidence must be between 0 and 1, got {confidence}.")

        n = len(self._data)
        m = self.mean()

        if n == 1:
            return (m, m)

        se = self.std_dev() / math.sqrt(n)

        # Critical z-value approximation for common confidence levels
        # Using inverse normal approximation
        alpha = 1.0 - confidence
        z = self._inverse_normal(1.0 - alpha / 2.0)

        # For small samples, use a rough t-distribution correction
        if n < 30:
            # Approximate t critical value (slightly larger than z)
            z = z * (1.0 + 1.0 / (4.0 * max(n - 1, 1)))

        margin = z * se
        return (m - margin, m + margin)

    def _inverse_normal(self, p: float) -> float:
        """Approximate the inverse of the standard normal CDF.

        Uses the rational approximation from Abramowitz and Stegun.

        Args:
            p: Probability (0 < p < 1).

        Returns:
            The z-value such that P(Z <= z) = p.
        """
        if p <= 0 or p >= 1:
            return 0.0

        # Rational approximation constants
        a1 = -3.969683028665376e+01
        a2 = 2.209460984245205e+02
        a3 = -2.759285104469687e+02
        a4 = 1.383577518672690e+02
        a5 = -3.066479806614716e+01
        a6 = 2.506628277459239e+00

        b1 = -5.447609879822406e+01
        b2 = 1.615858368580409e+02
        b3 = -1.556989798598866e+02
        b4 = 6.680131188771972e+01
        b5 = -1.328068155288572e+01

        c1 = -7.784894002430293e-03
        c2 = -3.223964580411365e-01
        c3 = -2.400758277161838e+00
        c4 = -2.549732539343734e+00
        c5 = 4.374664141464968e+00
        c6 = 2.938163982698783e+00

        d1 = 7.784695709041462e-03
        d2 = 3.224671290700398e-01
        d3 = 2.445134137142996e+00
        d4 = 3.754408661907416e+00

        p_low = 0.02425
        p_high = 1.0 - p_low

        if p < p_low:
            q = math.sqrt(-2.0 * math.log(p))
            return (((((c1 * q + c2) * q + c3) * q + c4) * q + c5) * q + c6) / \
                   ((((d1 * q + d2) * q + d3) * q + d4) * q + 1.0)
        elif p <= p_high:
            q = p - 0.5
            r = q * q
            return (((((a1 * r + a2) * r + a3) * r + a4) * r + a5) * r + a6) * q / \
                   (((((b1 * r + b2) * r + b3) * r + b4) * r + b5) * r + 1.0)
        else:
            q = math.sqrt(-2.0 * math.log(1.0 - p))
            return -(((((c1 * q + c2) * q + c3) * q + c4) * q + c5) * q + c6) / \
                    ((((d1 * q + d2) * q + d3) * q + d4) * q + 1.0)

    def histogram(self, bins: int = 10) -> List[Tuple[float, float, int]]:
        """Generate a frequency distribution histogram.

        Args:
            bins: Number of bins to divide the data range into. Defaults to 10.

        Returns:
            List of (bin_start, bin_end, count) tuples.

        Raises:
            ValueError: If the data is empty or bins < 1.
        """
        if not self._data:
            raise ValueError("Cannot compute histogram of empty data.")
        if bins < 1:
            raise ValueError("Number of bins must be at least 1.")

        sorted_data = self._get_sorted()
        min_val = sorted_data[0]
        max_val = sorted_data[-1]

        # Handle case where all values are the same
        if min_val == max_val:
            return [(min_val, max_val, len(self._data))]

        bin_width = (max_val - min_val) / bins
        histogram: List[Tuple[float, float, int]] = []

        for i in range(bins):
            bin_start = min_val + i * bin_width
            bin_end = min_val + (i + 1) * bin_width

            count = 0
            for val in self._data:
                if i == bins - 1:
                    # Last bin includes the upper bound
                    if bin_start <= val <= bin_end:
                        count += 1
                else:
                    if bin_start <= val < bin_end:
                        count += 1

            histogram.append((
                round(bin_start, 6),
                round(bin_end, 6),
                count,
            ))

        return histogram

    def detect_outliers(self, method: str = "iqr") -> List[float]:
        """Detect outlier data points using the specified method.

        Args:
            method: Outlier detection method. Options:
                    - 'iqr': Interquartile range method (1.5 * IQR).
                    - 'zscore': Z-score method (|z| > 3).
                    Defaults to 'iqr'.

        Returns:
            List of data points classified as outliers.

        Raises:
            ValueError: If the data is empty or method is unknown.
        """
        if not self._data:
            raise ValueError("Cannot detect outliers in empty data.")

        if method == "iqr":
            return self._outliers_iqr()
        elif method == "zscore":
            return self._outliers_zscore()
        else:
            raise ValueError(f"Unknown outlier detection method: {method}")

    def _outliers_iqr(self) -> List[float]:
        """Detect outliers using the IQR method.

        Points below Q1 - 1.5*IQR or above Q3 + 1.5*IQR are outliers.

        Returns:
            List of outlier values.
        """
        q1 = self.percentile(25)
        q3 = self.percentile(75)
        iqr = q3 - q1

        lower_fence = q1 - 1.5 * iqr
        upper_fence = q3 + 1.5 * iqr

        return [x for x in self._data if x < lower_fence or x > upper_fence]

    def _outliers_zscore(self, threshold: float = 3.0) -> List[float]:
        """Detect outliers using the z-score method.

        Points with |z-score| > threshold are considered outliers.

        Args:
            threshold: Z-score threshold. Defaults to 3.0.

        Returns:
            List of outlier values.
        """
        m = self.mean()
        sd = self.std_dev()

        if sd == 0:
            return []

        return [x for x in self._data if abs((x - m) / sd) > threshold]

    def summary(self) -> StatsSummary:
        """Compute a full statistical summary of the data.

        Returns:
            StatsSummary with all computed statistics.

        Raises:
            ValueError: If the data is empty.
        """
        if not self._data:
            raise ValueError("Cannot compute summary of empty data.")

        sorted_data = self._get_sorted()
        m = self.mean()
        med = self.median()

        if len(self._data) >= 2:
            sd = self.std_dev()
            var = self.variance()
            ci_95 = self.confidence_interval(0.95)
        else:
            sd = 0.0
            var = 0.0
            ci_95 = (m, m)

        q1 = self.percentile(25)
        q3 = self.percentile(75)
        iqr = q3 - q1

        outliers = self.detect_outliers("iqr") if len(self._data) >= 4 else []

        return StatsSummary(
            count=len(self._data),
            mean=m,
            median=med,
            std_dev=sd,
            variance=var,
            min_val=sorted_data[0],
            max_val=sorted_data[-1],
            p50=self.percentile(50),
            p90=self.percentile(90),
            p95=self.percentile(95),
            p99=self.percentile(99),
            iqr=iqr,
            confidence_interval_95=ci_95,
            outliers=outliers,
        )
