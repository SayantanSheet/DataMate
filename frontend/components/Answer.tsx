"use client";

import type { Turn } from "@/lib/types";
import { Chart } from "./Chart";
import { ResultTable } from "./ResultTable";

export function QuestionBubble({ text }: { text: string }) {
  return (
    <div className="flex justify-end">
      <p className="max-w-[85%] rounded-2xl rounded-br-sm bg-brand-soft px-4 py-2 break-words whitespace-pre-wrap">{text}</p>
    </div>
  );
}

/** Everything from the model or the file is a React text node here, never HTML. */
export function Answer({ turn }: { turn: Turn }) {
  const tries = turn.attempts.length;
  const same = turn.understood.trim() === turn.question.trim();
  return (
    <article className="space-y-4" data-testid="turn">
      <QuestionBubble text={turn.question} />
      <div className="space-y-3">
        <div className="space-y-1.5 text-sm text-soft">
          <p data-testid="understood">
            Understood as: <span className={same ? "" : "text-ink"}>{same ? "exactly as you asked" : turn.understood}</span>
          </p>
          <div className="flex flex-wrap items-center gap-1.5" data-testid="filters">
            <span>Filters used:</span>
            {turn.filters.length === 0 && <span>none</span>}
            {turn.filters.map((f) => (
              <span key={f} className="rounded-full border border-line bg-panel px-2.5 py-0.5 text-ink">
                {f}
                {turn.carried.includes(f) && <span className="text-soft"> · kept from before</span>}
              </span>
            ))}
          </div>
        </div>
        <p lang={turn.language} className="text-lg leading-relaxed break-words whitespace-pre-line" data-testid="answer">
          {turn.answer}
        </p>
        {turn.replaced && (
          <p className="text-sm text-soft">The written answer did not pass the checks, so only the computed table is shown.</p>
        )}
        {turn.tables.map((t, i) => (
          <ResultTable key={i} table={t} name={`datamate-${turn.id.slice(0, 8)}${i ? `-${i + 1}` : ""}.csv`} />
        ))}
        {turn.figure && <Chart figure={turn.figure} />}
        <details className="group">
          <summary className="cursor-pointer text-sm text-soft hover:text-ink">
            <span className="text-brand group-open:hidden">Show code</span>
            <span className="hidden text-brand group-open:inline">Hide code</span>
            <span data-testid="usage">
              {" · "}
              {tries} {tries === 1 ? "try" : "tries"} · {turn.tokens.toLocaleString("en-US")} tokens
              {turn.cached > 0 && ` · ${turn.cached} of ${turn.cached + turn.calls} replies from the cache`} ·{" "}
              {turn.seconds.toFixed(1)} s
            </span>
          </summary>
          <div className="mt-2 space-y-3">
            {turn.attempts.map((a, i) => (
              <div key={i}>
                {tries > 1 && (
                  <p className="mb-1 text-sm">
                    Try {i + 1}: {a.status === "ok" ? "worked" : a.status}
                    {a.error && <span className="break-words text-soft"> ({a.error})</span>}
                  </p>
                )}
                <pre className="overflow-x-auto rounded-lg border border-line bg-panel p-3 text-sm"><code>{a.code}</code></pre>
              </div>
            ))}
            {tries === 0 && <p className="text-sm text-soft">No code was run for this question.</p>}
            {turn.models.length > 0 && <p className="text-sm text-soft">Model: {turn.models.join(", ")}</p>}
          </div>
        </details>
      </div>
    </article>
  );
}
