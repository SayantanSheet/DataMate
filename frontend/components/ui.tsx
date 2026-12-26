"use client";

import { X } from "lucide-react";
import { type ComponentProps, type ReactNode, useEffect, useRef } from "react";

const LOOK = {
  main: "bg-accent text-on-accent hover:opacity-90",
  line: "border border-line bg-raised hover:border-edge",
  quiet: "text-soft hover:bg-panel hover:text-ink",
  danger: "border border-danger text-danger hover:bg-danger-soft",
};

type ButtonProps = ComponentProps<"button"> & { look?: keyof typeof LOOK; square?: boolean };

export function Button({ look = "line", square, className = "", ...rest }: ButtonProps) {
  return (
    <button type="button" {...rest}
      className={`inline-flex h-9 shrink-0 items-center justify-center gap-2 rounded-md text-sm font-medium transition-colors disabled:opacity-45 pointer-coarse:h-11 ${square ? "w-9 pointer-coarse:w-11" : "px-3"} ${LOOK[look]} ${className}`} />
  );
}

/** The browser's own dialog: it keeps the focus inside, closes on Esc and gives the focus back. */
export function Dialog({ title, side, onClose, children }: { title: string; side?: boolean; onClose: () => void; children: ReactNode }) {
  const box = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    if (!box.current?.open) box.current?.showModal();
  }, []);
  const close = () => box.current?.close();
  return (
    <dialog ref={box} aria-label={title} onClose={onClose} onClick={(e) => { if (e.target === box.current) close(); }}
      className={`animate-in bg-bg p-0 text-ink ${side ? "m-0 h-dvh max-h-none w-72 max-w-[85vw]" : "m-auto max-h-[85dvh] w-[min(40rem,calc(100vw-2rem))] rounded-lg border border-line"}`}>
      {side ? children : (
        <div className="p-5">
          <div className="mb-4 flex items-center justify-between gap-3">
            <h2 className="text-lg font-semibold">{title}</h2>
            <Button look="quiet" square aria-label="Close" onClick={close}><X size={18} aria-hidden /></Button>
          </div>
          {children}
        </div>
      )}
    </dialog>
  );
}
