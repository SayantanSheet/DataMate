export type Column = { name: string; type: string; unique: number; missing: number };
export type Example = { lang: string; text: string };
export type Profile = {
  rows: number;
  duplicate_rows: number;
  notes: string[];
  ambiguous_dates: string[];
  encoding: string | null;
  columns: Column[];
  examples: Example[];
};
export type Cell = string | number | boolean | null | object;
export type Table = {
  title: string;
  columns: string[];
  rows: Cell[][];
  shown: string[][];
  numeric: boolean[];
  total_rows: number;
};
export type Figure = { data: object[]; layout: Record<string, unknown> };
export type Turn = {
  id: string;
  topic: number;
  question: string;
  understood: string;
  filters: string[];
  carried: string[];
  data_notes: string[];
  outcome: string;
  answer: string;
  replaced: boolean;
  tables: Table[];
  figure: Figure | null;
  language: string;
  attempts: { code: string; status: string; error: string }[];
  tokens: number;
  calls: number;
  cached: number;
  models: string[];
  seconds: number;
};
export type SessionInfo = { id: string; title: string; file: string; updated_at: string; asked: boolean };
export type Session = SessionInfo & {
  size: number;
  sheets: string[];
  sheet: string | null;
  topic: number;
  topic_sheets: (string | null)[];
  profile: Profile | null;
  turns: Turn[];
  running: string | null;
};
export type Stage = "profiling" | "writing" | "running" | "checking" | "answer";
export type AskEvent =
  | { type: "stage"; stage: Stage; try: number }
  | { type: "wait"; seconds: number }
  | { type: "note"; message: string }
  | { type: "answer"; turn: Turn; title: string }
  | { type: "error"; kind: ErrorKind; message: string; retry_after?: number };
export type ErrorKind = "limit" | "key" | "model" | "sandbox" | "database" | "server" | "offline" | "file" | "request";
