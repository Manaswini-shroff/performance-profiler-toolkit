# Performance Profiler Toolkit

A comprehensive performance profiling and analysis toolkit for Windows applications and system optimization. Designed for systems software engineers who need data-driven insights to identify optimization opportunities and measure the impact of performance improvements.

[![CI](https://github.com/username/performance-profiler-toolkit/actions/workflows/ci.yml/badge.svg)](https://github.com/username/performance-profiler-toolkit/actions/workflows/ci.yml)
[![Python 3.9+](https://img.shields.io/badge/python-3.9+-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

## Features

- **CPU Profiling** - Function-level timing with cProfile, hotspot detection, call frequency analysis
- **Memory Profiling** - Allocation tracking with tracemalloc, leak detection via snapshot comparison
- **I/O Profiling** - Per-process disk and network I/O monitoring with throughput rate calculation
- **Process Profiling** - Per-PID resource monitoring (CPU, RSS, VMS, threads, handles) with time-series sampling
- **Sampling Profiler** - Lightweight statistical profiler using `sys._current_frames()` for low-overhead hotspot detection
- **Bottleneck Detection** - Automatic classification of CPU-bound, I/O-bound, or memory-bound bottlenecks with confidence scoring
- **Before/After Comparison** - Compare profiling sessions with absolute/percentage change and statistical significance testing
- **Statistical Analysis** - Mean, median, percentiles (P50/P90/P95/P99), confidence intervals, outlier detection
- **Benchmark Suite** - Pre-built CPU, memory, and I/O benchmarks with warm-up iterations and cooldown support
- **Multi-Format Reports** - Generate plain text, self-contained HTML, or machine-readable JSON reports

## Architecture

```
+------------------------------------------------------+
|                      CLI Layer                        |
|   profile | benchmark | compare | report             |
+------------------------------------------------------+
        |            |            |           |
+-------v---+ +-----v------+ +--v--------+ +v----------+
| Profilers | | Benchmarks | | Analyzers | | Reporters  |
+-----------+ +------------+ +-----------+ +------------+
| CPU       | | Runner     | | Bottleneck| | Text       |
| Memory    | | Suite      | | Comparison| | HTML       |
| I/O       | |   - CPU    | | Statistics| | JSON       |
| Process   | |   - Memory | |           | |            |
| Sampling  | |   - I/O    | |           | |            |
+-----------+ +------------+ +-----------+ +------------+
        |            |            |
+-------v------------v------------v---------------------+
|            Python Standard Library                     |
|  cProfile | tracemalloc | threading | statistics       |
+------------------------------------------------------+
|                   psutil                              |
|  Process info | Disk I/O | Network I/O | System stats |
+------------------------------------------------------+
|              Windows OS / Hardware                     |
+------------------------------------------------------+
```

## Installation

### Prerequisites

- Python 3.9 or later
- Windows 10/11 (primary target; most features work cross-platform)

### Install from source

```bash
git clone https://github.com/username/performance-profiler-toolkit.git
cd performance-profiler-toolkit
pip install -r requirements.txt
pip install -e .
```

## Usage

### Profile a Running Process

Monitor CPU, memory, threads, and handles for a running process by PID:

```bash
# Profile PID 1234 for 30 seconds, sampling every 0.5s
profiler-toolkit profile --pid 1234 --duration 30 --interval 0.5

# Save results to JSON for later analysis
profiler-toolkit profile --pid 1234 --duration 10 --output results.json
```

### Run Benchmarks

Execute pre-built benchmark suites to establish performance baselines:

```bash
# Run all benchmark suites
profiler-toolkit benchmark --suite all --iterations 100 --warmup 10

# Run only CPU-intensive benchmarks
profiler-toolkit benchmark --suite cpu --iterations 50 --output cpu_bench.json

# Run memory benchmarks
profiler-toolkit benchmark --suite memory --output mem_bench.json

# Run I/O benchmarks
profiler-toolkit benchmark --suite io --output io_bench.json
```

### Compare Profiling Sessions

Compare baseline and optimized runs to quantify improvements:

```bash
# Compare two JSON result files
profiler-toolkit compare --baseline before.json --optimized after.json

# Save comparison report
profiler-toolkit compare --baseline v1.json --optimized v2.json --output comparison.json
```

### Generate Reports

Convert JSON profiling data into formatted reports:

```bash
# Generate a plain text report
profiler-toolkit report --input results.json --format text

# Generate a self-contained HTML report with charts
profiler-toolkit report --input results.json --format html --output report.html

# Generate a machine-readable JSON report
profiler-toolkit report --input results.json --format json --output report.json
```

### Python API

Use the toolkit programmatically for custom profiling workflows:

```python
from src.profiler.cpu_profiler import CPUProfiler
from src.profiler.memory_profiler import MemoryProfiler
from src.analyzer.bottleneck_detector import BottleneckDetector
from src.analyzer.statistical_analyzer import StatisticalAnalyzer
from src.benchmarks.benchmark_runner import BenchmarkRunner

# CPU profiling
cpu_profiler = CPUProfiler()
result = cpu_profiler.profile_function(my_expensive_function, arg1, arg2)
hotspots = cpu_profiler.identify_hotspots(top_n=5)
for hs in hotspots:
    print(f"{hs.name}: {hs.cumtime:.4f}s ({hs.ncalls} calls)")

# Memory profiling
mem_profiler = MemoryProfiler()
mem_result = mem_profiler.profile_function(my_function)
leaks = mem_profiler.detect_leaks()
top_allocs = mem_profiler.get_top_allocations(top_n=5)

# Benchmarking
runner = BenchmarkRunner(iterations=100, warmup=10)
bench_result = runner.run(my_function, name="my_benchmark")
print(f"Mean: {bench_result.mean_time:.6f}s, P95: {bench_result.p95_time:.6f}s")

# Statistical analysis
analyzer = StatisticalAnalyzer(bench_result.wall_times)
summary = analyzer.summary()
print(f"Mean: {summary.mean:.6f}, Std Dev: {summary.std_dev:.6f}")
print(f"95% CI: [{summary.confidence_interval_95[0]:.6f}, {summary.confidence_interval_95[1]:.6f}]")
```

## Sample Output

### Text Report (excerpt)

```
==============================================================================
  PERFORMANCE PROFILER TOOLKIT - ANALYSIS REPORT
==============================================================================
  Generated: 2024-12-15 14:30:00
==============================================================================

  CPU PROFILE
  -----------
  Total Execution Time : 2.3451 seconds
  Total Function Calls : 1,247,893
  Primitive Calls      : 1,245,112

  Top Hotspots:
  Function                                   Calls  Tot Time (s)  Cum Time (s)
  ----------------------------------------   -----  ------------  ------------
  compute_matrix:45(multiply)                1000   1.234567      1.834567
  utils:12(validate_input)                   5000   0.345678      0.445678
  data_loader:89(parse_record)               10000  0.234567      0.334567

  BOTTLENECK ANALYSIS
  -------------------
  Bottleneck Type      : CPU_BOUND
  Confidence           : 87%

  Recommendations:
    1. Profile CPU-intensive functions to identify hotspots.
    2. Consider algorithmic optimizations to reduce computational complexity.
    3. Evaluate parallelization opportunities using multiprocessing.
```

## Testing

```bash
# Run all tests
pytest tests/ -v

# Run specific test module
pytest tests/test_cpu_profiler.py -v

# Run with coverage (if coverage is installed)
pytest tests/ -v --tb=short
```

## Project Structure

```
performance-profiler-toolkit/
+-- src/
|   +-- profiler/          # CPU, memory, I/O, process, sampling profilers
|   +-- analyzer/          # Bottleneck detection, comparison, statistics
|   +-- reporter/          # Text, HTML, JSON report generators
|   +-- benchmarks/        # Benchmark runner and pre-built suites
|   +-- cli.py             # CLI entry point with argparse subcommands
+-- tests/                 # pytest test suite
+-- docs/                  # Architecture, usage guide, sample reports
+-- .github/workflows/     # CI pipeline (pytest + flake8)
```

## Key Design Decisions

- **No heavy dependencies**: Only `psutil` as the runtime dependency. All profiling uses Python stdlib modules (`cProfile`, `tracemalloc`, `threading`).
- **Dataclass-based results**: All profiling results use `@dataclass` for structured, type-safe, serializable data containers.
- **Separation of concerns**: Profiling, analysis, and reporting are independent layers that communicate through data classes.
- **Statistical rigor**: Benchmark results include confidence intervals, percentile distributions, and optional significance testing for comparisons.

## Relevant Skills Demonstrated

- **Performance analysis & debugging** on Windows systems
- **Data-driven optimization** with statistical confidence
- **Systems-level profiling** (CPU, memory, I/O, process handles/threads)
- **Python systems programming** with `psutil`, `cProfile`, `tracemalloc`
- **Clean architecture** with type hints, docstrings, and comprehensive tests

## License

This project is licensed under the MIT License. See [LICENSE](LICENSE) for details.
