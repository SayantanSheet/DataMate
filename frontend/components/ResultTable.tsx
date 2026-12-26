"use client";

import { Download } from "lucide-react";
import { downloadCsv } from "@/lib/csv";
import { count, plural } from "@/lib/format";
import type { Table } from "@/lib/types";
import { Button } from "./ui";

export function ResultTable({ table, name }: { table: Table; name: string }) {
  const side = (j: number) => (table.numeric[j] ? "text-right" : "text-left");
  const cut = table.total_rows > table.rows.length;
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
        <span>{cut ? `The first ${table.rows.length} of ${count(table.total_rows)} rows, also in the CSV` : plural(table.rows.length, "row")}</span>
        <Button look="quiet" onClick={() => downloadCsv(name, table.columns, table.rows)}><Download size={15} aria-hidden /> Download CSV</Button>
      </div>
    </figure>
  );
}
