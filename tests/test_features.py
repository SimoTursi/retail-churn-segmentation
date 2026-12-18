import pandas as pd
import pytest

from src.features import (
    RFM_SEGMENT_NAMES,
    churn_features,
    compute_rfm,
    rfm_scores,
    rfm_segment,
)

SNAPSHOT = pd.Timestamp("2011-01-01")


def sale(customer, invoice, date, revenue):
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
            # cliente 1: due ordini, il secondo su due righe
            sale(1, "A1", "2010-06-01 10:00", 10.0),
            sale(1, "A2", "2010-12-22 09:00", 5.0),
            sale(1, "A2", "2010-12-22 09:00", 15.0),
            # cliente 2: un solo ordine, molto tempo fa
            sale(2, "B1", "2010-01-01 12:00", 100.0),
        ]
    )


# --- compute_rfm ------------------------------------------------------------


def test_rfm_has_one_row_per_customer(sales):
    rfm = compute_rfm(sales, SNAPSHOT)
    assert sorted(rfm.index) == [1, 2]


def test_recency_is_days_from_last_purchase_to_snapshot(sales):
    rfm = compute_rfm(sales, SNAPSHOT)
    assert rfm.loc[1, "recency"] == 10  # 22 dic -> 1 gen
    assert rfm.loc[2, "recency"] == 365


def test_frequency_counts_distinct_orders_not_rows(sales):
    rfm = compute_rfm(sales, SNAPSHOT)
    assert rfm.loc[1, "frequency"] == 2
    assert rfm.loc[2, "frequency"] == 1


def test_monetary_is_total_revenue(sales):
    rfm = compute_rfm(sales, SNAPSHOT)
    assert rfm.loc[1, "monetary"] == pytest.approx(30.0)
    assert rfm.loc[2, "monetary"] == pytest.approx(100.0)


def test_tenure_is_days_since_first_purchase(sales):
    rfm = compute_rfm(sales, SNAPSHOT)
    assert rfm.loc[1, "tenure"] == 214  # 1 giu 2010 -> 1 gen 2011


def test_sales_on_or_after_snapshot_are_ignored(sales):
    late = pd.DataFrame([sale(1, "A3", "2011-01-01 08:00", 999.0)])
    rfm = compute_rfm(pd.concat([sales, late]), SNAPSHOT)
    assert rfm.loc[1, "frequency"] == 2
    assert rfm.loc[1, "monetary"] == pytest.approx(30.0)


# --- rfm_scores -------------------------------------------------------------


@pytest.fixture
def rfm_ten():
    # 10 clienti con valori tutti diversi: recency crescente, F e M crescenti
    return pd.DataFrame(
        {
            "recency": range(10, 110, 10),
            "frequency": range(1, 11),
            "monetary": [float(x) for x in range(100, 1100, 100)],
        },
        index=pd.Index(range(1, 11), name="customer_id"),
    )


def test_scores_range_from_1_to_5(rfm_ten):
    scores = rfm_scores(rfm_ten)
    for col in ["r_score", "f_score", "m_score"]:
        assert scores[col].min() == 1
        assert scores[col].max() == 5


def test_recent_customers_get_high_r_score(rfm_ten):
    scores = rfm_scores(rfm_ten)
    assert scores.loc[1, "r_score"] == 5  # recency 10 giorni: il più recente
    assert scores.loc[10, "r_score"] == 1


def test_frequent_and_high_spending_customers_get_high_f_and_m(rfm_ten):
    scores = rfm_scores(rfm_ten)
    assert scores.loc[10, "f_score"] == 5
    assert scores.loc[10, "m_score"] == 5
    assert scores.loc[1, "f_score"] == 1


def test_scores_work_with_many_tied_frequencies():
    # tanti clienti con un solo ordine: i quantili non devono fallire
    rfm = pd.DataFrame(
        {"recency": range(20), "frequency": [1] * 15 + [2, 3, 4, 5, 6]},
    ).assign(monetary=lambda d: d["frequency"] * 10.0)
    scores = rfm_scores(rfm)
    assert scores["f_score"].between(1, 5).all()
    assert scores.loc[19, "f_score"] == 5


# --- rfm_segment ------------------------------------------------------------


@pytest.mark.parametrize(
    "r,f,expected",
    [
        (5, 5, "Campioni"),
        (4, 4, "Fedeli"),
        (5, 1, "Nuovi"),
        (4, 1, "Promettenti"),
        (5, 3, "Potenziali fedeli"),
        (3, 3, "Da seguire"),
        (3, 1, "In assopimento"),
        (2, 4, "A rischio"),
        (1, 5, "Da non perdere"),
        (1, 1, "Dormienti"),
    ],
)
def test_segment_from_r_and_f_scores(r, f, expected):
    assert rfm_segment(r, f) == expected


def test_every_score_pair_has_a_known_segment():
    names = {rfm_segment(r, f) for r in range(1, 6) for f in range(1, 6)}
    assert names == set(RFM_SEGMENT_NAMES)


# --- churn_features ---------------------------------------------------------

CHURN_CUTOFF = pd.Timestamp("2011-01-01")


def line(customer, invoice, date, revenue, stock="X", country="United Kingdom"):
    return {
        "customer_id": customer,
        "invoice": invoice,
        "invoice_date": pd.Timestamp(date),
        "revenue": revenue,
        "stock_code": stock,
        "country": country,
    }


@pytest.fixture
def churn_sales():
    return pd.DataFrame(
        [
            # cliente 1: tre ordini prima del taglio, uno dopo
            line(1, "A1", "2010-06-01", 100.0, "X"),
            line(1, "A2", "2010-11-15", 50.0, "X"),
            line(1, "A2", "2010-11-15", 50.0, "Y"),
            line(1, "A3", "2010-12-20", 100.0, "Z"),
            line(1, "A4", "2011-02-01", 999.0, "W"),
            # cliente 2: un solo ordine, dalla Germania
            line(2, "B1", "2010-09-01", 40.0, "X", "Germany"),
        ]
    )


@pytest.fixture
def churn_returns():
    return pd.DataFrame(
        [
            line(1, "C1", "2010-12-01", -30.0),
            line(1, "C2", "2011-01-15", -100.0),  # dopo il taglio: ignorato
        ]
    )


@pytest.fixture
def cf(churn_sales, churn_returns):
    return churn_features(churn_sales, churn_returns, CHURN_CUTOFF)


def test_churn_features_include_rfm(cf):
    assert cf.loc[1, "recency"] == 12
    assert cf.loc[1, "frequency"] == 3
    assert cf.loc[1, "monetary"] == 300.0
    assert cf.loc[1, "tenure"] == 214


def test_average_order_value(cf):
    assert cf.loc[1, "avg_order_value"] == 100.0


def test_average_gap_between_purchase_days(cf):
    # giorni di acquisto: 1 giugno, 15 novembre, 20 dicembre -> (214 - 12) / 2
    assert cf.loc[1, "avg_gap_days"] == 101.0


def test_single_purchase_gap_is_the_tenure(cf):
    assert cf.loc[2, "avg_gap_days"] == 122.0


def test_activity_in_last_90_days(cf):
    assert cf.loc[1, "orders_90d"] == 2
    assert cf.loc[1, "revenue_90d"] == 200.0
    assert cf.loc[2, "orders_90d"] == 0
    assert cf.loc[2, "revenue_90d"] == 0.0


def test_activity_in_the_previous_90_days(cf):
    assert cf.loc[1, "orders_prev_90d"] == 0
    assert cf.loc[2, "orders_prev_90d"] == 1


def test_distinct_products(cf):
    assert cf.loc[1, "n_products"] == 3


def test_return_rate_uses_only_returns_before_cutoff(cf):
    assert cf.loc[1, "return_rate"] == pytest.approx(0.1)
    assert cf.loc[2, "return_rate"] == 0.0


def test_uk_flag(cf):
    assert cf.loc[1, "is_uk"] == 1
    assert cf.loc[2, "is_uk"] == 0


def test_churn_features_ignore_the_future(churn_sales, churn_returns):
    altered_sales = churn_sales.copy()
    future = altered_sales["invoice_date"] >= CHURN_CUTOFF
    altered_sales.loc[future, "revenue"] = 1e6
    altered_returns = churn_returns.copy()
    altered_returns.loc[
        altered_returns["invoice_date"] >= CHURN_CUTOFF, "revenue"
    ] = -1e6
    before = churn_features(churn_sales, churn_returns, CHURN_CUTOFF)
    after = churn_features(altered_sales, altered_returns, CHURN_CUTOFF)
    pd.testing.assert_frame_equal(before, after)
