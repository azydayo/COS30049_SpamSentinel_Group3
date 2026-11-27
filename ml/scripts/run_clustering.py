"""Unsupervised learning: can accounts be grouped into campaigns without using any labels?

Moderators would get more from "these 300 accounts behave alike" than from 300 separate alerts,
and clustering can surface a new campaign that no classifier has been trained on. Labels are used
only afterwards, to judge the clusters. Three methods with different assumptions:
  KMeans               round clusters of similar size
  GaussianMixture      elliptical clusters, and soft membership
  HDBSCAN              any shape, varying density, and it may leave accounts as noise

Counts are heavily skewed, so features get log1p and then standardisation. Clustering relies on
distances, so without this a followers count in the millions would decide everything.

The number of clusters is chosen by silhouette score on the training accounts. The same accounts
are used for every method. A separate anomaly detector, Isolation Forest, is fitted on genuine
accounts only and then has to recognise each spam family it never saw.

Usage:  python ml/scripts/run_clustering.py [--quick]
Outputs: results/clustering.json, results/clustering.md, results/anomaly.csv,
         results/figures/clusters_*.png
"""

from __future__ import annotations

import argparse

import _common  # noqa: F401
import numpy as np
import pandas as pd
from sklearn.cluster import HDBSCAN, KMeans
from sklearn.decomposition import PCA
from sklearn.ensemble import IsolationForest
from sklearn.impute import SimpleImputer
from sklearn.manifold import TSNE
from sklearn.metrics import adjusted_rand_score, roc_auc_score, silhouette_score
from sklearn.mixture import GaussianMixture
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import FunctionTransformer, StandardScaler

from _common import log, write_json
from run_lodo import cap, usable
from spamsentinel_ml.config import FIGURES_DIR, PROCESSED_DIR, RESULTS_DIR, SEED
from spamsentinel_ml.features import FEATURE_NAMES

K_RANGE = range(2, 16)
SILHOUETTE_SAMPLE = 3000  # silhouette is quadratic in accounts, so it is scored on a sample


def preprocessor():
    """Median impute, then log1p (counts are all non-negative), then z-score."""
    return make_pipeline(SimpleImputer(strategy="median"),
                         FunctionTransformer(np.log1p, feature_names_out="one-to-one"), StandardScaler())


def purity(truth: pd.Series, clusters: np.ndarray) -> float:
    """Share of accounts in their cluster's majority class. Noise points (-1) are excluded."""
    mask = clusters != -1
    if not mask.any():
        return float("nan")
    t = pd.DataFrame({"t": truth.to_numpy()[mask], "c": clusters[mask]})
    return float(t.groupby("c")["t"].agg(lambda s: s.value_counts().iloc[0]).sum() / mask.sum())


def evaluate(X: np.ndarray, clusters: np.ndarray, df: pd.DataFrame) -> dict:
    mask = clusters != -1
    n_clusters = len(set(clusters[mask]))
    return {
        "n_clusters": n_clusters, "noise_share": float(1 - mask.mean()),
        "silhouette": float(silhouette_score(X[mask], clusters[mask], sample_size=min(SILHOUETTE_SAMPLE, int(mask.sum())),
                                             random_state=SEED)) if n_clusters > 1 else float("nan"),
        # Agreement with the true families and sources. Purity by label is what triage needs.
        "ari_group": float(adjusted_rand_score(df["group"][mask], clusters[mask])),
        "ari_source": float(adjusted_rand_score(df["source"][mask], clusters[mask])),
        "ari_label": float(adjusted_rand_score(df["label"][mask], clusters[mask])),
        "purity_label": purity(df["label"], clusters), "purity_group": purity(df["group"], clusters),
    }


def choose_k(X: np.ndarray, make, k_range) -> tuple[int, dict[int, float]]:
    scores = {}
    for k in k_range:
        labels = make(k).fit_predict(X)
        scores[k] = float(silhouette_score(X, labels, sample_size=min(SILHOUETTE_SAMPLE, len(X)), random_state=SEED))
    return max(scores, key=scores.get), scores


def scatter(emb: np.ndarray, values: pd.Series, title: str, path) -> None:
    # Imported here so scripts that only reuse this module's helpers do not need matplotlib.
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(6.5, 4.5))
    cats = sorted(values.unique(), key=str)
    cmap = plt.get_cmap("tab20", max(len(cats), 2))
    for i, c in enumerate(cats):
        m = (values == c).to_numpy()
        ax.scatter(emb[m, 0], emb[m, 1], s=3, alpha=0.5, color="#BBBBBB" if c == -1 else cmap(i), label=str(c))
    ax.set_title(title)
    ax.set_xticks([])
    ax.set_yticks([])
    ax.legend(fontsize=6, markerscale=3, ncol=2, loc="best")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def anomaly(df: pd.DataFrame, names: list[str]) -> pd.DataFrame:
    """Isolation Forest on genuine training accounts; AUC per spam family, per source."""
    pre = preprocessor()
    train = df[(df["split"] == "train") & (df["label"] == 0)]
    forest = IsolationForest(n_estimators=200, random_state=SEED, n_jobs=-1).fit(pre.fit_transform(train[names]))
    test = df[df["split"] == "test"]
    # score_samples is higher for normal points, so it is negated: higher now means more anomalous.
    score = pd.Series(-forest.score_samples(pre.transform(test[names])), index=test.index)
    rows = []
    for (source, group), g in test[test["label"] == 1].groupby(["source", "group"]):
        humans = test[(test["source"] == source) & (test["label"] == 0)]
        y = np.r_[np.ones(len(g)), np.zeros(len(humans))]
        rows.append({"source": source, "spam_family": group, "n_spam": len(g),
                     "auc_vs_same_source_humans": roc_auc_score(y, np.r_[score[g.index], score[humans.index]])})
    return pd.DataFrame(rows)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true")
    args = ap.parse_args()
    df = pd.read_csv(PROCESSED_DIR / "pooled_content.csv", dtype={"user_id": str}, index_col="user_id")
    train = cap(df[df["split"] == "train"], per_class=500 if args.quick else 5000)
    names = usable(train, FEATURE_NAMES)
    pre = preprocessor()
    X = pre.fit_transform(train[names])
    k_range = range(2, 6) if args.quick else K_RANGE

    results = {"n_accounts": len(train), "n_features": len(names), "methods": {}}
    assign = {}
    k, sil = choose_k(X, lambda k: KMeans(n_clusters=k, n_init=10, random_state=SEED), k_range)
    assign["KMeans"] = KMeans(n_clusters=k, n_init=10, random_state=SEED).fit_predict(X)
    results["methods"]["KMeans"] = {"k": k, "silhouette_by_k": sil, **evaluate(X, assign["KMeans"], train)}
    # Silhouette prefers k=2, which cannot show families. This asks: given the true number of
    # families, a figure no real moderator would have, would K-Means recover them?
    k = train["group"].nunique()
    assign["KMeans_family_k"] = KMeans(n_clusters=k, n_init=10, random_state=SEED).fit_predict(X)
    results["methods"]["KMeans_family_k"] = {"k": k, **evaluate(X, assign["KMeans_family_k"], train)}

    k, sil = choose_k(X, lambda k: GaussianMixture(n_components=k, covariance_type="diag", random_state=SEED), k_range)
    assign["GaussianMixture"] = GaussianMixture(n_components=k, covariance_type="diag", random_state=SEED).fit_predict(X)
    results["methods"]["GaussianMixture"] = {"k": k, "silhouette_by_k": sil, **evaluate(X, assign["GaussianMixture"], train)}

    # HDBSCAN finds its own number of clusters; the smallest cluster size is its main setting.
    best = None
    for size in ([50] if args.quick else [25, 50, 100, 200]):
        labels = HDBSCAN(min_cluster_size=size, n_jobs=-1).fit_predict(X)
        m = evaluate(X, labels, train)
        log(f"HDBSCAN min_cluster_size={size}: {m}")
        results["methods"].setdefault("HDBSCAN_tuning", {})[size] = m
        if best is None or (np.nan_to_num(m["silhouette"], nan=-1) > np.nan_to_num(best[1]["silhouette"], nan=-1)):
            best = (size, m, labels)
    assign["HDBSCAN"] = best[2]
    results["methods"]["HDBSCAN"] = {"min_cluster_size": best[0], **best[1]}
    for name in assign:
        log(f"{name}: { {k: v for k, v in results['methods'][name].items() if k != 'silhouette_by_k'} }")

    # Per-cluster profile of the KMeans solution: what a moderator would see for each group.
    profile = train.assign(cluster=assign["KMeans"]).groupby("cluster").agg(
        accounts=("label", "size"), spam_share=("label", "mean"), top_group=("group", lambda s: s.value_counts().index[0]),
        followers=("followers_count", "median"), statuses=("statuses_count", "median"),
        url_share=("frac_tweets_with_url", "median"), duplicates=("frac_duplicate_tweets", "median"))
    results["kmeans_cluster_profile"] = profile.round(3).reset_index().to_dict(orient="records")

    pca = PCA(n_components=2, random_state=SEED).fit(X)
    results["pca_explained_variance"] = pca.explained_variance_ratio_.tolist()
    sample = np.random.default_rng(SEED).permutation(len(X))[:min(6000, len(X))]
    # t-SNE on PCA-reduced data is the standard way to keep it fast and stable.
    emb = TSNE(n_components=2, random_state=SEED, init="pca", perplexity=30).fit_transform(
        PCA(n_components=min(30, X.shape[1]), random_state=SEED).fit_transform(X[sample]))
    sub = train.iloc[sample]
    # A quick run only checks the code, so it must not overwrite the full results.
    suffix = "_quick" if args.quick else ""
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    scatter(emb, sub["group"], "t-SNE of accounts by true family", FIGURES_DIR / f"clusters_tsne_group{suffix}.png")
    scatter(emb, pd.Series(assign["KMeans"][sample], index=sub.index), "t-SNE of accounts by K-Means cluster",
            FIGURES_DIR / f"clusters_tsne_kmeans{suffix}.png")
    scatter(emb, pd.Series(assign["HDBSCAN"][sample], index=sub.index), "t-SNE of accounts by HDBSCAN cluster (grey = noise)",
            FIGURES_DIR / f"clusters_tsne_hdbscan{suffix}.png")

    an = anomaly(df, names)
    an.to_csv(RESULTS_DIR / f"anomaly{suffix}.csv", index=False)
    log(f"anomaly detection:\n{an.round(3).to_string(index=False)}")
    write_json(RESULTS_DIR / f"clustering{suffix}.json", results)
    rows = ["# Clustering\n", f"{len(train):,} accounts, {len(names)} features, no labels used in fitting.\n",
            "| Method | Clusters | Noise | Silhouette | ARI group | ARI source | ARI label | Purity label | Purity group |",
            "|---|---|---|---|---|---|---|---|---|"]
    for name in assign:
        m = results["methods"][name]
        rows.append(f"| {name} | {m['n_clusters']} | {m['noise_share']:.3f} | {m['silhouette']:.3f} | {m['ari_group']:.3f} | "
                    f"{m['ari_source']:.3f} | {m['ari_label']:.3f} | {m['purity_label']:.3f} | {m['purity_group']:.3f} |")
    (RESULTS_DIR / f"clustering{suffix}.md").write_text("\n".join(rows) + "\n", encoding="utf-8")
    log("done")


if __name__ == "__main__":
    main()
