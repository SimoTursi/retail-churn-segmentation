"""Esporta in CSV le tabelle che alimentano la dashboard Power BI.

Python resta il motore del calcolo: Power BI legge solo questi file e si occupa
di modello dati, misure DAX e visualizzazione. Rilanciare `make dashboard`
aggiorna i CSV; in Power BI basta premere "Aggiorna".

Le etichette sono in inglese, come le figure del README, perché la dashboard
è pensata per essere mostrata (screenshot nel README).
"""

import pandas as pd

from src.data import INTERIM_DIR, PROJECT_ROOT
from src.viz import EN_LABELS

DASHBOARD_DIR = PROJECT_ROOT / "dashboard" / "data"
NOT_SCORED = "Not scored"

RFM_EN = {
    "Campioni": "Champions",
    "Fedeli": "Loyal",
    "Potenziali fedeli": "Potential loyalists",
    "Nuovi": "New",
    "Promettenti": "Promising",
    "Da seguire": "Need attention",
    "In assopimento": "About to sleep",
    "A rischio": "At risk",
    "Da non perdere": "Can't lose them",
    "Dormienti": "Hibernating",
}


def _purchase_info(sales: pd.DataFrame) -> pd.DataFrame:
    """Primo e ultimo acquisto e paese dell'ultimo acquisto per cliente."""
    ordered = sales.sort_values("invoice_date")
    grouped = ordered.groupby("customer_id")
    return pd.DataFrame(
        {
            "country": grouped["country"].last(),
            "first_purchase": grouped["invoice_date"].min().dt.normalize(),
            "last_purchase": grouped["invoice_date"].max().dt.normalize(),
        }
    )


def customers_table(
    sales: pd.DataFrame, segments: pd.DataFrame, targets: pd.DataFrame
) -> pd.DataFrame:
    """Un cliente per riga: RFM e segmenti di tutti, rischio e azione per gli attivi.

    `segments` copre tutti i clienti (fotografia di tutto il periodo);
    `targets` solo quelli attivi alla data della previsione. Per gli altri
    le colonne del modello restano vuote e l'azione è "Not scored".
    """
    rfm_cols = [
        "recency",
        "frequency",
        "monetary",
        "tenure",
        "r_score",
        "f_score",
        "m_score",
    ]
    model_cols = [
        "churn_probability",
        "clv_12m",
        "clv_btyd",
        "action",
        "expected_return",
    ]
    out = segments[rfm_cols + ["rfm_segment", "cluster_name"]].rename(
        columns={"cluster_name": "segment"}
    )
    out = out.join(_purchase_info(sales)).join(targets[model_cols])
    out["is_active"] = out.index.isin(targets.index)
    out["revenue_at_risk"] = out["churn_probability"] * out["clv_12m"]
    out["segment"] = out["segment"].map(EN_LABELS)
    out["rfm_segment"] = out["rfm_segment"].map(RFM_EN)
    out["action"] = out["action"].map(EN_LABELS).fillna(NOT_SCORED)
    out.index.name = "customer_id"
    return out.reset_index()


def sales_monthly(sales: pd.DataFrame) -> pd.DataFrame:
    """Fatturato, ordini e clienti attivi per mese e paese."""
    df = sales.assign(month=sales["invoice_date"].dt.to_period("M").dt.to_timestamp())
    out = (
        df.groupby(["month", "country"])
        .agg(
            revenue=("revenue", "sum"),
            orders=("invoice", "nunique"),
            active_customers=("customer_id", "nunique"),
        )
        .reset_index()
    )
    return out


def segments_summary(customers: pd.DataFrame) -> pd.DataFrame:
    """Profilo medio, quota di ricavi e campagna per segmento."""
    c = customers.assign(
        strong=customers["action"] == EN_LABELS["Offerta forte"],
        light=customers["action"] == EN_LABELS["Offerta leggera"],
    )
    out = c.groupby("segment").agg(
        customers=("customer_id", "size"),
        revenue=("monetary", "sum"),
        avg_recency=("recency", "mean"),
        avg_frequency=("frequency", "mean"),
        avg_monetary=("monetary", "mean"),
        active_customers=("is_active", "sum"),
        avg_churn_probability=("churn_probability", "mean"),
        revenue_at_risk=("revenue_at_risk", "sum"),
        strong_offers=("strong", "sum"),
        light_offers=("light", "sum"),
        expected_return=("expected_return", "sum"),
    )
    out.insert(1, "customer_share", out["customers"] / out["customers"].sum())
    out.insert(3, "revenue_share", out["revenue"] / out["revenue"].sum())
    return out.sort_values("revenue", ascending=False).reset_index()


def main() -> None:
    sales = pd.read_parquet(INTERIM_DIR / "sales.parquet")
    segments = pd.read_parquet(
        PROJECT_ROOT / "data" / "processed" / "customer_segments.parquet"
    )
    targets = pd.read_csv(
        PROJECT_ROOT / "reports" / "retention_targets.csv", index_col="customer_id"
    )
    customers = customers_table(sales, segments, targets)
    tables = {
        "customers.csv": customers,
        "sales_monthly.csv": sales_monthly(sales),
        "segments_summary.csv": segments_summary(customers),
    }
    DASHBOARD_DIR.mkdir(parents=True, exist_ok=True)
    for name, table in tables.items():
        numeric = table.select_dtypes("number").columns
        table = table.assign(**table[numeric].round(4))
        table.to_csv(DASHBOARD_DIR / name, index=False, date_format="%Y-%m-%d")
        print(f"{name}: {len(table):,} righe")


if __name__ == "__main__":
    main()
