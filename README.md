# SpamSentinel

A web app that helps community moderators triage spam accounts. A moderator checks one account, or uploads
a CSV of accounts, and gets a spam score for each with the reasons behind it. They then review the queue
(Spam, Genuine or Escalate), export their decisions, and tune the score cutoff for their own community.
It serves the scikit-learn model built in assignment A2 (COS30049, Group 03).

- **Front end:** React 18 and TypeScript (Vite), TanStack Query, Plotly charts.
- **Back end:** FastAPI, SQLAlchemy (SQLite by default), JWT sign-in.
- **Model:** logistic regression on 38 account features, loaded from `models/spamsentinel_final.joblib`.

Docs: [API reference](docs/api.md) | [Model guide](docs/MODEL.md) | [Design system](docs/design-system.md) |
[A2 pipeline](docs/A2-pipeline.md)

## What you need

| Tool | Version | Why that version |
| --- | --- | --- |
| Python | 3.12 | The model file was saved with scikit-learn 1.9.1 on Python 3.12 and may not load on others |
| Node.js | 22 (npm 10) | Vite 8 and the test runner need a current Node |

About 1 GB of disk for the Python packages and the front end packages. No GPU and no internet access are
needed to run the app after the packages are installed.

## Layout

```
backend/    FastAPI app (app/), tests (tests/), requirements.txt
frontend/   React app (src/), browser tests (e2e/), package.json
ml/         A2 pipeline; ml/spamsentinel_ml is the feature code the back end imports; tests in ml/tests
models/     model files and registry.json (the list of model versions)
dataset/    the A2 data package behind the final model (no tweets, names or real account IDs)
scripts/    run_tests.py (every test area), build_a3_zip.py (the Canvas ZIP), their tests
docs/       api.md, MODEL.md, testing.md, design-system.md, A2-pipeline.md, screenshots
.env.example   the settings the back end reads
```

## Install

Run these from the folder that holds this README. Commands are shown for Windows PowerShell and for
macOS or Linux (bash); pick one set.

### 1. Back end

Set `PYTHONNOUSERSITE=1` first. If packages are installed for your user (a "user site"), pip can find them
and remove or upgrade them while installing into the virtual environment; this setting stops pip from
looking there, so the install only touches the new environment.

```powershell
# Windows PowerShell
$env:PYTHONNOUSERSITE = "1"
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
```

```bash
# macOS / Linux
export PYTHONNOUSERSITE=1
python3.12 -m venv .venv
.venv/bin/python -m pip install -r backend/requirements.txt
```

`backend/requirements.txt` pins every package, including `scikit-learn==1.9.1`.

### 2. Front end

```bash
cd frontend
npm install
```

## Settings (`.env`)

All settings are optional; the defaults suit local development. To change one, copy `.env.example` to `.env`
in this folder and edit it. The back end does not read `.env` by itself; start it with `--env-file ../.env`
(see [Run](#run)). Real environment variables work too and win over the file.

| Setting | Default | Meaning |
| --- | --- | --- |
| `DATABASE_URL` | `sqlite:///.../backend/app.db` | Where users, checks, batches and decisions are stored. Any SQLAlchemy URL |
| `JWT_SECRET` | a built-in development secret | Signs sign-in tokens. **Required outside development**: set a long random string, because the built-in secret is public |
| `ACTIVE_MODEL` | first passed version in the registry | The model version served until an admin switches it (an id from `models/registry.json`). A version saved by an admin switch is stored in the database and takes precedence over this variable |
| `REGISTRY_PATH` | `models/registry.json` | The registry file listing model versions; model files are read from the same folder. Change it only to use another registry, as the promotion check (`ml/scripts/check_model.py`) does when testing a candidate |
| `CORS_ORIGINS` | `http://localhost:5173` | Comma-separated browser origins allowed to call the API |
| `DEMO_PASSWORD` | `spamsentinel-demo` | Password of the demo account |
| `LLM` | `on` | The optional LLM second opinion; `off` switches it off. With it on but no GPU, packages or adapter, the app runs as usual and says why the LLM is unavailable |
| `LLM_ADAPTER` | `models/llm_lora_pooled_text` | Folder of the fine-tuned LLM adapter (see [Optional: the LLM second opinion](#optional-the-llm-second-opinion)) |
| `LLM_PRELOAD` | `on` | Load the LLM in the background at start-up (about 30 seconds); `off` loads it on the first request instead |

## Run

Start the two halves in two terminals, both from this folder.

**Back end** (port 8000):

```powershell
cd backend
$env:PYTHONNOUSERSITE = "1"
..\.venv\Scripts\python.exe -m uvicorn app.main:app --port 8000
```

```bash
cd backend
PYTHONNOUSERSITE=1 ../.venv/bin/python -m uvicorn app.main:app --port 8000
```

Add `--env-file ../.env` to use a `.env` file. Without a `JWT_SECRET` the back end prints one line, `JWT_SECRET is not set; using the development secret`; that is expected for local use and is the only message it prints at start-up. On the first start the back end creates the database
(`backend/app.db`), the demo account and a demo batch. Check it at <http://localhost:8000/api/health>; the
interactive API pages are at <http://localhost:8000/docs>.

**Front end** (port 5173):

```bash
cd frontend
npm run dev
```

Open <http://localhost:5173>. The dev server forwards `/api` to the back end on port 8000.

### Demo account

Sign in as **`demo`** with password **`spamsentinel-demo`** (or the value `DEMO_PASSWORD` had when the demo
user was first created: it only applies then, so delete `backend/app.db` and restart to change it). It is an
admin, so it can switch the active model on the Insights page, and it has a ready-made Demo batch of 40
made-up accounts on the Dashboard. You can also create your own account on the sign-in page.

### Try it

1. **Check one account:** on *Check*, load a sample account (or type a profile and paste tweets) and press
   Check. The score, label and the features that pushed it are shown. For a check made from a profile and
   tweets, *Ask the LLM* gives a second opinion from the fine-tuned LLM, when this machine can run it
   (see [Optional: the LLM second opinion](#optional-the-llm-second-opinion)).
2. **Check a batch:** on *Batch*, upload a CSV with one column per model feature (the Help page and
   `GET /api/model` list them; `account_ref` is an optional label). To make a test file from the data
   package, run this from the top folder (use `.venv/bin/python` on macOS or Linux):
   `.venv\Scripts\python.exe -c "import pandas as pd; pd.read_csv('dataset/spamsentinel_final_data.csv').sample(200, random_state=1).to_csv('test-batch.csv', index=False)"`.
   Rows with a bad value are listed and skipped.
3. **Review:** open an account in the queue and choose Spam, Genuine or Escalate, with optional notes.
4. **Export:** download the review CSV, or the retraining CSV of the decided accounts.
5. **Tune:** on *Insights*, upload a labelled CSV (a `label` column, 0 or 1) to get a suggested cutoff.
   A saved cutoff applies to new checks and to batches scored after the change; a batch already scored keeps
   the band it was scored with.

Uploaded files are CSV only, at most 4 MB. Batches are deleted at the first request after they are 24 hours
old, and at server start.

### Troubleshooting

- **The back end stops at start with "backend/app.db was created by an older version; delete it and restart":**
  the database has no migrations, so delete `backend/app.db` (it only holds local test data) and start again.

## Testing

Every part of the project has its own tests, and one command runs them all. [docs/testing.md](docs/testing.md)
lists what each test file covers.

| Area | Where | Tool | What it covers |
| --- | --- | --- | --- |
| Back end | `backend/tests/` | pytest | Every API endpoint, input validation and error replies, sign-in, batches and their progress stream, calibration, model switching |
| ML | `ml/tests/` | pytest | Features, cleaning, metrics, the model bundle, the registry and promotion check, and the pipeline scripts run end to end on a slice of `dataset/` |
| Packaging | `scripts/tests/` | pytest | The submission ZIPs hold what they must and never `.env`, databases or raw data; the test runner itself |
| Front end | `frontend/src/**/*.test.ts(x)` | Vitest | Pages, components, charts, form validation and the API client, in a simulated browser |
| Browser | `frontend/e2e/` | Playwright | The real front end and back end together in Chromium: sign-in, checking an account, batch upload, scoring, review and export, model switching |

### Set up once

After the install steps above, add the ML pipeline's packages (scikit-learn extras, SHAP, plotting), the coverage
tool and the Chromium browser the end-to-end tests use. Allow several hundred MB in all:

```powershell
$env:PYTHONNOUSERSITE = "1"
.venv\Scripts\python.exe -m pip install -r requirements.txt -r requirements-dev.txt
cd frontend; npx playwright install chromium; cd ..
```

```bash
PYTHONNOUSERSITE=1 .venv/bin/python -m pip install -r requirements.txt -r requirements-dev.txt
(cd frontend && npx playwright install chromium)
```

### Run everything

From the repo root:

```powershell
$env:PYTHONNOUSERSITE = "1"
.venv\Scripts\python.exe scripts\run_tests.py
```

```bash
PYTHONNOUSERSITE=1 .venv/bin/python scripts/run_tests.py
```

It runs the five areas in turn (about 10 minutes, most of it the ML pipeline tests), keeps going if one fails,
prints one table and exits with 1 if anything failed. Options: `--coverage` also measures how much of the code the
tests run (HTML reports in `htmlcov/` and `frontend/coverage/`), `--skip-e2e` leaves out the browser tests, and
`--summary FILE` writes the table as Markdown.

Tests marked *skipped* need things this repo does not ship: the licensed raw data (`data/processed/`) or the
optional LLM extension (`torch`). They run on the machine that has them.

### Run one area

Set `PYTHONNOUSERSITE=1` first, as above, so Python ignores packages installed outside `.venv`. Commands are from
the repo root unless noted; in bash, use `.venv/bin/python` (or `../.venv/bin/python` from `backend/`).

| Area | Command (PowerShell) |
| --- | --- |
| Back end | `cd backend`, then `..\.venv\Scripts\python.exe -m pytest` |
| ML | `.venv\Scripts\python.exe -m pytest ml/tests` |
| Packaging | `.venv\Scripts\python.exe -m pytest scripts/tests` |
| Front end | `cd frontend`, then `npx vitest run` (or `npm run coverage`) |
| Browser | `cd frontend`, then `npm run e2e` |

The browser tests start their own back end on port 8010 and front end on port 5180, with a new temporary
database, so a copy of the app already running on 8000 and 5173 is left alone. They use the Python in `.venv`;
set `E2E_PYTHON` to use another. When a browser test fails, `npx playwright show-report` opens a step-by-step
trace of it.

### Check another running copy

The tests tagged `@smoke` (health, sign-in, Insights, checking one account) can run against a copy of the app
that is already running, such as a teammate's machine. They sign in as the demo account and delete the one check
they create.

```powershell
cd frontend; $env:BASE_URL = "http://localhost:5173"; npm run e2e:smoke; Remove-Item Env:BASE_URL
```

```bash
cd frontend && BASE_URL=http://localhost:5173 npm run e2e:smoke
```

If that copy's demo password is not the default, set `E2E_DEMO_PASSWORD` too. With `BASE_URL` set, Playwright
runs only the `@smoke` tests whatever command starts it, and `scripts/run_tests.py` ignores `BASE_URL`, so the
full suite never runs against someone else's data.

`npm run build` type-checks and builds the production bundle into `frontend/dist`, and `npm run lint` runs the
linter.

## Models: retrain and switch

`models/registry.json` lists every model version with its status (`passed` or `rejected`) and its scores.
Version `a2-final` is active; `a2-tuned` also passed. The app reads the form fields, ranges, explanations
and Insights from the active model file, so a better model needs no app changes as long as it passes the
promotion check.

To retrain with a moderator's decisions, run the check and switch versions, follow
[docs/MODEL.md](docs/MODEL.md). In short:

```bash
# Export reviewed accounts from a batch: GET /api/batches/{id}/export?format=retraining
python ml/scripts/export_candidate.py --candidate LogisticRegressionTuned --id my-model --data dataset/merged.csv
python ml/scripts/check_model.py models/my-model.joblib --id my-model --data dataset/merged.csv
```

The check writes the result into the registry. An admin then switches the active version on the Insights
page (`PUT /api/models/active`), or set `ACTIVE_MODEL=my-model`. Only a passed version can go live, and
batches already scored keep the version they were scored with. The ml scripts need the packages in the
root `requirements.txt` (see below).

## A2 machine learning pipeline

`ml/` holds the A2 pipeline: PRISMO feature selection, the model comparison, the LLM extension and the
final-model export. The full A2 instructions, results and method notes are in
[docs/A2-pipeline.md](docs/A2-pipeline.md). The commands that still apply:

```bash
# The ml scripts need more packages than the web app (pandas, shap, wittgenstein, ...).
# Use the same virtual environment, with PYTHONNOUSERSITE=1 set as above:
python -m pip install -r requirements.txt
python -m pytest ml/tests                                   # A2 tests; those needing data/processed/ are skipped
python ml/scripts/predict.py --samples                      # score the bundled sample accounts
python ml/scripts/run_final_model.py --data dataset/spamsentinel_final_data.csv   # retrain the final model
```

The raw A2 data (`data/`) is not part of this package: its licence does not allow redistribution, and
the processed files hold real account IDs. `dataset/` is the cleaned subset the final model trains on.

## Optional: the LLM second opinion

On Check account, a fine-tuned large language model can read the same bio and tweets and give its own score
beside the main model's, and the page says whether the two agree. The model is Qwen2.5-3B-Instruct with the QLoRA
adapter trained in A2 on all three datasets (text only); see [docs/A2-pipeline.md](docs/A2-pipeline.md) for how it
was trained and tested. Everything else in the app works without it: when it cannot run, the card says why.

It needs:

- an NVIDIA GPU with CUDA. The model runs in 4-bit and uses about 3 GB of GPU memory; it was tested on an 8 GB
  laptop RTX 4060.
- the CUDA build of PyTorch and the LLM packages, installed in the same environment as the back end.
- the adapter weights, `models/llm_lora_pooled_text/adapter_model.safetensors` (120 MB). The file is too large
  for git: download it from this repository's Releases page and put it in that folder.
- the base model (about 6 GB), which Hugging Face downloads on the first start and keeps in its cache.

```powershell
$env:PYTHONNOUSERSITE = "1"
.venv\Scripts\python.exe -m pip install torch==2.11.0 --index-url https://download.pytorch.org/whl/cu128
.venv\Scripts\python.exe -m pip install -r requirements-llm.txt
```

Then start the back end as usual. It loads the LLM in the background (about 30 seconds; `GET /api/llm` reports
`loading`, then `ready`), after which one account takes under half a second. Pasted text is scored in memory and
never stored. The settings `LLM`, `LLM_ADAPTER` and `LLM_PRELOAD` are in the table under
[Settings](#settings-env).

The tests use a stand-in for the LLM, so they pass on any machine; one test loads the real model and runs only
where a CUDA GPU, the packages and the adapter are present.

## Credits

- Sign-in, input validation and model loading were adapted from Hai Dang Nguyen's prototype
  ([loronerol/cos30049_assignment3](https://github.com/loronerol/cos30049_assignment3)).
- The model is from A2 and follows the PRISMO method (Agrawal et al. 2018). Datasets: Cresci-2017, Social
  Honeypot (Lee et al. 2011) and fox8-23 (Yang and Menczer 2023); see `dataset/README.md`.
- Tests: the front-end component tests for sign-in, Check account, the batch upload, queue and review panel,
  the Dashboard, Insights and Help are by Nguyen Minh Vo; the back-end end-to-end flow test is by Hai Dang Nguyen.
