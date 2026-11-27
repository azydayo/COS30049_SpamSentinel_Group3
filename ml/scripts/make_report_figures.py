"""Figures for the A2 report, drawn from files in results/ and data/processed/ so they never drift.

Usage:  python ml/scripts/make_report_figures.py
Outputs: results/figures/report_generalisation.png, results/figures/report_feature_shift.png
"""

from __future__ import annotations

import _common  # noqa: F401
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.stats import mannwhitneyu

from run_lodo import TIME_PREFIXES
from spamsentinel_ml.config import PROCESSED_DIR, RESULTS_DIR
from spamsentinel_ml.features import FEATURE_NAMES

FIG_DIR = RESULTS_DIR / "figures"
SOURCES = ["cresci", "honeypot", "fox8"]
SOURCE_LABELS = {"cresci": "Cresci", "honeypot": "Honeypot", "fox8": "fox8"}
MODELS = {"LogisticRegression": "Logistic regression", "RandomForest": "Random Forest", "HistGradientBoosting": "Gradient boosting"}
SEEN, UNSEEN = "#2a78d6", "#eb6834"
INK, MUTED, GRID = "#30302e", "#6b6b66", "#e4e3de"
N_SHIFT_FEATURES = 12  # enough to show both behaviours while staying readable at A4 width
EFFECT_FLOOR = 0.1  # smaller effects are treated as no direction, as in the EDA notebook

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9, "text.color": INK, "axes.labelcolor": MUTED,
                     "xtick.color": MUTED, "ytick.color": INK, "axes.edgecolor": GRID})


def generalisation() -> None:
    """Macro-F1 on held-out accounts from known sources against a source never seen in training."""
    table = pd.read_csv(RESULTS_DIR / "eval_uncertainty.csv")
    fig, axes = plt.subplots(1, 3, figsize=(7.2, 2.3), sharex=True, sharey=True)
    for ax, source in zip(axes, SOURCES):
        for y, (model, _) in enumerate(reversed(MODELS.items())):
            rows = table[(table["tested_on"] == source) & (table["model"] == model)].set_index("experiment")
            seen, unseen = rows.loc["heldout", "f1_macro"], rows.loc["lodo", "f1_macro"]
            ax.plot([unseen, seen], [y, y], color=GRID, lw=2, zorder=1)
            ax.scatter(seen, y, s=44, color=SEEN, edgecolor="white", linewidth=1.5, zorder=2, label="Source seen in training")
            ax.scatter(unseen, y, s=44, color=UNSEEN, edgecolor="white", linewidth=1.5, zorder=2, label="Source never seen")
            ax.annotate(f"{unseen:.2f}", (unseen, y), xytext=(0, 7), textcoords="offset points", ha="center", fontsize=8)
        ax.set_title(SOURCE_LABELS[source], fontsize=10, loc="left", color=INK)
        ax.set_xlim(0.2, 1.05)
        ax.set_ylim(-0.5, 2.6)
        ax.set_xlabel("Macro-F1")
        ax.grid(axis="x", color=GRID, lw=0.6)
        ax.set_axisbelow(True)
        ax.tick_params(length=0)
        for side in ("top", "right", "left"):
            ax.spines[side].set_visible(False)
    axes[0].set_yticks(range(len(MODELS)), list(reversed(MODELS.values())))
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles[:2], labels[:2], loc="upper center", ncol=2, frameon=False, fontsize=8.5)
    fig.tight_layout(rect=(0, 0, 1, 0.92))
    fig.savefig(FIG_DIR / "report_generalisation.png", dpi=300)
    plt.close(fig)


def rank_biserial(part: pd.DataFrame, feature: str) -> float:
    """Effect size from -1 to 1, positive when spam is higher (the measure used in the EDA notebook)."""
    spam, genuine = part.loc[part["label"] == 1, feature].dropna(), part.loc[part["label"] == 0, feature].dropna()
    if spam.empty or genuine.empty:
        return np.nan
    return 2 * mannwhitneyu(spam, genuine).statistic / (len(spam) * len(genuine)) - 1


def feature_shift() -> None:
    """Features that mean opposite things in different sources: why a model does not transfer."""
    df = pd.read_csv(PROCESSED_DIR / "pooled_content.csv")
    effects = pd.DataFrame({s: {f: rank_biserial(df[df["source"] == s], f) for f in FEATURE_NAMES} for s in SOURCES})
    # Only features every source can provide, because a missing one has no direction to compare.
    effects = effects.dropna()
    flips = effects[(effects.min(axis=1) < -EFFECT_FLOOR) & (effects.max(axis=1) > EFFECT_FLOOR)]
    same = effects[(effects.abs().min(axis=1) > EFFECT_FLOOR) & ~effects.index.isin(flips.index)]
    half = N_SHIFT_FEATURES // 2
    picked = pd.concat([flips.loc[(flips.max(axis=1) - flips.min(axis=1)).nlargest(half).index],
                        same.loc[same.abs().min(axis=1).nlargest(half).index]])

    fig, ax = plt.subplots(figsize=(6.2, 3.7))
    # Blue and orange poles with a pale neutral midpoint, so the sign is readable without the numbers.
    cmap = plt.matplotlib.colors.LinearSegmentedColormap.from_list("poles", [SEEN, "#f4f3ef", UNSEEN])
    limit = float(np.abs(picked.to_numpy()).max())
    image = ax.imshow(picked.to_numpy(), cmap=cmap, vmin=-limit, vmax=limit, aspect="auto")
    ax.set_xticks(range(len(SOURCES)), [SOURCE_LABELS[s] for s in SOURCES])
    ax.set_yticks(range(len(picked)), [f + (" *" if f.startswith(TIME_PREFIXES) else "") for f in picked.index], fontsize=8)
    ax.xaxis.tick_top()
    ax.tick_params(length=0)
    for side in ax.spines.values():
        side.set_visible(False)
    for (i, j), value in np.ndenumerate(picked.to_numpy()):
        ax.text(j, i, f"{value:+.2f}", ha="center", va="center", fontsize=8, color="white" if abs(value) > 0.6 * limit else INK)
    ax.axhline(half - 0.5, color="white", lw=3)
    bar = fig.colorbar(image, ax=ax, fraction=0.04, pad=0.02)
    bar.set_label("Rank-biserial effect (positive: spam higher)", fontsize=8)
    bar.outline.set_visible(False)
    bar.ax.tick_params(length=0, labelsize=8, labelcolor=MUTED)
    fig.tight_layout()
    fig.savefig(FIG_DIR / "report_feature_shift.png", dpi=300)
    plt.close(fig)
    print(f"{len(flips)} of {len(effects)} features flip sign, {len(same)} agree (|effect| > {EFFECT_FLOOR})")


if __name__ == "__main__":
    generalisation()
    feature_shift()
