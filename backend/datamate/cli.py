"""Command line: ask a question, profile a file, run code on it, or check the sandbox."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .sandbox import SandboxUnavailable, profile_file, run_code
from .sandbox.executor import cgroup_available, find_bwrap


def _show_profile(p: dict) -> None:
    load = p["load"]
    print(f"{p['rows']:,} rows, {len(p['columns'])} columns, "
          f"{p['duplicate_rows']} duplicate rows")
    if load["encoding"]:
        print(f"encoding: {load['encoding']} ({load['encoding_evidence']})")
    print()
    for c in p["columns"]:
        if c["type"] == "text":
            detail = ", ".join(map(str, c.get("examples") or list(c.get("values", {}))[:6]))
        else:
            detail = f"{c['min']} to {c['max']}"
            if c["type"] == "date":
                detail += f"  (format {load['date_formats'].get(c['name'])})"
            else:
                detail += f", sum {c['sum']:,.2f}"
        print(f"  {c['name']:<15} {c['type']:<8} {c['unique']:>6} unique  "
              f"{c['missing']:>4} missing  {detail[:90]}")
    for n in load["notes"]:
        print(f"note: {n}")


def _table(result: object, limit: int = 20) -> str:
    """A result as aligned text."""
    if isinstance(result, dict) and result.get("type") == "table":
        rows = [[_cell(v) for v in r] for r in result["rows"][:limit]]
        head = [str(c) for c in result["columns"]]
        widths = [max(len(r[i]) for r in [head, *rows]) for i in range(len(head))]
        lines = ["  ".join(v.ljust(w) for v, w in zip(r, widths, strict=True)).rstrip()
                 for r in [head, ["-" * w for w in widths], *rows]]
        if result["total_rows"] > len(rows):
            lines.append(f"... {result['total_rows']:,} rows in total")
        return "\n".join(lines)
    if isinstance(result, dict):
        parts = []
        for k, v in result.items():
            nested = isinstance(v, dict)
            parts.append(f"{k}:\n{_table(v, limit)}" if nested else f"{k}: {_cell(v)}")
        return "\n".join(parts)
    if isinstance(result, list):
        return "\n".join(_cell(v) for v in result[:limit])
    return _cell(result)


def _cell(v: object) -> str:
    if v is None:
        return "-"
    if isinstance(v, float):
        return f"{v:,.2f}"
    return str(v)


def _show_answer(out: dict, show_code: bool) -> None:
    print(out["answer"])
    if out["result"] is not None:
        print("\n" + _table(out["result"]))
    if show_code or out["outcome"] == "failed":
        for i, a in enumerate(out["attempts"], 1):
            print(f"\n--- try {i}: {a['status']} ({a['model']}{', cached' if a['cached'] else ''})")
            print(a["code"])
            if a["error"]:
                print(f"!!! {a['error']}")
    if out["number_check"]:
        print(f"\nnote: the written answer was replaced by the table. {out['number_check']}")
    t = out["tokens"]
    used = ", ".join(f"{m}: {v['total']:,}" for m, v in t["models"].items()) or "none"
    print(f"\n[{out['outcome']} | tries {len(out['attempts'])} | rewrites {out['rewrites']} | "
          f"tokens {t['total']:,} ({used}) | calls {t['calls']}, cached {t['cache_hits']} | "
          f"{out['seconds']} s]")


def _ask(args: argparse.Namespace, opts: dict) -> int:
    from .agent import Agent
    from .config import load_settings
    from .llm import LLM, LLMError
    from .store import MemoryStore, MongoStore, redact

    settings, checkpointer = load_settings(), None
    try:
        if not settings.mongodb_uri:
            raise ValueError("MONGODB_URI is not set in .env")
        store = MongoStore(settings.mongodb_uri, settings.mongodb_db)
        from langgraph.checkpoint.mongodb import MongoDBSaver
        checkpointer = MongoDBSaver(store.client, settings.mongodb_db, ttl=30 * 86400)
    except Exception as e:  # any connection problem: keep working without memory
        print(f"note: MongoDB not used, nothing will be cached ({redact(e)[:200]})", file=sys.stderr)
        store = MemoryStore()
    try:
        find_bwrap()   # fail before spending tokens
        llm = LLM.from_key(settings.groq_api_key, settings.models, store,
                           use_cache=not args.no_cache)
        out = Agent(llm, store, checkpointer=checkpointer).ask(args.file, args.question, opts)
    except LLMError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    finally:
        store.close()
    if args.json:
        print(json.dumps(out, ensure_ascii=False, indent=2))
    else:
        _show_answer(out, args.show_code)
    return 0 if out["outcome"] not in ("failed", "file_error") else 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="datamate")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, text in (("ask", "ask a question about a file"),
                       ("profile", "describe a CSV/Excel file"),
                       ("run", "run Python code on a file inside the sandbox")):
        p = sub.add_parser(name, help=text)
        p.add_argument("file")
        if name == "ask":
            p.add_argument("question")
            p.add_argument("--show-code", action="store_true", help="show the code of every try")
            p.add_argument("--no-cache", action="store_true", help="always ask the model")
        p.add_argument("--encoding", help="override the detected text encoding")
        p.add_argument("--sheet", help="Excel sheet name")
        p.add_argument("--date-order", action="append", default=[], metavar="COLUMN=ORDER",
                       help="day_first or month_first, for ambiguous dates")
        p.add_argument("--json", action="store_true")
        if name == "run":
            p.add_argument("--code", required=True, help="code that sets `result`; '-' = stdin")
    sub.add_parser("doctor", help="check the sandbox layers")
    args = ap.parse_args(argv)

    try:
        if args.cmd == "doctor":
            print(f"bubblewrap: OK ({find_bwrap()})")
            print("memory cgroup: " + ("OK" if cgroup_available()
                                       else "not available, using rlimits only"))
            return 0
        opts = {"encoding": args.encoding, "sheet": args.sheet,
                "date_order": dict(x.rsplit("=", 1) for x in args.date_order if "=" in x)}
        if args.cmd == "ask":
            return _ask(args, opts)
        if args.cmd == "profile":
            res = profile_file(Path(args.file), load_options=opts)
        else:
            code = sys.stdin.read() if args.code == "-" else args.code
            res = run_code(Path(args.file), code, load_options=opts)
    except SandboxUnavailable as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(res.to_dict(), ensure_ascii=False, indent=2))
    elif not res.ok:
        print(f"{res.status}: {res.error}", file=sys.stderr)
    elif args.cmd == "profile":
        _show_profile(res.result)
    else:
        print(json.dumps(res.result, ensure_ascii=False, indent=2))
    return 0 if res.ok else 1
