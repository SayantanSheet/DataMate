"use client";

import { Fragment, useCallback, useEffect, useRef, useState } from "react";
import { Answer, QuestionBubble } from "@/components/Answer";
import { FileCard } from "@/components/FileCard";
import { type Live, Progress } from "@/components/Progress";
import { Sidebar } from "@/components/Sidebar";
import { Upload } from "@/components/Upload";
import * as api from "@/lib/api";
import type { Session, SessionInfo } from "@/lib/types";

type Pending = { sid: string; question: string; live: Live | null; note: string; error: string };

const message = (e: unknown) => (e instanceof Error ? e.message : "Something went wrong.");
const idInUrl = () => window.location.hash.slice(1);

export default function Page() {
  const [sessions, setSessions] = useState<SessionInfo[]>([]);
  const [current, setCurrent] = useState<Session | null>(null);
  const [pending, setPending] = useState<Pending | null>(null);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [forgets, setForgets] = useState(false);
  const wanted = useRef("");                       // the chat the user looks at now
  const end = useRef<HTMLDivElement>(null);
  const field = useRef<HTMLTextAreaElement>(null);

  const refresh = useCallback(async () => setSessions(await api.listSessions()), []);

  const show = useCallback((s: Session | null) => {
    wanted.current = s?.id ?? "";
    setCurrent(s);
    window.history.replaceState(null, "", s ? `#${s.id}` : window.location.pathname);
  }, []);

  const open = useCallback(async (id: string) => {
    setError("");
    wanted.current = id;
    try {
      const s = await api.getSession(id);
      if (wanted.current === id) show(s);
    } catch (e) {
      if (wanted.current === id) { show(null); setError(message(e)); }
    }
  }, [show]);

  useEffect(() => {
    void (async () => {
      try {
        setForgets((await api.health()).storage !== "mongodb");
        await refresh();
        if (idInUrl()) await open(idInUrl());
      } catch (e) {
        setError(message(e));
      }
    })();
  }, [open, refresh]);

  // a question that was running when the page was reloaded: look again until it is answered
  const elsewhere = current?.running && pending?.sid !== current.id ? current.id : null;
  useEffect(() => {
    if (!elsewhere) return;
    const timer = setInterval(() => { if (wanted.current === elsewhere) void open(elsewhere); }, 2000);
    return () => clearInterval(timer);
  }, [elsewhere, open]);

  const count = current?.turns.length ?? 0;
  const asking = pending?.sid === current?.id ? pending : null;
  useEffect(() => { end.current?.scrollIntoView({ block: "end" }); }, [count, asking?.question, asking?.error, current?.id]);

  async function change(action: () => Promise<Session>) {
    setBusy(true);
    setError("");
    try {
      show(await action());
      await refresh();
    } catch (e) {
      setError(message(e));
    } finally {
      setBusy(false);
    }
  }

  async function send(question: string) {
    const q = question.trim();
    if (!q || !current?.profile || answering) return;
    const sid = current.id;
    const update = (p: Partial<Pending>) => setPending((old) => (old ? { ...old, ...p } : old));
    setText("");
    setError("");
    setPending({ sid, question: q, live: null, note: "", error: "" });
    try {
      let done = false;
      for await (const e of api.ask(sid, q)) {
        if (e.type === "stage") update({ live: { stage: e.stage, try: e.try, wait: 0 } });
        else if (e.type === "wait") setPending((p) => p && { ...p, live: { ...(p.live ?? { stage: "writing", try: 1 }), wait: e.seconds } });
        else if (e.type === "note") update({ note: e.message });
        else if (e.type === "error") { done = true; update({ error: e.message, live: null }); }
        else {
          done = true;
          setCurrent((c) => (c?.id === sid ? { ...c, title: e.title, running: null, turns: [...c.turns.filter((t) => t.id !== e.turn.id), e.turn] } : c));
          setPending(null);
        }
      }
      if (!done) throw new Error("The connection was lost. The answer may still arrive: reload the page in a moment.");
      await refresh();
    } catch (e) {
      update({ error: message(e), live: null });
    }
    field.current?.focus();
  }

  async function remove(id: string) {
    setError("");
    try {
      await api.deleteSession(id);
      if (wanted.current === id) show(null);
      if (pending?.sid === id) setPending(null);
      await refresh();
    } catch (e) {
      setError(message(e));
    }
  }

  const answering = Boolean((pending && !pending.error) || current?.running);
  const locked = busy || answering;
  const turns = current?.turns ?? [];
  const lastTopic = turns.at(-1)?.topic ?? 0;
  const empty = current?.profile && turns.length === 0 && !asking;
  const divider = (topic: number) => {
    const sheet = current && current.topic_sheets[topic] !== current.topic_sheets[topic - 1] ? current.topic_sheets[topic] : null;
    return (
      <div className="flex items-center gap-3 text-sm text-soft" role="separator" data-testid="topic">
        <span className="h-px flex-1 bg-line" />
        New topic{sheet && `, sheet ${sheet}`}: earlier filters are not used
        <span className="h-px flex-1 bg-line" />
      </div>
    );
  };

  return (
    <div className="flex min-h-dvh flex-col md:h-dvh md:flex-row">
      <Sidebar sessions={sessions} current={current?.id ?? null} onOpen={(id) => void open(id)} onDelete={(id) => void remove(id)}
        onNew={() => { setError(""); show(null); }} />
      <main className="flex min-w-0 flex-1 flex-col">
        <div className="flex-1 overflow-y-auto">
          <div className="mx-auto w-full max-w-4xl space-y-8 p-4 md:p-8">
            {forgets && (
              <p role="alert" className="rounded-lg bg-amber-50 p-3 text-sm">
                MongoDB is not connected. Chats and uploaded files are deleted when the server stops.
              </p>
            )}
            {!current && <Upload busy={busy} onFile={(f) => void change(() => api.upload(f))} />}
            {current && <FileCard key={`${current.id}-${current.topic}`} session={current} busy={locked} onSource={(s) => void change(() => api.setSource(current.id, s))} />}
            {empty && current.profile && (
              <div className="space-y-2" data-testid="examples">
                <p className="text-sm text-soft">Try one of these:</p>
                {current.profile.examples.map((e) => (
                  <button key={e.lang} type="button" lang={e.lang} disabled={locked} onClick={() => void send(e.text)}
                    className="block w-full rounded-lg border border-line px-4 py-3 text-left hover:border-brand hover:bg-brand-soft disabled:opacity-50">
                    {e.text}
                  </button>
                ))}
              </div>
            )}
            {turns.map((t, i) => (
              <Fragment key={t.id}>
                {i > 0 && t.topic !== turns[i - 1].topic && divider(t.topic)}
                <Answer turn={t} />
              </Fragment>
            ))}
            {current && turns.length > 0 && current.topic > lastTopic && divider(current.topic)}
            {asking && (
              <div className="space-y-4">
                <QuestionBubble text={asking.question} />
                {asking.note && <p className="text-sm text-soft">{asking.note}</p>}
                {asking.error ? (
                  <div role="alert" className="space-y-3 rounded-lg border border-red-200 bg-red-50 p-3" data-testid="error">
                    <p>{asking.error}</p>
                    <button type="button" onClick={() => void send(asking.question)} className="rounded border border-line bg-white px-3 py-1 text-sm hover:border-brand">
                      Try again
                    </button>
                  </div>
                ) : (
                  <Progress live={asking.live} />
                )}
              </div>
            )}
            {!asking && current?.running && (
              <div className="space-y-4">
                <QuestionBubble text={current.running} />
                <p role="status" className="text-sm text-soft">Still working on this question…</p>
              </div>
            )}
            {error && <p role="alert" className="rounded-lg border border-red-200 bg-red-50 p-3" data-testid="page-error">{error}</p>}
            <div ref={end} />
          </div>
        </div>
        {pending && !pending.error && current && pending.sid !== current.id && (
          <p className="border-t border-line px-4 py-2 text-center text-sm text-soft">Another chat is being answered. You can ask here when it is done.</p>
        )}
        {current?.profile && (
          <form className="border-t border-line bg-white p-3 md:px-8" onSubmit={(e) => { e.preventDefault(); void send(text); }}>
            <div className="mx-auto flex max-w-4xl items-end gap-2">
              <button type="button" disabled={locked || turns.length === 0 || current.topic > lastTopic}
                title="Start fresh: the next question does not use earlier filters"
                onClick={() => void change(() => api.newTopic(current.id))}
                className="shrink-0 rounded-lg border border-line px-3 py-2 hover:border-brand disabled:opacity-50">
                New topic
              </button>
              <textarea ref={field} rows={1} maxLength={1000} value={text} aria-label="Your question"
                placeholder="Ask in English, हिन्दी or বাংলা"
                onChange={(e) => setText(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); void send(text); }
                }}
                className="field-sizing-content max-h-40 min-h-10 min-w-0 flex-1 resize-none rounded-lg border border-line px-3 py-2" />
              <button type="submit" disabled={locked || !text.trim()} className="shrink-0 rounded-lg bg-brand px-4 py-2 text-white hover:opacity-90 disabled:opacity-50">
                Ask
              </button>
            </div>
          </form>
        )}
      </main>
    </div>
  );
}
