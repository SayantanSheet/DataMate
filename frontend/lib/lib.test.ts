import assert from "node:assert/strict";
import { test } from "node:test";
import { toCsv } from "./csv.ts";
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
