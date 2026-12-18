"""Chi riceve un'offerta di retention: valore atteso dell'intervento.

valore atteso = P(churn) x CLV x margine x tasso di recupero - costo dell'offerta

Il tasso di recupero e i costi delle offerte non sono nei dati: sono ipotesi,
dichiarate qui sotto e analizzate con scenari (10%, 20%, 30%).
"""

from dataclasses import dataclass

import pandas as pd

from src.churn import (
    active_customers,
    build_training_set,
    make_logistic,
    temporal_cutoffs,
    training_cutoffs,
)
from src.clv import btyd_clv, btyd_summary, fit_btyd, simple_clv
from src.data import INTERIM_DIR, PROJECT_ROOT
from src.features import CHURN_FEATURES, churn_features
from src.segmentation import build_customer_segments


@dataclass(frozen=True)
class Offer:
    name: str
    cost: float  # costo per cliente contattato (sconto, spedizione, gestione)
    recovery_share: float  # quota del tasso di recupero base che l'offerta ottiene


# --- Ipotesi (non nei dati) -------------------------------------------------
# Margine lordo sul fatturato: il valore recuperato è profitto, non fatturato.
MARGIN = 0.30
# Tasso di recupero dell'offerta forte: quota di churner che resta grazie all'offerta.
BASE_RECOVERY = 0.20
RECOVERY_SCENARIOS = [0.10, 0.20, 0.30]
# Offerta forte: buono di circa il 15% sull'ordine mediano (301 sterline).
# Offerta leggera: email personalizzata con spedizione gratuita; recupera la metà.
OFFERS = (
    Offer("Offerta forte", cost=40.0, recovery_share=1.0),
    Offer("Offerta leggera", cost=10.0, recovery_share=0.5),
)
NO_ACTION = "Nessuna azione"
ACTIONS = [o.name for o in OFFERS] + [NO_ACTION]


def expected_value(churn_probability, clv, recovery, cost, margin=MARGIN):
    """Profitto atteso dal contatto: valore salvato in media meno il costo."""
    return churn_probability * clv * margin * recovery - cost


def assign_actions(
    customers: pd.DataFrame,
    recovery: float = BASE_RECOVERY,
    margin: float = MARGIN,
    offers=OFFERS,
) -> pd.DataFrame:
    """Per ogni cliente l'offerta con il valore atteso più alto, se positivo."""
    out = customers.copy()
    ev = pd.DataFrame(
        {
            o.name: expected_value(
                out["churn_probability"],
                out["clv_12m"],
                recovery * o.recovery_share,
                o.cost,
                margin,
            )
            for o in offers
        }
    )
    best = ev.idxmax(axis=1)
    best_value = ev.max(axis=1)
    out["action"] = best.where(best_value > 0, NO_ACTION)
    out["expected_return"] = best_value.where(best_value > 0, 0.0)
    for o in offers:
        out[f"ev_{o.name.split()[-1]}"] = ev[o.name]
    return out


def campaign_summary(targets: pd.DataFrame, offers=OFFERS) -> pd.DataFrame:
    """Clienti, costo e ritorno atteso per azione."""
    cost = {o.name: o.cost for o in offers} | {NO_ACTION: 0.0}
    actions = [o.name for o in offers] + [NO_ACTION]
    grouped = targets.groupby("action")
    summary = pd.DataFrame(
        {
            "clienti": grouped.size(),
            "churn_medio": grouped["churn_probability"].mean(),
            "clv_medio": grouped["clv_12m"].mean(),
            "ritorno_atteso": grouped["expected_return"].sum(),
        }
    ).reindex(actions)
    summary["clienti"] = summary["clienti"].fillna(0).astype(int)
    summary["ritorno_atteso"] = summary["ritorno_atteso"].fillna(0.0)
    summary["costo"] = summary["clienti"] * summary.index.map(cost)
    return summary


def recovery_sensitivity(
    customers: pd.DataFrame, recoveries, margin: float = MARGIN, offers=OFFERS
) -> pd.DataFrame:
    """Campagna e ritorno atteso al variare del tasso di recupero."""
    rows = []
    for r in recoveries:
        s = campaign_summary(assign_actions(customers, r, margin, offers), offers)
        contacted = s.drop(index=NO_ACTION)
        row = {"tasso_recupero": r}
        row |= {f"clienti_{a}": int(s.loc[a, "clienti"]) for a in s.index}
        row |= {
            "clienti_contattati": int(contacted["clienti"].sum()),
            "costo": contacted["costo"].sum(),
            "ritorno_atteso": contacted["ritorno_atteso"].sum(),
        }
        rows.append(row)
    return pd.DataFrame(rows)


def policy_errors(
    targets: pd.DataFrame,
    churned: pd.Series,
    recovery: float = BASE_RECOVERY,
    margin: float = MARGIN,
    offers=OFFERS,
) -> dict:
    """Errori e risultato della politica, confrontata con il churn reale.

    - falsi positivi: offerta a chi sarebbe rimasto comunque (costo sprecato)
    - falsi negativi: churner senza offerta (margine dei 12 mesi a rischio)
    - ritorno realizzato: margine recuperato dai churner contattati, con il
      tasso di recupero ipotizzato, meno il costo di tutte le offerte
    """
    cost = {o.name: o.cost for o in offers} | {NO_ACTION: 0.0}
    share = {o.name: o.recovery_share for o in offers} | {NO_ACTION: 0.0}
    churned = churned.reindex(targets.index).astype(bool)
    contacted = targets["action"] != NO_ACTION
    fp = contacted & ~churned
    fn = ~contacted & churned
    saved = contacted & churned
    total_cost = float(targets["action"].map(cost).sum())
    recovered = (
        targets.loc[saved, "clv_12m"]
        * margin
        * recovery
        * targets.loc[saved, "action"].map(share)
    ).sum()
    return {
        "contattati": int(contacted.sum()),
        "churner_contattati": int((contacted & churned).sum()),
        "falsi_positivi": int(fp.sum()),
        "costo_falsi_positivi": float(targets.loc[fp, "action"].map(cost).sum()),
        "falsi_negativi": int(fn.sum()),
        "margine_falsi_negativi": float(targets.loc[fn, "clv_12m"].sum() * margin),
        "costo_totale": total_cost,
        "ritorno_realizzato": float(recovered - total_cost),
    }


def score_current_customers(sales: pd.DataFrame, returns: pd.DataFrame) -> pd.DataFrame:
    """Probabilità di churn e CLV per i clienti attivi alla fine dei dati.

    Il modello (regressione logistica, step 4) è riallenato su tutti i tagli
    mensili con etichetta completa e applicato al giorno dopo l'ultima vendita.
    """
    first_cutoff, _ = temporal_cutoffs(sales)
    now = sales["invoice_date"].max().normalize() + pd.Timedelta(days=1)
    train = build_training_set(sales, returns, training_cutoffs(first_cutoff, now))
    model = make_logistic().fit(train[CHURN_FEATURES], train["churned"])

    customers = active_customers(sales, now)
    features = churn_features(sales, returns, now).loc[customers]
    scored = pd.DataFrame(index=customers)
    scored["churn_probability"] = model.predict_proba(features[CHURN_FEATURES])[:, 1]
    scored["clv_12m"] = simple_clv(sales, now).reindex(customers, fill_value=0.0)
    summary = btyd_summary(sales, now)
    bg, gg = fit_btyd(summary)
    scored["clv_btyd"] = btyd_clv(bg, gg, summary).reindex(customers)
    scored.attrs["scoring_date"] = str(now.date())
    scored.attrs["n_training_cutoffs"] = int(train["cutoff"].nunique())
    return scored


def build_retention_targets(sales: pd.DataFrame, returns: pd.DataFrame) -> pd.DataFrame:
    """La tabella finale: cliente, segmento, rischio, valore e azione consigliata."""
    scored = score_current_customers(sales, returns)
    segments = build_customer_segments(sales)[["cluster_name", "rfm_segment"]]
    targets = assign_actions(scored.join(segments))
    targets = targets.rename(columns={"cluster_name": "segment"})
    columns = [
        "segment",
        "rfm_segment",
        "churn_probability",
        "clv_12m",
        "clv_btyd",
        "action",
        "expected_return",
    ]
    out = targets.sort_values("expected_return", ascending=False)[columns]
    out.attrs = scored.attrs
    return out


def main() -> None:
    sales = pd.read_parquet(INTERIM_DIR / "sales.parquet")
    returns = pd.read_parquet(INTERIM_DIR / "returns.parquet")
    targets = build_retention_targets(sales, returns)
    out = PROJECT_ROOT / "reports" / "retention_targets.csv"
    targets.round(4).to_csv(out, index_label="customer_id")
    print(f"Clienti attivi al {targets.attrs['scoring_date']}: {len(targets):,}")
    print(campaign_summary(targets).round(1).to_string())
    print(recovery_sensitivity(targets, RECOVERY_SCENARIOS).round(1).to_string())
    print(f"Salvato {out.relative_to(PROJECT_ROOT)}")


if __name__ == "__main__":
    main()
