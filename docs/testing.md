# Testing

How SpamSentinel is tested, file by file. The README's **Testing** section has the set-up and the commands;
`python scripts/run_tests.py` runs everything below and prints one table.

Counts are test functions as written; a parametrised test runs once per case, so the runner's totals are higher.

## Back end: `backend/tests/` (pytest)

The FastAPI app is tested through its real routes with FastAPI's test client and a fresh SQLite database
per test, so every request goes through validation, the database and the model exactly as in use.

| File | Tests | What it covers |
| --- | ---: | --- |
| `test_backend_flow.py` | 1 | The main path end to end: register, read the model, check an account, list the check, delete it |
| `test_auth.py` | 7 | Register, log in, token expiry, the demo user and the admin-only guard |
| `test_batches.py` | 42 | CSV reading (separators, quoting, size limit, bad cells), scoring with progress events, queue filters and search, reviews, both exports, expiry, and the model version a batch keeps |
| `test_calibration.py` | 14 | Threshold suggestion maths, the calibration CSV rules, a user's saved cutoff and the metrics endpoint |
| `test_demo.py` | 6 | The demo batch: synthetic rows only, recreated when missing or expired |
| `test_features.py` | 8 | Features built from a typed profile and pasted tweets match the A2 feature code |
| `test_health.py` | 3 | The health endpoint, the shared error shape, and that the ML package imports |
| `test_llm.py` | 20 | The LLM second opinion with a stand-in model: each unavailable state and its reason, loading once in the background, labels on the user’s band, validation, nothing stored; one test loads the real model where a GPU is present |
| `test_model.py` | 10 | The active model, the version list, switching versions, and a missing model file |
| `test_predictions.py` | 20 | Single checks: exact explanations, validation, tweet text never stored, history, delete, samples |
| `test_smoke_model.py` | 4 | A short test of any model version, run by the promotion check before a version can go live |

## ML: `ml/tests/` (pytest)

| File | Tests | What it covers |
| --- | ---: | --- |
| `test_features.py` | 4 | Every registered feature is computed, with the right values on hand-made accounts |
| `test_preprocess.py` | 4 | Cleaning (conflicting labels, duplicates, accounts without tweets, missing counts, infinities) and the stratified split |
| `test_evaluate.py` | 7 | Metrics on perfect and one-class data, the review band's edges and error counts, cross-validation summaries |
| `test_models.py` | 8 | Every model fits and predicts, unknown names are refused, parameters are reported as built |
| `test_selection.py` | 7 | The GA, PSO and SA feature selectors find informative features and are reproducible |
| `test_export.py` | 8 | The model bundle round-trips through a file with identical scores; labels at the band edges; missing values |
| `test_registry.py` | 4 | The shipped model meets the bundle contract; the registry file round-trips |
| `test_check_model.py` | 6 | The promotion check passes a good model and rejects weak or broken ones |
| `test_scripts.py` | 13 | The scripts the app depends on, run end to end on a slice of `dataset/`: training and exporting the final model, exporting a candidate, the promotion check, command-line prediction, the data package (no real IDs) |
| `test_data_integrity.py` | 13 | No account in two sources, no test rows in tuning or selection, the final model's features and training rows |
| `test_text.py` | 4 | Text preparation for the language-model extension |

A session-wide guard fails the run if any test writes to `models/`, `results/` or `dataset/`. Tests that need
the licensed raw data (`data/processed/`) or the optional LLM extension (`torch`) are skipped without them.

## Packaging and tooling: `scripts/tests/` (pytest)

| File | Tests | What it covers |
| --- | ---: | --- |
| `test_build_a3_zip.py` | 4 | The Canvas ZIP has the files it needs; never `.env`, databases, `node_modules` or raw data; nothing `.gitignore` excludes; under 50 MB |
| `test_build_submission.py` | 3 | The A2 package builder still works in both variants, and its rules refuse licensed and ID-holding files by name |
| `test_run_tests.py` | 12 | The test runner reads each tool's report correctly, fails when any area fails, and always runs the browser tests locally |
| `test_submission_guard.py` | 1 | The `submission/` guard is already watching when a ZIP is built |

These build into a temporary folder; a guard fails the run if `submission/` changes.

## Front end: `frontend/src/**/*.test.ts(x)` (Vitest)

Components render in a simulated browser (jsdom) with the API mocked, so each case is fast and exact.

| File | Tests | What it covers |
| --- | ---: | --- |
| `auth/AuthProvider.test.tsx` | 10 | Signed-in state: restoring a saved token (and refusing expired or malformed ones), sign-in, register, sign-out, session expiry |
| `api/client.test.ts` | 10 | Server and network failures become one error shape with a readable message |
| `api/events.test.ts` | 3 | Errors on the batch progress stream use the same rules |
| `api/sse.test.ts` | 4 | The progress stream parser |
| `api/hooks.test.tsx` | 2 | After a failed model switch the version list is fetched again |
| `lib/validation.test.ts` | 16 | Input checks on the Check account page |
| `lib/csv.test.ts` | 16 | The in-browser CSV check accepts and rejects exactly what the server does |
| `lib/band.test.ts` | 3 | Review-band geometry shared by the CSS and the charts |
| `lib/insights.test.ts` | 3 | Helpers behind Insights, Calibration and Help |
| `components/ReviewPanel.test.tsx` | 13 | The review panel: score, label and reason, the three decisions, notes and their counter, saving, server errors, Cancel |
| `components/batch/QueueTable.test.tsx` | 11 | The queue table: columns, labels, reasons, saved decisions, sorting by score, the Review and Change buttons |
| `components/batch/UploadPanel.test.tsx` | 11 | CSV upload: the preview, missing columns, file and row problems, uploading, server errors, choosing a new file |
| `components/ErrorBoundary.test.tsx` | 2 | A crash while rendering shows a message and a Reload button |
| `components/LlmOpinion.test.tsx` | 9 | The LLM second-opinion card: unavailable, loading, asking, agreement and disagreement, errors |
| `components/ReviewBand.test.tsx` | 3 | Missing scores are shown, not crashed on |
| `components/Toast.test.tsx` | 4 | Notifications are announced to screen readers |
| `components/charts/*.test.ts(x)` | 14 | Decision donut, score histogram, per-source dot plot, chart theme |
| `components/insights/*.test.tsx` | 5 | Calibration upload and the model switch dialog |
| `pages/Batch.test.tsx` | 9 | The Batch page reads its filters from the address and keeps them in step |
| `pages/Check.test.tsx` | 16 | The Check account page: all three input tabs, validation messages, samples, results, reasons and the feature comparison |
| `pages/Dashboard.test.tsx` | 3 | The empty state and the requests the Dashboard makes |
| `pages/Dashboard.interactions.test.tsx` | 10 | Dashboard states and links: loading, errors, review progress, totals, opening the queue filtered by decision or score range |
| `pages/Help.test.tsx` | 10 | Help explains the score, the review band, what data is kept, the CSV format and how a model goes live |
| `pages/Insights.test.tsx` | 10 | Insights: the active model and its scores, admin-only model controls, loading and error states |
| `pages/smoke.test.tsx` | 4 | Check, Insights, Help and Sign-in render their headings |

## Browser: `frontend/e2e/` (Playwright, Chromium)

The real front end talks to the real back end, as a person would use it. Playwright starts both on their own
ports (8010 and 5180) with a new temporary database. Tests tagged `@smoke` can also run against the deployed site.

| File | Tests | What it covers |
| --- | ---: | --- |
| `auth.spec.ts` | 6 | Health (`@smoke`), signing in (`@smoke`), Insights shows the active version (`@smoke`), a wrong password, signing out protects the pages, the run uses its own database |
| `check.spec.ts` | 5 | Checking an account by profile and tweets with its score, label, reasons and charts (`@smoke`), the LLM card explaining when the LLM cannot run, a sample account, invalid input never sent, an out-of-range feature |
| `batch.spec.ts` | 6 | Upload and live scoring, reviewing a row, the review CSV export, a file with bad rows, a file with no good rows, deleting a batch |
| `models.spec.ts` | 2 | An admin switches the active model and new checks use it (then switches back); a normal user cannot switch, in the page or through the API |

The CSV files the batch tests upload are in `frontend/e2e/fixtures/` (features only, no IDs or text).

## Latest full run

`python scripts/run_tests.py --coverage` on 5 December 2026 (Windows 11, Python 3.12, Node, Chromium),
with every team member's tests included:

| Area | Passed | Failed | Skipped | Time | Coverage | Result |
| --- | --- | --- | --- | --- | --- | --- |
| Back end | 141 | 0 | 1 | 73.3 s | 96.7% | pass |
| ML | 74 | 0 | 19 | 192.8 s | 36.9% | pass |
| Packaging | 42 | 0 | 0 | 24.1 s | n/a | pass |
| Front end | 201 | 0 | 0 | 17.0 s | 71.5% | pass |
| Browser | 19 | 0 | 0 | 36.0 s | n/a | pass |

Total: 477 passed, 0 failed, 20 skipped. Coverage is the share of code lines the tests run. The ML figure counts
every A2 research script in `ml/scripts/`, most of which need the licensed raw data or a GPU and are not run here;
the library the web app uses (`ml/spamsentinel_ml/`) and the scripts it depends on are covered by `ml/tests/`.
The one skipped back-end test loads the real LLM; it runs, and passes, on a machine with a CUDA GPU.
