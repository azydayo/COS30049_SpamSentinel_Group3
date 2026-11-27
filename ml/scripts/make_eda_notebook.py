"""Generate ml/notebooks/eda.ipynb (exploratory data analysis, WBS 2.2)."""

from __future__ import annotations

from pathlib import Path

import nbformat as nbf

cells = [
    ("md", "# SpamSentinel — exploratory data analysis (Cresci-2017)\n\n"
           "Distributions, class balance and correlations of the 64 account-level features in "
           "`data/processed/features.csv`. Run `ml/scripts/build_features.py` first."),
    ("code", "import sys, json\nfrom pathlib import Path\nsys.path.insert(0, str(Path.cwd().parent))\n"
             "import numpy as np, pandas as pd, matplotlib.pyplot as plt\n"
             "from spamsentinel_ml.config import PROCESSED_DIR\n"
             "from spamsentinel_ml.features import FEATURES, FEATURE_NAMES, FEATURE_INFO\n"
             "df = pd.read_csv(PROCESSED_DIR / 'features.csv', index_col='user_id')\n"
             "print(df.shape)\njson.loads((PROCESSED_DIR / 'cleaning_report.json').read_text())"),
    ("md", "## Class balance and account groups"),
    ("code", "display(df['label'].map({0: 'genuine', 1: 'spam'}).value_counts())\n"
             "df['group'].value_counts().plot.barh(title='Accounts per group'); plt.show()"),
    ("md", "## Missing values"),
    ("code", "miss = df[FEATURE_NAMES].isna().mean().sort_values(ascending=False)\nmiss[miss > 0]"),
    ("md", "## Feature summary by class\nMedians per class and the standardised mean difference "
           "(how far apart the classes are, in pooled standard deviations)."),
    ("code", "g = df.groupby('label')[FEATURE_NAMES]\nmed = g.median().T.rename(columns={0: 'genuine_median', 1: 'spam_median'})\n"
             "m, s = g.mean().T, g.std().T\nmed['smd'] = (m[1] - m[0]) / np.sqrt((s[0]**2 + s[1]**2) / 2)\n"
             "med['category'] = [FEATURE_INFO[f].category for f in med.index]\n"
             "med.sort_values('smd', key=abs, ascending=False).round(3)"),
    ("md", "## Distributions of the most separating features (log scale where skewed)"),
    ("code", "top = med['smd'].abs().sort_values(ascending=False).index[:12]\n"
             "fig, axes = plt.subplots(3, 4, figsize=(16, 10))\n"
             "for ax, f in zip(axes.ravel(), top):\n"
             "    for lab, name, c in [(0, 'genuine', '#0F766E'), (1, 'spam', '#D50032')]:\n"
             "        v = df.loc[df.label == lab, f].dropna()\n"
             "        v = np.log1p(v) if v.max() > 50 else v\n"
             "        ax.hist(v, bins=40, alpha=0.5, density=True, label=name, color=c)\n"
             "    ax.set_title(f, fontsize=9)\naxes[0, 0].legend(); fig.tight_layout(); plt.show()"),
    ("md", "## Correlation between features\nHighly correlated pairs are redundant — the motivation for PRISMO's feature selection."),
    ("code", "corr = df[FEATURE_NAMES].corr(method='spearman')\n"
             "fig, ax = plt.subplots(figsize=(12, 10)); im = ax.imshow(corr, cmap='RdBu_r', vmin=-1, vmax=1)\n"
             "ax.set_xticks(range(len(FEATURE_NAMES))); ax.set_xticklabels(FEATURE_NAMES, rotation=90, fontsize=5)\n"
             "ax.set_yticks(range(len(FEATURE_NAMES))); ax.set_yticklabels(FEATURE_NAMES, fontsize=5)\n"
             "fig.colorbar(im); plt.show()\n"
             "pairs = corr.where(np.triu(np.ones(corr.shape, bool), 1)).stack()\n"
             "pairs[pairs.abs() > 0.9].sort_values(key=abs, ascending=False)"),
    ("md", "## Differences between spambot groups\nThe spam class mixes several bot families with distinct behaviour."),
    ("code", "df.groupby('group')[list(top[:8])].median().T.round(2)"),
    ("md", "# Across the three content sources\n\n"
           "The same questions on `pooled_content.csv` (Cresci, Honeypot, fox8). Run `ml/scripts/build_pooled.py` first. "
           "Features a source cannot provide are missing, never invented."),
    ("code", "pool = pd.read_csv(PROCESSED_DIR / 'pooled_content.csv', index_col='user_id', dtype={'user_id': str})\n"
             "pool.groupby(['source', 'label']).size().unstack().rename(columns={0: 'genuine', 1: 'spam'})"),
    ("md", "## Which features does each source lack?"),
    ("code", "miss = pool.groupby('source')[FEATURE_NAMES].apply(lambda g: g.isna().mean())\n"
             "miss.T[miss.T.max(axis=1) > 0].round(2)"),
    ("md", "## Do the classes differ in the same way in every source?\n"
           "Mann-Whitney U per feature within each source, with rank-biserial effect size (from -1 to 1; positive means spam is higher). "
           "With samples this large nearly everything is significant, so the effect size and its sign are what matter. "
           "A feature whose sign flips between sources cannot be relied on across datasets."),
    ("code", "from scipy.stats import mannwhitneyu\n"
             "def effect(g, f):\n"
             "    a, b = g.loc[g.label == 1, f].dropna(), g.loc[g.label == 0, f].dropna()\n"
             "    if a.empty or b.empty:\n"
             "        return np.nan\n"
             "    return 2 * mannwhitneyu(a, b).statistic / (len(a) * len(b)) - 1\n"
             "effects = pd.DataFrame({s: {f: effect(g, f) for f in FEATURE_NAMES} for s, g in pool.groupby('source')})\n"
             "complete = effects.dropna()\n"
             "flips = complete[(complete.min(axis=1) < -0.1) & (complete.max(axis=1) > 0.1)]\n"
             "print(f'{len(flips)} of {len(complete)} features available everywhere flip sign (|effect| > 0.1)')\n"
             "agree = complete[(complete.abs().min(axis=1) > 0.1) & ~complete.index.isin(flips.index)]\n"
             "display(flips.round(2)); agree.round(2)"),
    ("md", "## Dataset shift: can a model tell which source an account came from?\n"
           "If it easily can, the sources differ in ways unrelated to spam, and a high within-source score proves little. "
           "This is the motivation for leave-one-dataset-out testing."),
    ("code", "from sklearn.ensemble import RandomForestClassifier\nfrom sklearn.impute import SimpleImputer\n"
             "from sklearn.metrics import balanced_accuracy_score\nfrom sklearn.pipeline import make_pipeline\n"
             "shared = complete.index.tolist()\n"
             "tr, te = pool[pool.split == 'train'], pool[pool.split == 'test']\n"
             "shift = make_pipeline(SimpleImputer(strategy='median'), RandomForestClassifier(100, class_weight='balanced', n_jobs=4, random_state=42))\n"
             "shift.fit(tr[shared], tr['source'])\n"
             "print('balanced accuracy, source prediction:', round(balanced_accuracy_score(te['source'], shift.predict(te[shared])), 3))\n"
             "pd.Series(shift[-1].feature_importances_, shared).sort_values(ascending=False).head(10).round(3)"),
    ("md", "## How the most source-revealing features are distributed"),
    ("code", "top_shift = pd.Series(shift[-1].feature_importances_, shared).sort_values(ascending=False).index[:6]\n"
             "pool.groupby(['source', 'label'])[list(top_shift)].median().T.round(2)"),
]

nb = nbf.v4.new_notebook()
nb.cells = [nbf.v4.new_markdown_cell(c) if k == "md" else nbf.v4.new_code_cell(c) for k, c in cells]
nb.metadata["kernelspec"] = {"name": "python3", "display_name": "Python 3", "language": "python"}
out = Path(__file__).resolve().parents[1] / "notebooks" / "eda.ipynb"
nbf.write(nb, out)
print(f"wrote {out}")
