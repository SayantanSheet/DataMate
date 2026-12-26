"use client";

import { useState } from "react";
import { downloadCsv } from "@/lib/csv";
import type { Table } from "@/lib/types";

const FIRST = 10;

export function ResultTable({ table, name }: { table: Table; name: string }) {
  const [all, setAll] = useState(false);
  const rows = all ? table.shown : table.shown.slice(0, FIRST);
  const cut = table.total_rows > table.rows.length;
  return (
    <figure className="space-y-2">
      {table.title && <figcaption className="text-sm font-medium">{table.title}</figcaption>}
      <div className="max-h-96 overflow-auto rounded-lg border border-line">
        <table className="w-full text-sm">
          <thead className="sticky top-0 bg-panel">
            <tr>
              {table.columns.map((c, j) => (
                <th key={j} scope="col" className={`px-3 py-2 font-medium ${table.numeric[j] ? "text-right" : "text-left"}`}>
                  {c}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((r, i) => (
              <tr key={i} className="border-t border-line">
                {r.map((v, j) => (
                  <td key={j} className={`px-3 py-1.5 ${table.numeric[j] ? "text-right whitespace-nowrap tabular-nums" : "max-w-md break-words"}`}>
                    {v}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-sm text-soft">
        <button type="button" className="text-brand hover:underline" onClick={() => downloadCsv(name, table.columns, table.rows)}>
          Download CSV
        </button>
        {table.rows.length > FIRST && (
          <button type="button" className="text-brand hover:underline" onClick={() => setAll(!all)}>
            {all ? "Show fewer rows" : `Show all ${table.rows.length} rows`}
          </button>
        )}
        {cut && (
          <span>
            The first {table.rows.length} of {table.total_rows.toLocaleString("en-US")} rows; the CSV has the same rows.
          </span>
        )}
      </div>
    </figure>
  );
}
