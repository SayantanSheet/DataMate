# DataMate

[![CI](https://github.com/SayantanSheet/DataMate/actions/workflows/ci.yml/badge.svg)](https://github.com/SayantanSheet/DataMate/actions/workflows/ci.yml)

DataMate is an AI data analyst. Upload a CSV or Excel file and ask about it in English, Hindi or Bengali. A language model writes the pandas code, the code runs in a locked sandbox, and **every number in the answer must come from code that ran**.

![A question about the months of 2025, with the answer and a line chart](docs/screenshots/english.png)

| Hindi, with lakh and crore | The code behind an answer |
|---|---|
| ![Hindi answer with a bar chart](docs/screenshots/hindi.png) | ![Code tab](docs/screenshots/code.png) |

The pictures show the included sample data: a café chain that does not exist.

## How it works

**The agent (LangGraph)**
1. Code profiles the file: column types, date formats, statistics.
2. The model sees the profile and a few sample rows, never the whole file, and writes a short pandas program.
3. The program is checked and runs in the sandbox. After an error or an empty result, the model gets the reason and tries again, at most 3 tries.
4. The model puts the result into words, and code checks those words.

**The sandbox.** Code written by a model is untrusted, so it has to pass every layer:
- **AST check:** only an allowed list of Python. No files, network, system access or `_private` attributes.
- **bubblewrap:** its own container without network, home folder or secrets, with one read-only copy of the file.
- **Limits:** 10 seconds, 1 GB of memory, limited processes, files and output (rlimits, plus a cgroup where systemd is available).
- **Plain results:** only size-limited JSON or CSV text comes back, never pickles.

If bubblewrap is missing, nothing runs.

**Locks in code.** A prompt is advice; code is the lock:
- **Numbers:** a number that is not in the result or the question is rejected, in all three languages.
- **Messy names:** "Oakhaven" and "OAKHAVEN" are combined before the code runs, and a data note under the answer says so. Your file is never changed.
- **Filters:** "only for the West region" keeps the year from the question before. If the model forgets it, code puts it back and says so.
- **Trends:** "rose", "fell", "highest" and "lowest" are checked against the table. If they are wrong, code writes the sentence.
- The filters and the code are shown under every answer.

**Also:** interactive charts, follow-up questions, full results as CSV (up to 20 MB, protected against spreadsheet formulas), light and dark mode, phone layout.

**Built with** Python, LangGraph, pandas, FastAPI, MongoDB, Next.js, TypeScript, Tailwind CSS, Plotly, and gpt-oss-120b on Groq.

## Evaluation

The reference answers are pandas code, and the grading is code too. No model judges another model. All questions were answered by `gpt-oss-120b`.

| Set | Score | What it is |
|---|---|---|
| DEV, single questions | 40/40 | Used to improve DataMate, so a high score is expected. First run: 39/40 |
| DEV, follow-up turns | 14/16 before a fix | The model forgot the year twice. After the fix 16/16, but on the same questions |
| HELD-OUT | **17/18** | Run once. The failure was a sandbox bug, fixed later |
| HELD-OUT v2, single questions | **19/20** | Run once on the final version, with messy fictional data |
| HELD-OUT v2, conversations | **4/5** (12/15 turns) | Same run. Every turn must be right |

Please read these numbers with care:
- **The sets are small.** For 19/20 the 95% interval is about 76% to 99%; for 4/5 it is 38% to 96%.
- **The questions were drafted with an AI coding assistant**, the same one that helped to build DataMate. They were not written by outside users.
- **The failed v2 conversation is a real mistake:** "Oakhaven", "oakhaven" and "OAKHAVEN" were not added together, so the total was too low, without a warning.
- **The failed v2 single question** is a too strict reference answer. The score stays as measured.
- One of the first held-out files comes from the same shop as the DEV data.

**After v2.** The v2 run found two weak spots. Both are fixed now, and **the official scores stay 19/20 and 4/5**:
- Different spellings of one name are now combined, with a note. The failed conversation now gives the right totals in all three turns. That is a check of the fix on a known question, not a new score.
- "Filters used" missed some date ranges. It now names them, for example "January–March".

Reports: [v2](docs/evals/phase6.md), [first held-out set](docs/evals/phase3.md), [follow-ups](docs/evals/phase4.md).

## Limitations

- One file or sheet at a time; it can't join files.
- The locks prove that a number was computed. They can't prove that the question was understood, so check the filters and the code.
- Only spellings that differ in upper/lower case or spaces are combined. Typing mistakes ("Oakhavn") are not. Exact copies of rows are counted unless you ask otherwise; a note says so.
- "Filters used" is read from the code. For an unusual condition it can only say "see the code", and it may miss one. The Code tab always shows what really ran.
- The profile, a few sample rows and small results are sent to Groq. Emails and phone numbers are hidden unless you ask for them. Don't upload data that must not leave your computer.
- Built for one person on one computer. There is no login.
- Linux only, because of bubblewrap. Files up to 50 MB; very large ones can hit the 10-second limit.
- Groq's free plan has daily and per-minute limits.
- Chats are stored in your MongoDB. Deleting a chat deletes its file, memory and cached model replies. If another chat uses the same file, the replies stay until that chat is deleted too. Cached replies expire after 30 days in any case.

## Run it

You need Linux, conda, Node.js 20.9 or newer, a free [Groq key](https://console.groq.com) and a [MongoDB](https://www.mongodb.com/atlas) address.

```bash
sudo apt install bubblewrap
bash scripts/install.sh          # conda env and caches, all inside this folder
source scripts/activate.sh
python -m datamate doctor        # checks the sandbox

cp .env.example .env             # fill in GROQ_API_KEY and MONGODB_URI
bash scripts/start.sh            # http://127.0.0.1:3210, Ctrl+C stops it
```

It listens on this computer only. Click **Try sample data** to start. Ports can be changed in `.env`.

There is also a command line:

```bash
python -m datamate ask samples/cafe_sales.csv "Which city had the highest revenue in 2025?" --show-code
python -m datamate chat samples/cafe_sales.csv
```

**Tests** need no API key and no quota:

```bash
cd backend && python -m pytest
cd frontend && npm run typecheck && npm test && npm run build
cd frontend && npm run e2e       # clicks through the page in headless Chrome
```

## Data and licences

- **Sample data:** `samples/cafe_sales.csv` is fictional, made by `python samples/make_cafe_data.py`. MIT, like the code.
- **`Sample - Superstore.csv` is not included.** Its licence on Kaggle is unknown, so it must not be passed on. Download it from [vivek468/superstore-dataset-final](https://www.kaggle.com/datasets/vivek468/superstore-dataset-final) into `data/`. Only the DEV eval needs it.
- **`train.csv`** (held-out eval): [rohitsahoo/sales-forecasting](https://www.kaggle.com/datasets/rohitsahoo/sales-forecasting), listed as GPL 2. Not included; save it in `data/`.
- **Palmer Penguins** (held-out eval): [allisonhorst/palmerpenguins](https://github.com/allisonhorst/palmerpenguins), CC0. Not included:
  `curl -L -o data/penguins.csv https://raw.githubusercontent.com/allisonhorst/palmerpenguins/main/inst/extdata/penguins.csv`
- **Bike-hire data** (held-out v2): fictional, made by `cd backend && python -m evals.make_v2_data`.

Tests that need a missing file are skipped.

More: [design](docs/DESIGN.md), [what I learned](LEARNING.md), [eval reports](docs/evals).

## License

[MIT](LICENSE)
