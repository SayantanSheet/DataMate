import type { Cell } from "./types.ts";

/** Text that a spreadsheet would run as a formula gets a leading apostrophe. Numbers are left alone. */
function cellText(value: Cell): string {
  if (value === null || value === undefined) return "";
  if (typeof value === "number") return String(value);
  const text = typeof value === "object" ? JSON.stringify(value) : String(value);
  return /^[=+\-@\t\r]/.test(text) ? `'${text}` : text;
}

export function toCsv(columns: string[], rows: Cell[][]): string {
  const line = (cells: Cell[]) =>
    cells
      .map(cellText)
      .map((t) => (/[",\n\r]/.test(t) ? `"${t.replaceAll('"', '""')}"` : t))
      .join(",");
  // the mark at the start makes Excel read Hindi and Bengali correctly
  return "\ufeff" + [line(columns), ...rows.map(line)].join("\r\n") + "\r\n";
}

export const csvBlob = (columns: string[], rows: Cell[][]) => new Blob([toCsv(columns, rows)], { type: "text/csv;charset=utf-8" });

export function saveFile(name: string, content: Blob): void {
  const url = URL.createObjectURL(content);
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
