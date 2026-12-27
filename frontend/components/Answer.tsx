"use client";

import { ChartColumn, CircleHelp, Code2, Table2 } from "lucide-react";
import { type KeyboardEvent, type Ref, useId, useState } from "react";
import { answerParts, plainSpaces } from "@/lib/answer";
import { fullCsv } from "@/lib/api";
import { plural } from "@/lib/format";
import type { Turn } from "@/lib/types";
import { Chart } from "./Chart";
import { Code } from "./Code";
import { ResultTable } from "./ResultTable";

const NEXT_STEP: Record<string, string> = {
  clarify: "Add the missing detail, for example the column or the period you mean, and ask again.",
  cannot_answer: "Click the file name at the top to see which columns there are, or change the file.",
  failed: "Try a simpler question, one step at a time, or name the exact columns. The Code tab shows what was tried.",
  file_error: "Use Change file to upload it again.",
};
const ICONS = { Table: Table2, Chart: ChartColumn, Code: Code2 };
type Tab = keyof typeof ICONS;

export function Question({ text }: { text: string }) {
  return (
    <div className="flex justify-end">
      <p className="max-w-[85%] rounded-lg bg-panel px-4 py-2.5 break-words whitespace-pre-wrap" data-testid="question">{text}</p>
    </div>
  );
}

function Results({ turn, session, file }: { turn: Turn; session: string; file: string }) {
  const id = useId();
  const tabs: Tab[] = [];
  if (turn.tables.length) tabs.push("Table");
  if (turn.figure) tabs.push("Chart");
  if (turn.attempts.length) tabs.push("Code");
  const [open, setOpen] = useState<Tab>(turn.figure ? "Chart" : tabs[0]);
  if (!tabs.length) return null;
  const move = (e: KeyboardEvent<HTMLDivElement>) => {
    const step = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
    if (!step) return;
    e.preventDefault();
    const next = tabs[(tabs.indexOf(open) + step + tabs.length) % tabs.length];
    setOpen(next);
    document.getElementById(`${id}-${next}`)?.focus();
  };
  const name = `${file.replace(/\.\w+$/, "")}-${turn.id.slice(0, 6)}`;
  return (
    <div className="space-y-4">
      <div role="tablist" aria-label="Result" onKeyDown={move} className="flex gap-1 border-b border-line">
        {tabs.map((t) => {
          const Icon = ICONS[t];
          return (
            <button key={t} type="button" role="tab" id={`${id}-${t}`} aria-selected={t === open} aria-controls={`${id}-panel`} tabIndex={t === open ? 0 : -1}
              onClick={() => setOpen(t)}
              className={`-mb-px flex h-10 items-center gap-2 border-b-2 px-3 text-sm font-medium transition-colors pointer-coarse:h-11 ${t === open ? "border-accent" : "border-transparent text-soft hover:text-ink"}`}>
              <Icon size={15} aria-hidden /> {t}
            </button>
          );
        })}
      </div>
      <div role="tabpanel" id={`${id}-panel`} aria-labelledby={`${id}-${open}`} className="space-y-4">
        {open === "Table" && turn.tables.map((t, i) => <ResultTable key={i} table={t} name={`${name}${i ? `-${i + 1}` : ""}.csv`} full={() => fullCsv(session, turn.id, i)} />)}
        {open === "Chart" && turn.figure && <Chart figure={turn.figure} />}
        {open === "Code" && <Code attempts={turn.attempts} />}
      </div>
    </div>
  );
}

/** Everything from the model or the file is a React text node here, never HTML. */
export function Answer({ turn, session, file, ref }: { turn: Turn; session: string; file: string; ref?: Ref<HTMLElement> }) {
  const same = turn.understood.trim() === turn.question.trim();
  const answered = turn.outcome === "answered";
  const allCached = turn.cached > 0 && turn.calls === 0;
  const parts = answerParts(plainSpaces(turn.answer), answered ? turn.tables : [], turn.question);
  return (
    <article ref={ref} className="scroll-mt-4 space-y-4" data-testid="turn">
      <Question text={turn.question} />
      <div className="animate-in space-y-4 rounded-lg border border-line bg-raised p-4 md:p-6" data-testid="card">
        <div className="flex gap-3">
          {!answered && <CircleHelp size={20} aria-hidden className="mt-1 shrink-0 text-accent" />}
          <div className="min-w-0 space-y-2">
            <p lang={turn.language} className="text-lg leading-relaxed break-words whitespace-pre-line" data-testid="answer">
              {parts.map((p, i) => p.kind === "text" ? p.text
                : p.kind === "key" ? <mark key={i} className="rounded bg-mark box-decoration-clone px-1 py-0.5 font-semibold text-ink" data-testid="key">{p.text}</mark>
                : <strong key={i} className="font-semibold">{p.text}</strong>)}
            </p>
            {!answered && NEXT_STEP[turn.outcome] && <p className="text-sm text-soft" data-testid="next-step">{NEXT_STEP[turn.outcome]}</p>}
            {turn.replaced && <p className="text-sm text-soft">The written answer did not pass the number check, so only the computed result is shown.</p>}
          </div>
        </div>
        {answered && (
          <div className="space-y-2 text-sm text-soft">
            <p data-testid="understood" className="break-words">Understood as: <span lang={same ? undefined : turn.language}>{same ? "exactly as you asked" : turn.understood}</span></p>
            <div className="flex flex-wrap items-center gap-1.5" data-testid="filters">
              <span>Filters used:</span>
              {turn.filters.length === 0 && <span>none</span>}
              {turn.filters.map((f) => (
                <span key={f} className="rounded border border-line px-2 py-0.5 text-ink">
                  {f}{turn.carried.includes(f) && <span className="text-soft"> · kept from before</span>}
                </span>
              ))}
            </div>
            {turn.data_notes.map((n) => (
              <p key={n} lang={turn.language} className="break-words" data-testid="data-note"><span lang="en" className="font-medium text-ink">Data note:</span> {n}</p>
            ))}
          </div>
        )}
        <Results turn={turn} session={session} file={file} />
        <p className="border-t border-line pt-3 text-[0.8125rem] text-soft tabular-nums" data-testid="usage">
          {turn.attempts.length > 0 && `${plural(turn.attempts.length, "try", "tries")} · `}
          {allCached ? "answered from cache" : plural(turn.tokens, "token")} · {turn.seconds.toFixed(1)} s
          {turn.models.length > 0 && ` · ${turn.models.join(", ")}`}
          {turn.cached > 0 && !allCached && ` · ${turn.cached} of ${plural(turn.cached + turn.calls, "reply", "replies")} from the cache`}
        </p>
      </div>
    </article>
  );
}
