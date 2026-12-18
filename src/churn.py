"""Definizione del churn: tempi tra acquisti, etichette e dataset senza data leakage.

Regola di base: tutto ciò che il modello vede (feature) viene da vendite
precedenti alla data di taglio; l'etichetta guarda solo la finestra successiva.
"""

import pandas as pd

from src.data import INTERIM_DIR
from src.features import compute_rfm

# 90° percentile dei giorni tra due acquisti consecutivi (148), arrotondato.
CHURN_HORIZON_DAYS = 150
# Chi non compra da più di un anno al taglio è già perso: non è un cliente
# da trattenere ma da riconquistare, quindi resta fuori dalla popolazione.
LOOKBACK_DAYS = 365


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

    past = sales[sales["invoice_date"] < cutoff]
    last_purchase = past.groupby("customer_id")["invoice_date"].max()
    active_since = cutoff - pd.Timedelta(days=lookback_days)
    population = last_purchase[last_purchase >= active_since].index

    in_window = sales[
        (sales["invoice_date"] >= cutoff) & (sales["invoice_date"] < window_end)
    ]
    returned = population.isin(in_window["customer_id"].unique())
    return pd.Series((~returned).astype(int), index=population, name="churned")


def build_churn_dataset(
    sales: pd.DataFrame,
    cutoff: pd.Timestamp,
    horizon_days: int = CHURN_HORIZON_DAYS,
    lookback_days: int = LOOKBACK_DAYS,
) -> pd.DataFrame:
    """Feature calcolate solo prima del taglio, più l'etichetta di churn."""
    labels = churn_labels(sales, cutoff, horizon_days, lookback_days)
    features = compute_rfm(sales, cutoff)
    data = features.loc[labels.index].join(labels)
    data.attrs["cutoff"] = str(pd.Timestamp(cutoff).date())
    return data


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
    sales = pd.read_parquet(INTERIM_DIR / "sales.parquet")
    for name, cutoff in zip(("train", "test"), temporal_cutoffs(sales), strict=True):
        data = build_churn_dataset(sales, cutoff)
        print(
            f"{name}: taglio {cutoff.date()}, {len(data):,} clienti, "
            f"churn {data['churned'].mean():.1%}"
        )


if __name__ == "__main__":
    main()
