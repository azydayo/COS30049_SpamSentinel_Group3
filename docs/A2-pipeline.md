# SpamSentinel A2 machine learning pipeline

> `results/`, `data/` and the LLM weights are not part of the A3 package; steps that need them cannot be run from it.

An explainable, moderator-centred tool for detecting spam accounts on social media
(COS30049, Group 03). This repository holds the machine learning pipeline: a reproduction and
stress test of the PRISMO method (Agrawal et al. 2018), an LLM extension, and cross-dataset tests.

## What each copy holds

`ml/scripts/build_submission.py` builds two ZIPs: the Canvas submission, and with `--github` a fuller
copy for the team's GitHub repository.

### Canvas submission

| Included | Left out, and why |
|---|---|
| `ml/`, this README, the conda and pip files | `data/`: the raw data is not ours to share, and processed files hold real account IDs. `download_data.py` and the steps under [Data processing](#data-processing) rebuild it |
| `dataset/`: the final model's data | `results/llm_lodo/` and `results/adversarial_rewrites.jsonl`: real account IDs and rewritten tweets. Their summaries are in `results/llm_lodo.md` and `results/adversarial.json` |
| `models/`: the final model, the earlier bundles, the encoders and LoRA adapters | `models/*_checkpoint/`: resume state for interrupted training |
| `results/`: tables and figures behind the report | `results/logs/`: run logs |

Without `data/`, you can make predictions, retrain the final model from `dataset/` and run the tests.
Tests that need `data/processed/` are skipped, and the other pipeline steps need the data rebuilt first.
`run_final_rewrite.py` also needs the rewrites, which `adversarial_rewrite.py` regenerates on a GPU.

### GitHub repository

Everything above, plus the report and plan sources (`ReportA2/`, `Plan/`), the run logs, the LLM
training records in `results/llm_lodo/`, and the data reports and data dictionary in `data/processed/`.

It leaves out:
- **Raw and processed data:** the source datasets' licences don't allow redistribution, and the processed
  CSVs hold real account IDs. Rebuild them with the steps under [Data processing](#data-processing).
- **Per-account LLM scores and the rewritten tweets:** they hold real account IDs and tweet text.
- **LLM and encoder weights:** each file is 115 to 476 MB, and GitHub refuses files over 100 MB. The model
  folders keep their README, configuration and tokenizer. The weights are in the Canvas ZIP, or retrain
  them with the steps under [LLM extension](#llm-extension-l0l4).
- **Team admin and unit material:** the contribution form, meeting minutes and assignment brief.

Its `.gitignore` stops these files from being committed after someone rebuilds them.

## Datasets

The PRISMO dataset (Benevenuto et al. 2010) was not released to the team by the decision date.
The unit's basic datasets are not used, because this project detects spam accounts rather than spam
messages: the spam set holds emails with no account information, and the others cover unrelated topics.
All sources below are for academic research; check each one's licence before reuse.

`dataset/` holds the processed data behind the final model, without tweets, names or real account IDs.
See `dataset/README.md`. To retrain from it, without the raw data:

```bash
python ml/scripts/run_final_model.py --data dataset/spamsentinel_final_data.csv
```

| Source | Tier | Accounts | Role |
|---|---|---|---|
| Cresci-2017 (Cresci et al. 2017) | content + profile | about 8,900 | Spambot families with tweets |
| Social Honeypot / Caverlee-2011 (Lee et al. 2011) | content + profile | about 39,900 | Content polluters caught by honeypots; nearest stand-in for PRISMO's data |
| fox8-23 (Yang & Menczer 2023) | content + profile | about 2,300 | ChatGPT-driven bots and humans; tests the LLM-era threat |
| 11 Bot Repository sets, unused Cresci groups | profile only | about 100,000 more | Varied bots and humans; profile tier only |

Two feature tiers exist because not every source has tweets. Features a source cannot provide stay
missing and are never invented. Accounts are deduplicated by ID across sources, each source is
capped per class in training so that Honeypot cannot swamp the rest, and fox8 tweets that reveal
the bot ("as an AI language model") are removed. Screen names are dropped from all processed outputs.

## Setup

Requires [conda](https://docs.conda.io/) and about 6 GB of disk for the raw data.

First stop pip from touching Python packages installed for your user. Without this, conda's pip can
remove packages from your user site during the install. Use the line for your shell:

```bash
export PYTHONNOUSERSITE=1       # bash
$env:PYTHONNOUSERSITE = "1"     # PowerShell
set PYTHONNOUSERSITE=1          # Command Prompt
```

Then create the environment, which takes about 10 minutes and downloads several GB:

```bash
conda env create -f environment.yml
conda activate spamsentinel
```

To skip the raw data and steps below, go straight to retraining from `dataset/` and to
[Making predictions](#making-predictions).

The environment includes the CUDA build of PyTorch. It is only needed for the LLM steps; the
classical pipeline and prediction also work on a machine with no NVIDIA GPU.

## Data processing

Run from the repository root. Each step reads the previous step's output.

```bash
python ml/scripts/download_data.py        # raw data into data/raw/ (academic-use licence, not redistributed here)
python ml/scripts/build_features.py       # Cresci -> data/processed/features.csv, train.csv, test.csv
python ml/scripts/build_pooled.py         # all sources -> pooled_content.csv, pooled_profile.csv, pooled_report.json
python ml/scripts/prepare_text.py         # Cresci account texts for the text models
python ml/scripts/prepare_pooled_text.py  # pooled account texts
```

## Training and evaluation

```bash
python ml/scripts/run_selection.py        # GA, PSO, SA -> FS1..FS3, PRISMO -> FS4
python ml/scripts/run_experiments.py      # 10-fold CV, classifiers x feature sets
python ml/scripts/run_prismo_stress.py    # PRISMO on three datasets, five seeds (about 12 h on CPU; resumes)
python ml/scripts/run_lodo.py             # leave-one-dataset-out, within-source and transfer tests
python ml/scripts/run_tuning.py           # tuning judged on left-out sources; Decision Tree stability
python ml/scripts/run_evaluation.py       # held-out families, FS4 transfer, CIs, McNemar, calibration, SHAP
python ml/scripts/run_collection_check.py # models without collection-linked features
python ml/scripts/run_clustering.py       # K-Means, Gaussian Mixture, HDBSCAN, Isolation Forest
python ml/scripts/export_model.py         # refit, held-out test, export the Cresci PRISMO bundles
python ml/scripts/run_final_model.py      # compare five candidates, apply the rule, export the final model
python ml/scripts/run_final_rewrite.py    # replay the saved LLM rewrites against the final model
python ml/scripts/make_report_figures.py  # the report's two main figures
python ml/scripts/build_data_package.py   # write dataset/, the processed data for the submission
python ml/scripts/build_submission.py     # write the Canvas ZIP; add --github for the GitHub copy
python -m pytest ml/tests                 # tests
```

Most long scripts accept `--quick` for a small run that checks everything works. Exploratory analysis
is in `ml/notebooks/eda.ipynb`, generated by `ml/scripts/make_eda_notebook.py`.

## Making predictions

```bash
python ml/scripts/predict.py --samples                 # score the bundled sample accounts
python ml/scripts/predict.py --list-features           # the features a model needs
python ml/scripts/predict.py --input accounts.csv      # score a CSV with those columns
```

These use the final model, `models/spamsentinel_final.joblib`. Pass `--model` to use another bundle.

`--account '{"followers_count": 12, ...}'` scores a single account given as JSON. Features left out are
filled with the training median and listed in a warning, because they lower the quality of the prediction.
Each account gets a spam probability and a label: spam, genuine or *needs review* when the probability
is between 0.35 and 0.65.

## LLM extension (L0–L4)

All local training runs on one 8 GB GPU (developed on an RTX 4060 laptop GPU). 4-bit
`bitsandbytes` works natively on Windows, so WSL is not needed.

| Step | Command | What it does |
|---|---|---|
| L0 | `ml/scripts/prepare_text.py` | English-only bio + up to 20 recent tweets per account, plus shared 5-fold OOF folds |
| L1 | `ml/scripts/train_text_encoder.py` | Fine-tunes `cardiffnlp/twitter-roberta-base`. Out-of-fold `text_spam_score` for training accounts; resumes per fold after a crash |
| L1b | `run_selection.py --with-text`, `run_experiments.py --with-text`, `export_model.py --with-text` | PRISMO with the text score as a 65th feature |
| L2 | `ml/scripts/train_llm_qlora.py [--train-limit N]` | 4-bit QLoRA on `Qwen2.5-3B-Instruct`, plus a local zero-shot baseline |
| L4 | `ml/scripts/adversarial_rewrite.py` | An LLM rewrites 200 test spam accounts' tweets to sound human, then every model is rescored |
| L5 | `ml/scripts/run_text_lodo.py` | The encoder on sources it never saw; final pooled encoder |
| L6 | `ml/scripts/run_llm_lodo.py` | QLoRA on sources it never saw, with and without numbers, and on the rewrites. Exits with code 3 after each training run; run it again until it exits with 0 |
| — | `ml/scripts/check_zero_shot.py` | Checks that the below-chance zero-shot result is not a prompt bug |
| — | `ml/scripts/compare_models.py` | Writes `results/comparison.md` |

**Why English only.** `social_spambots_1` is mostly Italian. Without the filter, the text
models could learn "Italian = spam". Accounts with no English text get a marker instead.
That marker still leans spam (most such accounts are Italian spambots), which the report
discusses.

## Method: documented choices (NFR9)

PRISMO doesn't publish its optimiser parameters or its fitness function. This
project's interpretation is recorded in `ml/spamsentinel_ml/config.py` and written
to `results/selection.json` on every run.

- **Split.** A stratified 80/20 train/test split, stratified by account group, with seed 42. Feature selection and cross-validation see **only the training split**. The test split is used once, for the final model. This is stricter than PRISMO, which ran CV on the whole dataset.
- **Fitness.** Mean 3-fold macro-F1 of a 50-tree Random Forest on the subset, minus 0.02 × |S|/N.
- **GA.** Population 30, 40 generations, tournament k=3, uniform crossover p=0.8, bit-flip mutation 1/N, 2 elites.
- **Binary PSO.** 30 particles, 40 iterations, inertia 0.9 → 0.4, c1 = c2 = 2, sigmoid transfer, vmax 4.
- **SA.** 1,200 steps, T0 = 1, cooling × 0.95 every 10 steps, neighbour = flip 1–2 bits.
- **Layer 2.** Priority 1 = features chosen by all three algorithms, priority 2 = chosen by exactly two. FS4 = priority 1 ∪ priority 2.
- **Classifiers** (WEKA → scikit-learn):
  - RandomForest(100) → `RandomForestClassifier`
  - NaiveBayes → `GaussianNB`
  - JRip → `wittgenstein.RIPPER`
  - J48 → entropy `DecisionTreeClassifier`, with `min_samples_leaf=2` and cost-complexity pruning
  - HistGradientBoosting is optional

  Every classifier uses median imputation inside its pipeline. No scaler is used, because all of these models ignore feature scale.
- **Metrics.** Accuracy, TPR (spam recall), TNR, precision, F1 (spam and macro), ROC-AUC and build time (single-threaded fit, ms).
- **Review band.** Spam probabilities between 0.35 and 0.65 are labelled *needs review* (FR13).

## Final model

Logistic regression on 38 features, trained on the training splits of Cresci, Honeypot and fox8.
It was chosen by a rule set in advance: at least 0.85 macro-F1 on held-out accounts from every known
source, then the best mean macro-F1 on left-out sources. Unseen-source scores picked it, so its own
are slightly optimistic. Full comparison: `results/final_model.md`.

| Tested on | Accuracy | Macro-F1 | TPR | TNR | ROC-AUC |
|---|---|---|---|---|---|
| Cresci, known | 0.946 | 0.940 | 0.950 | 0.937 | 0.981 |
| fox8, known | 0.932 | 0.932 | 0.969 | 0.895 | 0.966 |
| Honeypot, known | 0.882 | 0.882 | 0.899 | 0.865 | 0.947 |
| Cresci, unseen | 0.783 | 0.775 | 0.736 | 0.875 | 0.865 |
| fox8, unseen | 0.667 | 0.645 | 0.420 | 0.913 | 0.876 |
| Honeypot, unseen | 0.647 | 0.593 | 0.977 | 0.293 | 0.891 |

The tree models score higher on known sources but fall further on unseen ones. On a new community,
expect to need a new threshold: on unseen Honeypot this model flags 71% of genuine accounts.

On the 194 spam accounts whose tweets an LLM rewrote, TPR moved from 0.948 to 0.943. That attack asked
for human-sounding text and did not target the model's features, so a targeted attack may do more.

## Main results

Macro-F1 unless stated. The report explains each result.

**PRISMO stress test.** Selection keeps its promise of fewer features at no loss of accuracy: Cresci
64 to 11 features (accuracy 0.990 for both), Honeypot 48 to 13 (0.925 and 0.926), pooled 48 to 13
(0.953 and 0.952). The chosen features are unstable, though, with a mean Jaccard overlap of 0.16 to
0.39 across five seeds, and a set chosen on Cresci lowers Random Forest on Honeypot from 0.72 to 0.56.
See `results/prismo_stress.md`.

**Unseen sources, no-time features** (`results/eval_uncertainty.csv`):

| Left out of training | Logistic regression | Random Forest | Gradient boosting |
|---|---|---|---|
| Cresci | 0.809 | 0.531 | 0.502 |
| fox8 | 0.662 | 0.318 | 0.315 |
| Honeypot | 0.592 | 0.754 | 0.718 |

**Clustering of 18,974 accounts, without labels** (`results/clustering.md`). K-Means and Gaussian
Mixture do not recover spam on their own (purity 0.56 to 0.77). HDBSCAN finds five near-pure groups
(purity 0.996) but labels 76% of accounts as noise, which suits campaign triage. Isolation Forest,
trained on genuine accounts only, reaches AUC 0.94 on traditional spambots and 0.47 on
`social_spambots_1` (`results/anomaly.csv`).

**Text models.** Trained on Cresci, alone or with Honeypot, the encoder and QLoRA catch at most 1% of
fox8's ChatGPT-driven bots. The encoder trained on Honeypot alone catches 45% (`results/text_lodo.md`,
`results/llm_lodo.md`). When an LLM rewrote 194 spam accounts' tweets,
the encoder's TPR fell from 0.97 to 0.62, text-only QLoRA's from 0.96 to 0.91, and Random Forest on
numeric features stayed at 0.98.

## Results (Stage 2, Cresci only)

**Feature selection.** On the training split, GA picked 9 features, PSO 20 and SA 11.
PRISMO's priority rule kept **9 of 64** (PRISMO itself kept 19 of 62):

- 3 priority-1 features: `retweets_received_per_tweet_mean`, `frac_replies`, `default_profile`
- 6 priority-2 features: followers, followees, total tweets, account age, has a bio, bio length

**10-fold CV, Random Forest.** FS4 scores 0.9900 macro-F1 against 0.9896 for all 64
features, and builds in 624 ms instead of 1,400 ms. RIPPER and the decision tree score
about 0.98. Gaussian Naive Bayes is far behind (about 0.74), because the count features
are heavily skewed. Full tables: `results/cv_results.md`.

**Held-out test (1,789 accounts), Random Forest on FS4:**

| Accuracy | TPR | TNR | Precision | F1 (macro) | ROC-AUC |
|---|---|---|---|---|---|
| 0.9894 | 0.9882 | 0.9917 | 0.9957 | 0.9882 | 0.9954 |

Both targets are met: macro-F1 ≥ 0.85, and TPR above PRISMO's 72.4%. By group, accuracy
is lowest on `social_spambots_3` (0.957) and `social_spambots_1` (0.970), the bots that
imitate humans best.

**Review band (0.35–0.65).** Only 16 test accounts (0.9%) fall in the band, and it catches
2 of the 19 errors. The model is confident even when it is wrong, which matters for RQ4
(over-reliance).

**Text signal (L1).** From English text alone, the fine-tuned encoder reaches test macro-F1
0.949 and ROC-AUC 0.985 (0.973 macro-F1 on English-text accounts). When `text_spam_score`
is offered as a 65th feature, all three optimisers select it, and FS4 becomes 11 features.
Test macro-F1 is then 0.986 against 0.988 without it: the numeric features already sit at
the ceiling on this dataset.

The full model comparison, including the LLMs and the adversarial test, is in
`results/comparison.md`.

**Caveats:**

- Cresci is known to be an easy benchmark.
- The account groups were collected at different times, so time-dependent features partly
  encode the collection. `retweets_received_per_tweet_mean` is the clearest case.
- The genuine accounts mix three sources.

## Outputs

| Path | Contents |
|---|---|
| `dataset/` | the final model's data, with its data dictionary and licence notice |
| `data/processed/` (not in the ZIP) | `features.csv`, `train.csv`, `test.csv`, pooled tables, `data_dictionary.csv`, `cleaning_report.json` |
| `results/selection.json` | FS1–FS4, priorities, votes, parameters, convergence history |
| `results/cv_results.{csv,md}` | 10-fold CV summary (mean ± sd) for every model × feature set |
| `results/test_results.{json,md}` | held-out test metrics, review-band analysis, accuracy by group |
| `results/figures/` | convergence, Layer-2 votes, F1 / TPR / build-time comparisons |
| `results/final_model.{csv,json,md}` | all final candidates, the rule applied, the winner's scores, review band, SHAP |
| `results/final_model_rewrite.json` | the final model on the saved LLM rewrites, and which of its features changed |
| `models/spamsentinel_final.joblib` | the final model, plus feature metadata and per-class reference values |
| `models/spamsentinel_model.joblib` | Stage 2 Cresci model on FS4, plus feature metadata and per-class reference values (for the API) |
| `models/llm_lora*/`, `models/text_encoder*/` | QLoRA adapters and fine-tuned encoders; each folder's README gives its training data, scores and usage |
| `models/spamsentinel_model_full.joblib` | same classifier on all 64 features (study mode, FR22) |
| `models/metrics.json`, `models/sample_accounts.json` | numbers for the insights page; sample accounts for the UI |

## Repository layout

```
ml/spamsentinel_ml/   library: config, data loading, features, selection (GA/PSO/SA/PRISMO), models, evaluation, export
ml/scripts/           pipeline entry points
ml/tests/             pytest suite
ml/notebooks/         EDA
dataset/              processed data behind the final model
models/               final model, earlier bundles, encoders and LoRA adapters
results/              tables and figures
```
