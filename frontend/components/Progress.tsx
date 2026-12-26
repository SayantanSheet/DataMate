"use client";

import type { Stage } from "@/lib/types";

const STEPS: { id: Stage; label: string }[] = [
  { id: "profiling", label: "Profiling" },
  { id: "writing", label: "Writing code" },
  { id: "running", label: "Running" },
  { id: "checking", label: "Checking" },
  { id: "answer", label: "Answer" },
];

export type Live = { stage: Stage; try: number; wait: number };

export function Progress({ live }: { live: Live | null }) {
  const now = live ? STEPS.findIndex((s) => s.id === live.stage) : 0;
  return (
    <div role="status" className="space-y-2" data-testid="progress">
      <ol className="flex flex-wrap gap-x-5 gap-y-1 text-sm">
        {STEPS.map((s, i) => (
          <li key={s.id} aria-current={i === now ? "step" : undefined}
            className={`flex items-center gap-1.5 ${i === now ? "font-medium text-ink" : i < now ? "text-ink" : "text-soft"}`}>
            <span aria-hidden className={`size-2 rounded-full ${i === now ? "animate-pulse bg-brand" : i < now ? "bg-brand" : "bg-line"}`} />
            {s.label}
          </li>
        ))}
      </ol>
      {live && live.try > 1 && <p className="text-sm text-soft">The code did not work yet. Try {live.try} of 3.</p>}
      {live && live.wait > 0 && (
        <p className="text-sm text-soft">Waiting about {live.wait} seconds for Groq&apos;s limit per minute.</p>
      )}
    </div>
  );
}
