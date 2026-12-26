"use client";

import { useRef, useState } from "react";

export function Upload({ busy, onFile }: { busy: boolean; onFile: (f: File) => void }) {
  const input = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);
  const take = (files: FileList | null) => {
    if (files?.[0] && !busy) onFile(files[0]);
    if (input.current) input.current.value = "";
  };
  return (
    <div
      onDragOver={(e) => { e.preventDefault(); setOver(true); }}
      onDragLeave={() => setOver(false)}
      onDrop={(e) => { e.preventDefault(); setOver(false); take(e.dataTransfer.files); }}
      className={`space-y-4 rounded-xl border-2 border-dashed p-10 text-center ${over ? "border-brand bg-brand-soft" : "border-line"}`}
    >
      <h1 className="text-xl font-semibold">Ask questions about your data</h1>
      <p className="text-soft">Drop a CSV or Excel file here (.csv or .xlsx, up to 50 MB). Ask in English, Hindi or Bengali.</p>
      <button type="button" disabled={busy} onClick={() => input.current?.click()}
        className="rounded-lg bg-brand px-4 py-2 text-white hover:opacity-90 disabled:opacity-50">
        {busy ? "Reading the file…" : "Choose a file"}
      </button>
      <input ref={input} type="file" accept=".csv,.xlsx" className="hidden" aria-label="File" onChange={(e) => take(e.target.files)} />
      <p className="text-sm text-soft">
        The file stays on this computer. Column names, a few sample rows and small results are sent to Groq to write the answer.
      </p>
    </div>
  );
}
