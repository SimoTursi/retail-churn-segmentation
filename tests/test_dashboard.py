import pandas as pd
import pytest

from src.dashboard import (
    RFM_EN,
    customers_table,
    sales_monthly,
    segments_summary,
)
from src.features import RFM_SEGMENT_NAMES


@pytest.fixture
def sales():
    rows = [
        # invoice, customer, date, country, revenue
        ("1", 1, "2011-01-05", "United Kingdom", 100.0),
        ("1", 1, "2011-01-05", "United Kingdom", 50.0),
        ("2", 1, "2011-02-10", "France", 30.0),
        ("3", 2, "2011-01-20", "United Kingdom", 200.0),
        ("4", 3, "2011-02-01", "Germany", 10.0),
    ]
    df = pd.DataFrame(
        rows, columns=["invoice", "customer_id", "invoice_date", "country", "revenue"]
    )
    df["invoice_date"] = pd.to_datetime(df["invoice_date"])
    df["customer_id"] = df["customer_id"].astype("Int64")
    return df


@pytest.fixture
def segments():
    df = pd.DataFrame(
        {
            "recency": [10, 40, 30],
            "frequency": [2, 1, 1],
            "monetary": [180.0, 200.0, 10.0],
            "tenure": [36, 0, 0],
            "r_score": [5, 2, 3],
            "f_score": [4, 1, 1],
            "m_score": [4, 5, 1],
            "rfm_segment": ["Campioni", "Dormienti", "Nuovi"],
            "cluster": [2, 0, 1],
            "cluster_name": ["Migliori clienti", "Persi", "Recenti occasionali"],
        },
        index=pd.Index([1, 2, 3], name="customer_id"),
    )
    return df


@pytest.fixture
def targets():
    # Solo i clienti attivi hanno una previsione: il cliente 2 non c'è.
    return pd.DataFrame(
        {
            "segment": ["Migliori clienti", "Recenti occasionali"],
            "rfm_segment": ["Campioni", "Nuovi"],
            "churn_probability": [0.2, 0.6],
            "clv_12m": [1000.0, 50.0],
            "clv_btyd": [900.0, 40.0],
            "action": ["Offerta leggera", "Nessuna azione"],
            "expected_return": [5.0, 0.0],
        },
        index=pd.Index([1, 3], name="customer_id"),
    )


def test_rfm_names_all_translated():
    assert set(RFM_EN) == set(RFM_SEGMENT_NAMES)


def test_customers_table_one_row_per_customer_in_english(sales, segments, targets):
    out = customers_table(sales, segments, targets)
    assert list(out["customer_id"]) == [1, 2, 3]
    assert list(out["segment"]) == ["Best customers", "Lost", "Recent, occasional"]
    assert list(out["rfm_segment"]) == ["Champions", "Hibernating", "New"]
    assert list(out["action"]) == ["Light offer", "Not scored", "No action"]


def test_customers_table_marks_scored_customers(sales, segments, targets):
    out = customers_table(sales, segments, targets).set_index("customer_id")
    assert list(out["is_active"]) == [True, False, True]
    assert pd.isna(out.loc[2, "churn_probability"])
    assert out.loc[1, "revenue_at_risk"] == pytest.approx(0.2 * 1000.0)


def test_customers_table_uses_country_of_last_purchase(sales, segments, targets):
    out = customers_table(sales, segments, targets).set_index("customer_id")
    assert out.loc[1, "country"] == "France"
    assert out.loc[1, "first_purchase"] == pd.Timestamp("2011-01-05")
    assert out.loc[1, "last_purchase"] == pd.Timestamp("2011-02-10")


def test_sales_monthly_aggregates_by_month_and_country(sales):
    out = sales_monthly(sales).set_index(["month", "country"])
    jan_uk = out.loc[(pd.Timestamp("2011-01-01"), "United Kingdom")]
    assert jan_uk["revenue"] == pytest.approx(350.0)
    assert jan_uk["orders"] == 2
    assert jan_uk["active_customers"] == 2
    assert out["revenue"].sum() == pytest.approx(sales["revenue"].sum())


def test_segments_summary_shares_sum_to_one(sales, segments, targets):
    customers = customers_table(sales, segments, targets)
    out = segments_summary(customers).set_index("segment")
    assert out["customers"].sum() == 3
    assert out["revenue_share"].sum() == pytest.approx(1.0)
    assert out.loc["Lost", "revenue_share"] == pytest.approx(200 / 390)
    assert out.loc["Best customers", "active_customers"] == 1
    assert out.loc["Best customers", "light_offers"] == 1
    assert out.loc["Lost", "expected_return"] == 0
