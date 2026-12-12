# CodeBeat
| | |
| --- | --- |
| Package | [![PyPI Latest Release](https://img.shields.io/pypi/v/codebeat.svg)](https://pypi.org/project/codebeat/) [![PyPI Downloads](https://img.shields.io/pypi/dm/codebeat.svg?label=PyPI%20downloads)](https://pypi.org/project/codebeat/) |



# What is CodeBeat?
**CodeBeat** is a line-by-line Python function tracer for debugging and performance analysis. It measures execution time per line across multiple runs, showing mean and standard deviation to identify bottlenecks in loops, branches, math operations, and list comprehensions.

## Features
- Times every line of a function and reports the mean and standard deviation (in ms) over several runs.
- Shows how many times each line ran, so loop costs are easy to read.
- Lines inside loops show the total for all their passes in one call.
- Handles nested loops, `if`/`elif`/`else`, `while`, `try`/`except`/`finally`, statements that span several lines, and the expression in a `return`.
- Returns the function's own result, so it can wrap real code.
- Tested on Python 3.10 to 3.13.

## Where to get it
- The source code is currently hosted on GitHub at : https://github.com/SKR18156592/CodeBeat.
- Binary installers for the latest released version are available at the Python Package Index (PyPI).


## Installation
You can install codebeat using pip:
```bash
pip install codebeat
```

## Quick Start

Import `code_tracker` from the `codebeat` package and pass it the function you want to time. Calling the tracker runs the function several times (10 by default), prints a timing table and returns the function's result.

```python
from codebeat import code_tracker

def fun1(x, y):
    m = 0
    for i in range(x):
        for j in range(y):
            m += i*j
    return m

obj = code_tracker(fun1, 12)  # Optional iteration count
result = obj(30, 40)  # Executes 12x, prints the timing table, returns 339300
```
**Sample Output:**
```
======================================================================================
|> Function Name: fun1, #iter:12, mean_time(in ms):0.118, std_time(in ms):0.005
======================================================================================
| line No | Line                       | hits     | mean_time(in ms) | std_time(in ms)
======================================================================================
| 0       |     m = 0                  | 1        | 0.000            | 0.000
| 1       |     for i in range(x):     | 1        | 0.001            | 0.000
| 2       |         for j in range(y): | 30       | 0.052            | 0.002
| 3       |             m += i*j       | 1200     | 0.065            | 0.003
| 4       |     return m               | 1        | 0.000            | 0.000
--------------------------------------------------------------------------------------
```
`hits` is how many times the line ran in one call, and `mean_time` is the total time spent on that line in one call, averaged over the runs. Here the inner loop body ran 1,200 times and takes most of the time.

If the function uses names that are not in its own module, pass them with `namespace`:

```python
obj = code_tracker(fun, 10, namespace={"SCALE": 10})
```

After a call, `obj.summary()` returns the same numbers as a dictionary.

## How it works
CodeBeat reads the function's source with `inspect`, parses it with Python's `ast` module and adds a timing checkpoint (`time.perf_counter`) before every statement. Each checkpoint charges the time since the previous one to the statement that just ran; going round a loop again is charged to the loop's own line. The function body runs inside `try`/`finally`, so the last statement, including a `return` expression, is timed too. The new function is compiled with the original line numbers, so errors still point at your file.

## Limitations
- The checkpoints add a small, roughly fixed overhead to every line, so very cheap lines (like `m = 0`) look slower than they really are. Compare lines with each other rather than reading the numbers as exact.
- The function's source code must be available: built-ins and functions typed into a plain `python` console (not Jupyter) cannot be tracked.
- Nested functions and classes are timed as one line where they are defined.
- The function runs with a copy of its module's globals, so assigning to a `global` variable does not change the original module.

## Running the tests
```bash
python -m unittest discover -s tests -v
```

## Examples (in example.ipynb)
- **Matrix Sum**: Compares outer vs inner loop costs.
- **Branch Counter**: Highlights expensive `else` branches.
- **Math Series**: Trig/exp functions add measurable latency.
- **List Builder**: `append()` dominates micro-benchmarks.

## Project Structure
```
CodeBeat/
├── codebeat/
│   ├── __init__.py            # Exports code_tracker
│   └── code_tracker_class.py  # Instrumentation and timing table
├── tests/
│   └── test_code_tracker.py   # Unit tests
├── example.ipynb              # Usage demos
├── example.py
├── LICENSE
├── README.md
└── setup.py
```

A longer write-up of the design is in the [case study](https://sumankumarraj-portfolio.vercel.app/projects/codebeat.html).

## License
MIT
