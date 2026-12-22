# Sample Report

This document shows example output from the Performance Profiler Toolkit across different report types and analysis modes.

---

## 1. CPU Profiling Output

```
==============================================================================
  PERFORMANCE PROFILER TOOLKIT - ANALYSIS REPORT
==============================================================================
  Generated: 2024-12-15 14:30:00
==============================================================================

  CPU PROFILE
  ----------------------------------------------------------------------------
  Total Execution Time : 3.2847 seconds
  Total Function Calls : 2,543,891
  Primitive Calls      : 2,540,112

  Top Hotspots:
  Function                                       Calls   Tot Time (s)  Cum Time (s)
  ---------------------------------------------  ------  ------------  ------------
  matrix_ops:45(multiply_matrices)               1000    1.456789      2.156789
  data_processor:112(transform_records)          5000    0.567890      0.867890
  validator:23(validate_schema)                  10000   0.345678      0.445678
  serializer:67(encode_json)                     5000    0.234567      0.334567
  cache:89(lookup)                               20000   0.123456      0.223456
```

---

## 2. Memory Profiling Output

```
  MEMORY PROFILE
  ----------------------------------------------------------------------------
  Peak Memory          : 45.2 MB
  Current Memory       : 38.7 MB
  Memory Before        : 12.1 MB
  Memory After         : 38.7 MB
  Memory Delta         : 26.6 MB

  Top Allocations:
  File:Line                                      Size      Count
  ---------------------------------------------  --------  -----
  data_loader.py:45                              12.3 MB   50000
  matrix_ops.py:67                               8.7 MB    10000
  serializer.py:23                               3.2 MB    25000
  cache.py:89                                    1.8 MB    5000
  validator.py:12                                0.6 MB    8000

  Potential Memory Leaks:
  File:Line                                      Size Growth  Count Growth
  ---------------------------------------------  -----------  -----------
  data_loader.py:45                              +8.1 MB      +30000
  cache.py:102                                   +1.2 MB      +3000
```

---

## 3. I/O Profiling Output

```
  I/O PROFILE
  ----------------------------------------------------------------------------
  Duration             : 10.00 seconds

  Disk I/O:
    Read               : 125.4 MB
    Written            : 45.2 MB
    Read Rate          : 12.5 MB/s
    Write Rate         : 4.5 MB/s

  Network I/O:
    Sent               : 2.3 MB
    Received           : 15.7 MB
    Send Rate          : 235.5 KB/s
    Recv Rate          : 1.6 MB/s

  I/O-Heavy Processes:
  PID     Name                   Total I/O
  ------  ---------------------  ---------
  4523    chrome.exe             89.2 MB
  1234    python.exe             45.6 MB
  892     svchost.exe            12.3 MB
  5678    explorer.exe           5.4 MB
  3456    SearchIndexer.exe      3.2 MB
```

---

## 4. Bottleneck Analysis Output

```
  BOTTLENECK ANALYSIS
  ----------------------------------------------------------------------------
  Bottleneck Type      : CPU_BOUND
  Confidence           : 87%

  Pressure Scores:
    CPU                : 0.92 / 1.00  [========================      ]
    I/O                : 0.15 / 1.00  [====                          ]
    Memory             : 0.38 / 1.00  [==========                    ]

  Recommendations:
    1. Profile CPU-intensive functions to identify hotspots.
    2. Consider algorithmic optimizations to reduce computational complexity.
    3. Evaluate parallelization opportunities using multiprocessing or threading.
    4. Check for unnecessary computations or redundant calculations.
    5. Consider using compiled extensions (Cython, C) for critical paths.
    6. CRITICAL: CPU is near 100%. Immediate optimization required.
```

---

## 5. Benchmark Results Output

```
  BENCHMARK RESULTS
  ----------------------------------------------------------------------------
  Benchmark: matrix_multiply
    Iterations         : 100
    Mean Time          : 0.023456 s
    Median Time        : 0.022890 s
    Std Dev            : 0.002345 s
    Min Time           : 0.019876 s
    Max Time           : 0.034567 s

  Benchmark: prime_sieve
    Iterations         : 100
    Mean Time          : 0.004567 s
    Median Time        : 0.004234 s
    Std Dev            : 0.000567 s
    Min Time           : 0.003890 s
    Max Time           : 0.007654 s

  Benchmark: file_write_read
    Iterations         : 100
    Mean Time          : 0.012345 s
    Median Time        : 0.011890 s
    Std Dev            : 0.001234 s
    Min Time           : 0.010567 s
    Max Time           : 0.018765 s
```

---

## 6. Comparison Report Output

```
  COMPARISON: v1.0_baseline.json vs v2.0_optimized.json
  ----------------------------------------------------------------------------
  Overall Improvement  : 32.5%

  Metric                   Baseline    Optimized    Change %     Status
  -----------------------  ----------  ----------   ----------   ----------
  total_time               2.3451      1.5678       -33.2%       IMPROVED
  peak_memory              47185920    38912000     -17.5%       IMPROVED
  total_calls              2543891     2103456      -17.3%       IMPROVED
  avg_cpu_percent          87.3000     62.1000      -28.9%       IMPROVED
  io_wait_percent          5.2000      7.8000       +50.0%       REGRESSED

  Summary:
  Compared 5 metrics.
    Improvements: 4, Regressions: 1, Unchanged: 0.
    Overall improvement: 32.5%.
    WARNING: Regressions detected in: io_wait_percent.
```

---

## 7. Statistical Analysis Output

```
  STATISTICAL ANALYSIS
  ----------------------------------------------------------------------------
  Count                : 100
  Mean                 : 0.023456
  Median               : 0.022890
  Std Dev              : 0.002345
  Variance             : 0.000006
  Min                  : 0.019876
  Max                  : 0.034567
  P50                  : 0.022890
  P90                  : 0.026789
  P95                  : 0.028901
  P99                  : 0.032456
  IQR                  : 0.003210
  95% CI               : [0.022990, 0.023922]
  Outliers             : 2
```

---

## 8. JSON Report Structure

```json
{
  "metadata": {
    "timestamp": "2024-12-15T14:30:00",
    "timestamp_unix": 1734271800.0,
    "profiler_version": "1.0.0",
    "system_info": {
      "platform": "Windows",
      "platform_version": "10.0.22631",
      "architecture": "AMD64",
      "processor": "Intel64 Family 6 Model 140 Stepping 1",
      "cpu_count": 8,
      "cpu_count_physical": 4,
      "total_memory_bytes": 17179869184,
      "available_memory_bytes": 8589934592,
      "python_version": "3.11.7",
      "hostname": "WORKSTATION-01"
    }
  },
  "cpu": {
    "total_time": 2.3451,
    "total_calls": 2543891,
    "primitive_calls": 2540112,
    "hotspots": [
      {
        "name": "matrix_ops:45(multiply_matrices)",
        "ncalls": 1000,
        "tottime": 1.456789,
        "cumtime": 2.156789
      }
    ]
  },
  "memory": {
    "peak_memory": 47398912,
    "current_memory": 40579072,
    "memory_delta": 27893760,
    "top_allocations": [],
    "leak_candidates": []
  },
  "bottleneck": {
    "bottleneck_type": "CPU_BOUND",
    "confidence": 0.87,
    "cpu_score": 0.92,
    "io_score": 0.15,
    "memory_score": 0.38,
    "recommendations": [
      "Profile CPU-intensive functions to identify hotspots.",
      "Consider algorithmic optimizations to reduce computational complexity."
    ]
  },
  "benchmark": [
    {
      "name": "matrix_multiply",
      "iterations": 100,
      "mean_time": 0.023456,
      "median_time": 0.022890,
      "std_dev": 0.002345,
      "p95_time": 0.028901,
      "p99_time": 0.032456
    }
  ]
}
```

---

*Report generated by Performance Profiler Toolkit v1.0.0*
