import ast
import inspect
import math
import statistics
import textwrap
import time

# Names used inside the instrumented function. The prefix keeps them from
# clashing with the user's own variables.
_ACC = "_codebeat_acc"      # seconds spent on each statement in this call
_HITS = "_codebeat_hits"    # how many times each statement ran in this call
_LAST = "_codebeat_last"    # time of the previous checkpoint
_PREV = "_codebeat_prev"    # index of the statement that has run since then
_NOW = "_codebeat_now"
_CLOCK = "_codebeat_clock"  # time.perf_counter
_RUNS = "_codebeat_runs"    # list that collects (acc, hits) from every call


class code_tracker:
    """
    Time a function line by line over several runs.

    Parameters
    ----------
    function_object : callable
        The function to be tracked.
    no_of_iterations : int, optional
        How many times to run the function on each call, by default 10.
    namespace : dict, optional
        Extra names the function needs when it runs. The function's own
        module globals are always available.

    Calling the tracker runs the function ``no_of_iterations`` times, prints
    a table with the mean and standard deviation of the time spent on each
    line, and returns the function's result from the last run.

    Each line's time is the total for one call of the function, so a line
    inside a loop shows the time of all its passes added together. The
    timing checkpoints add a little overhead to every line.
    """

    def __init__(self, function_object, no_of_iterations=10, namespace=None):
        if not callable(function_object):
            raise TypeError("function_object must be a function")
        if isinstance(no_of_iterations, bool) or not isinstance(no_of_iterations, int) or no_of_iterations < 1:
            raise ValueError("no_of_iterations must be a positive integer")
        self.function_object = function_object
        self.func_name = function_object.__name__
        self.no_of_iterations = no_of_iterations
        self.user_namespace = dict(namespace or {})
        self.namespace = {}
        self.results = []
        self._refresh_namespace()
        self.outputstring = self.modify_function()
        self.exec_func = self.get_executable()

    def _refresh_namespace(self):
        """Fill the run namespace: module globals, closure values, then the user's names."""
        ns = self.namespace
        ns.update(self.function_object.__globals__)
        code = self.function_object.__code__
        closure = self.function_object.__closure__ or ()
        for name, cell in zip(code.co_freevars, closure):
            try:
                ns[name] = cell.cell_contents
            except ValueError:  # the enclosing variable has no value yet
                pass
        # Earlier versions supplied sin, cos and exp, so code that relies on them still runs.
        for name in ("sin", "cos", "exp"):
            ns.setdefault(name, getattr(math, name))
        ns.update(self.user_namespace)
        ns[_CLOCK] = time.perf_counter
        ns.setdefault(_RUNS, [])

    def modify_function(self):
        """Parse the function and add a timing checkpoint before every statement."""
        try:
            source = inspect.getsource(self.function_object)
        except (OSError, TypeError) as exc:
            raise ValueError(
                "CodeBeat needs the function's source code, so it cannot track "
                "built-ins, functions typed into a plain console or functions made with exec"
            ) from exc
        source = textwrap.dedent(source)
        self.source_lines = source.splitlines()
        self.first_line = self.function_object.__code__.co_firstlineno

        tree = ast.parse(source)
        func = tree.body[0]
        if not isinstance(func, (ast.FunctionDef, ast.AsyncFunctionDef)) or func.name != self.func_name:
            raise ValueError("CodeBeat can only track functions defined with def")
        func.decorator_list = []
        # The table shows the body, from its first statement to the end.
        self.body_start = func.body[0].lineno
        # Include comments and blank lines just above the first statement.
        while self.body_start - 1 > func.lineno:
            above = self.source_lines[self.body_start - 2].strip()
            if above and not above.startswith("#"):
                break
            self.body_start -= 1

        self.statements = []  # (index, line number in the parsed source)
        func.body = self._instrument_body(func.body)
        n = len(self.statements)

        setup = ast.parse(
            f"{_ACC} = [0.0] * {n}\n"
            f"{_HITS} = [0] * {n}\n"
            f"{_PREV} = -1\n"
            f"{_LAST} = {_CLOCK}()\n"
        ).body
        finish = ast.parse(
            f"{_NOW} = {_CLOCK}()\n"
            f"if {_PREV} >= 0:\n"
            f"    {_ACC}[{_PREV}] += {_NOW} - {_LAST}\n"
            f"{_RUNS}.append(({_ACC}, {_HITS}))\n"
        ).body
        # Everything runs inside try/finally, so the last line that ran,
        # including a return expression, is timed too.
        func.body = setup + [ast.Try(body=func.body, handlers=[], orelse=[], finalbody=finish)]

        ast.fix_missing_locations(tree)
        # Keep the real line numbers, so tracebacks point at the user's file.
        ast.increment_lineno(tree, self.first_line - 1)
        self._tree = tree
        try:
            return ast.unparse(tree)
        except AttributeError:  # Python 3.8 has no ast.unparse
            return ""

    def _checkpoint(self, index, node):
        """Statements that charge the time since the last checkpoint to the statement before."""
        code = (
            f"{_NOW} = {_CLOCK}()\n"
            f"if {_PREV} >= 0:\n"
            f"    {_ACC}[{_PREV}] += {_NOW} - {_LAST}\n"
            f"{_PREV} = {index}\n"
        )
        if node is not None:
            code += f"{_HITS}[{index}] += 1\n"
        code += f"{_LAST} = {_CLOCK}()\n"
        stmts = ast.parse(code).body
        if node is not None:
            for stmt in stmts:
                for child in ast.walk(stmt):
                    ast.copy_location(child, node)
        return stmts

    def _instrument_body(self, body):
        new_body = []
        for node in body:
            index = len(self.statements)
            self.statements.append((index, node.lineno))
            new_body.extend(self._checkpoint(index, node))
            self._instrument_children(node, index)
            new_body.append(node)
        return new_body

    def _instrument_children(self, node, index):
        # Nested functions and classes run in their own scope, so they are timed
        # as one statement where they are defined, not line by line.
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            return
        is_loop = isinstance(node, (ast.For, ast.AsyncFor, ast.While))
        for field in ("body", "orelse", "finalbody"):
            block = getattr(node, field, None)
            if not block or not isinstance(block, list) or not isinstance(block[0], ast.stmt):
                continue
            new_block = self._instrument_body(block)
            if is_loop and field == "body":
                # Going round the loop again, and the final check that ends it,
                # is charged to the loop's own line, not to the last line of its body.
                new_block.extend(self._checkpoint(index, None))
            setattr(node, field, new_block)
        for handler in getattr(node, "handlers", None) or []:
            handler.body = self._instrument_body(handler.body)
        for case in getattr(node, "cases", None) or []:  # match statements
            case.body = self._instrument_body(case.body)

    def get_executable(self):
        filename = inspect.getsourcefile(self.function_object) or "<codebeat>"
        code = compile(self._tree, filename, "exec")
        exec(code, self.namespace)
        return self.namespace[self.func_name]

    def __call__(self, *args, **kwargs):
        self._refresh_namespace()
        runs = self.namespace[_RUNS]
        runs.clear()
        result = None
        for _ in range(self.no_of_iterations):
            result = self.exec_func(*args, **kwargs)
        self.results = list(runs)
        runs.clear()
        self.display(self.results)
        return result

    def summary(self, results=None):
        """Per-statement statistics in milliseconds: {line number in the source: (hits, mean, std)}.

        Line numbers count from 1 at the first line of the function's source (the def line
        or its first decorator).
        """
        results = self.results if results is None else results
        by_line = {}  # statements that share a line (a = 1; b = 2) are added together
        for index, lineno in self.statements:
            by_line.setdefault(lineno, []).append(index)
        stats = {}
        for lineno, indices in by_line.items():
            times = [sum(acc[i] for i in indices) * 1000 for acc, _ in results]
            hits = [max(h[i] for i in indices) for _, h in results]
            std = statistics.stdev(times) if len(times) > 1 else 0.0
            stats[lineno] = (statistics.mean(hits), statistics.mean(times), std)
        return stats

    def display(self, results):
        totals = [sum(acc) * 1000 for acc, _ in results]
        several = len(totals) > 1
        mean_total = statistics.mean(totals)
        std_total = f"{statistics.stdev(totals):.3f}" if several else "n/a"
        stats = self.summary(results)

        body = self.source_lines[self.body_start - 1:]
        width = max([len("Line")] + [len(line) for line in body])
        header = f"| line No | {'Line'.ljust(width)} | hits     | mean_time(in ms) | std_time(in ms)"
        rule = "=" * len(header)
        print(rule)
        print(f"|> Function Name: {self.func_name}, #iter:{self.no_of_iterations}, "
              f"mean_time(in ms):{mean_total:.3f}, std_time(in ms):{std_total}")
        print(rule)
        print(header)
        print(rule)
        for offset, line in enumerate(body):
            lineno = self.body_start + offset
            if lineno in stats:
                hits, mean, std = stats[lineno]
                std_text = f"{std:.3f}" if several else "n/a"
                print(f"| {str(offset).ljust(7)} | {line.ljust(width)} | {f'{hits:g}'.ljust(8)} | {f'{mean:.3f}'.ljust(16)} | {std_text}")
            else:
                # Blank lines, comments and the rest of a statement that spans several lines.
                print(f"| {str(offset).ljust(7)} | {line.ljust(width)} | {'':8} | {'':16} |")
        print("-" * len(header))
