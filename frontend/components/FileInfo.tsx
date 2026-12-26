"use client";

import { useState } from "react";
import { count, fileSize, plural } from "@/lib/format";
import type { Session } from "@/lib/types";
import { Button, Dialog } from "./ui";

const TYPES: Record<string, string> = { text: "Text", number: "Number", integer: "Whole number", date: "Date" };
type Source = { sheet?: string; date_order?: Record<string, string> };
type Props = { session: Session; busy: boolean; onSource: (s: Source) => void };

function Sheets({ session, busy, onSource }: Props) {
  return (
    <div className="flex flex-wrap gap-2" role="group" aria-label="Sheets" data-testid="sheets">
      {session.sheets.map((s) => (
        <Button key={s} disabled={busy} aria-pressed={s === session.sheet} onClick={() => { if (s !== session.sheet) onSource({ sheet: s }); }}
          className={s === session.sheet ? "border-accent bg-mark" : ""}>
          <span className="max-w-60 truncate">{s}</span>
        </Button>
      ))}
    </div>
  );
}

/** What DataMate needs to know before it can read the file: the sheet, or how the dates are written. */
export function FileSetup({ session, busy, onSource }: Props) {
  const p = session.profile;
  const [order, setOrder] = useState<Record<string, string>>({});
  if (!p) {
    return (
      <section className="space-y-4 md:pt-8">
        <h1 className="text-2xl font-semibold tracking-tight">Which sheet do you want to ask about?</h1>
        <p className="text-soft"><span className="break-all">{session.file}</span> has {session.sheets.length} sheets. You can switch later.</p>
        <Sheets session={session} busy={busy} onSource={onSource} />
        {busy && <p role="status" className="text-sm text-soft">Reading the sheet…</p>}
      </section>
    );
  }
  if (!p.ambiguous_dates.length) return null;
  return (
    <section className="space-y-3 rounded-lg bg-warn-soft p-4 text-sm">
      <h2 className="font-medium">How are the dates written?</h2>
      <p>These dates fit both day-first and month-first. They are read as text until you choose.</p>
      {p.ambiguous_dates.map((c) => (
        <label key={c} className="flex flex-wrap items-center gap-2">
          <span className="font-medium">{c}</span>
          <select className="h-9 rounded-md border border-edge bg-raised px-2" value={order[c] ?? ""} onChange={(e) => setOrder({ ...order, [c]: e.target.value })}>
            <option value="">Keep as text</option>
            <option value="day_first">Day first (31/12/2024)</option>
            <option value="month_first">Month first (12/31/2024)</option>
          </select>
        </label>
      ))}
      <Button disabled={busy || !Object.values(order).some(Boolean)}
        onClick={() => onSource({ date_order: Object.fromEntries(Object.entries(order).filter(([, v]) => v)) })}>
        Use these dates
      </Button>
    </section>
  );
}

export function FileDetails({ session, busy, onSource, onClose }: Props & { onClose: () => void }) {
  const p = session.profile;
  if (!p) return null;
  const notes = [...(p.duplicate_rows ? [`${plural(p.duplicate_rows, "duplicate row")}, kept`] : []), ...p.notes];
  return (
    <Dialog title="File details" onClose={onClose}>
      <div className="space-y-5 text-sm">
        <p className="break-words"><span className="font-medium">{session.file}</span>
          <span className="text-soft"> · {plural(p.rows, "row")} · {plural(p.columns.length, "column")} · {fileSize(session.size)}</span></p>
        {session.sheets.length > 1 && (
          <div className="space-y-2">
            <p>Sheet. Switching starts a new topic.</p>
            <Sheets session={session} busy={busy} onSource={(s) => { onClose(); onSource(s); }} />
          </div>
        )}
        {notes.length > 0 && (
          <div className="space-y-1.5">
            <h3 className="font-medium">How the file was read</h3>
            <ul className="list-disc space-y-1 pl-5 text-soft">{notes.map((n, i) => <li key={i} className="break-words">{n}</li>)}</ul>
          </div>
        )}
        <table className="w-full">
          <thead><tr className="border-b border-line text-left text-soft">
            <th scope="col" className="py-2 font-medium">Column</th><th scope="col" className="py-2 font-medium">Type</th><th scope="col" className="py-2 text-right font-medium">Empty</th>
          </tr></thead>
          <tbody>
            {p.columns.map((c) => (
              <tr key={c.name} className="border-b border-line">
                <td className="py-1.5 pr-3 break-words">{c.name}</td>
                <td className="py-1.5 pr-3 text-soft">{TYPES[c.type] ?? c.type}</td>
                <td className="py-1.5 text-right text-soft tabular-nums">{count(c.missing)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Dialog>
  );
}
