"""Flame graph data generator for CPU profiling visualization.

Generates folded stack traces compatible with Brendan Gregg's FlameGraph
tool (https://github.com/brendangregg/FlameGraph).  Also includes a
lightweight inline SVG flame graph renderer that requires no external
tools or dependencies.
"""

from __future__ import annotations

import hashlib
import html
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from src.profiler.cpu_profiler import FunctionStats, ProfilingResult


@dataclass
class _CallNode:
    """Internal node in the call tree."""

    name: str
    self_time: float = 0.0
    total_time: float = 0.0
    call_count: int = 0
    children: Dict[str, "_CallNode"] = field(default_factory=dict)


class FlameGraphReporter:
    """Generates flame-graph-compatible data from CPU profiling results.

    Supports two output modes:

    1. **Folded stacks** — a text format where each line is
       ``func1;func2;func3 <count>`` compatible with Brendan Gregg's
       ``flamegraph.pl`` tool.
    2. **Inline SVG** — a self-contained SVG flame graph that can be
       opened directly in a browser with no external tools required.
    """

    # Default SVG dimensions
    SVG_WIDTH = 1200
    FRAME_HEIGHT = 18
    FONT_SIZE = 12
    MIN_WIDTH_PX = 2  # Frames narrower than this are hidden

    def generate_folded_stacks(self, profiling_result: ProfilingResult) -> str:
        """Convert a CPU profiling result into the folded stack format.

        Each output line has the form::

            caller;callee;leaf <sample_count>

        where *sample_count* is derived from ``tottime`` scaled to
        microseconds so the output is a positive integer suitable for
        flame graph tools.

        Args:
            profiling_result: A :class:`ProfilingResult` from
                :meth:`CPUProfiler.profile_function`.

        Returns:
            Multi-line string in folded stack format.
        """
        tree = self._build_call_tree(profiling_result)
        stacks = self._collapse_stacks(tree)

        lines: List[str] = []
        for stack_path, count in sorted(stacks, key=lambda s: -s[1]):
            if count > 0:
                lines.append(f"{stack_path} {count}")
        return "\n".join(lines)

    def generate_svg(
        self,
        profiling_result: ProfilingResult,
        output_path: Optional[str] = None,
    ) -> str:
        """Generate a self-contained SVG flame graph.

        The SVG uses inline styles and requires no JavaScript or
        external CSS.  Hover tooltips show function name, time, and
        percentage.

        Args:
            profiling_result: A :class:`ProfilingResult` from
                :meth:`CPUProfiler.profile_function`.
            output_path: If provided, the SVG is also written to this
                file path.

        Returns:
            SVG content as a string.
        """
        tree = self._build_call_tree(profiling_result)
        total_time = profiling_result.total_time or 1e-9

        # Flatten into renderable frames: (depth, x_offset_frac, width_frac, name, self_time)
        frames: List[Tuple[int, float, float, str, float]] = []
        self._flatten_for_svg(tree, depth=0, x_offset=0.0,
                              total=total_time, frames=frames)

        max_depth = max((f[0] for f in frames), default=0) + 1
        svg_height = max_depth * self.FRAME_HEIGHT + 40  # padding

        elements: List[str] = []
        for depth, x_frac, w_frac, name, stime in frames:
            x = x_frac * self.SVG_WIDTH
            w = w_frac * self.SVG_WIDTH
            if w < self.MIN_WIDTH_PX:
                continue

            # y: flame graphs grow upward; SVG y=0 is top
            y = svg_height - (depth + 1) * self.FRAME_HEIGHT - 20

            color = self._color_for_name(name)
            pct = (stime / total_time) * 100 if total_time > 0 else 0
            tooltip = f"{html.escape(name)} ({stime*1000:.2f}ms, {pct:.1f}%)"

            # Truncate label to fit
            max_chars = int(w / (self.FONT_SIZE * 0.6))
            label = name if len(name) <= max_chars else name[:max(max_chars - 2, 0)] + ".."
            label = html.escape(label) if max_chars >= 3 else ""

            elements.append(
                f'  <g>'
                f'<title>{tooltip}</title>'
                f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" '
                f'height="{self.FRAME_HEIGHT - 1}" '
                f'fill="{color}" rx="1" ry="1"/>'
                f'<text x="{x + 2:.1f}" y="{y + self.FRAME_HEIGHT - 4:.1f}" '
                f'font-size="{self.FONT_SIZE}" font-family="monospace" '
                f'fill="#000" clip-path="url(#clip)">{label}</text>'
                f'</g>'
            )

        svg = (
            f'<?xml version="1.0" standalone="no"?>\n'
            f'<svg xmlns="http://www.w3.org/2000/svg" '
            f'width="{self.SVG_WIDTH}" height="{svg_height}" '
            f'viewBox="0 0 {self.SVG_WIDTH} {svg_height}">\n'
            f'<style>\n'
            f'  rect:hover {{ stroke: #000; stroke-width: 1; cursor: pointer; }}\n'
            f'  text {{ pointer-events: none; }}\n'
            f'</style>\n'
            f'<text x="{self.SVG_WIDTH // 2}" y="15" text-anchor="middle" '
            f'font-size="16" font-family="sans-serif" font-weight="bold">'
            f'Flame Graph</text>\n'
            + "\n".join(elements)
            + "\n</svg>"
        )

        if output_path:
            with open(output_path, "w", encoding="utf-8") as fh:
                fh.write(svg)

        return svg

    # ------------------------------------------------------------------ #
    #  Call tree construction                                              #
    # ------------------------------------------------------------------ #

    @staticmethod
    def _build_call_tree(
        profiling_result: ProfilingResult,
    ) -> List[_CallNode]:
        """Build a list of top-level call-tree nodes from profiling data.

        Since cProfile stats do not preserve full call chains, the tree
        is approximated by grouping functions by their source file and
        distributing ``tottime`` as self-time.

        Args:
            profiling_result: Profiling data to convert.

        Returns:
            List of root :class:`_CallNode` objects.
        """
        # Group by filename to create a two-level tree:
        #   filename -> function -> leaf
        file_groups: Dict[str, List[FunctionStats]] = defaultdict(list)
        for fs in profiling_result.function_stats:
            key = fs.filename or "<unknown>"
            # Use just the basename for readability
            parts = key.replace("\\", "/").rsplit("/", 1)
            short_name = parts[-1] if len(parts) > 1 else key
            file_groups[short_name].append(fs)

        roots: List[_CallNode] = []
        for file_key, stats_list in file_groups.items():
            root = _CallNode(name=file_key)
            root.call_count = sum(s.ncalls for s in stats_list)
            root.total_time = sum(s.tottime for s in stats_list)

            for fs in stats_list:
                func_name = fs.name.rsplit("(", 1)[-1].rstrip(")") if "(" in fs.name else fs.name
                child = _CallNode(
                    name=func_name,
                    self_time=fs.tottime,
                    total_time=fs.cumtime,
                    call_count=fs.ncalls,
                )
                root.children[func_name] = child
                root.self_time += fs.tottime

            if root.total_time > 0:
                roots.append(root)

        # Sort roots by total_time descending
        roots.sort(key=lambda n: n.total_time, reverse=True)
        return roots

    @staticmethod
    def _collapse_stacks(
        tree: List[_CallNode],
    ) -> List[Tuple[str, int]]:
        """Flatten a call tree into folded stack lines.

        Each entry is ``(stack_path, sample_count)`` where
        *sample_count* is ``tottime`` in microseconds.

        Args:
            tree: Root nodes from :meth:`_build_call_tree`.

        Returns:
            List of (path, count) tuples.
        """
        stacks: List[Tuple[str, int]] = []

        def _walk(node: _CallNode, prefix: str) -> None:
            current_path = f"{prefix};{node.name}" if prefix else node.name

            if not node.children:
                # Leaf node — emit the full stack
                count = max(1, int(node.self_time * 1_000_000))
                stacks.append((current_path, count))
            else:
                # Emit self-time at this level (if any residual)
                residual = node.self_time - sum(
                    c.self_time for c in node.children.values()
                )
                if residual > 1e-9:
                    count = max(1, int(residual * 1_000_000))
                    stacks.append((current_path, count))

                for child in node.children.values():
                    _walk(child, current_path)

        for root in tree:
            _walk(root, "")

        return stacks

    # ------------------------------------------------------------------ #
    #  SVG helpers                                                         #
    # ------------------------------------------------------------------ #

    def _flatten_for_svg(
        self,
        tree: List[_CallNode],
        depth: int,
        x_offset: float,
        total: float,
        frames: List[Tuple[int, float, float, str, float]],
    ) -> None:
        """Recursively flatten the call tree for SVG rendering.

        Each frame is ``(depth, x_offset_fraction, width_fraction, name,
        self_time)``.
        """
        cursor = x_offset
        for node in tree:
            width = node.self_time / total if total > 0 else 0
            if width <= 0:
                continue

            frames.append((depth, cursor, width, node.name, node.self_time))

            # Recurse into children
            child_cursor = cursor
            children_sorted = sorted(
                node.children.values(), key=lambda c: c.self_time, reverse=True
            )
            for child in children_sorted:
                child_width = child.self_time / total if total > 0 else 0
                if child_width > 0:
                    frames.append(
                        (depth + 1, child_cursor, child_width,
                         child.name, child.self_time)
                    )
                    child_cursor += child_width

            cursor += width

    @staticmethod
    def _color_for_name(name: str) -> str:
        """Generate a warm colour from a function name hash.

        Flame graphs traditionally use warm (red/orange/yellow) colours.
        """
        h = int(hashlib.md5(name.encode()).hexdigest()[:8], 16)
        r = 200 + (h % 55)         # 200-255
        g = 90 + ((h >> 8) % 120)  # 90-210
        b = 50 + ((h >> 16) % 55)  # 50-105
        return f"rgb({r},{g},{b})"
