"use client";

import { Fragment, useCallback, useEffect, useRef, useState } from "react";
import { Answer, Question } from "@/components/Answer";
import { Composer } from "@/components/Composer";
import { FileDetails, FileSetup } from "@/components/FileInfo";
import { Notice, type Problem } from "@/components/Notice";
import { type Live, Progress } from "@/components/Progress";
import { Sidebar } from "@/components/Sidebar";
import { Ready, Start } from "@/components/Start";
import { TopBar } from "@/components/TopBar";
import { Button, Dialog } from "@/components/ui";
import * as api from "@/lib/api";
import type { Session, SessionInfo } from "@/lib/types";

type Pending = { sid: string; question: string; started: number; live: Live | null; note: string; error: Problem | null };

const problem = (e: unknown, file = false): Problem => ({
  kind: e instanceof api.ApiError && e.status === 0 ? "offline" : file ? "file" : "request",
  message: e instanceof Error ? e.message : "Something went wrong.",
});
const idInUrl = () => window.location.hash.slice(1);

export default function Page() {
  const [sessions, setSessions] = useState<SessionInfo[]>([]);
  const [current, setCurrent] = useState<Session | null>(null);
  const [pending, setPending] = useState<Pending | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<Problem | null>(null);
  const [forgets, setForgets] = useState(false);
  const [over, setOver] = useState(false);
  const [menu, setMenu] = useState(false);
  const [details, setDetails] = useState(false);
  const wanted = useRef("");                       // the chat the user looks at now
  const scroller = useRef<HTMLDivElement>(null);
  const end = useRef<HTMLDivElement>(null);
  const lastTurn = useRef<HTMLElement>(null);
  const seen = useRef({ id: "", count: 0 });
  const picker = useRef<HTMLInputElement>(null);
  const field = useRef<HTMLTextAreaElement>(null);

  const refresh = useCallback(async () => setSessions(await api.listSessions()), []);

  const show = useCallback((s: Session | null) => {
    wanted.current = s?.id ?? "";
    setCurrent(s);
    window.history.replaceState(null, "", s ? `#${s.id}` : window.location.pathname);
  }, []);

  const open = useCallback(async (id: string) => {
    setError(null);
    wanted.current = id;
    try {
      const s = await api.getSession(id);
      if (wanted.current === id) show(s);
    } catch (e) {
      if (wanted.current === id) { show(null); setError(problem(e)); }
    }
  }, [show]);

  useEffect(() => {
    void (async () => {
      try {
        setForgets((await api.health()).storage !== "mongodb");
        await refresh();
        if (idInUrl()) await open(idInUrl());
      } catch (e) {
        setError(problem(e));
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

  const turns = current?.turns ?? [];
  const asking = current && pending?.sid === current.id ? pending : null;
  const answering = Boolean((pending && !pending.error) || current?.running);
  const locked = busy || answering;
  const lastTopic = turns.at(-1)?.topic ?? 0;
  const fresh = turns.length === 0 || (current?.topic ?? 0) > lastTopic;      // the next question has no earlier filters

  // A new answer is shown from its question on; everything else (question, new topic, old chat) at the end.
  const id = current?.id ?? "", count = turns.length;
  useEffect(() => {
    const grew = seen.current.id === id && count === seen.current.count + 1;
    seen.current = { id, count };
    if (grew) lastTurn.current?.scrollIntoView({ block: "start" });
    else if (count || asking) end.current?.scrollIntoView({ block: "end" });
    else scroller.current?.scrollTo({ top: 0 });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id, count, current?.topic, asking?.question, asking?.error, asking?.live?.wait, asking?.live?.try]);

  useEffect(() => {
    document.title = current ? `${current.asked ? current.title : current.file} | DataMate` : "DataMate | Ask your spreadsheet a question";
  }, [current]);

  // ready for the next question; on a phone this would open the keyboard over the answer
  useEffect(() => {
    if (id && !locked && !window.matchMedia("(pointer: coarse)").matches) field.current?.focus({ preventScroll: true });
  }, [id, locked, current?.topic]);

  async function change(action: () => Promise<Session>, file = false): Promise<Session | null> {
    if (busy) return null;
    setBusy(true);
    setError(null);
    try {
      const s = await action();
      show(s);
      await refresh();
      return s;
    } catch (e) {
      setError(problem(e, file));
      return null;
    } finally {
      setBusy(false);
    }
  }

  async function send(question: string, s: Session | null = current) {
    const q = question.trim();
    if (!q || !s?.profile || answering) return;
    const sid = s.id;
    const update = (p: Partial<Pending>) => setPending((old) => (old?.sid === sid ? { ...old, ...p } : old));
    setError(null);
    setPending({ sid, question: q, started: Date.now(), live: null, note: "", error: null });
    try {
      let done = false;
      for await (const e of api.ask(sid, q)) {
        if (e.type === "stage") update({ live: { stage: e.stage, try: e.try, wait: null } });
        else if (e.type === "wait") {
          const wait = { until: Date.now() + e.seconds * 1000, seconds: e.seconds };
          setPending((p) => p && { ...p, live: { ...(p.live ?? { stage: "writing", try: 1 }), wait } });
        } else if (e.type === "note") update({ note: e.message });
        else if (e.type === "error") {
          done = true;
          update({ error: { kind: e.kind, message: e.message, until: e.retry_after ? Date.now() + e.retry_after * 1000 : undefined }, live: null });
        } else {
          done = true;
          setCurrent((c) => (c?.id === sid
            ? { ...c, title: e.title, asked: true, running: null, topic: Math.max(c.topic, e.turn.topic), turns: [...c.turns.filter((t) => t.id !== e.turn.id), e.turn] } : c));
          setPending(null);
        }
      }
      if (!done) throw new Error("The connection was lost. The answer may still arrive: reload the page in a moment.");
    } catch (e) {
      update({ error: problem(e), live: null });
      return;
    }
    await refresh().catch(() => {});       // the answer is there; the list is updated next time
  }

  const upload = (files: FileList | null) => {
    const file = files?.[0];
    if (file && !locked) void change(() => api.upload(file), true);
    if (picker.current) picker.current.value = "";
  };
  const pick = () => picker.current?.click();
  const askSample = async (q: string) => { const s = await change(api.sample); if (s) await send(q, s); };

  function newChat() {
    setMenu(false);
    if (!current) pick();
    else if (turns.length || asking) void change(() => api.again(current.id));
    else field.current?.focus();
  }

  async function remove(sid: string) {
    setError(null);
    try {
      await api.deleteSession(sid);
      if (wanted.current === sid) show(null);
      if (pending?.sid === sid) setPending(null);
      await refresh();
    } catch (e) {
      setError(problem(e));
    }
  }

  const divider = (topic: number) => {
    const sheet = current && current.topic_sheets[topic] !== current.topic_sheets[topic - 1] ? current.topic_sheets[topic] : null;
    return (
      <div className="animate-in flex items-center gap-4 py-2 text-sm font-medium text-accent" role="status" data-testid="topic">
        <span className="h-px flex-1 bg-accent" />
        <span className="max-w-[75%] text-center">New topic{sheet && ` on sheet ${sheet}`}, earlier filters cleared</span>
        <span className="h-px flex-1 bg-accent" />
      </div>
    );
  };
  const sidebar = (
    <Sidebar sessions={sessions} current={current?.id ?? null} busy={busy} onNew={newChat} onDelete={(sid) => void remove(sid)}
      onHome={() => { setMenu(false); setError(null); show(null); }} onOpen={(sid) => { setMenu(false); void open(sid); }} />
  );

  return (
    <div className="flex h-dvh"
      onDragOver={(e) => { if (e.dataTransfer.types.includes("Files")) { e.preventDefault(); setOver(true); } }}
      onDragLeave={(e) => { if (!e.currentTarget.contains(e.relatedTarget as Node | null)) setOver(false); }}
      onDrop={(e) => { e.preventDefault(); setOver(false); upload(e.dataTransfer.files); }}>
      <input ref={picker} type="file" accept=".csv,.xlsx" className="hidden" aria-label="File" onChange={(e) => upload(e.target.files)} />
      <aside className="hidden w-68 shrink-0 border-r border-line md:block">{sidebar}</aside>
      {menu && <Dialog side title="Chats" onClose={() => setMenu(false)}>{sidebar}</Dialog>}
      <main className="flex min-w-0 flex-1 flex-col">
        <TopBar session={current} locked={locked} fresh={fresh} onMenu={() => setMenu(true)} onDetails={() => setDetails(true)}
          onChangeFile={pick} onNewTopic={() => { if (current) void change(() => api.newTopic(current.id)); }} />
        {current && over && <p className="bg-mark px-4 py-2 text-center text-sm font-medium">Drop the file to open it in a new chat</p>}
        <div ref={scroller} className="relative min-h-0 flex-1 overflow-y-auto [scrollbar-gutter:stable_both-edges]">
          <div className={`mx-auto w-full max-w-4xl px-4 md:px-8 ${current ? "space-y-8 py-6" : "flex min-h-full flex-col"}`}>
            {forgets && <p className="mt-4 rounded-md bg-warn-soft px-3 py-2 text-sm" data-testid="forgets">MongoDB is not connected. Chats and uploaded files are deleted when the server stops.</p>}
            {error && !current && <div className="pt-4"><Notice problem={error} testid="page-error" /></div>}
            {!current && <div className="flex-1"><Start busy={busy} over={over} onPick={pick} onSample={() => void change(api.sample)} onAsk={(q) => void askSample(q)} /></div>}
            {current && <FileSetup key={`${current.id}-${current.topic}`} session={current} busy={locked} onSource={(s) => void change(() => api.setSource(current.id, s))} />}
            {current?.profile && turns.length === 0 && !asking && !current.running && (
              <Ready session={current} busy={locked} onAsk={(q) => void send(q)} onDetails={() => setDetails(true)} />
            )}
            {current && turns.map((t, i) => (
              <Fragment key={t.id}>
                {i > 0 && t.topic !== turns[i - 1].topic && divider(t.topic)}
                <Answer turn={t} session={current.id} file={current.file} ref={i === turns.length - 1 ? lastTurn : undefined} />
              </Fragment>
            ))}
            {current && turns.length > 0 && current.topic > lastTopic && divider(current.topic)}
            {asking && (
              <div className="space-y-4">
                <Question text={asking.question} />
                {asking.note && <p className="text-sm text-soft">{asking.note}</p>}
                {asking.error
                  ? <Notice problem={asking.error}><Button onClick={() => void send(asking.question)}>Try again</Button></Notice>
                  : <Progress live={asking.live} started={asking.started} />}
              </div>
            )}
            {!asking && current?.running && (
              <div className="space-y-4">
                <Question text={current.running} />
                <p role="status" className="flex items-center gap-2 rounded-lg border border-line bg-raised p-4 text-sm">
                  <span aria-hidden className="size-2 animate-breathe rounded-full bg-accent" /> Still working on this question
                </p>
              </div>
            )}
            {error && current && <Notice problem={error} testid="page-error" />}
            <div ref={end} />
          </div>
        </div>
        {pending && !pending.error && current && pending.sid !== current.id && (
          <p className="border-t border-line px-4 py-2 text-center text-sm text-soft">Another chat is being answered. You can ask here when it is done.</p>
        )}
        {current?.profile && <Composer key={current.id} ref={field} working={answering} locked={locked} fresh={fresh && turns.length > 0} onSend={(q) => void send(q)} />}
      </main>
      {details && current && (
        <FileDetails session={current} busy={locked} onClose={() => setDetails(false)} onSource={(s) => void change(() => api.setSource(current.id, s))} />
      )}
    </div>
  );
}
