"""Command-line interface for the Performance Profiler Toolkit.

Provides subcommands for profiling running processes, running benchmark
suites, comparing profiling sessions, generating reports, running AI/ML
inference benchmarks, and parsing ETW traces.

Usage:
    python -m src.cli profile --pid <PID> [--duration 10] [--output result.json]
    python -m src.cli benchmark --suite cpu|memory|io|all [--iterations 50]
    python -m src.cli compare --baseline base.json --optimized opt.json
    python -m src.cli report --input data.json --format text|html|json
    python -m src.cli ai-benchmark --model linear|cnn_sim|transformer_sim|all
    python -m src.cli etw --trace-file trace.csv --analyze cpu|io|context-switches|all
"""

import argparse
import json
import logging
import os
import sys
import time
from typing import Any, Dict, List, Optional

from src.profiler.process_profiler import ProcessProfiler
from src.profiler.io_profiler import IOProfiler
from src.benchmarks.benchmark_runner import BenchmarkRunner
from src.benchmarks.benchmark_suite import BenchmarkSuite
from src.analyzer.comparison_engine import ComparisonEngine
from src.analyzer.bottleneck_detector import BottleneckDetector
from src.analyzer.statistical_analyzer import StatisticalAnalyzer
from src.reporter.text_reporter import TextReporter
from src.reporter.html_reporter import HTMLReporter
from src.reporter.json_reporter import JSONReporter
from src.benchmarks.ai_benchmark import AIBenchmark, AIBenchmarkResult
from src.profiler.etw_parser import ETWTraceParser, generate_sample_trace


logger = logging.getLogger("profiler-toolkit")


def setup_logging(verbose: bool = False, log_level: str = "INFO") -> None:
    """Configure logging for the CLI.

    Args:
        verbose: If True, set log level to DEBUG.
        log_level: Log level string (DEBUG, INFO, WARNING, ERROR).
    """
    level = logging.DEBUG if verbose else getattr(logging, log_level.upper(), logging.INFO)
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )


def cmd_profile(args: argparse.Namespace) -> None:
    """Execute the 'profile' subcommand to profile a running process.

    Args:
        args: Parsed command-line arguments with pid, duration, interval, output.
    """
    pid = args.pid
    duration = args.duration
    interval = args.interval
    output = args.output

    logger.info(f"Profiling process PID={pid} for {duration}s (interval={interval}s)")

    # Process profiling
    process_profiler = ProcessProfiler(pid=pid)
    proc_result = process_profiler.profile(duration=duration, interval=interval)

    # I/O profiling for the same PID
    io_profiler = IOProfiler()
    try:
        io_info = io_profiler.profile_process_io(pid=pid, duration=min(duration, 5.0))
        io_data = {
            "pid": io_info.pid,
            "name": io_info.name,
            "disk_read_bytes": io_info.disk_io.read_bytes,
            "disk_write_bytes": io_info.disk_io.write_bytes,
            "total_io_bytes": io_info.total_io_bytes,
        }
    except Exception as e:
        logger.warning(f"Could not profile I/O for PID {pid}: {e}")
        io_data = {}

    # Bottleneck analysis
    detector = BottleneckDetector()
    analysis = detector.analyze(
        cpu_percent=proc_result.avg_cpu_percent,
        memory_percent=0.0,  # Would need system total to calculate
    )

    # Build combined result
    result_data: Dict[str, Any] = {
        "cpu": {
            "avg_cpu_percent": proc_result.avg_cpu_percent,
            "max_cpu_percent": proc_result.max_cpu_percent,
            "total_time": proc_result.duration,
        },
        "memory": {
            "avg_rss": proc_result.avg_rss,
            "max_rss": proc_result.max_rss,
            "peak_memory": proc_result.max_rss,
            "memory_delta": proc_result.max_rss - proc_result.avg_rss,
        },
        "process": proc_result.to_dict(),
        "io": io_data,
        "bottleneck": analysis.to_dict(),
    }

    # Output results
    if output:
        reporter = JSONReporter()
        json_str = reporter.generate(result_data)
        reporter.save(json_str, output)
        logger.info(f"Results saved to {output}")
    else:
        # Print to stdout
        reporter = TextReporter()
        text_report = reporter.generate(result_data)
        print(text_report)


def cmd_benchmark(args: argparse.Namespace) -> None:
    """Execute the 'benchmark' subcommand to run benchmark suites.

    Args:
        args: Parsed command-line arguments with suite, iterations, warmup, output.
    """
    suite_name = args.suite
    iterations = args.iterations
    warmup = args.warmup
    output = args.output

    logger.info(
        f"Running {suite_name} benchmarks ({iterations} iterations, {warmup} warmup)"
    )

    suite = BenchmarkSuite(iterations=iterations, warmup=warmup)

    if suite_name == "cpu":
        results = suite.run_cpu()
    elif suite_name == "memory":
        results = suite.run_memory()
    elif suite_name == "io":
        results = suite.run_io()
    elif suite_name == "all":
        results = suite.run_all()
    else:
        logger.error(f"Unknown benchmark suite: {suite_name}")
        sys.exit(1)

    # Build result data
    benchmark_list = []
    for name, result in results.items():
        logger.info(
            f"  {name}: mean={result.mean_time:.6f}s, "
            f"median={result.median_time:.6f}s, "
            f"p95={result.p95_time:.6f}s"
        )
        benchmark_list.append(result.to_dict())

    result_data: Dict[str, Any] = {
        "benchmark": benchmark_list,
    }

    if output:
        reporter = JSONReporter()
        json_str = reporter.generate(result_data)
        reporter.save(json_str, output)
        logger.info(f"Results saved to {output}")
    else:
        reporter = TextReporter()
        text_report = reporter.generate(result_data)
        print(text_report)


def cmd_compare(args: argparse.Namespace) -> None:
    """Execute the 'compare' subcommand to compare two profiling sessions.

    Args:
        args: Parsed command-line arguments with baseline, optimized, output.
    """
    baseline_path = args.baseline
    optimized_path = args.optimized
    output = args.output

    logger.info(f"Comparing {baseline_path} vs {optimized_path}")

    json_reporter = JSONReporter()

    baseline_data = json_reporter.load(baseline_path)
    optimized_data = json_reporter.load(optimized_path)

    # Extract flat metrics for comparison
    baseline_metrics = _extract_flat_metrics(baseline_data)
    optimized_metrics = _extract_flat_metrics(optimized_data)

    engine = ComparisonEngine()
    report = engine.compare(
        baseline=baseline_metrics,
        optimized=optimized_metrics,
        baseline_label=os.path.basename(baseline_path),
        optimized_label=os.path.basename(optimized_path),
    )

    result_data: Dict[str, Any] = {
        "comparison": report.to_dict(),
    }

    if output:
        reporter = JSONReporter()
        json_str = reporter.generate(result_data)
        reporter.save(json_str, output)
        logger.info(f"Comparison results saved to {output}")
    else:
        reporter = TextReporter()
        text_report = reporter.generate(result_data)
        print(text_report)


def cmd_report(args: argparse.Namespace) -> None:
    """Execute the 'report' subcommand to generate a report from JSON data.

    Args:
        args: Parsed command-line arguments with input, format, output.
    """
    input_path = args.input
    report_format = args.format
    output = args.output

    logger.info(f"Generating {report_format} report from {input_path}")

    json_reporter = JSONReporter()
    data = json_reporter.load(input_path)

    if report_format == "text":
        reporter = TextReporter()
        content = reporter.generate(data)
        suffix = ".txt"
    elif report_format == "html":
        reporter = HTMLReporter()
        content = reporter.generate(data)
        suffix = ".html"
    elif report_format == "json":
        reporter = JSONReporter()
        content = reporter.generate(data, pretty=True)
        suffix = ".json"
    else:
        logger.error(f"Unknown report format: {report_format}")
        sys.exit(1)

    if output:
        output_path = output
    else:
        base = os.path.splitext(input_path)[0]
        output_path = f"{base}_report{suffix}"

    with open(output_path, "w", encoding="utf-8") as f:
        f.write(content)

    logger.info(f"Report saved to {output_path}")


def cmd_ai_benchmark(args: argparse.Namespace) -> None:
    """Execute the 'ai-benchmark' subcommand.

    Args:
        args: Parsed command-line arguments with model, iterations,
              warmup, batch_sizes, output.
    """
    model_types: List[str] = []
    if args.model == "all":
        model_types = list(AIBenchmark.SUPPORTED_MODELS)
    else:
        model_types = [args.model]

    batch_sizes = [int(x) for x in args.batch_sizes.split(",")]
    iterations = args.iterations
    warmup = args.warmup
    output = args.output

    all_results: List[AIBenchmarkResult] = []

    for model in model_types:
        logger.info(
            f"Running AI benchmark: model={model}, "
            f"iterations={iterations}, batch_sizes={batch_sizes}"
        )
        bench = AIBenchmark(
            model_type=model,
            input_size=args.input_size,
            batch_sizes=batch_sizes,
        )
        batch_results = bench.compare_batch_sizes(
            iterations=iterations,
            warmup=warmup,
        )
        all_results.extend(batch_results.values())

    if output:
        result_data: Dict[str, Any] = {
            "ai_benchmark": [r.to_dict() for r in all_results],
        }
        reporter = JSONReporter()
        json_str = reporter.generate(result_data)
        reporter.save(json_str, output)
        logger.info(f"Results saved to {output}")
    else:
        AIBenchmark.print_report(all_results)


def cmd_etw(args: argparse.Namespace) -> None:
    """Execute the 'etw' subcommand.

    Args:
        args: Parsed command-line arguments with trace_file, generate_sample,
              sample_output, analyze, output.
    """
    # Handle --generate-sample first
    if args.generate_sample:
        out_path = args.sample_output or "sample_trace.csv"
        path = generate_sample_trace(output_path=out_path)
        logger.info(f"Sample trace generated: {path}")
        print(f"Sample trace written to {path}")
        return

    if not args.trace_file:
        logger.error("--trace-file is required (or use --generate-sample)")
        sys.exit(1)

    parser = ETWTraceParser(args.trace_file)
    events = parser.parse()
    logger.info(f"Parsed {len(events)} events from {args.trace_file}")

    analyze = args.analyze

    sections: List[str] = []

    if analyze in ("context-switches", "all"):
        cs = parser.analyze_context_switches(events)
        sections.append("=== Context Switch Analysis ===")
        sections.append(f"Total switches  : {cs.total_switches}")
        sections.append(f"Avg time between: {cs.avg_time_between_us:.2f} us")
        sections.append("Top switchers:")
        for name, count in cs.top_switchers[:10]:
            sections.append(f"  {name:<30s} {count}")
        sections.append("")

    if analyze in ("cpu", "all"):
        cpu = parser.analyze_cpu_usage(events)
        sections.append("=== CPU Usage Analysis ===")
        sorted_cpu = sorted(
            cpu.per_process_cpu.items(), key=lambda x: x[1], reverse=True,
        )
        for name, cpu_us in sorted_cpu[:10]:
            sections.append(f"  {name:<30s} {cpu_us:>12.0f} us")
        if cpu.peak_periods:
            sections.append(f"Peak periods: {len(cpu.peak_periods)}")
        sections.append("")

    if analyze in ("io", "all"):
        io_res = parser.analyze_disk_io(events)
        sections.append("=== Disk I/O Analysis ===")
        sections.append(f"Total read      : {io_res.total_read_bytes:,} bytes")
        sections.append(f"Total write     : {io_res.total_write_bytes:,} bytes")
        sections.append(f"Sequential ratio: {io_res.sequential_ratio:.2%}")
        sections.append(f"Avg queue depth : {io_res.avg_queue_depth:.2f}")
        sections.append("")

    if analyze == "all":
        summary = parser.generate_summary(events)
        sections.append("=== Summary ===")
        sections.append(f"Trace duration: {summary.duration_ms:.3f} ms")
        sections.append("Recommendations:")
        for rec in summary.recommendations:
            sections.append(f"  - {rec}")
        sections.append("")

    report_text = "\n".join(sections)

    if args.output:
        with open(args.output, "w", encoding="utf-8") as fh:
            fh.write(report_text)
        logger.info(f"ETW analysis saved to {args.output}")
    else:
        print(report_text)


def _extract_flat_metrics(data: Dict[str, Any]) -> Dict[str, float]:
    """Extract a flat dictionary of numeric metrics from nested profiling data.

    Walks through the data dictionary and pulls out numeric values,
    prefixing them with their section name.

    Args:
        data: Nested profiling data dictionary.

    Returns:
        Flat dictionary of metric_name -> numeric value.
    """
    flat: Dict[str, float] = {}

    for section_key in ["cpu", "memory", "io", "process"]:
        section = data.get(section_key, {})
        if isinstance(section, dict):
            for key, value in section.items():
                if isinstance(value, (int, float)):
                    flat[f"{section_key}.{key}"] = float(value)

    # Also check benchmark results
    bench = data.get("benchmark", [])
    if isinstance(bench, list):
        for item in bench:
            if isinstance(item, dict):
                name = item.get("name", "unnamed")
                for key, value in item.items():
                    if isinstance(value, (int, float)) and key != "timestamp":
                        flat[f"benchmark.{name}.{key}"] = float(value)

    return flat


def build_parser() -> argparse.ArgumentParser:
    """Build and return the CLI argument parser.

    Returns:
        Configured argparse.ArgumentParser with all subcommands.
    """
    parser = argparse.ArgumentParser(
        prog="profiler-toolkit",
        description=(
            "Performance Profiler Toolkit - Analyze and optimize "
            "application and system performance."
        ),
    )

    # Common options
    parser.add_argument(
        "--verbose", "-v",
        action="store_true",
        help="Enable verbose (DEBUG) logging.",
    )
    parser.add_argument(
        "--log-level",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        default="INFO",
        help="Set the logging level (default: INFO).",
    )

    subparsers = parser.add_subparsers(dest="command", help="Available commands")

    # --- profile subcommand ---
    profile_parser = subparsers.add_parser(
        "profile",
        help="Profile a running process by PID.",
    )
    profile_parser.add_argument(
        "--pid",
        type=int,
        required=True,
        help="Process ID to profile.",
    )
    profile_parser.add_argument(
        "--duration",
        type=float,
        default=10.0,
        help="Profiling duration in seconds (default: 10).",
    )
    profile_parser.add_argument(
        "--interval",
        type=float,
        default=0.5,
        help="Sampling interval in seconds (default: 0.5).",
    )
    profile_parser.add_argument(
        "--output", "-o",
        type=str,
        default=None,
        help="Output file path (JSON). If not set, prints to stdout.",
    )

    # --- benchmark subcommand ---
    bench_parser = subparsers.add_parser(
        "benchmark",
        help="Run benchmark suites.",
    )
    bench_parser.add_argument(
        "--suite",
        choices=["cpu", "memory", "io", "all"],
        default="all",
        help="Benchmark suite to run (default: all).",
    )
    bench_parser.add_argument(
        "--iterations",
        type=int,
        default=50,
        help="Number of measured iterations (default: 50).",
    )
    bench_parser.add_argument(
        "--warmup",
        type=int,
        default=5,
        help="Number of warm-up iterations (default: 5).",
    )
    bench_parser.add_argument(
        "--output", "-o",
        type=str,
        default=None,
        help="Output file path (JSON). If not set, prints to stdout.",
    )

    # --- compare subcommand ---
    compare_parser = subparsers.add_parser(
        "compare",
        help="Compare two profiling sessions (baseline vs optimized).",
    )
    compare_parser.add_argument(
        "--baseline",
        type=str,
        required=True,
        help="Path to the baseline profiling results JSON file.",
    )
    compare_parser.add_argument(
        "--optimized",
        type=str,
        required=True,
        help="Path to the optimized profiling results JSON file.",
    )
    compare_parser.add_argument(
        "--output", "-o",
        type=str,
        default=None,
        help="Output file path. If not set, prints to stdout.",
    )

    # --- report subcommand ---
    report_parser = subparsers.add_parser(
        "report",
        help="Generate a report from profiling data.",
    )
    report_parser.add_argument(
        "--input", "-i",
        type=str,
        required=True,
        help="Path to the input profiling results JSON file.",
    )
    report_parser.add_argument(
        "--format", "-f",
        choices=["text", "html", "json"],
        default="text",
        help="Report output format (default: text).",
    )
    report_parser.add_argument(
        "--output", "-o",
        type=str,
        default=None,
        help="Output file path. Auto-generated if not set.",
    )

    # --- ai-benchmark subcommand ---
    ai_parser = subparsers.add_parser(
        "ai-benchmark",
        help="Run AI/ML inference benchmarks across model types and batch sizes.",
    )
    ai_parser.add_argument(
        "--model",
        choices=["linear", "cnn_sim", "transformer_sim", "all"],
        default="all",
        help="Model type to benchmark (default: all).",
    )
    ai_parser.add_argument(
        "--iterations",
        type=int,
        default=100,
        help="Number of measured iterations per configuration (default: 100).",
    )
    ai_parser.add_argument(
        "--warmup",
        type=int,
        default=10,
        help="Number of warm-up iterations (default: 10).",
    )
    ai_parser.add_argument(
        "--batch-sizes",
        type=str,
        default="1,8,32,64",
        help="Comma-separated batch sizes (default: 1,8,32,64).",
    )
    ai_parser.add_argument(
        "--input-size",
        type=int,
        default=256,
        help="Input dimension for the model (default: 256).",
    )
    ai_parser.add_argument(
        "--output", "-o",
        type=str,
        default=None,
        help="Output file path (JSON). If not set, prints to stdout.",
    )

    # --- etw subcommand ---
    etw_parser = subparsers.add_parser(
        "etw",
        help="Parse and analyse ETW (Event Tracing for Windows) trace files.",
    )
    etw_parser.add_argument(
        "--trace-file",
        type=str,
        default=None,
        help="Path to an ETW trace file (.csv, .txt, or .xml).",
    )
    etw_parser.add_argument(
        "--analyze",
        choices=["cpu", "io", "context-switches", "all"],
        default="all",
        help="Analysis type to run (default: all).",
    )
    etw_parser.add_argument(
        "--generate-sample",
        action="store_true",
        help="Generate a sample CSV trace file for testing/demo.",
    )
    etw_parser.add_argument(
        "--sample-output",
        type=str,
        default=None,
        help="Output path for generated sample trace (default: sample_trace.csv).",
    )
    etw_parser.add_argument(
        "--output", "-o",
        type=str,
        default=None,
        help="Output file for analysis results. If not set, prints to stdout.",
    )

    return parser


def main() -> None:
    """Main entry point for the CLI."""
    parser = build_parser()
    args = parser.parse_args()

    setup_logging(verbose=args.verbose, log_level=args.log_level)

    if args.command is None:
        parser.print_help()
        sys.exit(0)

    command_map = {
        "profile": cmd_profile,
        "benchmark": cmd_benchmark,
        "compare": cmd_compare,
        "report": cmd_report,
        "ai-benchmark": cmd_ai_benchmark,
        "etw": cmd_etw,
    }

    handler = command_map.get(args.command)
    if handler:
        try:
            handler(args)
        except KeyboardInterrupt:
            logger.info("Interrupted by user.")
            sys.exit(130)
        except Exception as e:
            logger.error(f"Error: {e}", exc_info=args.verbose)
            sys.exit(1)
    else:
        parser.print_help()
        sys.exit(1)


if __name__ == "__main__":
    main()
