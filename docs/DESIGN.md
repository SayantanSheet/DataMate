# DataMate: Phase 0 design

Approved on 2026-12-23, with the owner's notes included below. Phases stop for review; no push until asked.

## Decisions
1. **"Most sold" means units (Quantity) when the file has it, otherwise sales value.** The choice matters: in Oct-Dec 2017, "Staples" leads by units (34) and the Canon imageCLASS 2200 copier leads by sales (21,699.94). The answer says which measure it used.
2. **"Last three months" counts back from the newest date in the file, not today.** That is Oct-Dec 2017 in the main file and Oct-Dec 2018 in `train.csv`. The answer states the dates used.
3. **`train.csv` is the same sales data moved one year later, not independent data.** All 9,800 rows match the main file by Row ID, product and sales, and the order dates I could pair are one year later. It is still a useful test: opposite date format, different encoding, no profit columns, and the right answer for "2017" differs. So it is kept as a robustness test, and Phase 3 adds a genuinely different dataset.
4. **Groq allows 100 requests a day and 8,000 tokens a minute per model** (read from your key's live headers). A normal question takes 2 calls. The standard eval grades the executed result and skips the answer-writing call, so 50 questions plus retries should fit in one day on one model (the 5-10 extra questions make this tighter; the run can resume the next day), if ClipMate isn't using the same quota. Checking the answer text too needs a second day or a second model.

## Environment check
- System Python is 3.14.4; the project gets its own 3.12, like ClipMate. Node is 24.22.3. The machine has 16 cores and 14 GB RAM.
- Disk: `/` has 2.8 GB free, `/workspace` has 20 GB free. I estimate 1-2 GB for the whole project.
- Atlas is reachable (MongoDB 8.0) and there is no `datamate` database yet. Existing databases use about 219 MB, so the LLM cache gets an expiry date.
- The Groq key works. `gpt-oss-120b`, `gpt-oss-20b` and `qwen3.8-27b` are all available. Both checks used ClipMate's `.env`.
- bubblewrap 0.11.1 is already installed and works without root.

## Data profile: main file (`data/Sample - Superstore.csv`)
- 9,994 rows, 21 columns, 2.3 MB. One row is one product line: 5,009 orders, 793 customers, 1,850 product names.
- Your example works: Technology made the most profit in 2017, 50,684.26.
- Totals: sales 2,297,200.86, quantity 37,873, profit 286,397.02 (12.5% of sales).
- Profit by year: 49,543.97 (2014), 61,618.60 (2015), 81,795.17 (2016), 93,439.27 (2017).
- Order dates run from 2014-01-03 to 2017-12-30; ship dates run to 2018-01-05.
- **Encoding is Windows-1252, not UTF-8 or latin-1.** UTF-8 fails. Latin-1 gives no error but turns 86 curly quotes into invisible control characters. The common detection library `charset-normalizer` picked cp1250, which is also wrong here (it garbles characters such as "¾" and "à").
- **Dates are M/D/YYYY**, the opposite of `train.csv`. 5,952 order dates have a day above 12, which proves the order.
- 1,871 rows lose money, 156,131.29 in total. Tables, Bookcases and Supplies lose money overall.
- Discount is a rate from 0 to 0.8, so it is averaged, never summed. The answer says whether the average is per row or weighted by sales.
- Nothing is missing. 1 row is an exact duplicate apart from Row ID; it is reported and kept.
- 225 rows have non-breaking spaces in Product Name, which makes text filters miss. The loader turns them into normal spaces and reports it.
- In 7 rows the year inside the Order ID differs from Order Date. Order Date is used.
- 32 Product IDs map to more than one name, so "product" means Product Name unless asked otherwise.
- 57 city names occur in more than one state, so city questions group by city and state.
- Postal Code lost its leading zero in 438 rows. It is treated as text.
- Licence: the file size matches Kaggle's `vivek468/superstore-dataset-final` exactly. You saw "Unknown"; Kaggle's API says "Other (specified in description)". Neither clearly allows sharing, so the README only links to the download page.

## Loader rules (both files)
- **Encoding:** check for a byte-order mark, then strict UTF-8. If that fails and the bytes 0x80-0x9F appear, use Windows-1252; otherwise latin-1. Bytes alone can't fully prove an older encoding, so the profile shows the choice, the evidence and sample non-English text, and you can override it with `--encoding`.
- **Dates:** test day-first and month-first on every row. If both fit, the agent asks instead of guessing.
- **File names:** spaces and dashes are safe because paths are never passed through a shell. The sandbox copy always has a fixed name, `/data/input.csv`. On the command line, use quotes: `python -m datamate ask "data/Sample - Superstore.csv" "question"`.

## Data profile: second file (`data/train.csv`)
- 9,800 rows, 18 columns, 2.1 MB, UTF-8. 4,922 orders, 793 customers. No Quantity, Discount or Profit.
- Order dates run from 2015-01-03 to 2018-12-30; ship dates run to 2019-01-05. Total sales are 2,261,536.78.
- **Dates are text in DD/MM/YYYY.** A wrong month-first guess would corrupt answers without an error, so the loader detects the format from all rows.
- Postal Code: 11 missing (all Burlington, Vermont), and 429 lost their leading zero.
- 1 row is an exact duplicate apart from Row ID. It is reported, not removed.
- 32 Product IDs map to more than one name, as in the main file. "Most sold" means sales value here.
- Licence: Kaggle lists `rohitsahoo/sales-forecasting` as GPL 2, and its file size matches yours exactly. Data stays out of git.

## Sandbox: options and recommendation
- **AST allowlist only:** fast, with clear errors for the retry loop, but Python has too many ways around it. Not a wall by itself.
- **Separate process + rlimits:** stops loops and memory bombs, but the code can still read your files and use the network.
- **bubblewrap:** no network, and only the mounted folders exist. It needs separate CPU and memory limits.
- **Docker:** ruled out by disk. **RestrictedPython / WASM:** awkward with pandas.
- **Recommended: AST check, then bubblewrap, then limits.** The AST check gives early feedback; bubblewrap is the real wall. If bubblewrap is missing, DataMate refuses to run code.
- I tested it here: network unreachable, `/home` and `/workspace` invisible, data read-only, 26 ms start for plain Python. A memory bomb and an endless loop were both killed with nothing left running.
- Limits: 10 s wall time, CPU and memory rlimits, a cgroup cap on memory and process count where systemd offers it, a cap on output size, and a minimal environment for the whole chain, including bubblewrap itself: `--clearenv` alone is not enough, because `/proc/1/environ` shows what bubblewrap was started with.
- Allowed imports: pandas, numpy, math, datetime, statistics. Python itself may also load `time` and `_strptime` when a date is formatted; the generated code can't import them. No chart library is needed, because our own code builds the charts.
- Blocked names: os, sys, subprocess, socket, shutil, pathlib, importlib, ctypes, pickle, open, eval, exec, compile, `__import__`, globals, locals, vars, getattr/setattr/delattr, and any attribute starting with `_`. Also blocked: `str.format`, `df.eval`/`query`, and pandas/numpy file readers and writers.
- The code gets a DataFrame copy called `df` and can write only to one temporary output folder.
- **If bubblewrap can't be used:** DataMate refuses to run generated code. The AST check and rlimits alone don't stop file reads or network access, so there is no silent weaker mode. Fix: `sudo apt install bubblewrap`.
- The uploaded file is copied and parsed inside the sandbox too, so a malicious Excel file never reaches the main process. Results come back as size-limited JSON, never pickle.
- Remaining risk: a Linux kernel bug could break out. That is acceptable for a local app, not for a public one.

## Agent graph (LangGraph)
- `profile` (code): schema, 3 sample rows, stats, and distinct values of small columns. Cached per file.
- `write_code` (LLM): returns JSON with one of `code`, `clarify` or `cannot_answer`, plus assumptions and, in a conversation, the follow-up written out as a full question.
- `check_code` (AST) -> `run_code` (sandbox) -> `check_result` (code): empty result, NaN, wrong shape, filter values that don't exist.
- Any failure -> `write_code` with the error, up to 3 tries in total. A retry sees the failing line, is told if it repeated the same code, and uses a higher temperature. After that it says honestly that it failed and shows the last code.
- `write_answer` (LLM): sees at most 20 result rows, answers in the user's language and may propose a chart.
- `check_numbers` (code): every number must match the result or the question, allowing for rounding, %, lakh/crore and Hindi/Bengali digits. One rewrite, then a plain answer built by code.
- `check_answer` also rejects an answer in the wrong script. When the code chose the period ("last three months"), code adds the exact dates to the answer.
- `clarify` and `cannot_answer` go straight to the end, with the reason and the available columns.
- Memory: MongoDB checkpointer, one thread per session, kept for 30 days. A follow-up sees the last 4 turns: question, code and the first 5 result rows (contacts hidden). Another file or sheet starts a new conversation.
- A follow-up is always computed again; earlier results are not accepted as a source of numbers. Numbers the user typed earlier in the session are.
- The model also writes the follow-up as a full question, and the user sees it ("understood as: ..."). Code drops it if it brings in a number nobody mentioned, and it can't unlock hidden contacts: only the user's own words can.
- **Filters stay in force** (`agent/filters.py`, `carry.py`, `wording.py`). The prompt asks for this, but the model forgot a year in 2 of 16 DEV turns, so code checks it:
  - It reads the filters of the previous and the new code from their syntax trees: any column, `==`, ranges, `isin`, text search, dates by year, month or range, and "top N".
  - A filter that is missing is put back as a visible line `df = df[...]` in front of the new code. A new value replaces the old one of the same column; "and in 2016?" after January to March 2017 means January to March 2016.
  - It stays out if the user removes it ("all years", "overall", "ignore the region", also in Hindi and Bengali), if the new question groups by that column, or if the question is a complete new one. The answer then says so ("This covers all years.").
  - What code can't repair (a typed value is not used, old and new value together, "top 3" lost) goes back to the model once. If a filter still can't be applied, the answer says that.
  - The chat shows the filters read from the code that ran ("filters used: ..."), not what the model says it did.
  - Limits: removal and follow-up wording are word lists, so unusual phrasing can be missed. A complete question without "and", "only" or similar counts as a new topic.
- Lakh/crore: for Hindi and Bengali answers, code adds "(22.97 लाख)" after numbers of 1 lakh or more, after the number check. English letters ("Hinglish") count as English here.
- Models: `gpt-oss-120b`, then `qwen3.8-27b`, then `gpt-oss-20b`. Tokens are recorded per question and per model.
- Prompt injection: cells go in as escaped, shortened, labelled data. The real lock is that the LLM has no tools and its code only runs in the sandbox.
- Privacy limit: sample and result rows do go to Groq. Emails and phone numbers are masked; names are not.
- Known limit: the number check cannot catch a correct number attached to the wrong label, so the result table is always shown.

## Charts (built in Phase 4)
- **Plotly figures as JSON, built by our code, not by the LLM** (`agent/charts.py`). The LLM proposes type (line, bar, scatter), x, y and an optional colour, in the same reply as the answer, because only then are the real result columns known.
- Code checks the proposal: the columns exist in one result table, y is a number, x fits the type, no repeated or empty names, 2 to 25 bars, 3 or more ordered points for a line, few colours, table not cut off. A bad proposal is dropped; the answer is not affected.
- Rows sorted by month, quarter or weekday name as text are put in calendar order by code; otherwise April comes first and the line shows a false trend.
- Every drawn value comes from the result table. Cell text is escaped, because Plotly reads some HTML.
- The web app will draw the same JSON. For the CLI, kaleido saves a PNG with the installed Chrome: its own sandbox on, extensions off, network pointed at a dead proxy, no MathJax download. Without Chrome the answer still comes, with a note.
- Hindi and Bengali need the Noto Sans fonts (`fonts-noto-core` on Ubuntu).

## Web app (built in Phase 5)
- **Local only:** the API listens on 127.0.0.1:8210 and the page on 127.0.0.1:3210; ClipMate uses 8000 and 3000. There is no login, so other websites open in the same browser must be kept out: CORS allows only our page, every change with another `Origin` is refused, and so is any other `Host` name (DNS rebinding).
- **Upload** (`api/files.py`): the raw file is the request body, counted while it arrives, 50 MB at most. The type is decided by the bytes, not by the name. For .xlsx the zip directory is checked before anything is unpacked: total size, ratio, number of parts, macros, workbook type. The file gets a random name in `data/uploads`; the user's name is only shown as text. Reading happens in the unchanged sandbox.
- **Progress** comes as server-sent events from one POST. If the page is closed, the question still finishes and is in the history. One question runs at a time.
- **Chats** are in MongoDB: `sessions`, `questions` and the checkpointer collections. Each topic of a chat has its own memory thread, so "New topic" really knows nothing of the old filters. Deleting a chat deletes its threads, questions, cached profile and file. Cached model replies are found only by a hash of the prompt, so they stay until they expire (30 days).
- The memory of a chat also expires after 30 days. The history stays, and the next question then starts a new topic and says so.
- **No HTML from the model or the file:** the page uses only React text; Plotly labels are escaped by our code. A content security policy lets the page talk to the local API and nothing else.
- **Plotly's toolbar** has a fixed list of buttons, because this version adds "Share chart", which uploads the data to plotly.com.
- **Look:** own components on Tailwind tokens with a light and a dark value each; IBM Plex Sans and Mono, Noto Sans Devanagari and Bengali, all served by the page itself. A unit test checks the contrast of every text colour in both themes. Added packages: the fonts and `lucide-react` (icons).
- **Numbers in the answer** are marked only if they are values of the result. With one or two, the first is highlighted; in a longer list all are bold and none is singled out.
- **New chat** copies the file, so every chat owns its file and deleting one never breaks another.
- **Addresses** come from `DATAMATE_...` settings (`.env.example`). For a deployment the allowed page and host names must be named; `*` is refused, because there is no login.
- **CSV download:** text cells that start with `=`, `+`, `-` or `@` get an apostrophe, so a spreadsheet can't run them as formulas.
- For Hindi and Bengali, code computes the axis steps and labels in lakh or crore; the drawn values are unchanged.
- **Limit:** the sandbox still stops after 10 s. A simple 49 MB file with 1.2 million rows took 8.4 s here, so a wider or more complicated one near 50 MB may be refused as too slow.
- **Tests:** the API with a fake model and the real sandbox (`tests/test_api.py`), the page in headless Chrome with scripted answers (`frontend/e2e/check.mjs`).

## Evals (built in Phase 3)
- **DEV, 40 questions** on the main file (28 English, 8 Hindi, 4 Bengali). Its failures may be studied, and prompts may be changed because of them.
- **HELD-OUT, 18 questions:** 10 on `train.csv` (7 English, 2 Hindi, 1 Bengali) and 8 on Palmer Penguins (CC0; 6 English, 1 Hindi, 1 Bengali). Run once, at the end; the runner refuses a second run. No prompt is changed because of it.
- **Written first:** all questions and references were committed before the first run (`06f5a5b`). They are hand-written pandas on data read without DataMate's loader, so a loader mistake shows up as a failure.
- **Graded in code, no LLM judge:** whole numbers exactly, other numbers with a tolerance, names as a set or in order if the question asks for an order, and "the file can't answer this" where a column is missing. What counts is what the user sees: if a lock replaced the text by the table, the question fails as "lock rejection" even if the table is right.
- **Follow-ups (Phase 4):** 6 conversations with 16 turns were added to DEV, written before the follow-up prompt. A conversation passes only if every turn is right.
- **HELD-OUT v2 (prepared, not run):** 20 tricky questions on synthetic bookings of a fictional company (`evals/make_v2_data.py`, fixed seed), so the model can't have seen the data: rows exported twice, town names typed in different ways, two members with one name, missing values, a first year that starts in April. The runner refuses it until Phase 6. 5 conversations (15 turns) on the same data were added before the filter code was written: month range, town, members only, bike type, top 3, and filters that the user clearly removes.
- **One pinned model per run.** When its quota is used up the runner waits and continues; it never changes the model silently. `--fallback` allows other models and marks their rows.
- **Honest costs:** replies are cached by exact prompt; a reused reply counts with its original tokens and seconds. Waits for the rate limit are not part of the answer time.
- **Limits:** with 40 questions one answer is 2.5 points, with 18 it is 5.6. The model is not fully deterministic, so a change of one or two questions may be noise. `train.csv` is the same shop with shifted dates, so it tests date formats and missing columns more than a new domain. Penguins is a famous dataset the model has probably seen, although its numbers must still come from executed code.
- Prompts contain no column names of the test files; a test checks this for the shop files.

## Folders
- `backend/datamate/`: `data/` (load, profile), `sandbox/` (AST check, bwrap, runner), `agent/` (graph, prompts, locks), `llm/`, `store.py`, `api/`, `cli.py`
- `backend/tests/`, `backend/evals/`, `frontend/`, `samples/`, `scripts/`, `docs/`
- Ignored by git: `data/`, `.env`, `.conda/`, `.cache/`, `temp/`, `uploads/`

## Install commands (start of Phase 1)
`scripts/activate.sh` and `scripts/install.sh` are adapted from ClipMate, including the guard that stops if `/` drops below 1 GB. The installer runs:

    source scripts/activate.sh
    conda create -y -p .conda -c conda-forge --override-channels python=3.12
    source scripts/activate.sh
    pip install --no-cache-dir "pandas>=2.3,<3" "numpy>=2,<3" "openpyxl>=3.1" \
      "langgraph>=1.3,<2" "langgraph-checkpoint-mongodb>=0.5,<0.6" "groq>=1.7,<2" \
      "pymongo>=4.18.2,<5" "pydantic>=2.13" "python-dotenv>=1.0" "fastapi>=0.135" \
      "uvicorn>=0.30" "python-multipart>=0.0.9" "httpx>=0.27" "pytest>=8" "pytest-asyncio>=0.24"
    pip install --no-cache-dir --no-deps -e backend

- pandas stays on 2.x because models have seen far more 2.x code than 3.x.
- You create `.env` with `GROQ_API_KEY`, `MONGODB_URI` and `MONGODB_DB=datamate`; it is needed from Phase 2.

## Phase 1
- Build the loader, the profiler and the sandbox runner.
- Loader tests on small made-up files: UTF-8, Windows-1252 and latin-1 text, both date orders, ambiguous dates, and a file name with spaces and a dash.
- Security tests: forbidden import, reading outside the copy, network, endless loop, memory bomb, writing outside the output folder, injection cell, and escape tricks such as `().__class__.__bases__[0].__subclasses__()`. Each attack is also run with the AST check off, to prove bubblewrap stops it alone.
- Done when all tests pass and `profile` reproduces the numbers above for both files. Commit, then stop for your review.

## CI and the sandbox
- **Problem:** Ubuntu 23.10 and later can block unprivileged user namespaces through AppArmor (`kernel.apparmor_restrict_unprivileged_userns=1`). bubblewrap needs them, so on GitHub's runners it may be missing or fail with a permission error.
- **Plan A, preferred:** run the real sandbox tests in CI. Install bubblewrap with apt, then allow it on the throwaway runner with `sudo sysctl -w kernel.apparmor_restrict_unprivileged_userns=0`. This lowers a protection, so it is only for CI, never for a user's machine. `python -m datamate doctor` runs next and must succeed.
- **Plan B, if A stops working:** skip only the tests that start bubblewrap, with the reason shown in the test summary. AST, loader, agent and number-check tests still run. A skip must be requested with an explicit setting; by default a missing sandbox is a failure, so tests can't disappear unnoticed.
- The two cgroup tests may be skipped on runners without a systemd user session. The rlimit memory test still runs there.
- Plan A works on GitHub: `doctor` succeeds, and the sandbox tests run for real, including the cgroup tests.
