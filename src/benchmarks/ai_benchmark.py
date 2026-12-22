"""AI/ML inference benchmarking for on-device performance analysis.

Benchmarks model inference latency and throughput across different
compute backends (CPU, GPU, NPU) to evaluate silicon capabilities
for AI workloads on Windows devices.

Supported model simulations (pure numpy, no PyTorch/TensorFlow):
  - 'linear'           : Dense matrix-multiply layer  W @ x + b
  - 'cnn_sim'          : 2-D sliding-window convolution
  - 'transformer_sim'  : Scaled dot-product self-attention
"""

import os
import platform
import subprocess
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional, Tuple

import numpy as np

try:
    import psutil
except ImportError:  # pragma: no cover
    psutil = None  # type: ignore[assignment]


# ---------------------------------------------------------------------------
# Result dataclass
# ---------------------------------------------------------------------------

@dataclass
class AIBenchmarkResult:
    """Container for a single AI benchmark measurement.

    Attributes:
        model_type: The model simulation that was benchmarked.
        input_size: Dimension of the input tensor / matrix.
        batch_size: Number of samples processed per inference call.
        iterations: Number of measured iterations (excludes warmup).
        avg_latency_ms: Mean inference latency in milliseconds.
        p50_latency_ms: Median (50th-percentile) latency.
        p95_latency_ms: 95th-percentile latency.
        p99_latency_ms: 99th-percentile latency.
        throughput_per_sec: Inferences per second.
        peak_memory_mb: Peak process memory (RSS) during the benchmark.
        cpu_utilization_avg: Average CPU utilisation during the run (%).
        hardware_info: Dictionary of detected hardware details.
        timestamp: ISO-8601 timestamp when the benchmark was executed.
    """

    model_type: str = ""
    input_size: int = 0
    batch_size: int = 1
    iterations: int = 0
    avg_latency_ms: float = 0.0
    p50_latency_ms: float = 0.0
    p95_latency_ms: float = 0.0
    p99_latency_ms: float = 0.0
    throughput_per_sec: float = 0.0
    peak_memory_mb: float = 0.0
    cpu_utilization_avg: float = 0.0
    hardware_info: Dict[str, Any] = field(default_factory=dict)
    timestamp: str = ""

    # -- helpers ----------------------------------------------------------

    def to_dict(self) -> Dict[str, Any]:
        """Serialise the result to a plain dictionary."""
        return {
            "model_type": self.model_type,
            "input_size": self.input_size,
            "batch_size": self.batch_size,
            "iterations": self.iterations,
            "avg_latency_ms": round(self.avg_latency_ms, 4),
            "p50_latency_ms": round(self.p50_latency_ms, 4),
            "p95_latency_ms": round(self.p95_latency_ms, 4),
            "p99_latency_ms": round(self.p99_latency_ms, 4),
            "throughput_per_sec": round(self.throughput_per_sec, 2),
            "peak_memory_mb": round(self.peak_memory_mb, 2),
            "cpu_utilization_avg": round(self.cpu_utilization_avg, 2),
            "hardware_info": self.hardware_info,
            "timestamp": self.timestamp,
        }


# ---------------------------------------------------------------------------
# Model factories  (pure numpy)
# ---------------------------------------------------------------------------

def _build_linear_model(
    input_size: int,
    batch_size: int,
    rng: np.random.Generator,
) -> Tuple[Callable[[], np.ndarray], np.ndarray]:
    """Return *(forward_fn, input_data)* for a dense linear layer.

    Forward pass: ``W @ x + b``  where x is (input_size, batch_size).
    """
    W = rng.standard_normal((input_size, input_size)).astype(np.float32)
    b = rng.standard_normal((input_size, 1)).astype(np.float32)
    x = rng.standard_normal((input_size, batch_size)).astype(np.float32)

    def forward() -> np.ndarray:
        return np.dot(W, x) + b

    return forward, x


def _build_cnn_sim_model(
    input_size: int,
    batch_size: int,
    rng: np.random.Generator,
    kernel_size: int = 3,
) -> Tuple[Callable[[], np.ndarray], np.ndarray]:
    """Return *(forward_fn, input_data)* for a simulated 2-D convolution.

    Uses a manual sliding-window convolution over a 2-D input image.
    *input_size* controls the spatial dimension (H == W == input_size).
    *batch_size* determines how many images are convolved sequentially.
    """
    # Clamp spatial size so the benchmark doesn't explode for very large
    # input_size values – CNN work scales as O(H * W * K^2).
    spatial = min(input_size, 128)
    images = rng.standard_normal((batch_size, spatial, spatial)).astype(np.float32)
    kernel = rng.standard_normal((kernel_size, kernel_size)).astype(np.float32)

    def forward() -> np.ndarray:
        out_h = spatial - kernel_size + 1
        out_w = spatial - kernel_size + 1
        outputs = np.empty((batch_size, out_h, out_w), dtype=np.float32)
        for b_idx in range(batch_size):
            for i in range(out_h):
                for j in range(out_w):
                    patch = images[b_idx, i:i + kernel_size, j:j + kernel_size]
                    outputs[b_idx, i, j] = np.sum(patch * kernel)
        return outputs

    return forward, images


def _build_transformer_sim_model(
    input_size: int,
    batch_size: int,
    rng: np.random.Generator,
    seq_len: int = 32,
) -> Tuple[Callable[[], np.ndarray], np.ndarray]:
    """Return *(forward_fn, input_data)* for simulated self-attention.

    Attention = softmax(Q K^T / sqrt(d_k)) @ V

    *input_size* is used as the model/embedding dimension ``d_model``.
    *seq_len* is the sequence length (tokens).
    """
    d_model = min(input_size, 256)
    X = rng.standard_normal((batch_size, seq_len, d_model)).astype(np.float32)
    Wq = rng.standard_normal((d_model, d_model)).astype(np.float32)
    Wk = rng.standard_normal((d_model, d_model)).astype(np.float32)
    Wv = rng.standard_normal((d_model, d_model)).astype(np.float32)
    scale = np.float32(1.0 / np.sqrt(d_model))

    def _softmax(arr: np.ndarray) -> np.ndarray:
        """Row-wise softmax (numerically stable)."""
        shifted = arr - arr.max(axis=-1, keepdims=True)
        exp_vals = np.exp(shifted)
        return exp_vals / exp_vals.sum(axis=-1, keepdims=True)

    def forward() -> np.ndarray:
        Q = X @ Wq  # (batch, seq, d_model)
        K = X @ Wk
        V = X @ Wv
        scores = (Q @ K.transpose(0, 2, 1)) * scale  # (batch, seq, seq)
        attn = _softmax(scores)
        return attn @ V  # (batch, seq, d_model)

    return forward, X


_MODEL_BUILDERS = {
    "linear": _build_linear_model,
    "cnn_sim": _build_cnn_sim_model,
    "transformer_sim": _build_transformer_sim_model,
}


# ---------------------------------------------------------------------------
# Main benchmark class
# ---------------------------------------------------------------------------

class AIBenchmark:
    """Benchmark AI/ML inference latency and throughput using numpy models.

    Args:
        model_type: One of ``'linear'``, ``'cnn_sim'``, ``'transformer_sim'``.
        input_size: Dimension of the input (matrix width, spatial size, or
            embedding dim depending on the model type).
        batch_sizes: List of batch sizes to benchmark across.
    """

    SUPPORTED_MODELS = list(_MODEL_BUILDERS.keys())

    def __init__(
        self,
        model_type: str = "linear",
        input_size: int = 1000,
        batch_sizes: Optional[List[int]] = None,
    ) -> None:
        if model_type not in _MODEL_BUILDERS:
            raise ValueError(
                f"Unsupported model_type '{model_type}'. "
                f"Choose from {self.SUPPORTED_MODELS}"
            )
        self.model_type = model_type
        self.input_size = input_size
        self.batch_sizes: List[int] = batch_sizes or [1, 8, 32, 64, 128]
        self._rng = np.random.default_rng(seed=42)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def run_benchmark(
        self,
        iterations: int = 100,
        warmup: int = 10,
        batch_size: Optional[int] = None,
    ) -> AIBenchmarkResult:
        """Run the inference benchmark for a single batch size.

        Args:
            iterations: Number of timed iterations.
            warmup: Number of untimed warm-up iterations.
            batch_size: Batch size to use.  Defaults to the first entry in
                ``self.batch_sizes``.

        Returns:
            An :class:`AIBenchmarkResult` with timing statistics.
        """
        bs = batch_size if batch_size is not None else self.batch_sizes[0]
        builder = _MODEL_BUILDERS[self.model_type]
        forward_fn, _ = builder(self.input_size, bs, self._rng)

        # -- warm-up (not measured) ----------------------------------------
        for _ in range(warmup):
            forward_fn()

        # -- timed iterations ----------------------------------------------
        latencies: List[float] = []
        cpu_samples: List[float] = []
        mem_peak: float = 0.0

        process = psutil.Process(os.getpid()) if psutil else None
        if process:
            # Prime the cpu_percent counter so the first real call is useful.
            process.cpu_percent(interval=None)

        for _ in range(iterations):
            t0 = time.perf_counter()
            forward_fn()
            t1 = time.perf_counter()
            latencies.append((t1 - t0) * 1000.0)  # ms

            if process:
                cpu_samples.append(process.cpu_percent(interval=None))
                mem_mb = process.memory_info().rss / (1024 * 1024)
                if mem_mb > mem_peak:
                    mem_peak = mem_mb

        lat = np.array(latencies, dtype=np.float64)
        avg_lat = float(np.mean(lat))

        return AIBenchmarkResult(
            model_type=self.model_type,
            input_size=self.input_size,
            batch_size=bs,
            iterations=iterations,
            avg_latency_ms=avg_lat,
            p50_latency_ms=float(np.percentile(lat, 50)),
            p95_latency_ms=float(np.percentile(lat, 95)),
            p99_latency_ms=float(np.percentile(lat, 99)),
            throughput_per_sec=(1000.0 / avg_lat) if avg_lat > 0 else 0.0,
            peak_memory_mb=mem_peak,
            cpu_utilization_avg=(
                float(np.mean(cpu_samples)) if cpu_samples else 0.0
            ),
            hardware_info=self.get_hardware_info(),
            timestamp=datetime.now(timezone.utc).isoformat(),
        )

    def compare_batch_sizes(
        self,
        iterations: int = 100,
        warmup: int = 10,
    ) -> Dict[int, AIBenchmarkResult]:
        """Run the benchmark for every configured batch size.

        Args:
            iterations: Number of timed iterations per batch size.
            warmup: Number of warm-up iterations per batch size.

        Returns:
            Mapping of ``batch_size -> AIBenchmarkResult``.
        """
        results: Dict[int, AIBenchmarkResult] = {}
        for bs in self.batch_sizes:
            results[bs] = self.run_benchmark(
                iterations=iterations,
                warmup=warmup,
                batch_size=bs,
            )
        return results

    def estimate_power_impact(
        self,
        iterations: int = 50,
        warmup: int = 5,
    ) -> Dict[str, Any]:
        """Estimate power/CPU impact during inference.

        Runs the benchmark while sampling CPU utilisation via *psutil*
        and returns a summary correlating inference load with CPU usage.

        Returns:
            Dictionary with keys ``model_type``, ``batch_size``,
            ``avg_cpu_percent``, ``peak_cpu_percent``,
            ``avg_latency_ms``, and ``estimated_power_category``.
        """
        bs = self.batch_sizes[0]
        builder = _MODEL_BUILDERS[self.model_type]
        forward_fn, _ = builder(self.input_size, bs, self._rng)

        for _ in range(warmup):
            forward_fn()

        process = psutil.Process(os.getpid()) if psutil else None
        if process:
            process.cpu_percent(interval=None)

        cpu_readings: List[float] = []
        latencies: List[float] = []

        for _ in range(iterations):
            t0 = time.perf_counter()
            forward_fn()
            t1 = time.perf_counter()
            latencies.append((t1 - t0) * 1000.0)
            if process:
                cpu_readings.append(process.cpu_percent(interval=None))

        avg_cpu = float(np.mean(cpu_readings)) if cpu_readings else 0.0
        peak_cpu = float(np.max(cpu_readings)) if cpu_readings else 0.0

        # Simple heuristic power categories.
        if avg_cpu < 25:
            power_cat = "low"
        elif avg_cpu < 60:
            power_cat = "moderate"
        else:
            power_cat = "high"

        return {
            "model_type": self.model_type,
            "batch_size": bs,
            "avg_cpu_percent": round(avg_cpu, 2),
            "peak_cpu_percent": round(peak_cpu, 2),
            "avg_latency_ms": round(float(np.mean(latencies)), 4),
            "estimated_power_category": power_cat,
        }

    @staticmethod
    def get_hardware_info() -> Dict[str, Any]:
        """Detect available hardware and return a summary dictionary.

        Returns:
            Dictionary with keys: ``cpu_model``, ``cpu_cores_physical``,
            ``cpu_cores_logical``, ``cpu_freq_mhz``, ``ram_total_gb``,
            ``gpu_name``, ``npu_detected``.
        """
        info: Dict[str, Any] = {
            "cpu_model": platform.processor() or "unknown",
            "cpu_cores_physical": 0,
            "cpu_cores_logical": 0,
            "cpu_freq_mhz": 0.0,
            "ram_total_gb": 0.0,
            "gpu_name": "N/A",
            "npu_detected": False,
        }

        if psutil:
            info["cpu_cores_physical"] = psutil.cpu_count(logical=False) or 0
            info["cpu_cores_logical"] = psutil.cpu_count(logical=True) or 0
            freq = psutil.cpu_freq()
            if freq:
                info["cpu_freq_mhz"] = round(freq.current, 1)
            mem = psutil.virtual_memory()
            info["ram_total_gb"] = round(mem.total / (1024 ** 3), 2)

        # GPU detection (Windows-specific, best-effort)
        try:
            out = subprocess.check_output(
                ["wmic", "path", "win32_videocontroller", "get", "name"],
                stderr=subprocess.DEVNULL,
                text=True,
                timeout=5,
            )
            gpu_lines = [
                ln.strip()
                for ln in out.splitlines()
                if ln.strip() and ln.strip().lower() != "name"
            ]
            if gpu_lines:
                info["gpu_name"] = gpu_lines[0]
        except Exception:
            pass  # Non-Windows or wmic unavailable

        # NPU detection heuristic (look for common NPU device names)
        npu_keywords = ["npu", "neural", "myriad", "hexagon", "aie"]
        try:
            out = subprocess.check_output(
                ["wmic", "path", "win32_pnpentity", "get", "name"],
                stderr=subprocess.DEVNULL,
                text=True,
                timeout=10,
            )
            lower_out = out.lower()
            if any(kw in lower_out for kw in npu_keywords):
                info["npu_detected"] = True
        except Exception:
            pass

        return info

    # ------------------------------------------------------------------
    # Reporting
    # ------------------------------------------------------------------

    @staticmethod
    def print_report(results: List[AIBenchmarkResult]) -> str:
        """Format a comparison table for a list of benchmark results.

        Args:
            results: List of :class:`AIBenchmarkResult` to display.

        Returns:
            Formatted multi-line string with the report.
        """
        header = (
            f"{'Model':<18} {'Batch':>5} {'Avg(ms)':>10} {'P50(ms)':>10} "
            f"{'P95(ms)':>10} {'P99(ms)':>10} {'Tput/s':>10} "
            f"{'Mem(MB)':>10} {'CPU%':>7}"
        )
        sep = "-" * len(header)

        lines: List[str] = [
            "=" * len(header),
            "  AI / ML  INFERENCE  BENCHMARK  REPORT",
            "=" * len(header),
            "",
            header,
            sep,
        ]

        for r in results:
            lines.append(
                f"{r.model_type:<18} {r.batch_size:>5} "
                f"{r.avg_latency_ms:>10.4f} {r.p50_latency_ms:>10.4f} "
                f"{r.p95_latency_ms:>10.4f} {r.p99_latency_ms:>10.4f} "
                f"{r.throughput_per_sec:>10.2f} "
                f"{r.peak_memory_mb:>10.2f} "
                f"{r.cpu_utilization_avg:>7.1f}"
            )

        lines.append(sep)
        lines.append("")

        # Hardware summary (from the first result if available)
        if results and results[0].hardware_info:
            hw = results[0].hardware_info
            lines.append("Hardware:")
            lines.append(f"  CPU        : {hw.get('cpu_model', 'N/A')}")
            lines.append(
                f"  Cores      : {hw.get('cpu_cores_physical', '?')} physical / "
                f"{hw.get('cpu_cores_logical', '?')} logical"
            )
            lines.append(f"  Frequency  : {hw.get('cpu_freq_mhz', '?')} MHz")
            lines.append(f"  RAM        : {hw.get('ram_total_gb', '?')} GB")
            lines.append(f"  GPU        : {hw.get('gpu_name', 'N/A')}")
            lines.append(f"  NPU        : {'detected' if hw.get('npu_detected') else 'not detected'}")
            lines.append("")

        report = "\n".join(lines)
        print(report)
        return report
