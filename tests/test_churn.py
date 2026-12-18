import numpy as np
import pandas as pd
import pytest

from src.churn import (
    active_customers,
    build_churn_dataset,
    build_training_set,
    churn_labels,
    cumulative_gains,
    evaluate_scores,
    horizon_sensitivity,
    interpurchase_gaps,
    make_logistic,
    make_xgboost,
    temporal_cutoffs,
    training_cutoffs,
)
from src.features import CHURN_FEATURES

CUTOFF = pd.Timestamp("2011-01-01")
HORIZON = 90


def sale(customer, invoice, date, revenue=10.0):
    return {
        "customer_id": customer,
        "invoice": invoice,
        "invoice_date": pd.Timestamp(date),
        "revenue": revenue,
        "stock_code": "X",
        "country": "United Kingdom",
    }


@pytest.fixture
def sales():
    return pd.DataFrame(
        [
            # cliente 1: compra prima e dopo il taglio -> resta (churned = 0)
            sale(1, "A1", "2010-11-01"),
            sale(1, "A2", "2011-02-01"),
            # cliente 2: compra solo prima del taglio -> churn (1)
            sale(2, "B1", "2010-12-15"),
            # cliente 3: torna, ma dopo la finestra di 90 giorni -> churn (1)
            sale(3, "C1", "2010-10-01"),
            sale(3, "C2", "2011-05-01"),
            # cliente 4: ultimo acquisto più di un anno prima del taglio -> escluso
            sale(4, "D1", "2009-06-01"),
            # cliente 5: primo acquisto dopo il taglio -> escluso (non esisteva)
            sale(5, "E1", "2011-01-10"),
            # vendita che chiude i dati: la finestra 2011-01-01 + 90 giorni è completa
            sale(1, "A3", "2011-06-30"),
        ]
    )


@pytest.fixture
def returns():
    return pd.DataFrame(columns=["customer_id", "invoice_date", "revenue"]).astype(
        {"invoice_date": "datetime64[us]", "revenue": float}
    )


# --- interpurchase_gaps -----------------------------------------------------


def test_gaps_are_days_between_consecutive_purchase_days():
    df = pd.DataFrame(
        [
            sale(1, "A1", "2010-01-01 09:00"),
            sale(1, "A2", "2010-01-11 15:00"),
            sale(1, "A3", "2010-02-10 10:00"),
        ]
    )
    assert interpurchase_gaps(df).tolist() == [10, 30]


def test_two_orders_on_the_same_day_are_one_purchase_day():
    df = pd.DataFrame(
        [
            sale(1, "A1", "2010-01-01 09:00"),
            sale(1, "A2", "2010-01-01 17:00"),
            sale(1, "A3", "2010-01-06 10:00"),
        ]
    )
    assert interpurchase_gaps(df).tolist() == [5]


def test_gaps_are_not_computed_across_customers():
    df = pd.DataFrame([sale(1, "A1", "2010-01-01"), sale(2, "B1", "2010-03-01")])
    assert interpurchase_gaps(df).empty


# --- churn_labels -----------------------------------------------------------


def test_customer_who_buys_inside_the_window_is_not_churned(sales):
    labels = churn_labels(sales, CUTOFF, HORIZON)
    assert labels.loc[1] == 0


def test_customer_who_never_comes_back_is_churned(sales):
    labels = churn_labels(sales, CUTOFF, HORIZON)
    assert labels.loc[2] == 1


def test_purchase_after_the_window_does_not_count(sales):
    labels = churn_labels(sales, CUTOFF, HORIZON)
    assert labels.loc[3] == 1


def test_customers_inactive_for_more_than_lookback_are_excluded(sales):
    labels = churn_labels(sales, CUTOFF, HORIZON, lookback_days=365)
    assert 4 not in labels.index


def test_customers_whose_first_purchase_is_after_cutoff_are_excluded(sales):
    labels = churn_labels(sales, CUTOFF, HORIZON)
    assert 5 not in labels.index


def test_incomplete_label_window_raises(sales):
    late_cutoff = pd.Timestamp("2011-05-01")  # + 90 giorni va oltre la fine dei dati
    with pytest.raises(ValueError, match="finestra"):
        churn_labels(sales, late_cutoff, HORIZON)


def test_active_customers_need_no_label_window(sales):
    # alla fine dei dati non c'è una finestra per l'etichetta, ma i clienti attivi sì
    end = pd.Timestamp("2011-07-01")
    assert sorted(active_customers(sales, end)) == [1, 2, 3, 5]


def test_active_customers_are_the_labelled_population(sales):
    labels = churn_labels(sales, CUTOFF, HORIZON)
    assert sorted(active_customers(sales, CUTOFF)) == sorted(labels.index)


# --- build_churn_dataset: niente data leakage -------------------------------


def test_dataset_has_churn_features_and_label(sales, returns):
    data = build_churn_dataset(sales, returns, CUTOFF, HORIZON)
    assert list(data.columns) == [*CHURN_FEATURES, "churned"]
    assert sorted(data.index) == [1, 2, 3]


def test_features_use_only_sales_before_cutoff(sales, returns):
    data = build_churn_dataset(sales, returns, CUTOFF, HORIZON)
    # cliente 1: un solo ordine prima del taglio, ultimo il 2010-11-01
    assert data.loc[1, "frequency"] == 1
    assert data.loc[1, "recency"] == 61


def test_changing_future_sales_does_not_change_features(sales, returns):
    future = sales["invoice_date"] >= CUTOFF
    altered = sales.copy()
    altered.loc[future, "revenue"] = 1_000_000.0
    before = build_churn_dataset(sales, returns, CUTOFF, HORIZON).drop(
        columns="churned"
    )
    after = build_churn_dataset(altered, returns, CUTOFF, HORIZON).drop(
        columns="churned"
    )
    pd.testing.assert_frame_equal(before, after)


# --- horizon_sensitivity ----------------------------------------------------


def test_sensitivity_reports_churn_rate_and_later_returns(sales):
    table = horizon_sensitivity(sales, CUTOFF, [90])
    row = table.set_index("horizon_days").loc[90]
    assert row["customers"] == 3
    assert row["churn_rate"] == pytest.approx(2 / 3)
    # dei due churner (2 e 3) solo il cliente 3 compra dopo la finestra
    assert row["returned_later"] == pytest.approx(1 / 2)


def test_longer_horizon_never_increases_churn(sales):
    table = horizon_sensitivity(sales, CUTOFF, [30, 90, 150])
    assert table["churn_rate"].is_monotonic_decreasing


# --- temporal_cutoffs -------------------------------------------------------


def test_test_cutoff_leaves_a_full_label_window(sales):
    train_cutoff, test_cutoff = temporal_cutoffs(sales, HORIZON)
    data_end = pd.Timestamp("2011-07-01")  # giorno dopo l'ultima vendita
    assert test_cutoff == data_end - pd.Timedelta(days=HORIZON)


def test_train_labels_end_before_test_cutoff(sales):
    train_cutoff, test_cutoff = temporal_cutoffs(sales, HORIZON)
    assert train_cutoff + pd.Timedelta(days=HORIZON) <= test_cutoff
    assert test_cutoff - train_cutoff == pd.Timedelta(days=365)


# --- training_cutoffs e build_training_set ----------------------------------


def test_training_cutoffs_are_monthly_and_labels_end_before_test():
    test_cutoff = pd.Timestamp("2011-07-13")
    cutoffs = training_cutoffs(pd.Timestamp("2010-07-13"), test_cutoff, 150)
    assert cutoffs[0] == pd.Timestamp("2010-07-13")
    assert cutoffs[-1] == pd.Timestamp("2011-02-13")
    assert len(cutoffs) == 8
    assert all(c + pd.Timedelta(days=150) <= test_cutoff for c in cutoffs)


def test_training_set_stacks_cutoffs(sales, returns):
    cutoffs = [pd.Timestamp("2010-12-01"), CUTOFF]
    data = build_training_set(sales, returns, cutoffs, HORIZON)
    sizes = [len(build_churn_dataset(sales, returns, c, HORIZON)) for c in cutoffs]
    assert len(data) == sum(sizes)
    assert set(data["cutoff"]) == set(cutoffs)


# --- metriche ---------------------------------------------------------------


def test_lift_and_recall_at_top_fraction():
    y = np.array([1, 1, 0, 0, 0, 1, 0, 0, 0, 0])
    scores = np.array([0.9, 0.8, 0.7, 0.6, 0.5, 0.4, 0.3, 0.2, 0.1, 0.0])
    m = evaluate_scores(y, scores, top_frac=0.2)
    # i primi 2 su 10 sono entrambi churner: precisione 1.0, base 0.3
    assert m["lift_top"] == pytest.approx(1 / 0.3)
    assert m["recall_top"] == pytest.approx(2 / 3)


def test_perfect_ranking_has_auc_one():
    y = np.array([0, 0, 1, 1])
    m = evaluate_scores(y, np.array([0.1, 0.2, 0.8, 0.9]))
    assert m["roc_auc"] == 1.0
    assert m["pr_auc"] == 1.0


def test_brier_only_for_probabilities():
    y = np.array([0, 1])
    assert np.isnan(evaluate_scores(y, np.array([10.0, 300.0]))["brier"])
    assert evaluate_scores(y, np.array([0.0, 1.0]))["brier"] == 0.0


def test_cumulative_gains_goes_from_zero_to_all_churners():
    y = np.array([1, 0, 1, 0])
    gains = cumulative_gains(y, np.array([0.9, 0.8, 0.7, 0.1]))
    assert gains["contacted"].iloc[0] == 0.0
    assert gains["captured"].iloc[0] == 0.0
    assert gains["contacted"].iloc[-1] == 1.0
    assert gains["captured"].iloc[-1] == 1.0
    assert gains["captured"].iloc[1] == 0.5  # contattato 1 su 4: preso 1 churner su 2


# --- modelli ----------------------------------------------------------------


@pytest.fixture
def toy_xy():
    rng = np.random.default_rng(0)
    X = pd.DataFrame(rng.exponential(50, size=(400, len(CHURN_FEATURES))))
    X.columns = CHURN_FEATURES
    y = (X["recency"] + rng.normal(0, 10, 400) > 50).astype(int)
    return X, y


@pytest.mark.parametrize("factory", [make_logistic, make_xgboost])
def test_models_learn_a_clear_signal(factory, toy_xy):
    X, y = toy_xy
    proba = factory().fit(X, y).predict_proba(X)[:, 1]
    assert ((proba >= 0) & (proba <= 1)).all()
    assert evaluate_scores(y, proba)["roc_auc"] > 0.9


def test_xgboost_is_reproducible(toy_xy):
    X, y = toy_xy
    a = make_xgboost().fit(X, y).predict_proba(X)[:, 1]
    b = make_xgboost().fit(X, y).predict_proba(X)[:, 1]
    np.testing.assert_array_equal(a, b)
