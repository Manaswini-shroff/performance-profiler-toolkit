"""Comparison engine for before/after profiling session analysis.

Provides the ComparisonEngine class for comparing two profiling sessions
(baseline vs. optimized), calculating absolute and percentage changes,
highlighting regressions, and optionally performing statistical significance
tests when multiple runs are available.
"""

import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple


@dataclass
class MetricComparison:
    """Comparison of a single metric between baseline and optimized runs.

    Attributes:
        metric_name: Name of the metric being compared.
        baseline_value: Value from the baseline (before) run.
        optimized_value: Value from the optimized (after) run.
        absolute_change: Absolute difference (optimized - baseline).
        percentage_change: Percentage change from baseline.
        improved: True if the metric improved (lower is better by default).
        is_regression: True if the metric got worse.
        significance: Statistical significance (p-value) if multiple runs.
    """
    metric_name: str
    baseline_value: float
    optimized_value: float
    absolute_change: float = 0.0
    percentage_change: float = 0.0
    improved: bool = False
    is_regression: bool = False
    significance: Optional[float] = None

    def to_dict(self) -> Dict[str, Any]:
        """Serialize the metric comparison to a dictionary."""
        result = {
            "metric_name": self.metric_name,
            "baseline_value": self.baseline_value,
            "optimized_value": self.optimized_value,
            "absolute_change": self.absolute_change,
            "percentage_change": self.percentage_change,
            "improved": self.improved,
            "is_regression": self.is_regression,
        }
        if self.significance is not None:
            result["significance"] = self.significance
        return result


@dataclass
class ComparisonReport:
    """Report comparing two profiling sessions.

    Attributes:
        baseline_label: Label for the baseline session.
        optimized_label: Label for the optimized session.
        metrics: List of individual metric comparisons.
        improvements: Metrics that improved.
        regressions: Metrics that regressed (got worse).
        unchanged: Metrics that did not change significantly.
        overall_improvement: Overall improvement percentage (average).
        summary: Human-readable summary string.
    """
    baseline_label: str = "baseline"
    optimized_label: str = "optimized"
    metrics: List[MetricComparison] = field(default_factory=list)
    improvements: List[MetricComparison] = field(default_factory=list)
    regressions: List[MetricComparison] = field(default_factory=list)
    unchanged: List[MetricComparison] = field(default_factory=list)
    overall_improvement: float = 0.0
    summary: str = ""

    def to_dict(self) -> Dict[str, Any]:
        """Serialize the comparison report to a dictionary."""
        return {
            "baseline_label": self.baseline_label,
            "optimized_label": self.optimized_label,
            "overall_improvement": self.overall_improvement,
            "summary": self.summary,
            "metrics": [m.to_dict() for m in self.metrics],
            "improvements": [m.to_dict() for m in self.improvements],
            "regressions": [m.to_dict() for m in self.regressions],
            "unchanged": [m.to_dict() for m in self.unchanged],
        }


class ComparisonEngine:
    """Engine for comparing two profiling sessions and detecting improvements/regressions.

    Takes baseline and optimized profiling results (as dictionaries of metrics),
    computes absolute and percentage changes, classifies metrics as improved,
    regressed, or unchanged, and optionally performs statistical significance
    testing when multiple run samples are provided.

    Example:
        >>> engine = ComparisonEngine()
        >>> report = engine.compare(
        ...     baseline={"total_time": 2.5, "peak_memory": 1024000},
        ...     optimized={"total_time": 1.8, "peak_memory": 900000},
        ... )
        >>> for imp in report.improvements:
        ...     print(f"{imp.metric_name}: {imp.percentage_change:.1f}% improvement")
    """

    # Threshold for considering a change significant (percentage)
    SIGNIFICANCE_THRESHOLD = 1.0

    def __init__(
        self,
        lower_is_better: Optional[List[str]] = None,
        higher_is_better: Optional[List[str]] = None,
    ) -> None:
        """Initialize the ComparisonEngine.

        Args:
            lower_is_better: Metric names where lower values are improvements.
                             Defaults to common timing/memory metrics.
            higher_is_better: Metric names where higher values are improvements.
                              Defaults to throughput-related metrics.
        """
        self._lower_is_better = set(lower_is_better or [
            "total_time", "cumtime", "tottime", "duration",
            "peak_memory", "memory_delta", "memory_after",
            "rss", "vms", "private",
            "cpu_percent", "avg_cpu_percent",
            "io_wait_percent",
        ])
        self._higher_is_better = set(higher_is_better or [
            "throughput", "read_rate", "write_rate",
            "operations_per_second", "iterations_per_second",
        ])

    def compare(
        self,
        baseline: Dict[str, float],
        optimized: Dict[str, float],
        baseline_label: str = "baseline",
        optimized_label: str = "optimized",
    ) -> ComparisonReport:
        """Compare two profiling result dictionaries.

        Computes per-metric absolute and percentage changes and classifies
        each metric as improved, regressed, or unchanged.

        Args:
            baseline: Dictionary of metric_name -> value for the baseline run.
            optimized: Dictionary of metric_name -> value for the optimized run.
            baseline_label: Human-readable label for the baseline.
            optimized_label: Human-readable label for the optimized run.

        Returns:
            ComparisonReport with all metric comparisons and summary.
        """
        # Find common metrics
        common_keys = set(baseline.keys()) & set(optimized.keys())

        metrics: List[MetricComparison] = []
        improvements: List[MetricComparison] = []
        regressions: List[MetricComparison] = []
        unchanged: List[MetricComparison] = []

        for key in sorted(common_keys):
            base_val = baseline[key]
            opt_val = optimized[key]

            abs_change = opt_val - base_val
            if base_val != 0:
                pct_change = ((opt_val - base_val) / abs(base_val)) * 100.0
            else:
                pct_change = 0.0 if opt_val == 0 else 100.0

            # Determine if improvement or regression
            is_lower_better = key in self._lower_is_better
            is_higher_better = key in self._higher_is_better

            if is_lower_better:
                improved = opt_val < base_val
                is_regression = opt_val > base_val
            elif is_higher_better:
                improved = opt_val > base_val
                is_regression = opt_val < base_val
            else:
                # Default: lower is better
                improved = opt_val < base_val
                is_regression = opt_val > base_val

            # Apply significance threshold
            if abs(pct_change) < self.SIGNIFICANCE_THRESHOLD:
                improved = False
                is_regression = False

            mc = MetricComparison(
                metric_name=key,
                baseline_value=base_val,
                optimized_value=opt_val,
                absolute_change=abs_change,
                percentage_change=pct_change,
                improved=improved,
                is_regression=is_regression,
            )

            metrics.append(mc)
            if improved:
                improvements.append(mc)
            elif is_regression:
                regressions.append(mc)
            else:
                unchanged.append(mc)

        # Calculate overall improvement
        pct_changes = [
            m.percentage_change for m in metrics if m.baseline_value != 0
        ]
        overall_improvement = 0.0
        if pct_changes:
            # For lower-is-better metrics, negative change = improvement
            # We negate those to get a positive "improvement" number
            adjusted = []
            for m in metrics:
                if m.metric_name in self._lower_is_better:
                    adjusted.append(-m.percentage_change)
                elif m.metric_name in self._higher_is_better:
                    adjusted.append(m.percentage_change)
                else:
                    adjusted.append(-m.percentage_change)
            if adjusted:
                overall_improvement = sum(adjusted) / len(adjusted)

        summary = self._generate_summary(
            improvements, regressions, unchanged, overall_improvement
        )

        return ComparisonReport(
            baseline_label=baseline_label,
            optimized_label=optimized_label,
            metrics=metrics,
            improvements=improvements,
            regressions=regressions,
            unchanged=unchanged,
            overall_improvement=overall_improvement,
            summary=summary,
        )

    def compare_multiple_runs(
        self,
        baseline_runs: List[Dict[str, float]],
        optimized_runs: List[Dict[str, float]],
        baseline_label: str = "baseline",
        optimized_label: str = "optimized",
    ) -> ComparisonReport:
        """Compare multiple runs with statistical significance testing.

        Uses a paired t-test to determine if differences are statistically
        significant. Requires at least 2 runs for each condition.

        Args:
            baseline_runs: List of metric dicts from baseline runs.
            optimized_runs: List of metric dicts from optimized runs.
            baseline_label: Label for the baseline condition.
            optimized_label: Label for the optimized condition.

        Returns:
            ComparisonReport with significance values per metric.
        """
        if not baseline_runs or not optimized_runs:
            return ComparisonReport(
                baseline_label=baseline_label,
                optimized_label=optimized_label,
                summary="Insufficient data for comparison.",
            )

        # Average each metric across runs
        baseline_avg = self._average_runs(baseline_runs)
        optimized_avg = self._average_runs(optimized_runs)

        # Get the basic comparison
        report = self.compare(
            baseline_avg, optimized_avg, baseline_label, optimized_label
        )

        # Add statistical significance if we have enough runs
        if len(baseline_runs) >= 2 and len(optimized_runs) >= 2:
            common_keys = set(baseline_avg.keys()) & set(optimized_avg.keys())
            significance_map = {}

            for key in common_keys:
                base_values = [
                    run.get(key, 0.0) for run in baseline_runs
                ]
                opt_values = [
                    run.get(key, 0.0) for run in optimized_runs
                ]
                p_value = self._t_test(base_values, opt_values)
                significance_map[key] = p_value

            # Update metrics with significance values
            for mc in report.metrics:
                if mc.metric_name in significance_map:
                    mc.significance = significance_map[mc.metric_name]

        return report

    def _average_runs(
        self, runs: List[Dict[str, float]]
    ) -> Dict[str, float]:
        """Average metric values across multiple runs.

        Args:
            runs: List of metric dictionaries.

        Returns:
            Dictionary with averaged metric values.
        """
        if not runs:
            return {}

        all_keys = set()
        for run in runs:
            all_keys.update(run.keys())

        averages: Dict[str, float] = {}
        for key in all_keys:
            values = [run[key] for run in runs if key in run]
            if values:
                averages[key] = sum(values) / len(values)

        return averages

    def _t_test(
        self, sample1: List[float], sample2: List[float]
    ) -> float:
        """Perform an independent two-sample t-test.

        Implements Welch's t-test which does not assume equal variances.

        Args:
            sample1: Values from the first condition (baseline).
            sample2: Values from the second condition (optimized).

        Returns:
            Approximate p-value for the two-tailed test.
        """
        n1 = len(sample1)
        n2 = len(sample2)

        if n1 < 2 or n2 < 2:
            return 1.0  # Cannot compute with < 2 samples

        mean1 = sum(sample1) / n1
        mean2 = sum(sample2) / n2

        var1 = sum((x - mean1) ** 2 for x in sample1) / (n1 - 1)
        var2 = sum((x - mean2) ** 2 for x in sample2) / (n2 - 1)

        # Avoid division by zero
        se = math.sqrt(var1 / n1 + var2 / n2) if (var1 + var2) > 0 else 0.0
        if se == 0:
            return 1.0 if mean1 == mean2 else 0.0

        t_stat = (mean1 - mean2) / se

        # Welch-Satterthwaite degrees of freedom
        numerator = (var1 / n1 + var2 / n2) ** 2
        denom_part1 = (var1 / n1) ** 2 / (n1 - 1) if n1 > 1 else 0
        denom_part2 = (var2 / n2) ** 2 / (n2 - 1) if n2 > 1 else 0
        denominator = denom_part1 + denom_part2

        if denominator == 0:
            return 1.0

        df = numerator / denominator

        # Approximate p-value using the t-distribution CDF
        # Using a simple approximation for the two-tailed p-value
        p_value = self._t_distribution_p_value(abs(t_stat), df)
        return p_value

    def _t_distribution_p_value(self, t: float, df: float) -> float:
        """Approximate two-tailed p-value from the t-distribution.

        Uses an approximation based on the normal distribution for large df,
        and a more conservative estimate for small df.

        Args:
            t: Absolute t-statistic value.
            df: Degrees of freedom.

        Returns:
            Approximate two-tailed p-value.
        """
        if df <= 0:
            return 1.0

        # For large df, t-distribution approaches normal
        # Use the complementary error function approximation
        x = t / math.sqrt(df)
        # Approximation of the standard normal CDF
        # Using the Abramowitz and Stegun approximation
        z = t / math.sqrt(1.0 + t * t / df)

        # Approximate using normal CDF
        p = 0.5 * math.erfc(z / math.sqrt(2.0))
        return 2.0 * p  # Two-tailed

    def _generate_summary(
        self,
        improvements: List[MetricComparison],
        regressions: List[MetricComparison],
        unchanged: List[MetricComparison],
        overall_improvement: float,
    ) -> str:
        """Generate a human-readable summary of the comparison.

        Args:
            improvements: List of improved metrics.
            regressions: List of regressed metrics.
            unchanged: List of unchanged metrics.
            overall_improvement: Overall improvement percentage.

        Returns:
            Summary string.
        """
        parts: List[str] = []
        total = len(improvements) + len(regressions) + len(unchanged)

        parts.append(f"Compared {total} metrics.")
        parts.append(
            f"  Improvements: {len(improvements)}, "
            f"Regressions: {len(regressions)}, "
            f"Unchanged: {len(unchanged)}."
        )

        if overall_improvement > 0:
            parts.append(
                f"  Overall improvement: {overall_improvement:.1f}%."
            )
        elif overall_improvement < 0:
            parts.append(
                f"  Overall regression: {abs(overall_improvement):.1f}%."
            )
        else:
            parts.append("  No significant overall change.")

        if regressions:
            parts.append("  WARNING: Regressions detected in: " +
                          ", ".join(r.metric_name for r in regressions) + ".")

        return "\n".join(parts)
