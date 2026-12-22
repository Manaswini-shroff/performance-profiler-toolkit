# Architecture

## Overview

The Performance Profiler Toolkit follows a layered architecture with clear separation between data collection (profiling), analysis, and presentation (reporting). Each layer communicates through well-defined dataclass structures.

## Component Diagram

```
+--------------------------------------------------------------+
|                     CLI Entry Point                           |
|                      src/cli.py                               |
|  Subcommands: profile | benchmark | compare | report          |
+--------------------------------------------------------------+
         |              |              |              |
         v              v              v              v
+---------------+ +-------------+ +-------------+ +-------------+
|   Profilers   | | Benchmarks  | |  Analyzers  | |  Reporters  |
+---------------+ +-------------+ +-------------+ +-------------+
| cpu_profiler  | | benchmark_  | | bottleneck_ | | text_       |
|   CPUProfiler | |   runner    | |   detector  | |   reporter  |
|   cProfile    | |   BenchmarkR| |   Bottleneck| |   TextRepor |
|               | |             | |   Detector  | |             |
| memory_       | | benchmark_  | |             | | html_       |
|   profiler    | |   suite     | | comparison_ | |   reporter  |
|   MemoryProf  | |   Benchmark | |   engine    | |   HTMLRepor |
|   tracemalloc | |   Suite     | |   Comparison| |             |
|               | |             | |   Engine    | | json_       |
| io_profiler   | |   CPU tests | |             | |   reporter  |
|   IOProfiler  | |   Mem tests | | statistical_| |   JSONRepor |
|   psutil disk | |   I/O tests | |   analyzer  | |             |
|   psutil net  | |             | |   Statistical|             |
|               | |             | |   Analyzer  | |             |
| process_      | |             | |             | |             |
|   profiler    | |             | |             | |             |
|   ProcessProf | |             | |             | |             |
|   psutil proc | |             | |             | |             |
|               | |             | |             | |             |
| sampling_     | |             | |             | |             |
|   profiler    | |             | |             | |             |
|   SamplingProf| |             | |             | |             |
|   sys._frames | |             | |             | |             |
+---------------+ +-------------+ +-------------+ +-------------+
         |              |              |              |
         v              v              v              v
+--------------------------------------------------------------+
|              Dataclass Result Containers                      |
|  ProfilingResult | MemoryProfilingResult | BenchmarkResult    |
|  IOProfilingResult | BottleneckAnalysis | ComparisonReport    |
|  StatsSummary | ProcessProfilingResult | SamplingResult       |
+--------------------------------------------------------------+
         |
         v
+--------------------------------------------------------------+
|             Python Standard Library                           |
|  cProfile | tracemalloc | threading | sys | time | math      |
+--------------------------------------------------------------+
|                     psutil                                    |
|  Process | cpu_percent | memory_info | disk_io_counters       |
|  net_io_counters | virtual_memory | num_handles               |
+--------------------------------------------------------------+
|                Windows OS / Hardware                           |
+--------------------------------------------------------------+
```

## Data Flow

### Profiling Flow

1. **Input**: User specifies a PID or callable function
2. **Collection**: Profiler modules collect raw data using stdlib/psutil
3. **Structuring**: Raw data is wrapped in dataclass result containers
4. **Analysis**: Analyzers consume result dataclasses to produce insights
5. **Output**: Reporters serialize analysis into text/HTML/JSON reports

### Benchmark Flow

1. **Configuration**: User selects suite (CPU/memory/I/O) and parameters
2. **Warm-up**: Runner executes N warm-up iterations (discarded)
3. **Measurement**: Runner executes M iterations, timing each
4. **Statistics**: StatisticalAnalyzer computes mean, percentiles, CI
5. **Reporting**: Results formatted for display or JSON export

### Comparison Flow

1. **Input**: Two JSON result files (baseline and optimized)
2. **Parsing**: JSONReporter loads and deserializes both files
3. **Metric Extraction**: Flat numeric metrics extracted from nested data
4. **Comparison**: ComparisonEngine computes per-metric deltas and changes
5. **Classification**: Each metric classified as improved/regressed/unchanged
6. **Significance**: Optional t-test for multi-run statistical significance
7. **Output**: ComparisonReport with summary and recommendations

## Key Design Principles

- **Minimal dependencies**: Only `psutil` at runtime; stdlib for profiling
- **Immutable results**: Dataclasses represent profiling snapshots
- **Composable**: Profilers, analyzers, and reporters are independent
- **Testable**: All components accept injected data, enabling unit tests with mocked system calls
- **Type-safe**: Full type hints throughout, compatible with mypy

## Module Responsibilities

| Module | Responsibility | Key Dependencies |
|--------|---------------|-----------------|
| `cpu_profiler` | Function-level CPU timing | `cProfile`, `pstats` |
| `memory_profiler` | Memory allocation tracking | `tracemalloc` |
| `io_profiler` | Disk and network I/O monitoring | `psutil` |
| `process_profiler` | Per-PID resource monitoring | `psutil` |
| `sampling_profiler` | Statistical call-stack sampling | `sys`, `threading` |
| `bottleneck_detector` | Bottleneck classification | None (pure logic) |
| `comparison_engine` | Before/after comparison | `math` |
| `statistical_analyzer` | Descriptive statistics | `math` |
| `text_reporter` | Plain text report generation | None |
| `html_reporter` | HTML report with CSS charts | `html` |
| `json_reporter` | JSON serialization | `json`, `psutil` |
| `benchmark_runner` | Benchmark execution engine | `gc`, `time` |
| `benchmark_suite` | Pre-built benchmark tests | `math`, `tempfile`, `os` |
