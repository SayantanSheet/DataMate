"""Run LLM-written code safely. The parent side: check, start bubblewrap, watch, clean up.

Layers, each tested on its own in tests/test_sandbox_*.py:
  1. ast_check.py       refuse code that isn't plain pandas (before anything runs)
  2. bubblewrap         no network; only a read-only COPY of the data is visible; the whole
                        chain starts with a minimal environment, so no secrets inside
  3. rlimits + cgroup   CPU, memory, processes, file size; plus a wall-clock timeout here
  4. output             size-capped JSON, checked here; never pickle. The full table for a download
                        leaves as CSV text through the same pipe, with a cap of its own

If bubblewrap is missing or broken, nothing runs. There is no weaker fallback.
"""

from __future__ import annotations

import functools
import json
import os
import selectors
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from .ast_check import check_code

ROOT = Path(__file__).resolve().parents[3]
PACKAGE = Path(__file__).resolve().parents[1]
WORK_DIR = ROOT / "temp" / "sandbox"
SYSTEM_PATH = "/usr/bin:/bin"  # never look for bwrap in a user-controlled PATH
SUFFIXES = {".csv", ".tsv", ".txt", ".xlsx"}
MB = 1024 * 1024
STATUSES = {"ok", "error", "memory", "load_error"}


class SandboxUnavailable(RuntimeError):
    """bubblewrap can't be used, so no code may run."""


@dataclass(frozen=True)
class Limits:
    wall_s: float = 10.0
    cpu_s: int = 10
    memory_mb: int = 1024          # address space of each process; 0 = off (tests only)
    cgroup_mb: int = 1024          # everything in the sandbox together; 0 = off
    processes: int = 32
    file_mb: int = 20              # largest single file
    scratch_mb: int = 50           # size of the writable folder /out
    output_bytes: int = 1 * MB
    input_mb: int = 50


EXPORT = Limits(wall_s=20.0, cpu_s=20, output_bytes=20 * MB)      # for a full download


@dataclass
class SandboxResult:
    # ok | blocked | error | timeout | memory | output_limit | load_error | crashed
    status: str
    result: Any = None
    error: str = ""
    printed: str = ""
    problems: list[str] = field(default_factory=list)
    seconds: float = 0.0

    @property
    def ok(self) -> bool:
        return self.status == "ok"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@functools.cache
def find_bwrap() -> str:
    path = shutil.which("bwrap", path=SYSTEM_PATH)
    if not path:
        raise SandboxUnavailable(
            "bubblewrap is not installed, so generated code can't be run safely. "
            "Install it with: sudo apt install bubblewrap")
    r = subprocess.run([path, "--unshare-all", "--ro-bind", "/", "/", "/usr/bin/true"],
                       capture_output=True, text=True, timeout=10)
    if r.returncode != 0:
        raise SandboxUnavailable("bubblewrap is installed but can't create a sandbox here: "
                                 + r.stderr.strip()[:300])
    return path


@functools.cache
def cgroup_available() -> bool:
    """Can systemd give us a private memory limit without root? (Not on every CI machine.)"""
    exe = shutil.which("systemd-run", path=SYSTEM_PATH)
    if not exe:
        return False
    try:
        r = subprocess.run([exe, "--user", "--scope", "-q", "-p", "MemoryMax=64M", "/usr/bin/true"],
                           capture_output=True, timeout=10)
    except subprocess.TimeoutExpired:
        return False
    return r.returncode == 0


def _command(bwrap: str, in_dir: Path, limits: Limits) -> list[str]:
    cmd: list[str] = []
    if limits.cgroup_mb and cgroup_available():
        cmd += ["/usr/bin/systemd-run", "--user", "--scope", "-q", "--collect",
                "-p", f"MemoryMax={limits.cgroup_mb}M", "-p", "MemorySwapMax=0",
                "-p", f"TasksMax={limits.processes + 8}"]
    cmd += [bwrap, "--unshare-all", "--unshare-user", "--disable-userns", "--die-with-parent",
            "--new-session", "--uid", "65534", "--gid", "65534", "--hostname", "sandbox",
            "--clearenv"]
    env = {"PATH": "/nonexistent", "HOME": "/out", "TMPDIR": "/out", "LANG": "C.UTF-8",
           "OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1"}
    for k, v in env.items():
        cmd += ["--setenv", k, v]
    # system libraries only (no /usr/bin, /etc, /home ...)
    for lib in ("/usr/lib", "/usr/lib64"):
        if os.path.isdir(lib):
            cmd += ["--ro-bind", lib, lib]
    for link in ("/lib", "/lib64"):
        if os.path.islink(link):
            cmd += ["--symlink", os.readlink(link), link]
        elif os.path.isdir(link):
            cmd += ["--ro-bind", link, link]
    for prefix in dict.fromkeys((sys.base_prefix, sys.prefix)):
        cmd += ["--ro-bind", prefix, prefix]
    cmd += ["--ro-bind", str(PACKAGE), "/app/datamate",
            "--ro-bind", str(in_dir), "/in",
            "--proc", "/proc", "--dev", "/dev",
            "--size", str(limits.scratch_mb * MB), "--tmpfs", "/out",
            "--remount-ro", "/dev", "--remount-ro", "/",
            "--chdir", "/out",
            sys.executable, "-I", "-B", "/app/datamate/sandbox/child.py"]
    return cmd


def _launcher_env() -> dict[str, str]:
    """Environment for bwrap / systemd-run themselves. `--clearenv` only cleans the child:
    bwrap stays visible inside the sandbox as process 1, and /proc/1/environ would show
    whatever it was started with. So it must never be started with our secrets."""
    keep = ("XDG_RUNTIME_DIR", "DBUS_SESSION_BUS_ADDRESS")  # systemd-run --user needs these
    return {"PATH": SYSTEM_PATH, "LANG": "C.UTF-8"} | {
        k: os.environ[k] for k in keep if k in os.environ}


def _watch(cmd: list[str], limits: Limits) -> tuple[str | None, int, bytes, bytes]:
    """Run and read the output. Returns (why we stopped it or None, exit code, out, err)."""
    proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, start_new_session=True,
                            env=_launcher_env())
    out, err, stopped = bytearray(), bytearray(), None
    deadline = time.monotonic() + limits.wall_s
    try:
        with selectors.DefaultSelector() as sel:
            sel.register(proc.stdout, selectors.EVENT_READ, out)
            sel.register(proc.stderr, selectors.EVENT_READ, err)
            while sel.get_map() and not stopped:
                left = deadline - time.monotonic()
                if left <= 0:
                    stopped = "timeout"
                    break
                for key, _ in sel.select(left):
                    chunk = os.read(key.fd, 65536)
                    if not chunk:
                        sel.unregister(key.fileobj)
                    key.data.extend(chunk)
                    if len(key.data) > limits.output_bytes:
                        stopped = "output_limit"
        if not stopped:
            try:
                proc.wait(max(0.1, deadline - time.monotonic()))
            except subprocess.TimeoutExpired:
                stopped = "timeout"
    finally:
        if proc.poll() is None:
            # bwrap is the parent of everything inside: when it dies, the sandbox dies
            os.killpg(proc.pid, signal.SIGKILL)
        proc.wait()
        proc.stdout.close()
        proc.stderr.close()
    return stopped, proc.returncode, bytes(out), bytes(err)


def _interpret(stopped: str | None, code: int, out: bytes, err: bytes,
               limits: Limits) -> SandboxResult:
    if stopped == "timeout":
        return SandboxResult("timeout", error=f"stopped after {limits.wall_s:g} seconds")
    if stopped == "output_limit":
        return SandboxResult("output_limit",
                             error=f"the output was larger than {limits.output_bytes} bytes")
    sig = -code if code < 0 else code - 128 if code > 128 else 0
    if sig == signal.SIGXCPU:
        return SandboxResult("timeout", error=f"used more than {limits.cpu_s} seconds of CPU")
    if sig in (signal.SIGKILL, signal.SIGTERM):
        return SandboxResult("memory", error="stopped by the system, most likely for using "
                                             "too much memory")
    try:
        data = json.loads(out)
        if code != 0 or not isinstance(data, dict) or data.get("status") not in STATUSES:
            raise ValueError
    except (ValueError, RecursionError):
        return SandboxResult("crashed", error=f"the sandbox ended without a valid result "
                             f"(exit {code}): {err.decode('utf-8', 'replace')[-500:]}")
    return SandboxResult(data["status"], result=data.get("result"),
                         error=str(data.get("error", ""))[:2000],
                         printed=str(data.get("printed", ""))[:5000])


def _run_sandboxed(path: str | Path, *, mode: str = "code", code: str = "",
                   load_options: dict | None = None, limits: Limits | None = None,
                   guard: bool = True, csv_path: list[str] | None = None) -> SandboxResult:
    """Layers 2-4 only. guard=False also turns off the restricted builtins; tests use it to
    prove that bubblewrap holds even if the AST check were beaten completely."""
    limits, source = limits or Limits(), Path(path)
    bwrap = find_bwrap()
    if source.suffix.lower() not in SUFFIXES:
        return SandboxResult("load_error", error=f"unsupported file type '{source.suffix}'; "
                             "use .csv, .tsv, .txt or .xlsx")
    if not source.is_file():
        return SandboxResult("load_error", error=f"file not found: {source.name}")
    if source.stat().st_size > limits.input_mb * MB:
        return SandboxResult("load_error", error=f"the file is larger than {limits.input_mb} MB")

    started = time.monotonic()
    WORK_DIR.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="run-", dir=WORK_DIR) as tmp:
        # a copy under a fixed name: the user's file name never reaches a command line
        copy = Path(tmp) / f"input{source.suffix.lower()}"
        shutil.copyfile(source, copy)
        request = {"mode": mode, "code": code, "guard": guard, "data": f"/in/{copy.name}",
                   "load_options": load_options or {}, "limits": asdict(limits), "csv_path": csv_path}
        (Path(tmp) / "request.json").write_text(json.dumps(request), encoding="utf-8")
        stopped, exit_code, out, err = _watch(_command(bwrap, Path(tmp), limits), limits)
    head, line, body = out.partition(b"\n") if csv_path is not None else (out, b"", b"")
    res = _interpret(stopped, exit_code, head, err, limits)
    if res.ok and csv_path is not None:
        res.result = body if line else None
    res.seconds = round(time.monotonic() - started, 3)
    return res


def run_code(path: str | Path, code: str, *, load_options: dict | None = None,
             limits: Limits | None = None) -> SandboxResult:
    """Check `code`, then run it with the file as `df`. The code must set `result`."""
    problems = check_code(code)
    if problems:
        return SandboxResult("blocked", error="; ".join(problems[:5]), problems=problems)
    return _run_sandboxed(path, code=code, load_options=load_options, limits=limits)


def export_csv(path: str | Path, code: str, table: list[str], *, load_options: dict | None = None,
               limits: Limits = EXPORT) -> SandboxResult:
    """Run checked code again and return one whole table of its result as CSV bytes, for a download.
    `table` is the list of keys that lead to it ([] if the result is the table)."""
    problems = check_code(code)
    if problems:
        return SandboxResult("blocked", error="; ".join(problems[:5]), problems=problems)
    return _run_sandboxed(path, code=code, load_options=load_options, limits=limits, csv_path=table)


def profile_file(path: str | Path, *, load_options: dict | None = None,
                 limits: Limits | None = None) -> SandboxResult:
    """Schema, stats, sample rows and load notes. The file is parsed inside the sandbox."""
    return _run_sandboxed(path, mode="profile", load_options=load_options, limits=limits)


def list_sheets(path: str | Path) -> SandboxResult:
    """Sheet names of an .xlsx file ([] for CSV). The file is opened inside the sandbox."""
    return _run_sandboxed(path, mode="sheets")
