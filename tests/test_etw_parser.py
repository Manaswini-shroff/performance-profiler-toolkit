"""Tests for the ETW trace parser module."""

import csv
import os
import tempfile

import pytest

from src.profiler.etw_parser import (
    ETWTraceParser,
    TraceEvent,
    ContextSwitchAnalysis,
    CPUUsageAnalysis,
    DiskIOAnalysis,
    TraceSummary,
    WaitChainAnalysis,
    generate_sample_trace,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture()
def sample_csv_path(tmp_path: os.PathLike) -> str:
    """Generate a sample CSV trace in a temp directory and return its path."""
    out = os.path.join(str(tmp_path), "sample_trace.csv")
    return generate_sample_trace(output_path=out, num_events=200, seed=123)


@pytest.fixture()
def parser_with_events(sample_csv_path: str) -> ETWTraceParser:
    """Return an ETWTraceParser that has already parsed the sample CSV."""
    p = ETWTraceParser(sample_csv_path)
    p.parse()
    return p


# ---------------------------------------------------------------------------
# Parsing tests
# ---------------------------------------------------------------------------

class TestParseCSV:
    """Tests for CSV trace parsing."""

    def test_parse_csv(self, sample_csv_path: str) -> None:
        """Parsing a sample CSV should return a non-empty list of events."""
        parser = ETWTraceParser(sample_csv_path)
        events = parser.parse()

        assert isinstance(events, list)
        assert len(events) == 200
        assert all(isinstance(e, TraceEvent) for e in events)

    def test_event_fields_populated(self, sample_csv_path: str) -> None:
        """Every parsed event should have basic fields populated."""
        parser = ETWTraceParser(sample_csv_path)
        events = parser.parse()

        for ev in events:
            assert ev.process_name != ""
            assert ev.pid > 0
            assert ev.tid > 0
            assert ev.event_type in ("CSwitch", "CPU", "DiskIO")
            assert ev.timestamp >= 0

    def test_file_not_found(self) -> None:
        """Parsing a non-existent file should raise FileNotFoundError."""
        parser = ETWTraceParser("nonexistent_trace.csv")
        with pytest.raises(FileNotFoundError):
            parser.parse()

    def test_unsupported_extension(self, tmp_path: os.PathLike) -> None:
        """An unsupported extension should raise ValueError."""
        bad_file = os.path.join(str(tmp_path), "trace.xyz")
        with open(bad_file, "w") as fh:
            fh.write("data")
        parser = ETWTraceParser(bad_file)
        with pytest.raises(ValueError, match="Unsupported trace file extension"):
            parser.parse()


# ---------------------------------------------------------------------------
# Context-switch analysis
# ---------------------------------------------------------------------------

class TestContextSwitchAnalysis:
    """Tests for context-switch analysis."""

    def test_switch_counts(self, parser_with_events: ETWTraceParser) -> None:
        """Total switches should be > 0 and per-process should sum to total."""
        result = parser_with_events.analyze_context_switches()

        assert isinstance(result, ContextSwitchAnalysis)
        assert result.total_switches > 0
        assert sum(result.per_process.values()) == result.total_switches

    def test_top_switchers_sorted(self, parser_with_events: ETWTraceParser) -> None:
        """top_switchers should be sorted descending by count."""
        result = parser_with_events.analyze_context_switches()
        counts = [c for _, c in result.top_switchers]
        assert counts == sorted(counts, reverse=True)

    def test_avg_time_between(self, parser_with_events: ETWTraceParser) -> None:
        """avg_time_between_us should be positive when there are switches."""
        result = parser_with_events.analyze_context_switches()
        if result.total_switches >= 2:
            assert result.avg_time_between_us > 0


# ---------------------------------------------------------------------------
# CPU-usage analysis
# ---------------------------------------------------------------------------

class TestCPUUsageAnalysis:
    """Tests for CPU-usage analysis."""

    def test_cpu_per_process(self, parser_with_events: ETWTraceParser) -> None:
        """per_process_cpu values should all be non-negative."""
        result = parser_with_events.analyze_cpu_usage()

        assert isinstance(result, CPUUsageAnalysis)
        for name, cpu_us in result.per_process_cpu.items():
            assert cpu_us >= 0, f"{name} had negative CPU time"

    def test_cpu_total_adds_up(self, parser_with_events: ETWTraceParser) -> None:
        """Sum of per-process CPU time should equal the total of all durations."""
        events = [
            e for e in parser_with_events._events
            if e.event_type.lower() in ("cpu", "cpuusage", "sampledprofile", "cpu_usage")
        ]
        expected_total = sum(e.duration_us for e in events)
        result = parser_with_events.analyze_cpu_usage()
        actual_total = sum(result.per_process_cpu.values())

        assert abs(actual_total - expected_total) < 1e-6


# ---------------------------------------------------------------------------
# Disk-I/O analysis
# ---------------------------------------------------------------------------

class TestDiskIOAnalysis:
    """Tests for disk-I/O analysis."""

    def test_disk_io_totals(self, parser_with_events: ETWTraceParser) -> None:
        """Total read + write bytes should be non-negative."""
        result = parser_with_events.analyze_disk_io()

        assert isinstance(result, DiskIOAnalysis)
        assert result.total_read_bytes >= 0
        assert result.total_write_bytes >= 0

    def test_per_process_io(self, parser_with_events: ETWTraceParser) -> None:
        """Per-process I/O should sum to totals."""
        result = parser_with_events.analyze_disk_io()

        sum_read = sum(v["read_bytes"] for v in result.per_process_io.values())
        sum_write = sum(v["write_bytes"] for v in result.per_process_io.values())

        assert sum_read == result.total_read_bytes
        assert sum_write == result.total_write_bytes

    def test_sequential_ratio_range(self, parser_with_events: ETWTraceParser) -> None:
        """sequential_ratio should be between 0 and 1."""
        result = parser_with_events.analyze_disk_io()
        assert 0.0 <= result.sequential_ratio <= 1.0


# ---------------------------------------------------------------------------
# Summary generation
# ---------------------------------------------------------------------------

class TestSummaryGeneration:
    """Tests for the generate_summary method."""

    def test_summary_has_all_sections(self, parser_with_events: ETWTraceParser) -> None:
        """The summary should contain all expected fields."""
        summary = parser_with_events.generate_summary()

        assert isinstance(summary, TraceSummary)
        assert summary.duration_ms > 0
        assert isinstance(summary.top_cpu, list)
        assert isinstance(summary.top_io, list)
        assert isinstance(summary.context_switch_hotspots, list)
        assert isinstance(summary.recommendations, list)
        assert len(summary.recommendations) > 0

    def test_summary_top_n_limit(self, parser_with_events: ETWTraceParser) -> None:
        """top_cpu / top_io should respect the top_n parameter."""
        summary = parser_with_events.generate_summary(top_n=3)
        assert len(summary.top_cpu) <= 3
        assert len(summary.top_io) <= 3
        assert len(summary.context_switch_hotspots) <= 3


# ---------------------------------------------------------------------------
# Edge cases
# ---------------------------------------------------------------------------

class TestEdgeCases:
    """Tests for edge-case / error handling."""

    def test_empty_trace(self, tmp_path: os.PathLike) -> None:
        """An empty CSV (header only) should be handled gracefully."""
        empty_csv = os.path.join(str(tmp_path), "empty.csv")
        with open(empty_csv, "w", newline="", encoding="utf-8") as fh:
            writer = csv.writer(fh)
            writer.writerow(["Timestamp", "Process", "PID", "TID",
                             "EventType", "Duration", "CPU", "Details"])

        parser = ETWTraceParser(empty_csv)
        events = parser.parse()
        assert events == []

        summary = parser.generate_summary()
        assert summary.duration_ms == 0.0
        assert "No events found" in summary.recommendations[0]

    def test_malformed_csv(self, tmp_path: os.PathLike) -> None:
        """Rows with non-numeric values should be skipped, not crash."""
        bad_csv = os.path.join(str(tmp_path), "bad.csv")
        with open(bad_csv, "w", newline="", encoding="utf-8") as fh:
            writer = csv.writer(fh)
            writer.writerow(["Timestamp", "Process", "PID", "TID",
                             "EventType", "Duration", "CPU", "Details"])
            writer.writerow(["not_a_number", "proc.exe", "abc", "def",
                             "CSwitch", "???", "x", "some detail"])
            writer.writerow(["100.0", "good.exe", "10", "20",
                             "CPU", "50.0", "0", "valid"])

        parser = ETWTraceParser(bad_csv)
        events = parser.parse()

        # The malformed row should still be parsed (with 0 defaults)
        # or skipped, and the good row should always be present.
        assert len(events) >= 1
        good_events = [e for e in events if e.process_name == "good.exe"]
        assert len(good_events) == 1

    def test_wait_chain_analysis(self, parser_with_events: ETWTraceParser) -> None:
        """Wait-chain analysis should return a valid WaitChainAnalysis."""
        result = parser_with_events.analyze_wait_chain()
        assert isinstance(result, WaitChainAnalysis)
        assert isinstance(result.chains, list)
        assert isinstance(result.critical_path, list)
        assert isinstance(result.potential_deadlocks, list)


# ---------------------------------------------------------------------------
# Sample trace generator
# ---------------------------------------------------------------------------

class TestSampleTraceGenerator:
    """Tests for the generate_sample_trace helper."""

    def test_generates_file(self, tmp_path: os.PathLike) -> None:
        """Should create a CSV file at the specified path."""
        out = os.path.join(str(tmp_path), "gen.csv")
        path = generate_sample_trace(output_path=out, num_events=50)
        assert os.path.isfile(path)

    def test_deterministic_with_seed(self, tmp_path: os.PathLike) -> None:
        """Two runs with the same seed should produce identical files."""
        p1 = os.path.join(str(tmp_path), "a.csv")
        p2 = os.path.join(str(tmp_path), "b.csv")
        generate_sample_trace(output_path=p1, num_events=50, seed=99)
        generate_sample_trace(output_path=p2, num_events=50, seed=99)

        with open(p1) as f1, open(p2) as f2:
            assert f1.read() == f2.read()
