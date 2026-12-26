"use client";

import { Check, Copy } from "lucide-react";
import { useState } from "react";
import { type Token, tokens } from "@/lib/python";
import type { Turn } from "@/lib/types";
import { Button } from "./ui";

const COLOR: Record<Token["kind"], string> = {
  word: "text-code-word", text: "text-code-text", number: "text-code-number", comment: "text-soft italic", plain: "",
};

function CodeBlock({ code }: { code: string }) {
  const [state, setState] = useState<"" | "copied" | "failed">("");
  const copy = async () => {
    setState(await navigator.clipboard.writeText(code).then(() => "copied" as const, () => "failed" as const));
    setTimeout(() => setState(""), 2000);
  };
  return (
    <div className="overflow-hidden rounded-md border border-line bg-panel">
      <div className="flex items-center justify-between border-b border-line pl-3 text-sm text-soft">
        Python
        <Button look="quiet" onClick={() => void copy()}>
          {state === "copied" ? <Check size={15} aria-hidden /> : <Copy size={15} aria-hidden />}
          <span role="status">{state === "copied" ? "Copied" : state === "failed" ? "Copying is blocked" : "Copy"}</span>
        </Button>
      </div>
      <pre tabIndex={0} aria-label="Code" className="overflow-x-auto p-3 font-mono text-[0.8125rem] leading-relaxed">
        <code>{tokens(code).map((t, i) => (t.kind === "plain" ? t.text : <span key={i} className={COLOR[t.kind]}>{t.text}</span>))}</code>
      </pre>
    </div>
  );
}

export function Code({ attempts }: { attempts: Turn["attempts"] }) {
  return (
    <div className="space-y-4">
      {attempts.map((a, i) => (
        <div key={i} className="space-y-1.5">
          {attempts.length > 1 && (
            <p className="text-sm break-words"><span className="font-medium">Try {i + 1}</span>
              <span className="text-soft">{a.status === "ok" ? ", worked" : `, corrected after this: ${a.error || a.status}`}</span></p>
          )}
          <CodeBlock code={a.code} />
        </div>
      ))}
    </div>
  );
}
