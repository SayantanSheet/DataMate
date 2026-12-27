import { readEvents } from "./sse.ts";
import { API } from "./site.ts";
import type { AskEvent, Session, SessionInfo } from "./types.ts";

export const MAX_UPLOAD = 50 * 1024 * 1024;

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

async function call(path: string, init?: RequestInit): Promise<Response> {
  let r: Response;
  try {
    r = await fetch(API + path, { cache: "no-store", ...init });
  } catch {
    throw new ApiError("DataMate's server does not answer. Check that scripts/start.sh is still running.", 0);
  }
  if (r.ok) return r;
  const body = (await r.json().catch(() => null)) as { detail?: unknown } | null;
  throw new ApiError(typeof body?.detail === "string" ? body.detail : "Something went wrong. Please try again.", r.status);
}

const json = (body: unknown): RequestInit => ({
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

export const health = async () => (await (await call("/api/health")).json()) as { storage: string };
export const listSessions = async () => (await (await call("/api/sessions")).json()) as SessionInfo[];
export const getSession = async (id: string) => (await (await call(`/api/sessions/${id}`)).json()) as Session;
export const deleteSession = async (id: string) => void (await call(`/api/sessions/${id}`, { method: "DELETE" }));
export const newTopic = async (id: string) => (await (await call(`/api/sessions/${id}/topic`, json({}))).json()) as Session;
export const setSource = async (id: string, source: { sheet?: string; date_order?: Record<string, string> }) =>
  (await (await call(`/api/sessions/${id}/source`, json(source))).json()) as Session;

export const sample = async () => (await (await call("/api/sample", { method: "POST" })).json()) as Session;
/** A fresh chat with the same file. */
export const again = async (id: string) => (await (await call(`/api/sessions/${id}/again`, { method: "POST" })).json()) as Session;

/** A whole result table as CSV, made by the server. */
export const fullCsv = async (id: string, question: string, table: number) =>
  (await call(`/api/sessions/${id}/questions/${question}/csv?table=${table}`)).blob();

export async function upload(file: File): Promise<Session> {
  if (file.size > MAX_UPLOAD) throw new ApiError("The file is larger than 50 MB.", 413);
  const r = await call(`/api/uploads?name=${encodeURIComponent(file.name)}`, {
    method: "POST",
    headers: { "Content-Type": "application/octet-stream" },
    body: file,
  });
  return (await r.json()) as Session;
}

export async function* ask(id: string, question: string): AsyncGenerator<AskEvent> {
  const r = await call(`/api/sessions/${id}/ask`, json({ question }));
  if (!r.body) throw new ApiError("The server sent no answer.", 0);
  for await (const event of readEvents(r.body)) yield event as AskEvent;
}
