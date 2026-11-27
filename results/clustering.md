# Clustering

18,974 accounts, 48 features, no labels used in fitting.

| Method | Clusters | Noise | Silhouette | ARI group | ARI source | ARI label | Purity label | Purity group |
|---|---|---|---|---|---|---|---|---|
| KMeans | 2 | 0.000 | 0.222 | 0.084 | 0.029 | 0.056 | 0.621 | 0.415 |
| KMeans_family_k | 11 | 0.000 | 0.192 | 0.264 | 0.096 | 0.091 | 0.773 | 0.579 |
| GaussianMixture | 2 | 0.000 | 0.263 | -0.001 | -0.020 | -0.001 | 0.561 | 0.338 |
| HDBSCAN | 5 | 0.760 | 0.618 | 0.993 | 0.446 | 0.171 | 0.996 | 0.993 |
