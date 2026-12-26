"use client";

import { useState } from "react";
import type { SessionInfo } from "@/lib/types";

type Props = {
  sessions: SessionInfo[];
  current: string | null;
  onOpen: (id: string) => void;
  onNew: () => void;
  onDelete: (id: string) => void;
};

export function Sidebar({ sessions, current, onOpen, onNew, onDelete }: Props) {
  const [sure, setSure] = useState<string | null>(null);
  return (
    <nav aria-label="Chats" className="flex max-h-56 shrink-0 flex-col gap-3 border-b border-line bg-panel p-3 md:h-dvh md:max-h-none md:w-72 md:border-r md:border-b-0">
      <div className="flex items-center justify-between px-1">
        <span className="text-lg font-semibold">DataMate</span>
        <button type="button" onClick={onNew} className="rounded-lg border border-line bg-white px-3 py-1.5 text-sm hover:border-brand">
          New chat
        </button>
      </div>
      <ul className="min-h-0 flex-1 space-y-1 overflow-y-auto" data-testid="history">
        {sessions.length === 0 && <li className="px-2 text-sm text-soft">Your chats will be listed here.</li>}
        {sessions.map((s) => (
          <li key={s.id} className={`rounded-lg ${s.id === current ? "bg-white ring-1 ring-line" : "hover:bg-white"}`}>
            {sure === s.id ? (
              <div className="space-y-2 p-2 text-sm">
                <p>Delete this chat and its uploaded file?</p>
                <div className="flex gap-2">
                  <button type="button" autoFocus className="rounded border border-red-700 px-2 py-0.5 text-red-700"
                    onClick={() => { setSure(null); onDelete(s.id); }}>
                    Delete
                  </button>
                  <button type="button" className="rounded border border-line px-2 py-0.5" onClick={() => setSure(null)}>Cancel</button>
                </div>
              </div>
            ) : (
              <div className="flex items-start">
                <button type="button" onClick={() => onOpen(s.id)} aria-current={s.id === current ? "page" : undefined}
                  className="min-w-0 flex-1 px-2 py-1.5 text-left text-sm">
                  <span className="block truncate">{s.title}</span>
                  <span className="block truncate text-soft">{s.file}</span>
                </button>
                <button type="button" aria-label={`Delete chat ${s.title}`} onClick={() => setSure(s.id)}
                  className="px-2 py-1.5 text-soft hover:text-red-700">
                  ×
                </button>
              </div>
            )}
          </li>
        ))}
      </ul>
    </nav>
  );
}
