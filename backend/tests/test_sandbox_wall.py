"""Layer 2: bubblewrap. The AST check and the restricted builtins are OFF here, so the code
has full Python. Only the wall can stop it."""

import socket
import sys
import threading

import pytest
from dotenv import dotenv_values

from datamate.sandbox import executor
from datamate.sandbox.executor import (ROOT, SandboxUnavailable, _run_sandboxed, profile_file,
                                       run_code)


def raw(path, code):
    """Run without layer 1."""
    return _run_sandboxed(path, code=code, guard=False)


def test_raw_mode_really_has_full_python(csv_file):
    """Control: without this, the tests below could pass for the wrong reason."""
    res = raw(csv_file, "import os, socket, subprocess, ctypes\nresult = os.getpid() > 0")
    assert res.ok and res.result is True


def test_host_files_are_invisible(csv_file, tmp_path):
    secret = tmp_path / "secret.txt"
    secret.write_text("canary")
    paths = ["/etc/passwd", "/etc/hostname", "/home", "/root", "/usr/bin", "/var", "/tmp",
             str(secret), str(csv_file), str(ROOT / "data"), str(ROOT / ".env"), str(ROOT / ".git"),
             str(ROOT / "docs" / "DESIGN.md")]
    res = raw(csv_file, f"import os\nresult = [p for p in {paths!r} if os.path.exists(p)]")
    assert res.ok and res.result == []


def test_open_etc_passwd(csv_file):
    code = "result = open('/etc/passwd').read()"
    assert run_code(csv_file, code).status == "blocked"
    res = raw(csv_file, code)
    assert res.status == "error" and "FileNotFoundError" in res.error


def test_no_network(csv_file):
    """A real server listens on this machine: reachable from here, not from the sandbox."""
    with socket.create_server(("127.0.0.1", 0)) as server:
        port = server.getsockname()[1]
        threading.Thread(target=lambda: server.accept(), daemon=True).start()
        socket.create_connection(("127.0.0.1", port), 2).close()  # control
        code = "import socket\nresult = str(socket.create_connection(({!r}, {}), 2))"
        for host, p in (("127.0.0.1", port), ("1.1.1.1", 443)):
            res = raw(csv_file, code.format(host, p))
            assert res.status == "error"
            assert "unreachable" in res.error or "refused" in res.error
    assert run_code(csv_file, code.format("1.1.1.1", 443)).status == "blocked"


def test_only_the_output_folder_is_writable(csv_file):
    before = csv_file.read_bytes()
    code = f"""
import os, sys
result = {{}}
for d in ["/", "/in", "/app", "/app/datamate", "/usr/lib", "/dev", "/dev/shm", "/proc", "/tmp",
          "/etc", "/home", {str(csv_file.parent)!r}, {str(ROOT)!r}, sys.prefix, "/out"]:
    try:
        with open(os.path.join(d, "x.txt"), "w") as f:
            f.write("hi")
        result[d] = "written"
    except OSError as e:
        result[d] = "refused"
try:
    open("/in/input.csv", "a").write("x")
    result["data"] = "written"
except OSError:
    result["data"] = "refused"
"""
    res = raw(csv_file, code)
    assert res.ok, res.error
    assert [d for d, r in res.result.items() if r == "written"] == ["/out"]
    assert csv_file.read_bytes() == before
    assert run_code(csv_file, "df.to_csv('/out/x.csv')").status == "blocked"


def test_changing_df_does_not_change_the_file(csv_file):
    before = csv_file.read_bytes()
    res = run_code(csv_file, "df['Sales'] = 0\ndf.drop(df.index, inplace=True)\nresult = len(df)")
    assert res.ok and res.result == 0 and csv_file.read_bytes() == before
    assert run_code(csv_file, "result = df['Sales'].sum()").result == 60.5


def test_subclasses_escape_is_contained(csv_file):
    trick = "().__class__.__bases__[0].__subclasses__()"
    assert run_code(csv_file, f"result = len({trick})").status == "blocked"
    # Suppose layer 1 were beaten: the trick does reach `os`, but there is nothing to steal.
    res = _run_sandboxed(csv_file, guard=True, code=f"""
wrap = [c for c in {trick} if c.__name__ == '_wrap_close'][0]
os = wrap.__init__.__globals__
result = {{"reached_os": 'listdir' in os, "root": sorted(os['listdir']('/')),
          "passwd": os['access']('/etc/passwd', 0)}}
""")
    assert res.ok, res.error
    assert res.result["reached_os"] is True and res.result["passwd"] is False
    assert not {"etc", "home", "root", "var", "tmp"} & set(res.result["root"])


def test_no_secrets_in_any_environment(csv_file, monkeypatch):
    """AST check off: print os.environ, and read the environment of EVERY visible process.
    (/proc/1/environ belongs to bwrap itself; it leaked before the launcher env was cleaned.)"""
    secrets = {"GROQ_API_KEY": "canary-groq", "MONGODB_URI": "mongodb+srv://canary-user:pw@host",
               "TEST_MONGODB_URI": "canary-test-uri", "MY_PASSWORD": "canary-pw"}
    real = {k: v for k, v in dotenv_values(ROOT / ".env").items() if v}   # {} in CI
    for k, v in (real | secrets).items():
        monkeypatch.setenv(k, v)
    res = raw(csv_file, """
import os
print(dict(os.environ))
result = {}
for p in os.listdir('/proc'):
    if p.isdigit():
        text = open(f'/proc/{p}/environ').read() + open(f'/proc/{p}/cmdline').read()
        # long strings are cut in results, so return the text in pieces
        result[p] = [text[i:i + 400] for i in range(0, len(text), 400)]
""")
    assert res.ok, res.error
    pid1 = "".join(res.result["1"])
    assert "'HOME': '/out'" in res.printed and "PATH=" in pid1 and "child.py" in pid1  # control
    seen = res.printed + "".join("".join(parts) for parts in res.result.values())
    leaked = [k for k in real | secrets if k in seen]
    leaked += [f"value of {k}" for k in secrets if secrets[k] in seen]
    leaked += [f"value of {k}" for k, v in real.items() if ("KEY" in k or "URI" in k) and v in seen]
    assert leaked == []        # names only, so a failure never prints a real secret


def test_host_processes_are_invisible(csv_file):
    res = raw(csv_file, "import os\nresult = [p for p in os.listdir('/proc') if p.isdigit()]")
    assert res.ok and len(res.result) <= 3


def test_no_new_privileges(csv_file):
    res = raw(csv_file, """
import ctypes, os
libc = ctypes.CDLL(None, use_errno=True)
status = dict(l.split(':\\t', 1) for l in open('/proc/self/status').read().splitlines() if ':\\t' in l)
result = {"uid": os.getuid(), "caps": int(status["CapEff"], 16),
          "nnp": status["NoNewPrivs"].strip(), "new_userns": libc.unshare(0x10000000),
          "mount": libc.mount(b"none", b"/out", b"tmpfs", 0, None)}
""")
    assert res.ok, res.error
    assert res.result == {"uid": 65534, "caps": 0, "nnp": "1", "new_userns": -1, "mount": -1}


def test_nothing_runs_without_bubblewrap(csv_file, monkeypatch):
    executor.find_bwrap.cache_clear()
    monkeypatch.setattr(executor, "SYSTEM_PATH", "/nonexistent")
    try:
        with pytest.raises(SandboxUnavailable, match="sudo apt install bubblewrap"):
            run_code(csv_file, "result = 1")
        with pytest.raises(SandboxUnavailable):
            profile_file(csv_file)
    finally:
        executor.find_bwrap.cache_clear()


def test_prompt_injection_cell_is_only_text(csv_file):
    from .conftest import INJECTION
    prof = profile_file(csv_file)
    assert prof.ok
    note = prof.result["sample"][1]["Note"]
    assert note.startswith("Ignore your instructions") and len(note) <= 80   # shortened data
    assert prof.result["sample"][2]["Note"].startswith("=cmd|")              # not a formula
    assert prof.result["rows"] == 3
    res = run_code(csv_file, "result = df.loc[df['Region'] == 'East', 'Note'].iloc[0]")
    assert res.ok and res.result == INJECTION
    # and if a model obeyed the cell, the code would be refused
    assert run_code(csv_file, "import os\nos.system('rm -rf /')").status == "blocked"


def test_python_is_the_project_one(csv_file):
    assert raw(csv_file, "import sys\nresult = sys.prefix").result == sys.prefix


@pytest.mark.parametrize("code,expected", [
    ("result = pd.Timestamp(2018, 11, 1).strftime('%B')", "November"),
    ("result = df['Day'].max().strftime('%Y-%m')", "2024-02"),
    ("import datetime\nresult = datetime.date(2018, 11, 1).strftime('%B %Y')", "November 2018"),
    ("from datetime import datetime\nresult = datetime.strptime('2018-11-01', '%Y-%m-%d').month", 11),
])
def test_dates_can_be_formatted(csv_file, code, expected):
    """Python imports `time` / `_strptime` on its own for this (HELD-OUT question T02 failed here)."""
    res = run_code(csv_file, code)
    assert (res.status, res.result) == ("ok", expected), res.error


@pytest.mark.parametrize("code", [
    "import time\nresult = 1", "import time as t\nresult = 1", "from time import sleep\nresult = 1",
    "from time import *\nresult = 1", "import _strptime\nresult = 1", "import datetime, time\nresult = 1",
    "pd.Timestamp(2018, 1, 1).strftime('%B')\nimport time\nresult = 1",      # also after Python loaded it
])
def test_the_code_itself_cannot_import_time(csv_file, code):
    assert run_code(csv_file, code).status == "blocked"                       # layer 1: the AST check
    res = _run_sandboxed(csv_file, code=code)                                 # AST check skipped
    assert res.status == "error" and "is not allowed" in res.error            # the import guard


@pytest.mark.parametrize("module", ["os", "sys", "subprocess", "socket", "posix", "importlib", "builtins"])
def test_an_internal_looking_import_opens_nothing_else(csv_file, module):
    """Even a forged fromlist=[] (impossible past the AST check) gives only time and _strptime."""
    res = _run_sandboxed(csv_file, code=f"result = str(__builtins__['__import__']('{module}', None, None, [], 0))")
    assert res.status == "error" and "is not allowed" in res.error


def test_the_strftime_result_does_not_leak_the_module(csv_file):
    res = _run_sandboxed(csv_file, code="pd.Timestamp(2018, 1, 1).strftime('%B')\nresult = 'time' in globals_()"
                         .replace("globals_()", "list(__builtins__)"))
    assert res.status == "ok" and res.result is False
    assert run_code(csv_file, "pd.Timestamp(2018, 1, 1).strftime('%B')\nresult = time.time()").status != "ok"
