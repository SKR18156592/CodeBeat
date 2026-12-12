import io
import math
import time
import unittest
from contextlib import redirect_stdout

from codebeat import code_tracker


def run(tracker, *args, **kwargs):
    """Call a tracker and return (result, printed table)."""
    out = io.StringIO()
    with redirect_stdout(out):
        result = tracker(*args, **kwargs)
    return result, out.getvalue()


def line_of(tracker, text):
    """Summary entry for the first source line that contains text."""
    for offset, line in enumerate(tracker.source_lines):
        if text in line:
            return tracker.summary()[offset + 1]
    raise AssertionError(f"no line contains {text!r}")


def matrix_sum(x, y):
    total = 0
    for i in range(x):
        row = 0
        for j in range(y):
            row += i + j
        total += row
    return total


def sleepy_loop(n):
    for _ in range(n):
        time.sleep(0.01)
    return n


def slow():
    time.sleep(0.02)
    return 7


def slow_return():
    x = 1
    return slow() + x


def branches(n):
    kinds = []
    for i in range(n):
        if i % 3 == 0:
            kinds.append("fizz")
        elif i % 3 == 1:
            kinds.append("buzz")
        else:
            kinds.append("other")
    try:
        int("not a number")
    except ValueError:
        kinds.append("caught")
    finally:
        kinds.append("done")
    while n > 0:
        n -= 1
    return kinds


def multi_line_and_comments(a):
    # a comment
    values = [
        a,
        a * 2,
    ]

    a += 1; a += 1
    return sum(values) + a


def uses_injected_name(x):
    return SCALE * x  # noqa: F821  (SCALE comes from the namespace argument)


def uses_math(x):
    return math.sqrt(x)


def math_without_import(x):
    return sin(x) + cos(x) + exp(0)  # noqa: F821  (supplied by CodeBeat, as in 0.2)


def make_closure(k):
    def inner(x):
        return x * k
    return inner


def no_return(values):
    values.append(1)


class CodeTrackerTest(unittest.TestCase):
    def test_returns_the_function_result(self):
        result, table = run(code_tracker(matrix_sum, 3), 5, 6)
        self.assertEqual(result, matrix_sum(5, 6))
        self.assertIn("Function Name: matrix_sum", table)
        self.assertIn("#iter:3", table)

    def test_any_number_of_iterations(self):
        for n in (1, 2, 9, 15):
            tracker = code_tracker(matrix_sum, n)
            result, table = run(tracker, 3, 4)
            self.assertEqual(result, matrix_sum(3, 4))
            self.assertEqual(len(tracker.results), n)
        self.assertIn("n/a", run(code_tracker(matrix_sum, 1), 2, 2)[1])

    def test_rejects_bad_iteration_counts(self):
        for bad in (0, -1, 2.5, True):
            with self.assertRaises(ValueError):
                code_tracker(matrix_sum, bad)

    def test_loop_lines_add_up_every_pass(self):
        tracker = code_tracker(sleepy_loop, 2)
        run(tracker, 3)
        hits, mean_ms, _ = line_of(tracker, "time.sleep")
        self.assertEqual(hits, 3)
        # Three 10 ms sleeps: the line's total, not its slowest single pass.
        self.assertGreater(mean_ms, 27)

    def test_hits_count_each_pass(self):
        tracker = code_tracker(matrix_sum, 2)
        run(tracker, 4, 5)
        self.assertEqual(line_of(tracker, "row += i + j")[0], 20)
        self.assertEqual(line_of(tracker, "row = 0")[0], 4)
        self.assertEqual(line_of(tracker, "return total")[0], 1)

    def test_return_expression_is_timed(self):
        tracker = code_tracker(slow_return, 2)
        result, table = run(tracker)
        self.assertEqual(result, 8)
        self.assertGreater(line_of(tracker, "return slow()")[1], 15)
        self.assertNotIn("nan", table)

    def test_branches_loops_and_exceptions(self):
        tracker = code_tracker(branches, 2)
        result, _ = run(tracker, 7)
        self.assertEqual(result, branches(7))
        self.assertEqual(line_of(tracker, '"fizz"')[0], 3)
        self.assertEqual(line_of(tracker, '"buzz"')[0], 2)
        self.assertEqual(line_of(tracker, '"other"')[0], 2)
        self.assertEqual(line_of(tracker, '"caught"')[0], 1)
        self.assertEqual(line_of(tracker, '"done"')[0], 1)
        self.assertEqual(line_of(tracker, "n -= 1")[0], 7)

    def test_multi_line_statements_and_comments(self):
        tracker = code_tracker(multi_line_and_comments, 2)
        result, table = run(tracker, 3)
        self.assertEqual(result, multi_line_and_comments(3))
        self.assertIn("# a comment", table)
        self.assertEqual(line_of(tracker, "a += 1; a += 1")[0], 1)

    def test_namespace_argument_is_used(self):
        result, _ = run(code_tracker(uses_injected_name, 2, namespace={"SCALE": 10}), 4)
        self.assertEqual(result, 40)

    def test_module_globals_are_available(self):
        result, _ = run(code_tracker(uses_math, 2), 16)
        self.assertEqual(result, 4)

    def test_sin_cos_exp_still_supplied(self):
        result, _ = run(code_tracker(math_without_import, 1), 0.0)
        self.assertEqual(result, 2.0)

    def test_closures(self):
        result, _ = run(code_tracker(make_closure(3), 2), 5)
        self.assertEqual(result, 15)

    def test_function_without_return(self):
        values = []
        result, _ = run(code_tracker(no_return, 3), values)
        self.assertIsNone(result)
        self.assertEqual(values, [1, 1, 1])

    def test_errors_keep_the_original_line_numbers(self):
        def broken():
            x = 1
            return x / 0

        try:
            run(code_tracker(broken, 1))
        except ZeroDivisionError as exc:
            tb = exc.__traceback__
        else:
            self.fail("expected ZeroDivisionError")
        frames = []
        while tb:
            frames.append(tb.tb_lineno)
            tb = tb.tb_next
        self.assertIn(broken.__code__.co_firstlineno + 2, frames)


if __name__ == "__main__":
    unittest.main()
