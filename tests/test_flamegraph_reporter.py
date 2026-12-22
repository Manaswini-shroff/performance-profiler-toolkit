"""Tests for the flame graph reporter module."""

import os
import tempfile
import unittest

from src.profiler.cpu_profiler import FunctionStats, ProfilingResult
from src.reporter.flamegraph_reporter import FlameGraphReporter, _CallNode


def _make_profiling_result(
    stats: list[FunctionStats] | None = None,
    total_time: float = 1.0,
) -> ProfilingResult:
    """Helper to create a ProfilingResult with fake data."""
    if stats is None:
        stats = [
            FunctionStats(
                name="module.py:10(foo)",
                ncalls=100,
                tottime=0.5,
                percall_tottime=0.005,
                cumtime=0.8,
                percall_cumtime=0.008,
                filename="module.py",
                lineno=10,
            ),
            FunctionStats(
                name="module.py:20(bar)",
                ncalls=50,
                tottime=0.3,
                percall_tottime=0.006,
                cumtime=0.3,
                percall_cumtime=0.006,
                filename="module.py",
                lineno=20,
            ),
            FunctionStats(
                name="utils.py:5(helper)",
                ncalls=200,
                tottime=0.15,
                percall_tottime=0.00075,
                cumtime=0.15,
                percall_cumtime=0.00075,
                filename="utils.py",
                lineno=5,
            ),
        ]
    return ProfilingResult(
        function_stats=stats,
        total_time=total_time,
        total_calls=sum(s.ncalls for s in stats),
        primitive_calls=sum(s.ncalls for s in stats),
        hotspots=stats[:3],
    )


class TestFoldedStacks(unittest.TestCase):
    """Tests for folded stack output."""

    def test_folded_output_not_empty(self):
        reporter = FlameGraphReporter()
        result = _make_profiling_result()
        output = reporter.generate_folded_stacks(result)
        self.assertTrue(len(output) > 0)

    def test_folded_format_has_space_separated_count(self):
        reporter = FlameGraphReporter()
        result = _make_profiling_result()
        output = reporter.generate_folded_stacks(result)
        for line in output.strip().splitlines():
            parts = line.rsplit(" ", 1)
            self.assertEqual(len(parts), 2, f"Bad line format: {line!r}")
            self.assertTrue(parts[1].isdigit(), f"Count not integer: {line!r}")

    def test_folded_contains_function_names(self):
        reporter = FlameGraphReporter()
        result = _make_profiling_result()
        output = reporter.generate_folded_stacks(result)
        self.assertIn("foo", output)
        self.assertIn("bar", output)

    def test_empty_profiling_result(self):
        reporter = FlameGraphReporter()
        result = ProfilingResult()
        output = reporter.generate_folded_stacks(result)
        self.assertEqual(output, "")


class TestSVGGeneration(unittest.TestCase):
    """Tests for SVG flame graph output."""

    def test_svg_contains_svg_tag(self):
        reporter = FlameGraphReporter()
        result = _make_profiling_result()
        svg = reporter.generate_svg(result)
        self.assertIn("<svg", svg)
        self.assertIn("</svg>", svg)

    def test_svg_contains_title(self):
        reporter = FlameGraphReporter()
        result = _make_profiling_result()
        svg = reporter.generate_svg(result)
        self.assertIn("Flame Graph", svg)

    def test_svg_contains_function_names(self):
        reporter = FlameGraphReporter()
        result = _make_profiling_result()
        svg = reporter.generate_svg(result)
        # At least one function should appear as a title tooltip
        self.assertTrue("foo" in svg or "bar" in svg or "helper" in svg)

    def test_svg_write_to_file(self):
        reporter = FlameGraphReporter()
        result = _make_profiling_result()
        with tempfile.NamedTemporaryFile(
            suffix=".svg", delete=False, mode="w"
        ) as tmp:
            tmp_path = tmp.name

        try:
            svg = reporter.generate_svg(result, output_path=tmp_path)
            self.assertTrue(os.path.exists(tmp_path))
            with open(tmp_path, "r", encoding="utf-8") as f:
                content = f.read()
            self.assertIn("<svg", content)
            self.assertEqual(svg, content)
        finally:
            os.unlink(tmp_path)

    def test_svg_empty_result(self):
        reporter = FlameGraphReporter()
        result = ProfilingResult()
        svg = reporter.generate_svg(result)
        self.assertIn("<svg", svg)
        self.assertIn("</svg>", svg)


class TestCallTree(unittest.TestCase):
    """Tests for internal call tree building."""

    def test_build_call_tree_groups_by_file(self):
        result = _make_profiling_result()
        tree = FlameGraphReporter._build_call_tree(result)
        # module.py and utils.py should be separate roots
        root_names = {n.name for n in tree}
        self.assertIn("module.py", root_names)
        self.assertIn("utils.py", root_names)

    def test_collapse_stacks_produces_tuples(self):
        result = _make_profiling_result()
        tree = FlameGraphReporter._build_call_tree(result)
        stacks = FlameGraphReporter._collapse_stacks(tree)
        self.assertIsInstance(stacks, list)
        for path, count in stacks:
            self.assertIsInstance(path, str)
            self.assertIsInstance(count, int)
            self.assertGreater(count, 0)


class TestColorGeneration(unittest.TestCase):
    """Tests for the name-to-color hash function."""

    def test_produces_valid_rgb(self):
        color = FlameGraphReporter._color_for_name("some_function")
        self.assertTrue(color.startswith("rgb("))
        self.assertTrue(color.endswith(")"))

    def test_deterministic(self):
        c1 = FlameGraphReporter._color_for_name("test")
        c2 = FlameGraphReporter._color_for_name("test")
        self.assertEqual(c1, c2)

    def test_different_names_different_colors(self):
        c1 = FlameGraphReporter._color_for_name("alpha")
        c2 = FlameGraphReporter._color_for_name("beta")
        # Technically could collide, but extremely unlikely
        self.assertNotEqual(c1, c2)


if __name__ == "__main__":
    unittest.main()
