"use client";

import { CircleAlert, Hourglass } from "lucide-react";
import type { ReactNode } from "react";
import { clock, minutes } from "@/lib/format";
import type { ErrorKind } from "@/lib/types";
import { useNow } from "@/lib/useNow";

export type Problem = { kind: ErrorKind; message: string; until?: number };

const TEXT: Record<ErrorKind, { title: string; next: string }> = {
  limit: { title: "Groq's free daily limit is used up", next: "Your chat is saved. Earlier answers, tables and charts still work." },
  key: { title: "The Groq key was not accepted", next: "After changing .env, start DataMate again." },
  model: { title: "No usable reply this time", next: "Try again, or word the question a little differently." },
  sandbox: { title: "The sandbox can't start", next: "DataMate never runs code without it." },
  database: { title: "The database is not reachable", next: "Your question was not saved. Try again when the connection is back." },
  server: { title: "Something went wrong", next: "Try again. If it happens again, the terminal shows the reason." },
  offline: { title: "DataMate's server is not answering", next: "Start it with: bash scripts/start.sh" },
  file: { title: "This file can't be used", next: "Use a .csv or .xlsx file up to 50 MB. Excel can save .xls and .xlsm files as .xlsx." },
  request: { title: "That did not work", next: "Try again in a moment." },
};

function Countdown({ until }: { until: number }) {
  const left = Math.max(0, until - useNow()) / 1000;
  if (!left) return <p className="font-medium">You can try again now.</p>;
  if (left > 5400) return <p>Ready again at about {clock(new Date(until))}.</p>;
  return <p>Ready again at about {clock(new Date(until))}, in <span className="font-medium tabular-nums">{minutes(left)}</span>.</p>;
}

export function Notice({ problem, children, testid = "error" }: { problem: Problem; children?: ReactNode; testid?: string }) {
  const { title, next } = TEXT[problem.kind];
  const calm = problem.kind === "limit";
  const Icon = calm ? Hourglass : CircleAlert;
  return (
    <div role="alert" data-testid={testid} className={`animate-in flex gap-3 rounded-lg p-4 text-sm ${calm ? "bg-warn-soft" : "bg-danger-soft"}`}>
      <Icon size={18} aria-hidden className={`mt-0.5 shrink-0 ${calm ? "" : "text-danger"}`} />
      <div className="min-w-0 space-y-2">
        <p className="font-semibold">{title}</p>
        {problem.until ? <Countdown until={problem.until} /> : <p className="break-words">{problem.message}</p>}
        <p>{next}</p>
        {children && <div className="flex flex-wrap gap-2 pt-1">{children}</div>}
      </div>
    </div>
  );
}

