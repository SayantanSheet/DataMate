"use client";

import { Check } from "lucide-react";
import { minutes } from "@/lib/format";
import type { Stage } from "@/lib/types";
import { useNow } from "@/lib/useNow";

const STEPS: { id: Stage; label: string }[] = [
  { id: "profiling", label: "Profiling" },
  { id: "writing", label: "Writing code" },
  { id: "running", label: "Running in sandbox" },
  { id: "checking", label: "Checking" },
  { id: "answer", label: "Answer" },
];

export type Live = { stage: Stage; try: number; wait: { until: number; seconds: number } | null };

export function Progress({ live, started }: { live: Live | null; started: number }) {
  const time = useNow();
  const now = live ? STEPS.findIndex((s) => s.id === live.stage) : 0;
  const left = live?.wait ? Math.max(0, Math.ceil((live.wait.until - time) / 1000)) : 0;
  return (
    <div className="animate-in space-y-4 rounded-lg border border-line bg-raised p-4 md:p-5" data-testid="progress">
      <div className="flex items-start gap-4">
        <ol className="flex min-w-0 flex-1 flex-col gap-2.5 text-sm sm:flex-row sm:flex-wrap sm:gap-x-6">
          {STEPS.map((s, i) => (
            <li key={s.id} aria-current={i === now ? "step" : undefined} className={`flex items-center gap-2 ${i === now ? "font-medium" : i < now ? "" : "text-soft"}`}>
              <span aria-hidden className="flex size-4 items-center justify-center">
                {i < now ? <Check size={15} className="text-accent" />
                  : <span className={`size-2 rounded-full ${i === now ? "animate-breathe bg-accent" : "border border-edge"}`} />}
              </span>
              {s.label}
            </li>
          ))}
        </ol>
        <span className="text-sm text-soft tabular-nums" aria-hidden data-testid="elapsed">{minutes(Math.max(0, time - started) / 1000)}</span>
      </div>
      <p role="status" className="sr-only">{STEPS[now].label}</p>
      {live && live.try > 1 && <p className="text-sm text-soft">The code did not work yet, so it is being corrected. Try {live.try} of 3.</p>}
      {live?.wait && left > 0 && (
        <div className="animate-in space-y-2 rounded-md bg-panel p-3 text-sm" data-testid="wait">
          <p>Short pause for Groq&apos;s limit per minute. Continues by itself in <span className="font-medium tabular-nums">{minutes(left)}</span>.</p>
          <div className="h-1 overflow-hidden rounded-full bg-line" aria-hidden>
            <div className="h-full bg-accent transition-[width] duration-500 ease-linear" style={{ width: `${100 - (left / live.wait.seconds) * 100}%` }} />
          </div>
        </div>
      )}
    </div>
  );
}
