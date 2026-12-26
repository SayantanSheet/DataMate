"use client";

import { FileSpreadsheet, FileUp, ListRestart, Menu } from "lucide-react";
import { plural } from "@/lib/format";
import type { Session } from "@/lib/types";
import { Logo } from "./Logo";
import { ThemeToggle } from "./ThemeToggle";
import { Button } from "./ui";

type Props = {
  session: Session | null;
  locked: boolean;
  fresh: boolean;
  onMenu: () => void;
  onDetails: () => void;
  onChangeFile: () => void;
  onNewTopic: () => void;
};

export function TopBar({ session, locked, fresh, onMenu, onDetails, onChangeFile, onNewTopic }: Props) {
  const p = session?.profile;
  return (
    <header className="flex h-14 shrink-0 items-center gap-2 border-b border-line px-3 md:px-4">
      <Button look="quiet" square aria-label="Open the chat list" onClick={onMenu} className="md:hidden"><Menu size={18} aria-hidden /></Button>
      {!session && <span className="md:hidden"><Logo /></span>}
      {session && (
        <button type="button" onClick={onDetails} disabled={!p} data-testid="file" title="Columns, sheet and notes"
          className="flex h-9 min-w-0 items-center gap-2 rounded-md border border-line bg-raised px-3 text-sm hover:border-edge pointer-coarse:h-11">
          <FileSpreadsheet size={16} aria-hidden className="shrink-0 text-accent" />
          <span className="truncate font-medium">{session.file}</span>
          {p && <span className="hidden shrink-0 text-soft sm:inline">{plural(p.rows, "row")} × {plural(p.columns.length, "column")}</span>}
          {session.sheet && session.sheets.length > 1 && <span className="hidden max-w-32 truncate text-soft lg:inline">Sheet: {session.sheet}</span>}
        </button>
      )}
      <span className="flex-1" />
      {session && (
        <>
          <Button onClick={onChangeFile} disabled={locked} aria-label="Change file" title="Upload another file in a new chat">
            <FileUp size={16} aria-hidden /><span className="hidden lg:inline">Change file</span>
          </Button>
          <Button onClick={onNewTopic} disabled={locked || fresh} aria-label="New topic"
            title={fresh ? "This is already a new topic" : "The next question will not use the earlier filters"}>
            <ListRestart size={16} aria-hidden /><span>New topic</span>
          </Button>
        </>
      )}
      <span className={session ? "hidden md:block" : ""}><ThemeToggle /></span>
    </header>
  );
}
