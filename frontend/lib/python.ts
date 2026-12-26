export type Token = { kind: "word" | "text" | "number" | "comment" | "plain"; text: string };

const WORDS = "False|None|True|and|as|assert|break|class|continue|def|del|elif|else|except|finally|for|from|if|import|in|is|lambda|not|or|pass|raise|return|try|while|with|yield";
const PATTERN = new RegExp(
  [
    "(?<comment>#[^\\n]*)",
    `(?<text>[rbfu]{0,2}(?:"""[\\s\\S]*?"""|'''[\\s\\S]*?'''|"(?:\\\\.|[^"\\\\\\n])*"|'(?:\\\\.|[^'\\\\\\n])*'))`,
    `(?<word>\\b(?:${WORDS})\\b)`,
    "(?<number>\\b\\d[\\d_]*(?:\\.\\d+)?(?:e[+-]?\\d+)?\\b)",
    "(?<name>[A-Za-z_]\\w*)",
  ].join("|"),
  "gi",
);

/** Python code in pieces for colouring. Joined together the pieces are exactly the code. */
export function tokens(code: string): Token[] {
  const out: Token[] = [];
  const add = (kind: Token["kind"], text: string) => {
    const last = out.at(-1);
    if (!text) return;
    if (last?.kind === kind) last.text += text;
    else out.push({ kind, text });
  };
  let at = 0;
  for (const m of code.matchAll(PATTERN)) {
    add("plain", code.slice(at, m.index));
    const g = m.groups ?? {};
    const keyword = g.word && new RegExp(`^(?:${WORDS})$`).test(g.word);       // "In" is a name
    add(g.comment ? "comment" : g.text ? "text" : keyword ? "word" : g.number ? "number" : "plain", m[0]);
    at = m.index + m[0].length;
  }
  add("plain", code.slice(at));
  return out;
}
