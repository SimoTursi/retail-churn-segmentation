"""Definizione del churn: tempi tra acquisti, etichette e dataset senza data leakage.

Regola di base: tutto ciò che il modello vede (feature) viene da vendite
precedenti alla data di taglio; l'etichetta guarda solo la finestra successiva.
"""

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score
from sklearn.pipeline import Pipeline, make_pipeline
from sklearn.preprocessing import FunctionTransformer, StandardScaler
from xgboost import XGBClassifier

from src.data import INTERIM_DIR, PROJECT_ROOT
from src.features import CHURN_FEATURES, churn_features

# 90° percentile dei giorni tra due acquisti consecutivi (148), arrotondato.
CHURN_HORIZON_DAYS = 150
# Chi non compra da più di un anno al taglio è già perso: non è un cliente
# da trattenere ma da riconquistare, quindi resta fuori dalla popolazione.
LOOKBACK_DAYS = 365
SEED = 42
# Quota di clienti contattabili con il budget: si misura il lift su questo 20%.
TOP_FRAC = 0.2


def _purchase_days(sales: pd.DataFrame) -> pd.DataFrame:
    days = sales["invoice_date"].dt.normalize()
    return (
        sales.assign(day=days)[["customer_id", "day"]]
        .drop_duplicates()
        .sort_values(["customer_id", "day"])
    )


def interpurchase_gaps(sales: pd.DataFrame) -> pd.Series:
    """Giorni tra due giorni di acquisto consecutivi dello stesso cliente."""
    days = _purchase_days(sales)
    gaps = days.groupby("customer_id")["day"].diff().dt.days.dropna()
    return gaps.astype(int).reset_index(drop=True)


def _data_end(sales: pd.DataFrame) -> pd.Timestamp:
    """Giorno dopo l'ultima vendita: il primo giorno di cui non sappiamo nulla."""
    return sales["invoice_date"].max().normalize() + pd.Timedelta(days=1)


def active_customers(
    sales: pd.DataFrame,
    cutoff: pd.Timestamp,
    lookback_days: int = LOOKBACK_DAYS,
) -> pd.Index:
    """Clienti con almeno un acquisto nei `lookback_days` prima di `cutoff`."""
    cutoff = pd.Timestamp(cutoff).normalize()
    past = sales[sales["invoice_date"] < cutoff]
    last_purchase = past.groupby("customer_id")["invoice_date"].max()
    active_since = cutoff - pd.Timedelta(days=lookback_days)
    return last_purchase[last_purchase >= active_since].index


def churn_labels(
    sales: pd.DataFrame,
    cutoff: pd.Timestamp,
    horizon_days: int = CHURN_HORIZON_DAYS,
    lookback_days: int = LOOKBACK_DAYS,
) -> pd.Series:
    """Etichetta di churn per i clienti attivi alla data di taglio.

    - popolazione: clienti con almeno un acquisto nei `lookback_days` prima
      del taglio (chi compra per la prima volta dopo il taglio non c'è)
    - churned = 1 se non comprano nei `horizon_days` dal taglio, 0 altrimenti
    """
    cutoff = pd.Timestamp(cutoff).normalize()
    window_end = cutoff + pd.Timedelta(days=horizon_days)
    if window_end > _data_end(sales):
        raise ValueError(
            f"La finestra dell'etichetta ({cutoff.date()} + {horizon_days} giorni) "
            "va oltre la fine dei dati: l'etichetta sarebbe incompleta."
        )

    population = active_customers(sales, cutoff, lookback_days)
    in_window = sales[
        (sales["invoice_date"] >= cutoff) & (sales["invoice_date"] < window_end)
    ]
    returned = population.isin(in_window["customer_id"].unique())
    return pd.Series((~returned).astype(int), index=population, name="churned")


def build_churn_dataset(
    sales: pd.DataFrame,
    returns: pd.DataFrame,
    cutoff: pd.Timestamp,
    horizon_days: int = CHURN_HORIZON_DAYS,
    lookback_days: int = LOOKBACK_DAYS,
) -> pd.DataFrame:
    """Feature calcolate solo prima del taglio, più l'etichetta di churn."""
    labels = churn_labels(sales, cutoff, horizon_days, lookback_days)
    features = churn_features(sales, returns, cutoff)
    data = features.loc[labels.index].join(labels)
    data.attrs["cutoff"] = str(pd.Timestamp(cutoff).date())
    return data


def training_cutoffs(
    first_cutoff: pd.Timestamp,
    test_cutoff: pd.Timestamp,
    horizon_days: int = CHURN_HORIZON_DAYS,
) -> list[pd.Timestamp]:
    """Tagli mensili da `first_cutoff`; l'etichetta di ognuno finisce prima del test."""
    horizon = pd.Timedelta(days=horizon_days)
    cutoffs = []
    cutoff = pd.Timestamp(first_cutoff)
    while cutoff + horizon <= test_cutoff:
        cutoffs.append(cutoff)
        cutoff = cutoff + pd.DateOffset(months=1)
    return cutoffs


def build_training_set(
    sales: pd.DataFrame,
    returns: pd.DataFrame,
    cutoffs,
    horizon_days: int = CHURN_HORIZON_DAYS,
) -> pd.DataFrame:
    """Un dataset per ogni taglio, impilati. Lo stesso cliente può comparire più
    volte, con la sua situazione a date diverse."""
    parts = [
        build_churn_dataset(sales, returns, c, horizon_days).assign(cutoff=c)
        for c in cutoffs
    ]
    return pd.concat(parts)


def make_logistic() -> Pipeline:
    """Regressione logistica su feature in scala log e standardizzate."""
    return make_pipeline(
        FunctionTransformer(np.log1p, feature_names_out="one-to-one"),
        StandardScaler(),
        LogisticRegression(max_iter=2000),
    )


def make_xgboost(max_depth: int = 2) -> XGBClassifier:
    """Gradient boosting; la profondità 2 è la migliore sulla validazione."""
    return XGBClassifier(
        n_estimators=300,
        max_depth=max_depth,
        learning_rate=0.05,
        subsample=0.8,
        colsample_bytree=0.8,
        random_state=SEED,
        n_jobs=1,
    )


def evaluate_scores(y, scores, top_frac: float = TOP_FRAC) -> dict:
    """ROC-AUC, PR-AUC, Brier (solo se i punteggi sono probabilità) e,
    contattando la quota `top_frac` di clienti con il punteggio più alto,
    lift (quante volte meglio del caso) e recall (quota di churner presi)."""
    y = np.asarray(y)
    scores = np.asarray(scores, dtype=float)
    k = max(1, int(round(len(y) * top_frac)))
    top = np.argsort(-scores, kind="stable")[:k]
    is_proba = scores.min() >= 0 and scores.max() <= 1
    return {
        "roc_auc": roc_auc_score(y, scores),
        "pr_auc": average_precision_score(y, scores),
        "brier": brier_score_loss(y, scores) if is_proba else np.nan,
        "lift_top": y[top].mean() / y.mean(),
        "recall_top": y[top].sum() / y.sum(),
    }


def cumulative_gains(y, scores) -> pd.DataFrame:
    """Quota di churner presi contattando i clienti in ordine di punteggio."""
    y = np.asarray(y)
    order = np.argsort(-np.asarray(scores, dtype=float), kind="stable")
    captured = np.concatenate([[0], np.cumsum(y[order])]) / y.sum()
    contacted = np.arange(len(y) + 1) / len(y)
    return pd.DataFrame({"contacted": contacted, "captured": captured})


def horizon_sensitivity(
    sales: pd.DataFrame,
    cutoff: pd.Timestamp,
    horizons,
    lookback_days: int = LOOKBACK_DAYS,
) -> pd.DataFrame:
    """Per ogni orizzonte N: tasso di churn e quota di churner che tornano dopo.

    `returned_later` misura i "falsi churn": clienti etichettati come persi
    che comprano di nuovo dopo la fine della finestra (fino alla fine dei dati).
    """
    rows = []
    for horizon in horizons:
        labels = churn_labels(sales, cutoff, horizon, lookback_days)
        window_end = pd.Timestamp(cutoff).normalize() + pd.Timedelta(days=horizon)
        later = sales.loc[sales["invoice_date"] >= window_end, "customer_id"].unique()
        churned = labels[labels == 1]
        rows.append(
            {
                "horizon_days": horizon,
                "customers": len(labels),
                "churn_rate": labels.mean(),
                "returned_later": churned.index.isin(later).mean(),
            }
        )
    return pd.DataFrame(rows)


def temporal_cutoffs(
    sales: pd.DataFrame, horizon_days: int = CHURN_HORIZON_DAYS
) -> tuple[pd.Timestamp, pd.Timestamp]:
    """Date di taglio per train e test.

    - test: l'ultima data che lascia una finestra di etichetta completa
    - train: un anno prima, così le due finestre cadono nella stessa stagione
      e l'etichetta del train finisce prima del taglio del test
    """
    test_cutoff = _data_end(sales) - pd.Timedelta(days=horizon_days)
    train_cutoff = test_cutoff - pd.Timedelta(days=365)
    if train_cutoff + pd.Timedelta(days=horizon_days) > test_cutoff:
        raise ValueError("Con questo orizzonte le finestre di train e test si toccano.")
    return train_cutoff, test_cutoff


def main() -> None:
    """Allena il modello finale sui tagli mensili e lo valuta una volta sul test."""
    sales = pd.read_parquet(INTERIM_DIR / "sales.parquet")
    returns = pd.read_parquet(INTERIM_DIR / "returns.parquet")
    first_cutoff, test_cutoff = temporal_cutoffs(sales)
    train = build_training_set(
        sales, returns, training_cutoffs(first_cutoff, test_cutoff)
    )
    test = build_churn_dataset(sales, returns, test_cutoff)

    scores = {"Baseline: recency": test["recency"].to_numpy(dtype=float)}
    for name, factory in [("Logistica", make_logistic), ("XGBoost", make_xgboost)]:
        model = factory().fit(train[CHURN_FEATURES], train["churned"])
        scores[name] = model.predict_proba(test[CHURN_FEATURES])[:, 1]
    metrics = pd.DataFrame(
        {name: evaluate_scores(test["churned"], s) for name, s in scores.items()}
    ).T
    out = PROJECT_ROOT / "reports" / "churn_metrics.csv"
    metrics.round(4).to_csv(out, index_label="modello")
    print(f"Train: {len(train):,} righe; test al {test_cutoff.date()}: {len(test):,}")
    print(metrics.round(3).to_string())


if __name__ == "__main__":
    main()
