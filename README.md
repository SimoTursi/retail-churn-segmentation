# Customer retention: who should get an offer, and who is not worth chasing?

An end-to-end analysis of two years of transactions from a UK online gift retailer. It turns raw sales data into a concrete decision for a CRM team with a limited marketing budget: **which customers should receive a retention offer, which offer, and what return to expect.**

*Python · pandas · scikit-learn · XGBoost · SHAP · lifetimes · matplotlib · pytest*

---

## The decision in one minute

**Scenario.** You are the analyst of an online gift wholesaler. The CRM manager has a budget for retention offers next quarter and asks where to spend it.

**Answer** (as of 10 December 2011, 4,250 active customers, base-case assumptions):

| Action | Customers | Cost | Expected net return |
| --- | ---: | ---: | ---: |
| Strong offer (≈15% voucher, £40 per customer) | 64 | £2,560 | £3,540 |
| Light offer (personal email + free shipping, £10) | 990 | £9,900 | £4,901 |
| No action | 3,196 | – | – |
| **Total** | **1,054 contacted** | **£12,460** | **£8,441** |

- **Start with a safe core of 225 customers.** They are worth contacting even in the most pessimistic scenario, and they are included in every scenario. Most of them are *slipping* customers (107) and *best* customers (83).
- **The most profitable group to contact is the "slipping" segment:** customers who used to buy often and spend a lot but have not ordered for about six months. They account for £4,301 of the expected return.
- **Do not chase everyone at risk.** Many customers with a high churn probability get no offer, because they are worth too little: even if the offer brings some of them back, the margin does not cover the cost.
- **Measure before scaling.** The offer's success rate (the "recovery rate") is not in the data, and the return depends heavily on it: £1.4k at 10%, £8.4k at 20%, £22.0k at 30%. Keep a random control group without the offer to measure it.

The full list, one row per customer with segment, churn probability, 12-month value and recommended action, is in [`reports/retention_targets.csv`](reports/retention_targets.csv).

![Who gets an offer: churn probability vs 12-month value](reports/figures/21_targeting_map.png)

*Each dot is a customer. The offer goes to customers who combine risk and value, not to those with only one of the two.*

---

## What the data says

**1. A small group of customers carries the business.** The top 20% of customers generate 77% of revenue, and the top 1% alone generate 31%.

**2. Four customer groups behave very differently.** Clustering on recency, frequency and spend found four groups:

| Group | Share of customers | Share of revenue | Typical profile |
| --- | ---: | ---: | --- |
| Best customers | 20% | 74% | 13 orders, last purchase 17 days ago |
| Slipping | 25% | 16% | 4 orders, last purchase about 6 months ago |
| Recent, occasional | 22% | 6% | few orders, bought recently |
| Lost | 34% | 4% | 1 order, more than a year ago |

![Cluster profiles](reports/figures/11_cluster_profiles.png)

**3. "Churn" has to be defined, because nobody cancels a subscription.** 90% of repeat purchases happen within 148 days of the previous one. A customer is therefore counted as churned if they **do not buy for 150 days (about 5 months)**. This means "inactive for 5 months", not "lost forever": almost half of these customers eventually return, often at Christmas. For the CRM team it is still the right signal, because an offer can bring them back sooner.

**4. The churn model helps, but a simple rule is already good.** Contacting the 20% of customers the model ranks most at risk, 75% of them are real churners, against 71% when ranking by days since last purchase. The model adds the recent trend: the number of orders in the last six months is the strongest signal.

![Cumulative gains](reports/figures/17_cumulative_gains.png)

**5. The rule finds value at risk, not just churners.** Back-tested on July 2011, where the real outcome is known, the expected-value rule contacts fewer actual churners than "contact who hasn't bought the longest" (33% against 65%), but it protects more valuable ones. With a 20% recovery rate it would have earned about **+£11,700**, against **−£3,200** for the simple rule. With a 10% recovery rate, both rules lose money, which is why the recommendation starts small.

![Sensitivity to the recovery rate](reports/figures/22_recovery_sensitivity.png)

---

## How it works

| Step | Question | Method | Notebook |
| --- | --- | --- | --- |
| 1 | What is in the data? | Cleaning (cancellations, returns, non-product codes, duplicates) and exploratory analysis | [01](notebooks/01_eda_cleaning.ipynb) |
| 2 | Who are the customers? | RFM scores and rule-based segments, then K-means on log-scaled RFM; k chosen by silhouette, stability and usefulness | [02](notebooks/02_rfm_segmentation.ipynb) |
| 3 | When is a customer lost? | Churn = no purchase in 150 days, set from the purchase-gap distribution, with sensitivity analysis and leakage checks | [03](notebooks/03_churn_model.ipynb) |
| 4 | Who is likely to churn? | Logistic regression vs XGBoost vs a recency baseline; temporal validation, calibration, SHAP | [03](notebooks/03_churn_model.ipynb) |
| 5 | Who is worth an offer? | 12-month CLV (BG/NBD + Gamma-Gamma vs a simple estimate); expected value = P(churn) × CLV × margin × recovery − cost | [04](notebooks/04_clv_and_targeting.ipynb) |

The logic lives in tested Python modules in [`src/`](src/); the notebooks use it and tell the story.

### Key results

| | Metric | Result |
| --- | --- | --- |
| Segmentation | K-means, k = 4 | silhouette 0.37, stability (ARI on 80% subsamples) 0.98 |
| Churn model | ROC-AUC / PR-AUC on the test period | 0.78 / 0.71 (recency baseline: 0.73 / 0.66) |
| | Lift in the top 20% | 1.67 (baseline 1.58) |
| | Calibration | predicted 48% vs observed 45%; Brier 0.191 (constant guess 0.247) |
| CLV | Mean absolute error per customer, 12-month holdout | simple estimate £1,074; BG/NBD + Gamma-Gamma £1,270 |

### Choices worth explaining

- **No data leakage.** Features use only data before each cutoff date; labels look only at the 150 days after it. A unit test changes all future sales and checks that the features do not change.
- **Time-based split, never random.** The model trains on eight monthly cutoffs (July 2010 – February 2011), is selected on a validation cutoff (February 2011), and is tested once, on July 2011. Every training label ends before the test period starts.
- **The simpler model won, twice.** XGBoost did not beat logistic regression, and the probabilistic CLV model did not beat "next year's spend = last year's spend". Both results are reported, and the simpler options are used.
- **Assumptions are explicit.** The margin (30%), offer costs (£40 / £10) and recovery rate (20%, with 10% and 30% scenarios) are not in the data. They live in one place, at the top of [`src/targeting.py`](src/targeting.py).

---

## Limitations

- **Customers without an ID are excluded.** 23% of rows have no customer ID. They are 13.1% of valid revenue (£2.6M of £19.6M) and cannot be used for customer-level analysis.
- **The money figures depend on assumptions.** Margin, offer costs and recovery rate are assumptions. The method holds; the pound figures hold only within those assumptions.
- **The CLV estimate is optimistic.** In the back-test, the 12-month estimate overstated the next year's revenue by 24%.
- **Churn means 5 months of inactivity**, not a permanent loss.
- **One retailer, 2009–2011.** The approach transfers to other businesses; the numbers do not.

---

## Reproduce

```bash
make setup      # create .venv and install requirements (Python 3.11)
# put online_retail_II.csv in data/raw/ (UCI / Kaggle "Online Retail II"; not versioned)
make data       # clean transactions -> data/interim/
make segments   # RFM and clusters -> data/processed/customer_segments.parquet
make train      # churn models -> reports/churn_metrics.csv
make targets    # CLV and offers -> reports/retention_targets.csv
make notebooks  # re-run all notebooks and figures
make test lint  # 106 tests, ruff
```

Seeds are fixed, so every command reproduces the same numbers.

## Repository

```text
src/          data.py, features.py, segmentation.py, churn.py, clv.py, targeting.py, viz.py
tests/        unit tests for cleaning, features, labels, models, CLV and targeting
notebooks/    01 cleaning & EDA · 02 segmentation · 03 churn · 04 CLV & targeting
reports/      figures/, churn_metrics.csv, retention_targets.csv
```

## Next steps

- **Power BI dashboard** for the CRM team: overview, segments, churn risk and a what-if parameter for the recovery rate.
- **SQL (DuckDB) version** of the main pipeline, with a test that checks SQL and pandas give the same numbers.

## Data

[Online Retail II](https://archive.ics.uci.edu/dataset/502/online+retail+ii), UCI Machine Learning Repository: about 1.07 million transaction lines from a UK-based online retailer, December 2009 – December 2011.
