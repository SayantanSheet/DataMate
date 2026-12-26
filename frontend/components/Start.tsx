"use client";

import { ArrowRight, Upload } from "lucide-react";
import { SAMPLE_QUESTIONS } from "@/lib/site";
import type { Example, Session } from "@/lib/types";
import { count, plural } from "@/lib/format";
import { Footer } from "./Footer";
import { Button } from "./ui";

const NAMES: Record<string, string> = { en: "English", hi: "हिन्दी", bn: "বাংলা" };

function Questions({ list, busy, onAsk }: { list: Example[]; busy: boolean; onAsk: (q: string) => void }) {
  return (
    <ul className="divide-y divide-line border-y border-line" data-testid="examples">
      {list.map((e) => (
        <li key={e.lang}>
          <button type="button" disabled={busy} onClick={() => onAsk(e.text)}
            className="group flex w-full items-center gap-4 px-1 py-3.5 text-left hover:bg-panel disabled:opacity-50">
            <span lang={e.lang} className="w-16 shrink-0 text-sm text-soft">{NAMES[e.lang]}</span>
            <span lang={e.lang} className="min-w-0 flex-1">{e.text}</span>
            <ArrowRight size={16} aria-hidden className="shrink-0 text-soft group-hover:text-accent" />
          </button>
        </li>
      ))}
    </ul>
  );
}

type StartProps = { busy: boolean; over: boolean; onPick: () => void; onSample: () => void; onAsk: (q: string) => void };

/** The empty state: no file yet. */
export function Start({ busy, over, onPick, onSample, onAsk }: StartProps) {
  return (
    <div className="flex min-h-full flex-col">
      <div className="flex-1 space-y-8 py-6 md:py-12">
        <div className="space-y-3">
          <h1 className="text-3xl font-semibold tracking-tight text-balance md:text-4xl">Ask your spreadsheet a question</h1>
          <p className="max-w-[60ch] text-soft">
            DataMate writes the pandas code, runs it in a sandbox and shows you the answer with the table, the chart and the code behind it.
          </p>
        </div>
        <div data-testid="drop"
          className={`flex flex-col items-center gap-4 rounded-lg border border-dashed px-5 py-10 text-center transition-colors md:py-12 ${over ? "border-accent bg-mark" : "border-edge bg-panel"}`}>
          <Upload size={24} aria-hidden className="text-accent" />
          <div>
            <p className="font-medium" role="status">{busy ? "Reading the file…" : over ? "Drop it to start" : "Drop a CSV or Excel file here"}</p>
            <p className="mt-1 text-sm text-soft">.csv or .xlsx, up to 50 MB</p>
          </div>
          <div className="flex flex-wrap justify-center gap-2">
            <Button look="main" disabled={busy} onClick={onPick}>Choose a file</Button>
            <Button disabled={busy} onClick={onSample}>Try sample data</Button>
          </div>
        </div>
        <section className="space-y-3">
          <h2 className="text-sm text-soft">Or ask the sample data, two years of orders from a fictional café chain</h2>
          <Questions list={SAMPLE_QUESTIONS} busy={busy} onAsk={onAsk} />
        </section>
        <p className="max-w-[70ch] text-sm text-soft">
          Your file stays on the computer that runs DataMate. Column names, a few sample rows and small results go to Groq, which hosts the language model.
        </p>
      </div>
      <Footer />
    </div>
  );
}

/** A file is loaded, nothing asked yet. */
export function Ready({ session, busy, onAsk, onDetails }: { session: Session; busy: boolean; onAsk: (q: string) => void; onDetails: () => void }) {
  const p = session.profile;
  if (!p) return null;
  const sample = session.file === "cafe_sales.csv" && p.columns.some((c) => c.name === "Revenue (INR)");
  const notes = p.notes.length + (p.duplicate_rows > 0 ? 1 : 0);
  return (
    <div className="animate-in space-y-8 md:pt-8">
      <div className="space-y-3" data-testid="profile">
        <h1 className="text-2xl font-semibold tracking-tight break-words">{session.file}</h1>
        <p className="text-soft">
          {plural(p.rows, "row")} and {plural(p.columns.length, "column")}{session.sheet && session.sheets.length > 1 && `, sheet ${session.sheet}`}.{" "}
          <button type="button" onClick={onDetails} className="text-accent underline underline-offset-4">
            {notes ? `Columns and ${plural(notes, "note")}` : "See the columns"}
          </button>
        </p>
        <ul className="flex flex-wrap gap-1.5 text-sm">
          {p.columns.slice(0, 12).map((c) => <li key={c.name} className="max-w-full truncate rounded border border-line px-2 py-0.5">{c.name}</li>)}
          {p.columns.length > 12 && <li className="px-1 py-0.5 text-soft">and {count(p.columns.length - 12)} more</li>}
        </ul>
      </div>
      <section className="space-y-3">
        <h2 className="text-sm text-soft">Ask your own question below, or start with one of these</h2>
        <Questions list={sample ? SAMPLE_QUESTIONS : p.examples} busy={busy} onAsk={onAsk} />
      </section>
    </div>
  );
}
