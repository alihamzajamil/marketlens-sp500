"""Market regimes found by K-Means, and a check on whether they are real.

Clustering always returns clusters, whether or not the data has any
structure. The useful questions are whether the same clusters come back:

* when the algorithm starts from different random points (``seed_stability``);
* when it sees only the data available up to an earlier date
  (``window_stability``).

Agreement is measured with the adjusted Rand index: 1 for identical
partitions, about 0 for agreement no better than chance. It ignores the
arbitrary numbering of clusters.

The clusters are descriptive. They are fitted with full-sample
standardisation and are not used as a predictor anywhere.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.metrics import adjusted_rand_score, silhouette_score

CLUSTER_FEATURES = [
    "inflation",
    "ip_growth",
    "unemployment_change",
    "term_spread",
    "tbill_change",
    "volatility_3m",
    "return_12m",
]


def standardise(frame: pd.DataFrame) -> pd.DataFrame:
    return (frame - frame.mean()) / frame.std()


def fit_kmeans(frame: pd.DataFrame, k: int, seed: int = 0) -> KMeans:
    return KMeans(n_clusters=k, n_init=20, random_state=seed).fit(standardise(frame))


def silhouettes(frame: pd.DataFrame, ks: range = range(2, 7)) -> pd.Series:
    """Average silhouette for each number of clusters (higher means better separated)."""
    scaled = standardise(frame)
    scores = {k: silhouette_score(scaled, fit_kmeans(frame, k).labels_) for k in ks}
    return pd.Series(scores, name="silhouette").rename_axis("clusters")


def ordered_labels(frame: pd.DataFrame, model: KMeans, order_by: str) -> pd.Series:
    """Cluster numbers 1..k, ordered by the cluster average of ``order_by``.

    K-Means numbers clusters arbitrarily; ordering them by a feature makes
    the labels comparable between runs.
    """
    raw = pd.Series(model.labels_, index=frame.index)
    rank = frame[order_by].groupby(raw).mean().rank(method="first").astype(int)
    return raw.map(rank).rename("cluster")


def seed_stability(frame: pd.DataFrame, k: int, seeds: range = range(1, 11)) -> pd.Series:
    """Adjusted Rand index of each seed's partition against seed 0's."""
    reference = fit_kmeans(frame, k).labels_
    scores = {
        seed: adjusted_rand_score(reference, fit_kmeans(frame, k, seed).labels_) for seed in seeds
    }
    return pd.Series(scores, name="adjusted_rand").rename_axis("seed")


def window_stability(frame: pd.DataFrame, k: int, ends: list[pd.Timestamp]) -> pd.DataFrame:
    """Compare clusters fitted on data up to each date with the full-sample clusters.

    Each window is standardised with its own mean and spread, as it would
    have been at the time. Agreement is measured on the window's own months.
    """
    full = fit_kmeans(frame, k).labels_
    full_labels = pd.Series(full, index=frame.index)
    rows = []
    for end in ends:
        window = frame.loc[:end]
        partial = fit_kmeans(window, k).labels_
        rows.append(
            {
                "data_up_to": end,
                "months": len(window),
                "adjusted_rand": adjusted_rand_score(full_labels.loc[:end], partial),
            }
        )
    return pd.DataFrame(rows).set_index("data_up_to")


def profile(frame: pd.DataFrame, labels: pd.Series) -> pd.DataFrame:
    """Average feature values, size and dates covered for each cluster."""
    grouped = frame.groupby(labels)
    table = grouped.mean()
    table.insert(0, "months", grouped.size())
    table.insert(1, "share_of_time", grouped.size() / len(frame))
    table["spells"] = [_spell_count(labels == cluster) for cluster in table.index]
    return table


def _spell_count(inside: pd.Series) -> int:
    values = inside.to_numpy().astype(int)
    return int(np.sum(np.diff(np.concatenate([[0], values])) == 1))
