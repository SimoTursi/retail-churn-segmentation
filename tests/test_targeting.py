import pandas as pd
import pytest

from src.targeting import (
    ACTIONS,
    Offer,
    assign_actions,
    campaign_summary,
    expected_value,
    policy_errors,
    recovery_sensitivity,
)

STRONG = Offer(name="Offerta forte", cost=40.0, recovery_share=1.0)
LIGHT = Offer(name="Offerta leggera", cost=10.0, recovery_share=0.5)


def test_expected_value_formula():
    # 0.5 x 1000 x margine 0.3 x recupero 0.2 - 10 = 20
    ev = expected_value(0.5, 1000.0, recovery=0.2, cost=10.0, margin=0.3)
    assert ev == pytest.approx(20.0)


def test_expected_value_is_vectorised():
    ev = expected_value(pd.Series([0.0, 1.0]), pd.Series([100.0, 100.0]), 0.5, 1.0, 1.0)
    assert ev.tolist() == [-1.0, 49.0]


@pytest.fixture
def customers():
    return pd.DataFrame(
        {
            "churn_probability": [0.8, 0.6, 0.05, 0.9],
            "clv_12m": [5000.0, 800.0, 5000.0, 20.0],
        },
        index=pd.Index([1, 2, 3, 4], name="customer_id"),
    )


def test_actions(customers):
    out = assign_actions(customers, recovery=0.2, margin=0.3, offers=(STRONG, LIGHT))
    # 1: alto rischio e alto valore -> offerta forte (0.8*5000*0.3*0.2-40 = 200)
    assert out.loc[1, "action"] == "Offerta forte"
    # 2: forte = 0.6*800*0.06-40 < 0; leggera = 0.6*800*0.03-10 = 4.4 > 0
    assert out.loc[2, "action"] == "Offerta leggera"
    # 3: rischio basso: nessuna offerta conviene
    assert out.loc[3, "action"] == "Nessuna azione"
    # 4: valore troppo basso
    assert out.loc[4, "action"] == "Nessuna azione"


def test_expected_return_is_zero_without_action(customers):
    out = assign_actions(customers, recovery=0.2, margin=0.3, offers=(STRONG, LIGHT))
    assert out.loc[3, "expected_return"] == 0.0
    assert out.loc[1, "expected_return"] == pytest.approx(200.0)
    assert out.loc[2, "expected_return"] == pytest.approx(4.4)


def test_campaign_summary_counts_every_action(customers):
    out = assign_actions(customers, recovery=0.2, margin=0.3, offers=(STRONG, LIGHT))
    summary = campaign_summary(out, offers=(STRONG, LIGHT))
    assert list(summary.index) == ACTIONS
    assert summary["clienti"].sum() == 4
    assert summary.loc["Offerta forte", "costo"] == 40.0
    assert summary.loc["Nessuna azione", "costo"] == 0.0
    assert summary["ritorno_atteso"].sum() == pytest.approx(204.4)


def test_higher_recovery_never_reduces_the_campaign(customers):
    table = recovery_sensitivity(
        customers, [0.1, 0.2, 0.3], margin=0.3, offers=(STRONG, LIGHT)
    )
    assert table["clienti_contattati"].is_monotonic_increasing
    assert table["ritorno_atteso"].is_monotonic_increasing


def test_policy_errors_count_false_positives_and_negatives(customers):
    out = assign_actions(customers, recovery=0.2, margin=0.3, offers=(STRONG, LIGHT))
    # contattati: 1 (forte) e 2 (leggera); churn reale: 1 e 4
    churned = pd.Series([1, 0, 0, 1], index=customers.index)
    errors = policy_errors(
        out, churned, recovery=0.2, margin=0.3, offers=(STRONG, LIGHT)
    )
    assert errors["contattati"] == 2
    assert errors["churner_contattati"] == 1
    assert errors["falsi_positivi"] == 1  # cliente 2: offerta a chi sarebbe rimasto
    assert errors["costo_falsi_positivi"] == 10.0
    assert errors["falsi_negativi"] == 1  # cliente 4: perso senza offerta
    assert errors["margine_falsi_negativi"] == pytest.approx(20.0 * 0.3)
    assert errors["costo_totale"] == 50.0
    # recuperato: 5000 x 0.3 x 0.2 dal cliente 1 (churner con offerta forte)
    assert errors["ritorno_realizzato"] == pytest.approx(300.0 - 50.0)
