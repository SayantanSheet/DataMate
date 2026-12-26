// Headless Chrome driven over its debugging protocol, so no extra package is needed.
import { spawn } from "node:child_process";
import { existsSync, mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import path from "node:path";

export const root = path.resolve(import.meta.dirname, "../..");
mkdirSync(path.join(root, "temp/tmp"), { recursive: true });
export const tmp = mkdtempSync(path.join(root, "temp/tmp/e2e-"));
const chrome = ["google-chrome", "google-chrome-stable", "chromium"].map((n) => `/usr/bin/${n}`).find(existsSync);
const children = [];

export function start(cmd, args, cwd, env = {}) {
  const p = spawn(cmd, args, { cwd, env: { ...process.env, TMPDIR: tmp, NEXT_TELEMETRY_DISABLED: "1", ...env }, detached: true, stdio: ["ignore", "ignore", "pipe"] });
  children.push(p);
  return p;
}
export const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const alive = (p) => { try { process.kill(-p.pid, 0); return true; } catch { return false; } };
/** Ends everything started here, and only that. */
export async function stop() {
  for (const p of children) try { process.kill(-p.pid, "SIGTERM"); } catch { /* already gone */ }
  for (let i = 0; i < 50 && children.some(alive); i++) await sleep(100);
  for (const p of children) try { process.kill(-p.pid, "SIGKILL"); } catch { /* already gone */ }
  rmSync(tmp, { recursive: true, force: true, maxRetries: 10, retryDelay: 100 });
}
export async function until(what, test, ms = 15000) {
  const end = Date.now() + ms;
  for (;;) {
    const value = await test();
    if (value) return value;
    if (Date.now() > end) throw new Error(`timeout: ${what}`);
    await sleep(60);
  }
}

export async function openPage(url, shots) {
  mkdirSync(shots, { recursive: true });
  const browser = start(chrome, ["--headless=new", "--remote-debugging-port=0", `--user-data-dir=${tmp}/chrome`, "--no-first-run",
    "--disable-extensions", "--window-size=1280,900", "about:blank"], tmp);
  const ws = await new Promise((ok, no) => {
    let text = "";
    browser.stderr.on("data", (d) => { text += d; const m = text.match(/ws:\/\/\S+/); if (m) ok(m[0]); });
    browser.on("exit", () => no(new Error(`Chrome ended: ${text.slice(0, 300)}`)));
  });
  const target = await (await fetch(`http://${new URL(ws).host}/json/new?about:blank`, { method: "PUT" })).json();
  const socket = new WebSocket(target.webSocketDebuggerUrl);
  await new Promise((r) => { socket.onopen = r; });
  let n = 0;
  const waiting = new Map(), problems = [], requests = [];
  socket.onmessage = ({ data }) => {
    const m = JSON.parse(data);
    if (m.id) { waiting.get(m.id)(m); waiting.delete(m.id); }
    if (m.method === "Runtime.exceptionThrown") problems.push(m.params.exceptionDetails.exception?.description ?? m.params.exceptionDetails.text);
    if (m.method === "Runtime.consoleAPICalled" && m.params.type === "error") problems.push(m.params.args.map((a) => a.value ?? a.description).join(" "));
    if (m.method === "Log.entryAdded" && m.params.entry.source === "security") problems.push(m.params.entry.text);
    if (m.method === "Network.requestWillBeSent") requests.push(m.params.request.url);
  };
  const cdp = (method, params = {}) => new Promise((r) => { waiting.set(++n, r); socket.send(JSON.stringify({ id: n, method, params })); });
  const js = async (code) => {
    const { result } = await cdp("Runtime.evaluate", { expression: `(() => { ${code} })()`, returnByValue: true, awaitPromise: true });
    if (result.exceptionDetails) throw new Error(result.exceptionDetails.exception?.description);
    return result.result.value;
  };
  const q = JSON.stringify;
  const page = {
    cdp, js, problems, requests,
    text: (sel) => js(`return [...document.querySelectorAll(${q(sel)})].map((e) => e.innerText).join("\\n")`),
    count: (sel) => js(`return document.querySelectorAll(${q(sel)}).length`),
    /** Clicks the first enabled, visible element whose text or label has these words. */
    click: (sel, label = "") => until(`click ${sel} ${label}`, () => js(`const e = [...document.querySelectorAll(${q(sel)})].find((e) =>
      (e.innerText + " " + (e.getAttribute("aria-label") ?? "")).includes(${q(label)}) && !e.disabled && e.checkVisibility()); if (e) e.click(); return !!e`)),
    async key(key, modifiers = 0) {
      const text = key === "Enter" ? "\r" : undefined;
      const code = { Enter: 13, Escape: 27, Tab: 9, ArrowRight: 39, ArrowLeft: 37 }[key];
      for (const type of ["keyDown", "keyUp"]) await cdp("Input.dispatchKeyEvent", { type, key, code: key, windowsVirtualKeyCode: code, modifiers, text: type === "keyDown" ? text : undefined });
    },
    async shot(name) {
      await sleep(450);
      const { result } = await cdp("Page.captureScreenshot", { format: "png" });
      writeFileSync(path.join(shots, `${name}.png`), Buffer.from(result.data, "base64"));
    },
    theme: (value) => cdp("Emulation.setEmulatedMedia", { features: [{ name: "prefers-color-scheme", value }] }),
    size: (width, height, mobile = false) => cdp("Emulation.setDeviceMetricsOverride", { width, height, deviceScaleFactor: mobile ? 2 : 1, mobile }),
    async pick(file) {
      const { result } = await cdp("Runtime.evaluate", { expression: "document.querySelector('input[type=file]')" });
      await cdp("DOM.setFileInputFiles", { files: [file], objectId: result.result.objectId });
    },
    /** Types a question and presses Enter. Gives the number of answers before it. */
    async ask(question) {
      const before = await page.count("[data-testid=turn]");
      await until("input is ready", () => js(`const t = document.querySelector("textarea"); if (!t || t.disabled) return false; t.focus(); return true`));
      await cdp("Input.insertText", { text: question });
      await page.key("Enter");
      return before;
    },
    answered: (before, ms) => until("answer", async () => (await page.count("[data-testid=turn]")) > before, ms),
    /** Text of a part of the last answer. */
    last: (id) => js(`return [...document.querySelectorAll("[data-testid=turn]")].at(-1).querySelector("[data-testid=${id}]")?.innerText ?? ""`),
    tab: (name) => js(`[...[...document.querySelectorAll("[data-testid=turn]")].at(-1).querySelectorAll("[role=tab]")].find((t) => t.innerText.includes(${q(name)})).click()`),
    bars: () => until("chart", () => js(`return [...document.querySelectorAll("[data-testid=turn]")].at(-1).querySelectorAll("[data-testid=chart] .point, [data-testid=chart] .scatterlayer .trace").length`)),
  };
  for (const d of ["Runtime", "Log", "Page", "DOM", "Network"]) await cdp(`${d}.enable`);
  await page.theme("light");
  await cdp("Page.navigate", { url });
  return page;
}
