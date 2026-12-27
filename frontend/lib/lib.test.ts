import assert from "node:assert/strict";
import { test } from "node:test";
import { globSync, readFileSync } from "node:fs";
import { answerParts, plainSpaces } from "./answer.ts";
import { toCsv } from "./csv.ts";
import { dress, LOOK, SERIES, SERIES_DARK } from "./figure.ts";
import { when } from "./format.ts";
import { tokens } from "./python.ts";
import { readEvents, takeEvents } from "./sse.ts";

test("events are cut at blank lines, also when a chunk ends in the middle", () => {
  const a = takeEvents('data: {"a":1}\n\n: still working\n\ndata: {"b"');
  assert.deepEqual(a.events, [{ a: 1 }]);
  assert.deepEqual(takeEvents(a.rest + ":2}\n\n").events, [{ b: 2 }]);
});

test("Hindi text survives a chunk border inside a letter", async () => {
  const bytes = new TextEncoder().encode('data: {"t":"बिक्री लाख"}\n\n');
  const stream = new ReadableStream<Uint8Array>({
    start(c) {
      for (const b of bytes) c.enqueue(new Uint8Array([b]));
      c.close();
    },
  });
  const seen = [];
  for await (const e of readEvents(stream)) seen.push(e);
  assert.deepEqual(seen, [{ t: "बिक्री लाख" }]);
});

test("CSV quotes, empty cells and full numbers", () => {
  const text = toCsv(["Name", "Sales"], [['A "big", one', 72497.442], [null, -5.5]]);
  assert.equal(text, '\ufeffName,Sales\r\n"A ""big"", one",72497.442\r\n,-5.5\r\n');
});

test("a cell can't become a formula in a spreadsheet", () => {
  const text = toCsv(["=x"], [["=cmd|' /C calc'!A0"], ["+1"], ["@a"], ["-2+3"], [-2]]);
  assert.deepEqual(text.slice(1).trim().split("\r\n"), ["'=x", "'=cmd|' /C calc'!A0", "'+1", "'@a", "'-2+3", "-2"]);
});

const table = (...rows: (string | number)[][]) => [{ title: "", columns: [], rows, shown: [], numeric: [], total_rows: rows.length }];

const of = (kind: string, ...args: Parameters<typeof answerParts>) => answerParts(...args).filter((p) => p.kind === kind).map((p) => p.text);

test("the key number is the first value of the result, with its unit", () => {
  const t = table(["West", 250128.3655], ["East", 3]);
  assert.deepEqual(answerParts("2017 में West की बिक्री 250,128.37 (2.50 लाख) रही।", t, "2017?").map((p) => p.text),
    ["2017 में West की बिक्री ", "250,128.37 (2.50 लाख)", " रही।"]);
  assert.deepEqual(of("key", "The top 3 are West with 250,128.37.", t, "top 3?"), ["250,128.37"]);
  assert.deepEqual(of("key", "মোট ২৫০,১২৮.৩৭।", t, ""), ["২৫০,১২৮.৩৭"]);
  assert.deepEqual(of("key", "They fell by 20.36 %.", table([-20.3559]), ""), ["20.36 %"]);
  assert.deepEqual(of("key", "About 999 of them in 2017.", t, ""), []);
  assert.deepEqual(of("key", "Ends with 3.", t, ""), ["3"]);
});

test("in a list no number is singled out", () => {
  const args = ["A 10 (0.10 लाख), B 20 and C 30.", table(["A", 10], ["B", 20], ["C", 30]), ""] as const;
  assert.deepEqual(of("value", ...args), ["10 (0.10 लाख)", "20", "30"]);
  assert.deepEqual(of("key", ...args), []);
});

test("marking numbers never changes the text", () => {
  for (const text of ["", "no number", "<b>3</b> and 5", "₹250,128.37 in all", "3, 4, 5 and 3"])
    assert.equal(answerParts(text, table([3, 4, 5, 250128.3655]), "").map((p) => p.text).join(""), text);
});

test("code colouring keeps every character", () => {
  const code = `# note: 'x'\nresult = df[df['Order Date'].dt.year == 2017]  # kept <b>\nfor In in range(1_000): pass\ns = "it's" + '''a\nb''' + 'open`;
  const parts = tokens(code);
  assert.equal(parts.map((t) => t.text).join(""), code);
  const kinds = (kind: string) => parts.filter((t) => t.kind === kind).map((t) => t.text);
  assert.deepEqual(kinds("comment"), ["# note: 'x'", "# kept <b>"]);
  assert.deepEqual(kinds("word"), ["for", "in", "pass"]);
  assert.deepEqual(kinds("number"), ["2017", "1_000"]);
  assert.deepEqual(kinds("text"), ["'Order Date'", `"it's"`, "'''a\nb'''"]);
});

test("dates in the history", () => {
  const now = new Date(2026, 11, 27, 9);
  assert.equal(when(new Date(2026, 11, 27, 8, 5).toISOString(), now), "08:05");
  assert.equal(when(new Date(2026, 11, 26, 23).toISOString(), now), "Yesterday");
  assert.match(when(new Date(2025, 11, 26).toISOString(), now), /26 Dec 2025/);
});

test("theming a chart changes colours and fonts only", () => {
  const trace = (c: string) => ({ type: "bar", x: ["a", "b"], y: [1, 2], text: ["1", "2"], marker: { color: c } });
  const figure = { data: [trace(SERIES[0]), trace(SERIES[5])], layout: { xaxis: { gridcolor: "#eee", tickvals: [0], ticktext: ["1 लाख"] }, yaxis: {} } };
  const dark = dress(figure, true) as typeof figure;
  assert.deepEqual(dark.data.map((t) => [t.x, t.y, t.text]), figure.data.map((t) => [t.x, t.y, t.text]));
  assert.deepEqual(dark.data.map((t) => t.marker.color), [SERIES_DARK[0], SERIES_DARK[5]]);
  assert.deepEqual(dark.layout.xaxis.ticktext, ["1 लाख"]);
  assert.equal(figure.data[0].marker.color, SERIES[0]);
});

function contrast(a: string, b: string): number {
  const light = (hex: string) => {
    const [r, g, bl] = [1, 3, 5]
      .map((i) => parseInt(hex.slice(i, i + 2), 16) / 255)
      .map((v) => (v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4));
    return 0.2126 * r + 0.7152 * g + 0.0722 * bl;
  };
  const [x, y] = [light(a), light(b)].sort((p, q) => q - p);
  return (x + 0.05) / (y + 0.05);
}

test("text has enough contrast in both themes (WCAG AA)", () => {
  const css = readFileSync(new URL("../app/globals.css", import.meta.url), "utf8");
  const colours = Object.fromEntries(
    [...css.matchAll(/--color-([\w-]+): light-dark\((#\w{6}), (#\w{6})\)/g)].map((m) => [m[1], [m[2], m[3]]]));
  const grounds = ["bg", "panel", "raised"];
  const pairs: [string, string, number][] = [
    ...["ink", "soft", "accent", "danger"].flatMap((t) => grounds.map((g): [string, string, number] => [t, g, 4.5])),
    ...["code-word", "code-text", "code-number"].map((t): [string, string, number] => [t, "panel", 4.5]),
    ["on-accent", "accent", 4.5], ["ink", "mark", 4.5], ["ink", "danger-soft", 4.5], ["danger", "danger-soft", 4.5],
    ["soft", "danger-soft", 4.5], ["ink", "warn-soft", 4.5], ["edge", "raised", 3], ["edge", "bg", 3],
  ];
  for (const [text, ground, least] of pairs)
    for (const i of [0, 1]) {
      const got = contrast(colours[text][i], colours[ground][i]);
      assert.ok(got >= least, `${text} on ${ground}, ${i ? "dark" : "light"}: ${got.toFixed(2)}`);
    }
  for (const c of SERIES_DARK) assert.ok(contrast(c, LOOK.dark.ground) >= 3, `${c} on the dark ground`);
});

test("no part of the page builds HTML from text", () => {
  const root = new URL("..", import.meta.url).pathname;
  const files = globSync("{app,components,lib}/**/*.{ts,tsx}", { cwd: root }).filter((f) => !f.endsWith(".test.ts"));
  assert.ok(files.length > 15);
  for (const f of files) assert.doesNotMatch(readFileSync(root + f, "utf8"), /dangerouslySetInnerHTML|innerHTML|insertAdjacentHTML/, f);
});

test("thin spaces around numbers become visible", () => {
  assert.equal(plainSpaces("from\u202f78,193.55\u202fINR in\u2009May"), "from\u00a078,193.55\u00a0INR in\u00a0May");
});

test("Indian digit groups are marked as one number", () => {
  assert.deepEqual(of("key", "कुल 4,69,764.06 (4.70 लाख) रही।", table([469764.0612]), ""), ["4,69,764.06 (4.70 लाख)"]);
});

test("on a phone, bar labels have room", () => {
  const figure = (n: number) => ({ data: [{ type: "bar", orientation: "v", y: Array(n).fill(4.7), text: Array(n).fill("4.70 लाख"), marker: {} }],
    layout: { xaxis: {}, yaxis: { tickvals: [0, 4, 5], ticktext: ["0", "4 लाख", "5 लाख"] } } });
  const five = dress(figure(5), false, true) as ReturnType<typeof figure>;
  assert.deepEqual(five.layout.yaxis.ticktext, ["0", "4 लाख", ""]);
  assert.equal(five.data[0].text.length, 5);
  assert.equal(dress(figure(6), false, true).data[0]["text" as never], null);
  assert.deepEqual((dress(figure(6), false) as ReturnType<typeof figure>).layout.yaxis.ticktext, ["0", "4 लाख", "5 लाख"]);
});
