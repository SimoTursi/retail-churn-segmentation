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
