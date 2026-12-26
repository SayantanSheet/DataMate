"use client";

import { useState } from "react";
import type { Session } from "@/lib/types";

const size = (n: number) => (n < 1024 * 1024 ? `${Math.max(1, Math.round(n / 1024))} KB` : `${(n / 1024 / 1024).toFixed(1)} MB`);
const TYPES: Record<string, string> = { text: "text", number: "number", integer: "whole number", date: "date" };

type Props = {
  session: Session;
  busy: boolean;
  onSource: (source: { sheet?: string; date_order?: Record<string, string> }) => void;
};

export function FileCard({ session, busy, onSource }: Props) {
  const p = session.profile;
  const [order, setOrder] = useState<Record<string, string>>({});
  return (
    <section className="space-y-3 rounded-xl border border-line p-4" aria-label="File" data-testid="file">
      <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
        <h1 className="font-semibold break-all">{session.file}</h1>
        <p className="text-sm text-soft">
          {p && `${p.rows.toLocaleString("en-US")} rows · ${p.columns.length} columns · `}
          {size(session.size)}
        </p>
      </div>
      {session.sheets.length > 1 && (
        <div className="flex flex-wrap items-center gap-2 text-sm">
          <span>{session.sheet === null ? "This file has several sheets. Choose one:" : "Sheet:"}</span>
          {session.sheets.map((s) => (
            <button key={s} type="button" disabled={busy || s === session.sheet} aria-pressed={s === session.sheet}
              onClick={() => onSource({ sheet: s })}
              className={`rounded-full border px-3 py-1 ${s === session.sheet ? "border-brand bg-brand-soft" : "border-line hover:border-brand disabled:opacity-50"}`}>
              {s}
            </button>
          ))}
        </div>
      )}
      {p && p.ambiguous_dates.length > 0 && (
        <div className="space-y-2 rounded-lg bg-panel p-3 text-sm">
          <p>These dates fit both day-first and month-first, so they are read as text until you choose:</p>
          {p.ambiguous_dates.map((c) => (
            <label key={c} className="flex items-center gap-2">
              {c}
              <select className="rounded border border-line bg-white px-2 py-1" value={order[c] ?? ""}
                onChange={(e) => setOrder({ ...order, [c]: e.target.value })}>
                <option value="">keep as text</option>
                <option value="day_first">day first (31/12/2024)</option>
                <option value="month_first">month first (12/31/2024)</option>
              </select>
            </label>
          ))}
          <button type="button" disabled={busy || !Object.values(order).some(Boolean)}
            className="rounded-lg border border-line bg-white px-3 py-1 hover:border-brand disabled:opacity-50"
            onClick={() => onSource({ date_order: Object.fromEntries(Object.entries(order).filter(([, v]) => v)) })}>
            Use these dates
          </button>
        </div>
      )}
      {p && (
        <details className="text-sm">
          <summary className="cursor-pointer text-brand">Columns and notes</summary>
          <ul className="mt-2 flex flex-wrap gap-1.5">
            {p.columns.map((c) => (
              <li key={c.name} className="rounded border border-line px-2 py-0.5">
                {c.name} <span className="text-soft">{TYPES[c.type] ?? c.type}{c.missing > 0 && `, ${c.missing.toLocaleString("en-US")} empty`}</span>
              </li>
            ))}
          </ul>
          {(p.notes.length > 0 || p.duplicate_rows > 0) && (
            <ul className="mt-3 list-disc space-y-1 pl-5 text-soft">
              {p.duplicate_rows > 0 && <li>{p.duplicate_rows.toLocaleString("en-US")} duplicate rows; they are kept</li>}
              {p.notes.map((n, i) => <li key={i} className="break-words">{n}</li>)}
            </ul>
          )}
        </details>
      )}
    </section>
  );
}
