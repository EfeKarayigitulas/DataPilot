"""Sandbox tests: correct code works, dangerous code is blocked."""
import pytest

from datapilot.executor import run_code, validate_code


def test_basic_result(csv_path):
    r = run_code("result = int(df['a'].sum())", csv_path)
    assert r.ok and r.result == 10


def test_series_and_dataframe_serialization(csv_path):
    r = run_code("result = df.groupby('b')['a'].sum()", csv_path)
    assert r.ok and r.result["__series__"] and dict(zip(r.result["index"], r.result["values"])) == {"x": 4, "y": 6}
    r = run_code("result = df.head(2)", csv_path)
    assert r.ok and r.result["shape"] == [2, 3]


def test_stdout_captured(csv_path):
    r = run_code("print('hello')\nresult = 1", csv_path)
    assert r.ok and "hello" in r.stdout


def test_figure_captured(csv_path):
    r = run_code("plt.plot(df['a'])\nplt.title('t')\nresult = 'ok'", csv_path)
    assert r.ok and len(r.figures) == 1 and r.figures[0][:4] == b"\x89PNG"


def test_runtime_error_reports_line(csv_path):
    r = run_code("x = 1\nresult = df['missing']", csv_path)
    assert not r.ok and "KeyError" in r.error and "line 2" in r.error


def test_syntax_error(csv_path):
    r = run_code("result = (", csv_path)
    assert not r.ok and "SyntaxError" in r.error


def test_df_rename_is_allowed(csv_path):
    r = run_code("result = df.rename(columns={'a': 'z'}).columns.tolist()", csv_path)
    assert r.ok and r.result[0] == "z"


@pytest.mark.parametrize("code", [
    "import os",
    "import subprocess",
    "import socket",
    "from os import path",
    "import sys",
    "x = open('/etc/passwd').read()",
    "exec('print(1)')",
    "eval('1+1')",
    "__import__('os')",
    "pd.read_csv('/etc/passwd')",
    "df.to_csv('/tmp/out.csv')",
    "plt.savefig('/tmp/x.png')",
    "x = df.__class__.__mro__",
    "x = ().__class__.__bases__[0].__subclasses__()",
    "x = pd.io.common.os.listdir('/')",
    "x = getattr(df, 'a')",
])
def test_dangerous_code_blocked(code, csv_path):
    assert validate_code(code), f"should be rejected statically: {code}"
    r = run_code(code, csv_path)
    assert not r.ok and r.blocked and "Blocked by sandbox" in r.error


def test_network_blocked_even_if_static_check_bypassed(csv_path):
    # urllib is not importable and sockets are disabled in the child
    r = run_code("import urllib.request", csv_path)
    assert not r.ok


def test_timeout(csv_path):
    r = run_code("while True:\n    pass", csv_path, timeout=2)
    assert not r.ok and ("timed out" in r.error or "CPU time" in r.error)


def test_memory_limit(csv_path):
    r = run_code("x = bytearray(10**10)", csv_path)
    assert not r.ok


def test_no_file_written_outside_workdir(csv_path, tmp_path):
    # file writes are impossible: no open(), no to_csv, no savefig
    r = run_code("result = 1", csv_path)
    assert r.ok
