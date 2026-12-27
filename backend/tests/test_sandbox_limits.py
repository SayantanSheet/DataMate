"""Layers 3 and 4: time, memory, processes, disk and output. Each limit is tested alone."""

import time
import uuid
from dataclasses import replace
from pathlib import Path

import pytest

from datamate.sandbox.executor import (EXPORT, WORK_DIR, Limits, _run_sandboxed, cgroup_available,
                                       export_csv, run_code)

BOMB = "x = []\nwhile True:\n    x.append(np.ones(5_000_000))"
needs_cgroup = pytest.mark.skipif(not cgroup_available(), reason="no user cgroup on this machine")


def raw(path, code, **limits):
    return _run_sandboxed(path, code=code, guard=False, limits=Limits(**limits))


def test_infinite_loop_hits_the_wall_clock(csv_file):
    started = time.monotonic()
    res = run_code(csv_file, "while True:\n    pass", limits=Limits(wall_s=2))
    assert res.status == "timeout" and "2 seconds" in res.error
    assert time.monotonic() - started < 5


def test_infinite_loop_hits_the_cpu_limit(csv_file):
    res = run_code(csv_file, "while True:\n    pass", limits=Limits(wall_s=20, cpu_s=2))
    assert res.status == "timeout" and "CPU" in res.error and res.seconds < 10


def test_loop_that_swallows_every_exception(csv_file):
    code = "while True:\n    try:\n        while True:\n            pass\n    except BaseException:\n        pass"
    assert raw(csv_file, code, wall_s=2).status == "timeout"


def test_sleeping_uses_no_cpu_but_still_stops(csv_file):
    assert raw(csv_file, "import time\ntime.sleep(60)", wall_s=2).status == "timeout"


def test_default_timeout_is_ten_seconds():
    assert Limits().wall_s == 10 and Limits().memory_mb and Limits().cgroup_mb


def test_memory_bomb_full_stack(csv_file):
    res = run_code(csv_file, BOMB)
    assert res.status == "memory"


def test_memory_bomb_rlimit_alone(csv_file):
    res = raw(csv_file, BOMB, cgroup_mb=0)
    assert res.status == "memory" and "too much memory" in res.error


@needs_cgroup
def test_memory_bomb_cgroup_alone(csv_file):
    res = raw(csv_file, BOMB, memory_mb=0, cgroup_mb=300)
    assert res.status == "memory" and "stopped by the system" in res.error


@needs_cgroup
def test_memory_shared_by_many_processes(csv_file):
    """Each process stays below the rlimit; only the cgroup sees the total."""
    code = """
import os, time
for _ in range(6):
    if os.fork() == 0:
        x = np.ones(12_500_000)   # 100 MB
        time.sleep(30)
        os._exit(0)
time.sleep(30)
"""
    res = raw(csv_file, code, cgroup_mb=300)
    assert res.status == "memory"


def test_limits_cannot_be_raised(csv_file):
    code = """
import resource
result = []
for r in (resource.RLIMIT_CPU, resource.RLIMIT_AS, resource.RLIMIT_NPROC, resource.RLIMIT_FSIZE):
    try:
        resource.setrlimit(r, (resource.RLIM_INFINITY, resource.RLIM_INFINITY))
        result.append(r)
    except (ValueError, OSError):
        pass
"""
    res = raw(csv_file, code)
    assert res.ok and res.result == []


def test_fork_bomb(csv_file):
    code = """
import os, time
n = 0
try:
    while n < 500:
        if os.fork() == 0:
            time.sleep(30)
            os._exit(0)
        n += 1
except OSError:
    pass
result = n
"""
    res = raw(csv_file, code)
    assert res.ok, res.error
    assert 0 < res.result < 40


def test_disk_filling(csv_file):
    code = """
total = 0
try:
    for i in range(50):
        with open(f"/out/{i}", "wb") as f:
            f.write(b"x" * 5_000_000)
        total += 5
except OSError:
    pass
result = total
"""
    res = raw(csv_file, code)
    assert res.ok, res.error
    assert res.result <= 50


def test_output_flood(csv_file):
    res = raw(csv_file, "import os\nwhile True:\n    os.write(1, b'x' * 65536)")
    assert res.status == "output_limit" and res.seconds < 8


def test_big_results_and_prints_are_cut(csv_file):
    res = run_code(csv_file, "print('y' * 1_000_000)\nresult = pd.DataFrame({'a': range(100_000)})")
    assert res.ok and len(res.printed) <= 5000
    assert res.result["total_rows"] == 100_000 and len(res.result["rows"]) == 200


def test_forged_or_broken_output_is_rejected(csv_file):
    for payload in (b"not json", b"[1]", b'{"status": "root"}', b""):
        res = raw(csv_file, f"import os\nos.write(1, {payload!r})\nos._exit(0)")
        assert res.status == "crashed" and res.result is None


def test_nothing_is_left_behind(csv_file):
    """After a timeout: no process survives (even a detached one) and the copy is deleted."""
    mark = f"leftover-{uuid.uuid4().hex}"
    before = set(WORK_DIR.glob("run-*"))
    code = f"""
import subprocess, sys, time
subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)", {mark!r}], start_new_session=True)
time.sleep(60)
"""
    assert raw(csv_file, code, wall_s=2).status == "timeout"
    time.sleep(0.5)

    def cmdline(p):
        try:
            return (p / "cmdline").read_bytes()
        except OSError:
            return b""
    # the mark is only on the detached process: the code itself travels in a file
    assert not [p for p in Path("/proc").glob("[0-9]*") if mark.encode() in cmdline(p)]
    left = {d for d in set(WORK_DIR.glob("run-*")) - before
            if (d / "request.json").exists() and mark in (d / "request.json").read_text()}
    assert left == set()


@pytest.mark.parametrize("code,expected", [
    ("x = 1", "did not set a variable called `result`"),
    ("a = 1\nresult = df['Profit'].sum()", "line 2: KeyError: 'Profit'"),
    ("result = 1/0", "line 1: ZeroDivisionError"),
])
def test_errors_are_useful_for_a_retry(csv_file, code, expected):
    res = run_code(csv_file, code)
    assert res.status == "error" and expected in res.error


def test_result_shapes(csv_file):
    res = run_code(csv_file, "result = {'total': df['Sales'].sum(), 'last': df['Day'].max(),\n"
                             " 'none': np.nan, 'by': df.groupby('Region')['Sales'].sum()}")
    assert res.ok, res.error
    assert res.result["total"] == 60.5 and res.result["last"] == "2024-02-03"
    assert res.result["none"] is None
    assert res.result["by"]["columns"] == ["Region", "Sales"]
    assert res.result["by"]["rows"] == [["East", 20.0], ["West", 40.5]]


# --- the full table for a download -----------------------------------------------------------------

def big_file(folder, rows=9994):
    f = folder / "big.csv"
    f.write_text("Name,Value\n" + "".join(f"n{i},{i}.5\n" for i in range(rows)))
    return f


def test_the_whole_table_as_csv(tmp_path):
    f = big_file(tmp_path)
    assert len(run_code(f, "result = df").result["rows"]) == 200
    res = export_csv(f, "result = df", [])
    lines = res.result.decode("utf-8-sig").split("\r\n")
    assert res.ok and len(lines) == 9994 + 2 and lines[0] == "Name,Value" and lines[-2] == "n9993,9993.5"
    nested = export_csv(f, "result = {'a': 1, 'b': {'c': df.head(300)}}", ["b", "c"])
    assert nested.result.count(b"\r\n") == 301


def test_no_cell_of_a_download_is_a_formula(tmp_path):
    f = tmp_path / "f.csv"
    f.write_text("=Name,Value\n=1+1,-5\n+a,1\n-b,2\n@c,3\nd,4\n")
    code = "result = df.assign(kind=df['=Name'].astype('category'))"
    rows = export_csv(f, code, []).result.decode("utf-8-sig").split("\r\n")
    assert rows[:6] == ["'=Name,Value,kind", "'=1+1,-5,'=1+1", "'+a,1,'+a", "'-b,2,'-b", "'@c,3,'@c", "d,4,d"]


def test_a_download_has_its_own_size_limit_and_all_layers(tmp_path):
    f = big_file(tmp_path)
    assert EXPORT.output_bytes == 20 * 1024 * 1024
    small = replace(EXPORT, output_bytes=50_000)
    assert export_csv(f, "result = df", [], limits=small).status == "output_limit"
    assert export_csv(f, "import os\nresult = df", []).status == "blocked"
    assert export_csv(f, "while True: pass", [], limits=replace(EXPORT, wall_s=2)).status == "timeout"
    assert export_csv(f, "result = 5", []).status == "error" and not export_csv(f, "result = df", ["x"]).ok


def test_half_a_download_is_an_error(tmp_path):
    f = big_file(tmp_path)
    code = ("class Bad:\n    def __str__(self):\n        raise ValueError('x')\n"
            "result = pd.DataFrame({'a': [1] * 5000 + [Bad()]})")
    res = _run_sandboxed(f, code=code, limits=EXPORT, guard=False, csv_path=[])
    assert res.status == "crashed" and res.result is None
