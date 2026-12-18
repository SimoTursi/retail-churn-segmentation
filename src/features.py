"""Feature per cliente: RFM, punteggi a quantili e segmenti a regole."""

import numpy as np
import pandas as pd

RFM_SEGMENT_NAMES = [
    "Campioni",
    "Fedeli",
    "Potenziali fedeli",
    "Nuovi",
    "Promettenti",
    "Da seguire",
    "In assopimento",
    "A rischio",
    "Da non perdere",
    "Dormienti",
]


def compute_rfm(sales: pd.DataFrame, snapshot_date: pd.Timestamp) -> pd.DataFrame:
    """Recency, Frequency, Monetary e anzianità per cliente alla data di riferimento.

    Usa solo le vendite precedenti a `snapshot_date`.
    - recency: giorni dall'ultimo acquisto alla data di riferimento
    - frequency: numero di ordini (fatture) distinti
    - monetary: fatturato totale
    - tenure: giorni dal primo acquisto alla data di riferimento
    """
    snapshot = pd.Timestamp(snapshot_date).normalize()
    past = sales[sales["invoice_date"] < snapshot]
    days = past["invoice_date"].dt.normalize()
    grouped = past.assign(day=days).groupby("customer_id")
    rfm = pd.DataFrame(
        {
            "recency": (snapshot - grouped["day"].max()).dt.days,
            "frequency": grouped["invoice"].nunique(),
            "monetary": grouped["revenue"].sum(),
            "tenure": (snapshot - grouped["day"].min()).dt.days,
        }
    )
    return rfm


def _quintile_score(values: pd.Series) -> pd.Series:
    """Punteggio 1-5 dal rango percentuale; valori uguali hanno lo stesso punteggio."""
    pct = values.rank(method="average", pct=True)
    return np.ceil(pct * 5).clip(1, 5).astype(int)


def rfm_scores(rfm: pd.DataFrame) -> pd.DataFrame:
    """Punteggi 1-5 (5 = migliore) per recency, frequency e monetary."""
    return pd.DataFrame(
        {
            "r_score": 6 - _quintile_score(rfm["recency"]),
            "f_score": _quintile_score(rfm["frequency"]),
            "m_score": _quintile_score(rfm["monetary"]),
        },
        index=rfm.index,
    )


def rfm_segment(r: int, f: int) -> str:
    """Segmento a regole dalla griglia classica R x F."""
    if r <= 2:
        if f <= 2:
            return "Dormienti"
        if f <= 4:
            return "A rischio"
        return "Da non perdere"
    if r == 3:
        if f <= 2:
            return "In assopimento"
        if f == 3:
            return "Da seguire"
        return "Fedeli"
    # r = 4 o 5
    if f == 1:
        return "Nuovi" if r == 5 else "Promettenti"
    if f <= 3:
        return "Potenziali fedeli"
    return "Campioni" if r == 5 else "Fedeli"


CHURN_FEATURES = [
    "recency",
    "frequency",
    "monetary",
    "tenure",
    "avg_order_value",
    "avg_gap_days",
    "orders_90d",
    "revenue_90d",
    "orders_prev_90d",
    "n_products",
    "return_rate",
    "is_uk",
]


def _orders_and_revenue(sales: pd.DataFrame, start, end) -> pd.DataFrame:
    window = sales[(sales["invoice_date"] >= start) & (sales["invoice_date"] < end)]
    grouped = window.groupby("customer_id")
    return pd.DataFrame(
        {"orders": grouped["invoice"].nunique(), "revenue": grouped["revenue"].sum()}
    )


def churn_features(
    sales: pd.DataFrame, returns: pd.DataFrame, cutoff: pd.Timestamp
) -> pd.DataFrame:
    """Feature per il modello di churn, calcolate solo con dati precedenti al taglio.

    Oltre a RFM e anzianità:
    - avg_order_value: spesa media per ordine
    - avg_gap_days: giorni medi tra due giorni di acquisto (per chi ha comprato
      un solo giorno: l'anzianità, cioè almeno quel tempo senza riacquisti)
    - orders_90d, revenue_90d: attività negli ultimi 90 giorni
    - orders_prev_90d: ordini nei 90 giorni prima di quelli (tendenza)
    - n_products: prodotti distinti acquistati
    - return_rate: valore reso / valore acquistato
    - is_uk: il paese più frequente del cliente è il Regno Unito
    """
    cutoff = pd.Timestamp(cutoff).normalize()
    past = sales[sales["invoice_date"] < cutoff]
    features = compute_rfm(past, cutoff)
    idx = features.index
    grouped = past.groupby("customer_id")

    features["avg_order_value"] = features["monetary"] / features["frequency"]

    purchase_days = past["invoice_date"].dt.normalize().groupby(past["customer_id"])
    n_days = purchase_days.nunique().reindex(idx)
    span = features["tenure"] - features["recency"]
    features["avg_gap_days"] = (span / (n_days - 1)).where(
        n_days > 1, features["tenure"]
    )

    d90 = pd.Timedelta(days=90)
    last = _orders_and_revenue(past, cutoff - d90, cutoff).reindex(idx, fill_value=0)
    prev = _orders_and_revenue(past, cutoff - 2 * d90, cutoff - d90)
    features["orders_90d"] = last["orders"].astype(int)
    features["revenue_90d"] = last["revenue"].astype(float)
    features["orders_prev_90d"] = prev["orders"].reindex(idx, fill_value=0).astype(int)

    features["n_products"] = grouped["stock_code"].nunique()

    past_returns = returns[returns["invoice_date"] < cutoff]
    returned = -past_returns.groupby("customer_id")["revenue"].sum()
    features["return_rate"] = (
        (returned.reindex(idx, fill_value=0.0) / features["monetary"])
        .clip(0, 1)
        .astype(float)
    )

    main_country = grouped["country"].agg(lambda c: c.mode().iat[0])
    features["is_uk"] = (main_country == "United Kingdom").astype(int)
    return features[CHURN_FEATURES]
