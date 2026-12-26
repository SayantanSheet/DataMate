// Clicks through the real page in headless Chrome, with the scripted API (no Groq, no database).
//   npm run build && npm run e2e          (ports 3210 and 8210 must be free)
// Chrome is driven over its debugging protocol, so no extra package is needed.
import { spawn } from "node:child_process";
import { existsSync, mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import path from "node:path";

const root = path.resolve(import.meta.dirname, "../..");
const shots = path.join(root, "outputs/e2e");
mkdirSync(shots, { recursive: true });
mkdirSync(path.join(root, "temp/tmp"), { recursive: true });
const tmp = mkdtempSync(path.join(root, "temp/tmp/e2e-"));
const env = { ...process.env, TMPDIR: tmp, NEXT_TELEMETRY_DISABLED: "1" };
const chrome = ["google-chrome", "google-chrome-stable", "chromium"].map((n) => `/usr/bin/${n}`).find(existsSync);
const children = [];
const start = (cmd, args, cwd) => {
  const p = spawn(cmd, args, { cwd, env, detached: true, stdio: ["ignore", "ignore", "pipe"] });
  children.push(p);
  return p;
};
const stop = () => {
  for (const p of children) try { process.kill(-p.pid, "SIGTERM"); } catch { /* already gone */ }
  rmSync(tmp, { recursive: true, force: true, maxRetries: 10, retryDelay: 100 });
};
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
async function until(what, test, ms = 15000) {
  const end = Date.now() + ms;
  for (;;) {
    const value = await test();
    if (value) return value;
    if (Date.now() > end) throw new Error(`timeout: ${what}`);
    await sleep(60);
  }
}
let passed = 0;
const check = (name, ok, got = "") => {
  if (!ok) throw new Error(`FAILED: ${name}${got ? ` (got ${JSON.stringify(got)})` : ""}`);
  passed++;
  console.log(`ok  ${name}`);
};

const csv = path.join(tmp, "shop.csv");
writeFileSync(csv, [
  "Order Date,Region,Segment,Note,Sales",
  "2016-01-05,West,Consumer,plain,200000.5",
  "2016-02-05,East,Corporate,\"<img src=x onerror=\"\"document.title='HACKED'\"\">\",391721.9",
  "2017-01-05,West,Consumer,plain,525457.32",
  "2017-02-05,East,Corporate,plain,725380.6", ""].join("\n"));

try {
  for (const port of [3210, 8210]) {
    if (await fetch(`http://127.0.0.1:${port}`).then(() => true, () => false)) throw new Error(`port ${port} is in use; stop DataMate first`);
  }
  start(path.join(root, ".conda/bin/python"), ["-m", "tests.fake_server"], path.join(root, "backend"));
  start(process.execPath, ["node_modules/next/dist/bin/next", "start", "-H", "127.0.0.1", "-p", "3210"], path.join(root, "frontend"));
  const browser = start(chrome, ["--headless=new", "--remote-debugging-port=0", `--user-data-dir=${tmp}/chrome`, "--no-first-run",
    "--disable-extensions", "--window-size=1280,1000", "about:blank"], tmp);
  const ws = await new Promise((ok, no) => {
    let text = "";
    browser.stderr.on("data", (d) => { text += d; const m = text.match(/ws:\/\/\S+/); if (m) ok(m[0]); });
    browser.on("exit", () => no(new Error(`Chrome ended: ${text.slice(0, 300)}`)));
  });
  for (const url of ["http://127.0.0.1:3210", "http://127.0.0.1:8210/api/health"])
    await until(url, () => fetch(url).then((r) => r.ok, () => false));

  const target = await (await fetch(`http://${new URL(ws).host}/json/new?http://127.0.0.1:3210`, { method: "PUT" })).json();
  const socket = new WebSocket(target.webSocketDebuggerUrl);
  await new Promise((r) => { socket.onopen = r; });
  let n = 0;
  const waiting = new Map(), problems = [];
  socket.onmessage = ({ data }) => {
    const m = JSON.parse(data);
    if (m.id) { waiting.get(m.id)(m); waiting.delete(m.id); }
    if (m.method === "Runtime.exceptionThrown") problems.push(m.params.exceptionDetails.exception?.description ?? m.params.exceptionDetails.text);
    if (m.method === "Runtime.consoleAPICalled" && m.params.type === "error") problems.push(m.params.args.map((a) => a.value ?? a.description).join(" "));
    if (m.method === "Log.entryAdded" && m.params.entry.source === "security") problems.push(m.params.entry.text);
  };
  const cdp = (method, params = {}) => new Promise((r) => { waiting.set(++n, r); socket.send(JSON.stringify({ id: n, method, params })); });
  const js = async (code) => {
    const { result } = await cdp("Runtime.evaluate", { expression: `(() => { ${code} })()`, returnByValue: true, awaitPromise: true });
    if (result.exceptionDetails) throw new Error(result.exceptionDetails.exception?.description);
    return result.result.value;
  };
  const text = (sel) => js(`return [...document.querySelectorAll(${JSON.stringify(sel)})].map((e) => e.innerText).join("\\n")`);
  const count = (sel) => js(`return document.querySelectorAll(${JSON.stringify(sel)}).length`);
  const click = async (sel, label = "") => {
    const ok = await until(`click ${sel} ${label}`, () => js(`const e = [...document.querySelectorAll(${JSON.stringify(sel)})].find((e) => e.innerText.includes(${JSON.stringify(label)}) && !e.disabled); if (e) e.click(); return !!e`));
    return ok;
  };
  const shot = async (name) => {
    await sleep(400);
    const { result } = await cdp("Page.captureScreenshot", { format: "png" });
    writeFileSync(path.join(shots, `${name}.png`), Buffer.from(result.data, "base64"));
  };
  const ask = async (q) => {
    const before = await count("[data-testid=turn]");
    await js(`document.querySelector("textarea").focus()`);
    await cdp("Input.insertText", { text: q });
    await click("button[type=submit]", "Ask");
    return before;
  };
  const answered = (before) => until("answer", async () => (await count("[data-testid=turn]")) > before);
  const last = (id) => js(`return [...document.querySelectorAll("[data-testid=turn]")].at(-1).querySelector("[data-testid=${id}]")?.innerText ?? ""`);
  const pick = async (file) => {
    const { result } = await cdp("Runtime.evaluate", { expression: "document.querySelector('input[type=file]')" });
    await cdp("DOM.setFileInputFiles", { files: [file], objectId: result.result.objectId });
  };

  for (const d of ["Runtime", "Log", "Page", "DOM"]) await cdp(`${d}.enable`);
  await until("start page", () => count("input[type=file]"));
  await until("no-database note", async () => (await text("[role=alert]")).includes("MongoDB is not connected"));
  await shot("1-start");

  const wrong = path.join(tmp, "macro.xlsm");
  writeFileSync(wrong, "x");
  await pick(wrong);
  await until("refusal", async () => (await text("[data-testid=page-error]")).includes("macros"));
  check("an .xlsm file is refused with a clear message", true);

  await pick(csv);
  await until("profile", () => count("[data-testid=file]"));
  check("rows and columns are shown", (await text("[data-testid=file]")).includes("4 rows · 5 columns"));
  check("three example questions", (await count("[data-testid=examples] button")) === 3);
  check("the old error is gone", (await count("[data-testid=page-error]")) === 0);
  await shot("2-examples");

  await click("[data-testid=examples] button", "हर");
  const seen = new Set();
  await until("answer", async () => {
    seen.add(await text("[data-testid=progress] [aria-current=step]"));
    return count("[data-testid=turn]");
  });
  check("live progress", seen.has("Writing code") && seen.has("Answer"), [...seen]);
  check("Hindi answer", (await last("answer")).includes("बिक्री"));
  await until("chart", () => count("[data-testid=chart] .barlayer .point"));
  const drawn = await text("[data-testid=chart]");
  check("the chart uses lakh and not k", (await js(`return document.querySelector("[data-testid=chart]").textContent`)).includes("लाख") && !/\d k|\dk/.test(drawn), drawn);
  const buttons = await js(`return [...document.querySelectorAll(".modebar-btn")].map((b) => b.dataset.title)`);
  check("no chart button that uploads data", buttons.length === 4 && !buttons.some((b) => /share|cloud|edit/i.test(b)), buttons);
  check("the table shows lakh next to the number", (await text("td")).includes("लाख"));
  await shot("3-hindi");

  await answered(await ask("Sales per region in 2017?"));
  check("filter chip", (await last("filters")).includes("Order Date: 2017"));
  await answered(await ask("Only for the consumer segment?"));
  check("a kept filter is marked", (await last("filters")).includes("Order Date: 2017 · kept from before"), await last("filters"));
  check("understood-as line", (await last("understood")).includes("Order Date: 2017"), await last("understood"));
  await shot("4-follow-up");

  await click("button", "New topic");
  await until("divider", () => count("[data-testid=topic]"));
  await answered(await ask("Only for the consumer segment?"));
  check("a new topic does not use the old filter", !(await last("filters")).includes("2017"), await last("filters"));

  await answered(await ask("Now a retry, please"));
  check("tries and tokens", (await last("usage")).includes("2 tries") && (await last("usage")).includes("tokens"), await last("usage"));
  await js(`[...document.querySelectorAll("[data-testid=turn] details")].at(-1).open = true`);
  check("the code of both tries can be opened", (await js(`return [...document.querySelectorAll("[data-testid=turn]")].at(-1).querySelectorAll("pre").length`)) === 2);

  await answered(await ask("Show the html notes"));
  await until("chart", () => js(`return [...document.querySelectorAll("[data-testid=turn]")].at(-1).querySelectorAll(".barlayer .point").length`));
  check("HTML from the model is plain text", (await last("answer")).includes("<b>bold</b> <img src=x"), await last("answer"));
  check("HTML from the file is plain text", (await text("td")).includes("<img src=x onerror="));
  check("no image was created and nothing ran", (await count("main img, main b")) === 0 && (await js("return document.title")) === "DataMate");
  await shot("5-html");

  const before = await ask("Please hit the limit");
  await until("limit message", () => count("[data-testid=error]"));
  check("friendly Groq limit", (await text("[data-testid=error]")).includes("Try again in about 14 minutes"), await text("[data-testid=error]"));
  check("no raw error, no turn", (await count("[data-testid=turn]")) === before);
  await shot("6-limit");

  await cdp("Page.reload");
  await until("the same chat after a reload", async () => (await count("[data-testid=turn]")) === before);
  check("a reload opens the same chat again", true);
  await js(`window.csv = null; const real = URL.createObjectURL; URL.createObjectURL = (b) => { window.csv = b; return real(b); }; HTMLAnchorElement.prototype.click = () => {}`);
  await click("button", "Download CSV");
  const file = await js(`return window.csv.text()`);
  check("CSV download", file.includes("Region,Sales\r\n") && file.includes("West,725457.82"), file);

  await cdp("Emulation.setDeviceMetricsOverride", { width: 390, height: 844, deviceScaleFactor: 1, mobile: true });
  await sleep(300);
  check("no sideways scrolling on a phone", await js("return document.documentElement.scrollWidth <= innerWidth"));
  await shot("7-phone");
  await cdp("Emulation.clearDeviceMetricsOverride");

  await click("button", "New chat");
  await until("upload page", () => count("input[type=file]"));
  await click("[data-testid=history] li button:first-child");
  await until("old chat", async () => (await count("[data-testid=turn]")) === before);
  check("an old chat opens again", true);
  await click("[data-testid=history] button", "×");
  await click("[data-testid=history] button", "Delete");
  await until("deleted", async () => (await text("[data-testid=history]")).includes("will be listed here") && (await count("input[type=file]")));
  check("a chat can be deleted", true);
  check("no errors in the browser console", problems.length === 0, problems);
  console.log(`\n${passed} checks passed. Screenshots: ${shots}`);
} catch (e) {
  console.error(String(e?.message ?? e));
  process.exitCode = 1;
} finally {
  stop();
}
process.exit();
