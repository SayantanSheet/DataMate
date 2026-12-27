// Clicks through the real page in headless Chrome, with the scripted API (no Groq, no database).
//   npm run e2e
// It uses its own ports and its own build folder, so a running DataMate is not disturbed.
import { spawnSync } from "node:child_process";
import { writeFileSync } from "node:fs";
import path from "node:path";
import { openPage, root, start, stop, tmp, until } from "./browser.mjs";

const web = process.env.E2E_WEB_PORT ?? "3310", apiPort = process.env.E2E_API_PORT ?? "8310";
const env = { DATAMATE_WEB_PORT: web, DATAMATE_API_PORT: apiPort, DATAMATE_API_URL: `http://127.0.0.1:${apiPort}`, DATAMATE_WEB_DIST: ".next-e2e", DATAMATE_WEB_ORIGINS: "", NEXT_TELEMETRY_DISABLED: "1" };
const site = `http://127.0.0.1:${web}`, shots = path.join(root, "outputs/e2e"), front = path.join(root, "frontend");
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
  for (const port of [web, apiPort]) {
    if (await fetch(`http://127.0.0.1:${port}`).then(() => true, () => false)) throw new Error(`port ${port} is in use`);
  }
  const next = path.join(front, "node_modules/next/dist/bin/next");
  const built = spawnSync(process.execPath, [next, "build"], { cwd: front, env: { ...process.env, ...env }, encoding: "utf8" });
  if (built.status) throw new Error(`build: ${built.stdout}${built.stderr}`);
  start(path.join(root, ".conda/bin/python"), ["-m", "tests.fake_server"], path.join(root, "backend"), env);
  start(process.execPath, [next, "start", "-H", "127.0.0.1", "-p", web], front, env);
  for (const url of [site, `http://127.0.0.1:${apiPort}/api/health`]) await until(url, () => fetch(url).then((r) => r.ok, () => false));

  const p = await openPage(site, shots);
  const { text, count, click, js, last, ask, answered, shot, key } = p;
  const page = () => js("return document.documentElement.dataset.theme ?? ''");

  // --- start page
  await until("start page", () => count("[data-testid=drop]"));
  await until("no-database note", () => count("[data-testid=forgets]"));
  check("three example questions, sample button, author and GitHub link",
    (await count("[data-testid=examples] button")) === 3 && (await text("main")).includes("Try sample data") && (await text("footer")).includes("Built by Sayantan Sheet")
    && (await js(`return document.querySelector("footer a").href`)) === "https://github.com/SayantanSheet");
  const fonts = await js(`return document.fonts.ready.then(() => [...document.fonts].filter((f) => f.status === "loaded").map((f) => f.family.replaceAll('"', "")))`);
  check("Hindi and Bengali use the Noto fonts", ["IBM Plex Sans Variable", "Noto Sans Devanagari Variable", "Noto Sans Bengali Variable"].every((f) => fonts.includes(f)), fonts);
  await shot("1-start");

  const wrong = path.join(tmp, "macro.xlsm");
  writeFileSync(wrong, "x");
  await p.pick(wrong);
  await until("refusal", async () => (await text("[data-testid=page-error]")).includes("macros"));
  check("a refused file gives a card with a next step", (await text("[data-testid=page-error]")).includes("Excel can save"));

  // --- sample data
  await click("button", "Try sample data");
  await until("sample", () => count("[data-testid=profile]"));
  check("sample data: 4,000 rows, 10 columns", (await text("[data-testid=profile]")).includes("4,000 rows and 10 columns"), await text("[data-testid=profile]"));
  check("the old error is gone", (await count("[data-testid=page-error]")) === 0);
  await shot("2-ready");
  await click("[data-testid=examples] button", "month by month");
  await p.answered(0);
  await p.bars();
  check("the dips come from the table, May too", (await last("answer")).includes("It fell in February, May, June, August and November"), await last("answer"));
  await shot("3-line");
  await answered(await ask("Revenue by city"));
  const ticks = () => js(`return [...[...document.querySelectorAll("[data-testid=chart]")].at(-1).querySelectorAll(".xtick text")].map((e) => e.textContent)`);
  await shot("3-city");
  await until("the city chart", async () => (await ticks()).includes("Delhi"));
  const order = await ticks();
  check("bars of categories are sorted by value", order.join() === "Bengaluru,Kolkata,Mumbai,Delhi,Jaipur", order);
  await click("header button", "New topic");
  await answered(await ask("List every order once more"));
  const all = [...await js(`return [...document.querySelectorAll("[data-testid=card]")].at(-1).innerText.split("\\n")`)].join(" ");
  check("a cut table says so", all.includes("Showing 200 of 4,000 rows"), all.slice(-300));
  check("answers from the cache show no tokens", (await last("usage")).includes("answered from cache") && !(await last("usage")).includes("token"), await last("usage"));
  await js(`window.csv = null; window.make = URL.createObjectURL; URL.createObjectURL = (b) => { window.csv = b; return window.make(b); }; window.click = HTMLAnchorElement.prototype.click; HTMLAnchorElement.prototype.click = () => {}`);
  await js(`[...document.querySelectorAll("[data-testid=card]")].at(-1).querySelector("figure button").click()`);
  await until("the full CSV", () => js("return Boolean(window.csv)"));
  const lines = await js(`URL.createObjectURL = window.make; HTMLAnchorElement.prototype.click = window.click; return window.csv.text().then((t) => t.trimEnd().split("\\r\\n").length)`);
  check("the CSV has all 4,000 rows", lines === 4001, lines);

  const free = () => js(`const el = [...document.querySelectorAll("[data-testid=chart]")].at(-1); if (!el) return null;
    const box = (s) => [...el.querySelectorAll(s)].map((e) => e.getBoundingClientRect());
    return box(".ytick text").every((a) => box(".bartext, .barlayer text").every((b) => a.right <= b.left || a.bottom <= b.top || a.top >= b.bottom))
      && box(".bartext").every((a, i, all) => all.every((b, j) => i === j || a.right <= b.left || b.right <= a.left || a.bottom <= b.top || b.bottom <= a.top))`);
  await p.size(390, 844, true);
  await answered(await ask("हर शहर में कितना revenue रहा?"));
  await until("the Hindi city chart", async () => (await js(`return [...document.querySelectorAll("[data-testid=chart]")].at(-1)?.innerHTML ?? ""`)).includes("4.70 लाख"));
  await shot("3-phone-hindi");
  check("Indian digit groups", (await last("answer")).includes("4,69,764.06 (4.70 लाख)"), await last("answer"));
  check("bar labels don't cover the axis or each other on a phone", await free());
  await p.size(1280, 900);

  // --- own file
  await p.pick(csv);
  await until("own file", async () => (await text("[data-testid=file]")).includes("shop.csv"));
  check("changing the file starts a new chat", (await text("[data-testid=file]")).includes("4 rows × 5 columns") && (await count("[data-testid=turn]")) === 0 && (await count("[data-testid=chat]")) === 2);
  await click("[data-testid=file]");
  check("file details", (await text("dialog")).includes("Segment"));
  await key("Escape");
  await until("details closed", async () => !(await count("dialog")));

  await click("[data-testid=examples] button", "हर");
  const seen = new Set();
  let blocked = false;
  await until("answer", async () => {
    seen.add(await text("[data-testid=progress] [aria-current=step]"));
    blocked ||= await js(`return document.querySelector("textarea")?.disabled && /^\\d:\\d\\d$/.test(document.querySelector("[data-testid=elapsed]")?.innerText)`);
    return count("[data-testid=turn]");
  });
  check("live progress", seen.has("Writing code") && seen.has("Answer"), [...seen]);
  check("elapsed time, and no typing while working", blocked);
  check("Hindi answer", (await last("answer")).includes("बिक्री"));
  check("the key number is highlighted", (await last("key")) === "11,17,102.50 (11.17 लाख)", await last("key"));
  await p.bars();
  const drawn = await js(`return document.querySelector("[data-testid=chart]").textContent`);
  check("the chart uses lakh and not k", drawn.includes("लाख") && !/\d k|\dk/.test(drawn), drawn);
  const buttons = await js(`return [...document.querySelectorAll(".modebar-btn")].map((b) => b.dataset.title)`);
  check("no chart button that uploads data", buttons.length === 4 && !buttons.some((b) => /share|cloud|edit/i.test(b)), buttons);
  await shot("4-hindi");
  await js(`document.querySelector("[role=tab][aria-selected=true]").focus()`);
  await key("ArrowRight");
  check("tabs work with the arrow keys", (await js("return document.activeElement.innerText")).includes("Code") && (await count("pre")) === 1);
  await key("ArrowRight");
  check("the table shows lakh next to the number", (await text("td")).includes("लाख"));

  // --- dark mode
  await p.tab("Chart");
  await p.theme("dark");
  await until("dark", () => js(`return getComputedStyle(document.body).backgroundColor === "rgb(18, 20, 22)"`));
  check("dark mode follows the system", (await page()) === "");
  await p.bars();
  await shot("5-dark");
  await click("[data-testid=theme]");
  check("the switch overrides the system", (await page()) === "light");
  await p.theme("light");
  await click("[data-testid=theme]");
  check("dark by choice", (await page()) === "dark");
  await click("[data-testid=theme]");
  check("back to the system's theme", (await page()) === "");

  // --- follow-ups and topics
  await answered(await ask("Sales per region in 2017?"));
  check("filter chip", (await last("filters")).includes("Order Date: 2017"));
  await answered(await ask("Only for the consumer segment?"));
  check("a kept filter is marked", (await last("filters")).includes("Order Date: 2017 · kept from before"), await last("filters"));
  check("understood-as line", (await last("understood")).includes("Order Date: 2017"), await last("understood"));
  await shot("6-follow-up");

  await click("header button", "New topic");
  await until("divider", () => js(`const d = document.querySelector("[data-testid=topic]"); if (!d) return false; const r = d.getBoundingClientRect(); return r.top > 0 && r.bottom < innerHeight`));
  check("New topic shows a line on the visible part of the page", (await text("[data-testid=topic]")) === "New topic, earlier filters cleared", await text("[data-testid=topic]"));
  await until("focus", () => js(`return document.activeElement === document.querySelector("textarea")`));
  check("the question field says so too and is ready", (await js(`return document.querySelector("textarea").placeholder`)).startsWith("New topic"));
  await shot("7-new-topic");
  await answered(await ask("Only for the consumer segment?"));
  check("a new topic does not use the old filter", !(await last("filters")).includes("2017"), await last("filters"));

  // --- keyboard, retry, code
  await js(`document.querySelector("textarea").focus()`);
  await p.cdp("Input.insertText", { text: "Now a retry," });
  await key("Enter", 8);
  await p.cdp("Input.insertText", { text: "please" });
  check("Shift+Enter adds a line", (await js(`return document.querySelector("textarea").value`)) === "Now a retry,\nplease");
  const n = await count("[data-testid=turn]");
  await key("Enter");
  await answered(n);
  check("tries, tokens and time", /2 tries · [\d,]+ tokens · [\d.]+ s/.test(await last("usage")), await last("usage"));
  await p.tab("Code");
  check("the code of both tries, coloured", (await js(`return [...document.querySelectorAll("[data-testid=turn]")].at(-1).querySelectorAll("pre").length`)) === 2 && (await count("pre .text-code-text")) > 0);
  await js(`Object.defineProperty(navigator, "clipboard", { value: { writeText: async (t) => { window.copied = t; } }, configurable: true })`);
  await click("button", "Copy");
  check("copy gives the plain code", await js(`return window.copied === document.querySelector("pre").textContent && window.copied.includes("result = df['Nope'].sum()")`), await js("return window.copied"));
  await shot("8-code");

  // --- HTML stays text
  await answered(await ask("Show the html notes"));
  await p.bars();
  await p.tab("Table");
  check("HTML from the model is plain text", (await last("answer")).includes("<b>bold</b> <img src=x"), await last("answer"));
  check("HTML from the file is plain text", (await text("td")).includes("<img src=x onerror="));
  check("no image was created and nothing ran", (await count("main img, main b")) === 0 && !(await js("return document.title")).includes("HACKED"));
  check("the tab title names the chat", (await js("return document.title")).endsWith(" | DataMate"));

  // --- waits, refusals, limits
  const slow = await ask("wait a little");
  await until("countdown", () => count("[data-testid=wait]"));
  check("the wait for Groq is a countdown, not an error", /Continues by itself in 0:0\d/.test(await text("[data-testid=wait]")) && !(await count("[data-testid=error]")), await text("[data-testid=wait]"));
  check("the countdown is on the visible part, and the page has one scrollbar", await js(`const r = document.querySelector("[data-testid=wait]").getBoundingClientRect();
    return r.top > 0 && r.bottom <= document.querySelector("form").getBoundingClientRect().top && document.documentElement.scrollHeight <= innerHeight`));
  await shot("9-wait");
  await answered(slow);
  await answered(await ask("Tell me about the weather"));
  check("a refusal has a next step and no tabs", (await last("next-step")).includes("columns") && (await js(`return [...document.querySelectorAll("[data-testid=turn]")].at(-1).querySelectorAll("[role=tab]").length`)) === 0, await last("next-step"));
  await shot("10-refusal");
  const before = await ask("Please hit the limit");
  await until("limit message", () => count("[data-testid=error]"));
  const limit = await text("[data-testid=error]");
  check("friendly Groq limit with the time", /Ready again at about \d\d:\d\d, in 1[34]:\d\d/.test(limit) && limit.includes("Your chat is saved"), limit);
  check("no turn for it", (await count("[data-testid=turn]")) === before);
  await shot("11-limit");

  await p.cdp("Page.reload");
  await until("the same chat after a reload", async () => (await count("[data-testid=turn]")) === before);
  check("a reload opens the same chat again", true);
  await js(`window.csv = null; const real = URL.createObjectURL; URL.createObjectURL = (b) => { window.csv = b; return real(b); }; window.click = HTMLAnchorElement.prototype.click; HTMLAnchorElement.prototype.click = () => {}`);
  await js(`document.querySelector("[role=tab]").click()`);
  await click("button", "Download CSV");
  const file = await js(`HTMLAnchorElement.prototype.click = window.click; return window.csv.text()`);
  check("CSV download", file.includes("Region,Sales\r\n") && file.includes("West,725457.82"), file);

  // --- phone
  await p.size(390, 844, true);
  const narrow = () => js("return document.documentElement.scrollWidth <= innerWidth && document.querySelector('main').scrollWidth <= innerWidth");
  check("no sideways scrolling on a phone", await narrow());
  check("New topic has its name on a phone too", (await js(`return [...document.querySelectorAll("header button")].some((b) => b.innerText.includes("New topic") && b.checkVisibility())`)));
  const boxes = await free();
  check("chart labels don't cover the axis on a phone", boxes === true, String(boxes));
  await shot("12-phone");
  const phone = await js(`const el = [...document.querySelectorAll("[data-testid=chart]")].at(-1).getBoundingClientRect(); return el.height`);
  check("the chart fits on a phone", phone > 0 && phone <= 844, phone);
  await click("header button", "Open the chat list");
  check("the chat list opens as a drawer", (await count("dialog [data-testid=chat]")) === 2);
  await shot("13-phone-list");
  await key("Escape");
  await until("drawer closed", async () => !(await count("dialog")));
  await p.cdp("Emulation.clearDeviceMetricsOverride");

  // --- chats
  await click("aside button", "New chat");
  await until("fresh chat", async () => (await count("[data-testid=turn]")) === 0 && (await count("[data-testid=chat]")) === 3);
  check("New chat keeps the file", (await text("[data-testid=file]")).includes("shop.csv"));
  await click("[data-testid=chat]", "हर");
  await until("old chat", async () => (await count("[data-testid=turn]")) === before);
  check("an old chat opens again", true);
  for (let left = 3; left > 0; left--) {
    await js(`document.querySelector("[aria-label^='Delete chat']").click()`);
    check(`deleting asks first (${left})`, (await text("[data-testid=history]")).includes("Delete this chat and its file?") && (await js("return document.activeElement.innerText")) === "Cancel");
    await click("[data-testid=history] button", "Delete");
    await until("deleted", async () => (await count("[data-testid=chat]")) === left - 1);
  }
  await until("start page", () => count("[data-testid=drop]"));

  // --- messy data
  const messy = path.join(tmp, "messy.csv");
  writeFileSync(messy, "town,fee\nOakhaven,10\nOakhaven,20\nOAKHAVEN,30\nPellbrook,40\nPellbrook,5\n");
  await p.pick(messy);
  await until("messy profile", () => count("[data-testid=profile]"));
  await answered(await ask("Fees per town?"));
  check("a data note says that spellings were combined", /town has 2 spellings of "Oakhaven" \("OAKHAVEN"\); they were combined/.test(await last("data-note")), await last("data-note"));
  check("the total has all spellings", (await last("answer")).includes("60"), await last("answer"));
  await shot("16-data-note");
  await js(`document.querySelector("[aria-label^='Delete chat']").click()`);
  await click("[data-testid=history] button", "Delete");
  await until("start page again", () => count("[data-testid=drop]"));

  // --- about
  await click("footer a", "How it works");
  await until("about page", async () => (await text("h1")).includes("Every number"));
  const about = await text("main");
  check("about page: title and honest numbers", (await js("return document.title")) === "How it works | DataMate" && ["40/40", "14/16", "17/18", "19/20", "4/5"].every((x) => about.includes(x)));
  await shot("14-about");
  await p.size(390, 844, true);
  check("about page fits a phone", await js("return document.documentElement.scrollWidth <= innerWidth"));
  await shot("15-about-phone");

  const outside = p.requests.filter((u) => /^https?:/.test(u) && ![site, `http://127.0.0.1:${apiPort}`].includes(new URL(u).origin));
  check("the page contacts nobody else", outside.length === 0, outside);
  check("no errors in the browser console", p.problems.length === 0, p.problems);
  console.log(`\n${passed} checks passed. Screenshots: ${shots}`);
} catch (e) {
  console.error(String(e?.message ?? e));
  process.exitCode = 1;
} finally {
  await stop();
}
process.exit();
