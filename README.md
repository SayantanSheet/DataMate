# DataMate

An AI data analyst: ask questions about a CSV or Excel file in English, Hindi or Bengali.
Work in progress. Loading, sandbox, agent, evals, charts, follow-up questions and the web app are done; CI and learning notes are next. See [docs/DESIGN.md](docs/DESIGN.md).

## Setup (Linux)

    sudo apt install bubblewrap      # if `which bwrap` finds nothing
    bash scripts/install.sh          # everything stays inside this folder
    source scripts/activate.sh
    python -m datamate doctor        # checks the sandbox

    cp .env.example .env             # add your Groq key and MongoDB URI

    bash scripts/start.sh            # web app: http://127.0.0.1:3210 (Ctrl+C stops it)

The web app needs Node.js 20.9 or newer. The first start installs the page's packages and builds it.
It listens on this computer only (page 3210, API 8210) and has no login. Ports and addresses can be changed in `.env`.
"Try sample data" loads `samples/cafe_sales.csv`: 4,000 orders of a café chain that does not exist, made by `samples/make_cafe_data.py`.

On the command line:

    python -m datamate ask "data/Sample - Superstore.csv" "Which category made the most profit in 2017?" --show-code
    python -m datamate chat "data/Sample - Superstore.csv"      # follow-ups: "now only for the West region"
    python -m datamate chat book.xlsx --sheet 2                 # Excel: asks for the sheet if there are several
    python -m datamate profile "data/Sample - Superstore.csv"
    python -m datamate run "data/Sample - Superstore.csv" --code 'result = df["Profit"].sum()'

    cd backend && python -m pytest
    cd frontend && npm run typecheck && npm test && npm run build && npm run e2e

`npm run e2e` clicks through the page in headless Chrome with scripted answers, so it needs no Groq quota. It uses its own ports and build folder; a running DataMate is not disturbed.

Charts are saved in `outputs/charts/` and need Google Chrome or Chromium. If Chrome is missing, you still get the answer and the table.

## Evals

Questions with hand-written pandas answers, graded in code:

- DEV, 40 single questions: 40/40. HELD-OUT, 18 questions, run once: 17/18 ([report](docs/evals/phase3.md)).
- DEV, 16 follow-up turns in 6 conversations: 14/16, then 16/16 after a fix made for the two failures ([report](docs/evals/phase4.md)).

    cd backend && python -m evals run dev --label my-run && python -m evals report dev my-run

The held-out set v2 uses synthetic data (`cd backend && python -m evals.make_v2_data`) and stays unused until Phase 6.

## Data

The datasets are not in this repository. Download them from Kaggle into `data/`:

- Main: [vivek468/superstore-dataset-final](https://www.kaggle.com/datasets/vivek468/superstore-dataset-final),
  saved as `data/Sample - Superstore.csv`. It has no clear licence, so it must not be redistributed.
- Second: [rohitsahoo/sales-forecasting](https://www.kaggle.com/datasets/rohitsahoo/sales-forecasting),
  saved as `data/train.csv`. Kaggle lists it as GPL 2.
- Third, only for the held-out eval: [Palmer Penguins](https://github.com/allisonhorst/palmerpenguins), CC0 (public domain):
  `curl -L -o data/penguins.csv https://raw.githubusercontent.com/allisonhorst/palmerpenguins/main/inst/extdata/penguins.csv`

Tests that need these files are skipped when they are missing.
