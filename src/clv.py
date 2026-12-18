"""Customer Lifetime Value a 12 mesi: BG/NBD + Gamma-Gamma e una stima semplice.

La tabella per i modelli "Buy Till You Die" (BTYD) è calcolata qui e non con
`lifetimes.utils.summary_data_from_transaction_data`, che con pandas 3 dà
valori sbagliati. Le unità di tempo sono le settimane.
"""

import warnings

import numpy as np
import pandas as pd
from lifetimes import BetaGeoFitter, GammaGammaFitter

WEEKS_PER_YEAR = 365 / 7


def _purchase_days(sales: pd.DataFrame, end: pd.Timestamp) -> pd.DataFrame:
    """Fatturato per cliente e giorno di acquisto, prima di `end`."""
    past = sales[sales["invoice_date"] < end]
    return (
        past.assign(day=past["invoice_date"].dt.normalize())
        .groupby(["customer_id", "day"], as_index=False)["revenue"]
        .sum()
    )


def btyd_summary(sales: pd.DataFrame, end: pd.Timestamp) -> pd.DataFrame:
    """Tabella per BG/NBD e Gamma-Gamma, con i dati prima di `end`.

    - frequency: giorni di acquisto ripetuti (il primo non conta)
    - recency: settimane tra il primo e l'ultimo giorno di acquisto
    - T: settimane tra il primo acquisto e l'ultimo giorno osservato
    - monetary_value: spesa media dei giorni di acquisto ripetuti
    """
    end = pd.Timestamp(end).normalize()
    days = _purchase_days(sales, end).sort_values(["customer_id", "day"])
    grouped = days.groupby("customer_id")
    first = grouped["day"].min()
    last = grouped["day"].max()
    frequency = grouped.size() - 1
    repeat_revenue = grouped["revenue"].sum() - grouped["revenue"].first()
    last_observed = end - pd.Timedelta(days=1)
    return pd.DataFrame(
        {
            "frequency": frequency,
            "recency": (last - first).dt.days / 7,
            "T": (last_observed - first).dt.days / 7,
            "monetary_value": (repeat_revenue / frequency.replace(0, 1)).where(
                frequency > 0, 0.0
            ),
        }
    )


def fit_btyd(summary: pd.DataFrame) -> tuple[BetaGeoFitter, GammaGammaFitter]:
    """BG/NBD su tutti i clienti, Gamma-Gamma su chi ha acquisti ripetuti.

    Senza penalizzazione: con la penalizzazione di `lifetimes` i parametri
    di abbandono finiscono a zero e la Gamma-Gamma ha q < 1 (media infinita).
    """
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        bg = BetaGeoFitter(penalizer_coef=0.0).fit(
            summary["frequency"], summary["recency"], summary["T"]
        )
        repeat = summary[(summary["frequency"] > 0) & (summary["monetary_value"] > 0)]
        gg = GammaGammaFitter(penalizer_coef=0.0).fit(
            repeat["frequency"], repeat["monetary_value"]
        )
    return bg, gg


def btyd_clv(
    bg: BetaGeoFitter,
    gg: GammaGammaFitter,
    summary: pd.DataFrame,
    weeks: float = WEEKS_PER_YEAR,
) -> pd.Series:
    """Spesa attesa nelle prossime `weeks` settimane: acquisti attesi x spesa attesa.

    Nessuno sconto finanziario: su 12 mesi l'effetto è piccolo.
    """
    expected_purchases = bg.conditional_expected_number_of_purchases_up_to_time(
        weeks, summary["frequency"], summary["recency"], summary["T"]
    )
    expected_spend = gg.conditional_expected_average_profit(
        summary["frequency"], summary["monetary_value"]
    )
    return (expected_purchases * expected_spend).rename("clv_btyd")


def simple_clv(sales: pd.DataFrame, end: pd.Timestamp, days: int = 365) -> pd.Series:
    """Stima semplice: il cliente spenderà quanto negli ultimi `days` giorni."""
    end = pd.Timestamp(end).normalize()
    start = end - pd.Timedelta(days=days)
    window = sales[(sales["invoice_date"] >= start) & (sales["invoice_date"] < end)]
    return window.groupby("customer_id")["revenue"].sum().rename("clv_simple")


def revenue_in_window(
    sales: pd.DataFrame, start: pd.Timestamp, days: int, customers
) -> pd.Series:
    """Fatturato reale di ogni cliente in [start, start + days): serve da verifica."""
    start = pd.Timestamp(start).normalize()
    end = start + pd.Timedelta(days=days)
    window = sales[(sales["invoice_date"] >= start) & (sales["invoice_date"] < end)]
    revenue = window.groupby("customer_id")["revenue"].sum()
    return revenue.reindex(customers, fill_value=0.0).rename("revenue_actual")


def evaluate_clv(predicted: pd.Series, actual: pd.Series) -> dict:
    """Totale previsto e reale, errore medio per cliente, accordo nell'ordinamento."""
    predicted = pd.Series(predicted, dtype=float).reset_index(drop=True)
    actual = pd.Series(actual, dtype=float).reset_index(drop=True)
    if predicted.nunique() > 1 and actual.nunique() > 1:
        spearman = predicted.rank().corr(actual.rank())
    else:
        spearman = np.nan
    return {
        "previsto_totale": predicted.sum(),
        "reale_totale": actual.sum(),
        "errore_medio_assoluto": (predicted - actual).abs().mean(),
        "spearman": spearman,
    }
