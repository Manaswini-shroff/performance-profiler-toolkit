"""Pre-defined benchmark tests for CPU-intensive, memory-intensive, and I/O-intensive workloads.

Provides the BenchmarkSuite class with ready-to-use benchmark functions that
stress different system resources, useful for establishing performance
baselines and comparing system configurations.
"""

import math
import os
import tempfile
import time
from typing import Any, Callable, Dict, List, Optional

from src.benchmarks.benchmark_runner import BenchmarkRunner, BenchmarkResult


class BenchmarkSuite:
    """Pre-built benchmark suite for CPU, memory, and I/O testing.

    Contains benchmark functions that stress specific system resources:
    - CPU-intensive: matrix multiplication, prime sieve, Fibonacci
    - Memory-intensive: large list allocation, dictionary operations
    - I/O-intensive: file read/write, temporary file creation

    Example:
        >>> suite = BenchmarkSuite()
        >>> results = suite.run_all(iterations=50)
        >>> for name, result in results.items():
        ...     print(f"{name}: {result.mean_time:.4f}s")
    """

    def __init__(
        self,
        iterations: int = 50,
        warmup: int = 5,
    ) -> None:
        """Initialize the BenchmarkSuite.

        Args:
            iterations: Number of measured iterations per benchmark.
            warmup: Number of warm-up iterations per benchmark.
        """
        self._runner = BenchmarkRunner(
            iterations=iterations, warmup=warmup
        )

    # ----------------------------------------------------------------
    # CPU-Intensive Benchmarks
    # ----------------------------------------------------------------

    @staticmethod
    def matrix_multiply(size: int = 50) -> List[List[float]]:
        """Multiply two NxN matrices using pure Python nested loops.

        Args:
            size: Matrix dimension N (NxN). Defaults to 50.

        Returns:
            Resulting NxN matrix as a list of lists.
        """
        a = [[float(i + j) for j in range(size)] for i in range(size)]
        b = [[float(i * j + 1) for j in range(size)] for i in range(size)]
        result = [[0.0] * size for _ in range(size)]

        for i in range(size):
            for j in range(size):
                s = 0.0
                for k in range(size):
                    s += a[i][k] * b[k][j]
                result[i][j] = s

        return result

    @staticmethod
    def prime_sieve(limit: int = 10000) -> List[int]:
        """Find all primes up to the given limit using the Sieve of Eratosthenes.

        Args:
            limit: Upper bound for the sieve. Defaults to 10000.

        Returns:
            List of prime numbers up to the limit.
        """
        if limit < 2:
            return []

        is_prime = [True] * (limit + 1)
        is_prime[0] = is_prime[1] = False

        for i in range(2, int(math.sqrt(limit)) + 1):
            if is_prime[i]:
                for j in range(i * i, limit + 1, i):
                    is_prime[j] = False

        return [i for i, v in enumerate(is_prime) if v]

    @staticmethod
    def fibonacci_iterative(n: int = 10000) -> int:
        """Compute the N-th Fibonacci number iteratively.

        Args:
            n: Which Fibonacci number to compute. Defaults to 10000.

        Returns:
            The N-th Fibonacci number.
        """
        if n <= 1:
            return n
        a, b = 0, 1
        for _ in range(2, n + 1):
            a, b = b, a + b
        return b

    @staticmethod
    def float_arithmetic(iterations: int = 100000) -> float:
        """Perform repeated floating-point arithmetic operations.

        Args:
            iterations: Number of arithmetic operations. Defaults to 100000.

        Returns:
            Final accumulated result.
        """
        result = 0.0
        for i in range(1, iterations + 1):
            result += math.sin(i) * math.cos(i) + math.sqrt(abs(math.tan(i % 1000 + 1)))
        return result

    # ----------------------------------------------------------------
    # Memory-Intensive Benchmarks
    # ----------------------------------------------------------------

    @staticmethod
    def large_list_allocation(size: int = 500000) -> int:
        """Allocate and populate a large list, then compute its sum.

        Args:
            size: Number of elements to allocate. Defaults to 500000.

        Returns:
            Sum of the list elements.
        """
        data = [i * 2.5 for i in range(size)]
        total = sum(data)
        del data
        return int(total)

    @staticmethod
    def dict_operations(size: int = 100000) -> int:
        """Create, populate, search, and delete entries in a large dictionary.

        Args:
            size: Number of key-value pairs. Defaults to 100000.

        Returns:
            Number of keys found during the search phase.
        """
        d: Dict[str, int] = {}

        # Insert
        for i in range(size):
            d[f"key_{i}"] = i * i

        # Search
        found = 0
        for i in range(0, size, 3):
            if f"key_{i}" in d:
                found += 1

        # Delete
        for i in range(0, size, 2):
            d.pop(f"key_{i}", None)

        return found

    @staticmethod
    def nested_object_creation(depth: int = 1000) -> int:
        """Create deeply nested list structures to stress memory allocation.

        Args:
            depth: Nesting depth. Defaults to 1000.

        Returns:
            Total depth of nesting.
        """
        obj: Any = {"value": 0}
        for i in range(depth):
            obj = {"value": i, "child": obj, "data": list(range(10))}
        # Walk the nesting to verify
        count = 0
        current = obj
        while current is not None:
            count += 1
            current = current.get("child")
        return count

    # ----------------------------------------------------------------
    # I/O-Intensive Benchmarks
    # ----------------------------------------------------------------

    @staticmethod
    def file_write_read(size_kb: int = 1024) -> int:
        """Write and read back a file of the specified size.

        Args:
            size_kb: File size in kilobytes. Defaults to 1024 (1 MB).

        Returns:
            Number of bytes read back.
        """
        data = b"x" * (size_kb * 1024)

        with tempfile.NamedTemporaryFile(delete=False, suffix=".bin") as f:
            temp_path = f.name
            f.write(data)

        try:
            with open(temp_path, "rb") as f:
                content = f.read()
            return len(content)
        finally:
            os.unlink(temp_path)

    @staticmethod
    def many_small_files(count: int = 100) -> int:
        """Create, write, read, and delete many small temporary files.

        Args:
            count: Number of files to create. Defaults to 100.

        Returns:
            Total bytes read across all files.
        """
        total_read = 0
        temp_dir = tempfile.mkdtemp()

        try:
            paths = []
            # Create and write
            for i in range(count):
                path = os.path.join(temp_dir, f"bench_{i}.tmp")
                with open(path, "w", encoding="utf-8") as f:
                    f.write(f"benchmark data line {i}\n" * 10)
                paths.append(path)

            # Read all
            for path in paths:
                with open(path, "r", encoding="utf-8") as f:
                    total_read += len(f.read())

            # Delete all
            for path in paths:
                os.unlink(path)
        finally:
            try:
                os.rmdir(temp_dir)
            except OSError:
                pass

        return total_read

    @staticmethod
    def sequential_file_io(iterations: int = 50) -> int:
        """Perform sequential write-then-read cycles on a single temp file.

        Args:
            iterations: Number of write-read cycles. Defaults to 50.

        Returns:
            Total bytes processed.
        """
        total_bytes = 0
        with tempfile.NamedTemporaryFile(
            mode="w+", suffix=".txt", delete=True
        ) as f:
            for i in range(iterations):
                line = f"iteration {i}: " + "data " * 100 + "\n"
                f.write(line)
                total_bytes += len(line)

            f.seek(0)
            content = f.read()
            total_bytes += len(content)

        return total_bytes

    # ----------------------------------------------------------------
    # Suite Runner Methods
    # ----------------------------------------------------------------

    def get_cpu_benchmarks(self) -> Dict[str, Callable]:
        """Return a dictionary of CPU-intensive benchmark callables.

        Returns:
            Benchmark name -> callable mapping for CPU tests.
        """
        return {
            "matrix_multiply": self.matrix_multiply,
            "prime_sieve": self.prime_sieve,
            "fibonacci": self.fibonacci_iterative,
            "float_arithmetic": self.float_arithmetic,
        }

    def get_memory_benchmarks(self) -> Dict[str, Callable]:
        """Return a dictionary of memory-intensive benchmark callables.

        Returns:
            Benchmark name -> callable mapping for memory tests.
        """
        return {
            "large_list_allocation": self.large_list_allocation,
            "dict_operations": self.dict_operations,
            "nested_object_creation": self.nested_object_creation,
        }

    def get_io_benchmarks(self) -> Dict[str, Callable]:
        """Return a dictionary of I/O-intensive benchmark callables.

        Returns:
            Benchmark name -> callable mapping for I/O tests.
        """
        return {
            "file_write_read": self.file_write_read,
            "many_small_files": self.many_small_files,
            "sequential_file_io": self.sequential_file_io,
        }

    def get_all_benchmarks(self) -> Dict[str, Callable]:
        """Return all benchmarks combined.

        Returns:
            Dictionary of all benchmark callables.
        """
        all_benchmarks: Dict[str, Callable] = {}
        all_benchmarks.update(self.get_cpu_benchmarks())
        all_benchmarks.update(self.get_memory_benchmarks())
        all_benchmarks.update(self.get_io_benchmarks())
        return all_benchmarks

    def run_cpu(self) -> Dict[str, BenchmarkResult]:
        """Run all CPU-intensive benchmarks.

        Returns:
            Dictionary mapping benchmark names to results.
        """
        return self._runner.run_multiple(self.get_cpu_benchmarks())

    def run_memory(self) -> Dict[str, BenchmarkResult]:
        """Run all memory-intensive benchmarks.

        Returns:
            Dictionary mapping benchmark names to results.
        """
        return self._runner.run_multiple(self.get_memory_benchmarks())

    def run_io(self) -> Dict[str, BenchmarkResult]:
        """Run all I/O-intensive benchmarks.

        Returns:
            Dictionary mapping benchmark names to results.
        """
        return self._runner.run_multiple(self.get_io_benchmarks())

    def run_all(self) -> Dict[str, BenchmarkResult]:
        """Run all benchmarks (CPU, memory, and I/O).

        Returns:
            Dictionary mapping benchmark names to results.
        """
        return self._runner.run_multiple(self.get_all_benchmarks())
