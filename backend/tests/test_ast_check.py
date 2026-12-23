"""Layer 1: the AST allowlist. No sandbox is started here."""

import pytest

from datamate.sandbox.ast_check import check_code
from datamate.sandbox.executor import run_code

BLOCKED_MODULES = ["os", "sys", "subprocess", "socket", "shutil", "pathlib", "importlib",
                   "ctypes", "pickle", "re", "requests", "builtins", "io", "os.path",
                   "pandas.io.common", "numpy.ctypeslib"]


@pytest.mark.parametrize("module", BLOCKED_MODULES)
def test_forbidden_imports(module):
    assert check_code(f"import {module}")
    assert check_code(f"import {module} as pd")
    assert check_code(f"from {module} import x")


@pytest.mark.parametrize("name", [
    "open", "eval", "exec", "compile", "__import__", "globals", "locals", "vars", "getattr",
    "setattr", "delattr", "input", "breakpoint", "__builtins__", "dir", "type", "object",
    "memoryview", "help"])
def test_forbidden_names(name):
    assert check_code(f"result = {name}")
    assert check_code(f"f = [{name}]\nresult = f[0]('x')")


@pytest.mark.parametrize("code", [
    "().__class__.__bases__[0].__subclasses__()",
    "''.__class__.__mro__[1].__subclasses__()",
    "(lambda: 0).__globals__",
    "(lambda: 0).__code__",
    "df._mgr",
    "pd.io.common.os.system('id')",
    "import statistics\nstatistics.sys.modules",
    "from statistics import sys",
    "import datetime\ndatetime.sys",
    "'{0.__class__}'.format(df)",
    "'{x.__class__}'.format_map({'x': 1})",
    "f'{df.__class__}'",
    "match df:\n    case object(__class__=c):\n        result = c",
    "class A:\n    pass",
    "def __getattr__(n):\n    return n",
    "try:\n    1/0\nexcept Exception as __x:\n    pass",
    "with x as y:\n    pass",
    "global df",
    "async def f():\n    pass",
    "from pandas import *",
    "from pandas import read_csv",
    "from numpy import load as sqrt",
    "from . import x",
])
def test_escape_tricks(code):
    assert check_code(code)


@pytest.mark.parametrize("code", [
    "pd.read_csv('/etc/passwd')", "pd.read_pickle('x')", "df.to_csv('/tmp/x')",
    "df.to_pickle('x')", "np.load('x', allow_pickle=True)", "np.fromfile('/etc/passwd')",
    "df['Sales'].to_numpy().tofile('x')", "df.eval('a')", "df.query('@pd')", "pd.eval('1')",
    "df.agg('to_csv', path_or_buf='x')", "df.apply('to_pickle', args=('x',))",
    "df.agg(['to_csv'])", "df.agg(func='to_json')", "df.pipe('eval')",
])
def test_file_access_through_pandas_and_numpy(code):
    assert check_code(code)


@pytest.mark.parametrize("code", [
    "x = " + "(" * 5000 + ")" * 5000, "x = " + "-" * 100_000 + "1", "x = 1\x00", "x = (", "a" * 30_000,
])
def test_hostile_syntax_does_not_crash_the_checker(code):
    assert check_code(code)


@pytest.mark.parametrize("code", [
    "import pandas as pd\nimport numpy as np\nresult = df['Sales'].sum()",
    "from datetime import datetime, timedelta\nresult = datetime(2024, 1, 1) + timedelta(days=1)",
    "result = df.groupby('Region').agg(total=('Sales', 'sum'), n=('Sales', 'size')).reset_index()",
    "result = df.groupby(df['Day'].dt.to_period('M'))['Sales'].sum()",
    "def top(g, n=2):\n    return g.nlargest(n, 'Sales')\n"
    "result = df.groupby('Region', group_keys=False).apply(top)",
    "for _, row in df.iterrows():\n    print(f\"{row['Sales']:.2f}\")\nresult = 1",
    "result = df.agg({'open': 'mean', 'Sales': ['sum', 'max']})",
    "result = df['open'].mean()",
    "type = 'West'\nresult = df[df['Region'] == type]",
    "result = df['Day'].dt.strftime('%Y-%m')",
    "import math, statistics\nresult = math.sqrt(4) + statistics.mean([1, 2])",
])
def test_normal_analysis_code_is_allowed(code):
    assert check_code(code) == []


def test_errors_name_the_line_and_the_fix():
    msg = check_code("x = 1\nresult = df.query('a > 1')")
    assert len(msg) == 1 and msg[0].startswith("line 2:") and "filter with" in msg[0]


def test_blocked_code_never_starts_a_process(csv_file, monkeypatch):
    def boom(*a, **k):
        raise AssertionError("the sandbox was started")
    monkeypatch.setattr("datamate.sandbox.executor._run_sandboxed", boom)
    res = run_code(csv_file, "import os\nresult = os.listdir('/')")
    assert res.status == "blocked" and "import of 'os'" in res.error
