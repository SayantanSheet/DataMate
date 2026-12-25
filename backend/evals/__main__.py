"""python -m evals run dev --label before
python -m evals report dev before after --out docs/evals/dev.md"""

from __future__ import annotations

import argparse
import logging
from pathlib import Path

from .report import report
from .run import RUNS, SETS, run


def main() -> None:
    ap = argparse.ArgumentParser(prog="evals")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="run a question set (resumes if it was stopped)")
    r.add_argument("set", choices=list(SETS))
    r.add_argument("--label", required=True)
    r.add_argument("--model", default="openai/gpt-oss-120b")
    r.add_argument("--fallback", action="store_true", help="let other models answer; they are marked")
    r.add_argument("--no-wait", action="store_true", help="stop when the quota is used up")
    r.add_argument("--phase6", action="store_true", help="allow the one run of heldout-v2")
    p = sub.add_parser("report", help="write a Markdown report")
    p.add_argument("set", choices=list(SETS))
    p.add_argument("labels", nargs="+")
    p.add_argument("--out", type=Path)
    args = ap.parse_args()
    logging.basicConfig(level=logging.WARNING)
    if args.cmd == "run":
        print(run(args.set, args.label, args.model, fallback=args.fallback, wait=not args.no_wait, phase6=args.phase6,
                  log=lambda *a: print(*a, flush=True)))
        return
    text = report({x: RUNS / x / f"{args.set}.jsonl" for x in args.labels},
                  args.set.upper() + " eval")
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, "utf-8")
    else:
        print(text)


if __name__ == "__main__":
    main()
