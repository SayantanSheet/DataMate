"""Layer 1: read the code without running it, and refuse anything not on the list.

This gives fast, clear errors for the retry loop. It is NOT the wall: Python is too
flexible for a syntax check to be complete. bubblewrap (layer 2) is the wall.
"""

from __future__ import annotations

import ast
import builtins

MAX_CODE_CHARS = 20_000
ALLOWED_IMPORTS = frozenset({"pandas", "numpy", "math", "datetime", "statistics"})
# Imported by Python itself when a date is formatted or parsed (date.strftime, datetime.strptime).
# `import time` written in the code stays blocked, here and by the import guard in child.py.
INTERNAL_IMPORTS = frozenset({"time", "_strptime"})

SAFE_BUILTINS = frozenset("""
    abs all any bool dict divmod enumerate filter float format frozenset int isinstance iter
    len list map max min next pow print range repr reversed round set slice sorted str sum
    tuple zip True False None
    Exception ArithmeticError AttributeError IndexError KeyError LookupError OverflowError
    StopIteration TypeError ValueError ZeroDivisionError
""".split())

# Never allowed, as a name or as an attribute (e.g. statistics.sys)
FORBIDDEN = frozenset("""
    os sys subprocess socket shutil pathlib importlib ctypes pickle open eval exec compile
    globals locals vars getattr setattr delattr builtins io input breakpoint exit quit
""".split())
# File readers/writers and doors into library internals
FILE_METHODS = frozenset("""
    to_csv to_excel to_pickle to_parquet to_hdf to_sql to_feather to_stata to_gbq to_orc
    to_json to_html to_latex to_xml to_clipboard to_markdown
    ExcelWriter ExcelFile HDFStore
    load save savez savez_compressed savetxt loadtxt genfromtxt fromfile tofile fromregex
    memmap open_memmap DataSource dump dumps
""".split())
INTERNALS = frozenset("""
    query format format_map core lib compat util testing test ctypeslib f2py distutils
    plotting
""".split())
# df.agg("to_csv") calls a method by its name in a string
BY_NAME_CALLS = frozenset({"agg", "aggregate", "apply", "transform", "pipe", "map"})

ALLOWED_NODES: tuple[type[ast.AST], ...] = (
    ast.Module, ast.Expr, ast.Assign, ast.AugAssign, ast.AnnAssign, ast.Delete, ast.Pass,
    ast.If, ast.For, ast.While, ast.Break, ast.Continue, ast.Try, ast.ExceptHandler, ast.Raise,
    ast.Assert, ast.FunctionDef, ast.Return, ast.Lambda, ast.arguments, ast.arg,
    ast.Import, ast.ImportFrom, ast.alias,
    ast.Name, ast.Attribute, ast.Subscript, ast.Slice, ast.Starred, ast.Constant,
    ast.Call, ast.keyword, ast.List, ast.Tuple, ast.Dict, ast.Set,
    ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp, ast.comprehension,
    ast.BinOp, ast.UnaryOp, ast.BoolOp, ast.Compare, ast.IfExp, ast.NamedExpr,
    ast.JoinedStr, ast.FormattedValue,
    ast.operator, ast.unaryop, ast.boolop, ast.cmpop, ast.expr_context,
)


def _blocked_attribute(name: str) -> str | None:
    if name.startswith("_"):
        return f"'.{name}' is not allowed: names starting with '_' are private"
    if name in FORBIDDEN:
        return f"'.{name}' is not allowed (for a column with this name, use df[\"{name}\"])"
    if name in FILE_METHODS or name.startswith("read_"):
        return f"'.{name}' is not allowed: the code must not read or write files; use `df`"
    if name == "format":
        return "'.format' is not allowed; use an f-string"
    if name == "query":
        return "'.query' is not allowed; filter with df[df[\"col\"] == value]"
    if name in INTERNALS:
        return f"'.{name}' is not allowed"
    return None


def _check_strings_as_methods(call: ast.Call) -> str | None:
    if not (isinstance(call.func, ast.Attribute) and call.func.attr in BY_NAME_CALLS):
        return None
    if call.args and isinstance(call.args[0], ast.Constant) \
            and call.args[0].value in ("eval", "query"):
        return f"calling '{call.args[0].value}' by name is not allowed"
    for part in [*call.args, *(k.value for k in call.keywords)]:
        for n in ast.walk(part):
            if isinstance(n, ast.Constant) and isinstance(n.value, str) \
                    and (n.value in FILE_METHODS or n.value.startswith(("read_", "__"))):
                return f"calling '{n.value}' by name is not allowed"
    return None


def check_code(code: str) -> list[str]:
    """Problems found, as 'line N: message'. An empty list means the code may run."""
    if len(code) > MAX_CODE_CHARS:
        return [f"line 1: the code is too long (more than {MAX_CODE_CHARS} characters)"]
    try:
        tree = ast.parse(code)
    except SyntaxError as e:
        return [f"line {e.lineno or 1}: syntax error: {e.msg}"]
    except (ValueError, RecursionError, MemoryError):
        return ["line 1: the code can't be parsed"]

    problems: list[tuple[int, str]] = []
    assigned = {n.id for n in ast.walk(tree)
                if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)}
    assigned |= {n.arg for n in ast.walk(tree) if isinstance(n, ast.arg)}

    line = 1
    for node in ast.walk(tree):
        line = getattr(node, "lineno", line)

        def bad(msg: str | None, at: int = line) -> None:
            if msg:
                problems.append((at, msg))

        if not isinstance(node, ALLOWED_NODES):
            bad(f"'{type(node).__name__}' statements are not allowed")
        elif isinstance(node, ast.Import):
            for a in node.names:
                if a.name not in ALLOWED_IMPORTS:
                    bad(f"import of '{a.name}' is not allowed; "
                        f"allowed: {', '.join(sorted(ALLOWED_IMPORTS))}")
        elif isinstance(node, ast.ImportFrom):
            if node.level or node.module not in ALLOWED_IMPORTS:
                bad(f"import from '{node.module or '.'}' is not allowed; "
                    f"allowed: {', '.join(sorted(ALLOWED_IMPORTS))}")
            for a in node.names:
                bad("'import *' is not allowed" if a.name == "*" else _blocked_attribute(a.name))
        elif isinstance(node, ast.Attribute):
            bad(_blocked_attribute(node.attr))
        elif isinstance(node, ast.Call):
            bad(_check_strings_as_methods(node))

        # every place where a plain name can appear
        name = {ast.Name: "id", ast.arg: "arg", ast.keyword: "arg", ast.FunctionDef: "name",
                ast.ExceptHandler: "name", ast.alias: "asname"}.get(type(node))
        value = getattr(node, name) if name else None
        if value:
            if value.startswith("__"):
                bad(f"the name '{value}' is not allowed")
            elif not isinstance(node, ast.keyword) and value in FORBIDDEN:
                bad(f"the name '{value}' is not allowed")
            elif isinstance(node, ast.Name) and value not in SAFE_BUILTINS \
                    and value not in assigned and hasattr(builtins, value):
                bad(f"the builtin '{value}' is not allowed")
    return [f"line {n}: {msg}" for n, msg in dict.fromkeys(sorted(problems))]
