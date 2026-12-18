import numpy as np
import pandas as pd
import pytest

from src.segmentation import (
    cluster_stability,
    evaluate_k,
    fit_kmeans,
    name_clusters,
    prepare_features,
)


@pytest.fixture
def rfm():
    """Tre gruppi di clienti ben separati: piccoli, medi, grandi."""
    rng = np.random.default_rng(0)
    groups = []
    for recency, frequency, monetary in [(300, 1, 50), (60, 5, 800), (5, 40, 20000)]:
        n = 40
        groups.append(
            pd.DataFrame(
                {
                    "recency": rng.normal(recency, recency * 0.05, n).clip(0),
                    "frequency": rng.normal(frequency, frequency * 0.05, n).clip(1),
                    "monetary": rng.normal(monetary, monetary * 0.05, n).clip(1),
                }
            )
        )
    return pd.concat(groups, ignore_index=True)


def test_prepare_features_returns_standardized_log_values(rfm):
    X = prepare_features(rfm)
    assert X.shape == (len(rfm), 3)
    assert np.allclose(X.mean(axis=0), 0, atol=1e-9)
    assert np.allclose(X.std(axis=0), 1, atol=1e-9)


def test_prepare_features_uses_log_to_tame_skew():
    rfm = pd.DataFrame(
        {"recency": [9, 99, 999], "frequency": [9, 99, 999], "monetary": [9, 99, 999]}
    )
    X = prepare_features(rfm)
    # log1p(x) = log(1 + x): 10, 100, 1000 diventano equidistanti
    gaps = np.diff(X[:, 2])
    assert gaps[0] == pytest.approx(gaps[1], rel=0.1)


def test_fit_kmeans_assigns_one_label_per_customer(rfm):
    labels = fit_kmeans(prepare_features(rfm), k=3)
    assert len(labels) == len(rfm)
    assert set(labels) == {0, 1, 2}


def test_fit_kmeans_is_reproducible(rfm):
    X = prepare_features(rfm)
    assert (fit_kmeans(X, k=3) == fit_kmeans(X, k=3)).all()


def test_fit_kmeans_finds_the_separated_groups(rfm):
    labels = fit_kmeans(prepare_features(rfm), k=3)
    # ogni gruppo vero (40 righe consecutive) finisce tutto in un solo cluster
    for start in (0, 40, 80):
        assert len(set(labels[start : start + 40])) == 1


def test_evaluate_k_reports_silhouette_and_inertia_per_k(rfm):
    result = evaluate_k(prepare_features(rfm), ks=[2, 3, 4])
    assert list(result.columns) == ["k", "silhouette", "inertia"]
    assert list(result["k"]) == [2, 3, 4]
    assert result["inertia"].is_monotonic_decreasing


def test_evaluate_k_prefers_the_true_number_of_groups(rfm):
    result = evaluate_k(prepare_features(rfm), ks=[2, 3, 4, 5])
    best = result.loc[result["silhouette"].idxmax(), "k"]
    assert best == 3


def test_name_clusters_uses_profiles_not_label_numbers():
    # 4 cluster con etichette volutamente "mescolate"
    rfm = pd.DataFrame(
        {
            "recency": [400, 410, 20, 25, 15, 18, 180, 190],
            "frequency": [1, 1, 3, 3, 13, 12, 4, 5],
            "monetary": [250, 300, 700, 720, 5000, 4800, 1400, 1500],
        }
    )
    labels = np.array([3, 3, 0, 0, 2, 2, 1, 1])
    names = name_clusters(rfm, labels)
    assert list(names) == [
        "Persi",
        "Persi",
        "Recenti occasionali",
        "Recenti occasionali",
        "Migliori clienti",
        "Migliori clienti",
        "In calo",
        "In calo",
    ]


def test_cluster_stability_is_high_for_well_separated_groups(rfm):
    ari = cluster_stability(prepare_features(rfm), k=3, n_runs=5)
    assert len(ari) == 5
    assert min(ari) > 0.95
