import numpy as np
import pandas as pd
import pytest

from src.clv import btyd_summary, evaluate_clv, revenue_in_window, simple_clv

END = pd.Timestamp("2011-01-01")


def sale(customer, date, revenue, invoice="X"):
    return {
        "customer_id": customer,
        "invoice": invoice,
        "invoice_date": pd.Timestamp(date),
        "revenue": revenue,
    }


@pytest.fixture
def sales():
    return pd.DataFrame(
        [
            # cliente 1: tre giorni di acquisto (due ordini lo stesso giorno)
            sale(1, "2010-12-04 09:00", 100.0, "A1"),
            sale(1, "2010-12-11 10:00", 30.0, "A2"),
            sale(1, "2010-12-11 15:00", 20.0, "A3"),
            sale(1, "2010-12-25 12:00", 70.0, "A4"),
            # cliente 2: un solo acquisto
            sale(2, "2010-12-18 12:00", 40.0, "B1"),
            # dopo la fine del periodo: ignorato
            sale(1, "2011-01-05 12:00", 999.0, "A5"),
        ]
    )


# --- btyd_summary -----------------------------------------------------------


def test_frequency_counts_repeat_purchase_days(sales):
    summary = btyd_summary(sales, END)
    assert summary.loc[1, "frequency"] == 2
    assert summary.loc[2, "frequency"] == 0


def test_recency_and_age_are_in_weeks(sales):
    summary = btyd_summary(sales, END)
    # primo acquisto 4/12, ultimo 25/12: 21 giorni = 3 settimane
    assert summary.loc[1, "recency"] == pytest.approx(3.0)
    # età del cliente: dal 4/12 al 31/12 (ultimo giorno osservato) = 27 giorni
    assert summary.loc[1, "T"] == pytest.approx(27 / 7)
    assert summary.loc[2, "recency"] == 0.0


def test_monetary_value_is_mean_of_repeat_purchase_days(sales):
    summary = btyd_summary(sales, END)
    # il primo acquisto (100) è escluso; giorni ripetuti: 50 e 70
    assert summary.loc[1, "monetary_value"] == pytest.approx(60.0)
    assert summary.loc[2, "monetary_value"] == 0.0


def test_recency_never_exceeds_age(sales):
    summary = btyd_summary(sales, END)
    assert (summary["recency"] <= summary["T"]).all()


# --- stima semplice e periodo di verifica -----------------------------------


def test_simple_clv_is_revenue_of_the_last_year(sales):
    clv = simple_clv(sales, END)
    assert clv.loc[1] == 220.0
    assert clv.loc[2] == 40.0


def test_revenue_in_window_uses_only_the_window(sales):
    revenue = revenue_in_window(sales, END, days=30, customers=[1, 2])
    assert revenue.loc[1] == 999.0
    assert revenue.loc[2] == 0.0


# --- evaluate_clv -----------------------------------------------------------


def test_evaluate_clv_reports_totals_and_errors():
    pred = pd.Series([100.0, 50.0, 0.0])
    actual = pd.Series([80.0, 60.0, 10.0])
    m = evaluate_clv(pred, actual)
    assert m["previsto_totale"] == 150.0
    assert m["reale_totale"] == 150.0
    assert m["errore_medio_assoluto"] == pytest.approx(40 / 3)
    assert m["spearman"] == pytest.approx(1.0)


def test_evaluate_clv_handles_constant_prediction():
    m = evaluate_clv(pd.Series([1.0, 1.0]), pd.Series([0.0, 5.0]))
    assert np.isnan(m["spearman"])
