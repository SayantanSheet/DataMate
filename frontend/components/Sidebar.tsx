"use client";

import { Plus, Trash2 } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { when } from "@/lib/format";
import type { SessionInfo } from "@/lib/types";
import { Logo } from "./Logo";
import { ThemeToggle } from "./ThemeToggle";
import { Button } from "./ui";

type Props = {
  sessions: SessionInfo[];
  current: string | null;
  busy: boolean;
  onHome: () => void;
  onOpen: (id: string) => void;
  onNew: () => void;
  onDelete: (id: string) => void;
};

export function Sidebar({ sessions, current, busy, onHome, onOpen, onNew, onDelete }: Props) {
  const [sure, setSure] = useState<string | null>(null);
  return (
    <div className="flex h-full flex-col bg-panel">
      <div className="flex h-14 shrink-0 items-center px-3">
        <button type="button" onClick={onHome} aria-label="DataMate, start page" className="rounded-md px-1 py-1"><Logo /></button>
      </div>
      <div className="px-3 pb-3">
        <Button className="w-full" disabled={busy} onClick={onNew} title={current ? "A fresh chat with the same file" : "Choose a file and start a chat"}>
          <Plus size={16} aria-hidden /> New chat
        </Button>
      </div>
      <nav aria-label="Chats" className="min-h-0 flex-1 overflow-y-auto px-2 pb-3">
        <ul className="space-y-0.5" data-testid="history">
          {sessions.length === 0 && <li className="px-2 text-sm text-soft">Your chats will be listed here.</li>}
          {sessions.map((s) => sure === s.id ? (
            <li key={s.id} className="animate-in space-y-2 rounded-md border border-line bg-raised p-2.5 text-sm"
              onKeyDown={(e) => { if (e.key === "Escape") { e.preventDefault(); setSure(null); } }}>
              <p>Delete this chat and its file?</p>
              <div className="flex gap-2">
                <Button look="danger" onClick={() => { setSure(null); onDelete(s.id); }}>Delete</Button>
                <Button autoFocus onClick={() => setSure(null)}>Cancel</Button>
              </div>
            </li>
          ) : (
            <li key={s.id} className={`group relative rounded-md ${s.id === current ? "bg-raised ring-1 ring-line" : "hover:bg-raised"}`}>
              <button type="button" data-testid="chat" onClick={() => onOpen(s.id)} aria-current={s.id === current ? "page" : undefined}
                className="block w-full rounded-md py-2 pr-10 pl-2.5 text-left text-sm">
                <span className={`block truncate ${s.asked ? "" : "text-soft"}`}>{s.asked ? s.title : "No questions yet"}</span>
                <span className="mt-0.5 flex gap-1.5 text-[0.8125rem] text-soft">
                  <span className="truncate">{s.file}</span><span aria-hidden>·</span>
                  <time dateTime={s.updated_at} className="shrink-0" suppressHydrationWarning>{when(s.updated_at)}</time>
                </span>
              </button>
              <button type="button" aria-label={`Delete chat: ${s.asked ? s.title : s.file}`} onClick={() => setSure(s.id)}
                className="absolute top-1.5 right-1 rounded p-2 text-soft hover:text-danger focus-visible:opacity-100 pointer-fine:opacity-0 pointer-fine:group-hover:opacity-100 pointer-fine:group-focus-within:opacity-100">
                <Trash2 size={15} aria-hidden />
              </button>
            </li>
          ))}
        </ul>
      </nav>
      <div className="flex min-h-12 items-center justify-between border-t border-line px-4 text-sm">
        <Link href="/about" className="text-soft underline-offset-4 hover:text-ink hover:underline">How it works</Link>
        <span className="md:hidden"><ThemeToggle /></span>
      </div>
    </div>
  );
}
