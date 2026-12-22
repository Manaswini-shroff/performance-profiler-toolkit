# Usage Guide

## Table of Contents

1. [Installation](#installation)
2. [CLI Reference](#cli-reference)
3. [Profiling a Process](#profiling-a-process)
4. [CPU Profiling (Python API)](#cpu-profiling-python-api)
5. [Memory Profiling](#memory-profiling)
6. [I/O Profiling](#io-profiling)
7. [Sampling Profiler](#sampling-profiler)
8. [Benchmarking](#benchmarking)
9. [Bottleneck Detection](#bottleneck-detection)
10. [Comparing Runs](#comparing-runs)
11. [Statistical Analysis](#statistical-analysis)
12. [Report Generation](#report-generation)

---

## Installation

```bash
pip install -r requirements.txt
pip install -e .
```

Verify installation:
```bash
profiler-toolkit --help
```

---

## CLI Reference

### Global Options

| Option | Description |
|--------|-------------|
| `--verbose`, `-v` | Enable DEBUG-level logging |
| `--log-level LEVEL` | Set log level (DEBUG, INFO, WARNING, ERROR) |

### Subcommands

| Command | Description |
|---------|-------------|
| `profile` | Profile a running process by PID |
| `benchmark` | Run benchmark suites |
| `compare` | Compare two profiling sessions |
| `report` | Generate formatted reports from JSON data |

---

## Profiling a Process

Profile any running process by its PID. The tool collects CPU usage, memory (RSS/VMS), thread count, handle count, and I/O statistics.

```bash
# Basic usage - profile for 10 seconds
profiler-toolkit profile --pid 5432

# Custom duration and sampling interval
profiler-toolkit profile --pid 5432 --duration 30 --interval 1.0

# Save to JSON file
profiler-toolkit profile --pid 5432 --duration 15 --output process_profile.json
```

**Options:**

| Option | Default | Description |
|--------|---------|-------------|
| `--pid PID` | Required | Process ID to profile |
| `--duration SECS` | 10.0 | How long to profile |
| `--interval SECS` | 0.5 | Sampling interval |
| `--output FILE` | stdout | Output JSON file path |

---

## CPU Profiling (Python API)

Profile Python functions to find CPU hotspots:

```python
from src.profiler.cpu_profiler import CPUProfiler

profiler = CPUProfiler()

# Profile a function
def expensive_computation(n):
    return sum(i**2 for i in range(n))

result = profiler.profile_function(expensive_computation, 1000000)

# Access results
print(f"Total time: {result.total_time:.4f}s")
print(f"Total calls: {result.total_calls}")

# Find hotspots
hotspots = profiler.identify_hotspots(top_n=5)
for hs in hotspots:
    print(f"  {hs.name}: {hs.cumtime:.6f}s ({hs.ncalls} calls)")

# Use as a decorator
@profiler.profile_decorator()
def my_function():
    return [x**2 for x in range(100000)]

my_function()
```

---

## Memory Profiling

Track memory allocations and detect potential leaks:

```python
from src.profiler.memory_profiler import MemoryProfiler

profiler = MemoryProfiler()

def memory_heavy():
    data = [bytearray(1024) for _ in range(10000)]
    return len(data)

result = profiler.profile_function(memory_heavy)

# Memory statistics
print(f"Peak memory: {result.peak_memory / 1024 / 1024:.2f} MB")
print(f"Memory delta: {result.memory_delta / 1024:.2f} KB")

# Top allocations by size
for alloc in profiler.get_top_allocations(top_n=5):
    print(f"  {alloc.filename}:{alloc.lineno} - {alloc.size / 1024:.1f} KB")

# Leak detection
leaks = profiler.detect_leaks()
for leak in leaks[:5]:
    print(f"  LEAK: {leak.filename}:{leak.lineno} grew by {leak.size_diff} bytes")
```

---

## I/O Profiling

Monitor disk and network I/O system-wide or per-process:

```python
from src.profiler.io_profiler import IOProfiler

profiler = IOProfiler()

# System-wide I/O for 5 seconds
result = profiler.profile(duration=5.0)

print(f"Disk read: {result.system_disk_io.read_rate / 1024 / 1024:.2f} MB/s")
print(f"Disk write: {result.system_disk_io.write_rate / 1024 / 1024:.2f} MB/s")
print(f"Net sent: {result.system_network_io.send_rate / 1024:.2f} KB/s")

# Top I/O-heavy processes
for proc in profiler.identify_io_heavy_processes(top_n=5):
    print(f"  PID {proc.pid} ({proc.name}): {proc.total_io_bytes / 1024:.1f} KB")

# Per-process I/O
proc_io = profiler.profile_process_io(pid=1234, duration=5.0)
print(f"Process read: {proc_io.disk_io.read_rate / 1024:.2f} KB/s")
```

---

## Sampling Profiler

Lightweight profiling with minimal overhead:

```python
from src.profiler.sampling_profiler import SamplingProfiler

profiler = SamplingProfiler(sample_rate=100)  # 100 samples/sec

def workload():
    total = 0
    for i in range(5000000):
        total += i * i
    return total

result = profiler.profile_function(workload)

print(f"Total samples: {result.total_samples}")
print(f"Duration: {result.duration:.2f}s")

# Top functions by sample count
for func_key, count, pct in result.top_functions[:10]:
    print(f"  {func_key}: {count} samples ({pct:.1f}%)")
```

---

## Benchmarking

### Using the CLI

```bash
# Run all benchmarks
profiler-toolkit benchmark --suite all --iterations 100 --warmup 10

# CPU-only benchmarks, save results
profiler-toolkit benchmark --suite cpu --iterations 50 --output cpu_results.json
```

### Using the Python API

```python
from src.benchmarks.benchmark_runner import BenchmarkRunner
from src.benchmarks.benchmark_suite import BenchmarkSuite

# Custom benchmark
runner = BenchmarkRunner(iterations=100, warmup=10)
result = runner.run(lambda: sorted(range(10000, 0, -1)), name="sort_10k")

print(f"Mean: {result.mean_time:.6f}s")
print(f"Median: {result.median_time:.6f}s")
print(f"P95: {result.p95_time:.6f}s")
print(f"Std Dev: {result.std_dev:.6f}s")

# Pre-built suite
suite = BenchmarkSuite(iterations=50, warmup=5)
results = suite.run_all()
for name, res in results.items():
    print(f"{name}: {res.mean_time:.4f}s (median: {res.median_time:.4f}s)")
```

---

## Bottleneck Detection

Classify system bottlenecks from profiling metrics:

```python
from src.analyzer.bottleneck_detector import BottleneckDetector

detector = BottleneckDetector()

analysis = detector.analyze(
    cpu_percent=92.0,
    memory_percent=45.0,
    io_wait_percent=5.0,
    disk_read_rate=50 * 1024,  # 50 KB/s
)

print(f"Bottleneck: {analysis.bottleneck_type.value}")
print(f"Confidence: {analysis.confidence:.0%}")
print(f"CPU score: {analysis.cpu_score:.2f}")
print(f"I/O score: {analysis.io_score:.2f}")
print(f"Memory score: {analysis.memory_score:.2f}")

for rec in analysis.recommendations:
    print(f"  - {rec}")
```

---

## Comparing Runs

Compare before/after profiling sessions:

```bash
profiler-toolkit compare --baseline before.json --optimized after.json
```

```python
from src.analyzer.comparison_engine import ComparisonEngine

engine = ComparisonEngine()

baseline = {"total_time": 2.5, "peak_memory": 1024000, "total_calls": 50000}
optimized = {"total_time": 1.8, "peak_memory": 900000, "total_calls": 48000}

report = engine.compare(baseline, optimized)

print(f"Overall improvement: {report.overall_improvement:.1f}%")
for m in report.improvements:
    print(f"  IMPROVED: {m.metric_name} ({m.percentage_change:+.1f}%)")
for m in report.regressions:
    print(f"  REGRESSED: {m.metric_name} ({m.percentage_change:+.1f}%)")
```

For multi-run comparisons with significance testing:

```python
baseline_runs = [{"total_time": t} for t in [2.5, 2.4, 2.6, 2.5, 2.3]]
optimized_runs = [{"total_time": t} for t in [1.8, 1.7, 1.9, 1.8, 1.7]]

report = engine.compare_multiple_runs(baseline_runs, optimized_runs)
for m in report.metrics:
    sig = f"p={m.significance:.4f}" if m.significance else "N/A"
    print(f"  {m.metric_name}: {m.percentage_change:+.1f}% ({sig})")
```

---

## Statistical Analysis

Analyze timing data with descriptive statistics:

```python
from src.analyzer.statistical_analyzer import StatisticalAnalyzer

data = [1.23, 1.19, 1.25, 1.21, 1.30, 1.18, 1.22, 1.24, 1.20, 1.21]
analyzer = StatisticalAnalyzer(data)

print(f"Mean: {analyzer.mean():.4f}")
print(f"Median: {analyzer.median():.4f}")
print(f"Std Dev: {analyzer.std_dev():.4f}")
print(f"P95: {analyzer.percentile(95):.4f}")
print(f"P99: {analyzer.percentile(99):.4f}")

ci = analyzer.confidence_interval(0.95)
print(f"95% CI: [{ci[0]:.4f}, {ci[1]:.4f}]")

# Histogram
for start, end, count in analyzer.histogram(bins=5):
    bar = "#" * count
    print(f"  [{start:.3f}, {end:.3f}): {bar} ({count})")

# Outlier detection
outliers = analyzer.detect_outliers(method="iqr")
print(f"Outliers: {outliers}")

# Full summary
summary = analyzer.summary()
print(summary.to_dict())
```

---

## Report Generation

### Text Report
```bash
profiler-toolkit report --input results.json --format text --output report.txt
```

### HTML Report
```bash
profiler-toolkit report --input results.json --format html --output report.html
```

The HTML report includes:
- Color-coded metric tables (green/yellow/red)
- CSS bar charts for visual comparison
- Responsive layout with metric cards

### JSON Report
```bash
profiler-toolkit report --input results.json --format json --output report.json
```

### Python API
```python
from src.reporter.text_reporter import TextReporter
from src.reporter.html_reporter import HTMLReporter
from src.reporter.json_reporter import JSONReporter

data = {
    "cpu": cpu_result.to_dict(),
    "memory": mem_result.to_dict(),
    "bottleneck": analysis.to_dict(),
}

# Text report
text_reporter = TextReporter()
print(text_reporter.generate(data))

# HTML report
html_reporter = HTMLReporter()
html_reporter.save(html_reporter.generate(data), "report.html")

# JSON report
json_reporter = JSONReporter()
json_reporter.save(json_reporter.generate(data), "report.json")
```
