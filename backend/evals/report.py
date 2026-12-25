"""Markdown report of one or two runs. Rows are graded again from the saved output, so a
fix in the grader applies to every run in the same way."""

from __future__ import annotations

from collections import Counter, defaultdict
from pathlib import Path

from .run import SETS, add_grade, questions_of, read_rows
from .spec import Conversation

LANGS = {"en": "English", "hi": "Hindi", "hi-latin": "Hindi", "bn": "Bengali"}


def graded(file: Path) -> list[dict]:
    questions = {t.id: (d, t) for name in SETS for d, q in questions_of(name)
                 for t in (q.turns if isinstance(q, Conversation) else [q])}
    return [add_grade(r, *questions[r["id"]]) for r in read_rows(file)]


def score(rows: list[dict]) -> str:
    n = sum(r["passed"] for r in rows)
    return f"{n}/{len(rows)} ({100 * n / len(rows):.0f}%)" if rows else "-"


def mean(rows: list[dict], key: str) -> float:
    return sum(r[key] for r in rows) / len(rows) if rows else 0.0


def split(rows: list[dict], key) -> dict[str, list[dict]]:
    out = defaultdict(list)
    for r in rows:
        out[key(r)].append(r)
    return dict(out)


def is_fallback(r: dict) -> bool:
    return any(m != r["pinned"] for m in r["models"])


def cases(rows: list[dict]) -> list[dict]:
    """Conversations as one row each: right only if every turn is right."""
    return [{"passed": all(r["passed"] for r in turns)}
            for turns in split([r for r in rows if "case" in r], lambda r: r["case"]).values()]


def summary(runs: dict[str, list[dict]]) -> list[str]:
    head = list(runs)
    lines = ["| | " + " | ".join(head) + " |", "|---" * (len(head) + 1) + "|"]

    def line(name: str, cell) -> None:
        lines.append(f"| {name} | " + " | ".join(cell(r) for r in runs.values()) + " |")

    if any("case" in q for r in runs.values() for q in r):
        line("**Single questions**", lambda r: f"**{score([q for q in r if 'case' not in q])}**")
        line("**Follow-up conversations, every turn right**", lambda r: f"**{score(cases(r))}**")
        line("Follow-up turns", lambda r: score([q for q in r if "case" in q]))
    else:
        line("**Accuracy**", lambda r: f"**{score(r)}**")
    for lang in ("English", "Hindi", "Bengali"):
        line(lang, lambda r, x=lang: score([q for q in r if LANGS[q["lang"]] == x]))
    if len({q["dataset"] for r in runs.values() for q in r}) > 1:
        for d in ("superstore", "train", "penguins"):
            if any(q["dataset"] == d for r in runs.values() for q in r):
                line(d, lambda r, x=d: score([q for q in r if q["dataset"] == x]))
    # a refusal has no code, so it has no tries
    line("Average tries (questions with code)",
         lambda r: f"{mean([q for q in r if q['attempts']], 'attempts'):.2f}")
    line("Answers rewritten after a check",
         lambda r: str(sum(q["output"]["rewrites"] > 0 for q in r)))
    line("Average tokens per question", lambda r: f"{mean(r, 'tokens'):,.0f}")
    line("Average time per question, without rate-limit waits", lambda r: f"{mean(r, 'seconds'):.1f} s")
    line("Answers with a chart", lambda r: str(sum(bool(q["output"].get("chart")) for q in r)))
    line("Model", lambda r: ", ".join(sorted({q["pinned"] for q in r})))
    line("Answered by a fallback model", lambda r: str(sum(map(is_fallback, r))))
    return lines


def failures(rows: list[dict]) -> list[str]:
    bad = [r for r in rows if not r["passed"]]
    if not bad:
        return ["No failures."]
    lines = []
    for kind, n in Counter(r["type"] for r in bad).most_common():
        lines.append(f"**{kind}** ({n})")
        for r in (r for r in bad if r["type"] == kind):
            reason = " ".join(r["reason"].split()).replace("|", "/")
            lines.append(f"- {r['id']} \"{r['question']}\": {reason}")
        lines.append("")
    return lines


def details(rows: list[dict]) -> list[str]:
    lines = ["| id | question | result | tries | tokens | time | model |", "|---|---|---|---|---|---|---|"]
    for r in rows:
        model = ", ".join(m.split("/")[-1] for m in r["models"])
        lines.append(f"| {r['id']} | {r['question']} | {'pass' if r['passed'] else 'FAIL: ' + r['type']} | "
                     f"{r['attempts']} | {r['tokens']:,} | {r['seconds']:.1f} s | {model}"
                     f"{' (FALLBACK)' if is_fallback(r) else ''} |")
    return lines


def report(files: dict[str, Path], title: str) -> str:
    runs = {name: graded(f) for name, f in files.items()}
    lines = [f"# {title}", "", *summary(runs), ""]
    if len(runs) == 2:
        old, new = ({r["id"]: r["passed"] for r in rows} for rows in runs.values())
        common = [i for i in old if i in new]
        lines += [f"Fixed: {', '.join(i for i in common if new[i] and not old[i]) or 'none'}. "
                  f"Newly broken: {', '.join(i for i in common if old[i] and not new[i]) or 'none'}.", ""]
    for name, rows in runs.items():
        lines += [f"## Failures: {name}", "", *failures(rows), ""]
    last = list(runs)[-1]
    lines += [f"## All questions: {last}", "", *details(runs[last]), ""]
    return "\n".join(lines)
