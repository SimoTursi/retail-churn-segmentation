import pandas as pd
import pytest

from src.data import LOG_COLUMNS, clean_transactions, load_raw

RAW_COLUMNS = [
    "Invoice",
    "StockCode",
    "Description",
    "Quantity",
    "InvoiceDate",
    "Price",
    "Customer ID",
    "Country",
]


def row(
    invoice="100001",
    stock="85048",
    qty=2,
    date="2010-01-10 10:00:00",
    price=1.5,
    customer=12345.0,
    country="United Kingdom",
    desc="PRODUCT",
):
    return [invoice, stock, desc, qty, date, price, customer, country]


@pytest.fixture
def write_csv(tmp_path):
    def _write(rows):
        path = tmp_path / "raw.csv"
        pd.DataFrame(rows, columns=RAW_COLUMNS).to_csv(path, index=False)
        return path

    return _write


def clean(write_csv, rows):
    return clean_transactions(load_raw(write_csv(rows)))


# --- load_raw ---------------------------------------------------------------


def test_load_raw_renames_columns_to_snake_case(write_csv):
    df = load_raw(write_csv([row()]))
    assert list(df.columns) == [
        "invoice",
        "stock_code",
        "description",
        "quantity",
        "invoice_date",
        "price",
        "customer_id",
        "country",
        "revenue",
    ]


def test_load_raw_parses_types(write_csv):
    df = load_raw(write_csv([row(invoice="C100002", stock="85048")]))
    assert pd.api.types.is_datetime64_any_dtype(df["invoice_date"])
    assert df.loc[0, "invoice"] == "C100002"
    assert df.loc[0, "stock_code"] == "85048"
    assert df.loc[0, "customer_id"] == 12345
    assert str(df["customer_id"].dtype) == "Int64"


def test_load_raw_computes_revenue_as_quantity_times_price(write_csv):
    df = load_raw(write_csv([row(qty=3, price=2.5)]))
    assert df.loc[0, "revenue"] == pytest.approx(7.5)


# --- clean_transactions -----------------------------------------------------


def test_exact_duplicates_are_removed(write_csv):
    sales, _, _ = clean(write_csv, [row(), row()])
    assert len(sales) == 1


def test_cancellations_go_to_returns_not_sales(write_csv):
    rows = [row(invoice="100001"), row(invoice="C100002", stock="22041", qty=-1)]
    sales, returns, _ = clean(write_csv, rows)
    assert not sales["invoice"].str.startswith("C").any()
    assert list(returns["invoice"]) == ["C100002"]


def test_bad_debt_adjustment_invoices_are_removed(write_csv):
    rows = [row(), row(invoice="A506401", stock="B", qty=1, price=100.0)]
    sales, _, _ = clean(write_csv, rows)
    assert list(sales["invoice"]) == ["100001"]


@pytest.mark.parametrize(
    "code", ["POST", "DOT", "M", "m", "D", "C2", "BANK CHARGES", "gift_0001_20"]
)
def test_non_product_codes_are_removed(write_csv, code):
    sales, _, _ = clean(write_csv, [row(), row(invoice="100002", stock=code)])
    assert code not in set(sales["stock_code"])


def test_dotcom_product_codes_are_kept(write_csv):
    sales, _, _ = clean(write_csv, [row(stock="DCGS0058")])
    assert list(sales["stock_code"]) == ["DCGS0058"]


def test_rows_without_customer_id_are_removed(write_csv):
    rows = [row(), row(invoice="100002", customer=None)]
    sales, _, _ = clean(write_csv, rows)
    assert sales["customer_id"].notna().all()
    assert len(sales) == 1


@pytest.mark.parametrize("qty,price", [(0, 1.0), (-3, 1.0), (2, 0.0), (2, -11.0)])
def test_non_positive_quantity_or_price_is_removed(write_csv, qty, price):
    rows = [row(), row(invoice="100002", qty=qty, price=price)]
    sales, _, _ = clean(write_csv, rows)
    assert list(sales["invoice"]) == ["100001"]


def test_sale_cancelled_by_matching_return_is_removed(write_csv):
    rows = [
        row(invoice="100001", qty=80995, date="2011-12-09 09:15:00"),
        row(invoice="C100002", qty=-80995, date="2011-12-09 09:27:00"),
        row(invoice="100003", stock="22041", qty=5),
    ]
    sales, _, _ = clean(write_csv, rows)
    assert list(sales["invoice"]) == ["100003"]


def test_return_before_sale_does_not_cancel_it(write_csv):
    rows = [
        row(invoice="C100001", qty=-2, date="2010-01-01 10:00:00"),
        row(invoice="100002", qty=2, date="2010-02-01 10:00:00"),
    ]
    sales, _, _ = clean(write_csv, rows)
    assert list(sales["invoice"]) == ["100002"]


def test_one_return_cancels_only_one_sale(write_csv):
    rows = [
        row(invoice="100001", qty=2, date="2010-01-01 10:00:00"),
        row(invoice="100002", qty=2, date="2010-01-05 10:00:00"),
        row(invoice="C100003", qty=-2, date="2010-01-06 10:00:00"),
    ]
    sales, _, _ = clean(write_csv, rows)
    # viene annullata la vendita più recente precedente al reso
    assert list(sales["invoice"]) == ["100001"]


def test_cleaning_log_tracks_rows_and_revenue_removed(write_csv):
    rows = [
        row(invoice="100001", qty=2, price=10.0),  # tenuta: 20
        row(invoice="100002", qty=1, price=5.0, customer=None),  # senza cliente: 5
        row(invoice="100003", stock="POST", qty=1, price=18.0),  # non prodotto: 18
    ]
    sales, _, log = clean(write_csv, rows)
    assert list(log.columns) == LOG_COLUMNS
    by_step = log.set_index("step")
    assert by_step.loc["missing_customer_id", "rows_removed"] == 1
    assert by_step.loc["missing_customer_id", "revenue_removed"] == pytest.approx(5.0)
    assert by_step.loc["non_product_codes", "revenue_removed"] == pytest.approx(18.0)
    assert log["rows_after"].iloc[-1] == len(sales) == 1
