"""Le query SQL devono dare gli stessi numeri di pandas sui dati veri."""

import duckdb
import pandas as pd
import pytest

from src.churn import churn_labels, temporal_cutoffs
from src.data import PROJECT_ROOT, RAW_PATH, clean_transactions, load_raw
from src.features import compute_rfm, rfm_scores, rfm_segment
from src.sql_runner import SQL_DIR, run_sql_file
from src.targeting import assign_actions

pytestmark = pytest.mark.skipif(
    not RAW_PATH.exists(), reason="serve data/raw/online_retail_II.csv"
)


@pytest.fixture(scope="module")
def pandas_sales():
    sales, _, _ = clean_transactions(load_raw())
    return sales


@pytest.fixture(scope="module")
def con():
    """Database in memoria con le tabelle create da tutte le query, in ordine."""
    with pytest.MonkeyPatch.context() as mp, duckdb.connect() as connection:
        mp.chdir(PROJECT_ROOT)  # le query usano percorsi relativi al repo
        for path in sorted(SQL_DIR.glob("*.sql")):
            run_sql_file(connection, path)
        yield connection


@pytest.fixture(scope="module")
def sql_sales(con):
    return con.execute("SELECT * FROM sales").df()


def test_clean_sales_has_same_columns_and_row_count(pandas_sales, sql_sales):
    assert list(sql_sales.columns) == list(pandas_sales.columns)
    assert len(sql_sales) == len(pandas_sales)


def test_clean_sales_matches_pandas_for_every_customer(pandas_sales, sql_sales):
    def per_customer(sales):
        return sales.groupby("customer_id").agg(
            rows=("invoice", "size"),
            units=("quantity", "sum"),
            revenue=("revenue", "sum"),
            last_purchase=("invoice_date", "max"),
        )

    # I tipi interi hanno nomi diversi (int64 e Int64): contano solo i valori.
    pd.testing.assert_frame_equal(
        per_customer(sql_sales),
        per_customer(pandas_sales),
        check_dtype=False,
        check_index_type=False,
    )


def test_monthly_kpis_match_pandas(pandas_sales, con):
    month = pandas_sales["invoice_date"].dt.to_period("M").dt.to_timestamp()
    expected = (
        pandas_sales.groupby(month.rename("month"))
        .agg(
            revenue=("revenue", "sum"),
            orders=("invoice", "nunique"),
            active_customers=("customer_id", "nunique"),
        )
        .reset_index()
    )
    expected["revenue_mom_pct"] = 100 * expected["revenue"].pct_change(1)
    expected["revenue_yoy_pct"] = 100 * expected["revenue"].pct_change(12)

    result = con.execute("SELECT * FROM monthly_kpis ORDER BY month").df()

    assert len(result) == 25  # dicembre 2009 - dicembre 2011, nessun mese mancante
    pd.testing.assert_frame_equal(result[expected.columns], expected, check_dtype=False)


def test_customer_rfm_matches_pandas(pandas_sales, con):
    snapshot = pandas_sales["invoice_date"].max().normalize() + pd.Timedelta(days=1)
    expected = compute_rfm(pandas_sales, snapshot)
    expected = expected.join(rfm_scores(expected))
    expected["rfm_segment"] = [
        rfm_segment(r, f)
        for r, f in zip(expected["r_score"], expected["f_score"], strict=True)
    ]

    result = con.execute("SELECT * FROM customer_rfm ORDER BY customer_id").df()

    pd.testing.assert_frame_equal(
        result, expected.sort_index().reset_index(), check_dtype=False
    )


def test_cohort_retention_matches_pandas(pandas_sales, con):
    period = pandas_sales["invoice_date"].dt.to_period("M")
    months = pd.DataFrame(
        {
            "customer_id": pandas_sales["customer_id"],
            "month": period.dt.year * 12 + period.dt.month,
        }
    ).drop_duplicates()
    first = months.groupby("customer_id")["month"].transform("min")
    months["months_since_first"] = months["month"] - first
    expected = (
        months.groupby([first.rename("cohort"), "months_since_first"])
        .size()
        .rename("active_customers")
        .reset_index()
    )
    size = expected.groupby("cohort")["active_customers"].transform("first")
    expected["retention_pct"] = 100 * expected["active_customers"] / size

    result = con.execute(
        """
        SELECT
            year(cohort_month) * 12 + month(cohort_month) AS cohort,
            months_since_first,
            active_customers,
            retention_pct
        FROM cohort_retention
        ORDER BY cohort, months_since_first
        """
    ).df()

    pd.testing.assert_frame_equal(result, expected, check_dtype=False)


def test_churn_labels_match_pandas(pandas_sales, con):
    _, cutoff = temporal_cutoffs(pandas_sales)
    labels = churn_labels(pandas_sales, cutoff)
    rfm = compute_rfm(pandas_sales, cutoff)[["recency", "frequency", "monetary"]]
    expected = rfm.loc[labels.index].join(labels).sort_index().reset_index()

    result = con.execute("SELECT * FROM churn_labels ORDER BY customer_id").df()

    assert (result["cutoff_date"] == cutoff).all()
    pd.testing.assert_frame_equal(
        result.drop(columns="cutoff_date"), expected, check_dtype=False
    )


def test_retention_targets_match_pandas(con):
    path = PROJECT_ROOT / "reports" / "retention_targets.csv"
    python_targets = pd.read_csv(path, index_col="customer_id").sort_index()
    expected = assign_actions(python_targets[["churn_probability", "clv_12m"]])
    columns = ["churn_probability", "clv_12m", "action", "expected_return"]

    result = (
        con.execute("SELECT * FROM retention_targets")
        .df()
        .set_index("customer_id")
        .sort_index()
    )

    # Stessa azione della lista finale, stesso valore atteso a parità di input.
    assert result["action"].tolist() == python_targets["action"].tolist()
    pd.testing.assert_frame_equal(
        result[columns], expected[columns], check_dtype=False, check_index_type=False
    )
