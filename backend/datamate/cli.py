"""Command line: profile a file, run a piece of code on it, or check the sandbox."""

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


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="datamate")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, text in (("profile", "describe a CSV/Excel file"),
                       ("run", "run Python code on a file inside the sandbox")):
        p = sub.add_parser(name, help=text)
        p.add_argument("file")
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
