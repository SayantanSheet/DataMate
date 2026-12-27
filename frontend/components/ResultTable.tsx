"use client";

import { Download } from "lucide-react";
import { useState } from "react";
import { csvBlob, saveFile } from "@/lib/csv";
import { count, plural } from "@/lib/format";
import type { Table } from "@/lib/types";
import { Button } from "./ui";

export function ResultTable({ table, name, full }: { table: Table; name: string; full: () => Promise<Blob> }) {
  const side = (j: number) => (table.numeric[j] ? "text-right" : "text-left");
  const cut = table.total_rows > table.rows.length;
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");
  const download = async () => {
    setProblem("");
    setBusy(true);
    try {
      // a table that is complete on the page needs no second run
      saveFile(name, cut ? await full() : csvBlob(table.columns, table.rows));
    } catch (e) {
      setProblem(e instanceof Error ? e.message : "The file could not be made. Please try again.");
    } finally {
      setBusy(false);
    }
  };
  return (
    <figure className="space-y-2">
      {table.title && <figcaption className="text-sm font-medium">{table.title}</figcaption>}
      <div className="max-h-96 overflow-auto rounded-md border border-line" tabIndex={0} role="region" aria-label={table.title || "Result table"}>
        <table className="w-full border-separate border-spacing-0 text-sm">
          <thead>
            <tr>
              {table.columns.map((c, j) => (
                <th key={j} scope="col" className={`sticky top-0 border-b border-line bg-panel px-3 py-2 font-medium ${side(j)}`}>{c}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {table.shown.map((r, i) => (
              <tr key={i} className="hover:bg-panel">
                {r.map((v, j) => (
                  <td key={j} className={`px-3 py-1.5 ${i ? "border-t border-line" : ""} ${side(j)} ${table.numeric[j] ? "whitespace-nowrap tabular-nums" : "max-w-md break-words"}`}>{v}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="flex flex-wrap items-center justify-between gap-2 text-sm text-soft">
        <span>{cut ? `Showing ${table.rows.length} of ${count(table.total_rows)} rows. The CSV has all of them.` : plural(table.rows.length, "row")}</span>
        <Button look="quiet" disabled={busy} onClick={() => void download()}><Download size={15} aria-hidden /> {busy ? "Preparing…" : "Download CSV"}</Button>
      </div>
      {problem && <p role="alert" className="text-sm text-danger">{problem}</p>}
    </figure>
  );
}
