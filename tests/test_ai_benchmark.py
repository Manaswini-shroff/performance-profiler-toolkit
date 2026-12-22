"""Tests for the AI/ML inference benchmark module."""

import pytest

from src.benchmarks.ai_benchmark import AIBenchmark, AIBenchmarkResult


# Small sizes so tests run fast
_INPUT_SIZE = 32
_ITERATIONS = 5
_WARMUP = 2


class TestAIBenchmarkLinear:
    """Tests for the linear model benchmark."""

    def test_linear_model_benchmark(self) -> None:
        """Run a linear benchmark and verify the result structure."""
        bench = AIBenchmark(model_type="linear", input_size=_INPUT_SIZE, batch_sizes=[1])
        result = bench.run_benchmark(iterations=_ITERATIONS, warmup=_WARMUP, batch_size=1)

        assert isinstance(result, AIBenchmarkResult)
        assert result.model_type == "linear"
        assert result.input_size == _INPUT_SIZE
        assert result.batch_size == 1
        assert result.iterations == _ITERATIONS
        assert result.avg_latency_ms > 0
        assert result.throughput_per_sec > 0
        assert result.timestamp != ""

    def test_linear_to_dict(self) -> None:
        """Verify to_dict round-trips all fields."""
        bench = AIBenchmark(model_type="linear", input_size=_INPUT_SIZE)
        result = bench.run_benchmark(iterations=_ITERATIONS, warmup=_WARMUP, batch_size=1)
        d = result.to_dict()

        assert "model_type" in d
        assert "avg_latency_ms" in d
        assert "throughput_per_sec" in d
        assert "hardware_info" in d
        assert isinstance(d["hardware_info"], dict)


class TestAIBenchmarkCNN:
    """Tests for the CNN-simulation model benchmark."""

    def test_cnn_model_benchmark(self) -> None:
        """Run a cnn_sim benchmark and verify latencies are positive."""
        bench = AIBenchmark(model_type="cnn_sim", input_size=_INPUT_SIZE, batch_sizes=[1])
        result = bench.run_benchmark(iterations=_ITERATIONS, warmup=_WARMUP, batch_size=1)

        assert result.model_type == "cnn_sim"
        assert result.avg_latency_ms > 0
        assert result.p50_latency_ms > 0
        assert result.p95_latency_ms > 0
        assert result.p99_latency_ms > 0


class TestAIBenchmarkTransformer:
    """Tests for the transformer-simulation model benchmark."""

    def test_transformer_model_benchmark(self) -> None:
        """Run a transformer_sim benchmark and verify result."""
        bench = AIBenchmark(
            model_type="transformer_sim",
            input_size=_INPUT_SIZE,
            batch_sizes=[1],
        )
        result = bench.run_benchmark(iterations=_ITERATIONS, warmup=_WARMUP, batch_size=1)

        assert result.model_type == "transformer_sim"
        assert result.avg_latency_ms > 0
        assert result.throughput_per_sec > 0


class TestBatchSizeScaling:
    """Tests for batch-size comparison."""

    def test_batch_size_scaling(self) -> None:
        """Larger batch sizes should produce different throughput values."""
        bench = AIBenchmark(
            model_type="linear",
            input_size=_INPUT_SIZE,
            batch_sizes=[1, 8],
        )
        results = bench.compare_batch_sizes(iterations=_ITERATIONS, warmup=_WARMUP)

        assert 1 in results
        assert 8 in results
        # They shouldn't be identical (different work per call).
        assert results[1].avg_latency_ms != results[8].avg_latency_ms


class TestHardwareInfo:
    """Tests for hardware detection helper."""

    def test_hardware_info(self) -> None:
        """Verify get_hardware_info returns dict with expected keys."""
        info = AIBenchmark.get_hardware_info()

        assert isinstance(info, dict)
        for key in [
            "cpu_model",
            "cpu_cores_physical",
            "cpu_cores_logical",
            "cpu_freq_mhz",
            "ram_total_gb",
            "gpu_name",
            "npu_detected",
        ]:
            assert key in info, f"Missing key: {key}"


class TestBenchmarkResultStructure:
    """Tests that all AIBenchmarkResult fields are populated."""

    def test_benchmark_result_structure(self) -> None:
        """Every field on the result should be non-default after a run."""
        bench = AIBenchmark(model_type="linear", input_size=_INPUT_SIZE)
        result = bench.run_benchmark(iterations=_ITERATIONS, warmup=_WARMUP, batch_size=1)

        assert result.model_type == "linear"
        assert result.input_size == _INPUT_SIZE
        assert result.batch_size == 1
        assert result.iterations == _ITERATIONS
        assert result.avg_latency_ms > 0
        assert result.p50_latency_ms > 0
        assert result.p95_latency_ms > 0
        assert result.p99_latency_ms > 0
        assert result.throughput_per_sec > 0
        # peak_memory_mb and cpu_utilization_avg may be 0 if psutil is
        # unavailable, so we just check they're non-negative.
        assert result.peak_memory_mb >= 0
        assert result.cpu_utilization_avg >= 0
        assert isinstance(result.hardware_info, dict)
        assert result.timestamp != ""


class TestWarmupExcluded:
    """Tests that warmup iterations are not included in timing stats."""

    def test_warmup_excluded(self) -> None:
        """The result.iterations should equal the requested count, not
        the requested count + warmup."""
        warmup = 5
        iters = 10
        bench = AIBenchmark(model_type="linear", input_size=_INPUT_SIZE)
        result = bench.run_benchmark(iterations=iters, warmup=warmup, batch_size=1)

        assert result.iterations == iters


class TestInvalidModel:
    """Tests for invalid model type handling."""

    def test_invalid_model_raises(self) -> None:
        """Constructing with an unknown model type should raise ValueError."""
        with pytest.raises(ValueError, match="Unsupported model_type"):
            AIBenchmark(model_type="invalid_model")


class TestPrintReport:
    """Tests for the report printer."""

    def test_print_report(self, capsys: pytest.CaptureFixture[str]) -> None:
        """print_report should produce a non-empty string and print it."""
        bench = AIBenchmark(model_type="linear", input_size=_INPUT_SIZE)
        result = bench.run_benchmark(iterations=_ITERATIONS, warmup=_WARMUP, batch_size=1)
        report_text = AIBenchmark.print_report([result])

        assert "BENCHMARK" in report_text
        assert "linear" in report_text
        captured = capsys.readouterr()
        assert len(captured.out) > 0
