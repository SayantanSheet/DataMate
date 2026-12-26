"use client";

import { ArrowUp } from "lucide-react";
import { type Ref, useState } from "react";

type Props = { ref: Ref<HTMLTextAreaElement>; working: boolean; locked: boolean; fresh: boolean; onSend: (q: string) => void };

export function Composer({ ref, working, locked, fresh, onSend }: Props) {
  const [text, setText] = useState("");
  const ready = !locked && text.trim() !== "";
  const send = () => {
    if (!ready) return;
    onSend(text);
    setText("");
  };
  return (
    <form className="shrink-0 pt-2 pb-4" onSubmit={(e) => { e.preventDefault(); send(); }}>
      <div className="mx-auto max-w-4xl px-4 md:px-8">
        <div className="flex items-end gap-2 rounded-lg border border-edge bg-raised p-1.5 focus-within:border-accent focus-within:outline-1 focus-within:outline-accent">
          <textarea ref={ref} id="question" rows={1} maxLength={1000} value={text} disabled={locked} aria-label="Your question"
            placeholder={working ? "Working on your question…" : fresh ? "New topic: ask in English, हिन्दी or বাংলা" : "Ask in English, हिन्दी or বাংলা"}
            onChange={(e) => setText(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); send(); }
            }}
            className="field-sizing-content max-h-40 min-h-10 min-w-0 flex-1 resize-none bg-transparent px-2.5 py-2 outline-none placeholder:text-soft disabled:cursor-not-allowed" />
          <button type="submit" disabled={!ready} aria-label="Send"
            className="flex size-10 shrink-0 items-center justify-center rounded-md bg-accent text-on-accent transition-opacity hover:opacity-90 disabled:opacity-40 pointer-coarse:size-11">
            <ArrowUp size={18} aria-hidden />
          </button>
        </div>
        <p className="mt-1.5 px-1 text-[0.8125rem] text-soft pointer-coarse:hidden">Enter sends, Shift+Enter adds a line</p>
      </div>
    </form>
  );
}
