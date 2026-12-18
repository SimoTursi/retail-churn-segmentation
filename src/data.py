"""Caricamento e pulizia del dataset Online Retail II.

Uso tipico:
    raw = load_raw(RAW_PATH)
    sales, returns, log = clean_transactions(raw)

`sales` contiene solo vendite valide di prodotti a clienti identificati;
`returns` contiene i resi (fatture "C") degli stessi clienti; `log` misura
quante righe e quanto fatturato toglie ogni passo di pulizia.
"""

from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
RAW_PATH = PROJECT_ROOT / "data" / "raw" / "online_retail_II.csv"
INTERIM_DIR = PROJECT_ROOT / "data" / "interim"

COLUMN_NAMES = {
    "Invoice": "invoice",
    "StockCode": "stock_code",
    "Description": "description",
    "Quantity": "quantity",
    "InvoiceDate": "invoice_date",
    "Price": "price",
    "Customer ID": "customer_id",
    "Country": "country",
}

# Codici che non sono prodotti: spese di spedizione, sconti, rettifiche
# manuali, commissioni, buoni regalo, campioni e prodotti di test.
# I codici DCGS* invece sono prodotti veri (venduti tramite dotcomgiftshop).
NON_PRODUCT_CODES = {
    "POST",
    "DOT",
    "C2",
    "C3",
    "M",
    "D",
    "S",
    "B",
    "BANK CHARGES",
    "AMAZONFEE",
    "ADJUST",
    "ADJUST2",
    "GIFT",
    "TEST001",
    "TEST002",
}
NON_PRODUCT_PREFIXES = ("GIFT_",)

LOG_COLUMNS = ["step", "rows_removed", "revenue_removed", "rows_after"]


def load_raw(path: str | Path = RAW_PATH) -> pd.DataFrame:
    """Legge il CSV originale (senza modificarlo) con tipi e nomi di colonna puliti."""
    df = pd.read_csv(path, dtype={"Invoice": str, "StockCode": str})
    df = df.rename(columns=COLUMN_NAMES)
    df["invoice_date"] = pd.to_datetime(df["invoice_date"])
    df["customer_id"] = df["customer_id"].astype("Int64")
    df["revenue"] = df["quantity"] * df["price"]
    return df


def is_cancellation(df: pd.DataFrame) -> pd.Series:
    return df["invoice"].str.startswith("C")


def is_non_product(df: pd.DataFrame) -> pd.Series:
    code = df["stock_code"].str.strip().str.upper()
    return code.isin(NON_PRODUCT_CODES) | code.str.startswith(NON_PRODUCT_PREFIXES)


def remove_cancelled_sales(sales: pd.DataFrame, returns: pd.DataFrame) -> pd.DataFrame:
    """Toglie le vendite annullate da un reso corrispondente.

    Un reso annulla la vendita più recente, precedente al reso, dello stesso
    cliente, stesso prodotto e stessa quantità (con segno opposto). Ogni reso
    annulla al massimo una vendita e ogni vendita è annullata al massimo una
    volta. Serve a eliminare ordini enormi inseriti per errore e subito
    annullati, che altrimenti gonfiano il fatturato di pochi clienti.
    """
    keys = ["customer_id", "stock_code", "quantity"]
    ret = returns.assign(quantity=-returns["quantity"])[keys + ["invoice_date"]]
    candidates = ret.reset_index(names="return_idx").merge(
        sales[keys + ["invoice_date"]].reset_index(names="sale_idx"),
        on=keys,
        suffixes=("_return", "_sale"),
    )
    candidates = candidates[
        candidates["invoice_date_sale"] <= candidates["invoice_date_return"]
    ]
    matched = (
        candidates.sort_values("invoice_date_sale", ascending=False)
        .drop_duplicates("return_idx")
        .drop_duplicates("sale_idx")
    )
    return sales.drop(index=matched["sale_idx"])


def clean_transactions(
    df: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Pulisce le transazioni grezze.

    Restituisce (sales, returns, log). L'ordine dei passi conta: l'impatto
    dei clienti senza ID è misurato solo sulle vendite di prodotti valide.
    """
    log = []

    def record(step: str, before: pd.DataFrame, after: pd.DataFrame) -> None:
        removed = before.loc[before.index.difference(after.index)]
        log.append(
            {
                "step": step,
                "rows_removed": len(removed),
                "revenue_removed": removed["revenue"].sum(),
                "rows_after": len(after),
            }
        )

    current = df.reset_index(drop=True)

    steps = [
        ("duplicates", lambda d: d[~d.duplicated()]),
        ("cancellations", lambda d: d[~is_cancellation(d)]),
        ("bad_debt_adjustments", lambda d: d[~d["invoice"].str.startswith("A")]),
        ("non_product_codes", lambda d: d[~is_non_product(d)]),
        (
            "non_positive_qty_or_price",
            lambda d: d[(d["quantity"] > 0) & (d["price"] > 0)],
        ),
        ("missing_customer_id", lambda d: d[d["customer_id"].notna()]),
    ]
    deduplicated = current[~current.duplicated()]
    for name, apply in steps:
        after = apply(current)
        record(name, current, after)
        current = after

    returns = deduplicated[
        is_cancellation(deduplicated)
        & ~is_non_product(deduplicated)
        & deduplicated["customer_id"].notna()
    ]

    after = remove_cancelled_sales(current, returns)
    record("cancelled_sales", current, after)
    sales = after.reset_index(drop=True)

    return sales, returns.reset_index(drop=True), pd.DataFrame(log, columns=LOG_COLUMNS)


def save_interim(sales: pd.DataFrame, returns: pd.DataFrame, log: pd.DataFrame) -> None:
    INTERIM_DIR.mkdir(parents=True, exist_ok=True)
    sales.to_parquet(INTERIM_DIR / "sales.parquet", index=False)
    returns.to_parquet(INTERIM_DIR / "returns.parquet", index=False)
    log.to_csv(INTERIM_DIR / "cleaning_log.csv", index=False)


def main() -> None:
    sales, returns, log = clean_transactions(load_raw())
    save_interim(sales, returns, log)
    print(log.to_string(index=False))
    print(
        f"\nVendite pulite: {len(sales):,} righe, "
        f"{sales['customer_id'].nunique():,} clienti"
    )


if __name__ == "__main__":
    main()
