"""Command line: ask a question, profile a file, run code on it, or check the sandbox."""

from __future__ import annotations

import argparse
import json
import sys
import uuid
from pathlib import Path

from .agent.indian import cell_text
from .sandbox import SandboxUnavailable, list_sheets, profile_file, run_code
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


def _table(result: object, limit: int = 20, language: str = "en") -> str:
    """A result as aligned text. For Hindi and Bengali big numbers are also shown in lakh/crore."""
    if isinstance(result, dict) and result.get("type") == "table":
        rows = [[cell_text(v, language) for v in r] for r in result["rows"][:limit]]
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
            parts.append(f"{k}:\n{_table(v, limit, language)}" if nested else f"{k}: {cell_text(v, language)}")
        return "\n".join(parts)
    if isinstance(result, list):
        return "\n".join(cell_text(v, language) for v in result[:limit])
    return cell_text(result, language)


def _show_answer(out: dict, show_code: bool, chart: str = "") -> None:
    print(out["answer"])
    if out["result"] is not None:
        print("\n" + _table(out["result"], language=out["language"]))
    if chart:
        print("\n" + chart)
    for n in out["data_notes"]:
        print(f"\ndata note: {n}")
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


def _draw(out: dict) -> str:
    """Save the chart of an answer as a PNG. Returns the lines to print."""
    from .agent.charts import build_figure, save_png
    from .config import ROOT

    if not out["chart"]:
        return ""
    path = ROOT / "outputs" / "charts" / f"{out['_id'][:12]}.png"
    problem = save_png(build_figure(out["chart"], out["result"], out["full_question"], out["language"]), path)
    return f"note: {problem}" if problem else f"chart: {path}"


def _open_agent(args: argparse.Namespace):
    """The agent with MongoDB, or with memory only if MongoDB can't be used."""
    from .agent import Agent
    from .config import load_settings
    from .llm import LLM
    from .store import MemoryStore, MongoStore, redact

    settings = load_settings()
    try:
        if not settings.mongodb_uri:
            raise ValueError("MONGODB_URI is not set in .env")
        store = MongoStore(settings.mongodb_uri, settings.mongodb_db)
        from langgraph.checkpoint.mongodb import MongoDBSaver
        checkpointer = MongoDBSaver(store.client, settings.mongodb_db, ttl=30 * 86400)
    except Exception as e:  # any connection problem: keep working without memory
        print("note: MongoDB not used, nothing will be cached or remembered after you leave "
              f"({redact(e)[:200]})", file=sys.stderr)
        from langgraph.checkpoint.memory import InMemorySaver
        store, checkpointer = MemoryStore(), InMemorySaver()
    find_bwrap()   # fail before spending tokens
    llm = LLM.from_key(settings.groq_api_key, settings.models, store, use_cache=not args.no_cache)
    return Agent(llm, store, checkpointer=checkpointer), store


def _ask(args: argparse.Namespace, opts: dict) -> int:
    from .llm import LLMError

    store = None
    try:
        agent, store = _open_agent(args)
        out = agent.ask(args.file, args.question, opts)
    except LLMError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    finally:
        if store:
            store.close()
    chart = "" if args.no_chart else _draw(out)
    if args.json:
        print(json.dumps(out, ensure_ascii=False, indent=2))
        print(chart, file=sys.stderr)
    else:
        _show_answer(out, args.show_code, chart)
    return 0 if out["outcome"] not in ("failed", "file_error") else 1


CHAT_HELP = "/code: code of the last answer   /new: start a new conversation   /exit: leave"


def _chat(args: argparse.Namespace, opts: dict) -> int:
    from .llm import LLMError

    if sys.stdin.isatty():
        import readline  # noqa: F401  (line editing and arrow keys for input())
    try:
        agent, store = _open_agent(args)
    except LLMError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    session, last = args.session or uuid.uuid4().hex[:12], None
    print(f"Session {session} (continue it later with --session {session})\n{CHAT_HELP}")
    try:
        for h in agent.history(session):
            print(f"\nearlier> {h['question']}\n{h['answer']}")
        while True:
            try:
                question = input("\nyou> ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                return 0
            if not sys.stdin.isatty():
                print(question)          # piped input: keep the transcript readable
            if question in ("/exit", "/quit"):
                return 0
            if question == "/new":
                session, last = uuid.uuid4().hex[:12], None
                print(f"Session {session}")
            elif question == "/code":
                print(last["attempts"][-1]["code"] if last and last["attempts"] else "no code yet")
            elif question.startswith("/"):
                print(CHAT_HELP)
            elif question:
                try:
                    last = agent.ask(args.file, question, opts, session=session)
                except LLMError as e:     # e.g. the daily limit: the conversation is not lost
                    print(f"error: {e}")
                    continue
                if last["full_question"] != question:
                    print(f"(understood as: {last['full_question']})")
                if last["filters"]:
                    print(f"(filters used: {'; '.join(last['filters'])})")
                _show_answer(last, args.show_code, "" if args.no_chart else _draw(last))
                if last["outcome"] == "file_error":
                    return 1
    finally:
        store.close()


def _choose_sheet(path: str, wanted: str | None) -> str | None:
    """The sheet of an Excel file: --sheet NAME or NUMBER, else a question if there are several."""
    res = list_sheets(Path(path))
    names = res.result if res.ok else []      # a broken file is reported when it is loaded
    if wanted:
        by_number = wanted.isdigit() and wanted not in names and 1 <= int(wanted) <= len(names)
        return names[int(wanted) - 1] if by_number else wanted
    if len(names) < 2:
        return None
    for i, n in enumerate(names, 1):
        print(f"  {i}. {n}", file=sys.stderr)
    if not sys.stdin.isatty():
        print(f"note: using the first sheet, '{names[0]}'; choose another with --sheet NAME or NUMBER",
              file=sys.stderr)
        return names[0]
    while True:
        try:
            print(f"Which sheet? [1-{len(names)}, Enter = 1] ", end="", file=sys.stderr, flush=True)
            reply = input().strip() or "1"
        except (EOFError, KeyboardInterrupt):
            raise SystemExit(1) from None
        if reply in names:
            return reply
        if reply.isdigit() and 1 <= int(reply) <= len(names):
            return names[int(reply) - 1]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="datamate")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, text in (("ask", "ask a question about a file"),
                       ("chat", "ask questions that build on each other"),
                       ("profile", "describe a CSV/Excel file"),
                       ("run", "run Python code on a file inside the sandbox")):
        p = sub.add_parser(name, help=text)
        p.add_argument("file")
        if name == "ask":
            p.add_argument("question")
        if name == "chat":
            p.add_argument("--session", help="continue an earlier conversation")
        if name in ("ask", "chat"):
            p.add_argument("--no-chart", action="store_true", help="don't draw charts")
            p.add_argument("--show-code", action="store_true", help="show the code of every try")
            p.add_argument("--no-cache", action="store_true", help="always ask the model")
        p.add_argument("--encoding", help="override the detected text encoding")
        p.add_argument("--sheet", help="Excel sheet: name or number")
        p.add_argument("--date-order", action="append", default=[], metavar="COLUMN=ORDER",
                       help="day_first or month_first, for ambiguous dates")
        if name != "chat":
            p.add_argument("--json", action="store_true")
        if name == "run":
            p.add_argument("--code", required=True, help="code that sets `result`; '-' = stdin")
    sub.add_parser("doctor", help="check the sandbox layers")
    web = sub.add_parser("serve", help="start the web API, on this computer only")
    web.add_argument("--port", type=int, help="default: DATAMATE_API_PORT or 8210")
    args = ap.parse_args(argv)

    try:
        if args.cmd == "doctor":
            print(f"bubblewrap: OK ({find_bwrap()})")
            print("memory cgroup: " + ("OK" if cgroup_available()
                                       else "not available, using rlimits only"))
            return 0
        if args.cmd == "serve":
            from .api.serve import serve
            return serve(args.port)
        sheet = args.sheet
        if Path(args.file).suffix.lower() == ".xlsx":
            sheet = _choose_sheet(args.file, args.sheet)
        opts = {"encoding": args.encoding, "sheet": sheet,
                "date_order": dict(x.rsplit("=", 1) for x in args.date_order if "=" in x)}
        if args.cmd == "ask":
            return _ask(args, opts)
        if args.cmd == "chat":
            return _chat(args, opts)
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
