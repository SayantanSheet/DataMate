import type { Table } from "./types.ts";

const NUMBER = /[-−]?[\d०-९০-৯](?:[\d०-९০-৯,]*[\d०-९০-৯])?(?:\.[\d०-९০-৯]+)?/g;

const ascii = (text: string) =>
  text.replace(/[०-९]/g, (d) => String(d.charCodeAt(0) - 0x966)).replace(/[০-৯]/g, (d) => String(d.charCodeAt(0) - 0x9e6));

/** Models write thin no-break spaces around numbers ("78,193.55\u202fINR"). They are almost invisible
 *  next to bold text, so they become ordinary no-break spaces. */
export const plainSpaces = (text: string) => text.replace(/[\u2000-\u200a\u202f\u205f]/g, "\u00a0");

export type Part = { kind: "text" | "key" | "value"; text: string };

/** Splits an answer into text and the numbers that are values of the result.
 *  One or two such numbers: the first is the key number. More: a list, where no number is singled out.
 *  Years, and numbers the user typed ("top 3"), are left as text. Joined together the parts are the answer. */
export function answerParts(answer: string, tables: Table[], question: string): Part[] {
  const values = tables.flatMap((t) => t.rows.flat()).filter((v) => typeof v === "number");
  const typed = new Set((ascii(question).match(NUMBER) ?? []).map((n) => n.replaceAll(",", "")));
  const found: { from: number; to: number; plain: string }[] = [];
  for (const m of answer.matchAll(NUMBER)) {
    const plain = ascii(m[0]).replaceAll(",", "").replace("−", "-");
    const decimals = plain.split(".")[1]?.length ?? 0;
    if (typed.has(plain) || (!decimals && !m[0].includes(",") && /^(19|20)\d\d$/.test(plain))) continue;
    if (m.index < (found.at(-1)?.to ?? 0)) continue;                 // the lakh value in brackets
    const n = Math.abs(Number(plain));
    if (!values.some((v) => Math.abs(Math.abs(v) - n) <= 0.5001 * 10 ** -decimals)) continue;
    const end = m.index + m[0].length;
    const unit = answer.slice(end).match(/^\s?%|^ \([^()\d०-९০-৯]*[-−]?[\d०-९০-৯.,]+ (?:लाख|करोड़|करोड़|লাখ|কোটি)\)/)?.[0] ?? "";
    const money = answer.slice(0, m.index).match(/[₹$€£৳]\s?$/)?.[0] ?? "";
    found.push({ from: m.index - money.length, to: end + unit.length, plain });
  }
  const list = new Set(found.map((f) => f.plain)).size > 2;
  const parts: Part[] = [];
  const add = (kind: Part["kind"], text: string) => { if (text) parts.push({ kind, text }); };
  let at = 0;
  for (const f of list ? found : found.slice(0, 1)) {
    add("text", answer.slice(at, f.from));
    add(list ? "value" : "key", answer.slice(f.from, f.to));
    at = f.to;
  }
  add("text", answer.slice(at));
  return parts;
}
