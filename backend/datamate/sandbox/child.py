"""Runs INSIDE the sandbox: set limits, load the file copy, run the code, print JSON.

Started by executor.py as `python -I /app/datamate/sandbox/child.py`. Everything it
prints is treated as untrusted by the parent.
"""

import json
import resource
import sys

REQUEST = "/in/request.json"
MAX_ROWS = 200
MAX_TEXT = 500
MAX_PRINT = 5_000


def set_limits(limits: dict) -> None:
    """Hard limits: this process and its children can't raise them again."""
    mb = 1024 * 1024
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    resource.setrlimit(resource.RLIMIT_CPU, (limits["cpu_s"], limits["cpu_s"] + 1))
    resource.setrlimit(resource.RLIMIT_FSIZE, (limits["file_mb"] * mb,) * 2)
    resource.setrlimit(resource.RLIMIT_NOFILE, (64, 64))
    resource.setrlimit(resource.RLIMIT_NPROC, (limits["processes"],) * 2)
    if limits["memory_mb"]:
        resource.setrlimit(resource.RLIMIT_AS, (limits["memory_mb"] * mb,) * 2)


def to_json(value, depth: int = 0):
    """`result` as plain JSON. Unknown objects become short text, never pickles."""
    import datetime

    import numpy as np
    import pandas as pd

    if isinstance(value, pd.Series):
        value = value.to_frame(value.name if value.name is not None else "value")
        if not isinstance(value.index, pd.RangeIndex):
            value = _reset(value)
        return to_json(value, depth)
    if isinstance(value, pd.DataFrame):
        if not isinstance(value.index, pd.RangeIndex) and (
                value.index.nlevels > 1 or value.index.name is not None
                or not pd.api.types.is_integer_dtype(value.index)):
            value = _reset(value)
        head = value.head(MAX_ROWS)
        cols = [" / ".join(map(str, c)) if isinstance(c, tuple) else str(c) for c in head.columns]
        return {"type": "table", "columns": cols, "total_rows": len(value),
                "rows": [[to_json(v, depth + 1) for v in row]
                         for row in head.itertuples(index=False, name=None)]}
    if isinstance(value, (pd.Index, np.ndarray)):
        value = value.tolist()
    if isinstance(value, np.generic):
        value = value.item()
    if value is None or value is pd.NaT or value is pd.NA:
        return None
    if isinstance(value, (bool, int, str)):
        if isinstance(value, int) and abs(value) >= 2**63:
            return str(float(value))
        return value[:MAX_TEXT] if isinstance(value, str) else value
    if isinstance(value, float):
        return value if value == value and abs(value) != float("inf") else None
    if isinstance(value, (datetime.datetime, datetime.date)):
        text = value.isoformat()
        return text.removesuffix("T00:00:00")
    if isinstance(value, dict) and depth < 4:
        return {str(k)[:MAX_TEXT]: to_json(v, depth + 1) for k, v in list(value.items())[:MAX_ROWS]}
    if isinstance(value, (list, tuple, set, frozenset)) and depth < 4:
        return [to_json(v, depth + 1) for v in list(value)[:MAX_ROWS]]
    return str(value)[:MAX_TEXT]


def _reset(frame):
    taken = set(frame.columns)
    names = [n if n is not None else f"index{i or ''}" for i, n in enumerate(frame.index.names)]
    names = [f"{n} (group)" if n in taken else n for n in names]
    return frame.rename_axis(index=names).reset_index()


class Printed:
    """Collects print() output, up to a limit."""

    def __init__(self):
        self.text = ""

    def write(self, s):
        self.text += str(s)[:MAX_PRINT - len(self.text)] if len(self.text) < MAX_PRINT else ""
        return len(s)

    def flush(self):
        pass


def user_globals(df, guard: bool) -> dict:
    import builtins

    import numpy as np
    import pandas as pd

    env = {"__name__": "analysis", "df": df, "pd": pd, "np": np}
    if guard:
        from datamate.sandbox.ast_check import ALLOWED_IMPORTS, INTERNAL_IMPORTS, SAFE_BUILTINS

        def guarded_import(name, globals=None, locals=None, fromlist=(), level=0):
            # Python's C code asks with fromlist=[]; an import statement gives None or a tuple
            internal = name in INTERNAL_IMPORTS and type(fromlist) is list and not fromlist
            if level or not (name in ALLOWED_IMPORTS or internal):
                raise ImportError(f"import of '{name}' is not allowed")
            return builtins.__import__(name, globals, locals, fromlist, level)

        safe = {n: getattr(builtins, n) for n in SAFE_BUILTINS}
        env["__builtins__"] = safe | {"__import__": guarded_import}
    return env


def run_user_code(code: str, df, guard: bool) -> dict:
    printed, real_stdout = Printed(), sys.stdout
    env = user_globals(df.copy(), guard)
    sys.stdout = printed
    try:
        exec(compile(code, "<analysis>", "exec"), env)
        if "result" not in env:
            return {"status": "error", "error": "the code did not set a variable called `result`",
                    "printed": printed.text}
        return {"status": "ok", "result": to_json(env["result"]), "printed": printed.text}
    except MemoryError:
        env.clear()
        return {"status": "memory", "error": "the code used too much memory"}
    except BaseException as e:  # including SystemExit
        tb, line = e.__traceback__, None
        while tb:
            if tb.tb_frame.f_code.co_filename == "<analysis>":
                line = tb.tb_lineno
            tb = tb.tb_next
        where = f"line {line}: " if line else ""
        return {"status": "error", "error": f"{where}{type(e).__name__}: {str(e)[:1000]}",
                "printed": printed.text}
    finally:
        sys.stdout = real_stdout


def main() -> None:
    with open(REQUEST, encoding="utf-8") as f:
        req = json.load(f)
    set_limits(req["limits"])
    sys.path.insert(0, "/app")
    try:
        from datamate.data.loader import LoadError, LoadOptions, load, sheet_names
        try:
            if req["mode"] == "sheets":
                df, info = None, sheet_names(req["data"])
            else:
                df, info = load(req["data"], LoadOptions(**req["load_options"]))
        except LoadError as e:
            out = {"status": "load_error", "error": str(e)}
        except MemoryError:
            raise
        except Exception as e:
            out = {"status": "load_error",
                   "error": f"can't read this file ({type(e).__name__}: {str(e)[:200]})"}
        else:
            if req["mode"] == "sheets":
                out = {"status": "ok", "result": info}
            elif req["mode"] == "profile":
                from datamate.data.profiler import profile
                out = {"status": "ok", "result": profile(df) | {"load": info.to_dict()}}
            else:
                out = run_user_code(req["code"], df, req["guard"])
    except MemoryError:
        out = {"status": "memory", "error": "loading the file used too much memory"}
    sys.stdout.buffer.write(json.dumps(out, ensure_ascii=False, allow_nan=False).encode("utf-8", "replace"))
    sys.stdout.flush()


if __name__ == "__main__":
    main()
