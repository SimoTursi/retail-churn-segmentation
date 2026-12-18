"""Segmentazione dei clienti con K-means sulle feature RFM."""

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.metrics import adjusted_rand_score, silhouette_score
from sklearn.preprocessing import StandardScaler

from src.data import INTERIM_DIR, PROJECT_ROOT
from src.features import compute_rfm, rfm_scores, rfm_segment

SEED = 42
RFM_COLUMNS = ["recency", "frequency", "monetary"]


def prepare_features(rfm: pd.DataFrame) -> np.ndarray:
    """Log (per ridurre l'asimmetria) e standardizzazione di R, F e M."""
    logged = np.log1p(rfm[RFM_COLUMNS].astype(float))
    return StandardScaler().fit_transform(logged)


def _kmeans(k: int, seed: int = SEED) -> KMeans:
    return KMeans(n_clusters=k, n_init=10, random_state=seed)


def fit_kmeans(X: np.ndarray, k: int, seed: int = SEED) -> np.ndarray:
    return _kmeans(k, seed).fit_predict(X)


def evaluate_k(X: np.ndarray, ks) -> pd.DataFrame:
    """Silhouette (più alta è meglio) e inerzia (gomito) per ogni k."""
    rows = []
    for k in ks:
        model = _kmeans(k).fit(X)
        rows.append(
            {
                "k": k,
                "silhouette": silhouette_score(X, model.labels_),
                "inertia": model.inertia_,
            }
        )
    return pd.DataFrame(rows)


def cluster_stability(
    X: np.ndarray, k: int, n_runs: int = 10, sample_frac: float = 0.8
) -> list[float]:
    """Quanto restano uguali i cluster se si ricalcolano su sottocampioni.

    Per ogni ripetizione: K-means su un campione dell'80% dei clienti, poi
    assegnazione di tutti i clienti e confronto con i cluster calcolati su
    tutti i dati (Adjusted Rand Index: 1 = identici, 0 = come il caso).
    """
    reference = fit_kmeans(X, k)
    rng = np.random.default_rng(SEED)
    scores = []
    for run in range(n_runs):
        idx = rng.choice(len(X), size=int(len(X) * sample_frac), replace=False)
        model = _kmeans(k, seed=SEED + run + 1).fit(X[idx])
        scores.append(adjusted_rand_score(reference, model.predict(X)))
    return scores


def name_clusters(rfm: pd.DataFrame, labels: np.ndarray) -> pd.Series:
    """Dà un nome ai 4 cluster in base al loro profilo mediano.

    - spesa mediana più alta -> "Migliori clienti"
    - recency mediana più alta -> "Persi"
    - dei due rimasti, il più recente -> "Recenti occasionali", l'altro -> "In calo"
    """
    profile = rfm[RFM_COLUMNS].assign(cluster=labels).groupby("cluster").median()
    if len(profile) != 4:
        raise ValueError(f"name_clusters vuole 4 cluster, ricevuti {len(profile)}")
    best = profile["monetary"].idxmax()
    lost = profile.drop(index=best)["recency"].idxmax()
    rest = profile.drop(index=[best, lost]).sort_values("recency")
    names = {
        best: "Migliori clienti",
        lost: "Persi",
        rest.index[0]: "Recenti occasionali",
        rest.index[1]: "In calo",
    }
    return pd.Series(labels, index=rfm.index).map(names)


N_CLUSTERS = 4


def build_customer_segments(sales: pd.DataFrame) -> pd.DataFrame:
    """Tabella per cliente: RFM, punteggi, segmento a regole e cluster K-means.

    La data di riferimento è il giorno dopo l'ultima vendita: è una fotografia
    descrittiva di tutto il periodo, non l'input del modello di churn (che
    userà una data di taglio precedente per evitare il data leakage).
    """
    snapshot = sales["invoice_date"].max().normalize() + pd.Timedelta(days=1)
    rfm = compute_rfm(sales, snapshot)
    rfm = rfm.join(rfm_scores(rfm))
    rfm["rfm_segment"] = [
        rfm_segment(r, f) for r, f in zip(rfm["r_score"], rfm["f_score"], strict=True)
    ]
    labels = fit_kmeans(prepare_features(rfm), N_CLUSTERS)
    rfm["cluster"] = labels
    rfm["cluster_name"] = name_clusters(rfm, labels)
    rfm.attrs["snapshot_date"] = str(snapshot.date())
    return rfm


def main() -> None:
    sales = pd.read_parquet(INTERIM_DIR / "sales.parquet")
    segments = build_customer_segments(sales)
    out_dir = PROJECT_ROOT / "data" / "processed"
    out_dir.mkdir(parents=True, exist_ok=True)
    segments.to_parquet(out_dir / "customer_segments.parquet")
    print(f"Data di riferimento: {segments.attrs['snapshot_date']}")
    print(segments["cluster_name"].value_counts().to_string())


if __name__ == "__main__":
    main()
