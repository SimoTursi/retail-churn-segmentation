import pandas as pd
import pytest

from src.features import RFM_SEGMENT_NAMES, compute_rfm, rfm_scores, rfm_segment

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
